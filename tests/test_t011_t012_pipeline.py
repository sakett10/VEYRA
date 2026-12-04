"""Tests for T011 reconstruction baselines/ML and T012 end-to-end pipeline."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.reconstruction import (
    CrossSensorHGBReconstructor,
    CrossSensorRidgeReconstructor,
    MedianImputerReconstructor,
    evaluate_reconstruction,
)
from veyra.pipeline import VeyraPipeline

ROOT = Path(__file__).resolve().parents[1]
SYN_PATH = ROOT / "data" / "synthetic" / "synthetic_benchmark_14ch.csv"
CLEAN_PATH = ROOT / "data" / "processed" / "cycle_features_14ch.csv"


def test_reconstruction_beats_baselines_and_pipeline_provenance() -> None:
    df = pd.read_csv(SYN_PATH)
    clean_df = pd.read_csv(CLEAN_PATH)

    train_df = df[df["split"] == "train"]
    train_healthy = train_df[train_df["fault_type"] == "healthy"]
    val_df = df[df["split"] == "val"]

    med = MedianImputerReconstructor().fit(train_healthy)
    ridge = CrossSensorRidgeReconstructor(alpha=10.0).fit(train_healthy)
    hgb = CrossSensorHGBReconstructor(random_state=20261201).fit(train_healthy)

    med_res = evaluate_reconstruction(med, val_df, clean_df)
    ridge_res = evaluate_reconstruction(ridge, val_df, clean_df)
    hgb_res = evaluate_reconstruction(hgb, val_df, clean_df)

    assert ridge_res["mean_sensor_mae"] < med_res["mean_sensor_mae"]
    assert hgb_res["mean_sensor_mae"] < med_res["mean_sensor_mae"]

    # End-to-end T012 pipeline test on a small slice of val
    pipe = VeyraPipeline().fit(train_df, clean_df)
    out = pipe.run(val_df.head(30), include_provenance=True)
    assert out.reconstructed_means.shape == (30, len(PHYSICAL_CHANNELS))
    assert len(out.provenance_records) == 30 * len(PHYSICAL_CHANNELS)
    for rec in out.provenance_records:
        if rec["is_inferred"]:
            assert rec["measurement_status"] == "RECONSTRUCTED"
            assert rec["health_state"] == "FAULTY"
            assert rec["sensor"] not in rec["contributing_sensors"]
        else:
            assert rec["measurement_status"] == "OBSERVED"
            assert rec["health_state"] == "HEALTHY"
            assert rec["contributing_sensors"] == [rec["sensor"]]
