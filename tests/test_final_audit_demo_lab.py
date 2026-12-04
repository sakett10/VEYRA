"""Regression & validation tests for Phase 4 Demonstration Lab remediations (DEF-001..DEF-004)."""

from __future__ import annotations

import numpy as np

from dashboard.state import load_veyra_system
from dashboard.views.demonstration_lab import (
    DEMO_FAULT_FAMILIES,
    WALKTHROUGH_PREFIX_LEN,
    apply_controlled_demo_fault,
)
from veyra.ra_egcr import SequentialRecoveryMonitor


def test_def001_demo_waveform_fault_injection_is_physically_consistent_and_detected() -> None:
    """Verify all 8 Demo Lab Mode 2 fault families perturb PS1 consistently and are detected."""
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    scales = sys_obj["scales"]
    base_row = sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()

    for family in DEMO_FAULT_FAMILIES:
        pert_row, meta = apply_controlled_demo_fault(
            base_row, "PS1", family, 2.5, float(scales["PS1"])
        )
        assert meta["used_raw_waveform"] is True

        # Verify physical consistency of summary statistics when finite
        if family != "Missing":
            lo = float(pert_row["PS1_min"].iloc[0])
            hi = float(pert_row["PS1_max"].iloc[0])
            mu = float(pert_row["PS1_mean"].iloc[0])
            sd = float(pert_row["PS1_std"].iloc[0])
            assert lo - 1e-9 <= mu <= hi + 1e-9, f"{family}: mean {mu} outside [{lo}, {hi}]"
            assert sd >= 0.0
            if family == "Freeze (zero variance)":
                assert sd == 0.0
                assert float(pert_row["PS1_half_delta"].iloc[0]) == 0.0
                assert float(pert_row["PS1_diff1_std"].iloc[0]) == 0.0

        res = ra.run(pert_row, include_provenance=False)
        assert int(res.detector_masks["PS1"].iloc[0]) == 1, f"PS1 not detected under {family}"
        assert "PS1" in res.uncertainty_intervals
        # Ground truth covered inside 90% conformal interval on held-out cycle 384
        iv = res.uncertainty_intervals["PS1"]
        assert float(iv["lower"][0]) <= meta["original_mean"] <= float(iv["upper"][0])


def test_def003_walkthrough_steps_align_with_real_recovery_episode_milestones() -> None:
    """Verify Mode 1 10-step walkthrough prefixes match baseline -> fault -> recovering -> HEALTHY."""
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    ep_test = sys_obj["episodes_df"][sys_obj["episodes_df"]["split"] == "test"]
    ep_id = sorted(ep_test["episode_id"].unique().tolist())[0]
    ep_sub = ep_test[ep_test["episode_id"] == ep_id].sort_values("episode_step").reset_index(drop=True)
    target_ch = str(ep_sub["target_sensor"].iloc[0])

    # Step 1: clean baseline
    r1, t1 = ra.run_sequence(ep_sub.iloc[: WALKTHROUGH_PREFIX_LEN[1]], monitor=SequentialRecoveryMonitor())
    assert int(r1.detector_masks[target_ch].sum()) == 0
    assert t1[t1["sensor"] == target_ch]["sensor_state"].iloc[-1] == "HEALTHY"

    # Step 2: fault injected & quarantined
    r2, t2 = ra.run_sequence(ep_sub.iloc[: WALKTHROUGH_PREFIX_LEN[2]], monitor=SequentialRecoveryMonitor())
    assert int(r2.detector_masks[target_ch].iloc[-1]) == 1
    assert t2[t2["sensor"] == target_ch]["sensor_state"].iloc[-1] == "QUARANTINED"

    # Step 9: recovering dwell
    _, t9 = ra.run_sequence(ep_sub.iloc[: WALKTHROUGH_PREFIX_LEN[9]], monitor=SequentialRecoveryMonitor())
    assert t9[t9["sensor"] == target_ch]["sensor_state"].iloc[-1] == "RECOVERING"

    # Step 10: verified readmission to HEALTHY
    _, t10 = ra.run_sequence(ep_sub.iloc[: WALKTHROUGH_PREFIX_LEN[10]], monitor=SequentialRecoveryMonitor())
    assert t10[t10["sensor"] == target_ch]["sensor_state"].iloc[-1] == "HEALTHY"


def test_def001_feature_fallback_remains_physically_consistent() -> None:
    """Verify fallback path (when raw_waveform is empty/unavailable) maintains physical invariants."""
    sys_obj = load_veyra_system()
    scales = sys_obj["scales"]
    base_row = sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()
    base_no_parent = base_row.drop(columns=["parent_cycle_index"])

    for family in DEMO_FAULT_FAMILIES:
        pert_row, meta = apply_controlled_demo_fault(
            base_no_parent, "PS1", family, 2.5, float(scales["PS1"]), raw_waveform=None
        )
        assert meta["used_raw_waveform"] is False
        if family != "Missing":
            lo = float(pert_row["PS1_min"].iloc[0])
            hi = float(pert_row["PS1_max"].iloc[0])
            mu = float(pert_row["PS1_mean"].iloc[0])
            assert lo - 1e-9 <= mu <= hi + 1e-9, f"Fallback {family}: {mu} outside [{lo}, {hi}]"
            if family == "Freeze (zero variance)":
                assert float(pert_row["PS1_half_delta"].iloc[0]) == 0.0
        else:
            assert np.isnan(float(pert_row["PS1_mean"].iloc[0]))
            assert float(pert_row["PS1_missing_fraction"].iloc[0]) == 1.0
