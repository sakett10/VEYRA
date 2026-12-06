"""P34.2-D Regression Tests: State Invalidation, Export Freshness Guard, Progress & Cache Reuse."""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.state import (
    StaleAnalysisError,
    compute_files_signature,
    guard_export_freshness,
    ingest_files_with_progress,
    invalidate_stale_analysis,
    is_analysis_current,
    load_veyra_system,
    run_analysis_into_state,
)
from veyra.product import ScanStatus

ROOT = Path(__file__).resolve().parents[1]


def _make_9ch_csv_with_unmapped_and_nan() -> bytes:
    """Create a 9-sensor (4-modality) CSV with 1 unmapped column and 1 NaN in PS1."""
    df = pd.DataFrame(
        {
            "timestamp": [0.0, 1.0, 2.0, 3.0, 4.0],
            "PS1": [150.0, np.nan, 154.0, 156.0, 158.0],
            "PS2": [120.0, 121.0, 122.0, 121.5, 120.5],
            "PS3": [2.0, 2.1, 2.0, 2.2, 2.1],
            "PS4": [0.0, 0.0, 0.0, 0.0, 0.0],
            "PS5": [9.5, 9.6, 9.5, 9.7, 9.6],
            "EPS1": [2400.0, 2410.0, 2405.0, 2415.0, 2420.0],
            "FS1": [6.5, 6.6, 6.5, 6.7, 6.6],
            "TS1": [36.0, 36.1, 36.2, 36.3, 36.4],
            "extra_temp_probe": [42.0, 42.2, 42.4, 42.6, 42.8],
        }
    )
    return df.to_csv(index=False).encode("utf-8")


