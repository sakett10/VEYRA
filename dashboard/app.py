"""VEYRA: Evidence-Gated Multisensor Intelligence Workstation — Streamlit Entry Point."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = str(ROOT / "src")
if not sys.path or sys.path[0] != SRC_PATH:
    sys.path.insert(0, SRC_PATH)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.state import (  # noqa: E402
    get_execution_state,
    is_analysis_current,
    load_veyra_system,
    run_analysis_into_state,
)
from dashboard.theme import execution_state_badge, inject_theme_css  # noqa: E402
from dashboard.views.analyze import render_analyze  # noqa: E402
from dashboard.views.evidence_audit import render_evidence_audit  # noqa: E402
from dashboard.views.model_validation import render_model_validation  # noqa: E402
from dashboard.views.overview import render_overview  # noqa: E402
from dashboard.views.recovery_studio import render_recovery_studio  # noqa: E402
from dashboard.views.results_explanation import render_results_explanation  # noqa: E402
from dashboard.views.sensor_intelligence import render_sensor_intelligence  # noqa: E402

# Backward-compatible export alias for tests/scripts
_run_analysis_into_state = run_analysis_into_state

PRIMARY_NAV: tuple[str, ...] = (
    "Overview",
    "Analyze",
    "Results & Explanation",
)

ADVANCED_LAB_TOOLS: tuple[str, ...] = (
    "Primary workflow",
    "Sensor Intelligence",
    "Recovery Studio",
    "Evidence Audit",
    "Model Validation",
)


def _on_primary_nav_change() -> None:
    """Return to primary view when user selects a top-level navigation item."""
    st.session_state["veyra_adv_nav"] = "Primary workflow"


def main() -> None:
    st.set_page_config(
        page_title="VEYRA — Multisensor Intelligence Workstation",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme_css()

    st.sidebar.markdown("### VEYRA")
    st.sidebar.caption("Evidence-Gated Multisensor Intelligence (SenseFusion)")
    section = st.sidebar.radio(
        "Navigation",
        PRIMARY_NAV,
        index=0,
        key="veyra_nav",
        on_change=_on_primary_nav_change,
    )

    st.sidebar.markdown("**Specialist workspaces**")
    st.sidebar.caption(
        "Demonstration and forensic tools. Pick the first entry to return to the guided workflow."
    )
    adv_tool = st.sidebar.radio(
        "Specialist tools",
        ADVANCED_LAB_TOOLS,
        index=0,
        key="veyra_adv_nav",
    )

    st.sidebar.divider()
    sidebar_exec = st.sidebar.empty()
    sidebar_status = st.sidebar.empty()
    st.sidebar.caption("Research prototype (not safety-certified). 14 physical UCI channels (D012).")

    try:
        system = load_veyra_system()
    except Exception as exc:
        sidebar_exec.markdown(execution_state_badge("Failed"), unsafe_allow_html=True)
        st.error(f"Failed to initialize VEYRA pipeline: {exc}")
        return

    if adv_tool != "Primary workflow":
        if adv_tool == "Sensor Intelligence":
            render_sensor_intelligence(system)
        elif adv_tool == "Recovery Studio":
            render_recovery_studio(system)
        elif adv_tool == "Evidence Audit":
            render_evidence_audit(system)
        else:
            render_model_validation(system)
    elif section == "Overview":
        render_overview(system)
    elif section == "Analyze":
        render_analyze(system)
    else:
        render_results_explanation(system)

    # Render sidebar execution & dataset status AFTER page execution so same-rerun
    # uploads, config edits, failures, and runs never display stale sidebar status.
    staged = st.session_state.get("veyra_staged")
    analysed = st.session_state.get("veyra_analysis")
    exec_state = get_execution_state(st.session_state, staged, analysed)
    sidebar_exec.markdown(execution_state_badge(exec_state), unsafe_allow_html=True)
    if st.session_state.get("veyra_analysis_error"):
        sidebar_status.error("Last run failed / cancelled")
    elif is_analysis_current(staged, analysed) and analysed:
        sidebar_status.success(f"Analysed: {analysed['meta'].get('dataset_or_upload_id')}")
    elif staged:
        sidebar_status.info(f"Staged: {staged['dataset_name']}")
    else:
        sidebar_status.caption("Status: Ready for dataset load")


if __name__ == "__main__":
    main()
