"""Tests for T013-T016: diagnosis separation, fusion, conformal uncertainty, and recovery."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from veyra.models.diagnosis import (
    EquipmentConditionDiagnoser,
    evaluate_equipment_diagnosis,
)
from veyra.pipeline import VeyraPipeline
from veyra.reliability import (
    ConformalUncertaintyEstimator,
    ReliabilityAwareFusion,
    SensorRecoveryMonitor,
    SensorState,
    evaluate_recovery_episodes,
    evaluate_uncertainty_and_abstention,
)

ROOT = Path(__file__).resolve().parents[1]
SYN_PATH = ROOT / "data" / "synthetic" / "synthetic_benchmark_14ch.csv"
CLEAN_PATH = ROOT / "data" / "processed" / "cycle_features_14ch.csv"
SCALES_PATH = ROOT / "data" / "synthetic" / "channel_scales_train.json"
EPISODES_PATH = ROOT / "data" / "synthetic" / "recovery_episodes.csv"


def test_reliability_intelligence_end_to_end_on_val() -> None:
    df = pd.read_csv(SYN_PATH)
    clean_df = pd.read_csv(CLEAN_PATH)
    scales = json.loads(SCALES_PATH.read_text(encoding="utf-8"))
    episodes_df = pd.read_csv(EPISODES_PATH)

    train_df = df[df["split"] == "train"]
    train_healthy = train_df[train_df["fault_type"] == "healthy"]
    val_df = df[df["split"] == "val"]

    pipe = VeyraPipeline().fit(train_df, clean_df)
    diagnoser = EquipmentConditionDiagnoser().fit(train_healthy)

    # T013 + T014: reliability-aware fusion improves diagnosis under sensor corruption vs naive
    val_corrupted = val_df[val_df["fault_type"] != "healthy"]
    naive_preds = diagnoser.predict_from_means(val_corrupted)
    naive_diag = evaluate_equipment_diagnosis(val_corrupted, naive_preds)

    # T015: calibrate conformal intervals strictly on val
    unc = ConformalUncertaintyEstimator(alpha=0.10, min_healthy_sensors=8).fit_calibration(
        pipe.reconstructor, val_df, clean_df, scales
    )
    unc_res = evaluate_uncertainty_and_abstention(unc, pipe.reconstructor, val_df, clean_df)
    assert unc_res["empirical_coverage"] >= 0.85

    medians = {ch: float(train_healthy[f"{ch}_mean"].median()) for ch in scales}
    fusion = ReliabilityAwareFusion(pipe, uncertainty=unc, train_medians=medians)
    fused_out = fusion.fuse(val_corrupted)
    fused_preds = diagnoser.predict_from_means(fused_out["fused_means"])
    fused_diag = evaluate_equipment_diagnosis(val_corrupted, fused_preds)
    assert fused_diag["mean_macro_f1"] > naive_diag["mean_macro_f1"]

    # T016: quarantine and recovery validation (with conformal uncertainty bounds)
    rec_res = evaluate_recovery_episodes(
        episodes_df[episodes_df["split"] == "val"],
        pipe.detector,
        pipe.reconstructor,
        scales,
        monitor=SensorRecoveryMonitor(required_clean_cycles=3),
        uncertainty_estimator=unc,
    )
    assert rec_res["false_readmission_rate"] == 0.0
    assert rec_res["mean_recovery_delay_cycles"] >= 1.0


def test_recovery_state_machine_unit() -> None:
    mon = SensorRecoveryMonitor(required_clean_cycles=3)
    st, streak = mon.step(SensorState.HEALTHY, 0, 0.8, False, 10.0, 10.0, 1.0)
    assert st == SensorState.QUARANTINED and streak == 0

    for expected_streak in (1, 2):
        st, streak = mon.step(st, streak, 0.1, False, 10.2, 10.0, 1.0)
        assert st == SensorState.RECOVERING and streak == expected_streak

    st, streak = mon.step(st, streak, 0.1, False, 10.1, 10.0, 1.0)
    assert st == SensorState.HEALTHY and streak == 3

    # DEGRADED -> QUARANTINED and MISSING transitions
    st_deg, _ = mon.step(SensorState.HEALTHY, 0, 0.40, False, 10.0, 10.0, 1.0)
    assert st_deg == SensorState.DEGRADED
    st_q, _ = mon.step(st_deg, 0, 0.40, False, 10.0, 10.0, 1.0)
    assert st_q == SensorState.QUARANTINED
    st_miss, _ = mon.step(SensorState.HEALTHY, 0, 0.0, True, float("nan"), 10.0, 1.0)
    assert st_miss == SensorState.MISSING


def test_conformal_abstention_triggers() -> None:
    import numpy as np

    est = ConformalUncertaintyEstimator(alpha=0.10, min_healthy_sensors=8, abstain_width_ratio=2.0)
    est.quantiles_ = {"TS1": 1.0}
    est.channel_scales_ = {"TS1": 5.0}
    y_pred = np.array([45.0, 45.0, 45.0])
    # 13 healthy -> accept; 5 healthy (<8) -> abstain; 1 healthy -> abstain (width & neighbor)
    iv = est.predict_intervals(y_pred, "TS1", np.array([13, 5, 1]))
    assert list(iv["abstain"]) == [False, True, True]
