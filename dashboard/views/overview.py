"""Page 1 — Overview: Industrial System Intelligence Overview & Architecture Guide."""

from __future__ import annotations

import html
from typing import Any

import numpy as np
import streamlit as st

from dashboard.state import get_execution_state, is_analysis_current
from dashboard.theme import execution_state_badge, render_kpi_grid, status_pill
from dashboard.views.educational import render_how_veyra_works
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product import build_sensor_explanations


def _navigate_primary(target: str) -> None:
    st.session_state["veyra_nav"] = target
    st.session_state["veyra_adv_nav"] = "Primary workflow"


def _navigate_specialist(tool: str) -> None:
    st.session_state["veyra_adv_nav"] = tool


def _auto_focus_flagged_cycle(analysis: dict[str, Any]) -> tuple[int, int, int]:
    """Focus ov_cycle_idx on the first flagged cycle when multi-cycle results exist."""
    feature_df = analysis.get("feature_df")
    n_cycles = len(feature_df) if feature_df is not None else 0
    ds = analysis.get("dataset_summary") or {}
    flagged = [int(i) for i in (ds.get("flagged_cycle_indices") or [])]
    n_flagged_cycles = len(flagged)
    default_cyc = flagged[0] if flagged else 0

    if n_cycles > 0:
        cur = st.session_state.get("ov_cycle_idx")
        if (
            st.session_state.get("_ov_last_aid") != analysis.get("analysis_id")
            or cur is None
            or int(cur) < 0
            or int(cur) >= n_cycles
        ):
            st.session_state["_ov_last_aid"] = analysis.get("analysis_id")
            st.session_state["ov_cycle_idx"] = default_cyc
    else:
        st.session_state["ov_cycle_idx"] = 0

    return n_cycles, n_flagged_cycles, int(st.session_state["ov_cycle_idx"])


def _focus_explanations(analysis: dict[str, Any], focus_idx: int) -> list[Any]:
    """Return per-sensor explanations for the focused cycle."""
    if focus_idx == 0:
        return list(analysis.get("exps") or [])
    feature_df = analysis.get("feature_df")
    res = analysis.get("res")
    if feature_df is None or res is None:
        return list(analysis.get("exps") or [])
    rec_states_sel = (
        {str(k): str(v) for k, v in res.recovery_states.iloc[focus_idx].to_dict().items()}
        if getattr(res, "recovery_states", None) is not None
        else None
    )
    return build_sensor_explanations(
        feature_df,
        res,
        row_pos=focus_idx,
        recovery_states=rec_states_sel,
        uploaded_sensors=analysis.get("uploaded_sensors"),
        invalid_sensors=analysis.get("invalid_sensors"),
    )


