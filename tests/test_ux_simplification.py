"""UX Simplification & Product Clarity Tests (3-page primary nav + Advanced Laboratory)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from streamlit.testing.v1 import AppTest

from dashboard.state import load_veyra_system, run_analysis_into_state
from dashboard.views.recovery_studio import apply_controlled_demo_fault
from src.veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.data.constants import PHYSICAL_CHANNELS

ROOT = Path(__file__).resolve().parents[1]


def test_ux_3page_navigation_and_overview_educational_section() -> None:
    """Verify 3 primary nav items, expandable Advanced Laboratory, single CTA & How VEYRA works."""
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=150)
    at.run(timeout=150)
    assert not at.exception and not at.error

    # Primary navigation has exactly 3 items; specialist workspaces have 4 tools + the primary reset
    assert list(at.sidebar.radio[0].options) == ["Overview", "Analyze", "Results & Explanation"]
    assert list(at.sidebar.radio[1].options) == [
        "Primary workflow",
        "Sensor Intelligence",
        "Recovery Studio",
        "Evidence Audit",
        "Model Validation",
    ]

    # Overview has no dense tables, has single primary CTA, and renders 7-stage How VEYRA works
    assert len(at.dataframe) == 0
    ov_ctas = [b for b in at.button if b.key == "ov_primary_cta"]
    assert len(ov_ctas) == 1
    subheader_text = " ".join(s.value for s in at.subheader)
    md_text = " ".join(m.value for m in at.markdown)
    assert "How VEYRA works" in subheader_text
    assert "Four ideas at a glance:" in md_text
    assert "7. Sequential recovery" in md_text

    # Clicking primary CTA navigates to Analyze
    ov_ctas[0].click().run(timeout=60)
    assert not at.exception and not at.error
    assert at.sidebar.radio[0].value == "Analyze"

    # Analyze shows 4 numbered steps
    analyze_md = " ".join(m.value for m in at.markdown)
    for step_prefix in (
        "1. Select dataset",
        "2. Validate sensors",
        "3. Execute analysis",
        "4. Inspect results",
    ):
        assert step_prefix in analyze_md


def test_ux_results_explanation_table_and_provenance_labels() -> None:
    """Verify Results & Explanation renders 14-sensor table and strict provenance separation."""
    system = load_veyra_system()
    healthy = (
        system["test_df"][system["test_df"]["fault_type"] == "healthy"]
        .iloc[[0]]
        .copy()
        .reset_index(drop=True)
    )
    # Inject a Missing fault on PS1 so VEYRA must detect & reconstruct/gate it
    faulted, _ = apply_controlled_demo_fault(
        healthy.copy(),
        "PS1",
        "Missing",
        2.5,
        float(system["scales"]["PS1"]),
        raw_waveform=np.full(10, np.nan),
    )
    for m in MISSINGNESS_FEATURE_NAMES:
        if f"PS1_{m}" in faulted.columns:
            faulted[f"PS1_{m}"] = 1.0

    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=150)
    at.run(timeout=150)

    store = dict(at.session_state.to_dict()) if hasattr(at.session_state, "to_dict") else {}
    payload = run_analysis_into_state(
        system,
        faulted,
        {"dataset_or_upload_id": "ux_provenance_check"},
        uploaded_sensors=list(PHYSICAL_CHANNELS),
        source_signature="ux_prov_sig",
        state_store=store,
    )
    assert payload is not None
    at.session_state["veyra_staged"] = {
        "source_signature": "ux_prov_sig",
        "source_type": "uci_sample",
        "dataset_name": "ux_provenance_check",
        "raw_df": faulted,
        "meta": {"dataset_or_upload_id": "ux_provenance_check"},
        "uploaded_sensors": list(PHYSICAL_CHANNELS),
        "invalid_sensors": [],
    }
    at.session_state["veyra_analysis"] = payload
    at.session_state["veyra_exec_state"] = "Completed"

    at.sidebar.radio[0].set_value("Results & Explanation").run(timeout=60)
    assert not at.exception and not at.error

    # Verify readable 14-sensor dataframe columns
    assert len(at.dataframe) >= 1
    df = at.dataframe[0].value
    assert list(df.columns) == [
        "Sensor Name",
        "Modality",
        "Detection Status",
        "Operational Trust",
        "Raw Reliability Weight",
        "Recovery State",
        "Reconstruction Status",
        "Uncertainty",
        "EvidenceGate Decision",
    ]
    assert len(df) == len(PHYSICAL_CHANNELS)

    # Verify strict provenance separation: observed sensors stay Observed, PS1 is not labeled Observed
    ps1_row = df[df["Sensor Name"].str.startswith("PS1")].iloc[0]
    assert ps1_row["Reconstruction Status"] != "Observed (Direct)"
    assert "High Trust" not in ps1_row["Raw Reliability Weight"]
    assert ps1_row["EvidenceGate Decision"] in (
        "ACCEPT (Cross-Sensor Estimate Permitted)",
        "DEGRADED (Cross-Sensor Estimate — Reduced Trust)",
        "REJECT (Cross-Sensor Estimate Withheld)",
        "UNAVAILABLE (Skipped)",
    )

    # Switch to Advanced Laboratory -> Recovery Studio and back to Overview cleanly
    at.sidebar.radio[1].set_value("Recovery Studio").run(timeout=60)
    assert not at.exception and not at.error
    at.sidebar.radio[0].set_value("Overview").run(timeout=60)
    assert not at.exception and not at.error
    assert at.sidebar.radio[1].value == "Primary workflow"


def test_results_consistency_formatting_all_six_scenarios() -> None:
    """Regression tests for the 6 Results & Explanation consistency and provenance scenarios."""
    from dashboard.views.results_explanation import (
        _detection_label,
        _gate_plain_label,
        _operational_trust_label,
        _raw_reliability_label,
        _reconstruction_status_label,
    )
    from veyra.product.explanations import SensorExplanationRecord, build_sensor_explanations

    def _rec(**kw: Any) -> SensorExplanationRecord:
        base: dict[str, Any] = {
            "sensor_identity": "TS3",
            "physical_modality": "temperature",
            "unit": "°C",
            "original_observed_value": 42.183,
            "detected_status": "INFERRED",
            "fault_hypothesis": "Cross-modal anomaly",
            "reliability_estimate": 1.0,
            "supporting_evidence": [],
            "conflicting_evidence": [],
            "reconstruction_available": True,
            "reconstructed_value": 42.183,
            "uncertainty_lower": 41.0,
            "uncertainty_upper": 43.3,
            "uncertainty_width": 2.3,
            "decision_state": "ACCEPT",
            "recovery_state": "QUARANTINED",
            "justification": "Cross-modal reconstruction accepted.",
            "reconstruction_method": "RA_EGCR_MultiPathway",
            "abstention_reason": None,
            "model_version": "VEYRA-RA-EGCR-P29",
            "calibration_version": "val-dedup-detector-v1",
            "evidence_state": "PRESENT_AND_QUARANTINED",
            "gate_decision": "ACCEPT",
            "value_lifecycle": "RECONSTRUCTED",
        }
        base.update(kw)
        return SensorExplanationRecord(**base)

    # 1. Flagged sensor with accepted reconstruction
    r1 = _rec(sensor_identity="TS3", recovery_state="QUARANTINED", gate_decision="ACCEPT")
    assert _detection_label(r1) == "Flagged Fault"
    assert _operational_trust_label(r1) == "Restricted (Quarantined)"
    assert _gate_plain_label(r1) == "ACCEPT (Cross-Sensor Estimate Permitted)"
    assert _reconstruction_status_label(r1, is_fallback=False) == "RECONSTRUCTED (42.183 °C)"

    # 2. Quarantined sensor with reliability score 1.0 -> NEVER labeled High Trust
    r2 = _rec(sensor_identity="PS6", physical_modality="pressure", unit="bar", reliability_estimate=1.0)
    assert _operational_trust_label(r2) == "Restricted (Quarantined)"
    raw_lbl = _raw_reliability_label(r2, is_fallback=False)
    assert raw_lbl == "1.000 (Post-recon weight; sensor restricted)"
    assert "High Trust" not in raw_lbl

    # 3. Rejected reconstruction with median fallback -> never exposed as reconstructed
    r3 = _rec(
        decision_state="REJECT",
        gate_decision="REJECT",
        reconstruction_available=False,
        reconstructed_value=None,
        value_lifecycle="REJECTED",
    )
    assert _reconstruction_status_label(r3, is_fallback=True) == "REJECTED (MEDIAN FALLBACK internal only — value withheld)"
    assert _gate_plain_label(r3) == "REJECT (Cross-Sensor Estimate Withheld)"
    assert _raw_reliability_label(r3, is_fallback=True) == "1.000 (Withheld / fallback)"

    # 4. Unavailable sensor with no permitted reconstruction (distinct from REJECTED)
    r4 = _rec(
        evidence_state="MISSING_FROM_UPLOAD",
        detected_status="MISSING",
        reliability_estimate=None,
        reconstruction_available=False,
        reconstructed_value=None,
        gate_decision="NOT_UPLOADED",
        decision_state="NOT_UPLOADED",
        recovery_state="UNAVAILABLE",
        value_lifecycle="UNAVAILABLE",
    )
    assert _reconstruction_status_label(r4, is_fallback=False) == "UNAVAILABLE (not in input)"
    assert _gate_plain_label(r4) == "UNAVAILABLE (Skipped)"
    assert _operational_trust_label(r4) == "Unavailable"

    # 5. Inferred holdover during recovery
    r5 = _rec(
        evidence_state="PRESENT_AND_SUSPECT",
        detected_status="OBSERVED",
        recovery_state="RECOVERING",
        reconstruction_method="RA_EGCR_MultiPathway_Holdover",
        reconstruction_available=True,
        reconstructed_value=41.950,
    )
    assert _reconstruction_status_label(r5, is_fallback=False) == "INFERRED (Holdover: 41.950 °C)"

    # 6. Detector score vs threshold explanation uses unitless probability, never physical bar vs tau_c
    system = load_veyra_system()
    ra = system["ra_egcr"]
    healthy = system["test_df"][system["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()
    healthy["PS4_mean"] = 10.203
    res = ra.run(healthy, include_provenance=False)
    res.detector_masks.loc[healthy.index[0], "PS4"] = 0
    res.detector_probs.loc[healthy.index[0], "PS4"] = 0.012
    exps = build_sensor_explanations(
        healthy,
        res,
        row_pos=0,
        recovery_states={"PS4": "QUARANTINED"},
        detector_thresholds={"PS4": 0.55},
    )
    ps4_exp = next(e for e in exps if e.sensor_identity == "PS4")
    assert "10.203 bar is below" not in ps4_exp.justification
    assert "detector anomaly score 0.012 (< single-cycle fault threshold 0.550)" in ps4_exp.justification


def test_phase4_auto_selection_override_deep_analysis_and_failure_handling() -> None:
    """Verify automatic selection reproducibility, manual override, 9-question audit, and failure handling."""
    from dashboard.state import get_execution_state, run_analysis_into_state
    from dashboard.views.analyze import _compute_automatic_selection
    from dashboard.views.results_explanation import build_deep_analysis_answers
    from veyra.product import explanations_to_csv, explanations_to_json

    system = load_veyra_system()
    healthy = (
        system["test_df"][system["test_df"]["fault_type"] == "healthy"]
        .iloc[[0]]
        .copy()
        .reset_index(drop=True)
    )
    faulted, _ = apply_controlled_demo_fault(
        healthy.copy(),
        "PS1",
        "Missing",
        2.5,
        float(system["scales"]["PS1"]),
        raw_waveform=np.full(10, np.nan),
    )
    for m in MISSINGNESS_FEATURE_NAMES:
        if f"PS1_{m}" in faulted.columns:
            faulted[f"PS1_{m}"] = 1.0

    staged = {
        "source_signature": "phase4_auto_sig",
        "source_type": "uci_sample",
        "dataset_name": "phase4_auto_ds",
        "raw_df": faulted,
        "uploaded_sensors": list(PHYSICAL_CHANNELS),
        "invalid_sensors": [],
    }
    store: dict[str, Any] = {"veyra_staged": staged}
    payload = run_analysis_into_state(
        system,
        faulted,
        {"dataset_or_upload_id": "phase4_auto_ds"},
        uploaded_sensors=list(PHYSICAL_CHANNELS),
        source_signature="phase4_auto_sig",
        state_store=store,
    )
    assert payload is not None

    # 1. Reproducible deterministic automatic selection
    sel_a = _compute_automatic_selection(staged, payload)
    sel_b = _compute_automatic_selection(staged, payload)
    assert sel_a == sel_b
    assert sel_a["auto_cycle"] == 0
    assert "PS1" in sel_a["auto_sensors"]
    assert any(ex["channel"] == "CE" for ex in sel_a["excluded_channels"])

    # 2. Manual override in AppTest preserves original automatic selection
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=150)
    at.run(timeout=150)
    at.session_state["veyra_staged"] = staged
    at.session_state["veyra_analysis"] = payload
    at.session_state["veyra_exec_state"] = "Completed"
    at.session_state["veyra_auto_selection"] = sel_a
    at.sidebar.radio[0].set_value("Analyze").run(timeout=60)
    assert not at.exception and not at.error
    analyze_md = " ".join(m.value for m in at.markdown)
    assert "Original Automatic Selection (Preserved)" in analyze_md

    # Override focus sensors in Analyze and inspect Results & Explanation A-G + 9-question audit
    [ms for ms in at.multiselect if ms.key == "an_override_sensors"][0].set_value(["FS1"]).run(timeout=60)
    assert at.session_state["veyra_auto_selection"]["auto_sensors"] == sel_a["auto_sensors"]
    at.sidebar.radio[0].set_value("Results & Explanation").run(timeout=60)
    assert not at.exception and not at.error
    res_md = " ".join(m.value for m in at.markdown)
    for sec in ("A. Detection", "B. Operational Trust", "C. Reconstruction", "D. Uncertainty", "E. EvidenceGate", "F. Recovery", "G. Provenance"):
        assert sec in res_md
    assert "1. What happened?" in res_md
    assert "9. What limitations remain?" in res_md

    # 3. 9-question helper covers ACCEPT and REJECT cleanly + provenance in exports
    exps = payload["exps"]
    ps1_exp = next(e for e in exps if e.sensor_identity == "PS1")
    qa = build_deep_analysis_answers(ps1_exp, p_fault=0.99, det_thresh=0.20, is_fallback=False)
    assert len(qa) == 9
    assert "`0.990` >= calibrated threshold `tau_c=0.200`" in qa[2][1]
    assert "PS1" in explanations_to_json(exps)
    assert "PS1" in explanations_to_csv(exps)

    # 4. Pipeline failure handling sets Failed state cleanly without stale analysis
    class _BrokenPipe:
        def run(self, *_a: Any, **_k: Any) -> Any:
            raise RuntimeError("Simulated pipeline failure")

    fail_sys = dict(system)
    fail_sys["ra_egcr"] = _BrokenPipe()
    fail_store: dict[str, Any] = {"veyra_staged": staged}
    out = run_analysis_into_state(
        fail_sys,
        faulted,
        {"dataset_or_upload_id": "phase4_auto_ds"},
        source_signature="phase4_auto_sig",
        state_store=fail_store,
    )
    assert out is None
    assert get_execution_state(fail_store) == "Failed"
    assert "veyra_analysis" not in fail_store


def test_recovery_trace_extraction_and_multicycle_results_rendering() -> None:
    """Regression test for recovery_trace types (None, empty/non-empty DataFrame, empty/non-empty list)."""
    import pandas as pd

    from dashboard.state import run_analysis_into_state
    from dashboard.views.results_explanation import _extract_sensor_recovery_trace

    assert _extract_sensor_recovery_trace(None, "TS3") == []
    assert _extract_sensor_recovery_trace(pd.DataFrame(), "TS3") == []
    assert _extract_sensor_recovery_trace([], "TS3") == []

    df_trace = pd.DataFrame(
        [
            {"step": 0, "sensor": "TS3", "sensor_state": "QUARANTINED", "clean_streak": 0},
            {"step": 1, "sensor": "TS3", "sensor_state": "RECOVERING", "clean_streak": 1},
            {"step": 0, "sensor": "PS1", "sensor_state": "HEALTHY", "clean_streak": 0},
        ]
    )
    res_df = _extract_sensor_recovery_trace(df_trace, "TS3")
    assert len(res_df) == 2
    assert res_df[-1]["sensor_state"] == "RECOVERING"
    assert res_df[-1]["clean_streak"] == 1

    list_trace = [
        {"step": 0, "sensor": "TS3", "sensor_state": "QUARANTINED", "clean_streak": 0},
        {"step": 0, "sensor": "PS1", "sensor_state": "HEALTHY", "clean_streak": 0},
    ]
    res_list = _extract_sensor_recovery_trace(list_trace, "TS3")
    assert len(res_list) == 1
    assert res_list[0]["sensor_state"] == "QUARANTINED"

    # End-to-end multi-cycle AppTest (len > 1 produces a DataFrame recovery_trace)
    system = load_veyra_system()
    seq_df = (
        system["test_df"][system["test_df"]["fault_type"] == "healthy"]
        .iloc[:3]
        .copy()
        .reset_index(drop=True)
    )
    faulted_1, _ = apply_controlled_demo_fault(
        seq_df.iloc[[1]].copy(),
        "TS3",
        "Missing",
        2.5,
        float(system["scales"]["TS3"]),
        raw_waveform=np.full(10, np.nan),
    )
    for m in MISSINGNESS_FEATURE_NAMES:
        if f"TS3_{m}" in faulted_1.columns:
            faulted_1[f"TS3_{m}"] = 1.0
    seq_df.iloc[1] = faulted_1.iloc[0]

    staged = {
        "source_signature": "rec_trace_df_sig",
        "source_type": "uci_sample",
        "dataset_name": "rec_trace_df_ds",
        "raw_df": seq_df,
        "uploaded_sensors": list(PHYSICAL_CHANNELS),
        "invalid_sensors": [],
    }
    store: dict[str, Any] = {"veyra_staged": staged}
    payload = run_analysis_into_state(
        system,
        seq_df,
        {"dataset_or_upload_id": "rec_trace_df_ds"},
        uploaded_sensors=list(PHYSICAL_CHANNELS),
        source_signature="rec_trace_df_sig",
        state_store=store,
    )
    assert payload is not None
    assert isinstance(payload["recovery_trace"], pd.DataFrame)

    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=150)
    at.run(timeout=150)
    at.session_state["veyra_staged"] = staged
    at.session_state["veyra_analysis"] = payload
    at.session_state["veyra_exec_state"] = "Completed"
    at.sidebar.radio[0].set_value("Results & Explanation").run(timeout=60)
    assert not at.exception and not at.error
    res_md = " ".join(m.value for m in at.markdown)
    assert "F. Recovery" in res_md
    assert "Faulty/unavailable channels: []" not in res_md


def test_structured_justification_isolated_ts3_and_multifault_explanations() -> None:
    """Cover scalar/structured justifications, isolated TS3 fault, and multi-sensor faults."""
    import pandas as pd

    from dashboard.views.results_explanation import (
        _format_structured_text,
        build_deep_analysis_answers,
    )
    from veyra.product.explanations import SensorExplanationRecord, build_sensor_explanations

    # 4 & 5. Scalar and structured justifications (DataFrame, Series, dict, list, None)
    assert _format_structured_text(None) == "None"
    assert _format_structured_text("Scalar justification text") == "Scalar justification text"
    assert _format_structured_text(pd.DataFrame()) == "None"
    assert "step=1" in _format_structured_text(pd.DataFrame([{"step": 1, "state": "QUARANTINED"}]))
    assert "score=0.99" in _format_structured_text(pd.Series({"score": 0.99, "tau": 0.50}))

    rec_struct = SensorExplanationRecord(
        sensor_identity="TS3",
        physical_modality="temperature",
        unit="°C",
        original_observed_value=42.18,
        detected_status="INFERRED",
        fault_hypothesis="Cross-modal anomaly",
        reliability_estimate=1.0,
        supporting_evidence=["13 consistent peers"],
        conflicting_evidence=[],
        reconstruction_available=True,
        reconstructed_value=42.18,
        uncertainty_lower=41.0,
        uncertainty_upper=43.3,
        uncertainty_width=2.3,
        decision_state="ACCEPT",
        recovery_state="QUARANTINED",
        justification=pd.DataFrame([{"check": "consistency", "status": "flagged"}]),  # type: ignore[arg-type]
        reconstruction_method="RA_EGCR_MultiPathway",
        abstention_reason=None,
        model_version="VEYRA-RA-EGCR-P29",
        calibration_version="val-dedup-detector-v1",
        evidence_state="PRESENT_AND_QUARANTINED",
        gate_decision="ACCEPT",
        value_lifecycle="RECONSTRUCTED",
    )
    qa_struct = build_deep_analysis_answers(rec_struct, p_fault=0.95, det_thresh=0.50, is_fallback=False)
    assert len(qa_struct) == 9
    assert "check=consistency" in qa_struct[6][1]

    # 6. Isolated TS3 fault: TS3 is NOT in supporting_evidence and conflict text clarifies isolated fault
    system = load_veyra_system()
    ra = system["ra_egcr"]
    healthy = system["test_df"][system["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()
    iso_df, _ = apply_controlled_demo_fault(
        healthy.copy(),
        "TS3",
        "Missing",
        2.5,
        float(system["scales"]["TS3"]),
        raw_waveform=np.full(10, np.nan),
    )
    for m in MISSINGNESS_FEATURE_NAMES:
        if f"TS3_{m}" in iso_df.columns:
            iso_df[f"TS3_{m}"] = 1.0
    res_iso = ra.run(iso_df, include_provenance=False)
    exps_iso = {e.sensor_identity: e for e in build_sensor_explanations(iso_df, res_iso, row_pos=0)}
    ts3_iso = exps_iso["TS3"]
    assert ts3_iso.evidence_state == "PRESENT_AND_QUARANTINED"
    assert "TS3" not in " ".join(ts3_iso.supporting_evidence)
    assert "none (isolated single-sensor fault)" in " ".join(ts3_iso.conflicting_evidence)

    # 7. Multiple faulty sensors (TS3 + PS1): PS1 appears in TS3's peer conflicts, not supporting_evidence
    multi_df, _ = apply_controlled_demo_fault(
        iso_df.copy(),
        "PS1",
        "Missing",
        2.5,
        float(system["scales"]["PS1"]),
        raw_waveform=np.full(10, np.nan),
    )
    for m in MISSINGNESS_FEATURE_NAMES:
        if f"PS1_{m}" in multi_df.columns:
            multi_df[f"PS1_{m}"] = 1.0
    res_multi = ra.run(multi_df, include_provenance=False)
    exps_multi = {e.sensor_identity: e for e in build_sensor_explanations(multi_df, res_multi, row_pos=0)}
    ts3_multi = exps_multi["TS3"]
    assert "PS1" in " ".join(ts3_multi.conflicting_evidence)
    assert "TS3" not in " ".join(ts3_multi.supporting_evidence)


def test_cycle_2204_consistency_csv_parity_and_recovery_dwell_cases() -> None:
    """Regression tests for Cycle 2204 provenance/trust separation, CSV parity, and recovery dwell."""
    import io

    import pandas as pd

    from dashboard.views.results_explanation import (
        _gate_plain_label,
        _operational_trust_label,
        _raw_reliability_label,
        _reconstruction_status_label,
    )
    from veyra.product.explanations import SensorExplanationRecord, explanations_to_csv
    from veyra.ra_egcr.recovery import SequentialRecoveryMonitor
    from veyra.reliability.recovery import SensorState

    def _mk(**kw: Any) -> SensorExplanationRecord:
        base: dict[str, Any] = {
            "sensor_identity": "PS6",
            "physical_modality": "pressure",
            "unit": "bar",
            "original_observed_value": 9.850,
            "detected_status": "OBSERVED",
            "fault_hypothesis": "Consistent",
            "reliability_estimate": 1.0,
            "supporting_evidence": [],
            "conflicting_evidence": [],
            "reconstruction_available": False,
            "reconstructed_value": None,
            "uncertainty_lower": None,
            "uncertainty_upper": None,
            "uncertainty_width": None,
            "decision_state": "OBSERVED",
            "recovery_state": "HEALTHY",
            "justification": "Direct observation.",
            "reconstruction_method": "DIRECT_OBSERVATION",
            "abstention_reason": None,
            "model_version": "VEYRA-RA-EGCR-P29",
            "calibration_version": "val-dedup-detector-v1",
            "evidence_state": "PRESENT_AND_HEALTHY",
            "gate_decision": "OBSERVED",
            "value_lifecycle": "OBSERVED",
        }
        base.update(kw)
        return SensorExplanationRecord(**base)

    # 1. Quarantined + observed + reliability 1.0 (Cycle 2204 PS6 / EPS1 pattern)
    q_obs = _mk(
        sensor_identity="PS6",
        detected_status="QUARANTINED",
        decision_state="SENSOR_UNRELIABLE",
        recovery_state="QUARANTINED",
        reliability_estimate=1.0,
        evidence_state="PRESENT_AND_QUARANTINED",
        gate_decision="OBSERVED",
        value_lifecycle="OBSERVED",
    )
    assert _operational_trust_label(q_obs) == "Restricted (Quarantined)"
    assert _gate_plain_label(q_obs) == "OBSERVED (Direct — No Recon Needed)"
    assert _reconstruction_status_label(q_obs, is_fallback=False) == "OBSERVED (9.850 bar)"
    assert _raw_reliability_label(q_obs, is_fallback=False) == "1.000 (Raw score; sensor quarantined)"

    # Verify CSV export preserves the exact same fields
    csv_df = pd.read_csv(io.StringIO(explanations_to_csv([q_obs])))
    assert csv_df.loc[0, "gate_decision"] == "OBSERVED"
    assert csv_df.loc[0, "value_lifecycle"] == "OBSERVED"
    assert csv_df.loc[0, "decision_state"] == "SENSOR_UNRELIABLE"
    assert csv_df.loc[0, "recovery_state"] == "QUARANTINED"

    # 2. Quarantined + rejected reconstruction
    q_rej = _mk(
        sensor_identity="TS1",
        physical_modality="temperature",
        unit="°C",
        detected_status="REJECTED",
        decision_state="REJECT",
        recovery_state="QUARANTINED",
        reliability_estimate=0.0,
        evidence_state="PRESENT_AND_QUARANTINED",
        gate_decision="REJECT",
        value_lifecycle="REJECTED",
        reconstruction_available=False,
        reconstructed_value=None,
    )
    assert _operational_trust_label(q_rej) == "Restricted (Quarantined)"
    assert _gate_plain_label(q_rej) == "REJECT (Cross-Sensor Estimate Withheld)"
    assert _reconstruction_status_label(q_rej, is_fallback=False) == "REJECTED (value withheld)"

    # 3. Suspect + accepted reconstruction (TS1/TS4 holdover/accept distinction)
    s_acc = _mk(
        sensor_identity="TS4",
        physical_modality="temperature",
        unit="°C",
        detected_status="INFERRED",
        decision_state="ACCEPT",
        recovery_state="RECOVERING",
        reliability_estimate=0.85,
        evidence_state="PRESENT_AND_SUSPECT",
        gate_decision="ACCEPT",
        value_lifecycle="RECONSTRUCTED",
        reconstruction_available=True,
        reconstructed_value=41.200,
        reconstruction_method="RA_EGCR_MultiPathway_Holdover",
    )
    assert _operational_trust_label(s_acc) == "Caution (Suspect)"
    assert _gate_plain_label(s_acc) == "ACCEPT (Cross-Sensor Estimate Permitted)"
    assert _reconstruction_status_label(s_acc, is_fallback=False) == "INFERRED (Holdover: 41.200 °C)"

    # 4. Healthy + observed + no reconstruction
    h_obs = _mk(sensor_identity="FS1", physical_modality="flow", unit="L/min", original_observed_value=7.500)
    assert _operational_trust_label(h_obs) == "Trusted (Observed)"
    assert _gate_plain_label(h_obs) == "OBSERVED (Direct — No Recon Needed)"
    assert _reconstruction_status_label(h_obs, is_fallback=False) == "OBSERVED (7.500 L/min)"

    # 5 & 6. Recovery dwell incomplete vs completed (SequentialRecoveryMonitor semantics)
    mon = SequentialRecoveryMonitor(required_clean_cycles=3)
    st1, streak1, ewma1, att1 = mon.step(
        SensorState.QUARANTINED, 0, 0.2, 0, fault_prob=0.05, is_missing=False,
        obs_mean=42.0, rec_mean=42.05, conformal_half_width=1.0, gate_rejected=False,
    )
    assert st1 == SensorState.RECOVERING and streak1 == 1

    st2, streak2, ewma2, att2 = mon.step(
        st1, streak1, ewma1, att1, fault_prob=0.05, is_missing=False,
        obs_mean=42.0, rec_mean=42.05, conformal_half_width=1.0, gate_rejected=False,
    )
    assert st2 == SensorState.RECOVERING and streak2 == 2

    st3, streak3, ewma3, att3 = mon.step(
        st2, streak2, ewma2, att2, fault_prob=0.05, is_missing=False,
        obs_mean=42.0, rec_mean=42.05, conformal_half_width=1.0, gate_rejected=False,
    )
    assert st3 == SensorState.HEALTHY and streak3 == 3

    # Already-HEALTHY sensor stays HEALTHY with clean_streak=1
    st_h, streak_h, _, _ = mon.step(
        SensorState.HEALTHY, 0, 0.1, 0, fault_prob=0.05, is_missing=False,
        obs_mean=42.0, rec_mean=42.05, conformal_half_width=1.0, gate_rejected=False,
    )
    assert st_h == SensorState.HEALTHY and streak_h == 1
