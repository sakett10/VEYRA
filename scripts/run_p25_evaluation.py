"""P25 Evaluation: Joint Equipment/Sensor Reasoning & Competing Adaptive Experts."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.intelligence import (  # noqa: E402
    AdaptiveReconstructionSystem,
    JointEquipmentSensorReasoner,
    JointSystemState,
)
from veyra.models.diagnosis import EQUIPMENT_TARGETS  # noqa: E402
from veyra.models.reconstruction import mask_faulty_channels  # noqa: E402
from veyra.ra_egcr import RAEGCRPipeline  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p25"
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
    t0 = time.perf_counter()
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()
    train_h = train_df[train_df["fault_type"] == "healthy"].copy()
    clean_indexed = clean_df.set_index("cycle_index")

    ra_pipe = RAEGCRPipeline(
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

    # 1. Joint Equipment & Sensor Reasoning evaluation across 6 scenarios
    reasoner = JointEquipmentSensorReasoner(min_healthy_sensors=8)
    test_h = test_df[test_df["fault_type"] == "healthy"].copy()
    is_opt = (
        (test_h["cooler"] == 100)
        & (test_h["valve"] == 100)
        & (test_h["pump"] == 0)
        & (test_h["accumulator"] == 130)
    )
    opt_h = test_h[is_opt].copy()
    deg_h = test_h[~is_opt].copy()
    temp_deg_h = test_h[test_h["cooler"] < 100].copy()

    # TS2 drift on optimal equipment (all 4 targets optimal)
    ts2_drift = opt_h.copy()
    ts2_drift["TS2_mean"] += 2.5 * scales["TS2"]
    ts2_drift["TS2_min"] += 2.0 * scales["TS2"]
    ts2_drift["TS2_max"] += 3.0 * scales["TS2"]
    ts2_drift["TS2_half_delta"] += 1.0 * scales["TS2"]
    ts2_drift["fault_mask_TS2"] = 1

    ps2_bias = opt_h.copy()
    ps2_bias["PS2_mean"] += 2.0 * scales["PS2"]
    ps2_bias["PS2_min"] += 2.0 * scales["PS2"]
    ps2_bias["PS2_max"] += 2.0 * scales["PS2"]
    ps2_bias["fault_mask_PS2"] = 1

    deg_fs1_noise = deg_h.copy()
    deg_fs1_noise["FS1_std"] += 3.0 * scales["FS1"]
    deg_fs1_noise["fault_mask_FS1"] = 1

    deg_multi = _apply_mask_channels(deg_h, ["PS1"])
    deg_multi["TS2_mean"] += 2.5 * scales["TS2"]
    deg_multi["TS2_min"] += 2.0 * scales["TS2"]
    deg_multi["TS2_max"] += 3.0 * scales["TS2"]
    deg_multi["TS2_half_delta"] += 1.0 * scales["TS2"]
    deg_multi["FS1_std"] += 3.0 * scales["FS1"]
    deg_multi["fault_mask_TS2"] = 1
    deg_multi["fault_mask_FS1"] = 1

    insuff_df = _apply_mask_channels(
        test_h, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"]
    )

    jr_scenarios = [
        (
            "temp_degradation_no_sensor_fault",
            temp_deg_h,
            str(JointSystemState.DEGRADING_EQUIP_HEALTHY_SENSORS),
            [],
        ),
        (
            "ts2_drift_no_equip_temp_deg",
            ts2_drift,
            str(JointSystemState.HEALTHY_EQUIP_FAULTY_SENSOR),
            ["TS2"],
        ),
        (
            "ps2_bias_optimal_equip",
            ps2_bias,
            str(JointSystemState.HEALTHY_EQUIP_FAULTY_SENSOR),
            ["PS2"],
        ),
        (
            "equip_deg_plus_fs1_noise",
            deg_fs1_noise,
            str(JointSystemState.DEGRADING_EQUIP_FAULTY_SENSOR),
            ["FS1"],
        ),
        (
            "equip_deg_plus_multi_fault",
            deg_multi,
            str(JointSystemState.MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS),
            ["PS1", "TS2", "FS1"],
        ),
        (
            "insufficient_evidence_8_missing",
            insuff_df,
            str(JointSystemState.INSUFFICIENT_EVIDENCE),
            ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"],
        ),
    ]

    jr_rows = []
    for scen_name, s_df, expected_state, faulty_chs in jr_scenarios:
        res = ra_pipe.run(s_df, include_provenance=False)
        cons = ra_pipe.consistency_extractor_.transform(s_df)
        jr_df = reasoner.reason(
            s_df,
            res.detector_masks,
            res.detector_probs,
            res.reliability_scores,
            res.regime_predictions,
            res.diagnosis_predictions,
            res.diagnosis_confidence,
            res.diagnosis_abstain,
            consistency_df=cons,
        )
        y_true_m = np.zeros((len(s_df), len(PHYSICAL_CHANNELS)), dtype=np.int64)
        for j, ch in enumerate(PHYSICAL_CHANNELS):
            if ch in faulty_chs:
                y_true_m[:, j] = 1
        pred_m = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
        s_rec = float(pred_m[y_true_m == 1].mean()) if (y_true_m == 1).any() else float("nan")
        s_far = float(pred_m[y_true_m == 0].mean()) if (y_true_m == 0).any() else 0.0
        eq_acc = float(
            np.mean([(res.diagnosis_predictions[t] == s_df[t]).mean() for t in EQUIPMENT_TARGETS])
        )
        jr_rows.append(
            {
                "scenario": scen_name,
                "n": len(s_df),
                "expected_joint_state": expected_state,
                "joint_state_match_rate": float((jr_df["joint_state"] == expected_state).mean()),
                "sensor_recall": s_rec,
                "sensor_far": s_far,
                "equip_target_acc": eq_acc,
                "mean_confounding_risk": float(jr_df["confounding_risk"].mean()),
            }
        )
    pd.DataFrame(jr_rows).to_csv(OUT_DIR / "p25_joint_reasoning.csv", index=False)

    # 2. Competing Adaptive Reconstruction Experts comparison on test_df
    va_cons = ra_pipe.consistency_extractor_.transform(val_df)
    va_det_df = ra_pipe._prepare_detector_df(val_df, va_cons)
    va_probs = ra_pipe.detector_.predict_proba(va_det_df)
    va_masks = ra_pipe.detector_.predict(va_det_df)
    _, va_masks = ra_pipe._apply_std_plausibility_guard(val_df, va_probs, va_masks)
    va_masked = mask_faulty_channels(val_df, va_masks)
    va_reg = ra_pipe.regime_estimator_.predict_regime(va_masked)

    adaptive = AdaptiveReconstructionSystem().fit(train_h, ra_pipe.reconstructor_)
    adaptive.calibrate_selector(
        val_df,
        clean_df,
        selection_masks=va_masks,
        regime_ids=va_reg["regime_id"],
        uncertainty=ra_pipe.uncertainty_,
    )

    test_cons = ra_pipe.consistency_extractor_.transform(test_df)
    test_det_df = ra_pipe._prepare_detector_df(test_df, test_cons)
    test_probs = ra_pipe.detector_.predict_proba(test_det_df)
    test_masks = ra_pipe.detector_.predict(test_det_df)
    _, test_masks = ra_pipe._apply_std_plausibility_guard(test_df, test_probs, test_masks)
    test_masked = mask_faulty_channels(test_df, test_masks)
    test_reg = ra_pipe.regime_estimator_.predict_regime(test_masked)

    # Strictly causal t-1 previous clean mean within group_id (None for first cycle in group)
    clean_with_grp = clean_df.merge(
        df[["parent_cycle_index", "group_id"]].drop_duplicates("parent_cycle_index"),
        left_on="cycle_index",
        right_on="parent_cycle_index",
        how="left",
    )
    clean_ordered = clean_with_grp.sort_values(["group_id", "cycle_index"]).copy()
    prev_by_cycle = {}
    for ch in PHYSICAL_CHANNELS:
        shifted = clean_ordered.groupby("group_id", sort=False)[f"{ch}_mean"].shift(1)
        prev_by_cycle[ch] = pd.Series(shifted.to_numpy(), index=clean_ordered["cycle_index"])

    expert_rows = []
    for ch in PHYSICAL_CHANNELS:
        t_mask = test_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not t_mask.any():
            continue
        sub = test_masked.loc[t_mask]
        parents = test_df.loc[t_mask, "parent_cycle_index"].to_numpy(dtype=np.int64)
        yt = clean_indexed.loc[parents, f"{ch}_mean"].to_numpy(dtype=np.float64)
        prev_vals = prev_by_cycle[ch].reindex(parents).to_numpy(dtype=np.float64)

        _, n_same, _ = ra_pipe._donor_counts(test_masks.loc[t_mask], ch)
        reg_sub = test_reg["regime_id"][t_mask]
        iv = ra_pipe.uncertainty_.predict_intervals(
            ra_pipe.reconstructor_.predict_channel(sub, ch),
            ch,
            sub,
            regime_id=reg_sub,
            regime_probs=test_reg["probs"][t_mask],
            regime_uncertain=test_reg["uncertain"][t_mask],
            regime_classes=test_reg.get("classes"),
        )
        ad_out = adaptive.predict_and_select(
            sub,
            ch,
            regime_id=reg_sub,
            regime_uncertain=test_reg["uncertain"][t_mask],
            n_healthy_same_modality=n_same,
            half_width=iv["half_width"],
            channel_scale=scales[ch],
            sparse_fallback=iv["sparse_fallback"],
            prev_means=prev_vals,
        )
        yp_med = adaptive.median_baseline_.predict_channel(sub, ch)
        # Fill NaNs in temporal fallback with median only for aggregate metric comparison
        yp_temp_eval = np.where(np.isfinite(ad_out["y_temporal"]), ad_out["y_temporal"], yp_med)

        preds_map = {
            "RA_EGCR": ad_out["y_regime_conditioned"],
            "Temporal_Expert": yp_temp_eval,
            "CrossModal_Expert": ad_out["y_cross_modal"],
            "Statistical_Expert": ad_out["y_statistical"],
            "Adaptive_Selector": ad_out["y_selected"],
            "Median_Baseline": yp_med,
        }
        for exp_name, yp in preds_map.items():
            mae = float(mean_absolute_error(yt, yp))
            rmse = float(root_mean_squared_error(yt, yp))
            cov = float(((yt >= yp - iv["half_width"]) & (yt <= yp + iv["half_width"])).mean())
            expert_rows.append(
                {
                    "sensor": ch,
                    "expert": exp_name,
                    "n": len(yt),
                    "mae": mae,
                    "norm_mae": mae / scales[ch],
                    "rmse": rmse,
                    "coverage": cov,
                    "mean_norm_width": float(np.mean(iv["width"] / scales[ch])),
                }
            )

    exp_df = pd.DataFrame(expert_rows)
    exp_df.to_csv(OUT_DIR / "p25_experts_by_sensor.csv", index=False)
    exp_summary = exp_df.groupby("expert", as_index=False).agg(
        mean_norm_mae=("norm_mae", "mean"),
        mean_mae=("mae", "mean"),
        mean_rmse=("rmse", "mean"),
        mean_coverage=("coverage", "mean"),
        eps1_mae=("mae", lambda s: float("nan")),
    )
    for idx_r, row in exp_summary.iterrows():
        e_name = row["expert"]
        eps1_v = exp_df.loc[
            (exp_df["expert"] == e_name) & (exp_df["sensor"] == "EPS1"), "mae"
        ].iloc[0]
        exp_summary.loc[idx_r, "eps1_mae"] = float(eps1_v)
    exp_summary.to_csv(OUT_DIR / "p25_experts_summary.csv", index=False)

    summary = {
        "runtime_sec": round(time.perf_counter() - t0, 2),
        "joint_reasoning_scenarios": jr_rows,
        "experts_summary": exp_summary.to_dict(orient="records"),
    }
    (OUT_DIR / "p25_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(exp_summary.to_string(index=False))


if __name__ == "__main__":
    main()