def test_p34_2d_mapping_config_invalidation_export_guard_progress_and_cache() -> None:
    """Full Gate D lifecycle: upload -> analyse -> remap -> invalidate -> block export -> re-run -> cache."""
    system = load_veyra_system()
    csv_bytes = _make_9ch_csv_with_unmapped_and_nan()
    files = [("plant_run.csv", csv_bytes)]
    ing_cache: OrderedDict[str, Any] = OrderedDict()
    state: dict[str, Any] = {}

    # 1. Initial upload with progress_callback (real cache miss -> real pipeline stages)
    ingest_events_1: list[tuple[str, str, int, int]] = []
    sig_1 = compute_files_signature(
        files,
        mode="Single multi-sensor file",
        column_mapping=None,
        timestamp_col=None,
        expected_hz=None,
        missing_policy="preserve",
        binary_spec=None,
    )
    ing_1, hit_1 = ingest_files_with_progress(
        sig_1,
        files,
        upload_id="plant_run.csv",
        mode="Single multi-sensor file",
        column_mapping=None,
        timestamp_col=None,
        expected_hz=None,
        missing_policy="preserve",
        binary_spec=None,
        progress_callback=lambda stg, det, cur, tot: ingest_events_1.append(
            (str(stg), det, cur, tot)
        ),
        cache_store=ing_cache,
    )
    assert not hit_1
    assert ing_1.valid
    stages_seen = [e[0] for e in ingest_events_1]
    assert str(ScanStatus.READING_FILES) in stages_seen
    assert str(ScanStatus.PARSING) in stages_seen
    assert str(ScanStatus.PROFILING) in stages_seen
    assert str(ScanStatus.VALIDATING) in stages_seen
    assert "TS2" not in ing_1.metadata.sensor_names

    # Valid ingestion cache reuse on identical signature
    ing_1_again, hit_1_again = ingest_files_with_progress(
        sig_1,
        files,
        upload_id="plant_run.csv",
        mode="Single multi-sensor file",
        column_mapping=None,
        timestamp_col=None,
        expected_hz=None,
        missing_policy="preserve",
        binary_spec=None,
        cache_store=ing_cache,
    )
    assert hit_1_again is True
    assert ing_1_again is ing_1

    staged = {"source_signature": sig_1, "ing": ing_1, "dataset_name": "plant_run.csv"}
    state["veyra_staged"] = staged

    # Export before first analysis must be blocked
    with pytest.raises(StaleAnalysisError):
        guard_export_freshness(staged, state.get("veyra_analysis"))

    # 2. Run real analysis with progress callback
    ana_events_1: list[tuple[str, str, int, int]] = []
    out_1 = run_analysis_into_state(
        system,
        ing_1.feature_df,
        ing_1.metadata.to_dict(),
        uploaded_sensors=ing_1.metadata.sensor_names,
        invalid_sensors=ing_1.invalid_sensors,
        n_non_finite_values=ing_1.n_non_finite_values,
        source_signature=sig_1,
        progress_callback=lambda s, d, c, t: ana_events_1.append((s, d, c, t)),
        state_store=state,
    )
    assert out_1 is not None
    assert out_1["cache_hit"] is False
    assert [e[0] for e in ana_events_1] == [
        "ELIGIBILITY",
        "INFERENCE",
        "EXPLANATIONS",
        "REASONING",
        "SUMMARY",
    ]
    assert is_analysis_current(staged, state["veyra_analysis"]) is True
    guard_export_freshness(staged, state["veyra_analysis"])

    # Valid analysis cache reuse when re-invoked with unchanged signature
    ana_events_cached: list[tuple[str, str, int, int]] = []
    out_1_cached = run_analysis_into_state(
        system,
        ing_1.feature_df,
        ing_1.metadata.to_dict(),
        uploaded_sensors=ing_1.metadata.sensor_names,
        invalid_sensors=ing_1.invalid_sensors,
        n_non_finite_values=ing_1.n_non_finite_values,
        source_signature=sig_1,
        progress_callback=lambda s, d, c, t: ana_events_cached.append((s, d, c, t)),
        state_store=state,
    )
    assert out_1_cached is not None
    assert out_1_cached["cache_hit"] is True
    assert out_1_cached["analysis_id"] == out_1["analysis_id"]
    assert ana_events_cached == [("CACHED", "Reused valid cached analysis for current configuration", 5, 5)]

    # 3. Change Step 2 sensor mapping (map extra_temp_probe -> TS2) -> must invalidate stale analysis
    sig_2 = compute_files_signature(
        files,
        mode="Single multi-sensor file",
        column_mapping={"extra_temp_probe": "TS2"},
        timestamp_col=None,
        expected_hz=None,
        missing_policy="preserve",
        binary_spec=None,
    )
    assert sig_2 != sig_1
    staged["source_signature"] = sig_2

    # Even BEFORE invalidate_stale_analysis is called, guard_export_freshness MUST block stale export!
    assert is_analysis_current(staged, state["veyra_analysis"]) is False
    with pytest.raises(StaleAnalysisError):
        guard_export_freshness(staged, state["veyra_analysis"])

    was_invalidated = invalidate_stale_analysis(state, sig_2)
    assert was_invalidated is True
    assert "veyra_analysis" not in state
    assert "veyra_analysis_invalidated_reason" in state

    ing_2, hit_2 = ingest_files_with_progress(
        sig_2,
        files,
        upload_id="plant_run.csv",
        mode="Single multi-sensor file",
        column_mapping={"extra_temp_probe": "TS2"},
        timestamp_col=None,
        expected_hz=None,
        missing_policy="preserve",
        binary_spec=None,
        cache_store=ing_cache,
    )
    assert hit_2 is False
    assert "TS2" in ing_2.metadata.sensor_names
    staged["ing"] = ing_2

    # Re-run analysis -> new output corresponds to new sensor mapping (9 valid sensors including TS2)
    out_2 = run_analysis_into_state(
        system,
        ing_2.feature_df,
        ing_2.metadata.to_dict(),
        uploaded_sensors=ing_2.metadata.sensor_names,
        invalid_sensors=ing_2.invalid_sensors,
        n_non_finite_values=ing_2.n_non_finite_values,
        source_signature=sig_2,
        state_store=state,
    )
    assert out_2 is not None
    assert out_2["analysis_id"] != out_1["analysis_id"]
    assert "TS2" in out_2["uploaded_sensors"]
    assert out_2["dataset_summary"]["n_valid_sensors"] == 9
    assert is_analysis_current(staged, state["veyra_analysis"]) is True

    # 4. Change Step 2 analysis config (missing_policy='interpolate', expected_hz=1.0) -> invalidate & re-run
    sig_3 = compute_files_signature(
        files,
        mode="Single multi-sensor file",
        column_mapping={"extra_temp_probe": "TS2"},
        timestamp_col="timestamp",
        expected_hz=1.0,
        missing_policy="interpolate",
        binary_spec=None,
    )
    assert sig_3 != sig_2
    staged["source_signature"] = sig_3
    assert invalidate_stale_analysis(state, sig_3) is True
    with pytest.raises(StaleAnalysisError):
        guard_export_freshness(staged, state.get("veyra_analysis"))

    ing_3, _ = ingest_files_with_progress(
        sig_3,
        files,
        upload_id="plant_run.csv",
        mode="Single multi-sensor file",
        column_mapping={"extra_temp_probe": "TS2"},
        timestamp_col="timestamp",
        expected_hz=1.0,
        missing_policy="interpolate",
        binary_spec=None,
        cache_store=ing_cache,
    )
    # Interpolating PS1 [150, NaN, 154, 156, 158] fills 152 -> mean changes from 154.5 to 154.0!
    assert float(ing_3.feature_df["PS1_mean"].iloc[0]) == pytest.approx(154.0)
    assert float(ing_2.feature_df["PS1_mean"].iloc[0]) == pytest.approx(154.5)
    out_3 = run_analysis_into_state(
        system,
        ing_3.feature_df,
        ing_3.metadata.to_dict(),
        uploaded_sensors=ing_3.metadata.sensor_names,
        invalid_sensors=ing_3.invalid_sensors,
        n_non_finite_values=ing_3.n_non_finite_values,
        source_signature=sig_3,
        state_store=state,
    )
    assert out_3 is not None
    assert out_3["meta"]["processing_config"]["missing_policy"] == "interpolate"
    assert float(out_3["feature_df"]["PS1_mean"].iloc[0]) == pytest.approx(154.0)


