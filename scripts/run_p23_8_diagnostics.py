"""P23.8 Diagnostic script: FS1 multi-fault breakdown, calibration, and width analysis."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.models.reconstruction import mask_faulty_channels  # noqa: E402
from veyra.ra_egcr import RAEGCRPipeline  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p23_8"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _apply_mask_channels(df: pd.DataFrame, channels: list[str]) -> pd.DataFrame:
    out = df.copy()
    for ch in channels:
        for suf in CYCLE_FEATURE_SUFFIXES:
            out[f"{ch}_{suf}"] = np.nan
        if f"fault_mask_{ch}" in out.columns:
            out[f"fault_mask_{ch}"] = 1
        for m in (
            "missing_fraction",
            "longest_missing_run",
            "n_missing_segments",
            "is_all_missing",
        ):
            if f"{ch}_{m}" in out.columns:
                out[f"{ch}_{m}"] = 1.0 if m != "longest_missing_run" else 60.0
    return out


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    ra_pipe = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        use_consistency_detector=True,
        cv_splits=2,
    ).fit(
        train_df,
        val_df,
        clean_df,
        calibrate_thresholds=True,
        include_healthy_val_calibration=False,
    )

    assert ra_pipe.detector_ is not None
    assert ra_pipe.consistency_extractor_ is not None

    # 1. FS1 fault decomposition on val_clean and test_clean
    diag_rows = []
    for split_name, split_df in [
        ("val_clean", val_df[val_df["fault_type"] == "healthy"]),
        ("test_clean", test_df[test_df["fault_type"] == "healthy"]),
    ]:
        rng = np.random.default_rng(20261201)
        base = split_df.copy()

        fs1_noise = base.copy()
        fs1_noise["FS1_std"] = fs1_noise["FS1_std"] + 3.0 * scales["FS1"]
        fs1_noise["FS1_mean"] = fs1_noise["FS1_mean"] + rng.normal(
            0, 1.5 * scales["FS1"], len(fs1_noise)
        )

        rng2 = np.random.default_rng(20261201)
        fs1_plus_ps1 = _apply_mask_channels(base, ["PS1"])
        fs1_plus_ps1["FS1_std"] = fs1_plus_ps1["FS1_std"] + 3.0 * scales["FS1"]
        fs1_plus_ps1["FS1_mean"] = fs1_plus_ps1["FS1_mean"] + rng2.normal(
            0, 1.5 * scales["FS1"], len(fs1_plus_ps1)
        )

        rng3 = np.random.default_rng(20261201)
        fs1_plus_ts2 = base.copy()
        fs1_plus_ts2["TS2_mean"] += 2.5 * scales["TS2"]
        fs1_plus_ts2["TS2_min"] += 2.0 * scales["TS2"]
        fs1_plus_ts2["TS2_max"] += 3.0 * scales["TS2"]
        fs1_plus_ts2["TS2_half_delta"] += 1.0 * scales["TS2"]
        fs1_plus_ts2["FS1_std"] += 3.0 * scales["FS1"]
        fs1_plus_ts2["FS1_mean"] += rng3.normal(0, 1.5 * scales["FS1"], len(fs1_plus_ts2))

        rng4 = np.random.default_rng(20261201)
        full_mix = _apply_mask_channels(base, ["PS1"])
        full_mix["TS2_mean"] += 2.5 * scales["TS2"]
        full_mix["TS2_min"] += 2.0 * scales["TS2"]
        full_mix["TS2_max"] += 3.0 * scales["TS2"]
        full_mix["TS2_half_delta"] += 1.0 * scales["TS2"]
        full_mix["FS1_std"] += 3.0 * scales["FS1"]
        full_mix["FS1_mean"] += rng4.normal(0, 1.5 * scales["FS1"], len(full_mix))

        # Also check pure std noise without mean shift, and higher noise 6*sigma
        fs1_std_only = base.copy()
        fs1_std_only["FS1_std"] += 3.0 * scales["FS1"]

        for name, sub_df in [
            ("healthy_control", base),
            ("fs1_std_only_3sigma", fs1_std_only),
            ("fs1_noise_only", fs1_noise),
            ("fs1_noise_plus_ps1_missing", fs1_plus_ps1),
            ("fs1_noise_plus_ts2_drift", fs1_plus_ts2),
            ("full_mix_ps1_ts2_fs1", full_mix),
        ]:
            cons = ra_pipe.consistency_extractor_.transform(sub_df)
            det_df = ra_pipe._prepare_detector_df(sub_df, cons)
            probs = ra_pipe.detector_.predict_proba(det_df)["FS1"].to_numpy()
            thresh = ra_pipe.detector_.thresholds_["FS1"]
            pred = (probs >= thresh).astype(int)
            diag_rows.append(
                {
                    "split": split_name,
                    "condition": name,
                    "n": len(sub_df),
                    "fs1_thresh": thresh,
                    "fs1_pos_rate": float(pred.mean()),
                    "fs1_prob_mean": float(probs.mean()),
                    "fs1_prob_q50": float(np.median(probs)),
                    "fs1_prob_q90": float(np.quantile(probs, 0.90)),
                    "fs1_std_mean": float(sub_df["FS1_std"].mean()),
                    "fs1_cons_abs_z_mean": float(cons["FS1_consistency_abs_z"].mean()),
                }
            )

    pd.DataFrame(diag_rows).to_csv(OUT_DIR / "fs1_fault_decomposition.csv", index=False)

    # 2. Check val_df detector masks vs oracle fault_mask and train_df FS1 fault types
    va_cons = ra_pipe.consistency_extractor_.transform(val_df)
    va_det_df = ra_pipe._prepare_detector_df(val_df, va_cons)
    va_masks = ra_pipe.detector_.predict(va_det_df)

    cal_comp = []
    for ch in PHYSICAL_CHANNELS:
        oracle_m = val_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        pred_m = va_masks[ch].to_numpy(dtype=bool)
        cal_comp.append(
            {
                "sensor": ch,
                "oracle_count": int(oracle_m.sum()),
                "detector_count": int(pred_m.sum()),
                "tp": int((oracle_m & pred_m).sum()),
                "fp": int((~oracle_m & pred_m).sum()),
                "fn": int((oracle_m & ~pred_m).sum()),
                "oracle_unique_parents": int(val_df.loc[oracle_m, "parent_cycle_index"].nunique()),
                "detector_unique_parents": int(val_df.loc[pred_m, "parent_cycle_index"].nunique()),
                "val_thresh": float(ra_pipe.detector_.thresholds_[ch]),
            }
        )
    pd.DataFrame(cal_comp).to_csv(OUT_DIR / "val_oracle_vs_detector_masks.csv", index=False)

    # 3. Check normalized interval widths on val_df (detector-masked) per sensor
    va_masked = mask_faulty_channels(val_df, va_masks)
    va_reg = ra_pipe.regime_estimator_.predict_regime(va_masked)
    width_rows = []
    for ch in PHYSICAL_CHANNELS:
        pm = va_masks[ch].to_numpy(dtype=bool)
        if not pm.any():
            continue
        sub = va_masked.loc[pm]
        y_p = ra_pipe.reconstructor_.predict_channel(sub, ch)
        iv = ra_pipe.uncertainty_.predict_intervals(
            y_p,
            ch,
            sub,
            regime_id=va_reg["regime_id"][pm],
            regime_probs=va_reg["probs"][pm],
            regime_uncertain=va_reg["uncertain"][pm],
            regime_classes=va_reg.get("classes"),
        )
        nw = iv["width"] / scales[ch]
        width_rows.append(
            {
                "sensor": ch,
                "n_val_det": int(pm.sum()),
                "norm_width_mean": float(nw.mean()),
                "norm_width_q50": float(np.median(nw)),
                "norm_width_q90": float(np.quantile(nw, 0.90)),
                "norm_width_q95": float(np.quantile(nw, 0.95)),
                "frac_gt_045": float((nw > 0.45).mean()),
                "frac_gt_065": float((nw > 0.65).mean()),
            }
        )
    pd.DataFrame(width_rows).to_csv(OUT_DIR / "val_norm_widths_by_sensor.csv", index=False)

    # 4. Check train_df FS1 noise fault distribution
    fs1_train_f = train_df[train_df["fault_mask_FS1"] == 1]
    summary = {
        "train_fs1_fault_types": fs1_train_f["fault_type"].value_counts().to_dict(),
        "train_fs1_std_healthy_mean": float(
            train_df.loc[train_df["fault_type"] == "healthy", "FS1_std"].mean()
        ),
        "train_fs1_std_noise_mean": float(
            train_df.loc[
                (train_df["fault_mask_FS1"] == 1) & (train_df["fault_type"].str.contains("noise")),
                "FS1_std",
            ].mean()
        )
        if (train_df["fault_type"].str.contains("noise")).any()
        else None,
        "scales_FS1": float(scales["FS1"]),
    }
    (OUT_DIR / "diagnostics_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
