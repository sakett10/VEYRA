"""Tests for P10 HeteroscedasticConformalEstimator, provenance, and conformal recovery."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.detection import MLSensorFaultDetector
from veyra.models.reconstruction import CrossSensorHGBReconstructor
from veyra.pipeline import VeyraPipeline
from veyra.reliability.heteroscedastic_uncertainty import HeteroscedasticConformalEstimator
from veyra.reliability.recovery import SensorRecoveryMonitor, SensorState


def _make_synthetic_split(n_rows: int = 48, seed: int = 77) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data: dict[str, object] = {
        "parent_cycle_index": np.arange(n_rows, dtype=np.int64),
        "group_id": np.repeat(np.arange(6), n_rows // 6),
        "fault_type": ["healthy"] * n_rows,
    }
    for ch in PHYSICAL_CHANNELS:
        for suf in CYCLE_FEATURE_SUFFIXES:
            data[f"{ch}_{suf}"] = rng.normal(0.0, 1.0, size=n_rows)
        data[f"fault_mask_{ch}"] = np.zeros(n_rows, dtype=np.int64)
    # Mark last 12 rows as faulty on PS1
    for i in range(n_rows - 12, n_rows):
        data["fault_type"][i] = "bias"
        data["PS1_mean"][i] += 6.0
        data["fault_mask_PS1"][i] = 1
    return pd.DataFrame(data)


def test_heteroscedastic_conformal_and_pipeline_provenance() -> None:
    df = _make_synthetic_split(48)
    clean_df = df.rename(columns={"parent_cycle_index": "cycle_index"}).copy()
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    train_df = df.iloc[:32].copy()
    val_df = df.iloc[32:].copy()
    train_healthy = train_df[train_df["fault_type"] == "healthy"]

    det = MLSensorFaultDetector(random_state=20261201).fit(train_df)
    rec = CrossSensorHGBReconstructor(random_state=20261201).fit(train_healthy)
    het = HeteroscedasticConformalEstimator(alpha=0.10, random_state=20261201, n_splits=4)
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(rec, val_df, clean_df, scales)

    pipe = VeyraPipeline(detector=det, reconstructor=rec, uncertainty_estimator=het)
    pipe.is_fitted_ = True
    out = pipe.run(val_df, include_provenance=True)

    assert len(out.provenance_records) == len(val_df) * len(PHYSICAL_CHANNELS)
    for rec_item in out.provenance_records:
        assert "prediction_uncertainty" in rec_item
        assert "validation_status" in rec_item
        if rec_item["is_inferred"]:
            assert rec_item["prediction_uncertainty"] is not None
            assert rec_item["validation_status"] in (
                "RECONSTRUCTED_ACCEPTED",
                "ABSTAINED_INSUFFICIENT_EVIDENCE",
            )
        else:
            assert rec_item["prediction_uncertainty"] is None
            assert rec_item["validation_status"] == "DIRECT_OBSERVATION"


def test_recovery_monitor_accepts_conformal_half_width() -> None:
    mon = SensorRecoveryMonitor(required_clean_cycles=2)
    # Within conformal half width -> RECOVERING
    st, streak = mon.step(
        SensorState.QUARANTINED,
        0,
        fault_prob=0.1,
        is_missing=False,
        obs_mean=10.5,
        rec_mean=10.0,
        tol_scale=1.0,
        conformal_half_width=0.8,
    )
    assert st == SensorState.RECOVERING
    assert streak == 1
    # Outside conformal half width -> QUARANTINED
    st2, streak2 = mon.step(
        st,
        streak,
        fault_prob=0.1,
        is_missing=False,
        obs_mean=11.0,
        rec_mean=10.0,
        tol_scale=1.0,
        conformal_half_width=0.8,
    )
    assert st2 == SensorState.QUARANTINED
    assert streak2 == 0
