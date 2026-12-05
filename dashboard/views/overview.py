"""Page 1 — Operations Overview: 10-second system triage, provenance summary, jump links & data acquisition."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.charts import (
    plot_cycle_trend,
    plot_evidence_state_distribution,
    plot_representative_waveform,
)
from dashboard.state import (
    RAW_EXTRACTED_DIR,
    compute_files_signature,
    compute_manual_signature,
    get_execution_state,
    ingest_files_with_progress,
    invalidate_stale_analysis,
    is_analysis_current,
    run_analysis_into_state,
)
from dashboard.theme import execution_state_badge, render_kpi_grid, status_pill
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product import CHANNEL_UNITS, BinaryFormatSpec, ScanStatus, ingest_manual_input
from veyra.product.ingestion.sensor_mapping import find_duplicate_sensor_mappings

SUPPORTED_UPLOAD_EXTS = [
    "csv",
    "tsv",
    "txt",
    "dat",
    "json",
    "jsonl",
    "xml",
    "parquet",
    "feather",
    "npy",
    "npz",
    "mat",
    "32",
    "zip",
    "tar",
    "gz",
    "tgz",
]

_INGEST_STAGE_ORDER: dict[ScanStatus, int] = {
    ScanStatus.NOT_STARTED: 0,
    ScanStatus.READING_FILES: 1,
    ScanStatus.PARSING: 2,
    ScanStatus.MAPPING_SENSORS: 3,
    ScanStatus.PROFILING: 4,
    ScanStatus.VALIDATING: 5,
    ScanStatus.COMPLETE: 6,
    ScanStatus.COMPLETED_WITH_WARNINGS: 6,
    ScanStatus.FAILED: 6,
}


def _navigate_to(target_section: str) -> None:
    st.session_state["veyra_nav"] = target_section


def _clear_mapping_widget_keys() -> None:
    for k in list(st.session_state.keys()):
        if k.startswith("ws_map_") or k in ("ws_expected_hz", "ws_ts_col", "ws_missing_policy"):
            st.session_state.pop(k, None)


def _ingest_with_live_ui_progress(
    sig: str,
    files: list[tuple[str, bytes]],
    *,
    upload_id: str,
    mode: str,
    column_mapping: dict[str, str] | None,
    timestamp_col: str | None,
    expected_hz: float | None,
    missing_policy: str,
    binary_spec: BinaryFormatSpec | None,
) -> tuple[Any, bool]:
    """Run ``ingest_files_with_progress`` wired to a live Streamlit progress bar."""
    events: list[dict[str, Any]] = []
    prog_slot = st.empty()
    status_slot = st.empty()

    def _cb(stage: ScanStatus, detail: str, cur: int, tot: int) -> None:
        events.append({"stage": str(stage), "detail": detail, "current": cur, "total": tot})
        stage_idx = _INGEST_STAGE_ORDER.get(stage, 1)
        if stage == ScanStatus.PARSING and tot > 0:
            frac = min(max((1.0 + cur / float(tot)) / 6.0, 0.0), 1.0)
        else:
            frac = min(max(stage_idx / 6.0, 0.0), 1.0)
        prog_slot.progress(frac, text=f"{stage}: {detail}")
        status_slot.caption(f"Stage {stage_idx}/6 — {stage}: {detail}")

    ing, cache_hit = ingest_files_with_progress(
        sig,
        files,
        upload_id=upload_id,
        mode=mode,
        column_mapping=column_mapping,
        timestamp_col=timestamp_col,
        expected_hz=expected_hz,
        missing_policy=missing_policy,
        binary_spec=binary_spec,
        progress_callback=_cb,
    )
    st.session_state["veyra_last_ingest_progress"] = events
    prog_slot.empty()
    status_slot.empty()
    return ing, cache_hit


def _render_stepper(current_step: int, has_current_analysis: bool) -> None:
    steps = [
        (1, "01. Load Dataset"),
        (2, "02. Map & Configure"),
        (3, "03. Scan & Validate"),
        (4, "04. Run Pipeline"),
        (5, "05. Inspect & Audit"),
    ]
    cells = []
    for num, label in steps:
        if has_current_analysis and num <= 5:
            cls = "veyra-step veyra-step-done" if num < 5 else "veyra-step veyra-step-active"
        elif num < current_step:
            cls = "veyra-step veyra-step-done"
        elif num == current_step:
            cls = "veyra-step veyra-step-active"
        else:
            cls = "veyra-step"
        cells.append(f'<div class="{cls}">{label}</div>')
    st.markdown(f'<div class="veyra-stepper">{"".join(cells)}</div>', unsafe_allow_html=True)


def _render_workspace_jump_links() -> None:
    """Provide meaningful operational navigation from Overview to detailed workspaces."""
    st.markdown("##### Direct Workspace Triage")
    j1, j2, j3, j4 = st.columns(4)
    j1.button(
        "Sensor Intelligence ->",
        key="ov_jump_si",
        on_click=_navigate_to,
        args=("Sensor Intelligence",),
        use_container_width=True,
    )
    j2.button(
        "Recovery Studio ->",
        key="ov_jump_rs",
        on_click=_navigate_to,
        args=("Recovery Studio",),
        use_container_width=True,
    )
    j3.button(
        "Model Validation ->",
        key="ov_jump_mv",
        on_click=_navigate_to,
        args=("Model Validation",),
        use_container_width=True,
    )
    j4.button(
        "Evidence & Audit ->",
        key="ov_jump_ea",
        on_click=_navigate_to,
        args=("Evidence & Audit",),
        use_container_width=True,
    )


def _render_executive_status(
    staged: dict[str, Any] | None,
    analysed: dict[str, Any] | None,
) -> None:
    """Render live 10-second operations status strictly from active session state."""
    inv_reason = st.session_state.get("veyra_analysis_invalidated_reason")
    err_info = st.session_state.get("veyra_analysis_error")
    has_current = is_analysis_current(staged, analysed)
    exec_state = get_execution_state(st.session_state, staged, analysed)
    exec_badge = execution_state_badge(exec_state)

    if err_info:
        st.markdown(
            f'<div class="veyra-surface">{exec_badge} &nbsp; {status_pill("PIPELINE FAILED", "fail")} '
            f'<div class="veyra-muted" style="margin-top:8px;">{err_info["message"]} '
            f"Staged inputs remain intact below; previous results are never displayed as current.</div></div>",
            unsafe_allow_html=True,
        )
        _render_workspace_jump_links()
        return

    if not analysed or not has_current:
        staged_label = staged["dataset_name"] if staged else "None staged"
        pill = status_pill("STALE — RE-RUN REQUIRED", "warn") if inv_reason else status_pill("AWAITING EXECUTION", "muted")
        note = inv_reason if inv_reason else (
            "Load the verified UCI Hydraulic sample dataset or upload external multi-sensor files below to inspect live telemetry."
        )
        st.markdown(
            f'<div class="veyra-surface">{exec_badge} &nbsp; {pill} &nbsp; '
            f'<b>Staged Source:</b> {staged_label} &bull; '
            f'<b>Last Analysis Timestamp:</b> <code>Unavailable (no active run)</code>'
            f'<div class="veyra-muted" style="margin-top:6px;">{note}</div></div>',
            unsafe_allow_html=True,
        )
        render_kpi_grid(
            [
                {"label": "System Health Status", "value": "Unavailable", "sub": "Run analysis or open Recovery Studio", "tone": "muted"},
                {"label": "Sensor Inventory", "value": "Unavailable / 14", "sub": "5 physical modalities defined"},
                {"label": "Active Anomalies", "value": "Unavailable", "sub": "Pending pipeline execution"},
                {"label": "Reconstruction Eligibility", "value": "Unavailable", "sub": "Requires >=8 ch & >=3 modalities"},
            ],
            min_card_px=195,
        )
        _render_workspace_jump_links()
        return

    meta = analysed["meta"]
    ts_str = f"{str(analysed.get('analysis_timestamp', ''))[:19]}Z"
    aid = str(analysed.get("analysis_id", "N/A"))

    if analysed.get("insufficient_coverage"):
        cs = analysed["coverage_summary"]
        exps = analysed["exps"]
        st.markdown(
            f'<div class="veyra-surface">{exec_badge} &nbsp; {status_pill("INSUFFICIENT COVERAGE — ABSTAINED", "warn")} '
            f'&nbsp; <b>Source:</b> {meta.get("dataset_or_upload_id")} &bull; '
            f'<b>Analysis ID:</b> <code>{aid}</code> &bull; '
            f'<b>Timestamp:</b> <code>{ts_str}</code>'
            f'<div class="veyra-muted" style="margin-top:6px;">{cs["explanation"]}</div></div>',
            unsafe_allow_html=True,
        )
        render_kpi_grid(
            [
                {"label": "System Status", "value": "Insufficient Evidence", "sub": "Honest abstention active", "tone": "warn"},
                {"label": "Sensor Inventory", "value": f"{cs['n_uploaded']} / 14", "sub": f"{cs.get('n_present_modalities', 0)}/5 modalities", "tone": "warn"},
                {"label": "Confirmed Anomalies", "value": "0", "sub": "Cross-modal baseline absent"},
                {"label": "Reconstruction Eligible", "value": "0 (Rejected)", "sub": "Requires >=8 ch & >=3 mod", "tone": "fail"},
            ],
            min_card_px=195,
        )
        state_counts: dict[str, int] = {}
        for e in exps:
            state_counts[e.evidence_state] = state_counts.get(e.evidence_state, 0) + 1
        st.plotly_chart(plot_evidence_state_distribution(state_counts), use_container_width=True)
        _render_workspace_jump_links()
        return

    ds = analysed["dataset_summary"]
    exps_0 = analysed["exps"]
    res = analysed["res"]
    feature_df = analysed["feature_df"]
    jr_df = analysed["jr_df"]
    rv = ds["result_validity"]
    n_cyc = len(feature_df)
    n_flagged_cycles = len(ds["flagged_cycle_indices"])

    st.markdown(
        f'<div class="veyra-surface">'
        f'{exec_badge} &nbsp; {status_pill(ds["overall_status"].replace("_", " "), "pass" if ds["overall_status"] == "ASSESSMENT_COMPLETE" else "warn")} &nbsp; '
        f'<b>Dataset:</b> {meta.get("dataset_or_upload_id")} &bull; '
        f'<b>Analysis ID:</b> <code>{aid}</code> &bull; '
        f'<b>Timestamp:</b> <code>{ts_str}</code> &bull; '
        f'<b>Model:</b> <code>{meta.get("model_version", "VEYRA-RA-EGCR-P29")}</code>'
        f'</div>',
        unsafe_allow_html=True,
    )

    focus_cyc = 0
    if n_cyc > 1:
        flagged_list = ds.get("flagged_cycle_indices") or []
        default_cyc = int(flagged_list[0]) if flagged_list else 0
        if (
            st.session_state.get("_ov_last_aid") != aid
            or "ov_cycle_idx" not in st.session_state
            or int(st.session_state["ov_cycle_idx"]) >= n_cyc
        ):
            st.session_state["_ov_last_aid"] = aid
            st.session_state["ov_cycle_idx"] = default_cyc
        focus_cyc = int(
            st.slider(
                "Overview focus cycle (defaults to first flagged cycle across multi-cycle run)",
                0,
                n_cyc - 1,
                key="ov_cycle_idx",
            )
        )

    rec_states_focus = (
        {str(k): str(v) for k, v in res.recovery_states.iloc[focus_cyc].to_dict().items()}
        if getattr(res, "recovery_states", None) is not None
        else None
    )
    if focus_cyc == 0:
        exps = exps_0
    else:
        from veyra.product import build_sensor_explanations  # noqa: PLC0415

        exps = build_sensor_explanations(
            feature_df,
            res,
            row_pos=focus_cyc,
            recovery_states=rec_states_focus,
            uploaded_sensors=analysed.get("uploaded_sensors"),
            invalid_sensors=analysed.get("invalid_sensors"),
        )

    state_counts = {}
    for e in exps:
        state_counts[e.evidence_state] = state_counts.get(e.evidence_state, 0) + 1

    n_healthy = state_counts.get("PRESENT_AND_HEALTHY", 0)
    n_suspect = state_counts.get("PRESENT_AND_SUSPECT", 0)
    n_degraded = state_counts.get("PRESENT_AND_DEGRADED", 0)
    n_quarantined = state_counts.get("PRESENT_AND_QUARANTINED", 0)
    n_unavailable = state_counts.get("MISSING_FROM_UPLOAD", 0) + state_counts.get("PRESENT_BUT_INVALID", 0) + state_counts.get("INSUFFICIENT_EVIDENCE", 0)
    n_rec_avail = sum(1 for e in exps if e.reconstruction_available)
    n_rej = sum(
        1
        for e in exps
        if getattr(e, "gate_decision", "") == "REJECT"
        or e.decision_state in ("REJECT", "RECONSTRUCTION_REJECTED")
    )
    n_rec_pending = sum(1 for e in exps if e.recovery_state == "RECOVERING")

    if n_quarantined > 0 or n_degraded > 0 or n_flagged_cycles > 0:
        sys_health_txt = "Fault(s) Flagged"
        sys_tone = "fail" if n_quarantined > 0 else "warn"
    elif n_suspect > 0 or n_rec_pending > 0:
        sys_health_txt = "Suspect / Recovering"
        sys_tone = "warn"
    else:
        sys_health_txt = "Healthy (Consistent)"
        sys_tone = "pass"

    render_kpi_grid(
        [
            {
                "label": "System Operational Status",
                "value": sys_health_txt,
                "sub": f"Joint (cyc {focus_cyc}): {jr_df['joint_state'].iloc[focus_cyc]}",
                "tone": sys_tone,
            },
            {
                "label": f"Sensor Distribution (Cyc {focus_cyc})",
                "value": f"{n_healthy} Healthy / {n_degraded + n_quarantined} Faulty",
                "sub": f"{n_unavailable} unavail | {ds['n_present_modalities']}/5 modalities",
                "tone": "pass" if n_degraded + n_quarantined == 0 else "warn",
            },
            {
                "label": "Active Anomaly Summary",
                "value": f"{n_degraded + n_quarantined} Ch ({n_flagged_cycles}/{ds['n_cycles_analysed']} cyc)",
                "sub": f"{n_suspect + n_rec_pending} suspect/recovering (cyc {focus_cyc})",
                "tone": "fail" if n_quarantined > 0 else ("warn" if (n_degraded > 0 or n_flagged_cycles > 0) else "pass"),
            },
            {
                "label": "Reconstruction Eligibility",
                "value": f"{rv['coverage_eligibility']} ({n_rec_avail} Active)",
                "sub": f"{n_rej} EvidenceGate REJECT | {n_unavailable} unavail",
                "tone": "info" if n_rec_avail > 0 else ("fail" if n_rej > 0 else "pass"),
            },
        ],
        min_card_px=205,
    )

    col_dist, col_events = st.columns([1.15, 1.0])
    with col_dist:
        st.plotly_chart(plot_evidence_state_distribution(state_counts), use_container_width=True)
    with col_events:
        st.markdown(f"##### Latest Evidence & Recovery Decisions (Cycle {focus_cyc})")
        flagged_exps = [
            e
            for e in exps
            if e.evidence_state in ("PRESENT_AND_QUARANTINED", "PRESENT_AND_DEGRADED", "PRESENT_AND_SUSPECT", "PRESENT_BUT_INVALID", "INSUFFICIENT_EVIDENCE")
        ]
        if flagged_exps:
            for e in flagged_exps[:3]:
                st.warning(
                    f"**{e.sensor_identity}** (`{e.evidence_state}`): {e.fault_hypothesis} "
                    f"— Gate: `{e.decision_state}` | Recovery: `{e.recovery_state}`."
                )
        else:
            st.success(f"Cycle {focus_cyc}: All uploaded physical channels are statistically consistent (`PRESENT_AND_HEALTHY`).")

        n_obs = sum(1 for e in exps if e.detected_status == "OBSERVED")
        n_inf = sum(1 for e in exps if e.reconstruction_available)
        n_not = 14 - n_obs - n_inf
        st.markdown(
            f'<div class="veyra-muted-box">'
            f'<b>Data Provenance (Cycle {focus_cyc}):</b> <code>{n_obs}</code> Observed &bull; '
            f'<code>{n_inf}</code> Reconstructed (Inferred) &bull; '
            f'<code>{n_not}</code> Unavailable/Rejected &bull; '
            f'<b>Source:</b> <code>{meta.get("input_source")}</code>.'
            f'</div>',
            unsafe_allow_html=True,
        )

    _render_workspace_jump_links()


def _render_scan_inspection_drawer(staged: dict[str, Any]) -> None:
    """Render raw-sample scan inspection & quality findings on Overview without clutter."""
    ing = staged.get("ing")
    if ing is None or getattr(ing, "scan_report", None) is None:
        return
    rep = ing.scan_report
    with st.expander(
        f"Raw Dataset Scan & Profile Inspector — {rep.dataset_identity} "
        f"({rep.total_cycles_processed:,} cycles, {rep.total_raw_samples_scanned:,} samples)",
        expanded=False,
    ):
        render_kpi_grid(
            [
                {"label": "Total Files", "value": f"{rep.total_files}"},
                {"label": "Cycles Processed", "value": f"{rep.total_cycles_processed:,}"},
                {"label": "Raw Samples Scanned", "value": f"{rep.total_raw_samples_scanned:,}"},
                {"label": "Physical Sensors", "value": f"{rep.physical_sensors_found} / 14"},
                {
                    "label": "Parsing Failures",
                    "value": f"{rep.parsing_failures}",
                    "tone": "pass" if rep.parsing_failures == 0 else "fail",
                },
            ],
            min_card_px=165,
        )
        inv_df = rep.channel_profile_df()
        st.dataframe(inv_df, use_container_width=True, hide_index=True)

        available_chs = [cp.sensor for cp in rep.channel_profiles if cp.status != "MISSING"]
        if available_chs:
            sel_ch = st.selectbox("Inspect channel waveform & cycle trend", available_chs, key="ov_scan_ch")
            cp = [c for c in rep.channel_profiles if c.sensor == sel_ch][0]
            c_w1, c_w2 = st.columns(2)
            with c_w1:
                if cp.representative_waveform:
                    st.plotly_chart(
                        plot_representative_waveform(
                            cp.representative_waveform, cp.sensor, cp.representative_raw_length
                        ),
                        use_container_width=True,
                    )
            with c_w2:
                if len(ing.feature_df) > 1 and f"{cp.sensor}_mean" in ing.feature_df.columns:
                    st.plotly_chart(plot_cycle_trend(ing.feature_df, cp.sensor), use_container_width=True)
                else:
                    st.info("Single-cycle summary; cycle-by-cycle trend requires >= 2 cycles.")

        if rep.findings:
            st.markdown("**Data-Quality Findings (Severity Order)**")
            st.dataframe(pd.DataFrame([f.to_dict() for f in rep.findings]), use_container_width=True, hide_index=True)

        dl1, dl2 = st.columns(2)
        dl1.download_button(
            "Export Scan Report (JSON)",
            data=rep.to_json(),
            file_name="veyra_dataset_scan_report.json",
            mime="application/json",
            use_container_width=True,
        )
        dl2.download_button(
            "Export Channel Profile (CSV)",
            data=inv_df.to_csv(index=False),
            file_name="veyra_channel_profile.csv",
            mime="text/csv",
            use_container_width=True,
        )


def render_overview(system: dict[str, Any]) -> None:
    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">OPERATIONS OVERVIEW &bull; SENSEFUSION WORKSTATION</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.70rem; font-weight:700;">System Overview &amp; Data Acquisition</h1>'
        '<p class="veyra-muted" style="margin:0;">'
        "Monitor 14 physical hydraulic channels across 5 modalities, verify evidence sufficiency and active "
        "reconstructions, and launch RA-EGCR inference on verified UCI ID 447 or uploaded industrial files.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    staged = st.session_state.get("veyra_staged")
    analysed = st.session_state.get("veyra_analysis")

    _render_executive_status(staged, analysed)

    st.subheader("Dataset Loading & Pipeline Control")
    has_current = is_analysis_current(staged, analysed)
    if has_current:
        step_num = 5
    elif staged and staged.get("ing") and staged["ing"].valid:
        step_num = 4
    elif staged and staged.get("source_type") == "uci_sample":
        step_num = 4
    elif staged:
        step_num = 2
    else:
        step_num = 1
    _render_stepper(step_num, has_current)

    top_c1, _ = st.columns([1.2, 2.0])
    with top_c1:
        if st.button("Start a new analysis", key="btn_start_new"):
            for k in (
                "veyra_staged",
                "veyra_analysis",
                "veyra_analysis_error",
                "veyra_analysis_invalidated_reason",
                "veyra_exec_state",
                "ws_last_upload_sig",
            ):
                st.session_state.pop(k, None)
            _clear_mapping_widget_keys()
            st.rerun()

    col_up, col_sample = st.columns([1.35, 1.0])

    with col_up:
        st.markdown(
            '<div class="veyra-surface">'
            '<div class="veyra-kicker">01 &bull; UPLOAD EXTERNAL OR RAW SENSOR DATA</div>'
            '<p class="veyra-muted" style="margin:0 0 8px 0;">'
            "<b>Supported formats:</b> Tables (<code>CSV, TSV, JSON, JSONL, XML, Parquet, Feather, MAT</code>), "
            "per-sensor UCI files (<code>PS1.txt</code>–<code>VS1.txt</code>), archives (<code>ZIP, TAR, TAR.GZ, GZ</code>), "
            "NumPy (<code>NPY, NPZ</code>), and explicitly configured <code>.32</code> files.</p>"
            "</div>",
            unsafe_allow_html=True,
        )
        upload_mode = st.radio(
            "Upload structure",
            ("Single multi-sensor file", "Multiple sensor files"),
            horizontal=True,
            key="ws_upload_mode",
        )
        uploaded_items = st.file_uploader(
            "Drag and drop sensor files here, or browse",
            type=SUPPORTED_UPLOAD_EXTS,
            accept_multiple_files=(upload_mode == "Multiple sensor files"),
            key="workspace_universal_uploader",
        )
        file_list: list[tuple[str, bytes]] = []
        if uploaded_items:
            raw_list = uploaded_items if isinstance(uploaded_items, list) else [uploaded_items]
            file_list = [(getattr(f, "name", "uploaded"), f.getvalue()) for f in raw_list]

        bin_spec: BinaryFormatSpec | None = None
        if any(name.lower().endswith(".32") for name, _ in file_list):
            with st.expander(
                "Binary .32 Format Configuration (explicit schema required for binary .32)",
                expanded=True,
            ):
                use_bin = st.checkbox(
                    "Decode .32 as raw binary (leave unchecked for text-encoded .32)",
                    value=False,
                    key="ws_32_is_binary",
                )
                if use_bin:
                    bc1, bc2 = st.columns(2)
                    n_ch = int(
                        bc1.number_input("Channels", min_value=1, max_value=64, value=14, key="ws_32_nch")
                    )
                    dt_str = bc2.selectbox(
                        "Numeric dtype", ["<f4", "<f8", "<i4", ">f4"], key="ws_32_dtype"
                    )
                    bin_spec = BinaryFormatSpec(n_channels=n_ch, dtype=dt_str)

        if file_list:
            base_sig = compute_files_signature(
                file_list,
                mode=upload_mode,
                column_mapping=None,
                timestamp_col=None,
                expected_hz=None,
                missing_policy="preserve",
                binary_spec=bin_spec,
            )
            if st.session_state.get("ws_last_upload_sig") != base_sig:
                st.session_state["ws_last_upload_sig"] = base_sig
                _clear_mapping_widget_keys()
                invalidate_stale_analysis(
                    st.session_state,
                    base_sig,
                    reason="New file(s) uploaded; previous analysis was cleared.",
                )
                st.session_state.pop("veyra_analysis_error", None)
                upload_label = ", ".join(n for n, _ in file_list[:3]) + (
                    "..." if len(file_list) > 3 else ""
                )
                ing0, _ = _ingest_with_live_ui_progress(
                    base_sig,
                    file_list,
                    upload_id=upload_label,
                    mode=upload_mode,
                    column_mapping=None,
                    timestamp_col=None,
                    expected_hz=None,
                    missing_policy="preserve",
                    binary_spec=bin_spec,
                )
                st.session_state["veyra_staged"] = {
                    "source_type": "universal_upload",
                    "dataset_name": upload_label,
                    "file_list": file_list,
                    "binary_spec": bin_spec,
                    "upload_mode": upload_mode,
                    "ing": ing0,
                    "base_unmapped_columns": list(ing0.unmapped_columns),
                    "raw_df": ing0.raw_preview_df,
                    "source_signature": base_sig,
                }
                st.rerun()

    with col_sample:
        st.markdown(
            '<div class="veyra-surface">'
            '<div class="veyra-kicker">VERIFIED BENCHMARK DATASET (UCI ID 447)</div>'
            '<p class="veyra-muted" style="margin:0 0 8px 0;">'
            "Load a held-out UCI Hydraulic Systems cycle or scan all 14 physical raw channels "
            "(2,205 cycles, 95,917,500 samples; virtual CE/CP/SE excluded per D012).</p>"
            "</div>",
            unsafe_allow_html=True,
        )
        test_df = system["test_df"]
        fault_filter = st.selectbox(
            "Filter held-out test cycles by condition",
            sorted(test_df["fault_type"].unique().tolist()),
            key="uci_fault_filter",
        )
        subset = test_df[test_df["fault_type"] == fault_filter].reset_index(drop=True)
        row_pos = 0
        if len(subset) > 1:
            row_pos = st.slider("Test cycle index", 0, len(subset) - 1, 0, key="uci_row_pos")
        if st.button("Load UCI Sample Dataset", key="btn_load_uci", use_container_width=True):
            sample_row = subset.iloc[[row_pos]].copy()
            sample_sig = f"uci_sample:{sample_row['variant_id'].iloc[0]}"
            invalidate_stale_analysis(
                st.session_state,
                sample_sig,
                reason="Loaded a different UCI sample cycle; previous analysis was cleared.",
            )
            st.session_state.pop("veyra_analysis_error", None)
            st.session_state["veyra_staged"] = {
                "source_type": "uci_sample",
                "dataset_name": f"UCI Hydraulic ({sample_row['variant_id'].iloc[0]})",
                "raw_df": sample_row,
                "source_signature": sample_sig,
            }
            st.rerun()
        has_raw_14 = all((RAW_EXTRACTED_DIR / f"{ch}.txt").exists() for ch in PHYSICAL_CHANNELS)
        if has_raw_14 and st.button(
            "Load Full 14-Ch Raw UCI (2,205 cycles)",
            key="btn_load_uci_full",
            use_container_width=True,
        ):
            full_files = [
                (f"{ch}.txt", (RAW_EXTRACTED_DIR / f"{ch}.txt").read_bytes())
                for ch in PHYSICAL_CHANNELS
            ]
            full_sig = compute_files_signature(
                full_files,
                mode="Multiple sensor files",
                column_mapping=None,
                timestamp_col=None,
                expected_hz=None,
                missing_policy="preserve",
                binary_spec=None,
            )
            invalidate_stale_analysis(
                st.session_state,
                full_sig,
                reason="Loaded full 14-channel raw UCI dataset; previous analysis was cleared.",
            )
            st.session_state.pop("veyra_analysis_error", None)
            ing_full, _ = _ingest_with_live_ui_progress(
                full_sig,
                full_files,
                upload_id="UCI_Hydraulic_447_Full_14ch",
                mode="Multiple sensor files",
                column_mapping=None,
                timestamp_col=None,
                expected_hz=None,
                missing_policy="preserve",
                binary_spec=None,
            )
            st.session_state["veyra_staged"] = {
                "source_type": "universal_upload",
                "dataset_name": "UCI Hydraulic 447 (14ch Raw, 2,205 cycles)",
                "file_list": full_files,
                "binary_spec": None,
                "upload_mode": "Multiple sensor files",
                "ing": ing_full,
                "base_unmapped_columns": list(ing_full.unmapped_columns),
                "raw_df": ing_full.raw_preview_df,
                "source_signature": full_sig,
            }
            st.rerun()

    with st.expander("Manual Sensor Input (Single Reading or Time-Series Table)", expanded=False):
        manual_mode = st.radio(
            "Manual mode",
            ("Single Reading", "Time-Series Table"),
            horizontal=True,
            key="ws_manual_mode",
        )
        defaults = {ch: float(system["ra_egcr"].train_medians_[ch]) for ch in PHYSICAL_CHANNELS}
        if manual_mode == "Single Reading":
            m_cols = st.columns(2)
            readings: dict[str, float] = {}
            valid_num = True
            for idx, ch in enumerate(PHYSICAL_CHANNELS):
                val_str = m_cols[idx % 2].text_input(
                    f"{ch} ({CHANNEL_UNITS[ch]})", value=f"{defaults[ch]:.2f}", key=f"ws_man_{ch}"
                )
                try:
                    readings[ch] = float(val_str) if val_str.strip() else np.nan
                except ValueError:
                    st.error(f"Invalid numeric value for {ch}: {val_str!r}")
                    valid_num = False
            if valid_num and st.button("Load Manual Single Reading", key="btn_load_manual_single"):
                ing_m = ingest_manual_input(readings, is_time_series=False)
                if ing_m.valid:
                    man_sig = compute_manual_signature("manual_single", readings)
                    invalidate_stale_analysis(
                        st.session_state,
                        man_sig,
                        reason="Loaded manual single reading; previous analysis was cleared.",
                    )
                    st.session_state.pop("veyra_analysis_error", None)
                    st.session_state["veyra_staged"] = {
                        "source_type": "manual_single",
                        "dataset_name": "Manual Single Reading",
                        "raw_df": pd.DataFrame([readings]),
                        "ing": ing_m,
                        "source_signature": man_sig,
                    }
                    st.rerun()
        else:
            init_ts = pd.DataFrame([defaults for _ in range(5)])
            edited_ts = st.data_editor(init_ts, num_rows="dynamic", key="ws_manual_ts")
            if st.button("Load Manual Time-Series", key="btn_load_manual_ts"):
                ing_ts = ingest_manual_input(edited_ts, is_time_series=True, sampling_hz=1.0)
                if ing_ts.valid:
                    ts_sig = compute_manual_signature("manual_ts", edited_ts)
                    invalidate_stale_analysis(
                        st.session_state,
                        ts_sig,
                        reason="Loaded manual time-series table; previous analysis was cleared.",
                    )
                    st.session_state.pop("veyra_analysis_error", None)
                    st.session_state["veyra_staged"] = {
                        "source_type": "manual_ts",
                        "dataset_name": f"Manual Time-Series ({len(edited_ts)} rows)",
                        "raw_df": edited_ts,
                        "ing": ing_ts,
                        "source_signature": ts_sig,
                    }
                    st.rerun()

    staged = st.session_state.get("veyra_staged")
    if not staged:
        return

    st.divider()
    is_ready = True
    feature_df: pd.DataFrame
    meta: dict[str, Any]
    uploaded_for_run: list[str]
    invalid_for_run: list[str]
    non_finite_for_run = 0

    if staged["source_type"] == "universal_upload":
        ing0 = staged["ing"]
        st.subheader(f"02. Sensor Mapping & Configuration — {staged['dataset_name']}")
        if ing0.file_mapping_table:
            st.dataframe(pd.DataFrame(ing0.file_mapping_table), use_container_width=True, hide_index=True)

        saved_cfg: dict[str, Any] = staged.setdefault(
            "saved_config",
            {"expected_hz": 0.0, "timestamp_col": "(Auto)", "missing_policy": "preserve", "mapping": {}},
        )
        c1, c2, c3 = st.columns(3)
        expected_hz_val = c1.number_input(
            "Expected sampling rate (Hz, 0 = auto)",
            min_value=0.0,
            value=float(saved_cfg.get("expected_hz", 0.0)),
            step=0.5,
            key="ws_expected_hz",
        )
        raw_df = staged["raw_df"]
        ts_choices = ["(Auto)"] + [str(c) for c in raw_df.columns]
        saved_ts = saved_cfg.get("timestamp_col", "(Auto)")
        ts_idx = ts_choices.index(saved_ts) if saved_ts in ts_choices else 0
        selected_ts = c2.selectbox("Timestamp column", ts_choices, index=ts_idx, key="ws_ts_col")
        policy_choices = ["preserve", "forward_fill", "interpolate"]
        saved_pol = saved_cfg.get("missing_policy", "preserve")
        pol_idx = policy_choices.index(saved_pol) if saved_pol in policy_choices else 0
        missing_policy = c3.selectbox(
            "Missing data policy", policy_choices, index=pol_idx, key="ws_missing_policy"
        )

        base_unmapped: list[str] = staged.get("base_unmapped_columns") or list(ing0.unmapped_columns)
        saved_map: dict[str, str] = dict(saved_cfg.get("mapping") or {})
        mapping: dict[str, str] = {}
        map_options = ["(Ignore)"] + list(PHYSICAL_CHANNELS)
        if base_unmapped and not ing0.is_preprocessed_98f:
            st.markdown(
                f"**Unmapped columns detected ({len(base_unmapped)}):** "
                "Assign to physical sensors or leave ignored."
            )
            map_cols = st.columns(2)
            for idx, col in enumerate(base_unmapped[:14]):
                prev_target = saved_map.get(col, "(Ignore)")
                m_idx = map_options.index(prev_target) if prev_target in map_options else 0
                target = map_cols[idx % 2].selectbox(
                    f"Column '{col}'",
                    map_options,
                    index=m_idx,
                    key=f"ws_map_{col}",
                )
                if target != "(Ignore)":
                    mapping[col] = target

        staged["saved_config"] = {
            "expected_hz": float(expected_hz_val),
            "timestamp_col": str(selected_ts),
            "missing_policy": str(missing_policy),
            "mapping": dict(mapping),
        }

        dup_map = find_duplicate_sensor_mappings(mapping)
        if dup_map:
            st.error(
                f"Duplicate sensor mapping detected: {dup_map}. "
                "Each physical sensor may only be assigned once."
            )

        cfg_sig = compute_files_signature(
            staged["file_list"],
            mode=staged["upload_mode"],
            column_mapping=mapping or None,
            timestamp_col=None if selected_ts == "(Auto)" else selected_ts,
            expected_hz=expected_hz_val if expected_hz_val > 0 else None,
            missing_policy=missing_policy,
            binary_spec=staged.get("binary_spec"),
        )
        prev_staged_sig = staged.get("source_signature")
        if prev_staged_sig != cfg_sig:
            invalidate_stale_analysis(
                st.session_state,
                cfg_sig,
                reason=(
                    "Step 2 sensor mapping or ingestion configuration changed; previous analysis "
                    "was invalidated. Re-run 'Validate and Analyse Dataset' before viewing or exporting."
                ),
            )
            st.session_state.pop("veyra_analysis_error", None)

        ing, ing_cache_hit = _ingest_with_live_ui_progress(
            cfg_sig,
            staged["file_list"],
            upload_id=staged["dataset_name"],
            mode=staged["upload_mode"],
            column_mapping=mapping or None,
            timestamp_col=None if selected_ts == "(Auto)" else selected_ts,
            expected_hz=expected_hz_val if expected_hz_val > 0 else None,
            missing_policy=missing_policy,
            binary_spec=staged.get("binary_spec"),
        )
        staged["ing"] = ing
        staged["source_signature"] = cfg_sig
        staged["ingest_cache_hit"] = ing_cache_hit

        if not ing.valid:
            pill = status_pill("INVALID", "fail")
        elif ing.coverage_status == "INSUFFICIENT_COVERAGE":
            pill = status_pill("INSUFFICIENT COVERAGE", "warn")
        elif ing.warnings:
            pill = status_pill("COMPLETED WITH WARNINGS", "warn")
        else:
            pill = status_pill("VALID", "pass")

        uploaded_chs = ing.metadata.sensor_names if ing.metadata else []
        n_mods = len(ing.eligibility.present_modalities) if ing.eligibility else 0
        cache_note = " (cached)" if ing_cache_hit else ""
        st.markdown(
            f'<div class="veyra-surface"><b>03. Scan &amp; Validation Status:</b> {pill} &mdash; '
            f"Scan: <b>{ing.scan_status}{cache_note}</b> &bull; "
            f"Sensors: <b>{len(uploaded_chs)}/14</b> across <b>{n_mods}/5</b> modalities &bull; "
            f"Cycles: <b>{len(ing.feature_df)}</b> &bull; "
            f"Raw samples: <b>{ing.total_raw_samples:,}</b>"
            "</div>",
            unsafe_allow_html=True,
        )
        for err in ing.errors:
            st.error(err)
        for warn in ing.warnings[:4]:
            st.warning(warn)

        _render_scan_inspection_drawer(staged)

        is_ready = bool(ing.valid and not dup_map)
        feature_df = ing.feature_df
        meta = ing.metadata.to_dict() if ing.metadata else {}
        uploaded_for_run = uploaded_chs
        invalid_for_run = ing.invalid_sensors
        non_finite_for_run = ing.n_non_finite_values
    elif staged["source_type"] == "uci_sample":
        raw_df = staged["raw_df"]
        st.markdown(
            f'<div class="veyra-surface"><b>03. Validation Status:</b> '
            f'{status_pill("VALID", "pass")} &mdash; Held-out UCI Hydraulic cycle '
            f"({raw_df.shape[0]} cycle &times; 14 physical channels).</div>",
            unsafe_allow_html=True,
        )
        feature_df = raw_df
        meta = {
            "input_source": "uci_hydraulic_test",
            "dataset_or_upload_id": staged["dataset_name"],
            "sensor_names": list(PHYSICAL_CHANNELS),
            "units": CHANNEL_UNITS,
            "sampling_info": "60s cycle summaries (100/10/1 Hz native)",
            "model_version": "VEYRA-RA-EGCR-P29",
        }
        uploaded_for_run = list(PHYSICAL_CHANNELS)
        invalid_for_run = []
    else:
        ing = staged["ing"]
        st.markdown(
            f'<div class="veyra-surface"><b>03. Validation Status:</b> '
            f'{status_pill("VALID", "pass")} &mdash; Manual recording '
            f"({len(ing.feature_df)} cycle summary).</div>",
            unsafe_allow_html=True,
        )
        feature_df = ing.feature_df
        meta = ing.metadata.to_dict()
        uploaded_for_run = ing.metadata.sensor_names
        invalid_for_run = []
        non_finite_for_run = ing.n_non_finite_values

    st.markdown("#### 04. Execute VEYRA Analysis Pipeline")
    run_disabled = not is_ready or feature_df.empty
    if st.button(
        "Validate and Analyse Dataset",
        type="primary",
        disabled=run_disabled,
        key="btn_analyse_dataset",
    ):
        a_prog = st.progress(0.0, text="Starting VEYRA analysis pipeline...")
        a_events: list[dict[str, Any]] = []

        def _analysis_cb(stage: str, detail: str, cur: int, tot: int) -> None:
            a_events.append({"stage": stage, "detail": detail, "current": cur, "total": tot})
            frac = min(max(cur / float(max(tot, 1)), 0.0), 1.0)
            a_prog.progress(frac, text=f"{stage} ({cur}/{tot}): {detail}")

        result_payload = run_analysis_into_state(
            system,
            feature_df,
            meta,
            uploaded_sensors=uploaded_for_run,
            invalid_sensors=invalid_for_run,
            n_non_finite_values=non_finite_for_run,
            source_signature=staged.get("source_signature"),
            progress_callback=_analysis_cb,
        )
        st.session_state["veyra_last_analysis_progress"] = a_events
        a_prog.empty()
        if result_payload is not None:
            st.rerun()
        else:
            err_after = st.session_state.get("veyra_analysis_error")
            if err_after:
                st.error(err_after["message"])
