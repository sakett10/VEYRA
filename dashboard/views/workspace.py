"""Workspace view: Upload -> Configure & Map -> Scan -> Validate -> Run Analysis."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.state import (
    RAW_EXTRACTED_DIR,
    compute_files_signature,
    compute_manual_signature,
    ingest_files_with_progress,
    invalidate_stale_analysis,
    is_analysis_current,
    run_analysis_into_state,
)
from dashboard.theme import status_pill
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

# Discrete ingestion pipeline stage weights based on actual stage completion (not invented %)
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
    """Run ``ingest_files_with_progress`` wired to a real Streamlit progress bar & event trace."""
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
        (1, "01. Upload files"),
        (2, "02. Configure sensor mapping"),
        (3, "03. Inspect dataset"),
        (4, "04. Run analysis"),
        (5, "05. Review results"),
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


def render_workspace(system: dict[str, Any]) -> None:
    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">VEYRA &bull; INDUSTRIAL MULTISENSOR INTELLIGENCE</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.75rem; font-weight:700;">'
        "Multisensor intelligence, backed by evidence.</h1>"
        '<p class="veyra-muted" style="margin:0;">'
        "VEYRA examines uploaded sensor measurements, detects suspicious sensor behaviour, "
        "assesses sensor reliability across physical modalities, and reconstructs eligible missing "
        "or corrupted measurements with split-conformal reconstruction intervals and evidence gating.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    staged = st.session_state.get("veyra_staged")
    analysed = st.session_state.get("veyra_analysis")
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

    top_c1, _ = st.columns([1.4, 1.0])
    with top_c1:
        if st.button("Start a new analysis", key="btn_start_new"):
            for k in (
                "veyra_staged",
                "veyra_analysis",
                "veyra_analysis_error",
                "veyra_analysis_invalidated_reason",
                "ws_last_upload_sig",
            ):
                st.session_state.pop(k, None)
            _clear_mapping_widget_keys()
            st.rerun()

    col_up, col_sample = st.columns([1.35, 1.0])

    with col_up:
        st.markdown(
            '<div class="veyra-surface">'
            '<div class="veyra-kicker">01 &bull; UPLOAD SENSOR DATA</div>'
            '<p class="veyra-muted" style="margin:0 0 8px 0;">'
            "<b>Supported formats:</b> Single multi-sensor table (<code>CSV, TSV, JSON, JSONL, "
            "XML, Parquet, Feather, MAT</code>), multiple per-sensor files (e.g. UCI "
            "<code>PS1.txt</code>–<code>VS1.txt</code>), archives (<code>ZIP, TAR, TAR.GZ, "
            "GZ</code>), NumPy (<code>NPY, NPZ</code>), and text or explicitly configured "
            "binary <code>.32</code> files.</p>"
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

    with col_sample:
        st.markdown(
            '<div class="veyra-surface">'
            '<div class="veyra-kicker">VERIFIED SAMPLE DATASET (UCI ID 447)</div>'
            '<p class="veyra-muted" style="margin:0 0 8px 0;">'
            "Load a held-out UCI Hydraulic Systems test cycle or scan the full bundled 14-channel "
            "raw dataset (2,205 cycles, 95,917,500 raw samples; CE/CP/SE excluded per D012).</p>"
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

    staged = st.session_state.get("veyra_staged")
    if not staged:
        st.info(
            "No dataset loaded yet. Upload sensor files or load the verified UCI sample dataset above."
        )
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
            st.dataframe(
                pd.DataFrame(ing0.file_mapping_table), use_container_width=True, hide_index=True
            )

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

        # Keep mapping selectboxes stably mounted using initial unmapped columns list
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
                    "was invalidated. Re-run 'Validate and Analyse Dataset' before exporting."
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

    inv_reason = st.session_state.get("veyra_analysis_invalidated_reason")
    if inv_reason and not is_analysis_current(staged, st.session_state.get("veyra_analysis")):
        st.warning(inv_reason)

    err_info = st.session_state.get("veyra_analysis_error")
    if err_info:
        st.error(
            f"{err_info['message']} Your staged dataset remains preserved; "
            "you may adjust Step 2 configuration and retry."
        )

    st.markdown("#### 04. Run Analysis")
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
            cache_msg = " (reused valid cached result)" if result_payload.get("cache_hit") else ""
            st.success(
                f"05. Analysis complete{cache_msg}. Open 'Dataset inspection' or "
                "'Analysis results' in the left sidebar."
            )
        else:
            err_after = st.session_state.get("veyra_analysis_error")
            if err_after:
                st.error(err_after["message"])

    current_analysis = st.session_state.get("veyra_analysis")
    if is_analysis_current(staged, current_analysis) and current_analysis:
        if current_analysis.get("insufficient_coverage"):
            cs = current_analysis["coverage_summary"]
            st.markdown(
                f'<div class="veyra-surface">'
                f'{status_pill("INSUFFICIENT SENSOR COVERAGE", "warn")} '
                f'<p style="margin:8px 0 0 0;">Detected <b>{cs["n_uploaded"]}/14</b> sensors '
                f'across <b>{cs.get("n_present_modalities", 0)}/5</b> modalities. '
                f"Confirmed faults: <b>0</b>. System-wide reconstruction: <b>Not eligible</b>. "
                f'{cs["explanation"]}</p></div>',
                unsafe_allow_html=True,
            )
        else:
            ds = current_analysis["dataset_summary"]
            st.markdown(
                f'<div class="veyra-surface">'
                f'{status_pill(ds["overall_status"].replace("_", " "), "pass" if ds["overall_status"] == "ASSESSMENT_COMPLETE" else "warn")} '
                f'<p style="margin:8px 0 0 0;">Analysis ID: '
                f'<code>{current_analysis["analysis_id"]}</code> &bull; '
                f'Cycles analysed: <b>{ds["n_cycles_analysed"]}/{ds["n_cycles_available"]}</b> &bull; '
                f'Valid sensors: <b>{ds["n_valid_sensors"]}/14</b> '
                f'({ds["n_present_modalities"]}/5 modalities) &bull; '
                f"Mean reliability: "
                f'<b>{ds["mean_reliability_uploaded"] if ds["mean_reliability_uploaded"] is not None else "N/A"}</b> &bull; '
                f'Flagged cycles: <b>{len(ds["flagged_cycle_indices"])}</b>.</p></div>',
                unsafe_allow_html=True,
            )
