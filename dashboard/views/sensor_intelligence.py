"""Page 2 — Sensor Intelligence: Grouped 14-sensor matrix, filtering & 10-point per-sensor drill-down."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.charts import (
    plot_reliability_comparison,
    plot_representative_waveform,
    plot_sensor_detector_history,
    plot_single_sensor_multicycle,
    plot_uncertainty_intervals_by_sensor,
)
from dashboard.state import get_execution_state, is_analysis_current
from dashboard.theme import execution_state_badge, provenance_badge, render_kpi_grid, status_pill
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product import build_sensor_explanations
from veyra.product.explanations import resolve_sensor_threshold
from veyra.ra_egcr.regime import SENSOR_MODALITY

_MODALITY_GROUP_LABELS: dict[str, str] = {
    "pressure": "Pressure (PS1–PS6)",
    "power": "Electrical Power (EPS1)",
    "flow": "Flow (FS1–FS2)",
    "temperature": "Temperature (TS1–TS4)",
    "vibration": "Vibration (VS1)",
}


def render_sensor_intelligence(system: dict[str, Any]) -> None:
    exec_badge = execution_state_badge(get_execution_state())
    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">14-CHANNEL DIAGNOSTIC WORKBENCH</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.68rem; font-weight:700;">Sensor Intelligence</h1>'
        f'<p class="veyra-muted" style="margin:0;">{exec_badge} &nbsp; '
        "Inspect all 14 physical sensors grouped across 5 modalities. Filter by modality or evidence state "
        "and select any sensor for time-series trends, score vs. threshold boundaries, uncertainty, and provenance.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    staged = st.session_state.get("veyra_staged")
    analysis = st.session_state.get("veyra_analysis")
    inv_reason = st.session_state.get("veyra_analysis_invalidated_reason")
    err_info = st.session_state.get("veyra_analysis_error")

    if err_info:
        st.error(
            f"Last analysis did not complete: {err_info['message']}. "
            "Return to Overview to resolve inputs or re-run analysis."
        )
        return

    if not analysis:
        if inv_reason:
            st.warning(inv_reason)
        else:
            st.info("No dataset has been analysed yet. Load and run a dataset in Overview first.")
        return

    if not is_analysis_current(staged, analysis):
        st.warning(
            "Displayed analysis is stale because the staged dataset or mapping changed. "
            "Return to Overview and re-run 'Validate and Analyse Dataset'."
        )
        return

    feature_df: pd.DataFrame = analysis["feature_df"]
    meta: dict[str, Any] = analysis["meta"]

    if analysis.get("insufficient_coverage"):
        cs = analysis["coverage_summary"]
        exps = analysis["exps"]
        st.warning(
            f"Insufficient multisensor coverage ({cs['n_uploaded']}/14 sensors across "
            f"{cs.get('n_present_modalities', 0)}/5 modalities). All 14 channels are shown below "
            "with zero fabricated anomalies or reconstructions."
        )
        rows = [
            {
                "Sensor": e.sensor_identity,
                "Group": _MODALITY_GROUP_LABELS.get(e.physical_modality, e.physical_modality),
                "Evidence State": e.evidence_state,
                "Reliability": "Unavailable",
                "Detection Status": e.detected_status,
                "Reconstruction": "Not Eligible",
                "90% Interval": "Withheld",
            }
            for e in exps
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        return

    res = analysis["res"]
    jr_df: pd.DataFrame = analysis["jr_df"]
    ds: dict[str, Any] = analysis["dataset_summary"]
    uploaded_sensors: list[str] = analysis["uploaded_sensors"]
    invalid_sensors: list[str] = analysis["invalid_sensors"]
    uploaded_set = set(uploaded_sensors)
    invalid_set = set(invalid_sensors)

    n_cyc = len(feature_df)
    sel_cycle = 0
    if n_cyc > 1:
        if "ar_cycle_idx" not in st.session_state or st.session_state["ar_cycle_idx"] >= n_cyc:
            st.session_state["ar_cycle_idx"] = 0

        def _sync_flagged_cycle() -> None:
            chosen = st.session_state.get("ar_jump_flagged")
            if chosen is not None and chosen != "(Manual)":
                st.session_state["ar_cycle_idx"] = int(chosen)

        c_sel1, c_sel2 = st.columns([2, 1])
        sel_cycle = int(c_sel1.slider("Inspect cycle index", 0, n_cyc - 1, key="ar_cycle_idx"))
        if ds["flagged_cycle_indices"]:
            c_sel2.selectbox(
                "Jump to flagged cycle",
                ["(Manual)"] + ds["flagged_cycle_indices"][:100],
                key="ar_jump_flagged",
                on_change=_sync_flagged_cycle,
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
    exp_by_ch = {e.sensor_identity: e for e in exps}
    exp_df = pd.DataFrame([e.to_dict() for e in exps])
    jr_row = jr_df.iloc[sel_cycle]

    st.caption(
        f"Dataset: **{meta.get('dataset_or_upload_id')}** | Cycle `{sel_cycle}` of `{n_cyc}` | "
        f"Joint state: **{jr_row['joint_state']}** ({jr_row['reason']})"
    )

    # 1. Grouped 14-Sensor Matrix + Filters
    st.subheader("1. Grouped 14-Physical-Sensor Matrix")
    f1, f2 = st.columns(2)
    mod_options = ["All Modalities"] + list(_MODALITY_GROUP_LABELS.values())
    sel_mod_group = f1.selectbox("Filter by modality group", mod_options, key="si_mod_filter")
    all_states = sorted({e.evidence_state for e in exps})
    sel_states = f2.multiselect("Filter by evidence state", all_states, default=all_states, key="si_state_filter")

    matrix_rows: list[dict[str, Any]] = []
    for ch in PHYSICAL_CHANNELS:
        mod_key = SENSOR_MODALITY[ch]
        grp_lbl = _MODALITY_GROUP_LABELS.get(mod_key, mod_key)
        e = exp_by_ch[ch]
        if sel_mod_group != "All Modalities" and grp_lbl != sel_mod_group:
            continue
        if e.evidence_state not in sel_states:
            continue

        is_up = ch in uploaded_set and ch not in invalid_set
        tau_c = resolve_sensor_threshold(ch, result=res)
        score = float(res.detector_probs[ch].iloc[sel_cycle]) if is_up else None
        is_flag = bool(int(res.detector_masks[ch].iloc[sel_cycle]) == 1) if is_up else False

        miss_col = f"{ch}_missing_fraction"
        if not is_up:
            miss_txt = "100% (unavail)"
        elif miss_col in feature_df.columns and np.isfinite(float(feature_df[miss_col].iloc[sel_cycle])):
            miss_txt = f"{100.0 * float(feature_df[miss_col].iloc[sel_cycle]):.1f}%"
        elif miss_col in feature_df.columns:
            miss_txt = "Unknown (summary)"
        elif e.original_observed_value is None:
            miss_txt = "100%"
        else:
            miss_txt = "0.0%"

        is_rej = getattr(e, "gate_decision", "") == "REJECT" or e.decision_state in (
            "REJECT",
            "RECONSTRUCTION_REJECTED",
        )
        if e.reconstruction_available and e.reconstructed_value is not None and e.uncertainty_lower is not None:
            gate_rec = f"{e.gate_decision or e.decision_state} ({e.reconstructed_value:.3f} {e.unit})"
            iv_txt = f"[{e.uncertainty_lower:.3f}, {e.uncertainty_upper:.3f}]"
        elif is_rej:
            gate_rec = "REJECT (Withheld)"
            iv_txt = "Withheld"
        else:
            gate_rec = "Not Triggered" if is_up and not is_flag else "Ineligible"
            iv_txt = "—"

        matrix_rows.append(
            {
                "Sensor": ch,
                "Modality Group": grp_lbl,
                "Evidence State": e.evidence_state,
                "Reliability": round(float(e.reliability_estimate), 3) if e.reliability_estimate is not None else None,
                "Missingness": miss_txt,
                "Detection (Score / tau_c)": (
                    f"{'FLAGGED' if is_flag else 'Consistent'} ({score:.3f} / {tau_c:.2f})"
                    if score is not None
                    else e.detected_status
                ),
                "Gate / Rec.": gate_rec,
                "90% Conformal Interval": iv_txt,
            }
        )
    st.dataframe(
        pd.DataFrame(matrix_rows),
        use_container_width=True,
        hide_index=True,
        height=min(560, max(160, (len(matrix_rows) + 1) * 36 + 8)),
        column_config={
            "Gate / Rec.": st.column_config.TextColumn("Gate / Rec.", width="medium"),
            "Detection (Score / tau_c)": st.column_config.TextColumn("Detection (Score / tau_c)", width="medium"),
        },
    )

    # 2. Interactive Single-Sensor Drill-Down (all 10 required telemetry attributes)
    st.subheader("2. Interactive Sensor Drill-Down (10-Point Inspection)")
    filtered_chs = [r["Sensor"] for r in matrix_rows] or list(PHYSICAL_CHANNELS)
    sel_ch = st.selectbox(
        "Select a physical sensor to inspect full telemetry, thresholds & provenance",
        filtered_chs,
        key="si_selected_sensor",
    )
    e_sel = exp_by_ch[sel_ch]
    is_up_sel = sel_ch in uploaded_set and sel_ch not in invalid_set
    tau_sel = resolve_sensor_threshold(sel_ch, result=res)
    score_sel = float(res.detector_probs[sel_ch].iloc[sel_cycle]) if is_up_sel else None
    flagged_indices = [int(i) for i in np.where(res.detector_masks[sel_ch].to_numpy(dtype=int) == 1)[0]]

    is_sel_rej = getattr(e_sel, "gate_decision", "") == "REJECT" or e_sel.decision_state in (
        "REJECT",
        "RECONSTRUCTION_REJECTED",
    )
    prov_kind = (
        "OBSERVED"
        if e_sel.detected_status == "OBSERVED"
        else (
            "RECONSTRUCTED"
            if e_sel.reconstruction_available
            else ("REJECTED" if is_sel_rej else "UNAVAILABLE")
        )
    )
    obs_txt = f"{e_sel.original_observed_value:.3f} {e_sel.unit}" if e_sel.original_observed_value is not None else "Unavailable"
    if e_sel.reconstruction_available and e_sel.reconstructed_value is not None:
        rec_card_val = f"{e_sel.reconstructed_value:.3f} {e_sel.unit}"
        rec_card_tone = "info"
        iv_card_val = f"[{e_sel.uncertainty_lower:.3f}, {e_sel.uncertainty_upper:.3f}]"
        iv_sub = f"Width: {e_sel.uncertainty_width:.3f} {e_sel.unit} (90% target)"
    elif is_sel_rej:
        rec_card_val = "Withheld (REJECT)"
        rec_card_tone = "fail"
        iv_card_val = "Withheld"
        iv_sub = str(e_sel.abstention_reason or "EvidenceGate rejected reconstruction")
    else:
        rec_card_val = "Not Needed" if is_up_sel and e_sel.detected_status == "OBSERVED" else "Unavailable"
        rec_card_tone = "pass" if rec_card_val == "Not Needed" else "muted"
        iv_card_val = "—"
        iv_sub = "No reconstruction interval required"

    state_tone = (
        "pass"
        if e_sel.evidence_state == "PRESENT_AND_HEALTHY"
        else ("warn" if e_sel.evidence_state in ("PRESENT_AND_SUSPECT", "PRESENT_AND_DEGRADED") else "fail")
    )

    st.markdown(
        f'<div class="veyra-muted-box">'
        f'<b>{e_sel.sensor_identity}</b> &bull; {_MODALITY_GROUP_LABELS.get(e_sel.physical_modality, e_sel.physical_modality)} &bull; '
        f'Unit: <code>{e_sel.unit}</code> &nbsp; {status_pill(e_sel.evidence_state, state_tone)} &nbsp; {provenance_badge(prov_kind)}'
        f'</div>',
        unsafe_allow_html=True,
    )

    render_kpi_grid(
        [
            {"label": "Observed Value", "value": obs_txt, "sub": f"Cycle {sel_cycle} | Rel: {f'{e_sel.reliability_estimate:.3f}' if e_sel.reliability_estimate is not None else 'N/A'}"},
            {"label": "Score / Boundary tau_c", "value": f"{score_sel:.3f} / {tau_sel:.2f}" if score_sel is not None else "Unavailable", "sub": f"Suspect band: [{0.5*tau_sel:.2f}, {tau_sel:.2f})", "tone": "fail" if (score_sel is not None and score_sel >= tau_sel) else "pass"},
            {"label": f"Reconstructed ({e_sel.decision_state})", "value": rec_card_val, "sub": iv_card_val if iv_card_val != "—" else iv_sub, "tone": rec_card_tone},
            {"label": "Historical Flagged Events", "value": f"{len(flagged_indices)} / {n_cyc} cyc", "sub": f"Recovery: {e_sel.recovery_state}", "tone": "warn" if flagged_indices else "pass"},
        ],
        min_card_px=195,
    )

    if flagged_indices:
        st.warning(
            f"**Anomaly cycles detected on `{sel_ch}`:** {flagged_indices[:25]}"
            + (" ..." if len(flagged_indices) > 25 else "")
        )

    ch_col1, ch_col2 = st.columns(2)
    with ch_col1:
        st.plotly_chart(
            plot_single_sensor_multicycle(feature_df, res, sel_ch, is_uploaded=is_up_sel),
            use_container_width=True,
        )
    with ch_col2:
        if is_up_sel:
            st.plotly_chart(plot_sensor_detector_history(res, sel_ch, tau_sel), use_container_width=True)
        else:
            st.info(f"`{sel_ch}` was not validly uploaded in this dataset; detector history unavailable.")

    ing = staged.get("ing") if staged else None
    if ing is not None and getattr(ing, "scan_report", None) is not None:
        matched_cp = [c for c in ing.scan_report.channel_profiles if c.sensor == sel_ch]
        if matched_cp and matched_cp[0].representative_waveform:
            with st.expander(f"Representative Raw Cycle Waveform — {sel_ch} ({e_sel.unit})", expanded=False):
                st.plotly_chart(
                    plot_representative_waveform(
                        matched_cp[0].representative_waveform,
                        sel_ch,
                        matched_cp[0].representative_raw_length,
                    ),
                    use_container_width=True,
                )

    st.markdown(
        f'<div class="veyra-muted-box">'
        f'{provenance_badge(prov_kind)} &nbsp; '
        f'<b>Method:</b> <code>{e_sel.reconstruction_method}</code> &bull; '
        f'<b>Justification:</b> {e_sel.justification}'
        f'</div>',
        unsafe_allow_html=True,
    )
    with st.expander(f"Structured Provenance Details — {sel_ch}", expanded=False):
        st.json(
            {
                "sensor_identity": e_sel.sensor_identity,
                "unit": e_sel.unit,
                "evidence_state": e_sel.evidence_state,
                "provenance_classification": prov_kind,
                "original_observed_value": e_sel.original_observed_value,
                "reconstructed_value": e_sel.reconstructed_value,
                "uncertainty_interval_90": [e_sel.uncertainty_lower, e_sel.uncertainty_upper],
                "decision_state": e_sel.decision_state,
                "recovery_state": e_sel.recovery_state,
                "supporting_evidence": e_sel.supporting_evidence,
                "conflicting_evidence": e_sel.conflicting_evidence,
                "reconstruction_method": e_sel.reconstruction_method,
                "abstention_reason": e_sel.abstention_reason,
            }
        )

    with st.expander("Cross-Sensor Normalized Comparison (Dimensionless Scale: Value / Train Sigma)", expanded=False):
        st.caption(
            "Note: Physical units (bar, W, l/min, degC, mm/s) are never compared on shared raw scales; "
            "the right chart normalizes each channel strictly by its training standard deviation."
        )
        c_cmp1, c_cmp2 = st.columns(2)
        with c_cmp1:
            st.plotly_chart(plot_reliability_comparison(exp_df), use_container_width=True)
        with c_cmp2:
            st.plotly_chart(
                plot_uncertainty_intervals_by_sensor(exp_df, scales=system["scales"]),
                use_container_width=True,
            )
