"""Dashboard smoke & 5-section Workstation AppTest runtime verification (T021 / Competition UX)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_apptest_renders_and_interacts_without_errors() -> None:
    app_path = ROOT / "dashboard" / "app.py"
    assert app_path.exists()

    at = AppTest.from_file(str(app_path), default_timeout=150)
    at.run(timeout=150)
    assert not at.exception, f"Startup exception: {at.exception}"
    assert not at.error, f"Startup error banner: {at.error}"

    # 1. Opens on Overview with 3-item primary navigation + Advanced Laboratory
    nav = at.sidebar.radio[0]
    assert list(nav.options) == [
        "Overview",
        "Analyze",
        "Results & Explanation",
    ]
    assert nav.value == "Overview"

    # 2. Navigate to Analyze -> Load UCI sample dataset -> Analyse Dataset
    at.sidebar.radio[0].set_value("Analyze").run(timeout=60)
    btn_uci = [b for b in at.button if b.key == "btn_load_uci"][0]
    btn_uci.click().run(timeout=60)
    assert not at.exception
    assert not at.error

    btn_analyse = [b for b in at.button if b.key == "btn_analyse_dataset"][0]
    btn_analyse.click().run(timeout=60)
    assert not at.exception
    assert not at.error
    assert "veyra_analysis" in at.session_state

    # 3. Switch to Results & Explanation, then Advanced Laboratory views
    at.sidebar.radio[0].set_value("Results & Explanation").run(timeout=60)
    assert not at.exception
    assert not at.error

    for page in ("Sensor Intelligence", "Model Validation", "Evidence Audit"):
        at.sidebar.radio[1].set_value(page).run(timeout=60)
        assert not at.exception, f"{page} exception: {at.exception}"
        assert not at.error, f"{page} error: {at.error}"

    # 4. Switch to Recovery Studio & test Guided Demo Next/Restart
    at.sidebar.radio[1].set_value("Recovery Studio").run(timeout=60)
    assert not at.exception, f"Recovery Studio exception: {at.exception}"
    assert not at.error, f"Recovery Studio error: {at.error}"

    btn_next = [b for b in at.button if b.key == "demo_next"][0]
    btn_next.click().run(timeout=60)
    assert at.session_state["demo_step"] == 2
    btn_restart = [b for b in at.button if b.key == "demo_restart"][0]
    btn_restart.click().run(timeout=60)
    assert at.session_state["demo_step"] == 1