def test_p34_2d_controlled_failure_and_cancellation_preserve_staged_dataset() -> None:
    """Controlled failure & cancellation clear partial analysis, block exports, and keep dataset usable."""
    system = load_veyra_system()
    test_row = system["test_df"].iloc[[0]].copy()
    staged = {"source_signature": "sig_fail_test", "dataset_name": "fail_case", "raw_df": test_row}

    class _FailingPipe:
        def run(self, *_args: Any, **_kwargs: Any) -> Any:
            raise RuntimeError("Simulated inference failure for Gate D")

    class _CancelledPipe:
        def run(self, *_args: Any, **_kwargs: Any) -> Any:
            raise KeyboardInterrupt("Simulated user cancellation")

    # Controlled RuntimeError
    state: dict[str, Any] = {"veyra_staged": staged}
    fail_events: list[str] = []
    bad_sys = dict(system)
    bad_sys["ra_egcr"] = _FailingPipe()
    res_fail = run_analysis_into_state(
        bad_sys,
        test_row,
        {"dataset_or_upload_id": "fail_case"},
        source_signature="sig_fail_test",
        progress_callback=lambda s, _d, _c, _t: fail_events.append(s),
        state_store=state,
    )
    assert res_fail is None
    assert "veyra_analysis" not in state
    assert state["veyra_staged"] is staged  # Dataset preserved usable!
    assert state["veyra_analysis_error"]["status"] == "FAILED"
    assert "Simulated inference failure" in state["veyra_analysis_error"]["message"]
    assert "FAILED" in fail_events
    with pytest.raises(StaleAnalysisError):
        guard_export_freshness(staged, state.get("veyra_analysis"))

    # Controlled Cancellation
    cancel_events: list[str] = []
    cancel_sys = dict(system)
    cancel_sys["ra_egcr"] = _CancelledPipe()
    res_cancel = run_analysis_into_state(
        cancel_sys,
        test_row,
        {"dataset_or_upload_id": "fail_case"},
        source_signature="sig_fail_test",
        progress_callback=lambda s, _d, _c, _t: cancel_events.append(s),
        state_store=state,
    )
    assert res_cancel is None
    assert state["veyra_staged"] is staged
    assert state["veyra_analysis_error"]["status"] == "CANCELLED"
    assert "CANCELLED" in cancel_events


def test_p34_2d_apptest_blocks_stale_exports_after_config_change() -> None:
    """Verify in Streamlit AppTest that changing staged config clears/blocks Evidence & Audit exports."""
    app_path = ROOT / "dashboard" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=120)
    at.run(timeout=120)

    # Navigate to Analyze -> Load UCI sample -> run analysis -> verify Evidence Audit renders cleanly
    at.sidebar.radio[0].set_value("Analyze").run(timeout=60)
    [b for b in at.button if b.key == "btn_load_uci"][0].click().run(timeout=60)
    [b for b in at.button if b.key == "btn_analyse_dataset"][0].click().run(timeout=60)
    assert "veyra_analysis" in at.session_state
    orig_sig = at.session_state["veyra_analysis"]["source_signature"]

    # Simulate Step 2 configuration change mutating staged signature while analysis still holds old_sig
    at.session_state["veyra_staged"]["source_signature"] = f"{orig_sig}_modified_cfg"
    at.sidebar.radio[1].set_value("Evidence Audit").run(timeout=60)
    assert not at.exception
    # Must show stale warning and block rendering of Evidence & Audit exports
    warn_texts = [w.value for w in at.warning]
    assert any("stale" in t.lower() or "exports are blocked" in t.lower() for t in warn_texts)

