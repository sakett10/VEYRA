"""P26 unit tests for 7-state trust lifecycle, evidence acquisition, and forensic provenance."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.intelligence import (
    ActiveEvidenceAcquisitionEngine,
    DynamicSensorTrustManager,
    TrustLifecycleState,
    build_forensic_decision_traces,
)
from veyra.ra_egcr import RAEGCRPipeline


def test_trust_lifecycle_7_state_transitions_and_oscillation_guard() -> None:
    mgr = DynamicSensorTrustManager(required_clean_cycles=3, ewma_thresh=0.85)
    state = TrustLifecycleState.HEALTHY
    streak, ewma, att = 0, 0.0, 0

    # 1. HEALTHY -> SUSPECT -> DEGRADED -> QUARANTINED
    r1 = mgr.step(state, streak, ewma, att, 0.30, False, 10.0, 10.0, 1.0)
    assert r1.new_state == TrustLifecycleState.SUSPECT
    r2 = mgr.step(
        r1.new_state,
        r1.clean_streak,
        r1.ewma_res,
        r1.recovery_attempts,
        0.45,
        False,
        10.0,
        10.0,
        1.0,
    )
    assert r2.new_state == TrustLifecycleState.DEGRADED
    r3 = mgr.step(
        r2.new_state,
        r2.clean_streak,
        r2.ewma_res,
        r2.recovery_attempts,
        0.80,
        False,
        12.0,
        10.0,
        1.0,
    )
    assert r3.new_state == TrustLifecycleState.QUARANTINED

    # 2. QUARANTINED -> RECOVERING -> VALIDATED -> HEALTHY
    r4 = mgr.step(TrustLifecycleState.QUARANTINED, 0, 0.2, 0, 0.05, False, 10.0, 10.0, 1.0)
    assert r4.new_state == TrustLifecycleState.RECOVERING and r4.clean_streak == 1
    r5 = mgr.step(
        r4.new_state,
        r4.clean_streak,
        r4.ewma_res,
        r4.recovery_attempts,
        0.05,
        False,
        10.0,
        10.0,
        1.0,
    )
    assert r5.new_state == TrustLifecycleState.RECOVERING and r5.clean_streak == 2
    r6 = mgr.step(
        r5.new_state,
        r5.clean_streak,
        r5.ewma_res,
        r5.recovery_attempts,
        0.05,
        False,
        10.0,
        10.0,
        1.0,
    )
    assert r6.new_state == TrustLifecycleState.VALIDATED
    r7 = mgr.step(
        r6.new_state,
        r6.clean_streak,
        r6.ewma_res,
        r6.recovery_attempts,
        0.05,
        False,
        10.0,
        10.0,
        1.0,
    )
    assert r7.new_state == TrustLifecycleState.HEALTHY

    # 3. Validation failure during VALIDATED returns to QUARANTINED and increments attempts
    r_fail = mgr.step(TrustLifecycleState.VALIDATED, 3, 0.1, 0, 0.05, False, 15.0, 10.0, 1.0)
    assert r_fail.new_state == TrustLifecycleState.QUARANTINED
    assert r_fail.recovery_attempts == 1

    # 4. Insufficient independent evidence forces QUARANTINED
    r_ins = mgr.step(
        TrustLifecycleState.RECOVERING,
        2,
        0.1,
        0,
        0.05,
        False,
        10.0,
        10.0,
        1.0,
        n_healthy_cross_modal=0,
    )
    assert r_ins.new_state == TrustLifecycleState.QUARANTINED


def test_evidence_acquisition_and_forensic_provenance() -> None:
    rng = np.random.default_rng(20261201)
    n_tr, n_va = 80, 30

    def _mk(n: int, start: int, groups: np.ndarray) -> pd.DataFrame:
        d = {
            f"{ch}_{s}": rng.normal(10.0, 1.0, n)
            for ch in PHYSICAL_CHANNELS
            for s in CYCLE_FEATURE_SUFFIXES
        }
        out = pd.DataFrame(d)
        out["cycle_index"] = np.arange(start, start + n)
        out["parent_cycle_index"] = np.arange(start, start + n)
        out["group_id"] = groups
        out["cooler"] = np.where(groups % 2 == 0, 100, 20)
        out["valve"] = 100
        out["pump"] = 0
        out["accumulator"] = 130
        out["fault_type"] = "healthy"
        for ch in PHYSICAL_CHANNELS:
            out[f"fault_mask_{ch}"] = 0
        return out

    train_df = _mk(n_tr, 0, np.repeat([0, 1, 2, 3], 20))
    train_f = train_df.iloc[:24].copy()
    train_f["cycle_index"] = np.arange(n_tr + 2 * n_va, n_tr + 2 * n_va + 24)
    train_f["fault_type"] = "missing_random"
    for ch in ("PS1", "PS2", "PS3"):
        for s in CYCLE_FEATURE_SUFFIXES:
            train_f[f"{ch}_{s}"] = np.nan
        train_f[f"fault_mask_{ch}"] = 1
    train_all = pd.concat([train_df, train_f], ignore_index=True)

    val_df = _mk(n_va, n_tr, np.repeat([4, 5], 15))
    # Inject a few missing faults in val_df so calibration has samples
    val_f = val_df.copy()
    val_f["cycle_index"] = np.arange(n_tr + n_va, n_tr + 2 * n_va)
    val_f["fault_type"] = "missing_random"
    for ch in PHYSICAL_CHANNELS:
        for s in CYCLE_FEATURE_SUFFIXES:
            val_f.loc[val_f.index[:4], f"{ch}_{s}"] = np.nan
        val_f.loc[val_f.index[:4], f"fault_mask_{ch}"] = 1
    val_all = pd.concat([val_df, val_f], ignore_index=True)
    clean_df = pd.concat([train_df, val_df], ignore_index=True)
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    pipe = RAEGCRPipeline(channel_scales=scales, cv_splits=2).fit(
        train_all, val_all, clean_df, calibrate_thresholds=False
    )
    test_row = val_df.iloc[:1].copy()
    for ch in ("PS1", "PS2", "PS3"):
        for s in CYCLE_FEATURE_SUFFIXES:
            test_row[f"{ch}_{s}"] = np.nan
    res = pipe.run(test_row, include_provenance=False)
    traces = build_forensic_decision_traces(test_row, res)
    assert len(traces) == len(PHYSICAL_CHANNELS)
    ps1_rec = [t for t in traces if t.target_sensor == "PS1"][0]
    assert ps1_rec.detected_fault_type == "MISSING"
    assert ps1_rec.decision_id.startswith("C")
    assert "PS2" in ps1_rec.rejected_evidence

    acq = ActiveEvidenceAcquisitionEngine(
        pipe.reconstructor_,
        pipe.uncertainty_,
        pipe.regime_estimator_,
        scales,
        pipe.train_medians_,
    )
    rec = acq.recommend(test_row, res.detector_masks.iloc[0], "PS1")
    assert rec["recommended_sensor"] in ("PS2", "PS3")
