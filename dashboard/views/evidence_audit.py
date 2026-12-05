"""Page 5 — Evidence & Audit: OBSERVED/INFERRED/RECONSTRUCTED/UNAVAILABLE/REJECTED ledger, timeline & exports."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from dashboard.state import get_execution_state, guard_export_freshness, is_analysis_current
from dashboard.theme import (
    execution_state_badge,
    provenance_badge,
    render_kpi_grid,
    status_pill,
)
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.product import (
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
    multi_cycle_summary_to_csv,
    multi_cycle_summary_to_json,
)


def _classify_provenance_kind(e: Any) -> str:
    if getattr(e, "value_lifecycle", ""):
        return str(e.value_lifecycle)
    is_rej = getattr(e, "gate_decision", "") == "REJECT" or e.decision_state in (
        "REJECT",
        "RECONSTRUCTION_REJECTED",
    )
    if e.evidence_state in ("MISSING_FROM_UPLOAD", "PRESENT_BUT_INVALID", "INSUFFICIENT_EVIDENCE"):
        return "REJECTED" if is_rej else "UNAVAILABLE"
    if is_rej:
        return "REJECTED"
    if e.reconstruction_available:
        return "RECONSTRUCTED"
    if e.detected_status == "INFERRED":
        return "INFERRED"
    return "OBSERVED"


def render_evidence_audit(system: dict[str, Any]) -> None:
    exec_badge = execution_state_badge(get_execution_state())
    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">FORENSIC DECISION TRACE &amp; EXPORT GOVERNANCE</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.68rem; font-weight:700;">Evidence &amp; Audit</h1>'
        f'<p class="veyra-muted" style="margin:0;">{exec_badge} &nbsp; '
        "Clear separation across OBSERVED, INFERRED, RECONSTRUCTED, UNAVAILABLE, and REJECTED records. "
        "Trace every conclusion back to cross-modal peer evidence, EvidenceGate bounds, and freshness-guarded exports.</p>"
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
            "Exports are blocked until a valid analysis completes in Overview."
        )
        return

    if not analysis:
        if inv_reason:
            st.warning(inv_reason)
        else:
            st.info("No dataset has been analysed yet. Go to Overview to upload or load a dataset.")
    elif not is_analysis_current(staged, analysis):
        st.warning(
            "Displayed analysis is stale because the staged dataset or Step 2 configuration changed. "
            "Exports are blocked until you re-run 'Validate and Analyse Dataset' in Overview."
        )
    else:
        meta: dict[str, Any] = analysis["meta"]
        feature_df: pd.DataFrame = analysis["feature_df"]
        sig_short = str(analysis.get("source_signature") or "")[:12]

        st.markdown(
            '<div class="veyra-muted-box">'
            f'<b>Provenance Taxonomy Legend:</b> &nbsp; '
            f'{provenance_badge("OBSERVED")} &nbsp; '
            f'{provenance_badge("RECONSTRUCTED")} &nbsp; '
            f'{provenance_badge("INFERRED")} &nbsp; '
            f'{provenance_badge("UNAVAILABLE")} &nbsp; '
            f'{provenance_badge("REJECTED")}'
            '</div>',
            unsafe_allow_html=True,
        )

        if analysis.get("insufficient_coverage"):
            cs = analysis["coverage_summary"]
            st.markdown(
                f'<div class="veyra-surface">{status_pill("INSUFFICIENT EVIDENCE — AUDIT LOGGED", "warn")} &nbsp; '
                f'<b>Dataset:</b> {meta.get("dataset_or_upload_id")} &bull; '
                f'<b>Analysis ID:</b> <code>{analysis.get("analysis_id")}</code> &bull; '
                f'<b>Signature:</b> <code>{sig_short}</code><br/>'
                f'<p class="veyra-muted" style="margin:6px 0 0 0;">{cs["explanation"]}</p></div>',
                unsafe_allow_html=True,
            )
            audit_rows = [
                {
                    "Sensor": e.sensor_identity,
                    "Modality": e.physical_modality,
                    "Provenance Class": _classify_provenance_kind(e),
                    "Evidence State": e.evidence_state,
                    "Gate Decision": e.decision_state,
                    "Justification": e.justification,
                }
                for e in analysis["exps"]
            ]
            st.dataframe(pd.DataFrame(audit_rows), use_container_width=True, hide_index=True)
        else:
            res = analysis["res"]
            jr_df: pd.DataFrame = analysis["jr_df"]
            ds: dict[str, Any] = analysis["dataset_summary"]
            uploaded_sensors: list[str] = analysis["uploaded_sensors"]
            invalid_sensors: list[str] = analysis["invalid_sensors"]
            rv = ds["result_validity"]

            st.markdown(
                f'<div class="veyra-surface">'
                f'{status_pill(ds["overall_status"].replace("_", " "), "pass" if ds["overall_status"] == "ASSESSMENT_COMPLETE" else "warn")} &nbsp; '
                f'<b>Dataset:</b> {meta.get("dataset_or_upload_id")} &bull; '
                f'<b>Analysis ID:</b> <code>{analysis.get("analysis_id")}</code> &bull; '
                f'<b>Signature:</b> <code>{sig_short}</code> &bull; '
                f'<b>Timestamp:</b> <code>{str(analysis.get("analysis_timestamp", ""))[:19]}Z</code>'
                f'</div>',
                unsafe_allow_html=True,
            )

            n_cyc = len(feature_df)
            sel_cycle = 0
            if n_cyc > 1:
                if "ea_cycle_idx" not in st.session_state or int(st.session_state["ea_cycle_idx"]) >= n_cyc:
                    st.session_state["ea_cycle_idx"] = 0
                sel_cycle = int(st.slider("Audit cycle index", 0, n_cyc - 1, key="ea_cycle_idx"))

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
            jr_row = jr_df.iloc[sel_cycle]

            # 1. Sensor Provenance Ledger
            st.subheader(f"1. Sensor Provenance Ledger (Cycle {sel_cycle})")
            ledger_rows = []
            counts_p = {"OBSERVED": 0, "RECONSTRUCTED": 0, "INFERRED": 0, "UNAVAILABLE": 0, "REJECTED": 0}
            for e in exps:
                pkind = _classify_provenance_kind(e)
                counts_p[pkind] = counts_p.get(pkind, 0) + 1
                ledger_rows.append(
                    {
                        "Sensor": e.sensor_identity,
                        "Provenance Class": pkind,
                        "Evidence State": e.evidence_state,
                        "Reliability": round(float(e.reliability_estimate), 3) if e.reliability_estimate is not None else None,
                        "Observed": f"{e.original_observed_value:.3f}" if e.original_observed_value is not None else "Unavailable",
                        "Reconstructed": f"{e.reconstructed_value:.3f}" if (e.reconstruction_available and e.reconstructed_value is not None) else ("Withheld" if e.decision_state == "REJECT" else "—"),
                        "Gate": e.decision_state,
                        "Supporting Evidence": "; ".join(e.supporting_evidence) or "None",
                    }
                )
            render_kpi_grid(
                [
                    {"label": "OBSERVED", "value": str(counts_p["OBSERVED"]), "tone": "pass"},
                    {"label": "RECONSTRUCTED / INFERRED", "value": str(counts_p["RECONSTRUCTED"] + counts_p["INFERRED"]), "tone": "info"},
                    {"label": "UNAVAILABLE", "value": str(counts_p["UNAVAILABLE"]), "tone": "muted"},
                    {"label": "REJECTED", "value": str(counts_p["REJECTED"]), "tone": "fail" if counts_p["REJECTED"] > 0 else "pass"},
                ],
                min_card_px=165,
            )
            st.dataframe(
                pd.DataFrame(ledger_rows),
                use_container_width=True,
                hide_index=True,
                height=min(560, max(160, (len(ledger_rows) + 1) * 36 + 8)),
                column_config={
                    "Gate": st.column_config.TextColumn("Gate", width="medium"),
                    "Supporting Evidence": st.column_config.TextColumn("Supporting Evidence", width="large"),
                },
            )

            # 2. End-to-End Decision Timeline
            st.subheader(f"2. End-to-End Decision Timeline (Cycle {sel_cycle})")
            ing = staged.get("ing") if staged else None
            scan_non_finite = ing.n_non_finite_values if ing else 0
            raw_samples_cnt = ing.total_raw_samples if ing else len(feature_df) * 14
            n_flagged = sum(1 for e in exps if e.evidence_state in ("PRESENT_AND_QUARANTINED", "PRESENT_AND_DEGRADED"))
            n_suspect = sum(1 for e in exps if e.evidence_state == "PRESENT_AND_SUSPECT")

            timeline_rows = [
                {
                    "Stage": "01. Input Evidence & Scan",
                    "Status": "VERIFIED",
                    "Trace Summary": f"Source={meta.get('input_source')}, samples={raw_samples_cnt:,}, non-finite={scan_non_finite}",
                },
                {
                    "Stage": "02. Cross-Modal Coverage Gate",
                    "Status": rv["coverage_eligibility"],
                    "Trace Summary": f"{ds['n_valid_sensors']}/14 valid channels across {ds['n_present_modalities']}/5 modalities.",
                },
                {
                    "Stage": "03. Anomaly Detection & Guard",
                    "Status": "FLAGGED" if n_flagged else "CLEAN",
                    "Trace Summary": f"{n_flagged} sensor(s) >= calibrated tau_c; {n_suspect} suspect in [0.50*tau_c, tau_c).",
                },
                {
                    "Stage": "04. Sensor Reliability Weighting",
                    "Status": "COMPLETE",
                    "Trace Summary": f"Mean heuristic reliability={ds['mean_reliability_uploaded']} (reconstructed capped <=0.50 / <=0.25).",
                },
                {
                    "Stage": "05. EvidenceGate & Conformal Bounds",
                    "Status": "REJECTED" if counts_p["REJECTED"] > 0 else ("ACTIVE" if counts_p["RECONSTRUCTED"] > 0 else "OBSERVED"),
                    "Trace Summary": f"{counts_p['RECONSTRUCTED']} reconstructed; {counts_p['REJECTED']} REJECT abstentions; alpha=0.10 val-calibrated.",
                },
                {
                    "Stage": "06. Provenance & Joint Reasoning",
                    "Status": str(jr_row["joint_state"]),
                    "Trace Summary": f"{jr_row['reason']}; provenance sealed under {analysis.get('analysis_id')}.",
                },
            ]
            st.dataframe(
                pd.DataFrame(timeline_rows),
                use_container_width=True,
                hide_index=True,
                height=(len(timeline_rows) + 1) * 36 + 8,
            )

            # 3. Expandable Technical Details
            st.subheader("3. Supporting Justification & Expandable Technical Records")
            with st.expander("Equipment Condition Diagnosis (Native Profile Targets, Separated from Sensor Faults)", expanded=False):
                diag_rows = []
                for target in EQUIPMENT_TARGETS:
                    true_v = int(feature_df[target].iloc[sel_cycle]) if target in feature_df.columns else None
                    diag_rows.append(
                        {
                            "Component": target,
                            "Predicted State": int(res.diagnosis_predictions[target].iloc[sel_cycle]),
                            "Native Label (if present)": true_v,
                            "Classifier Score (Uncalibrated)": round(float(res.diagnosis_confidence[target].iloc[sel_cycle]), 3),
                            "Abstained": bool(res.diagnosis_abstain[target].iloc[sel_cycle]),
                            "Decision State": str(res.diagnosis_decision_states[target].iloc[sel_cycle]),
                        }
                    )
                st.dataframe(pd.DataFrame(diag_rows), use_container_width=True, hide_index=True)

            for e in exps:
                pkind = _classify_provenance_kind(e)
                with st.expander(
                    f"{e.sensor_identity} — {pkind} | {e.evidence_state} | Gate: {e.decision_state}",
                    expanded=(e.evidence_state != "PRESENT_AND_HEALTHY"),
                ):
                    st.write(e.justification)
                    st.json(
                        {
                            "provenance_class": pkind,
                            "gate_decision": getattr(e, "gate_decision", ""),
                            "observed_value": e.original_observed_value,
                            "reconstructed_value": e.reconstructed_value,
                            "uncertainty_interval": [e.uncertainty_lower, e.uncertainty_upper],
                            "supporting_evidence": e.supporting_evidence,
                            "conflicting_evidence": e.conflicting_evidence,
                            "reconstruction_method": e.reconstruction_method,
                            "recovery_state": e.recovery_state,
                            "abstention_reason": e.abstention_reason,
                        }
                    )

            with st.expander("Recovery History & Pipeline Execution Trace Log", expanded=False):
                rec_trace = analysis.get("recovery_trace")
                if rec_trace is not None and not rec_trace.empty:
                    non_healthy = rec_trace[rec_trace["sensor_state"] != "HEALTHY"]
                    st.caption(
                        f"Sequential recovery trace executed across {len(feature_df)} cycle(s): "
                        f"{len(non_healthy)} non-healthy transition/holdover step(s) recorded."
                    )
                    st.dataframe(
                        non_healthy if not non_healthy.empty else rec_trace.head(28),
                        use_container_width=True,
                        hide_index=True,
                    )
                ingest_ev = st.session_state.get("veyra_last_ingest_progress", [])
                ana_ev = st.session_state.get("veyra_last_analysis_progress", [])
                if ingest_ev or ana_ev:
                    st.dataframe(pd.DataFrame(ingest_ev + ana_ev), use_container_width=True, hide_index=True)
                st.caption("Interactive fault-to-recovery step-through is also available in Recovery Studio Step E.")

            # 4. Guarded Exports
            st.subheader("4. Export Freshness-Guarded Audit Artifacts")
            guard_export_freshness(staged, analysis)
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

    with st.expander("System Reference, 7-State Taxonomy, Binary .32 Policy & Safety Scope", expanded=False):
        st.markdown(
            "**7-State Evidence Taxonomy:** `PRESENT_AND_HEALTHY` (`score < 0.50*tau_c`), `PRESENT_AND_SUSPECT` "
            "(`[0.50*tau_c, tau_c)` or probation), `PRESENT_AND_DEGRADED` (`DEGRADED` gate), `PRESENT_AND_QUARANTINED` "
            "(`score >= tau_c` or std guard), `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`.\n\n"
            "**Binary `.32` Policy:** Never silently guesses `float32`/`int32`; requires explicit `BinaryFormatSpec`.\n\n"
            "**Safety Scope (`D009`):** Research prototype validated on UCI Hydraulic Systems (ID `447`, DOI `10.24432/C5CW21`); "
            "not safety-certified for closed-loop industrial control."
        )
