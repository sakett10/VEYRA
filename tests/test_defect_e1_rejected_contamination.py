"""Regression tests for DEFECT-E1: rejected-value & fallback lifecycle isolation."""

from __future__ import annotations

import json

import numpy as np

from dashboard.state import load_veyra_system
from dashboard.views.evidence_audit import _classify_provenance_kind
from dashboard.views.recovery_studio import apply_controlled_demo_fault
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.intelligence.provenance import build_forensic_decision_traces
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.product.explanations import (
    SensorDisplayStatus,
    build_sensor_explanations,
    explanations_to_json,
)
from veyra.unified_pipeline import DecisionState


def test_e1_reject_never_contaminates_accepted_fusion_or_diagnosis() -> None:
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    test_df = sys_obj["test_df"]

    res = ra.run(test_df, include_provenance=True)
    assert res.gated_fused_means is not None
    assert res.median_fallback_mask is not None
    assert int(res.fused_means.isna().sum().sum()) == 0

    rej_mask = res.gate_decisions == "REJECT"
    assert int(rej_mask.sum().sum()) > 0
    assert (res.median_fallback_mask[rej_mask]).all().all()
    assert res.gated_fused_means[rej_mask].isna().all().all()
    assert res.gated_reconstructed_means[rej_mask].isna().all().all()

    # Cycles containing any REJECT must never claim unconditional SUPPORTED diagnosis
    rows_with_reject = rej_mask.any(axis=1)
    for target in EQUIPMENT_TARGETS:
        states = res.diagnosis_decision_states.loc[rows_with_reject, target]
        assert not (states == str(DecisionState.SUPPORTED)).any()

    # Accepted reconstructions and legitimate healthy observations remain intact
    acc_mask = res.gate_decisions.isin(["ACCEPT", "DEGRADED"]).to_numpy(dtype=bool)
    assert np.isfinite(res.gated_fused_means.to_numpy(dtype=np.float64)[acc_mask]).all()
    np.testing.assert_allclose(
        res.gated_fused_means.to_numpy(dtype=np.float64)[acc_mask],
        res.reconstructed_means.to_numpy(dtype=np.float64)[acc_mask],
    )
    obs_mask = res.gate_decisions == "OBSERVED"
    for ch in PHYSICAL_CHANNELS:
        ch_obs = obs_mask[ch].to_numpy(dtype=bool)
        np.testing.assert_allclose(
            res.gated_fused_means.loc[ch_obs, ch].to_numpy(dtype=np.float64),
            test_df.loc[ch_obs, f"{ch}_mean"].to_numpy(dtype=np.float64),
        )


def test_e1_outage_reject_withholds_intervals_and_abstains_diagnosis() -> None:
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    scales = sys_obj["scales"]
    base = sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()

    outage = base.copy()
    for ch in ("PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1", "FS2"):
        outage, _ = apply_controlled_demo_fault(
            outage, ch, "Missing", 2.5, float(scales[ch]), raw_waveform=np.full(10, np.nan)
        )
        for m in MISSINGNESS_FEATURE_NAMES:
            outage[f"{ch}_{m}"] = 1.0

    res = ra.run(outage, include_provenance=True)
    assert res.gated_fused_means is not None
    assert res.median_fallback_mask is not None
    assert int((res.gate_decisions.iloc[0] == "REJECT").sum()) >= 8

    # Downstream diagnosis must abstain across all equipment targets
    assert res.diagnosis_abstain.iloc[0].all()
    for target in EQUIPMENT_TARGETS:
        assert res.diagnosis_decision_states[target].iloc[0] == str(
            DecisionState.INSUFFICIENT_EVIDENCE
        )

    # Provenance records must explicitly label REJECTED + fallback + null accepted_value
    ps2_prov = [r for r in res.provenance_records if r["sensor"] == "PS2"][0]
    assert ps2_prov["value_lifecycle"] == "REJECTED"
    assert ps2_prov["median_fallback_used"] is True
    assert ps2_prov["accepted_value"] is None
    assert ps2_prov["reconstruction_method"] == "rejected_train_median_fallback"

    # Explanations & JSON export withhold reconstructed_value, intervals & method on REJECT
    exps = build_sensor_explanations(outage, res, row_pos=0)
    by_ch = {e.sensor_identity: e for e in exps}
    for rej_ch in ("PS2", "PS3"):
        e = by_ch[rej_ch]
        assert e.gate_decision == "REJECT"
        assert e.decision_state == str(DecisionState.RECONSTRUCTION_REJECTED)
        assert e.value_lifecycle == "REJECTED"
        assert _classify_provenance_kind(e) == "REJECTED"
        assert e.detected_status in (
            str(SensorDisplayStatus.INSUFFICIENT_EVIDENCE),
            str(SensorDisplayStatus.REJECTED),
        )
        assert e.reconstruction_available is False
        assert e.reconstructed_value is None
        assert e.uncertainty_lower is None
        assert e.uncertainty_upper is None
        assert e.uncertainty_width is None
        assert e.reconstruction_method == "NONE_REJECTED"

    # Forensic provenance builder also withholds intervals on REJECT
    forensic = {
        r.target_sensor: r for r in build_forensic_decision_traces(outage, res)
    }
    assert forensic["PS2"].reconstructed_value is None
    assert forensic["PS2"].uncertainty_lower is None
    assert forensic["PS2"].uncertainty_upper is None
    assert forensic["PS2"].uncertainty_width is None
    assert forensic["PS2"].selected_reconstruction_expert == "NONE_REJECTED"

    parsed = json.loads(explanations_to_json(exps))
    ps2_json = [item for item in parsed if item["sensor_identity"] == "PS2"][0]
    assert ps2_json["reconstructed_value"] is None
    assert ps2_json["uncertainty_lower"] is None
    assert ps2_json["reconstruction_method"] == "NONE_REJECTED"