def _compute_overview_metrics(
    analysis: dict[str, Any] | None,
    current: bool,
    focus_idx: int,
) -> dict[str, tuple[str, str]]:
    """Derive honest system intelligence KPIs strictly from current analysis outputs."""
    if not current or analysis is None:
        return {
            "reliability": ("—", "Run analysis to compute weights"),
            "anomalies": ("—", "No dataset analyzed yet"),
            "quarantined": ("0", "No sensors quarantined"),
            "recon": ("Standby", "Waiting for input dataset"),
            "gate": ("Standby", "EvidenceGate idle"),
        }

    if analysis.get("insufficient_coverage"):
        return {
            "reliability": ("Unavailable", "Insufficient sensor coverage"),
            "anomalies": ("Abstained", "Coverage < 8 sensors / 3 modalities"),
            "quarantined": ("Not Assessed", "System abstained"),
            "recon": ("Abstained", "Cross-sensor recovery blocked"),
            "gate": ("REJECT / ABSTAIN", "Insufficient coverage"),
        }

    exps = _focus_explanations(analysis, focus_idx)
    res = analysis.get("res")
    fb_mask = getattr(res, "median_fallback_mask", None) if res is not None else None

    obs_rels = [
        float(e.reliability_estimate)
        for e in exps
        if e.detected_status == "OBSERVED"
        and e.reliability_estimate is not None
        and np.isfinite(e.reliability_estimate)
    ]
    all_rels = [
        float(e.reliability_estimate)
        for e in exps
        if e.reliability_estimate is not None and np.isfinite(e.reliability_estimate)
    ]
    if obs_rels:
        rel_val = f"{np.mean(obs_rels):.3f}"
        rel_sub = f"Mean observed weight ({len(obs_rels)} sensors)"
    elif all_rels:
        rel_val = f"{np.mean(all_rels):.3f}"
        rel_sub = "Mean post-recon weight"
    else:
        rel_val = "Unavailable"
        rel_sub = "No finite reliability weights"

    n_flagged = sum(
        1
        for e in exps
        if e.evidence_state in ("PRESENT_AND_QUARANTINED", "PRESENT_AND_DEGRADED", "PRESENT_AND_SUSPECT")
    )
    n_quar = sum(
        1
        for e in exps
        if e.evidence_state == "PRESENT_AND_QUARANTINED" or e.recovery_state == "QUARANTINED"
    )
    n_rec = sum(1 for e in exps if e.reconstruction_available)
    n_acc = sum(1 for e in exps if getattr(e, "gate_decision", "") == "ACCEPT")
    n_deg = sum(1 for e in exps if getattr(e, "gate_decision", "") == "DEGRADED")
    n_rej = sum(
        1
        for e in exps
        if getattr(e, "gate_decision", "") == "REJECT"
        or e.decision_state in ("REJECT", "RECONSTRUCTION_REJECTED")
    )
    n_fb = 0
    if fb_mask is not None and focus_idx < len(fb_mask):
        n_fb = sum(
            1
            for e in exps
            if not e.reconstruction_available
            and e.sensor_identity in fb_mask.columns
            and bool(fb_mask[e.sensor_identity].iloc[focus_idx])
        )

    if n_rec > 0 and n_rej == 0 and n_fb == 0:
        recon_val = f"Active ({n_rec})"
        recon_sub = "Cross-sensor estimates permitted"
    elif n_rej > 0 or n_fb > 0:
        recon_val = f"Protected ({n_rej + n_fb})"
        recon_sub = f"{n_rec} permitted, {n_rej + n_fb} withheld/fallback"
    else:
        recon_val = "Not Needed"
        recon_sub = "All sensors directly observed"

    if n_acc + n_deg + n_rej == 0:
        gate_val = "All Observed"
        gate_sub = "No reconstruction gating triggered"
    else:
        gate_val = f"{n_acc}A / {n_deg}D / {n_rej}R"
        gate_sub = "Accept / Degraded / Reject decisions"

    return {
        "reliability": (rel_val, rel_sub),
        "anomalies": (f"{n_flagged}" if n_flagged else "0", f"Cycle {focus_idx + 1} flagged channels"),
        "quarantined": (f"{n_quar}", "Operationally restricted sensors"),
        "recon": (recon_val, recon_sub),
        "gate": (gate_val, gate_sub),
    }


