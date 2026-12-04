"""VEYRA: Evidence-Gated Multisensor Intelligence and Recovery — Industrial Dashboard (P34)."""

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

from dashboard.state import is_analysis_current, load_veyra_system, run_analysis_into_state  # noqa: E402
from dashboard.theme import inject_theme_css  # noqa: E402
from dashboard.views.analysis_results import render_analysis_results  # noqa: E402
from dashboard.views.dataset_inspection import render_dataset_inspection  # noqa: E402
from dashboard.views.demonstration_lab import render_demonstration_lab  # noqa: E402
from dashboard.views.documentation import render_documentation  # noqa: E402
from dashboard.views.model_validation import render_model_validation  # noqa: E402
from dashboard.views.workspace import render_workspace  # noqa: E402

# Backward-compatible export alias for tests/scripts
_run_analysis_into_state = run_analysis_into_state

PRIMARY_NAV: tuple[str, ...] = (
    "Workspace",
    "Dataset inspection",
    "Analysis results",
    "Model validation",
    "Demonstration lab",
    "Documentation",
)


def main() -> None:
    st.set_page_config(
        page_title="VEYRA — Multisensor Intelligence",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_theme_css()

    st.sidebar.markdown("### VEYRA")
    st.sidebar.caption("Evidence-Gated Multisensor Intelligence")
    section = st.sidebar.radio("Navigation", PRIMARY_NAV, index=0, key="veyra_nav")

    st.sidebar.divider()
    sidebar_status = st.sidebar.empty()
    st.sidebar.caption("Research prototype (not safety-certified). 14 physical UCI channels (D012).")

    try:
        system = load_veyra_system()
    except Exception as exc:
        st.error(f"Failed to initialize VEYRA pipeline: {exc}")
        return

    if section == "Workspace":
        render_workspace(system)
    elif section == "Dataset inspection":
        render_dataset_inspection(system)
    elif section == "Analysis results":
        render_analysis_results(system)
    elif section == "Model validation":
        render_model_validation(system)
    elif section == "Demonstration lab":
        render_demonstration_lab(system)
    else:
        render_documentation(system)

    # Render sidebar status AFTER page execution so same-rerun uploads, config edits,
    # and analysis runs never display stale status in the sidebar.
    staged = st.session_state.get("veyra_staged")
    analysed = st.session_state.get("veyra_analysis")
    if is_analysis_current(staged, analysed) and analysed:
        sidebar_status.success(f"Analysed: {analysed['meta'].get('dataset_or_upload_id')}")
    elif staged:
        sidebar_status.info(f"Staged: {staged['dataset_name']}")
    else:
        sidebar_status.caption("Status: Ready for dataset upload")


if __name__ == "__main__":
    main()
