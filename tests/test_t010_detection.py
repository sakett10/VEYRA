"""Tests for T010 sensor integrity detection models."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.detection import (
    MLSensorFaultDetector,
    StatisticalFaultDetector,
    evaluate_detection_predictions,
)

SYN_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "synthetic" / "synthetic_benchmark_14ch.csv"
)


def test_detection_baseline_and_ml_on_val() -> None:
    df = pd.read_csv(SYN_PATH)
    train_df = df[df["split"] == "train"]
    val_df = df[df["split"] == "val"]

    stat_det = StatisticalFaultDetector(z_threshold=3.5).fit(train_df)
    stat_pred = stat_det.predict(val_df)
    assert list(stat_pred.columns) == list(PHYSICAL_CHANNELS)
    stat_metrics = evaluate_detection_predictions(val_df, stat_pred)
    assert stat_metrics["overall_fault_f1"] > 0.4

    ml_det = MLSensorFaultDetector(random_state=20261201).fit(train_df)
    ml_probs = ml_det.predict_proba(val_df)
    assert ((ml_probs >= 0.0) & (ml_probs <= 1.0)).all().all()
    ml_pred = ml_det.predict(val_df)
    ml_metrics = evaluate_detection_predictions(val_df, ml_pred)

    assert ml_metrics["overall_macro_f1"] > 0.70
    assert ml_metrics["overall_fault_f1"] > stat_metrics["overall_fault_f1"]