def render_overview(system: dict[str, Any]) -> None:
    """Render the industrial VEYRA System Intelligence Overview."""
    del system
    staged = st.session_state.get("veyra_staged")
    analysis = st.session_state.get("veyra_analysis")
    exec_state = get_execution_state(st.session_state, staged, analysis)
    current = bool(is_analysis_current(staged, analysis) and analysis is not None)
    last_error = st.session_state.get("veyra_analysis_error")

    dataset_label = "Not loaded"
    sensors_detected = f"0 / {len(PHYSICAL_CHANNELS)}"
    if staged:
        dataset_label = str(staged.get("dataset_name", "Staged dataset"))
        n_present = len(staged.get("uploaded_sensors") or [])
        sensors_detected = f"{n_present} / {len(PHYSICAL_CHANNELS)}"

    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">EVIDENCE-GATED MULTISENSOR INTELLIGENCE &bull; SNH-AI-04 SENSEFUSION</div>'
        '<h1 style="margin:0 0 8px 0; font-size:2.02rem; font-weight:700; letter-spacing:-0.01em;">VEYRA</h1>'
        '<p class="veyra-muted" style="margin:0 0 12px 0; max-width:80ch; font-size:0.97rem; line-height:1.55;">'
        "Industrial condition monitoring breaks when a sensor stops telling the truth. Most pipelines hide that "
        "failure by filling the gap with a plausible number. VEYRA instead decides <b>whether a replacement value "
        "has earned the right to exist</b> &mdash; reconstructing it from independent physical sensors when the "
        "evidence supports it, and abstaining when it does not.</p>"
        '<div style="display:flex; flex-wrap:wrap; gap:8px 10px; align-items:center;">'
        f"{execution_state_badge(exec_state)}"
        f'{status_pill("OFFLINE RESEARCH PROTOTYPE", "muted")}'
        f'{status_pill("14 PHYSICAL UCI CHANNELS", "info")}'
        f'{status_pill("SYNTHETIC FAULT LABELS", "warn")}'
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )

    monitored_summary = (
        f"{sensors_detected} channels &middot; source: {html.escape(dataset_label)}"
        if staged
        else f"No dataset loaded &middot; {len(PHYSICAL_CHANNELS)} channels available"
    )
    st.markdown(
        '<div class="veyra-answer-grid">'
        '<div class="veyra-answer-card"><div class="veyra-answer-q">What VEYRA is</div>'
        '<div class="veyra-answer-a">A workstation that detects unreliable sensor channels, reconstructs them '
        "from independent physical modalities, and quantifies the uncertainty of every inferred value.</div></div>"
        '<div class="veyra-answer-card"><div class="veyra-answer-q">The industrial problem</div>'
        '<div class="veyra-answer-a">Dropouts, freezes, drift, clipping and noise bursts are routine. Silent '
        "imputation turns a sensor fault into fabricated data that a downstream engineer cannot distinguish "
        "from a measurement.</div></div>"
        '<div class="veyra-answer-card"><div class="veyra-answer-q">Currently monitored</div>'
        f'<div class="veyra-answer-a">{monitored_summary}</div></div>'
        '<div class="veyra-answer-card"><div class="veyra-answer-q">When a sensor goes unavailable</div>'
        '<div class="veyra-answer-a">VEYRA checks donor coverage, reconstructs across modalities only while at '
        "least 8 healthy sensors across 3 modalities remain, then applies EvidenceGate &mdash; which may accept, "
        "accept with reduced trust, or refuse.</div></div>"
        '<div class="veyra-answer-card"><div class="veyra-answer-q">Why not ordinary imputation</div>'
        '<div class="veyra-answer-a">An imputer always returns a number. VEYRA returns a number <i>with '
        "provenance and a 90% conformal interval</i>, or returns nothing at all and states why.</div></div>"
        "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="veyra-flow">'
        '<div class="veyra-flow-step veyra-flow-step-info"><div class="veyra-flow-title">1 &middot; Detect</div>'
        '<div class="veyra-flow-body">182 cross-sensor, summary and missingness features score every channel '
        "against its calibrated threshold, separating sensor corruption from equipment degradation.</div></div>"
        '<div class="veyra-flow-step veyra-flow-step-info"><div class="veyra-flow-title">2 &middot; Reconstruct</div>'
        '<div class="veyra-flow-body">Only while &ge;8 healthy donors span &ge;3 physical modalities. Estimates '
        "come from peers, never from the failed channel itself.</div></div>"
        '<div class="veyra-flow-step veyra-flow-step-warn"><div class="veyra-flow-title">3 &middot; Gate</div>'
        '<div class="veyra-flow-body">EvidenceGate publishes values that peer evidence supports and labels weak '
        "support as <b>DEGRADED</b> &mdash; accepted with reduced trust, not as a clean measurement.</div></div>"
        '<div class="veyra-flow-step veyra-flow-step-fail"><div class="veyra-flow-title">4 &middot; Abstain</div>'
        '<div class="veyra-flow-body">Below the donor floor the gate returns REJECT: no value, no interval, and an '
        "explicit reason. Absence is treated as a safety output.</div></div>"
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="veyra-muted-box"><span class="veyra-muted">'
        "<b>Measured, not asserted:</b> on the held-out UCI benchmark (576 detected synthetic faults) normalized "
        "reconstruction error is <code>0.0246</code> for VEYRA versus <code>0.6238</code> for median imputation "
        "on the same cells. On a 9-of-14-sensor outage VEYRA returns <b>no value at all</b> rather than guessing."
        "</span></div>",
        unsafe_allow_html=True,
    )

    cta_primary, cta_secondary, _cta_spacer = st.columns([1.05, 1.05, 2.4])
    with cta_primary:
        if current and analysis:
            st.button(
                "View Results & Explanation →",
                key="ov_top_cta_results",
                type="primary",
                on_click=_navigate_primary,
                args=("Results & Explanation",),
            )
        else:
            st.button(
                "Begin Analysis →",
                key="ov_top_cta_analyze",
                type="primary",
                on_click=_navigate_primary,
                args=("Analyze",),
            )
    with cta_secondary:
        st.button(
            "Open Recovery Studio →",
            key="ov_top_cta_studio",
            on_click=_navigate_specialist,
            args=("Recovery Studio",),
        )

    focus_idx = 0
    n_cycles = 0
    n_flagged_cycles = 0
    if current and analysis and not analysis.get("insufficient_coverage"):
        n_cycles, n_flagged_cycles, focus_idx = _auto_focus_flagged_cycle(analysis)

    metrics = _compute_overview_metrics(analysis, current, focus_idx)

    # Row 1: System, Availability, Reliability, Anomalies
    render_kpi_grid(
        [
            {
                "label": "System Status",
                "value": exec_state,
                "sublabel": "Offline research prototype",
            },
            {
                "label": "Sensor Availability",
                "value": sensors_detected,
                "sublabel": f"Dataset: {dataset_label}",
            },
            {
                "label": "Sensor Reliability",
                "value": metrics["reliability"][0],
                "sublabel": metrics["reliability"][1],
            },
            {
                "label": "Active Anomalies",
                "value": metrics["anomalies"][0],
                "sublabel": (
                    f"{n_flagged_cycles} of {n_cycles} cycle(s) flagged"
                    if current and n_cycles > 1
                    else metrics["anomalies"][1]
                ),
            },
        ]
    )

    # Row 2: Quarantined, Reconstruction, EvidenceGate, Latest Summary
    if last_error:
        summary_val, summary_sub = "Failed", "See Analyze for error details"
    elif current and analysis:
        summary_val = f"{n_cycles} cycle(s)" if n_cycles else "Complete"
        summary_sub = (
            f"Focused on Cycle {focus_idx + 1} ({n_flagged_cycles} flagged)"
            if n_flagged_cycles > 0
            else "All analyzed cycles consistent"
        )
    elif staged:
        summary_val, summary_sub = "Staged", "Ready to run analysis"
    else:
        summary_val, summary_sub = "Idle", "No analysis run yet"

    render_kpi_grid(
        [
            {
                "label": "Quarantined Sensors",
                "value": metrics["quarantined"][0],
                "sublabel": metrics["quarantined"][1],
            },
            {
                "label": "Reconstruction Activity",
                "value": metrics["recon"][0],
                "sublabel": metrics["recon"][1],
            },
            {
                "label": "EvidenceGate Decisions",
                "value": metrics["gate"][0],
                "sublabel": metrics["gate"][1],
            },
            {
                "label": "Latest Analysis",
                "value": summary_val,
                "sublabel": summary_sub,
            },
        ]
    )

    st.markdown("")

    # Latest Analysis & Sensor Health Summary Card
    with st.container(border=True):
        st.markdown("#### Latest Analysis & Sensor Health Summary")
        if last_error:
            err_msg = last_error.get("message", last_error) if isinstance(last_error, dict) else str(last_error)
            st.markdown(
                f"{status_pill('Failed', 'fail')} "
                f"The most recent analysis could not be completed: **{err_msg}**",
                unsafe_allow_html=True,
            )
        elif exec_state == "Rejected" or (current and analysis and analysis.get("insufficient_coverage")):
            st.markdown(
                f"{status_pill('Insufficient Coverage', 'warn')} "
                "Too few valid sensors were detected to run a reliable cross-sensor check "
                "(minimum 8 sensors across 3 physical modalities required). Open **Analyze** to review mappings.",
                unsafe_allow_html=True,
            )
        elif current and analysis:
            if n_flagged_cycles > 0:
                st.markdown(
                    f"{status_pill('Fault(s) Flagged', 'warn')} "
                    f"**{n_flagged_cycles} of {n_cycles} cycle(s)** show sensor anomalies "
                    f"(focused on Cycle {focus_idx + 1}). Open **Results & Explanation** to inspect "
                    "Detection, Operational Trust, Reconstruction, Uncertainty, EvidenceGate, Recovery, and Provenance.",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f"{status_pill('Healthy (Consistent)', 'pass')} "
                    f"All **{n_cycles} analyzed cycle(s)** show consistent cross-sensor readings "
                    "with no active sensor faults.",
                    unsafe_allow_html=True,
                )
        elif staged:
            st.markdown(
                f"{status_pill('Staged', 'info')} "
                f"Dataset **{dataset_label}** is staged ({sensors_detected} sensors). "
                "Open **Analyze** to run intelligent analysis.",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"{status_pill('Ready', 'muted')} "
                "No dataset is currently loaded. Click **Begin Analysis** below to load a "
                "sample hydraulic recording or upload your own sensor file.",
                unsafe_allow_html=True,
            )

        st.markdown("")
        if current and analysis:
            st.button(
                "View Results & Explanation →",
                key="ov_primary_cta",
                type="primary",
                on_click=_navigate_primary,
                args=("Results & Explanation",),
            )
        else:
            st.button(
                "Begin Analysis →",
                key="ov_primary_cta",
                type="primary",
                on_click=_navigate_primary,
                args=("Analyze",),
            )

    st.divider()
    render_how_veyra_works()
