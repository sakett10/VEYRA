"""Regression tests for DEFECT-B1: sequential recovery lifecycle & product integration."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from dashboard.state import load_veyra_system, run_analysis_into_state
from dashboard.views.recovery_studio import apply_controlled_demo_fault
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.product.explanations import SensorEvidenceState, build_sensor_explanations
from veyra.ra_egcr.recovery import SequentialRecoveryMonitor
from veyra.reliability.recovery import SensorState
from veyra.unified_pipeline import DecisionState


def test_b1_state_machine_full_lifecycle_failed_recovery_and_escalation() -> None:
    mon = SequentialRecoveryMonitor(required_clean_cycles=3, max_escalation=3)
    st, streak, ewma, att = SensorState.HEALTHY, 0, 0.0, 0

    # 1. NORMAL -> DEGRADED -> QUARANTINED
    st, streak, ewma, att = mon.step(st, streak, ewma, att, 0.40, False, 150.0, 150.0, 1.0)
    assert st == SensorState.DEGRADED
    st, streak, ewma, att = mon.step(st, streak, ewma, att, 0.85, False, 175.0, 150.0, 1.0)
    assert st == SensorState.QUARANTINED

    # 2. Failed recovery: relapse while RECOVERING increments recovery_attempts & escalates dwell
    st, streak, ewma, att = mon.step(st, streak, ewma, att, 0.05, False, 150.2, 150.0, 1.0)
    assert st == SensorState.RECOVERING and streak == 1
    st, streak, ewma, att = mon.step(st, streak, ewma, att, 0.75, False, 165.0, 150.0, 1.0)
    assert st == SensorState.QUARANTINED and streak == 0 and att == 1

    # 3. Insufficient evidence (gate_rejected=True) prevents unsafe reintegration even when clean
    st, streak, ewma, att = mon.step(
        st, streak, ewma, att, 0.02, False, 150.0, 150.0, 1.0, gate_rejected=True
    )
    assert st == SensorState.QUARANTINED and streak == 0

    # 4. Successful reintegration requires escalated 3 + 1 = 4 clean cycles
    for expected_streak in (1, 2, 3):
        st, streak, ewma, att = mon.step(st, streak, ewma, att, 0.02, False, 150.1, 150.0, 1.0)
        assert st == SensorState.RECOVERING
        assert streak == expected_streak
    st, streak, ewma, att = mon.step(st, streak, ewma, att, 0.02, False, 150.0, 150.0, 1.0)
    assert st == SensorState.HEALTHY and streak == 4


def test_b1_product_workflow_run_sequence_holdover_and_reintegration() -> None:
    sys_obj = load_veyra_system()
    ep_test = sys_obj["episodes_df"][sys_obj["episodes_df"]["split"] == "test"]
    ep_id = sorted(ep_test["episode_id"].unique().tolist())[0]
    ep_sub = (
        ep_test[ep_test["episode_id"] == ep_id]
        .sort_values("episode_step")
        .reset_index(drop=True)
    )
    target_ch = str(ep_sub["target_sensor"].iloc[0])
    orig_obs = ep_sub[f"{target_ch}_mean"].to_numpy(dtype=np.float64).copy()

    store: dict[str, Any] = {}
    payload = run_analysis_into_state(
        sys_obj,
        ep_sub,
        {"dataset_or_upload_id": f"seq_{ep_id}"},
        uploaded_sensors=list(PHYSICAL_CHANNELS),
        source_signature="b1_ep_test",
        state_store=store,
    )
    assert payload is not None
    res = payload["res"]
    trace = payload["recovery_trace"]
    assert res.recovery_states is not None
    assert trace is not None and not trace.empty

    # Original observations in feature_df & provenance records must remain untouched
    np.testing.assert_allclose(
        ep_sub[f"{target_ch}_mean"].to_numpy(dtype=np.float64),
        orig_obs,
        equal_nan=True,
    )

    ch_states = res.recovery_states[target_ch].tolist()
    assert "QUARANTINED" in ch_states
    assert "RECOVERING" in ch_states
    assert ch_states[-1] == "HEALTHY"
    ch_trace = trace[trace["sensor"] == target_ch].reset_index(drop=True)
    assert bool(ch_trace["recovery_validated"].any())

    # On holdover RECOVERING step (detector_masks == 0), sensor must NOT be trusted prematurely
    rec_positions = [i for i, s in enumerate(ch_states) if s == "RECOVERING"]
    pos_r = rec_positions[0]
    assert int(res.detector_masks.loc[pos_r, target_ch]) == 0
    assert float(res.reliability_scores.loc[pos_r, target_ch]) <= 0.50
    assert str(res.sensor_decision_states.loc[pos_r, target_ch]) == str(
        DecisionState.SENSOR_RECOVERY_PENDING
    )
    assert target_ch in res.holdover_uncertainty_intervals
    assert pos_r in res.holdover_uncertainty_intervals[target_ch]

    rec_map = {str(k): str(v) for k, v in res.recovery_states.iloc[pos_r].to_dict().items()}
    exps_r = build_sensor_explanations(
        ep_sub, res, row_pos=pos_r, recovery_states=rec_map
    )
    e_tgt = [e for e in exps_r if e.sensor_identity == target_ch][0]
    assert e_tgt.evidence_state == str(SensorEvidenceState.PRESENT_AND_SUSPECT)
    assert e_tgt.recovery_state == "RECOVERING"
    assert e_tgt.reconstruction_available is True
    assert e_tgt.reconstruction_method == "RA_EGCR_MultiPathway_Holdover"
    assert e_tgt.value_lifecycle == "RECONSTRUCTED"


def test_b1_multi_sensor_failure_and_outage_blocks_unsafe_reintegration() -> None:
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    scales = sys_obj["scales"]
    healthy = sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()

    # Construct 5-step synthetic sequence:
    # 5-step synthetic seq: 0 clean, 1-2 PS1+TS1 fault, 3 8-ch outage -> REJECT, 4 clean peers
    steps = []
    for s in range(5):
        row = healthy.copy()
        row.index = [s]
        if s in (1, 2):
            for ch in ("PS1", "TS1"):
                row, _ = apply_controlled_demo_fault(
                    row, ch, "Missing", 2.5, float(scales[ch]), raw_waveform=np.full(10, np.nan)
                )
                for m in MISSINGNESS_FEATURE_NAMES:
                    row[f"{ch}_{m}"] = 1.0
        elif s == 3:
            # PS1 returns physically, while 8 peer sensors fail -> insufficient cross-modal evidence
            for ch in ("PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1", "FS2"):
                row, _ = apply_controlled_demo_fault(
                    row, ch, "Missing", 2.5, float(scales[ch]), raw_waveform=np.full(10, np.nan)
                )
                for m in MISSINGNESS_FEATURE_NAMES:
                    row[f"{ch}_{m}"] = 1.0
        steps.append(row)

    seq_df = pd.concat(steps)
    seq_res, _ = ra.run_sequence(seq_df, monitor=SequentialRecoveryMonitor(required_clean_cycles=3))
    assert seq_res.recovery_states is not None
    # At step 3 outage, PS1 cannot validate recovery via REJECTED EvidenceGate and stays QUARANTINED
    assert seq_res.recovery_states.loc[3, "PS1"] == "QUARANTINED"
    assert seq_res.gate_decisions.loc[3, "PS1"] == "REJECT"
    assert np.isnan(float(seq_res.gated_reconstructed_means.loc[3, "PS1"]))
    assert bool(seq_res.median_fallback_mask.loc[3, "PS1"])
    assert bool(seq_res.diagnosis_abstain.iloc[3].all())
    # At step 4, PS1 begins RECOVERING (streak=1 < 3) and must NOT skip directly to HEALTHY
    assert seq_res.recovery_states.loc[4, "PS1"] == "RECOVERING"
