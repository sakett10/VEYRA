"""Page 2 — Analyze: 4-step guided dataset selection, sensor validation, execution & inspection."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.charts import plot_cycle_trend, plot_representative_waveform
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


def _compute_automatic_selection(
    staged: dict[str, Any],
    analysis: dict[str, Any],
) -> dict[str, Any]:
    """Deterministically select cycle & focus sensors from real pipeline outputs with reasons."""
    ds = analysis.get("dataset_summary") or {}
    flagged = [int(i) for i in (ds.get("flagged_cycle_indices") or [])]
    fdf_auto = analysis.get("feature_df")
    n_cycles = int(ds.get("n_cycles_analysed") or (len(fdf_auto) if fdf_auto is not None else 0))

    if flagged:
        auto_cycle = flagged[0]
        cycle_reason = (
            f"Cycle {auto_cycle} selected automatically: first cycle with active "
            f"sensor anomaly/fault across {len(flagged)} flagged cycle(s)."
        )
    else:
        auto_cycle = 0
        cycle_reason = (
            f"Cycle 0 selected automatically: all {max(n_cycles, 1)} cycle(s) consistent "
            "(no anomalies flagged)."
        )

    exps = list(analysis.get("exps") or [])
    if auto_cycle != 0 and analysis.get("feature_df") is not None and analysis.get("res") is not None:
        from veyra.product import build_sensor_explanations

        res = analysis["res"]
        rec_states_sel = (
            {str(k): str(v) for k, v in res.recovery_states.iloc[auto_cycle].to_dict().items()}
            if getattr(res, "recovery_states", None) is not None
            else None
        )
        exps = build_sensor_explanations(
            analysis["feature_df"],
            res,
            row_pos=auto_cycle,
            recovery_states=rec_states_sel,
            uploaded_sensors=analysis.get("uploaded_sensors"),
            invalid_sensors=analysis.get("invalid_sensors"),
        )

    flagged_sensors: list[dict[str, str]] = []
    for e in exps:
        if e.evidence_state != "PRESENT_AND_HEALTHY" or e.recovery_state in (
            "QUARANTINED",
            "DEGRADED",
            "RECOVERING",
            "MISSING",
        ):
            flagged_sensors.append(
                {
                    "sensor": e.sensor_identity,
                    "reason": (
                        f"Selected automatically: evidence_state={e.evidence_state}, "
                        f"recovery_state={e.recovery_state}, gate={e.gate_decision or e.decision_state}."
                    ),
                }
            )

    if not flagged_sensors:
        uploaded = list(analysis.get("uploaded_sensors") or staged.get("uploaded_sensors") or list(PHYSICAL_CHANNELS))
        fallback_ch = "PS1" if "PS1" in uploaded else (uploaded[0] if uploaded else "PS1")
        flagged_sensors.append(
            {
                "sensor": fallback_ch,
                "reason": "All physical sensors healthy; defaulted deterministically to primary reference channel.",
            }
        )

    uploaded_set = set(analysis.get("uploaded_sensors") or [])
    invalid_set = set(analysis.get("invalid_sensors") or [])
    excluded_channels: list[dict[str, str]] = []
    for ch in PHYSICAL_CHANNELS:
        if ch in invalid_set:
            excluded_channels.append(
                {"channel": ch, "reason": "Excluded: PRESENT_BUT_INVALID (non-finite or malformed values)."}
            )
        elif ch not in uploaded_set:
            excluded_channels.append(
                {"channel": ch, "reason": "Excluded: MISSING_FROM_UPLOAD (absent from input dataset)."}
            )
    for v_ch, v_dep in (("CE", "TS3, TS4, Tamb"), ("CP", "TS3, TS4, FS2"), ("SE", "EPS1, FS1, PS2")):
        excluded_channels.append(
            {
                "channel": v_ch,
                "reason": f"Excluded per D012: derived virtual channel (depends on {v_dep}; prevents circularity).",
            }
        )

    return {
        "analysis_id": analysis.get("analysis_id"),
        "source_signature": analysis.get("source_signature"),
        "auto_cycle": auto_cycle,
        "cycle_reason": cycle_reason,
        "auto_sensors": [item["sensor"] for item in flagged_sensors],
        "sensor_reasons": flagged_sensors,
        "excluded_channels": excluded_channels,
        "included_channels": [ch for ch in PHYSICAL_CHANNELS if ch in uploaded_set and ch not in invalid_set],
    }


def _navigate_primary(target: str) -> None:
    st.session_state["veyra_nav"] = target
    st.session_state["veyra_adv_nav"] = "Primary workflow"


def _navigate_advanced(tool_name: str) -> None:
    st.session_state["veyra_adv_nav"] = tool_name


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
        (1, "1. Select dataset"),
        (2, "2. Validate sensors"),
        (3, "3. Execute analysis"),
        (4, "4. Inspect results"),
    ]
    cells = []
    for num, label in steps:
        if has_current_analysis and num <= 4:
            cls = "veyra-step veyra-step-done" if num < 4 else "veyra-step veyra-step-active"
        elif num < current_step:
            cls = "veyra-step veyra-step-done"
        elif num == current_step:
            cls = "veyra-step veyra-step-active"
        else:
            cls = "veyra-step"
        cells.append(f'<div class="{cls}">{label}</div>')
    st.markdown(f'<div class="veyra-stepper">{"".join(cells)}</div>', unsafe_allow_html=True)


def _render_scan_inspection_drawer(staged: dict[str, Any]) -> None:
    ing = staged.get("ing")
    if ing is None or getattr(ing, "scan_report", None) is None:
        return
    rep = ing.scan_report
    with st.expander(
        f"Raw Dataset Scan & Channel Profile ({rep.total_cycles_processed:,} cycles, {rep.total_raw_samples_scanned:,} samples)",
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
            st.markdown("**Data-Quality Findings**")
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


def render_analyze(system: dict[str, Any]) -> None:
    staged = st.session_state.get("veyra_staged")
    analysed = st.session_state.get("veyra_analysis")
    has_current = is_analysis_current(staged, analysed)
    exec_badge = execution_state_badge(get_execution_state(st.session_state, staged, analysed))

    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">GUIDED ANALYSIS WORKFLOW</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.68rem; font-weight:700;">Analyze Multisensor Data</h1>'
        f'<p class="veyra-muted" style="margin:0;">{exec_badge} &nbsp; '
        "Follow four steps to load data, verify sensor coverage, run VEYRA, and inspect plain-English results.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    if has_current:
        step_num = 4
    elif staged and (staged.get("source_type") == "uci_sample" or (staged.get("ing") and staged["ing"].valid)):
        step_num = 3
    elif staged:
        step_num = 2
    else:
        step_num = 1
    _render_stepper(step_num, has_current)

    # ── STEP 1: Select dataset ───────────────────────────────────────────────
    st.subheader("1. Select dataset")
    col_sample, col_up = st.columns([1.0, 1.25])

    with col_sample:
        st.markdown(
            '<div class="veyra-surface">'
            '<b>Option A — Held-Out Benchmark Sample (UCI Hydraulic Systems)</b>'
            '<div class="veyra-muted" style="margin-top:4px;">Load a real held-out hydraulic test cycle with 14 physical sensors.</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        test_df = system["test_df"]
        fault_filter = st.selectbox(
            "Sample condition",
            sorted(test_df["fault_type"].unique().tolist()),
            key="uci_fault_filter",
        )
        subset = test_df[test_df["fault_type"] == fault_filter].reset_index(drop=True)
        row_pos = 0
        if len(subset) > 1:
            row_pos = st.slider("Sample cycle index", 0, len(subset) - 1, 0, key="uci_row_pos")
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

    with col_up:
        st.markdown(
            '<div class="veyra-surface">'
            '<b>Option B — Upload Your Own Sensor Files</b>'
            '<div class="veyra-muted" style="margin-top:4px;">'
            'Supports CSV, TSV, JSON, Parquet, MAT, NPY/NPZ, ZIP/TAR, and UCI raw channel files (<code>PS1.txt</code>–<code>VS1.txt</code>).'
            '</div></div>',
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
                "Binary .32 Format Configuration (required for raw binary .32 files)",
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

    with st.expander("More dataset options (Full 2,205-cycle raw UCI / Manual sensor entry / Reset)", expanded=False):
        has_raw_14 = all((RAW_EXTRACTED_DIR / f"{ch}.txt").exists() for ch in PHYSICAL_CHANNELS)
        c_rst, c_full = st.columns(2)
        if c_rst.button("Start a new analysis (clear current state)", key="btn_start_new", use_container_width=True):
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
        if has_raw_14 and c_full.button(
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

        manual_mode = st.radio(
            "Manual entry mode",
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
        st.info("Select a benchmark sample or upload your sensor files in Step 1 to continue.")
        return

    # ── STEP 2: Validate sensors ─────────────────────────────────────────────
    st.subheader(f"2. Validate sensors — {staged['dataset_name']}")
    is_ready = True
    feature_df: pd.DataFrame
    meta: dict[str, Any]
    uploaded_for_run: list[str]
    invalid_for_run: list[str]
    non_finite_for_run = 0

    if staged["source_type"] == "universal_upload":
        ing0 = staged["ing"]
        saved_cfg: dict[str, Any] = staged.setdefault(
            "saved_config",
            {"expected_hz": 0.0, "timestamp_col": "(Auto)", "missing_policy": "preserve", "mapping": {}},
        )
        base_unmapped: list[str] = staged.get("base_unmapped_columns") or list(ing0.unmapped_columns)
        saved_map: dict[str, str] = dict(saved_cfg.get("mapping") or {})
        mapping: dict[str, str] = {}
        map_options = ["(Ignore)"] + list(PHYSICAL_CHANNELS)

        if base_unmapped and not ing0.is_preprocessed_98f:
            st.markdown(
                f"**Unmapped columns detected ({len(base_unmapped)}):** "
                "Assign them to VEYRA sensor channels or leave ignored."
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

        with st.expander("Advanced settings (sampling rate, timestamp column, missing data policy)", expanded=False):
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
            if ing0.file_mapping_table:
                st.dataframe(pd.DataFrame(ing0.file_mapping_table), use_container_width=True, hide_index=True)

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
                reason="Sensor mapping or ingestion settings changed; re-run analysis to refresh results.",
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
            pill = status_pill("VALID WITH WARNINGS", "warn")
        else:
            pill = status_pill("VALID", "pass")

        uploaded_chs = ing.metadata.sensor_names if ing.metadata else []
        n_mods = len(ing.eligibility.present_modalities) if ing.eligibility else 0
        st.markdown(
            f'<div class="veyra-surface"><b>Validation Status:</b> {pill} &mdash; '
            f"Sensors detected: <b>{len(uploaded_chs)}/14</b> across <b>{n_mods}/5</b> modalities &bull; "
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
            f'<div class="veyra-surface"><b>Validation Status:</b> '
            f'{status_pill("VALID", "pass")} &mdash; Held-out UCI Hydraulic sample '
            f"({raw_df.shape[0]} cycle &times; 14 physical sensors across 5 modalities).</div>",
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
            f'<div class="veyra-surface"><b>Validation Status:</b> '
            f'{status_pill("VALID", "pass")} &mdash; Manual sensor recording '
            f"({len(ing.feature_df)} cycle summary).</div>",
            unsafe_allow_html=True,
        )
        feature_df = ing.feature_df
        meta = ing.metadata.to_dict()
        uploaded_for_run = ing.metadata.sensor_names
        invalid_for_run = []
        non_finite_for_run = ing.n_non_finite_values

    # ── STEP 3: Execute analysis ─────────────────────────────────────────────
    st.subheader("3. Execute analysis")
    st.caption(
        "Automated workflow: inspects input -> validates 14 channels -> flags missing/suspicious sensors -> "
        "runs ConsistencyAwareDetector -> runs MultiPathwayReconstructor -> retrieves split-conformal intervals -> "
        "applies EvidenceGate -> selects focus cycle & sensors deterministically."
    )
    already_current = is_analysis_current(staged, st.session_state.get("veyra_analysis"))
    run_disabled = not is_ready or feature_df.empty
    if already_current:
        st.info(
            f"Results are already up-to-date for signature `{str(staged.get('source_signature', ''))[:12]}` "
            "(duplicate pipeline execution skipped unless you re-run)."
        )
    if st.button(
        "RUN INTELLIGENT ANALYSIS",
        type="primary",
        disabled=run_disabled,
        key="btn_analyse_dataset",
    ):
        a_prog = st.progress(0.0, text="Starting VEYRA intelligent analysis...")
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
            auto_sel = _compute_automatic_selection(staged, result_payload)
            st.session_state["veyra_auto_selection"] = auto_sel
            st.session_state["ov_cycle_idx"] = int(auto_sel["auto_cycle"])
            st.session_state["an_override_sensors"] = list(auto_sel["auto_sensors"])
            st.rerun()
        else:
            err_after = st.session_state.get("veyra_analysis_error")
            if err_after:
                st.error(err_after["message"])

    # ── STEP 4: Inspect results ──────────────────────────────────────────────
    st.subheader("4. Inspect results")
    if is_analysis_current(staged, st.session_state.get("veyra_analysis")):
        cur = st.session_state["veyra_analysis"]
        auto_sel = st.session_state.get("veyra_auto_selection")
        if not auto_sel or auto_sel.get("analysis_id") != cur.get("analysis_id"):
            auto_sel = _compute_automatic_selection(staged, cur)
            st.session_state["veyra_auto_selection"] = auto_sel

        if cur.get("insufficient_coverage"):
            st.warning(
                "Analysis completed with abstention: insufficient sensor coverage (<8 sensors or <3 modalities)."
            )
        else:
            ds = cur["dataset_summary"]
            st.success(
                f"Analysis complete ({ds['n_cycles_analysed']} cycle(s), {ds['n_valid_sensors']}/14 sensors, "
                f"{len(ds['flagged_cycle_indices'])} flagged cycle(s)) | "
                f"Signature `{str(cur.get('source_signature', ''))[:12]}`."
            )

        with st.container(border=True):
            st.markdown("#### Explainable Automatic Selection & Manual Override")
            st.caption(
                f"Deterministic auto-selection: {auto_sel['cycle_reason']}"
            )
            c_auto, c_man = st.columns(2)
            with c_auto:
                st.markdown("**Original Automatic Selection (Preserved)**")
                st.markdown(f"- **Cycle:** `Cycle {auto_sel['auto_cycle']}`")
                st.markdown(f"- **Focus Sensors:** `{', '.join(auto_sel['auto_sensors'])}`")
                for item in auto_sel["sensor_reasons"]:
                    st.caption(f"• **{item['sensor']}**: {item['reason']}")
            with c_man:
                st.markdown("**Manual Override (Optional)**")
                fdf_cur = cur.get("feature_df")
                n_cyc_avail = max(len(fdf_cur) if fdf_cur is not None else 0, 1)
                if n_cyc_avail > 1:
                    cur_cyc = int(st.session_state.get("ov_cycle_idx", auto_sel["auto_cycle"]))
                    cur_cyc = max(0, min(cur_cyc, n_cyc_avail - 1))
                    sel_cyc = st.number_input(
                        "Inspect Cycle Index",
                        min_value=0,
                        max_value=n_cyc_avail - 1,
                        value=cur_cyc,
                        step=1,
                        key="an_override_cycle",
                    )
                    st.session_state["ov_cycle_idx"] = int(sel_cyc)
                else:
                    st.caption("Single-cycle input: Cycle 0 active.")
                if "an_override_sensors" not in st.session_state:
                    st.session_state["an_override_sensors"] = list(auto_sel["auto_sensors"])
                chosen_sensors = st.multiselect(
                    "Override Focus Sensors",
                    options=list(PHYSICAL_CHANNELS),
                    key="an_override_sensors",
                )
                if chosen_sensors and chosen_sensors != auto_sel["auto_sensors"]:
                    st.info(
                        f"Manual override active: `{', '.join(chosen_sensors)}` "
                        f"(auto-selection preserved: `{', '.join(auto_sel['auto_sensors'])}`)."
                    )

            with st.expander("Excluded Channels & Reasons", expanded=False):
                for ex in auto_sel["excluded_channels"]:
                    st.caption(f"• **{ex['channel']}** — {ex['reason']}")

        c_go, c_adv1, c_adv2 = st.columns([1.4, 1.0, 1.0])
        c_go.button(
            "Open Results & Explanation ->",
            key="an_go_results",
            type="primary",
            on_click=_navigate_primary,
            args=("Results & Explanation",),
            use_container_width=True,
        )
        c_adv1.button(
            "Sensor Intelligence (Lab)",
            key="an_go_si",
            on_click=_navigate_advanced,
            args=("Sensor Intelligence",),
            use_container_width=True,
        )
        c_adv2.button(
            "Recovery Studio (Lab)",
            key="an_go_rs",
            on_click=_navigate_advanced,
            args=("Recovery Studio",),
            use_container_width=True,
        )
    else:
        st.caption("Run Step 3 above to inspect sensor-level results, provenance, and explanations.")
