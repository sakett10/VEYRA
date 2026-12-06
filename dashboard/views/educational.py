"""Compact, plain-English educational guide for VEYRA's 7-stage pipeline."""

from __future__ import annotations

import streamlit as st

_PIPELINE_STAGES: tuple[tuple[str, str, str], ...] = (
    (
        "1. Data ingestion",
        "Reads multi-sensor files or benchmark cycles, checks timestamps and units, and preserves missing values instead of filling them with guesses.",
        "Format detection routes CSV/TSV/JSON/Parquet/MAT/NPY/headerless UCI TXT files through specialized adapters (`src/veyra/product/ingestion/`). Textual tokens (`nan`, `na`, `null`) remain `NaN`, and raw files are never overwritten.",
    ),
    (
        "2. Feature extraction",
        "Summarizes each cycle's sensor waveform into statistics and explicit missing-data counts so later models know when samples dropped out.",
        "Computes `98` physical summary features (`mean, std, min, max, first_half_mean, second_half_mean, slope` across `14` channels) plus `56` explicit missingness features (`154` total, expanded to `182` for consistency-aware detection).",
    ),
    (
        "3. Anomaly detection",
        "Checks whether each sensor reading matches normal physical behavior across related sensors.",
        "`ConsistencyAwareDetector` (`HistGradientBoostingClassifier`) evaluates `182` cross-sensor, summary, and missingness features against validation-tuned per-sensor thresholds `tau_c` (`PRESENT_AND_SUSPECT` on `[0.50*tau_c, tau_c)`), guarded against zero-variance flatlines.",
    ),
    (
        "4. Sensor reliability assessment",
        "Assigns downstream diagnosis weights — separate from whether the physical sensor itself is quarantined.",
        "`DynamicReliabilityEstimator` computes `[0, 1]` internal heuristic weights (`score_observed` for unflagged sensors; `score_reconstructed` for flagged sensors using gate decision, conformal width ratio, same-modality donors, and regime entropy) before `ReliabilityConditionDiagnoser` (`HistGradientBoostingClassifier`) diagnoses equipment health.",
    ),
    (
        "5. Cross-sensor reconstruction",
        "Estimates a missing or faulty sensor's value from healthy sensors in other physical modalities (e.g., inferring pressure from flow, power, and temperature).",
        "`MultiPathwayReconstructor` combines a neighbor-masked primary HGBR model with a strict cross-modal HGBR pathway (`y_primary`, `y_cross_modal`) conditioned on the estimated operating regime.",
    ),
    (
        "6. EvidenceGate",
        "Acts as a safety check: permits a reconstructed value only when enough healthy sensors agree, or rejects and withholds it when evidence is too weak.",
        "`EvidenceGate` checks `>= 8` healthy neighbors, `>= 3` modalities, physical training bounds, primary-vs-cross-modal agreement, and split-conformal width ratio. On `REJECT`, inferred values and intervals are withheld (`None`) — never silently imputed.",
    ),
    (
        "7. Sequential recovery",
        "Quarantines faulty or returning sensors across cycles until they repeatedly agree with healthy peers before trusting them again.",
        "`SequentialRecoveryMonitor` tracks a 7-state lifecycle (`HEALTHY`, `DEGRADED`, `QUARANTINED`, `MISSING`, `RECOVERING`, etc.) using clean-cycle streaks and EWMA normalized residuals against conformal half-widths (`required_clean_cycles = 3`).",
    ),
)


def render_how_veyra_works() -> None:
    """Render compact 'How VEYRA works' section with plain + expandable technical notes."""
    st.subheader("How VEYRA works")
    st.markdown(
        '<div class="veyra-muted-box">'
        "<b>Four ideas at a glance:</b> "
        "<b>Anomaly detection</b> asks <i>'Is this sensor reading behaving abnormally?'</i> &bull; "
        "<b>Sensor reliability</b> asks <i>'How much should we trust this sensor right now?'</i> &bull; "
        "<b>Reconstruction</b> estimates a missing/faulty sensor from healthy peers &bull; "
        "<b>Uncertainty</b> gives the 90% error range around a reconstructed value."
        "</div>",
        unsafe_allow_html=True,
    )
    cols = st.columns(2)
    for idx, (title, simple_txt, tech_txt) in enumerate(_PIPELINE_STAGES):
        with cols[idx % 2]:
            st.markdown(
                f'<div class="veyra-surface" style="padding:12px 14px; margin-bottom:8px;">'
                f'<div style="font-weight:700; margin-bottom:4px;">{title}</div>'
                f'<div class="veyra-muted" style="font-size:0.90rem;">{simple_txt}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            with st.expander(f"Technical details — {title}", expanded=False):
                st.caption(tech_txt)
