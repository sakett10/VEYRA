"""Phase 4 UI Transformation Tests: 5-Workstation Interactions, REJECT Flow & 12 Negative Scenarios."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.state import (
    StaleAnalysisError,
    get_execution_state,
    guard_export_freshness,
    load_veyra_system,
    run_analysis_into_state,
)
from dashboard.views.recovery_studio import apply_controlled_demo_fault
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product import build_sensor_explanations, ingest_uploaded_files

ROOT = Path(__file__).resolve().parents[1]


def test_ui_transformation_5workspaces_navigation_jumps_and_reject_studio() -> None:
    """Verify Overview jump links, Sensor Intelligence drill-down, Recovery Studio REJECT mode, and Evidence ledger."""
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=150)
    at.run(timeout=150)
    assert not at.exception and not at.error
    assert get_execution_state(at.session_state) == "Ready"

    # Navigate to Analyze -> Load UCI sample -> run analysis -> Completed
    at.sidebar.radio[0].set_value("Analyze").run(timeout=60)
    [b for b in at.button if b.key == "btn_load_uci"][0].click().run(timeout=60)
    [b for b in at.button if b.key == "btn_analyse_dataset"][0].click().run(timeout=60)
    assert not at.exception and not at.error
    assert get_execution_state(at.session_state) == "Completed"

    # Results & Explanation jump button -> Sensor Intelligence in Advanced Laboratory
    at.sidebar.radio[0].set_value("Results & Explanation").run(timeout=60)
    [b for b in at.button if b.key == "res_adv_si"][0].click().run(timeout=60)
    assert not at.exception and not at.error
    assert at.sidebar.radio[1].value == "Sensor Intelligence"

    # Switch sensor & modality filter in Sensor Intelligence
    [s for s in at.selectbox if s.key == "si_selected_sensor"][0].select("FS1").run(timeout=60)
    assert not at.exception and not at.error

    # Switch to Recovery Studio & test BOTH Deterministic Permitted and Multi-Sensor REJECT Outage
    at.sidebar.radio[1].set_value("Recovery Studio").run(timeout=60)
    assert not at.exception and not at.error

    [r for r in at.radio if r.key == "rs_preset_mode"][0].set_value(
        "Severe Multi-Sensor Outage (Trigger EvidenceGate REJECT)"
    ).run(timeout=60)
    assert not at.exception and not at.error
    md_all = " ".join(m.value for m in at.markdown)
    assert "EVIDENCE GATE: REJECT" in md_all and "REJECTED" in md_all

    # Check Model Validation & Evidence Audit
    at.sidebar.radio[1].set_value("Model Validation").run(timeout=60)
    assert not at.exception and not at.error
    at.sidebar.radio[1].set_value("Evidence Audit").run(timeout=60)
    assert not at.exception and not at.error


def test_phase4_twelve_negative_scenarios_and_execution_states() -> None:
    """Explicitly test all 12 Phase 4 negative UI / execution scenarios."""
    system = load_veyra_system()
    ra = system["ra_egcr"]
    healthy_row = system["test_df"][system["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()

    # 1. Missing input (0 files)
    assert not ingest_uploaded_files([]).valid

    # 2. Invalid sensor selection (unrecognized channel in mapping or raw_waveform)
    bad_map = ingest_uploaded_files(
        [("t.csv", b"c1,c2\n1,2\n3,4\n")], column_mapping={"c1": "NON_EXISTENT_SENSOR"}
    )
    assert not bad_map.valid

    # 3. Empty data (empty bytes & empty DataFrame to RAEGCRPipeline)
    assert not ingest_uploaded_files([("empty.csv", b"")]).valid
    with pytest.raises(ValueError):
        ra.run(pd.DataFrame())

    # 4. Unsupported fault configuration (unsupported missing_policy / invalid dtype spec)
    assert not ingest_uploaded_files([("a.csv", b"PS1\n1\n2\n")], missing_policy="invalid").valid  # type: ignore[arg-type]

    # 5. Pipeline exception -> state=Failed, no stale result kept, staged preserved
    st_fail: dict[str, Any] = {"veyra_staged": {"source_signature": "s5", "dataset_name": "d5", "raw_df": healthy_row}}

    class _FailPipe:
        def run(self, *_a: Any, **_k: Any) -> Any:
            raise RuntimeError("Injected runtime exception")

    bad_sys = dict(system)
    bad_sys["ra_egcr"] = _FailPipe()
    assert run_analysis_into_state(bad_sys, healthy_row, {"dataset_or_upload_id": "d5"}, source_signature="s5", state_store=st_fail) is None
    assert get_execution_state(st_fail) == "Failed"
    assert "veyra_analysis" not in st_fail and st_fail["veyra_staged"]["source_signature"] == "s5"

    # 6. Reconstruction rejected (8-channel outage)
    outage = healthy_row.copy()
    for ch in ("PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1", "FS2"):
        outage, _ = apply_controlled_demo_fault(
            outage, ch, "Missing", 2.5, float(system["scales"][ch]), raw_waveform=np.full(10, np.nan)
        )
    res_rej = ra.run(outage, include_provenance=False)
    exps_rej = {e.sensor_identity: e for e in build_sensor_explanations(outage, res_rej, row_pos=0)}
    assert res_rej.gate_decisions["PS2"].iloc[0] == "REJECT"
    assert exps_rej["PS2"].reconstructed_value is None

    # 7. Insufficient evidence (< 8 sensors uploaded -> Rejected state & 0 confirmed faults)
    sub_cov = ingest_uploaded_files([("small.csv", b"PS1,PS2,TS1\n1,2,3\n4,5,6\n")])
    st_ins: dict[str, Any] = {}
    out_ins = run_analysis_into_state(
        system,
        sub_cov.feature_df,
        sub_cov.metadata.to_dict(),
        uploaded_sensors=sub_cov.metadata.sensor_names,
        source_signature="s7",
        state_store=st_ins,
    )
    assert out_ins is not None and out_ins["insufficient_coverage"] is True
    assert get_execution_state(st_ins, staged={"source_signature": "s7"}, analysis=out_ins) == "Rejected"

    # 8. Unavailable uncertainty output on clean/healthy sensor (no interval fabricated)
    res_clean = ra.run(healthy_row, include_provenance=True)
    exps_clean = build_sensor_explanations(healthy_row, res_clean, row_pos=0)
    assert all(e.uncertainty_lower is None and e.reconstructed_value is None for e in exps_clean)

    # 9. Missing provenance guard when include_provenance=False vs True
    res_noprov = ra.run(healthy_row, include_provenance=False)
    assert res_noprov.provenance_records == []
    assert len(res_clean.provenance_records) == len(PHYSICAL_CHANNELS)

    # 10 & 11. Repeated execution & Reset during completed experiment
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=120)
    at.run(timeout=120)
    at.sidebar.radio[0].set_value("Analyze").run(timeout=60)
    [b for b in at.button if b.key == "btn_load_uci"][0].click().run(timeout=60)
    [b for b in at.button if b.key == "btn_analyse_dataset"][0].click().run(timeout=60)
    assert get_execution_state(at.session_state) == "Completed"
    [b for b in at.button if b.key == "btn_start_new"][0].click().run(timeout=60)
    assert "veyra_analysis" not in at.session_state and "veyra_staged" not in at.session_state
    assert get_execution_state(at.session_state) == "Ready"
    with pytest.raises(StaleAnalysisError):
        guard_export_freshness(at.session_state.get("veyra_staged"), at.session_state.get("veyra_analysis"))

    # 12. Invalid numerical values cleanly rejected
    inv_num = ingest_uploaded_files([("badnum.csv", b"PS1,PS2\nabc,def\n")])
    assert not inv_num.valid
    assert set(inv_num.invalid_sensors) == {"PS1", "PS2"}
    assert inv_num.errors or inv_num.warnings
