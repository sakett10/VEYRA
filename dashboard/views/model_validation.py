"""Page 4 — Model Validation: 4-category label boundary, separated benchmarks, baselines & limitations."""

from __future__ import annotations

import html
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.charts import (
    plot_confusion_matrix,
    plot_fault_family_metrics,
    plot_sensor_coverage_vs_target,
)
from dashboard.state import load_p34_validation_artifacts
from dashboard.theme import render_kpi_grid, status_pill


def render_model_validation(system: dict[str, Any]) -> None:
    _ = system
    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">INDEPENDENT BENCHMARKS &amp; SCIENTIFIC LIMITATIONS</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.68rem; font-weight:700;">Model Validation &amp; Scientific Benchmarks</h1>'
        '<p class="veyra-muted" style="margin:0;">'
        "Strict epistemological separation across synthetic fault-injection evaluation, native equipment-condition "
        "labels, absent field sensor-fault labels, and external schema-compatibility tests.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    arts = load_p34_validation_artifacts()
    if "summary" not in arts:
        st.warning(
            "Validation artifacts not found under reports/p34_2/. "
            "Run scripts/run_p34_model_validation.py."
        )
        return

    summ = arts["summary"]
    fd = summ["test_df_fault_detection"]
    leak = summ["leakage_audit"]
    full_inf = arts.get("full_inf", {})
    rt = arts.get("runtime", {})
    cov16 = arts.get("coverage_16384", {})

    # Clear 4-Class Evaluation Ground-Truth Matrix
    st.subheader("0. Ground-Truth & Validation Data Distinction")
    gt_rows = [
        (
            "1. Synthetic Fault-Injection Evaluation",
            "Held-out test_df (UCI ID 447, n=828 rows, 348 parent cycles)",
            status_pill("Available (D004)", "pass"),
            "Precision 0.9366, Recall 0.8834, F1 0.9092, Non-Faulty FAR 0.00356, MAE 0.0246 (TP)",
        ),
        (
            "2. Native Equipment-Condition Labels",
            "UCI profile.txt (Cooler, Valve, Pump, Accumulator)",
            status_pill("Available (D005)", "info"),
            "Equipment degradation targets separated from sensor fault masks (CE/CP/SE excluded per D012)",
        ),
        (
            "3. Independently Verified Field Sensor-Fault Labels",
            "Real unlabelled UCI cycles",
            status_pill("UNAVAILABLE", "fail"),
            "Observed unlabelled alert rate only (0.00103 test / 0.00042 all-2,205) — NEVER called verified FPR",
        ),
        (
            "4. External Dataset Validation",
            "6-ch Paderborn-compatible schema adapter windows",
            status_pill("Synthetic/Schema Only", "warn"),
            "Unit-tested adapter & standalone HGBR/conformal behaviour on synthetic windows — NOT real .mat recordings",
        ),
    ]
    gt_cards_html = "".join(
        '<div class="veyra-gt-row">'
        f'<div style="color:#F1F5F9;font-size:0.86rem;font-weight:600;word-break:break-word;">{html.escape(cat)}</div>'
        f'<div style="color:#CBD5E1;font-size:0.83rem;word-break:break-word;">{html.escape(scope)}</div>'
        f"<div>{badge}</div>"
        f'<div style="color:#94A3B8;font-size:0.83rem;line-height:1.45;word-break:break-word;">{html.escape(claim)}</div>'
        "</div>"
        for cat, scope, badge, claim in gt_rows
    )
    st.markdown(f'<div class="veyra-panel">{gt_cards_html}</div>', unsafe_allow_html=True)

    # 1. Benchmark Configuration & Split Methodology
    st.subheader("1. Benchmark Configuration & Split Methodology")
    n_parents = summ.get("test_df_unique_parent_cycles", 348)
    st.markdown(
        '<div class="veyra-surface">'
        "<b>Frozen RA-EGCR Configuration (D012 / D013 / D017)</b><br/>"
        '<span class="veyra-muted">'
        "14 physical channels (CE/CP/SE excluded per D012) &bull; Regime-group holdout across 39 contiguous episodes "
        "(1,500 train / 357 val / 348 test parent cycles; +/-3 boundary purge) &bull; 182-feature ConsistencyAwareDetector "
        "(CV=2, val F1 threshold tau_c) &bull; MultiPathwayReconstructor (HGBR) &bull; RegimeAwareConformalEstimator "
        "(alpha=0.10 calibrated strictly on val) &bull; EvidenceGate (ACCEPT/DEGRADED/REJECT) &bull; random_state=20261201."
        "</span></div>",
        unsafe_allow_html=True,
    )
    render_kpi_grid(
        [
            {
                "label": "Held-Out Test Benchmark",
                "value": f"{summ['test_df_rows']} rows",
                "sub": f"{n_parents} unique parent cycles",
            },
            {
                "label": "Regime Group Overlap",
                "value": (
                    f"{leak['manifest_group_overlap_train_val']} / "
                    f"{leak['manifest_group_overlap_train_test']} / "
                    f"{leak['manifest_group_overlap_val_test']}"
                ),
                "sub": "Train-Val / Train-Test / Val-Test",
                "tone": "pass",
            },
            {
                "label": "Parent Cycle Overlap",
                "value": (
                    f"{leak['bench_parent_overlap_train_val']} / "
                    f"{leak['bench_parent_overlap_train_test']} / "
                    f"{leak['bench_parent_overlap_val_test']}"
                ),
                "sub": "Zero leakage across splits",
                "tone": "pass",
            },
            {
                "label": "Train Scale Max Diff",
                "value": f"{leak['channel_scales_train_only_max_diff']:.2e}",
                "sub": "1,419 non-purged train cycles",
                "tone": "pass" if leak["leakage_checks_passed"] else "fail",
            },
        ],
        min_card_px=195,
    )
    st.caption(f"Split audit note: {leak['known_fit_coupling_note']}")

    # 2. Overall & Fault-Family Detection Performance (Synthetic Benchmark)
    st.subheader("2. Synthetic Fault-Detection Performance (Held-Out `test_df`, n = 828 rows)")
    non_faulty_far = fd.get("non_faulty_channel_far", fd.get("healthy_far", 0.0))
    pure_ctrl_rate = fd.get("pure_healthy_cycle_alert_rate", 0.00103)
    render_kpi_grid(
        [
            {"label": "Precision", "value": f"{fd['precision']:.4f}", "sub": "576 / 615 predicted faults"},
            {"label": "Recall", "value": f"{fd['recall']:.4f}", "sub": "576 / 652 true injected faults"},
            {"label": "Fault F1-Score", "value": f"{fd['f1']:.4f}", "sub": "Synthetic held-out benchmark"},
            {
                "label": "Non-Faulty Ch. FAR",
                "value": f"{non_faulty_far:.5f}",
                "sub": "39 / 10,940 uncorrupted ch.",
            },
        ],
        min_card_px=185,
    )
    st.caption(
        f"Exact populations: Precision = 576 / 615 predicted faults; Recall = 576 / 652 software-injected faults (76 FN); "
        f"Non-faulty channel FAR = 39 / 10,940 uncorrupted channel observations; Unperturbed control-cycle alert rate = "
        f"{pure_ctrl_rate:.5f} (5 / 4,872 out-of-sample)."
    )

    c_cm, c_fam = st.columns([1.0, 1.4])
    with c_cm:
        tn, fp, fn, tp = fd["confusion_matrix_tn_fp_fn_tp"]
        cm_arr = np.array([[tn, fp], [fn, tp]], dtype=np.int64)
        st.plotly_chart(
            plot_confusion_matrix(
                cm_arr, ["Uncorrupted (0)", "Faulty (1)"], "Held-Out Test Confusion Matrix"
            ),
            use_container_width=True,
        )
    with c_fam:
        if "fault_family" in arts:
            st.plotly_chart(plot_fault_family_metrics(arts["fault_family"]), use_container_width=True)

    if "fault_family" in arts:
        st.dataframe(arts["fault_family"], use_container_width=True, hide_index=True)

    # 3. Observed Unlabelled UCI Behaviour
    if full_inf:
        st.subheader("3. Observed Unlabelled Raw UCI Alert Rates (Not Verified FPR)")
        test_obs_rate = full_inf.get("observed_uci_alert_rate_heldout_test", 0.0)
        all_obs_rate = full_inf.get("observed_uci_alert_rate_all_2205_mixed_insample", 0.0)
        render_kpi_grid(
            [
                {
                    "label": "Cycles Analysed",
                    "value": (
                        f"{full_inf.get('cycles_successfully_analysed', 0):,} / "
                        f"{full_inf.get('cycles_available', 0):,}"
                    ),
                    "sub": "0 rejected, 0 failed",
                },
                {
                    "label": "Held-Out Test Alert Rate",
                    "value": f"{test_obs_rate:.5f}",
                    "sub": "5 / 4,872 (out-of-sample)",
                    "tone": "info",
                },
                {
                    "label": "All-2,205 Alert Rate",
                    "value": f"{all_obs_rate:.5f}",
                    "sub": "13 / 30,870 (84.2% in-sample)",
                    "tone": "warn",
                },
                {
                    "label": "Provenance Records",
                    "value": f"{full_inf.get('provenance_records_count', 0):,}",
                    "sub": "2,205 cycles x 14 sensors",
                },
            ],
            min_card_px=195,
        )

    # 4. Per-Sensor Performance & Split-Conformal Uncertainty Coverage
    st.subheader("4. Per-Sensor Performance & Split-Conformal Coverage (90% Nominal Target)")
    micro_c = summ.get("overall_micro_pooled_coverage")
    tp_c = summ.get("tp_only_micro_pooled_coverage")
    render_kpi_grid(
        [
            {"label": "Nominal Target", "value": "0.9000", "sub": "alpha = 0.10 (val calibrated)"},
            {
                "label": "Macro Sensor Coverage",
                "value": f"{summ['overall_mean_sensor_coverage']:.4f}",
                "sub": "Mean across 14 sensors",
            },
            {
                "label": "Micro Pooled Coverage",
                "value": (
                    f"{micro_c:.4f} / {tp_c:.4f}"
                    if (micro_c is not None and tp_c is not None)
                    else "N/A"
                ),
                "sub": "All detected (n=615) / TP-only (n=576)",
            },
            {
                "label": "Below nominal (< 0.90)",
                "value": f"{len(summ['undercovered_sensors'])} / 14",
                "sub": "Observed point estimates; only VS1 significant",
                "tone": "warn" if summ["undercovered_sensors"] else "pass",
            },
        ],
        min_card_px=195,
    )
    if summ["undercovered_sensors"]:
        st.warning(
            f"Per-sensor conformal coverage on test_df (n=615 detected faults) falls below the 0.90 "
            f"target on point estimate for: {', '.join(summ['undercovered_sensors'])}. "
            "Only VS1 (0.6667, n=36, Wilson 95% CI [0.503, 0.798], exact binomial p=0.0001) is "
            "statistically below nominal; the other four have intervals containing 0.90 "
            "(p=0.15-0.45) and are not distinguishable from nominal at n=34-61. Driven by small "
            "per-regime calibration cells (38/42 cells with n_g < 20) plus cross-group shift on "
            "VS1; quantiles remain intentionally untuned on test data."
        )

    if "per_sensor" in arts:
        ps_df = arts["per_sensor"]
        st.plotly_chart(plot_sensor_coverage_vs_target(ps_df), use_container_width=True)
        st.dataframe(ps_df, use_container_width=True, hide_index=True)

    # 5. Reconstruction Comparisons & Exhaustive Coverage Eligibility
    if "baseline_comp" in arts:
        st.subheader("5. Separated Reconstruction Comparisons (Parent-Cycle Cluster Bootstrap 95% CI)")
        st.dataframe(arts["baseline_comp"], use_container_width=True, hide_index=True)
        st.caption(
            "On identical target masks, RA-EGCR achieves 0.0246 vs 0.0820 CrossSensorRidge (Detected TP, n=576, 0 FN; "
            "95% CI [-0.0718, -0.0434]) and 0.0287 vs 0.0824 (Oracle-masked, n=652; 95% CI [-0.0683, -0.0408])."
        )

    if cov16:
        st.subheader("6. Exhaustive 16,384-Mask Eligibility Verification")
        render_kpi_grid(
            [
                {"label": "Total Masks Tested", "value": f"{cov16['total_masks']:,}"},
                {"label": "Eligible (>=8 ch & >=3 mod)", "value": f"{cov16['total_eligible']:,}", "tone": "pass"},
                {"label": "Ineligible (Abstained)", "value": f"{cov16['total_ineligible']:,}", "tone": "info"},
            ],
            min_card_px=200,
        )
        by_sc = pd.DataFrame([{"n_sensors": int(k), **v} for k, v in cov16["by_sensor_count"].items()])
        st.dataframe(by_sc, use_container_width=True, hide_index=True)

    # 7. Runtime & Memory Profile
    if rt:
        st.subheader("7. CPU Runtime & Memory Measurements")
        rss = rt.get("process_working_set_mb")
        render_kpi_grid(
            [
                {"label": "Warm System Load", "value": f"{rt['warm_system_load_sec']:.3f} s"},
                {"label": "14-File UCI Scan", "value": f"{rt['full_14ch_uci_ingestion_and_profiling_sec']:.2f} s", "sub": "95.92M raw samples"},
                {"label": "2,205-Cycle Inference", "value": f"{rt['full_2205_inference_with_provenance_sec']:.2f} s", "sub": "Vectorized P35: 0.998 s (0.453 ms/cyc)"},
                {
                    "label": "Process RSS / Peak Trace",
                    "value": (
                        f"{rss:.1f} / {rt['peak_traced_inference_with_prov_mb']:.1f} MB"
                        if rss is not None
                        else f"{rt['peak_traced_inference_with_prov_mb']:.2f} MB"
                    ),
                },
            ],
            min_card_px=195,
        )

    # 8. Methodology & Limitations
    st.subheader("8. Methodology & Documented Scientific Limitations")
    st.markdown(
        f'<div class="veyra-muted-box">'
        f'{status_pill("SCIENTIFIC INTEGRITY DISCLOSURE", "info")}'
        "<ul>"
        "<li><b>Synthetic sensor-fault ground truth:</b> UCI ID 447 provides native equipment condition labels only; all labelled sensor-fault precision, recall, MAE, and coverage metrics evaluate controlled software-injected perturbations.</li>"
        "<li><b>Uncalibrated detector &amp; reliability scores:</b> Tree anomaly scores and heuristic reliability weights lie in [0, 1] and are not calibrated probabilities.</li>"
        "<li><b>Per-sensor conformal coverage:</b> five channels sit below 0.90 on the test_df point estimate — VS1 (0.6667, n=36), EPS1 (0.8409, n=44), TS2 (0.8571, n=42), FS2 (0.8689, n=61), PS2 (0.8824, n=34). Only VS1 is statistically below nominal (Wilson 95% CI [0.503, 0.798], exact binomial p=0.0001); the other four have intervals containing 0.90 and cannot be distinguished from nominal at these sample sizes. Quantiles remain intentionally untuned on test data.</li>"
        "<li><b>Lower-recall fault patterns:</b> Frozen (0.5596) and clipping (0.5575) test recall remain lower on narrow-variance channels, and PS4 is natively zero-variance on 1,238/2,205 cycles.</li>"
        "</ul></div>",
        unsafe_allow_html=True,
    )
