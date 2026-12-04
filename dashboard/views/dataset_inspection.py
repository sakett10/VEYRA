"""Dataset Inspection view: full scan summary, sensor inventory, drill-down & data-quality findings."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from dashboard.charts import plot_cycle_trend, plot_representative_waveform
from dashboard.theme import render_kpi_grid, status_pill


def render_dataset_inspection(system: dict[str, Any]) -> None:
    _ = system
    st.header("Dataset Inspection")
    staged = st.session_state.get("veyra_staged")
    if not staged:
        st.info("No dataset staged yet. Upload files or load a UCI dataset in Workspace first.")
        return

    ing = staged.get("ing")
    if ing is None or getattr(ing, "scan_report", None) is None:
        raw_df: pd.DataFrame = staged["raw_df"]
        st.markdown(
            f'<div class="veyra-surface">{status_pill("BENCHMARK SAMPLE", "info")} '
            f'Loaded pre-processed UCI sample <b>{staged["dataset_name"]}</b> '
            f'({raw_df.shape[0]} cycle &times; {raw_df.shape[1]} columns). '
            'Upload raw sensor files in Workspace to view full raw-sample scanning metrics.</div>',
            unsafe_allow_html=True,
        )
        st.dataframe(raw_df, use_container_width=True)
        return

    rep = ing.scan_report
    tone = "pass" if rep.scan_status == "Complete" else ("fail" if rep.scan_status == "Failed" else "warn")
    st.markdown(
        f'<div class="veyra-surface">'
        f'<b>Dataset:</b> {rep.dataset_identity} &nbsp; {status_pill(f"Scan: {rep.scan_status}", tone)} '
        f'&nbsp; {status_pill(f"Coverage: {rep.coverage_status}", "pass" if rep.coverage_status == "COMPLETE" else "warn")}'
        f'</div>',
        unsafe_allow_html=True,
    )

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
        min_card_px=175,
    )

    st.subheader("Sensor Inventory")
    inv_df = rep.channel_profile_df()
    c_f1, c_f2 = st.columns([2, 1])
    search_txt = c_f1.text_input("Filter sensors by name, type, or file", value="", key="di_search")
    status_filter = c_f2.multiselect(
        "Status filter",
        options=["VALID", "WARNING", "INVALID", "MISSING"],
        default=["VALID", "WARNING", "INVALID", "MISSING"],
        key="di_status_filter",
    )

    disp_df = pd.DataFrame(
        {
            "Sensor": inv_df["sensor"],
            "Type": inv_df["modality"],
            "File": inv_df["source_files"],
            "Cycles": inv_df["n_cycles_parsed"],
            "Raw samples": inv_df["total_raw_samples"],
            "Sampling rate (Hz)": inv_df["sampling_hz"],
            "Missing values": inv_df["non_finite_count"],
            "Zero values": inv_df["zero_count"],
            "Std": inv_df["std_val"].round(4),
            "Status": inv_df["status"],
        }
    )
    disp_df = disp_df[disp_df["Status"].isin(status_filter)]
    if search_txt.strip():
        q = search_txt.strip().lower()
        mask = (
            disp_df["Sensor"].str.lower().str.contains(q)
            | disp_df["Type"].str.lower().str.contains(q)
            | disp_df["File"].str.lower().str.contains(q)
        )
        disp_df = disp_df[mask]

    st.dataframe(disp_df, use_container_width=True, hide_index=True)

    st.subheader("Channel Deep-Dive")
    available_chs = [cp.sensor for cp in rep.channel_profiles if cp.status != "MISSING"]
    if available_chs:
        sel_ch = st.selectbox("Select sensor for detailed profile & waveform", available_chs, key="di_sel_ch")
        cp = [c for c in rep.channel_profiles if c.sensor == sel_ch][0]
        render_kpi_grid(
            [
                {
                    "label": "Min / Max",
                    "value": f"{cp.min_val:.3f} / {cp.max_val:.3f}" if cp.min_val is not None else "N/A",
                },
                {
                    "label": "Mean / Std",
                    "value": f"{cp.mean_val:.3f} / {cp.std_val:.3f}" if cp.mean_val is not None else "N/A",
                },
                {
                    "label": "Median (IQR)",
                    "value": (
                        f"{cp.median_val:.3f} ({(cp.p75 - cp.p25):.3f})"
                        if cp.median_val is not None and cp.p75 is not None and cp.p25 is not None
                        else "N/A"
                    ),
                },
                {
                    "label": "Constant Cycles",
                    "value": f"{cp.constant_cycle_count} / {cp.n_cycles_parsed}",
                },
            ],
            min_card_px=190,
        )

        ch_c1, ch_c2 = st.columns(2)
        with ch_c1:
            if cp.representative_waveform:
                st.plotly_chart(
                    plot_representative_waveform(cp.representative_waveform, cp.sensor, cp.representative_raw_length),
                    use_container_width=True,
                )
        with ch_c2:
            if len(ing.feature_df) > 1 and f"{cp.sensor}_mean" in ing.feature_df.columns:
                st.plotly_chart(plot_cycle_trend(ing.feature_df, cp.sensor), use_container_width=True)
            else:
                st.info("Single-cycle summary; cycle-by-cycle trend requires >= 2 cycles.")

        if cp.notes:
            for n in cp.notes:
                st.caption(f"Note: {n}")

    st.subheader("Data-Quality Findings (Severity Order)")
    if rep.findings:
        find_df = pd.DataFrame([f.to_dict() for f in rep.findings])
        st.dataframe(find_df, use_container_width=True, hide_index=True)
    else:
        st.success("No data-quality warnings or errors detected.")

    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "Export Scan Report (JSON)",
        data=rep.to_json(),
        file_name="veyra_dataset_scan_report.json",
        mime="application/json",
    )
    dl2.download_button(
        "Export Channel Profile (CSV)",
        data=rep.channel_profile_df().to_csv(index=False),
        file_name="veyra_channel_profile.csv",
        mime="text/csv",
    )
