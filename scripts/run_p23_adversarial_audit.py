"""P23 Independent Adversarial Multi-Fault, Calibration Deduplication & Reproduction Audit."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.ra_egcr import RAEGCRPipeline  # noqa: E402
from veyra.unified_pipeline import UnifiedVeyraPipeline  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p23"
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


def _inject_drift(
    df: pd.DataFrame, ch: str, sigma: float, mult: float
) -> pd.DataFrame:
    out = df.copy()
    out[f"{ch}_mean"] = out[f"{ch}_mean"] + mult * sigma
    out[f"{ch}_min"] = out[f"{ch}_min"] + (0.8 * mult) * sigma
    out[f"{ch}_max"] = out[f"{ch}_max"] + (1.2 * mult) * sigma
    out[f"{ch}_half_delta"] = out[f"{ch}_half_delta"] + (0.4 * mult) * sigma
    if f"fault_mask_{ch}" in out.columns:
        out[f"fault_mask_{ch}"] = 1
    return out


def _inject_noise(
    df: pd.DataFrame, ch: str, sigma: float, mult: float, rng: np.random.Generator
) -> pd.DataFrame:
    out = df.copy()
    out[f"{ch}_std"] = out[f"{ch}_std"] + mult * sigma
    out[f"{ch}_mean"] = out[f"{ch}_mean"] + rng.normal(0.0, 0.5 * mult * sigma, len(out))
    if f"fault_mask_{ch}" in out.columns:
        out[f"fault_mask_{ch}"] = 1
    return out


def _inject_frozen(df: pd.DataFrame, ch: str) -> pd.DataFrame:
    out = df.copy()
    out[f"{ch}_std"] = 0.0
    out[f"{ch}_half_delta"] = 0.0
    out[f"{ch}_min"] = out[f"{ch}_mean"]
    out[f"{ch}_max"] = out[f"{ch}_mean"]
    if f"fault_mask_{ch}" in out.columns:
        out[f"fault_mask_{ch}"] = 1
    return out


def main() -> None:
    t0 = time.perf_counter()
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()
    test_clean = test_df[test_df["fault_type"] == "healthy"].copy()
    clean_indexed = clean_df.set_index("cycle_index")

    p21_pipe = UnifiedVeyraPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        abstain_width_ratio=0.45,
        use_consistency_detector=True,
        cv_splits=2,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)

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

    rng = np.random.default_rng(20261201)
    # 1. Exact reproduction of P22 missing_plus_drift_plus_noise
    mix_p22 = _apply_mask_channels(test_clean, ["PS1"])
    mix_p22["TS2_mean"] = mix_p22["TS2_mean"] + 2.5 * scales["TS2"]
    mix_p22["TS2_min"] = mix_p22["TS2_min"] + 2.0 * scales["TS2"]
    mix_p22["TS2_max"] = mix_p22["TS2_max"] + 3.0 * scales["TS2"]
    mix_p22["TS2_half_delta"] = mix_p22["TS2_half_delta"] + 1.0 * scales["TS2"]
    mix_p22["FS1_std"] = mix_p22["FS1_std"] + 3.0 * scales["FS1"]
    mix_p22["FS1_mean"] = mix_p22["FS1_mean"] + rng.normal(0, 1.5 * scales["FS1"], len(mix_p22))
    for ch in ("TS2", "FS1"):
        mix_p22[f"fault_mask_{ch}"] = 1

    # 2. Additional adversarial multi-fault scenarios
    rng_adv = np.random.default_rng(20261202)
    s_subtle = _inject_drift(_apply_mask_channels(test_clean, ["PS1"]), "TS2", scales["TS2"], 1.0)
    s_mod = _inject_noise(
        _inject_drift(_apply_mask_channels(test_clean, ["FS1"]), "TS2", scales["TS2"], 2.0),
        "PS2",
        scales["PS2"],
        2.0,
        rng_adv,
    )
    s_severe = _inject_noise(
        _inject_drift(_apply_mask_channels(test_clean, ["PS1"]), "TS2", scales["TS2"], 4.0),
        "FS1",
        scales["FS1"],
        4.0,
        rng_adv,
    )
    s_frozen = _inject_drift(
        _inject_frozen(_apply_mask_channels(test_clean, ["PS1"]), "TS1"),
        "TS2",
        scales["TS2"],
        2.5,
    )
    s_flow_xm = _apply_mask_channels(test_clean, ["FS1", "FS2"])
    s_8_missing = _apply_mask_channels(
        test_clean, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"]
    )

    scenarios = [
        ("missing_plus_drift_plus_noise_p22", mix_p22, ["PS1", "TS2", "FS1"]),
        ("subtle_missing_plus_1sigma_drift", s_subtle, ["PS1", "TS2"]),
        ("moderate_missing_2sigma_drift_noise", s_mod, ["FS1", "TS2", "PS2"]),
        ("severe_missing_4sigma_drift_noise", s_severe, ["PS1", "TS2", "FS1"]),
        ("frozen_plus_missing_plus_drift", s_frozen, ["PS1", "TS1", "TS2"]),
        ("two_flow_within_modality_lost", s_flow_xm, ["FS1", "FS2"]),
        (
            "insufficient_evidence_8_missing",
            s_8_missing,
            ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"],
        ),
    ]

    rows = []
    per_channel_mix_recall = {}
    for scen_name, s_df, faulty_chs in scenarios:
        y_true_masks = np.zeros((len(s_df), len(PHYSICAL_CHANNELS)), dtype=np.int64)
        for j, ch in enumerate(PHYSICAL_CHANNELS):
            if ch in faulty_chs:
                y_true_masks[:, j] = 1

        for pipe_name, pipe_obj in [("P21_Unified", p21_pipe), ("RA_EGCR", ra_pipe)]:
            res = pipe_obj.run(s_df, include_provenance=False)
            pred_masks = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
            f1 = float(f1_score(y_true_masks.ravel(), pred_masks.ravel(), zero_division=0))
            rec = float(pred_masks[y_true_masks == 1].mean())
            far = float(pred_masks[y_true_masks == 0].mean())

            errs, gated_errs, rejs, degs = [], [], [], []
            for ch in faulty_chs:
                yt = clean_indexed.loc[s_df["parent_cycle_index"], f"{ch}_mean"].to_numpy()
                yp = res.reconstructed_means[ch].to_numpy()
                errs.append(np.abs(yt - yp) / scales[ch])
                if pipe_name == "RA_EGCR":
                    rej_m = (res.gate_decisions[ch] == "REJECT").to_numpy(dtype=bool)
                    deg_m = (res.gate_decisions[ch] == "DEGRADED").to_numpy(dtype=bool)
                    rejs.append(rej_m.astype(float))
                    degs.append(deg_m.astype(float))
                    kept = ~rej_m
                    if kept.any():
                        gated_errs.append(np.abs(yt[kept] - yp[kept]) / scales[ch])
                else:
                    rej_m = (res.sensor_decision_states[ch] == "RECONSTRUCTION_REJECTED").to_numpy(
                        dtype=bool
                    )
                    rejs.append(rej_m.astype(float))
                    degs.append(np.zeros(len(s_df), dtype=float))
                    kept = ~rej_m
                    if kept.any():
                        gated_errs.append(np.abs(yt[kept] - yp[kept]) / scales[ch])

            if scen_name == "missing_plus_drift_plus_noise_p22" and pipe_name == "RA_EGCR":
                for ch in faulty_chs:
                    per_channel_mix_recall[ch] = float(res.detector_masks[ch].mean())

            rows.append(
                {
                    "scenario": scen_name,
                    "pipeline": pipe_name,
                    "n_faulty_chs": len(faulty_chs),
                    "fault_f1": f1,
                    "recall": rec,
                    "healthy_far": far,
                    "mean_norm_mae": float(np.mean(np.concatenate(errs))),
                    "gated_norm_mae": (
                        float(np.mean(np.concatenate(gated_errs))) if gated_errs else float("nan")
                    ),
                    "rejection_rate": float(np.mean(np.concatenate(rejs))),
                    "degraded_rate": float(np.mean(np.concatenate(degs))),
                    "fused_nans": int(res.fused_means.isna().sum().sum()),
                }
            )

    mf_df = pd.DataFrame(rows)
    mf_df.to_csv(OUT_DIR / "p23_adversarial_multifault.csv", index=False)

    # 3. Parent-cycle duplication check in val_df calibration
    dup_rows = []
    for ch in PHYSICAL_CHANNELS:
        fm = val_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        n_rows = int(fm.sum())
        n_unique_parents = int(val_df.loc[fm, "parent_cycle_index"].nunique())
        dup_rows.append(
            {
                "sensor": ch,
                "val_fault_rows": n_rows,
                "unique_parent_cycles": n_unique_parents,
                "duplication_factor": float(n_rows / max(n_unique_parents, 1)),
            }
        )
    pd.DataFrame(dup_rows).to_csv(OUT_DIR / "p23_calibration_dedup_check.csv", index=False)

    summary = {
        "runtime_sec": round(time.perf_counter() - t0, 2),
        "p22_mix_reproduced": {
            "fault_f1": float(
                mf_df.loc[
                    (mf_df["scenario"] == "missing_plus_drift_plus_noise_p22")
                    & (mf_df["pipeline"] == "RA_EGCR"),
                    "fault_f1",
                ].iloc[0]
            ),
            "recall": float(
                mf_df.loc[
                    (mf_df["scenario"] == "missing_plus_drift_plus_noise_p22")
                    & (mf_df["pipeline"] == "RA_EGCR"),
                    "recall",
                ].iloc[0]
            ),
            "per_channel_recall": per_channel_mix_recall,
        },
        "mean_duplication_factor": float(pd.DataFrame(dup_rows)["duplication_factor"].mean()),
    }
    (OUT_DIR / "p23_audit_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
