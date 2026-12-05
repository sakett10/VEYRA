"""Dashboard multi-cycle Overview & slider state regression tests (DEFECT-B2)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from streamlit.testing.v1 import AppTest

from dashboard.state import load_veyra_system, run_analysis_into_state
from dashboard.views.recovery_studio import apply_controlled_demo_fault
from src.veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.data.constants import PHYSICAL_CHANNELS

ROOT = Path(__file__).resolve().parents[1]


def test_b2_overview_focuses_flagged_cycle_when_cycle_zero_is_healthy() -> None:
    """When cycle 0 is clean and cycle 3 fails, Overview must NOT falsely report Healthy."""
    system = load_veyra_system()
    healthy_rows = (
        system["test_df"][system["test_df"]["fault_type"] == "healthy"]
        .iloc[:4]
        .copy()
        .reset_index(drop=True)
    )
    # Keep cycles 0..2 healthy, inject Missing fault only on cycle 3
    faulted_3, _ = apply_controlled_demo_fault(
        healthy_rows.iloc[[3]].copy(),
        "PS1",
        "Missing",
        2.5,
        float(system["scales"]["PS1"]),
        raw_waveform=np.full(10, np.nan),
    )
    for m in MISSINGNESS_FEATURE_NAMES:
        if f"PS1_{m}" in faulted_3.columns:
            faulted_3[f"PS1_{m}"] = 1.0
    seq_df = healthy_rows.copy()
    seq_df.iloc[3] = faulted_3.iloc[0]

    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=150)
    at.run(timeout=150)
    assert not at.exception and not at.error

    # Populate state via real product function (without fabricating outputs)
    store = dict(at.session_state.to_dict()) if hasattr(at.session_state, "to_dict") else {}
    payload = run_analysis_into_state(
        system,
        seq_df,
        {"dataset_or_upload_id": "b2_multicycle_test"},
        uploaded_sensors=list(PHYSICAL_CHANNELS),
        source_signature="b2_sig_4cyc",
        state_store=store,
    )
    assert payload is not None
    at.session_state["veyra_staged"] = {
        "source_signature": "b2_sig_4cyc",
        "source_type": "uci_sample",
        "dataset_name": "b2_multicycle_test",
        "raw_df": seq_df,
        "meta": {"dataset_or_upload_id": "b2_multicycle_test"},
        "uploaded_sensors": list(PHYSICAL_CHANNELS),
        "invalid_sensors": [],
    }
    at.session_state["veyra_analysis"] = payload
    at.session_state["veyra_exec_state"] = "Completed"
    at.run(timeout=60)
    assert not at.exception and not at.error

    # Check Overview auto-focuses cycle 3 and never prints Healthy (Consistent)
    md_text = " ".join(m.value for m in at.markdown)
    assert "Fault(s) Flagged" in md_text
    assert "Healthy (Consistent)" not in md_text
    assert int(at.session_state["ov_cycle_idx"]) == 3

    # Navigate to Evidence & Audit with stale oversized ea_cycle_idx=10 -> must safely clamp to 0
    at.session_state["ea_cycle_idx"] = 10
    at.sidebar.radio[0].set_value("Evidence & Audit").run(timeout=60)
    assert not at.exception and not at.error
    assert int(at.session_state["ea_cycle_idx"]) == 0
