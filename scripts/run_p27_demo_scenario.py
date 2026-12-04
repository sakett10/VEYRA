"""P27 Reproducible 8-Stage End-to-End First-Place Demonstration Scenario."""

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
from veyra.intelligence import (  # noqa: E402
    ActiveEvidenceAcquisitionEngine,
    AdaptiveReconstructionSystem,
    DynamicSensorTrustManager,
    JointEquipmentSensorReasoner,
    TrustLifecycleState,
    build_forensic_decision_traces,
)
from veyra.models.reconstruction import mask_faulty_channels  # noqa: E402
from veyra.ra_egcr import RAEGCRPipeline  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p27"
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
    train_h = train_df[train_df["fault_type"] == "healthy"].copy()
    clean_indexed = clean_df.set_index("cycle_index")

    pipe = RAEGCRPipeline(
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

    reasoner = JointEquipmentSensorReasoner(min_healthy_sensors=8)
    adaptive = AdaptiveReconstructionSystem().fit(train_h, pipe.reconstructor_)
    va_cons = pipe.consistency_extractor_.transform(val_df)
    va_det_df = pipe._prepare_detector_df(val_df, va_cons)
    va_probs = pipe.detector_.predict_proba(va_det_df)
    va_masks = pipe.detector_.predict(va_det_df)
    _, va_masks = pipe._apply_std_plausibility_guard(val_df, va_probs, va_masks)
    va_masked = mask_faulty_channels(val_df, va_masks)
    va_reg = pipe.regime_estimator_.predict_regime(va_masked)
    adaptive.calibrate_selector(val_df, clean_df, va_masks, va_reg["regime_id"], pipe.uncertainty_)
    acq = ActiveEvidenceAcquisitionEngine(
        pipe.reconstructor_,
        pipe.uncertainty_,
        pipe.regime_estimator_,
        scales,
        pipe.train_medians_,
    )

    test_h = test_df[test_df["fault_type"] == "healthy"].copy()
    opt_row = (
        test_h[
            (test_h["cooler"] == 100)
            & (test_h["valve"] == 100)
            & (test_h["pump"] == 0)
            & (test_h["accumulator"] == 130)
        ]
        .iloc[[0]]
        .copy()
    )
    deg_row = test_h[test_h["cooler"] < 100].iloc[[0]].copy()

    # Stage 1: Healthy system
    r1 = pipe.run(opt_row, include_provenance=False)
    jr1 = reasoner.reason(
        opt_row,
        r1.detector_masks,
        r1.detector_probs,
        r1.reliability_scores,
        r1.regime_predictions,
        r1.diagnosis_predictions,
        r1.diagnosis_confidence,
        r1.diagnosis_abstain,
    )

    # Stage 2: Simultaneous sensor faults (PS1 drift + FS1 missing + VS1 noise)
    s2 = _apply_mask_channels(opt_row, ["FS1"])
    s2["PS1_mean"] += 2.5 * scales["PS1"]
    s2["PS1_min"] += 2.0 * scales["PS1"]
    s2["PS1_max"] += 3.0 * scales["PS1"]
    s2["VS1_std"] += 3.0 * scales["VS1"]
    r2 = pipe.run(s2, include_provenance=False)
    jr2 = reasoner.reason(
        s2,
        r2.detector_masks,
        r2.detector_probs,
        r2.reliability_scores,
        r2.regime_predictions,
        r2.diagnosis_predictions,
        r2.diagnosis_confidence,
        r2.diagnosis_abstain,
    )

    # Stage 3: Equipment degradation + simultaneous sensor faults
    s3 = _apply_mask_channels(deg_row, ["FS1"])
    s3["PS1_mean"] += 2.5 * scales["PS1"]
    s3["PS1_min"] += 2.0 * scales["PS1"]
    s3["PS1_max"] += 3.0 * scales["PS1"]
    s3["VS1_std"] += 3.0 * scales["VS1"]
    r3 = pipe.run(s3, include_provenance=False)
    jr3 = reasoner.reason(
        s3,
        r3.detector_masks,
        r3.detector_probs,
        r3.reliability_scores,
        r3.regime_predictions,
        r3.diagnosis_predictions,
        r3.diagnosis_confidence,
        r3.diagnosis_abstain,
    )

    # Stage 4: Adaptive reconstruction & expert disagreement on PS1 in Stage 3
    masked_s3 = mask_faulty_channels(s3, r3.detector_masks)
    _, n_same_s3, _ = pipe._donor_counts(r3.detector_masks, "PS1")
    iv_ps1 = r3.uncertainty_intervals["PS1"]
    ad_s4 = adaptive.predict_and_select(
        masked_s3,
        "PS1",
        regime_id=r3.regime_predictions["regime_id"].to_numpy(),
        regime_uncertain=r3.regime_predictions["regime_uncertain"].to_numpy(),
        n_healthy_same_modality=n_same_s3,
        half_width=iv_ps1["half_width"],
        channel_scale=scales["PS1"],
        sparse_fallback=iv_ps1["sparse_fallback"],
    )

    # Stage 5: Active evidence acquisition after removing PS2, PS3, TS1
    s5 = _apply_mask_channels(s3, ["PS1", "PS2", "PS3", "TS1", "FS1", "VS1"])
    r5 = pipe.run(s5, include_provenance=False)
    masked_s5 = mask_faulty_channels(s5, r5.detector_masks)
    rec_s5 = acq.recommend(masked_s5, r5.detector_masks.iloc[0], "PS1", candidate_values_df=deg_row)

    # Stage 6: Deliberate evidence destruction (8 sensors missing -> REJECT)
    s6 = _apply_mask_channels(deg_row, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"])
    r6 = pipe.run(s6, include_provenance=False)
    jr6 = reasoner.reason(
        s6,
        r6.detector_masks,
        r6.detector_probs,
        r6.reliability_scores,
        r6.regime_predictions,
        r6.diagnosis_predictions,
        r6.diagnosis_confidence,
        r6.diagnosis_abstain,
    )

    # Stage 7: Sensor recovery (PS1 restored over 5 clean cycles)
    mgr = DynamicSensorTrustManager(required_clean_cycles=3, ewma_thresh=0.85)
    trust_trace = []
    st, streak, ewma, att = TrustLifecycleState.QUARANTINED, 0, 1.0, 0
    ps1_true = float(clean_indexed.loc[deg_row["parent_cycle_index"].iloc[0], "PS1_mean"])
    ps1_rec = float(r3.reconstructed_means["PS1"].iloc[0])
    ps1_hw = float(iv_ps1["half_width"][0])
    for step_i in range(1, 6):
        rec_step = mgr.step(st, streak, ewma, att, 0.04, False, ps1_true, ps1_rec, ps1_hw)
        st, streak, ewma, att = (
            rec_step.new_state,
            rec_step.clean_streak,
            rec_step.ewma_res,
            rec_step.recovery_attempts,
        )
        trust_trace.append(
            {
                "cycle": step_i,
                "state": str(st),
                "trust_score": round(rec_step.trust_score, 3),
                "clean_streak": streak,
                "reason": rec_step.reason,
            }
        )

    # Stage 8: Forensic explanation & ground-truth error
    traces = build_forensic_decision_traces(s3, r3, expert_outputs={"PS1": ad_s4})
    pd.DataFrame([t.to_dict() for t in traces]).to_csv(
        OUT_DIR / "p27_demo_forensic_traces.csv", index=False
    )
    ps1_trace = [t.to_dict() for t in traces if t.target_sensor == "PS1"][0]

    demo_summary = {
        "stage_1_healthy": {
            "joint_state": str(jr1["joint_state"].iloc[0]),
            "n_faulty": int(jr1["n_faulty_sensors"].iloc[0]),
            "mean_reliability": round(float(jr1["mean_reliability"].iloc[0]), 4),
        },
        "stage_2_simultaneous_faults": {
            "joint_state": str(jr2["joint_state"].iloc[0]),
            "n_faulty": int(jr2["n_faulty_sensors"].iloc[0]),
            "faulty_sensors": [
                c for c in PHYSICAL_CHANNELS if int(r2.detector_masks[c].iloc[0]) == 1
            ],
        },
        "stage_3_equipment_degradation": {
            "joint_state": str(jr3["joint_state"].iloc[0]),
            "equipment_degraded": bool(jr3["equipment_degraded"].iloc[0]),
            "cooler_pred": int(r3.diagnosis_predictions["cooler"].iloc[0]),
            "cooler_true": int(deg_row["cooler"].iloc[0]),
        },
        "stage_4_adaptive_reconstruction": {
            "target": "PS1",
            "selected_expert": str(ad_s4["selected_expert"][0]),
            "y_regime_conditioned": round(float(ad_s4["y_regime_conditioned"][0]), 3),
            "y_cross_modal": round(float(ad_s4["y_cross_modal"][0]), 3),
            "y_statistical": round(float(ad_s4["y_statistical"][0]), 3),
            "disagreement_norm": round(float(ad_s4["disagreement_norm"][0]), 3),
            "gate_decision": str(r3.gate_decisions["PS1"].iloc[0]),
            "ps1_true": round(ps1_true, 3),
            "ps1_abs_err": round(abs(ps1_true - float(ad_s4["y_selected"][0])), 3),
        },
        "stage_5_active_acquisition": {
            "recommended_sensor": rec_s5["recommended_sensor"],
            "recommended_modality": rec_s5["recommended_modality"],
            "expected_reduction_pct": round(float(rec_s5["expected_reduction_pct"]), 2),
            "explanation": rec_s5["explanation"],
        },
        "stage_6_evidence_destruction": {
            "joint_state": str(jr6["joint_state"].iloc[0]),
            "ps1_gate_decision": str(r6.gate_decisions["PS1"].iloc[0]),
            "ps1_gated_reconstructed": None
            if np.isnan(r6.gated_reconstructed_means["PS1"].iloc[0])
            else float(r6.gated_reconstructed_means["PS1"].iloc[0]),
        },
        "stage_7_sensor_recovery": trust_trace,
        "stage_8_forensic_ps1_trace": ps1_trace,
    }
    (OUT_DIR / "p27_demo_stages.json").write_text(
        json.dumps(demo_summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(demo_summary, indent=2))


if __name__ == "__main__":
    main()
