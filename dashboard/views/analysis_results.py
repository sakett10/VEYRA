"""Analysis Results view: system verdict, validity checks, multi-cycle health, reconstruction & explanations."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from dashboard.charts import (
    plot_reliability_comparison,
    plot_single_sensor_multicycle,
    plot_uncertainty_intervals_by_sensor,
)
from dashboard.state import is_analysis_current, load_p34_validation_artifacts
from dashboard.theme import render_kpi_grid, status_pill
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.product import (
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
    multi_cycle_summary_to_csv,
    multi_cycle_summary_to_json,
)


def render_analysis_results(system: dict[str, Any]) -> None:
    st.header("Analysis Results")
    staged = st.session_state.get("veyra_staged")
    analysis = st.session_state.get("veyra_analysis")
    inv_reason = st.session_state.get("veyra_analysis_invalidated_reason")
    err_info = st.session_state.get("veyra_analysis_error")

    if err_info:
        st.error(
            f"Last analysis did not complete: {err_info['message']}. "
            "Exports are disabled until a valid analysis completes in Workspace."
        )
        return

    if not analysis:
        if inv_reason:
            st.warning(inv_reason)
        else:
            st.info("No dataset has been analysed yet. Go to Workspace to upload or load a dataset.")
        return

    if not is_analysis_current(staged, analysis):
        st.warning(
            "Displayed analysis is stale because the staged dataset or Step 2 configuration "
            "changed. Exports are blocked until you re-run 'Validate and Analyse Dataset' "
            "in Workspace."
        )
        return

    meta: dict[str, Any] = analysis["meta"]
    feature_df: pd.DataFrame = analysis["feature_df"]

    if analysis.get("insufficient_coverage"):
        cs = analysis["coverage_summary"]
        st.markdown(
            f'<div class="veyra-surface">'
            f'{status_pill("INSUFFICIENT EVIDENCE", "warn")} '
            f'<b>Dataset:</b> {meta.get("dataset_or_upload_id")} &bull; '
            f'<b>Analysis ID:</b> <code>{analysis.get("analysis_id", "N/A")}</code><br/>'
            f'<p class="veyra-muted" style="margin:6px 0 0 0;">{cs["explanation"]}</p>'
            f'</div>',
            unsafe_allow_html=True,
        )
        render_kpi_grid(
            [
                {"label": "Physical Sensors", "value": f"{cs['n_uploaded']} / 14", "tone": "warn"},
                {
                    "label": "Modalities",
                    "value": f"{cs.get('n_present_modalities', 0)} / 5",
                    "tone": "warn",
                },
                {"label": "Confirmed Faults", "value": str(cs["sensor_faults_confirmed"])},
                {"label": "Reconstruction", "value": "Not Eligible", "tone": "warn"},
            ],
            min_card_px=175,
        )

        exp_df = pd.DataFrame([e.to_dict() for e in analysis["exps"]])
        st.dataframe(
            exp_df[["sensor_identity", "physical_modality", "unit", "original_observed_value", "evidence_state", "justification"]],
            use_container_width=True,
            hide_index=True,
        )
        return

    res = analysis["res"]
    jr_df: pd.DataFrame = analysis["jr_df"]
    ds: dict[str, Any] = analysis["dataset_summary"]
    uploaded_sensors: list[str] = analysis["uploaded_sensors"]
    invalid_sensors: list[str] = analysis["invalid_sensors"]

    status_tone = "pass" if ds["overall_status"] == "ASSESSMENT_COMPLETE" else "warn"
    st.markdown(
        f'<div class="veyra-surface">'
        f'{status_pill(ds["overall_status"].replace("_", " "), status_tone)} &nbsp; '
        f'<b>Dataset:</b> {meta.get("dataset_or_upload_id")} &bull; '
        f'<b>Analysis ID:</b> <code>{analysis.get("analysis_id", "N/A")}</code> &bull; '
        f'<b>Model:</b> <code>{meta.get("model_version", "VEYRA-RA-EGCR-P29")}</code> &bull; '
        f'<b>Timestamp:</b> <code>{str(analysis.get("analysis_timestamp", ""))[:19]}Z</code>'
        f'</div>',
        unsafe_allow_html=True,
    )

    render_kpi_grid(
        [
            {
                "label": "Cycles Analysed",
                "value": f"{ds['n_cycles_analysed']} / {ds['n_cycles_available']}",
            },
            {"label": "Physical Sensors", "value": f"{ds['n_valid_sensors']} / 14"},
            {"label": "Modalities", "value": f"{ds['n_present_modalities']} / 5"},
            {
                "label": "Flagged Cycles",
                "value": f"{len(ds['flagged_cycle_indices'])}",
                "tone": "warn" if len(ds["flagged_cycle_indices"]) > 0 else "pass",
            },
            {
                "label": "Mean Reliability",
                "value": (
                    f"{ds['mean_reliability_uploaded']:.3f}"
                    if ds["mean_reliability_uploaded"] is not None
                    else "N/A"
                ),
            },
        ],
        min_card_px=175,
    )

    # Result Validity block (strictly derived)
    rv = ds["result_validity"]
    st.subheader("Result Validity & Evidence Sufficiency")
    unc_short = (
        "Acceptable"
        if rv["reconstruction_uncertainty"].startswith("Acceptable")
        else ("Unavailable" if "Unavailable" in rv["reconstruction_uncertainty"] else "Undercovered")
    )
    render_kpi_grid(
        [
            {
                "label": "Data Quality",
                "value": rv["data_quality"],
                "tone": "pass" if rv["data_quality"] == "Pass" else "warn",
            },
            {
                "label": "Coverage Eligibility",
                "value": rv["coverage_eligibility"],
                "tone": "pass" if rv["coverage_eligibility"] == "Pass" else "fail",
            },
            {
                "label": "Model Applicability",
                "value": rv["model_applicability"],
                "tone": "pass" if rv["model_applicability"] == "Supported" else "warn",
            },
            {
                "label": "Uncertainty Status",
                "value": unc_short,
                "tone": "pass" if unc_short == "Acceptable" else ("info" if unc_short == "Unavailable" else "warn"),
            },
            {
                "label": "Evidence Sufficiency",
                "value": rv["overall_evidence_sufficiency"],
                "tone": "pass" if rv["overall_evidence_sufficiency"] == "Sufficient" else "fail",
            },
        ],
        min_card_px=175,
    )
    if "Undercovered" in rv["reconstruction_uncertainty"]:
        st.warning(f"Uncertainty notice: {rv['reconstruction_uncertainty']}. See Model validation for per-sensor calibration details.")

    # Cycle selector for multi-cycle inspection (synchronized slider & flagged-cycle jump)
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
        sel_cycle = int(
            c_sel1.slider("Inspect cycle index", 0, n_cyc - 1, key="ar_cycle_idx")
        )
        if ds["flagged_cycle_indices"]:
            c_sel2.selectbox(
                "Jump to flagged cycle",
                ["(Manual)"] + ds["flagged_cycle_indices"][:100],
                key="ar_jump_flagged",
                on_change=_sync_flagged_cycle,
            )

    exps = (
        analysis["exps"]
        if sel_cycle == 0
        else build_sensor_explanations(
            feature_df, res, row_pos=sel_cycle, uploaded_sensors=uploaded_sensors, invalid_sensors=invalid_sensors
        )
    )
    exp_df = pd.DataFrame([e.to_dict() for e in exps])
    jr_row = jr_df.iloc[sel_cycle]
    st.caption(f"Inspecting cycle `{sel_cycle}` — Joint state: **{jr_row['joint_state']}** ({jr_row['reason']})")

    # 1. Sensor Health Overview
    st.subheader("1. Sensor Health Overview")
    health_tbl = exp_df[
        [
            "sensor_identity",
            "physical_modality",
            "evidence_state",
            "reliability_estimate",
            "fault_hypothesis",
            "decision_state",
            "reconstruction_available",
        ]
    ].rename(
        columns={
            "sensor_identity": "Sensor",
            "physical_modality": "Modality",
            "evidence_state": "Evidence State",
            "reliability_estimate": "Reliability Score",
            "fault_hypothesis": "Detected Issue / Hypothesis",
            "decision_state": "Reconstruction Gate",
            "reconstruction_available": "Rec. Available",
        }
    )
    st.dataframe(health_tbl, use_container_width=True, hide_index=True)
    st.plotly_chart(plot_reliability_comparison(exp_df), use_container_width=True)

    # 2. Fault Detection & Equipment Condition
    st.subheader("2. Fault Detection & Equipment Condition")
    fault_records = [e for e in exps if e.evidence_state in ("PRESENT_AND_SUSPECT", "PRESENT_AND_DEGRADED", "PRESENT_AND_QUARANTINED")]
    if fault_records:
        for e in fault_records:
            conf_label = "Suspected" if e.evidence_state == "PRESENT_AND_SUSPECT" else "Confirmed (detector threshold)"
            st.warning(
                f"**{e.sensor_identity} ({conf_label})** — Cycle {sel_cycle}: {e.fault_hypothesis}. "
                f"Supporting peers: {', '.join(e.supporting_evidence) or 'None'}. "
                f"Cross-modal note: {'; '.join(e.conflicting_evidence) or 'Cross-modal divergence detected'}."
            )
    else:
        st.success(f"No physical sensor faults flagged in cycle {sel_cycle} among uploaded channels.")

    with st.expander("Equipment Condition Diagnosis (Native Profile Targets, Separated from Sensor Faults)", expanded=False):
        diag_rows = []
        for target in EQUIPMENT_TARGETS:
            true_v = int(feature_df[target].iloc[sel_cycle]) if target in feature_df.columns else None
            diag_rows.append(
                {
                    "Component": target,
                    "Predicted State": int(res.diagnosis_predictions[target].iloc[sel_cycle]),
                    "Native Label (if present)": true_v,
                    "Classifier Score (Uncalibrated)": round(
                        float(res.diagnosis_confidence[target].iloc[sel_cycle]), 3
                    ),
                    "Abstained": bool(res.diagnosis_abstain[target].iloc[sel_cycle]),
                    "Decision State": str(res.diagnosis_decision_states[target].iloc[sel_cycle]),
                }
            )
        st.dataframe(pd.DataFrame(diag_rows), use_container_width=True, hide_index=True)

    # 3. Reconstruction & Uncertainty
    st.subheader("3. Reconstruction & Conformal Uncertainty")
    st.plotly_chart(plot_uncertainty_intervals_by_sensor(exp_df, scales=system["scales"]), use_container_width=True)

    sel_sensor_mc = st.selectbox("Inspect sensor signal & reconstruction across cycles", list(PHYSICAL_CHANNELS), key="ar_mc_sensor")
    is_up = sel_sensor_mc in set(uploaded_sensors) and sel_sensor_mc not in set(invalid_sensors)
    st.plotly_chart(
        plot_single_sensor_multicycle(feature_df, res, sel_sensor_mc, is_uploaded=is_up),
        use_container_width=True,
    )
    val_arts = load_p34_validation_artifacts()
    val_summ = val_arts.get("summary", {})
    macro_cov = val_summ.get("overall_mean_sensor_coverage")
    micro_cov = val_summ.get("overall_micro_pooled_coverage")
    under_list = val_summ.get("undercovered_sensors", [])
    cov_detail = (
        f"Empirical benchmark coverage: macro sensor mean = {macro_cov:.4f}"
        + (f", micro pooled = {micro_cov:.4f}" if micro_cov is not None else "")
        + (
            f"; undercovered sensors (< 0.90): {', '.join(under_list)}."
            if under_list
            else "."
        )
        if macro_cov is not None
        else "See Model validation for empirical per-sensor conformal coverage."
    )
    st.caption(
        "Split-conformal interval note: Nominal target coverage is 90% (alpha=0.10, split-conformal "
        f"calibrated on held-out validation cycles, not a Bayesian posterior probability). {cov_detail}"
    )

    # 4. Evidence & Explanations
    st.subheader("4. Evidence & Explanations")
    for e in exps:
        with st.expander(f"{e.sensor_identity} — {e.evidence_state} ({e.detected_status})", expanded=(e.evidence_state != "PRESENT_AND_HEALTHY")):
            st.write(e.justification)
            st.json(
                {
                    "observed_value": e.original_observed_value,
                    "reconstructed_value": e.reconstructed_value,
                    "uncertainty_interval": [e.uncertainty_lower, e.uncertainty_upper],
                    "supporting_evidence": e.supporting_evidence,
                    "conflicting_evidence": e.conflicting_evidence,
                    "reconstruction_method": e.reconstruction_method,
                    "abstention_reason": e.abstention_reason,
                }
            )

    # Exports (2x2 layout so buttons remain readable across desktop and tablet viewports)
    st.subheader("Export Results")
    dl_r1_1, dl_r1_2 = st.columns(2)
    dl_r1_1.download_button(
        f"Cycle {sel_cycle} Explanations (JSON)",
        data=explanations_to_json(exps),
        file_name=f"veyra_cycle_{sel_cycle}_explanations.json",
        mime="application/json",
        use_container_width=True,
    )
    dl_r1_2.download_button(
        f"Cycle {sel_cycle} Explanations (CSV)",
        data=explanations_to_csv(exps),
        file_name=f"veyra_cycle_{sel_cycle}_explanations.csv",
        mime="text/csv",
        use_container_width=True,
    )
    dl_r2_1, dl_r2_2 = st.columns(2)
    dl_r2_1.download_button(
        "Multi-Cycle Summary (JSON)",
        data=multi_cycle_summary_to_json(ds),
        file_name="veyra_multicycle_summary.json",
        mime="application/json",
        use_container_width=True,
    )
    dl_r2_2.download_button(
        "Multi-Cycle Summary (CSV)",
        data=multi_cycle_summary_to_csv(ds),
        file_name="veyra_multicycle_summary.csv",
        mime="text/csv",
        use_container_width=True,
    )
