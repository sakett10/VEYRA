"""P23.8 Comprehensive Evaluation: Calibration Consistency, FS1 Multi-Fault, and Gating."""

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
from veyra.models.reconstruction import mask_faulty_channels  # noqa: E402
from veyra.ra_egcr import RAEGCRPipeline, RegimeAwareConformalEstimator  # noqa: E402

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


def _eval_conformal_and_gate(
    label: str,
    pipe: RAEGCRPipeline,
    uncertainty: RegimeAwareConformalEstimator,
    test_df: pd.DataFrame,
    clean_indexed: pd.DataFrame,
    scales: dict[str, float],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    assert pipe.detector_ is not None
    assert pipe.consistency_extractor_ is not None
    assert pipe.regime_estimator_ is not None
    assert pipe.reconstructor_ is not None
    assert pipe.gate_ is not None

    test_cons = pipe.consistency_extractor_.transform(test_df)
    test_det_df = pipe._prepare_detector_df(test_df, test_cons)
    test_probs = pipe.detector_.predict_proba(test_det_df)
    test_masks = pipe.detector_.predict(test_det_df)
    _, test_masks = pipe._apply_std_plausibility_guard(test_df, test_probs, test_masks)
    test_masked = mask_faulty_channels(test_df, test_masks)
    test_reg = pipe.regime_estimator_.predict_regime(test_masked)

    n_healthy_total = (14 - test_masks.sum(axis=1)).to_numpy(dtype=np.int64)
    parent_idx = test_df["parent_cycle_index"].to_numpy(dtype=np.int64)
    group_arr = test_df["group_id"].to_numpy(dtype=np.int64)

    rows = []
    for ch in PHYSICAL_CHANNELS:
        t_mask = test_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not t_mask.any():
            continue
        sub = test_masked.loc[t_mask]
        y_true = clean_indexed.loc[parent_idx[t_mask], f"{ch}_mean"].to_numpy(dtype=np.float64)
        y_p, y_xm = pipe.reconstructor_.predict_both_pathways(sub, ch)
        iv = uncertainty.predict_intervals(
            y_p,
            ch,
            sub,
            regime_id=test_reg["regime_id"][t_mask],
            regime_probs=test_reg["probs"][t_mask],
            regime_uncertain=test_reg["uncertain"][t_mask],
            regime_classes=test_reg.get("classes"),
        )
        n_neigh, n_same, n_xm = pipe._donor_counts(test_masks.loc[t_mask], ch)
        gate_out = pipe.gate_.evaluate(
            target_ch=ch,
            y_primary=y_p,
            y_cross_modal=y_xm,
            interval_width=iv["width"],
            channel_scale=scales[ch],
            train_bounds=pipe.reconstructor_.train_bounds_[ch],
            n_healthy_neighbors=n_neigh,
            n_healthy_same_modality=n_same,
            n_healthy_cross_modal=n_xm,
            sparse_fallback=iv["sparse_fallback"],
            regime_uncertain=test_reg["uncertain"][t_mask],
        )
        covered = (y_true >= iv["lower"]) & (y_true <= iv["upper"])
        abs_err = np.abs(y_true - y_p)
        g_sub = group_arr[t_mask]
        r_sub = test_reg["regime_id"][t_mask]
        for k in range(len(y_true)):
            rows.append(
                {
                    "method": label,
                    "sensor": ch,
                    "group_id": int(g_sub[k]),
                    "regime_id": int(r_sub[k]),
                    "covered": int(covered[k]),
                    "width": float(iv["width"][k]),
                    "norm_width": float(iv["width"][k] / scales[ch]),
                    "abs_err": float(abs_err[k]),
                    "norm_err": float(abs_err[k] / scales[ch]),
                    "decision": str(gate_out["decision"][k]),
                    "accept": int(gate_out["accept"][k]),
                    "degraded": int(gate_out["degraded"][k]),
                    "reject": int(gate_out["reject"][k]),
                    "n_healthy_neighbors": int(n_healthy_total[t_mask][k]),
                }
            )
    raw = pd.DataFrame(rows)
    sensor_df = (
        raw.groupby(["method", "sensor"], as_index=False)
        .agg(
            n=("covered", "count"),
            coverage=("covered", "mean"),
            mean_norm_width=("norm_width", "mean"),
            mae=("abs_err", "mean"),
            accept_rate=("accept", "mean"),
            degraded_rate=("degraded", "mean"),
            reject_rate=("reject", "mean"),
        )
    )
    group_df = (
        raw.groupby(["method", "group_id"], as_index=False)
        .agg(
            n=("covered", "count"),
            coverage=("covered", "mean"),
            mean_norm_width=("norm_width", "mean"),
            reject_rate=("reject", "mean"),
        )
    )
    sr_df = (
        raw.groupby(["method", "regime_id", "sensor"], as_index=False)
        .agg(
            n=("covered", "count"),
            coverage=("covered", "mean"),
            mean_norm_width=("norm_width", "mean"),
            reject_rate=("reject", "mean"),
        )
    )
    return raw, sensor_df, group_df, sr_df


def main() -> None:
    t0 = time.perf_counter()
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    benign_df = pd.read_csv(
        ROOT / "data" / "experimental" / "benign_missingness_benchmark_154f.csv"
    )
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()
    benign_test = benign_df[benign_df["split"] == "test"].copy()
    test_clean = test_df[test_df["fault_type"] == "healthy"].copy()
    clean_indexed = clean_df.set_index("cycle_index")

    # Fit P23.8 pipeline (frozen detector + dedup calibration + sensor width gate)
    pipe_p23_8 = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        use_consistency_detector=True,
        cv_splits=2,
        sensor_specific_width_gate=True,
        std_plausibility_margin_sigma=1.0,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)

    # Fit global-width variant with same corrected calibration for clean ablation
    pipe_global_gate = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        use_consistency_detector=True,
        cv_splits=2,
        sensor_specific_width_gate=False,
        std_plausibility_margin_sigma=1.0,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)

    # Fit original oracle-mask non-deduplicated conformal estimator on val_df for comparison
    va_masks_oracle = pd.DataFrame(
        {ch: val_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
        index=val_df.index,
    )
    va_reg_oracle = pipe_p23_8.regime_estimator_.predict_regime(
        mask_faulty_channels(val_df, va_masks_oracle)
    )
    unc_oracle = RegimeAwareConformalEstimator(
        alpha=0.10, random_state=20261201, mask_prob=0.20, n_splits=2
    ).fit_difficulty(train_df, scales)
    unc_oracle.fit_calibration(
        pipe_p23_8.reconstructor_,
        val_df,
        clean_df,
        scales,
        regime_ids=va_reg_oracle["regime_id"],
        include_healthy_masked=False,
        selection_masks=None,
        deduplicate_by_parent=False,
    )

    # 1. Calibration comparison: Oracle Non-Dedup vs Detector Dedup (Global Gate vs Sensor Gate)
    raw_or, s_or, g_or, sr_or = _eval_conformal_and_gate(
        "P22_Oracle_NonDedup", pipe_global_gate, unc_oracle, test_df, clean_indexed, scales
    )
    raw_dg, s_dg, g_dg, sr_dg = _eval_conformal_and_gate(
        "P23_8_Detector_Dedup_GlobalGate",
        pipe_global_gate,
        pipe_global_gate.uncertainty_,
        test_df,
        clean_indexed,
        scales,
    )
    raw_ds, s_ds, g_ds, sr_ds = _eval_conformal_and_gate(
        "P23_8_Detector_Dedup_SensorGate",
        pipe_p23_8,
        pipe_p23_8.uncertainty_,
        test_df,
        clean_indexed,
        scales,
    )

    pd.concat([s_or, s_dg, s_ds], ignore_index=True).to_csv(
        OUT_DIR / "p23_8_sensor_coverage_comparison.csv", index=False
    )
    pd.concat([g_or, g_dg, g_ds], ignore_index=True).to_csv(
        OUT_DIR / "p23_8_group_coverage_comparison.csv", index=False
    )
    pd.concat([sr_or, sr_dg, sr_ds], ignore_index=True).to_csv(
        OUT_DIR / "p23_8_sensor_regime_coverage.csv", index=False
    )

    # Selective risk summary
    raw_all = pd.concat([raw_dg, raw_ds], ignore_index=True)
    sel_risk = (
        raw_all.groupby(["method", "decision"], as_index=False)
        .agg(
            n=("abs_err", "count"),
            coverage=("covered", "mean"),
            mean_norm_err=("norm_err", "mean"),
            mean_norm_width=("norm_width", "mean"),
        )
    )
    sel_risk.to_csv(OUT_DIR / "p23_8_selective_risk.csv", index=False)

    # Calibration count comparison
    cal_counts = []
    for ch in PHYSICAL_CHANNELS:
        cal_counts.append(
            {
                "sensor": ch,
                "oracle_raw_n": unc_oracle.raw_calibration_counts_[ch],
                "detector_raw_n": pipe_p23_8.uncertainty_.raw_calibration_counts_[ch],
                "detector_dedup_n": pipe_p23_8.uncertainty_.deduplicated_calibration_counts_[ch],
                "accept_ratio": pipe_p23_8.accept_width_ratios_[ch],
                "reject_ratio": pipe_p23_8.reject_width_ratios_[ch],
            }
        )
    pd.DataFrame(cal_counts).to_csv(OUT_DIR / "p23_8_calibration_counts_and_gates.csv", index=False)

    # 2. FS1 Adversarial Multi-Fault & Healthy FAR evaluation
    rng = np.random.default_rng(20261201)
    mix_df = _apply_mask_channels(test_clean, ["PS1"])
    mix_df["TS2_mean"] += 2.5 * scales["TS2"]
    mix_df["TS2_min"] += 2.0 * scales["TS2"]
    mix_df["TS2_max"] += 3.0 * scales["TS2"]
    mix_df["TS2_half_delta"] += 1.0 * scales["TS2"]
    mix_df["FS1_std"] += 3.0 * scales["FS1"]
    mix_df["FS1_mean"] += rng.normal(0, 1.5 * scales["FS1"], len(mix_df))
    for ch in ("TS2", "FS1"):
        mix_df[f"fault_mask_{ch}"] = 1

    res_mix = pipe_p23_8.run(mix_df, include_provenance=False)
    y_true_mix = np.zeros((len(mix_df), len(PHYSICAL_CHANNELS)), dtype=np.int64)
    for j, ch in enumerate(PHYSICAL_CHANNELS):
        if ch in ("PS1", "TS2", "FS1"):
            y_true_mix[:, j] = 1
    pred_mix = res_mix.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)

    res_clean = pipe_p23_8.run(test_clean, include_provenance=False)
    res_benign = pipe_p23_8.run(benign_test, include_provenance=False)
    benign_true = benign_test[[f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]].to_numpy(
        dtype=np.int64
    )
    benign_pred = res_benign.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)

    is_opt = (
        (test_df["cooler"] == 100)
        & (test_df["valve"] == 100)
        & (test_df["pump"] == 0)
        & (test_df["accumulator"] == 130)
    )
    equip_deg = test_df[(test_df["fault_type"] == "healthy") & (~is_opt)]
    res_eq = pipe_p23_8.run(equip_deg, include_provenance=False)

    # 3. AllOther13Sensors & CrossModalOnly gating check on FS1, EPS1, FS2, PS2, VS1
    xm_rows = []
    for ch in ("FS1", "EPS1", "FS2", "PS2", "VS1"):
        masked_13 = _apply_mask_channels(test_clean, [ch])
        for g_name, g_pipe in [("GlobalGate", pipe_global_gate), ("SensorGate", pipe_p23_8)]:
            r_13 = g_pipe.run(masked_13, include_provenance=False)
            yt = clean_indexed.loc[test_clean["parent_cycle_index"], f"{ch}_mean"].to_numpy()
            yp = r_13.reconstructed_means[ch].to_numpy()
            iv = r_13.uncertainty_intervals[ch]
            cov = float(((yt >= iv["lower"]) & (yt <= iv["upper"])).mean())
            xm_rows.append(
                {
                    "sensor": ch,
                    "gate_mode": g_name,
                    "coverage": cov,
                    "norm_mae": float(np.mean(np.abs(yt - yp) / scales[ch])),
                    "accept_rate": float((r_13.gate_decisions[ch] == "ACCEPT").mean()),
                    "degraded_rate": float((r_13.gate_decisions[ch] == "DEGRADED").mean()),
                    "reject_rate": float((r_13.gate_decisions[ch] == "REJECT").mean()),
                }
            )
    pd.DataFrame(xm_rows).to_csv(OUT_DIR / "p23_8_allother13_gating.csv", index=False)

    # 8-sensor outage check
    s8_df = _apply_mask_channels(
        test_clean, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"]
    )
    r_s8 = pipe_p23_8.run(s8_df, include_provenance=False)
    s8_rej = float(
        np.mean(
            [
                (r_s8.gate_decisions[ch] == "REJECT").mean()
                for ch in ("PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1")
            ]
        )
    )

    summary = {
        "runtime_sec": round(time.perf_counter() - t0, 2),
        "calibration_sparse_cells": {
            "oracle_nondedup": int(sum(unc_oracle.sparse_cells_.values())),
            "detector_dedup": int(sum(pipe_p23_8.uncertainty_.sparse_cells_.values())),
        },
        "overall_mean_sensor_coverage": {
            "oracle_nondedup": float(s_or["coverage"].mean()),
            "detector_dedup_global_gate": float(s_dg["coverage"].mean()),
            "detector_dedup_sensor_gate": float(s_ds["coverage"].mean()),
        },
        "group_9_coverage": {
            "oracle_nondedup": float(g_or.loc[g_or["group_id"] == 9, "coverage"].iloc[0]),
            "detector_dedup_sensor_gate": float(
                g_ds.loc[g_ds["group_id"] == 9, "coverage"].iloc[0]
            ),
        },
        "min_sensor_coverage": {
            "oracle_nondedup": float(s_or["coverage"].min()),
            "detector_dedup_sensor_gate": float(s_ds["coverage"].min()),
        },
        "min_group_coverage": {
            "oracle_nondedup": float(g_or["coverage"].min()),
            "detector_dedup_sensor_gate": float(g_ds["coverage"].min()),
        },
        "fs1_multifault_remediation": {
            "missing_plus_drift_plus_noise_f1": float(
                f1_score(y_true_mix.ravel(), pred_mix.ravel(), zero_division=0)
            ),
            "missing_plus_drift_plus_noise_recall": float(pred_mix[y_true_mix == 1].mean()),
            "per_channel_recall": {
                ch: float(res_mix.detector_masks[ch].mean()) for ch in ("PS1", "TS2", "FS1")
            },
            "test_clean_fs1_far": float(res_clean.detector_masks["FS1"].mean()),
            "benign_test_overall_far": float(benign_pred[benign_true == 0].mean()),
            "benign_test_overall_recall": float(benign_pred[benign_true == 1].mean()),
            "equip_deg_only_fs1_far": float(res_eq.detector_masks["FS1"].mean()),
        },
        "insufficient_evidence_8_missing_reject_rate": s8_rej,
    }
    (OUT_DIR / "p23_8_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
