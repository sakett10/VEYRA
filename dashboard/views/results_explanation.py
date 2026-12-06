"""Page 3 — Results & Explanation: Plain-English sensor table, strict provenance & clear decision cards."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.state import (
    get_execution_state,
    guard_export_freshness,
    is_analysis_current,
)
from dashboard.theme import execution_state_badge, render_kpi_grid, status_pill
from veyra.product import (
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
    multi_cycle_summary_to_csv,
    multi_cycle_summary_to_json,
)
from veyra.product.explanations import resolve_sensor_threshold

_MODALITY_LABELS: dict[str, str] = {
    "pressure": "Pressure",
    "power": "Electrical Power",
    "flow": "Flow",
    "temperature": "Temperature",
    "vibration": "Vibration",
}

_SENSOR_NAMES: dict[str, str] = {
    "PS1": "PS1 — Main Pressure 1",
    "PS2": "PS2 — Main Pressure 2",
    "PS3": "PS3 — Return Pressure",
    "PS4": "PS4 — Pilot / Idle Pressure",
    "PS5": "PS5 — Cooling Pressure 1",
    "PS6": "PS6 — Cooling Pressure 2",
    "EPS1": "EPS1 — Motor Power",
    "FS1": "FS1 — Volume Flow 1",
    "FS2": "FS2 — Volume Flow 2",
    "TS1": "TS1 — Oil Temperature 1",
    "TS2": "TS2 — Oil Temperature 2",
    "TS3": "TS3 — Oil Temperature 3",
    "TS4": "TS4 — Oil Temperature 4",
    "VS1": "VS1 — Vibration",
}


def _navigate_primary(target: str) -> None:
    st.session_state["veyra_nav"] = target
    st.session_state["veyra_adv_nav"] = "Primary workflow"


def _navigate_advanced(tool_name: str) -> None:
    st.session_state["veyra_adv_nav"] = tool_name


_UNDERCOVERED_HELD_OUT: dict[str, str] = {
    "PS2": "0.8824",
    "EPS1": "0.8409",
    "FS2": "0.8689",
    "TS2": "0.8571",
    "VS1": "0.6667",
}


def _format_structured_text(value: Any, *, empty_fallback: str = "None") -> str:
    """Safely format scalar or structured values (DataFrame/Series/list/dict) without Boolean ambiguity."""
    if value is None:
        return empty_fallback
    if isinstance(value, pd.DataFrame):
        if value.empty:
            return empty_fallback
        records = value.to_dict(orient="records")
        return "; ".join(
            ", ".join(f"{k}={v}" for k, v in row.items()) for row in records[:5]
        ) + (f" (+{len(records) - 5} more)" if len(records) > 5 else "")
    if isinstance(value, pd.Series):
        if value.empty:
            return empty_fallback
        return ", ".join(f"{k}={v}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        if len(value) == 0:
            return empty_fallback
        return "; ".join(_format_structured_text(item, empty_fallback="") for item in value)
    if isinstance(value, dict):
        if len(value) == 0:
            return empty_fallback
        return ", ".join(f"{k}={v}" for k, v in value.items())
    text = str(value).strip()
    return text if text else empty_fallback


def _extract_sensor_recovery_trace(
    recovery_trace: Any,
    sensor: str,
) -> list[dict[str, Any]]:
    """Safely extract recovery-trace records for one sensor without DataFrame truthiness."""
    if recovery_trace is None:
        return []
    if isinstance(recovery_trace, pd.DataFrame):
        if recovery_trace.empty or "sensor" not in recovery_trace.columns:
            return []
        sub = recovery_trace.loc[recovery_trace["sensor"] == sensor]
        return [{str(k): v for k, v in row.items()} for row in sub.to_dict(orient="records")]
    if isinstance(recovery_trace, (list, tuple)):
        return [
            r for r in recovery_trace if isinstance(r, dict) and r.get("sensor") == sensor
        ]
    return []


def build_deep_analysis_answers(
    e: Any,
    *,
    p_fault: float | None,
    det_thresh: float | None,
    is_fallback: bool,
    recovery_history_count: int = 0,
) -> list[tuple[str, str]]:
    """Deterministically answer the 9 structured deep-analysis questions from actual results."""
    ch = str(e.sensor_identity)
    unit = str(e.unit)
    det_lbl = _detection_label(e)
    trust_lbl = _operational_trust_label(e)
    gate_lbl = _gate_plain_label(e)
    recon_lbl = _reconstruction_status_label(e, is_fallback=is_fallback)

    q1 = f"{ch} ({e.physical_modality}) was classified as **{det_lbl}** (`evidence_state={e.evidence_state}`) with provenance `{recon_lbl}`."
    q2 = f"**{_SENSOR_NAMES.get(ch, ch)}** (`{e.physical_modality}`, unit `{unit}`)."
    if p_fault is not None and det_thresh is not None:
        cmp_op = ">=" if p_fault >= det_thresh else "<"
        q3 = (
            f"Single-cycle detector anomaly score `{p_fault:.3f}` {cmp_op} calibrated threshold "
            f"`tau_c={det_thresh:.3f}` (`ConsistencyAwareDetector`). Hypothesis: {e.fault_hypothesis}."
        )
    else:
        q3 = f"{e.fault_hypothesis}."

    q4 = _format_structured_text(
        e.supporting_evidence,
        empty_fallback="No supporting cross-sensor peers recorded for this sensor state.",
    )
    if e.reconstruction_available and e.reconstructed_value is not None:
        obs_str = (
            f" (original input was `{e.original_observed_value:.3f} {unit}`)"
            if e.original_observed_value is not None
            else " (original input was unavailable/NaN)"
        )
        q5 = f"Cross-sensor estimate `{e.reconstructed_value:.3f} {unit}` via `{e.reconstruction_method}`{obs_str}."
    elif is_fallback:
        q5 = "No reconstruction permitted; internal `MEDIAN FALLBACK` was used downstream only and withheld from measurement displays."
    else:
        q5 = f"No reconstruction produced (`{recon_lbl}`)."

    if e.uncertainty_lower is not None and e.uncertainty_upper is not None and e.uncertainty_width is not None:
        hw = 0.5 * float(e.uncertainty_width)
        q6 = (
            f"90% split-conformal interval `[{e.uncertainty_lower:.3f}, {e.uncertainty_upper:.3f}] {unit}` "
            f"(half-width `±{hw:.3f} {unit}`), calibrated on held-out validation cycles (`alpha = 0.10`)."
        )
    elif getattr(e, "gate_decision", "") == "REJECT" or e.decision_state in ("REJECT", "RECONSTRUCTION_REJECTED"):
        q6 = "Uncertainty interval was **withheld** because EvidenceGate returned `REJECT`."
    else:
        q6 = "No reconstruction interval required or available."

    abst_str = _format_structured_text(e.abstention_reason, empty_fallback="")
    conf_str = _format_structured_text(e.conflicting_evidence, empty_fallback="")
    just_str = _format_structured_text(e.justification, empty_fallback="No additional basis recorded.")
    parts = [p for p in (abst_str, conf_str) if p]
    reason_txt = "; ".join(parts) if parts else just_str
    q7 = f"EvidenceGate decision: **{gate_lbl}**. Basis: {reason_txt}"
    q8 = (
        f"Operational Trust: **{trust_lbl}** | Recovery State: **`{e.recovery_state}`** "
        f"(sequential trace events: `{recovery_history_count}`). "
        "Accepted cross-sensor reconstruction does not certify physical sensor recovery."
    )
    lims = [
        "VEYRA is a research prototype (not safety-certified for closed-loop actuation).",
        "Held-out fault metrics evaluate synthetic perturbations on UCI Hydraulic ID 447.",
    ]
    if ch in _UNDERCOVERED_HELD_OUT:
        lims.append(
            f"On held-out test benchmarks, `{ch}` empirical 90% conformal coverage was `{_UNDERCOVERED_HELD_OUT[ch]}` (< 0.90)."
        )
    if ch in ("EPS1", "VS1"):
        lims.append(f"`{ch}` is a singleton modality with 0 same-modality peers (cross-modal evidence only).")
    q9 = " ".join(lims)

    return [
        ("1. What happened?", q1),
        ("2. Which sensor was affected?", q2),
        ("3. What evidence detected the issue?", q3),
        ("4. Which other sensors contributed?", q4),
        ("5. What was reconstructed?", q5),
        ("6. How uncertain was the reconstruction?", q6),
        ("7. Why was it accepted or rejected?", q7),
        ("8. What is the current operational state?", q8),
        ("9. What limitations remain?", q9),
    ]


def _render_detailed_sections_and_deep_analysis(
    analysis: dict[str, Any],
    exps: list[Any],
    sel_cycle: int,
) -> None:
    """Render separate sections A-G and the 9-question Deep Analysis panel."""
    res = analysis.get("res")
    feature_df = analysis.get("feature_df")
    fb_mask = getattr(res, "median_fallback_mask", None) if res is not None else None
    row_idx = feature_df.index[sel_cycle] if feature_df is not None and sel_cycle < len(feature_df) else None

    st.divider()
    st.subheader("Detailed Sensor Analysis (Sections A–G) & Deep Explanation")

    exp_by_ch = {e.sensor_identity: e for e in exps}
    override_list = st.session_state.get("an_override_sensors") or []
    auto_list = (st.session_state.get("veyra_auto_selection") or {}).get("auto_sensors") or []
    important_chs = [e.sensor_identity for e in exps if e.evidence_state != "PRESENT_AND_HEALTHY"]
    default_ch = (
        override_list[0]
        if override_list and override_list[0] in exp_by_ch
        else (
            auto_list[0]
            if auto_list and auto_list[0] in exp_by_ch
            else (important_chs[0] if important_chs else exps[0].sensor_identity)
        )
    )
    ch_options = [e.sensor_identity for e in exps]
    default_idx = ch_options.index(default_ch) if default_ch in ch_options else 0
    focus_ch = st.selectbox(
        "Select sensor for A–G inspection & 9-question deep analysis",
        options=ch_options,
        index=default_idx,
        key="res_focus_sensor",
    )
    e = exp_by_ch[focus_ch]
    is_fb = (
        bool(fb_mask[focus_ch].iloc[sel_cycle])
        if fb_mask is not None and focus_ch in fb_mask.columns and sel_cycle < len(fb_mask)
        else False
    )

    p_fault: float | None = None
    det_thresh: float | None = None
    if res is not None and row_idx is not None and focus_ch in res.detector_probs.columns:
        p_fault = float(res.detector_probs.loc[row_idx, focus_ch])
        det_thresh = resolve_sensor_threshold(focus_ch, result=res)

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.markdown("#### A. Detection")
            st.markdown(f"- **Affected Sensor:** `{_SENSOR_NAMES.get(focus_ch, focus_ch)}` (`{e.physical_modality}`)")
            st.markdown(f"- **Detection Status:** `{_detection_label(e)}` (`{e.evidence_state}`)")
            if p_fault is not None and det_thresh is not None:
                st.markdown(f"- **Detector Output:** `p_fault = {p_fault:.4f}` vs calibrated `tau_c = {det_thresh:.4f}`")
            else:
                st.markdown("- **Detector Output:** Unavailable for this sensor state")
            st.markdown(f"- **Anomaly Evidence:** {_format_structured_text(e.fault_hypothesis)}")

        with st.container(border=True):
            st.markdown("#### C. Reconstruction")
            orig_txt = f"{e.original_observed_value:.3f} {e.unit}" if e.original_observed_value is not None else "Unavailable (NaN / not finite)"
            rec_txt = f"{e.reconstructed_value:.3f} {e.unit}" if (e.reconstruction_available and e.reconstructed_value is not None) else "Withheld / Not produced"
            err_txt = (
                f"{abs(e.original_observed_value - e.reconstructed_value):.3f} {e.unit}"
                if (e.original_observed_value is not None and e.reconstruction_available and e.reconstructed_value is not None)
                else "N/A (no valid observed-vs-reconstructed pair)"
            )
            st.markdown(f"- **Original Observed Value:** `{orig_txt}`")
            st.markdown(f"- **Reconstructed Estimate:** `{rec_txt}`")
            st.markdown(f"- **Reconstruction Provenance:** `{_reconstruction_status_label(e, is_fallback=is_fb)}` (`{e.reconstruction_method}`)")
            st.markdown(f"- **Observed-vs-Reconstructed Difference:** `{err_txt}`")

        with st.container(border=True):
            st.markdown("#### E. EvidenceGate")
            st.markdown(f"- **Gate Decision:** `{_gate_plain_label(e)}`")
            st.markdown(f"- **Supporting Evidence:** {_format_structured_text(e.supporting_evidence)}")
            abst_txt = _format_structured_text(e.abstention_reason, empty_fallback="")
            conf_txt = _format_structured_text(e.conflicting_evidence)
            st.markdown(f"- **Conflicting / Abstention Reasons:** {abst_txt if abst_txt else conf_txt}")
            st.caption("Accepted cross-sensor reconstruction permits downstream estimation; it does NOT verify physical sensor recovery.")

    with c2:
        with st.container(border=True):
            st.markdown("#### B. Operational Trust")
            st.markdown(f"- **Operational Trust Status:** `{_operational_trust_label(e)}` (`decision_state={e.decision_state}`)")
            st.markdown(f"- **Raw Reliability Weight:** `{_raw_reliability_label(e, is_fallback=is_fb)}`")
            st.markdown(f"- **Quarantine Status:** `{'Quarantined' if e.evidence_state == 'PRESENT_AND_QUARANTINED' or e.recovery_state == 'QUARANTINED' or e.detected_status == 'QUARANTINED' else 'Not Quarantined'}`")
            st.markdown(f"- **Decision Evidence:** {_format_structured_text(e.justification)}")

        with st.container(border=True):
            st.markdown("#### D. Uncertainty")
            if e.uncertainty_lower is not None and e.uncertainty_upper is not None and e.uncertainty_width is not None:
                hw = 0.5 * float(e.uncertainty_width)
                st.markdown(f"- **Calibrated 90% Interval:** `[{e.uncertainty_lower:.3f}, {e.uncertainty_upper:.3f}] {e.unit}` (half-width `±{hw:.3f} {e.unit}`)")
            else:
                st.markdown("- **Calibrated 90% Interval:** Withheld / Not applicable")
            cov_note = (
                f"Held-out empirical 90% coverage for `{focus_ch}` was `{_UNDERCOVERED_HELD_OUT[focus_ch]}` (< 0.90)."
                if focus_ch in _UNDERCOVERED_HELD_OUT
                else "Calibrated via split-conformal quantiles (`alpha = 0.10`) on held-out validation cycles (`val_df`)."
            )
            st.markdown(f"- **Calibration Context:** {cov_note}")
            st.caption("Conformal intervals bound expected reconstruction error empirically on validation data; they are not a fabricated confidence percentage.")

        with st.container(border=True):
            st.markdown("#### F. Recovery")
            sensor_trace = _extract_sensor_recovery_trace(analysis.get("recovery_trace"), focus_ch)
            st.markdown(f"- **Current Recovery State:** `{e.recovery_state}`")
            if sensor_trace:
                latest_tr = sensor_trace[-1]
                tr_state = str(latest_tr.get("sensor_state", e.recovery_state))
                tr_streak = latest_tr.get("clean_streak", "N/A")
                dwell_note = (
                    f"Recovery dwell in progress (`clean_streak={tr_streak}/3` required clean cycles)"
                    if tr_state == "RECOVERING"
                    else (
                        f"Already in `HEALTHY` state (`clean_streak={tr_streak}`; `required_clean_cycles=3` applies only when recovering from `QUARANTINED`/`DEGRADED`/`MISSING`)"
                        if tr_state == "HEALTHY"
                        else f"latest state: `{tr_state}`, clean streak: `{tr_streak}`"
                    )
                )
                st.markdown(
                    f"- **Validation History:** `{len(sensor_trace)}` sequential step(s) recorded ({dwell_note})."
                )
            else:
                st.markdown(
                    "- **Validation History:** No sequential recovery trace recorded for this sensor "
                    "(single-cycle evaluation or empty recovery trace)."
                )
            st.markdown("- **Trust Restoration Requirement:** `SequentialRecoveryMonitor` requires consecutive clean dwell cycles (`required_clean_cycles = 3`) and EWMA residual consistency within conformal bounds.")
            st.caption("Do not equate `recovery_state` with independently verified physical sensor hardware health.")

    with st.container(border=True):
        st.markdown("#### G. Provenance")
        st.markdown(
            f"- **Active Provenance State (`{focus_ch}`):** `{_reconstruction_status_label(e, is_fallback=is_fb)}` (`value_lifecycle={e.value_lifecycle or 'N/A'}`)\n"
            "- **Taxonomy:** `OBSERVED` (direct physical reading) | `RECONSTRUCTED` (cross-sensor estimate) | "
            "`INFERRED` (sequential holdover estimate) | `REJECTED` (withheld by EvidenceGate) | "
            "`MEDIAN FALLBACK` (internal downstream placeholder only — never reported as reconstruction) | `UNAVAILABLE` (missing/invalid input)."
        )

    st.subheader("Structured Deep Analysis (9-Question Audit)")
    n_hist = len(sensor_trace)
    qa_pairs = build_deep_analysis_answers(
        e,
        p_fault=p_fault,
        det_thresh=det_thresh,
        is_fallback=is_fb,
        recovery_history_count=n_hist,
    )
    with st.container(border=True):
        for q_title, q_ans in qa_pairs:
            st.markdown(f"**{q_title}** {q_ans}")


def _operational_trust_label(e: Any) -> str:
    """Operational trust in the physical sensor itself (distinct from value-level gate_decision)."""
    gate_dec = str(getattr(e, "gate_decision", "") or "")
    ev_state = str(getattr(e, "evidence_state", "") or "")
    dec_state = str(getattr(e, "decision_state", "") or "")
    rec_state = str(getattr(e, "recovery_state", "") or "")
    det_status = str(getattr(e, "detected_status", "") or "")
    if ev_state in ("MISSING_FROM_UPLOAD", "PRESENT_BUT_INVALID", "INSUFFICIENT_EVIDENCE"):
        return "Unavailable"
    if (
        ev_state == "PRESENT_AND_QUARANTINED"
        or rec_state == "QUARANTINED"
        or det_status == "QUARANTINED"
        or dec_state == "SENSOR_UNRELIABLE"
    ):
        return "Restricted (Quarantined)"
    if ev_state == "PRESENT_AND_DEGRADED" or rec_state == "DEGRADED":
        return "Restricted (Degraded)"
    if gate_dec == "REJECT" or dec_state in ("REJECT", "RECONSTRUCTION_REJECTED"):
        return "Untrusted (Withheld)"
    if ev_state == "PRESENT_AND_SUSPECT" or rec_state in ("SUSPECT", "RECOVERING"):
        return "Caution (Suspect)"
    return "Trusted (Observed)"


def _raw_reliability_label(e: Any, *, is_fallback: bool) -> str:
    """Display unmodified numeric reliability_estimate with its exact semantic role."""
    rel = getattr(e, "reliability_estimate", None)
    if rel is None or not np.isfinite(rel):
        return "Unavailable"
    ev_state = str(getattr(e, "evidence_state", "") or "")
    gate_dec = str(getattr(e, "gate_decision", "") or "")
    dec_state = str(getattr(e, "decision_state", "") or "")
    rec_state = str(getattr(e, "recovery_state", "") or "")
    if gate_dec == "REJECT" or dec_state in ("REJECT", "RECONSTRUCTION_REJECTED") or is_fallback:
        return f"{rel:.3f} (Withheld / fallback)"
    if (
        ev_state in ("PRESENT_AND_QUARANTINED", "PRESENT_AND_DEGRADED")
        or rec_state in ("QUARANTINED", "DEGRADED")
        or dec_state == "SENSOR_UNRELIABLE"
    ):
        if e.reconstruction_available:
            return f"{rel:.3f} (Post-recon weight; sensor restricted)"
        return f"{rel:.3f} (Raw score; sensor quarantined)"
    return f"{rel:.3f} (Observed weight)"


def _detection_label(e: Any) -> str:
    st_map = {
        "PRESENT_AND_HEALTHY": "Normal (Consistent)",
        "PRESENT_AND_SUSPECT": "Suspect Warning",
        "PRESENT_AND_DEGRADED": "Degraded Fault",
        "PRESENT_AND_QUARANTINED": "Flagged Fault",
        "MISSING_FROM_UPLOAD": "Unavailable (Not Uploaded)",
        "PRESENT_BUT_INVALID": "Invalid Input",
        "INSUFFICIENT_EVIDENCE": "Insufficient Evidence",
    }
    return st_map.get(str(e.evidence_state), str(e.evidence_state))


def _reconstruction_status_label(e: Any, *, is_fallback: bool) -> str:
    """Strictly distinguish OBSERVED, INFERRED, RECONSTRUCTED, UNAVAILABLE, REJECTED, and MEDIAN FALLBACK."""
    gate_dec = str(getattr(e, "gate_decision", "") or "")
    val_life = str(getattr(e, "value_lifecycle", "") or "")
    rec_method = str(getattr(e, "reconstruction_method", "") or "")

    if e.evidence_state in ("MISSING_FROM_UPLOAD", "PRESENT_BUT_INVALID"):
        return "UNAVAILABLE (not in input)"
    if gate_dec == "REJECT" or e.decision_state in ("REJECT", "RECONSTRUCTION_REJECTED"):
        if is_fallback:
            return "REJECTED (MEDIAN FALLBACK internal only — value withheld)"
        return "REJECTED (value withheld)"
    if is_fallback:
        return "MEDIAN FALLBACK (not reconstructed)"
    if (
        (e.detected_status == "OBSERVED" or val_life == "OBSERVED" or gate_dec == "OBSERVED")
        and not e.reconstruction_available
        and e.original_observed_value is not None
    ):
        return f"OBSERVED ({e.original_observed_value:.3f} {e.unit})"
    if e.reconstruction_available and e.reconstructed_value is not None:
        if "Holdover" in rec_method or e.recovery_state == "RECOVERING":
            return f"INFERRED (Holdover: {e.reconstructed_value:.3f} {e.unit})"
        if val_life == "INFERRED":
            return f"INFERRED ({e.reconstructed_value:.3f} {e.unit})"
        return f"RECONSTRUCTED ({e.reconstructed_value:.3f} {e.unit})"
    if e.evidence_state == "INSUFFICIENT_EVIDENCE":
        return "UNAVAILABLE (insufficient evidence)"
    return "UNAVAILABLE"


def _gate_plain_label(e: Any) -> str:
    """Value-level EvidenceGate decision (distinct from sensor-level operational trust)."""
    gate_dec = str(getattr(e, "gate_decision", "") or "")
    val_life = str(getattr(e, "value_lifecycle", "") or "")
    if e.evidence_state in ("MISSING_FROM_UPLOAD", "PRESENT_BUT_INVALID", "INSUFFICIENT_EVIDENCE"):
        return "UNAVAILABLE (Skipped)"
    if (
        (gate_dec == "OBSERVED" or val_life == "OBSERVED" or e.detected_status == "OBSERVED")
        and not e.reconstruction_available
    ):
        return "OBSERVED (Direct — No Recon Needed)"
    if gate_dec == "ACCEPT" or e.decision_state == "ACCEPT":
        return "ACCEPT (Cross-Sensor Estimate Permitted)"
    if gate_dec == "DEGRADED" or e.decision_state == "SUPPORTED_WITH_UNCERTAINTY":
        return "DEGRADED (Cross-Sensor Estimate — Reduced Trust)"
    if gate_dec == "REJECT" or e.decision_state in ("REJECT", "RECONSTRUCTION_REJECTED"):
        return "REJECT (Cross-Sensor Estimate Withheld)"
    return str(gate_dec or e.decision_state)


def render_results_explanation(system: dict[str, Any]) -> None:
    exec_badge = execution_state_badge(get_execution_state())
    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">RESULTS &amp; EXPLANATION</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.68rem; font-weight:700;">Sensor Results &amp; Plain-English Explanations</h1>'
        f'<p class="veyra-muted" style="margin:0;">{exec_badge} &nbsp; '
        "Inspect every sensor's detection status, reliability, reconstruction provenance, uncertainty interval, "
        "and EvidenceGate decision without mixing observed data with fallback guesses.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    staged = st.session_state.get("veyra_staged")
    analysis = st.session_state.get("veyra_analysis")
    inv_reason = st.session_state.get("veyra_analysis_invalidated_reason")
    err_info = st.session_state.get("veyra_analysis_error")

    if err_info:
        st.error(f"The last analysis did not complete: {err_info['message']}")
        st.button("Go to Analyze", key="res_err_go_analyze", type="primary", on_click=_navigate_primary, args=("Analyze",))
        return

    if not analysis:
        st.info(
            inv_reason
            or "No dataset has been analysed yet. Open Analyze to load a dataset and run VEYRA."
        )
        st.button("Go to Analyze", key="res_empty_go_analyze", type="primary", on_click=_navigate_primary, args=("Analyze",))
        return

    if not is_analysis_current(staged, analysis):
        st.warning(
            "Displayed results are out of date because the dataset or settings changed. "
            "Open Analyze and re-run 'Validate and Analyse Dataset'."
        )
        st.button("Return to Analyze", key="res_stale_go_analyze", type="primary", on_click=_navigate_primary, args=("Analyze",))
        return

    if analysis.get("insufficient_coverage"):
        cs = analysis["coverage_summary"]
        st.warning(
            f"VEYRA abstained safely: only {cs['n_uploaded']}/14 sensors across "
            f"{cs.get('n_present_modalities', 0)}/5 modalities are present "
            "(at least 8 sensors across 3 modalities are required for cross-sensor reconstruction)."
        )
        exps_insuff = analysis["exps"]
        rows = [
            {
                "Sensor Name": _SENSOR_NAMES.get(e.sensor_identity, e.sensor_identity),
                "Modality": _MODALITY_LABELS.get(e.physical_modality, e.physical_modality),
                "Detection Status": _detection_label(e),
                "Operational Trust": "Unavailable",
                "Raw Reliability Weight": "Unavailable",
                "Recovery State": str(getattr(e, "recovery_state", "NOT_ASSESSED")),
                "Reconstruction Status": "UNAVAILABLE (abstained)"
                if e.evidence_state == "INSUFFICIENT_EVIDENCE"
                else "UNAVAILABLE (not in input)",
                "Uncertainty": "Withheld",
                "EvidenceGate Decision": "REJECT / ABSTAIN",
            }
            for e in exps_insuff
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        return

    feature_df: pd.DataFrame = analysis["feature_df"]
    res = analysis["res"]
    ds: dict[str, Any] = analysis["dataset_summary"]
    uploaded_sensors: list[str] = analysis["uploaded_sensors"]
    invalid_sensors: list[str] = analysis["invalid_sensors"]
    n_cyc = len(feature_df)

    sel_cycle = 0
    if n_cyc > 1:
        flagged = ds.get("flagged_cycle_indices") or []
        default_cyc = int(flagged[0]) if flagged else 0
        if (
            st.session_state.get("_res_last_aid") != analysis.get("analysis_id")
            or "ov_cycle_idx" not in st.session_state
            or int(st.session_state["ov_cycle_idx"]) >= n_cyc
        ):
            st.session_state["_res_last_aid"] = analysis.get("analysis_id")
            st.session_state["ov_cycle_idx"] = default_cyc
        sel_cycle = int(
            st.slider(
                "Cycle to inspect (defaults to first flagged cycle)",
                0,
                n_cyc - 1,
                key="ov_cycle_idx",
            )
        )

    rec_states_sel = (
        {str(k): str(v) for k, v in res.recovery_states.iloc[sel_cycle].to_dict().items()}
        if getattr(res, "recovery_states", None) is not None
        else None
    )
    exps = (
        analysis["exps"]
        if sel_cycle == 0
        else build_sensor_explanations(
            feature_df,
            res,
            row_pos=sel_cycle,
            recovery_states=rec_states_sel,
            uploaded_sensors=uploaded_sensors,
            invalid_sensors=invalid_sensors,
        )
    )
    fb_mask = getattr(res, "median_fallback_mask", None)

    n_obs = sum(1 for e in exps if e.detected_status == "OBSERVED" and not e.reconstruction_available)
    n_rec = sum(1 for e in exps if e.reconstruction_available)
    n_rej = sum(
        1
        for e in exps
        if getattr(e, "gate_decision", "") == "REJECT"
        or e.decision_state in ("REJECT", "RECONSTRUCTION_REJECTED")
    )
    n_unavail = 14 - n_obs - n_rec - n_rej

    render_kpi_grid(
        [
            {"label": "Observed Directly", "value": f"{n_obs} / 14", "sub": "Original sensor measurements kept", "tone": "pass"},
            {"label": "Reconstructed / Inferred", "value": f"{n_rec}", "sub": "Permitted by EvidenceGate", "tone": "info" if n_rec else "pass"},
            {"label": "Rejected (Withheld)", "value": f"{n_rej}", "sub": "Never replaced with fake values", "tone": "fail" if n_rej else "pass"},
            {"label": "Unavailable", "value": f"{n_unavail}", "sub": f"Cycle {sel_cycle} of {n_cyc}", "tone": "muted"},
        ],
        min_card_px=195,
    )

    st.subheader(f"Sensor-Level Results Table (Cycle {sel_cycle})")
    table_rows = []
    for e in exps:
        is_fb = (
            bool(fb_mask[e.sensor_identity].iloc[sel_cycle])
            if fb_mask is not None and e.sensor_identity in fb_mask.columns
            else False
        )
        if e.uncertainty_lower is not None and e.uncertainty_upper is not None:
            hw = 0.5 * (e.uncertainty_upper - e.uncertainty_lower)
            unc_txt = f"[{e.uncertainty_lower:.3f}, {e.uncertainty_upper:.3f}] (±{hw:.3f} {e.unit})"
        elif getattr(e, "gate_decision", "") == "REJECT" or e.decision_state in ("REJECT", "RECONSTRUCTION_REJECTED"):
            unc_txt = "Withheld (REJECT)"
        elif e.detected_status == "OBSERVED":
            unc_txt = "Not needed (observed)"
        else:
            unc_txt = "Unavailable"

        table_rows.append(
            {
                "Sensor Name": _SENSOR_NAMES.get(e.sensor_identity, e.sensor_identity),
                "Modality": _MODALITY_LABELS.get(e.physical_modality, e.physical_modality),
                "Detection Status": _detection_label(e),
                "Operational Trust": _operational_trust_label(e),
                "Raw Reliability Weight": _raw_reliability_label(e, is_fallback=is_fb),
                "Recovery State": str(getattr(e, "recovery_state", "UNAVAILABLE")),
                "Reconstruction Status": _reconstruction_status_label(e, is_fallback=is_fb),
                "Uncertainty": unc_txt,
                "EvidenceGate Decision": _gate_plain_label(e),
            }
        )
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True, height=530)

    st.markdown(
        '<div class="veyra-muted-box">'
        "<b>Provenance Labels:</b> "
        "<code>OBSERVED</code> = directly measured; "
        "<code>RECONSTRUCTED</code> / <code>INFERRED</code> = estimated from healthy cross-sensor peers; "
        "<code>REJECTED</code> = withheld because evidence failed EvidenceGate; "
        "<code>MEDIAN FALLBACK</code> = internal downstream placeholder only (never reported as a reconstruction); "
        "<code>UNAVAILABLE</code> = missing or invalid in input."
        "</div>",
        unsafe_allow_html=True,
    )

    st.subheader("Plain-English Explanations of Important Decisions")
    important = [
        e
        for e in exps
        if e.evidence_state != "PRESENT_AND_HEALTHY" or e.recovery_state in ("QUARANTINED", "RECOVERING", "DEGRADED", "MISSING")
    ]
    if not important:
        st.success(
            f"All 14 physical sensors in Cycle {sel_cycle} are consistent with normal cross-sensor behavior (`OBSERVED`). "
            "No reconstructions were required."
        )
    else:
        for e in important:
            tone = (
                "fail"
                if e.evidence_state in ("PRESENT_AND_QUARANTINED", "PRESENT_BUT_INVALID")
                or getattr(e, "gate_decision", "") == "REJECT"
                else "warn"
            )
            is_fb_card = (
                bool(fb_mask[e.sensor_identity].iloc[sel_cycle])
                if fb_mask is not None and e.sensor_identity in fb_mask.columns
                else False
            )
            notes: list[str] = []
            if e.reconstruction_available and e.reconstructed_value is not None:
                notes.append(
                    "Cross-sensor estimate is used downstream; this does NOT mean the physical sensor recovered."
                )
            if e.evidence_state == "PRESENT_AND_QUARANTINED" and e.recovery_state == "HEALTHY":
                notes.append(
                    "Note: Sequential recovery_state is HEALTHY, while this cycle's single-cycle detector / plausibility guard flagged the raw reading."
                )
            note_html = (
                f"<div class='veyra-muted' style='margin-top:4px;font-size:0.86rem;'>{' '.join(notes)}</div>"
                if notes
                else ""
            )
            st.markdown(
                f'<div class="veyra-surface" style="padding:12px 14px; margin-bottom:8px;">'
                f'{status_pill(e.sensor_identity, tone)} &nbsp; '
                f'<b>Detection:</b> {_detection_label(e)} &bull; '
                f'<b>Operational Trust:</b> <code>{_operational_trust_label(e)}</code> &bull; '
                f'<b>Raw Weight:</b> <code>{_raw_reliability_label(e, is_fallback=is_fb_card)}</code> &bull; '
                f'<b>EvidenceGate:</b> <code>{_gate_plain_label(e)}</code> &bull; '
                f'<b>Recovery State:</b> <code>{e.recovery_state}</code>'
                f'<div class="veyra-muted" style="margin-top:6px;">{_format_structured_text(e.justification)}</div>'
                f'{note_html}'
                f'</div>',
                unsafe_allow_html=True,
            )

    with st.expander("Metric Guide: Detection vs. Operational Trust vs. Reliability Weight vs. Recovery State", expanded=False):
        st.markdown(
            "- **Detection Status:** Single-cycle ML anomaly probability `p_fault` in `[0, 1]` compared against each sensor's calibrated threshold `tau_c` (plus plausibility checks). Never directly compares physical units (bar, °C, L/min) against `tau_c`.\n"
            "- **Operational Trust vs. Raw Reliability Weight:** A flagged/quarantined physical sensor is **never** operationally trusted (`Restricted (Quarantined)`). Its numeric `Raw Reliability Weight` (`[0, 1]`) is the downstream diagnosis weight — when reconstruction is permitted, it measures trust in the *cross-sensor estimate*, not the faulty physical sensor.\n"
            "- **EvidenceGate Decision:** Evaluates whether a **cross-sensor reconstruction** has enough healthy peer support and calibrated uncertainty width (`ACCEPT`, `DEGRADED`, or `REJECT`). Accepting a reconstruction does not prove the physical sensor recovered.\n"
            "- **Recovery State:** Sequential multi-cycle lifecycle state (`HEALTHY`, `SUSPECT`, `QUARANTINED`, `DEGRADED`, `RECOVERING`, `UNAVAILABLE`) tracked across cycles.\n"
            "- **Provenance & Uncertainty:** `OBSERVED` (direct), `RECONSTRUCTED` / `INFERRED` (cross-sensor or holdover estimate), `REJECTED` (withheld), `MEDIAN FALLBACK` (internal downstream placeholder only), and `UNAVAILABLE` (missing/invalid input), paired with 90% split-conformal intervals."
        )

    _render_detailed_sections_and_deep_analysis(analysis, exps, sel_cycle)

    st.subheader("Export Results & Deeper Diagnostics")
    guard_export_freshness(staged, analysis)
    dl1, dl2, dl3, dl4 = st.columns(4)
    dl1.download_button(
        f"Cycle {sel_cycle} JSON",
        data=explanations_to_json(exps),
        file_name=f"veyra_cycle_{sel_cycle}_explanations.json",
        mime="application/json",
        use_container_width=True,
    )
    dl2.download_button(
        f"Cycle {sel_cycle} CSV",
        data=explanations_to_csv(exps),
        file_name=f"veyra_cycle_{sel_cycle}_explanations.csv",
        mime="text/csv",
        use_container_width=True,
    )
    dl3.download_button(
        "Summary JSON",
        data=multi_cycle_summary_to_json(ds),
        file_name="veyra_multicycle_summary.json",
        mime="application/json",
        use_container_width=True,
    )
    dl4.download_button(
        "Summary CSV",
        data=multi_cycle_summary_to_csv(ds),
        file_name="veyra_multicycle_summary.csv",
        mime="text/csv",
        use_container_width=True,
    )

    st.caption("Need deeper time-series drill-downs, synthetic fault testing, or full audit logs? Open the **Advanced Laboratory** in the sidebar:")
    adv1, adv2, adv3 = st.columns(3)
    adv1.button("Open Sensor Intelligence", key="res_adv_si", on_click=_navigate_advanced, args=("Sensor Intelligence",), use_container_width=True)
    adv2.button("Open Recovery Studio", key="res_adv_rs", on_click=_navigate_advanced, args=("Recovery Studio",), use_container_width=True)
    adv3.button("Open Evidence Audit", key="res_adv_ea", on_click=_navigate_advanced, args=("Evidence Audit",), use_container_width=True)
