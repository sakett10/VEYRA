#!/usr/bin/env python
"""T017-T020: Reproducible VEYRA benchmark runner, evaluations, and ablation studies."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.models.detection import (  # noqa: E402
    MLSensorFaultDetector,
    StatisticalFaultDetector,
    evaluate_detection_predictions,
)
from veyra.models.diagnosis import (  # noqa: E402
    EquipmentConditionDiagnoser,
    evaluate_equipment_diagnosis,
)
from veyra.models.reconstruction import (  # noqa: E402
    CrossSensorHGBReconstructor,
    CrossSensorRidgeReconstructor,
    MedianImputerReconstructor,
    evaluate_reconstruction,
)
from veyra.pipeline import VeyraPipeline  # noqa: E402
from veyra.reliability import (  # noqa: E402
    ConformalUncertaintyEstimator,
    ReliabilityAwareFusion,
    SensorRecoveryMonitor,
    evaluate_recovery_episodes,
    evaluate_uncertainty_and_abstention,
)

SEED = 20261201


def main() -> int:
    syn_path = ROOT / "data" / "synthetic" / "synthetic_benchmark_14ch.csv"
    clean_path = ROOT / "data" / "processed" / "cycle_features_14ch.csv"
    scales_path = ROOT / "data" / "synthetic" / "channel_scales_train.json"
    ep_path = ROOT / "data" / "synthetic" / "recovery_episodes.csv"
    out_dir = ROOT / "experiments" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(syn_path)
    clean_df = pd.read_csv(clean_path)
    scales = json.loads(scales_path.read_text(encoding="utf-8"))
    episodes_df = pd.read_csv(ep_path)

    train_df = df[df["split"] == "train"]
    train_healthy = train_df[train_df["fault_type"] == "healthy"]
    val_df = df[df["split"] == "val"]
    test_df = df[df["split"] == "test"]
    test_interior = test_df[~test_df["edge"].astype(bool)]

    # 1. Fit models strictly on train
    t0 = time.perf_counter()
    stat_det = StatisticalFaultDetector(z_threshold=3.5).fit(train_df)
    ml_det = MLSensorFaultDetector(random_state=SEED).fit(train_df)

    med_rec = MedianImputerReconstructor().fit(train_healthy)
    ridge_rec = CrossSensorRidgeReconstructor(alpha=10.0).fit(train_healthy)
    hgb_rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)
    hgb_nomask = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.0).fit(train_healthy)

    diagnoser = EquipmentConditionDiagnoser(random_state=SEED).fit(train_healthy)
    train_time_sec = time.perf_counter() - t0

    pipe = VeyraPipeline(detector=ml_det, reconstructor=hgb_rec)
    pipe.is_fitted_ = True

    # 2. Calibrate conformal uncertainty strictly on val
    unc = ConformalUncertaintyEstimator(
        alpha=0.10, min_healthy_sensors=8, abstain_width_ratio=2.0
    ).fit_calibration(hgb_rec, val_df, clean_df, scales)
    medians = {ch: float(train_healthy[f"{ch}_mean"].median()) for ch in PHYSICAL_CHANNELS}
    fusion = ReliabilityAwareFusion(pipe, uncertainty=unc, train_medians=medians)

    # 3. T018: Detection evaluation on val, test, and test_interior
    det_rows = []
    for sp_name, sp_df in [("val", val_df), ("test", test_df), ("test_interior", test_interior)]:
        for mname, det in [("StatisticalZScore", stat_det), ("ML_HGB", ml_det)]:
            res = evaluate_detection_predictions(sp_df, det.predict(sp_df))
            det_rows.append(
                {
                    "split": sp_name,
                    "model": mname,
                    "precision": res["overall_precision"],
                    "recall": res["overall_recall"],
                    "macro_f1": res["overall_macro_f1"],
                    "fault_f1": res["overall_fault_f1"],
                    **{f"recall_{k}": v for k, v in res["per_fault_recall"].items()},
                }
            )
    pd.DataFrame(det_rows).to_csv(out_dir / "detection_metrics.csv", index=False)

    # 4. T018: Reconstruction evaluation on val and test (using predicted masks vs oracle masks)
    rec_rows = []
    for sp_name, sp_df in [("val", val_df), ("test", test_df), ("test_interior", test_interior)]:
        pred_mask = ml_det.predict(sp_df)
        for rec in (med_rec, ridge_rec, hgb_rec):
            res_oracle = evaluate_reconstruction(rec, sp_df, clean_df, fault_mask_df=None)
            res_pipe = evaluate_reconstruction(rec, sp_df, clean_df, fault_mask_df=pred_mask)
            rec_rows.append(
                {
                    "split": sp_name,
                    "model": rec.name,
                    "oracle_mask_mae": res_oracle["mean_sensor_mae"],
                    "oracle_mask_rmse": res_oracle["mean_sensor_rmse"],
                    "pipeline_mask_mae": res_pipe["mean_sensor_mae"],
                    "pipeline_mask_rmse": res_pipe["mean_sensor_rmse"],
                }
            )
    pd.DataFrame(rec_rows).to_csv(out_dir / "reconstruction_metrics.csv", index=False)

    # 5. T013/T014: Equipment diagnosis separation on test corrupted vs healthy
    t_inf0 = time.perf_counter()
    test_corrupted = test_df[test_df["fault_type"] != "healthy"]
    fused_out = fusion.fuse(test_corrupted)
    inf_time_sec = time.perf_counter() - t_inf0

    test_healthy = test_df[test_df["fault_type"] == "healthy"]
    diag_rows = []
    for mode_name, feats_df, targets_df in [
        ("oracle_clean_test", test_healthy, test_healthy),
        ("naive_unmitigated_corrupted", test_corrupted, test_corrupted),
        ("reliability_aware_fused", fused_out["fused_means"], test_corrupted),
    ]:
        preds = diagnoser.predict_from_means(feats_df)
        scores = evaluate_equipment_diagnosis(targets_df, preds)
        diag_rows.append({"mode": mode_name, **scores})
    pd.DataFrame(diag_rows).to_csv(out_dir / "diagnosis_separation.csv", index=False)

    # 6. T019: Uncertainty calibration & recovery evaluation on test
    unc_val = evaluate_uncertainty_and_abstention(unc, hgb_rec, val_df, clean_df)
    unc_test = evaluate_uncertainty_and_abstention(unc, hgb_rec, test_df, clean_df)
    unc_df = pd.DataFrame(
        [
            {"split": "val", **{k: v for k, v in unc_val.items() if k != "per_sensor"}},
            {"split": "test", **{k: v for k, v in unc_test.items() if k != "per_sensor"}},
        ]
    )
    unc_df.to_csv(out_dir / "uncertainty_abstention.csv", index=False)

    rec_val = evaluate_recovery_episodes(
        episodes_df[episodes_df["split"] == "val"],
        ml_det,
        hgb_rec,
        scales,
        SensorRecoveryMonitor(required_clean_cycles=3),
    )
    rec_test = evaluate_recovery_episodes(
        episodes_df[episodes_df["split"] == "test"],
        ml_det,
        hgb_rec,
        scales,
        SensorRecoveryMonitor(required_clean_cycles=3),
    )
    pd.DataFrame(
        [
            {"split": "val", **{k: v for k, v in rec_val.items() if k != "trace"}},
            {"split": "test", **{k: v for k, v in rec_test.items() if k != "trace"}},
        ]
    ).to_csv(out_dir / "recovery_evaluation.csv", index=False)

    # 7. T020: Ablation studies on test
    # Ablation A: CrossSensorHGB with neighbor-masking augmentation (0.15) vs without (0.0)
    pred_mask_test = ml_det.predict(test_df)
    abl_masked = evaluate_reconstruction(hgb_rec, test_df, clean_df, fault_mask_df=pred_mask_test)
    abl_nomask = evaluate_reconstruction(
        hgb_nomask, test_df, clean_df, fault_mask_df=pred_mask_test
    )

    # Ablation B: Fusion without abstention vs with conformal abstention
    fusion_no_abstain = ReliabilityAwareFusion(pipe, uncertainty=None, train_medians=medians)
    no_abs_means = fusion_no_abstain.fuse(test_corrupted)["fused_means"]
    diag_no_abs = evaluate_equipment_diagnosis(
        test_corrupted, diagnoser.predict_from_means(no_abs_means)
    )
    diag_with_abs = evaluate_equipment_diagnosis(
        test_corrupted, diagnoser.predict_from_means(fused_out["fused_means"])
    )

    ablation_rows = [
        {
            "ablation": "reconstruction_neighbor_masking",
            "variant": "with_masking_p0.15",
            "metric": "pipeline_mask_mae",
            "value": abl_masked["mean_sensor_mae"],
        },
        {
            "ablation": "reconstruction_neighbor_masking",
            "variant": "no_masking_p0.00",
            "metric": "pipeline_mask_mae",
            "value": abl_nomask["mean_sensor_mae"],
        },
        {
            "ablation": "uncertainty_abstention_in_fusion",
            "variant": "with_conformal_abstention",
            "metric": "diagnosis_mean_macro_f1",
            "value": diag_with_abs["mean_macro_f1"],
        },
        {
            "ablation": "uncertainty_abstention_in_fusion",
            "variant": "no_abstention",
            "metric": "diagnosis_mean_macro_f1",
            "value": diag_no_abs["mean_macro_f1"],
        },
    ]
    pd.DataFrame(ablation_rows).to_csv(out_dir / "ablation_studies.csv", index=False)

    summary = {
        "seed": SEED,
        "train_time_sec": round(train_time_sec, 3),
        "test_corrupted_inference_sec": round(inf_time_sec, 3),
        "n_test_corrupted": int(len(test_corrupted)),
        "latency_ms_per_cycle": round(1000.0 * inf_time_sec / max(1, len(test_corrupted)), 3),
        "test_ml_macro_f1": det_rows[3]["macro_f1"],
        "test_ml_fault_f1": det_rows[3]["fault_f1"],
        "test_hgb_oracle_mae": rec_rows[5]["oracle_mask_mae"],
        "test_median_oracle_mae": rec_rows[3]["oracle_mask_mae"],
        "test_conformal_coverage": float(unc_test["empirical_coverage"]),
        "test_selective_mae": float(unc_test["selective_mae"]),
        "test_unselective_mae": float(unc_test["unselective_mae"]),
        "test_recovery_false_readmission_rate": float(rec_test["false_readmission_rate"]),
        "test_recovery_mean_delay_cycles": float(rec_test["mean_recovery_delay_cycles"]),
        "test_diagnosis_naive_macro_f1": float(diag_rows[1]["mean_macro_f1"]),
        "test_diagnosis_fused_macro_f1": float(diag_rows[2]["mean_macro_f1"]),
    }
    (out_dir / "benchmark_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
