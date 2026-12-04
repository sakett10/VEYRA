"""P23 independent audit regression tests for RA-EGCR conformal, gating, and recovery fixes."""

from __future__ import annotations

import inspect

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.ra_egcr import (
    EvidenceGate,
    GateDecision,
    MultiPathwayReconstructor,
    RegimeAwareConformalEstimator,
    SequentialRecoveryMonitor,
)
from veyra.reliability.recovery import SensorState


def test_conformal_default_excludes_healthy_masked() -> None:
    sig = inspect.signature(RegimeAwareConformalEstimator.fit_calibration)
    assert sig.parameters["include_healthy_masked"].default is False


def test_conformal_zero_calibration_rows_returns_inf_and_rejects() -> None:
    rng = np.random.default_rng(20261201)
    n_train, n_val = 24, 10
    cols = {
        f"{ch}_{s}": rng.normal(10.0, 1.0, n_train)
        for ch in PHYSICAL_CHANNELS
        for s in CYCLE_FEATURE_SUFFIXES
    }
    train_df = pd.DataFrame(cols)
    train_df["cycle_index"] = np.arange(n_train)
    train_df["parent_cycle_index"] = np.arange(n_train)
    train_df["group_id"] = np.repeat([0, 1, 2, 3], 6)
    train_df["fault_type"] = "healthy"
    for ch in PHYSICAL_CHANNELS:
        train_df[f"fault_mask_{ch}"] = 0

    val_cols = {
        f"{ch}_{s}": rng.normal(10.0, 1.0, n_val)
        for ch in PHYSICAL_CHANNELS
        for s in CYCLE_FEATURE_SUFFIXES
    }
    val_df = pd.DataFrame(val_cols)
    val_df["cycle_index"] = np.arange(n_train, n_train + n_val)
    val_df["parent_cycle_index"] = np.arange(n_val)
    val_df["group_id"] = 4
    val_df["fault_type"] = "healthy"
    for ch in PHYSICAL_CHANNELS:
        val_df[f"fault_mask_{ch}"] = 0  # Zero fault rows for all channels

    clean_df = train_df[["cycle_index"] + [f"{ch}_mean" for ch in PHYSICAL_CHANNELS]].copy()
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    rec = MultiPathwayReconstructor(random_state=20261201, max_iter=15).fit(train_df)
    est = RegimeAwareConformalEstimator(alpha=0.10, n_splits=2).fit_difficulty(train_df, scales)
    est.fit_calibration(
        rec,
        val_df,
        clean_df,
        scales,
        regime_ids=np.full(n_val, 100, dtype=np.int64),
    )

    assert np.isinf(est.sensor_quantiles_["PS1"])
    iv = est.predict_intervals(
        np.array([10.0]),
        "PS1",
        val_df.iloc[:1],
        regime_id=np.array([100]),
    )
    assert np.isinf(iv["width"][0])

    gate = EvidenceGate()
    g_out = gate.evaluate(
        target_ch="PS1",
        y_primary=np.array([10.0]),
        y_cross_modal=np.array([10.0]),
        interval_width=iv["width"],
        channel_scale=1.0,
        train_bounds=(5.0, 15.0),
        n_healthy_neighbors=np.array([13]),
        n_healthy_same_modality=np.array([5]),
        n_healthy_cross_modal=np.array([8]),
    )
    assert g_out["decision"][0] == str(GateDecision.REJECT)


def test_evidence_gate_nan_cross_modal_and_extreme_disagreement() -> None:
    gate = EvidenceGate(
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        pathway_agree_thresh=2.0,
        reject_pathway_thresh=25.0,
    )
    out = gate.evaluate(
        target_ch="PS1",
        y_primary=np.array([150.0, 150.0]),
        y_cross_modal=np.array([np.nan, 180.0]),
        interval_width=np.array([2.0, 2.0]),
        channel_scale=10.0,
        train_bounds=(120.0, 180.0),
        n_healthy_neighbors=np.array([12, 12]),
        n_healthy_same_modality=np.array([4, 4]),
        n_healthy_cross_modal=np.array([8, 8]),
    )
    assert np.isinf(out["path_discrepancy"][0])
    assert out["decision"][0] == str(GateDecision.DEGRADED)
    assert out["path_discrepancy"][1] == pytest.approx(30.0)
    assert out["decision"][1] == str(GateDecision.REJECT)


def test_recovery_healthy_residual_guard_and_attempt_reset() -> None:
    mon = SequentialRecoveryMonitor(required_clean_cycles=3, ewma_thresh=0.85)

    # Sustained residual exceedance while HEALTHY with low fault_prob triggers DEGRADED
    st, streak, ewma, att = mon.step(
        SensorState.HEALTHY, 0, 0.9, 1, 0.05, False, 102.0, 100.0, 1.0, False
    )
    assert st == SensorState.DEGRADED and streak == 0 and ewma > 0.85

    # gate_rejected while HEALTHY triggers QUARANTINED
    st, streak, ewma, att = mon.step(
        SensorState.HEALTHY, 0, 0.1, 1, 0.05, False, 100.0, 100.0, 1.0, True
    )
    assert st == SensorState.QUARANTINED

    # 3 consecutive clean HEALTHY cycles reset recovery_attempts from 2 -> 0
    st, streak, ewma, att = SensorState.HEALTHY, 0, 0.0, 2
    for _ in range(3):
        st, streak, ewma, att = mon.step(
            st, streak, ewma, att, 0.05, False, 100.0, 100.0, 1.0, False
        )
    assert st == SensorState.HEALTHY
    assert att == 0
