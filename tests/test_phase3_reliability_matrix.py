"""Phase 3 Reliability & Failure Engineering: Explicit 20-Scenario Test Matrix."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard.state import (
    StaleAnalysisError,
    guard_export_freshness,
    invalidate_stale_analysis,
    is_analysis_current,
    load_veyra_system,
    run_analysis_into_state,
)
from veyra.product import BinaryFormatSpec, build_sensor_explanations, ingest_uploaded_files

ROOT = Path(__file__).resolve().parents[1]


def _valid_9ch_csv_bytes() -> bytes:
    df = pd.DataFrame(
        {
            "timestamp": [0.0, 1.0, 2.0, 3.0],
            "PS1": [150.0, 151.0, 152.0, 153.0],
            "PS2": [120.0, 121.0, 120.5, 121.5],
            "PS3": [2.0, 2.1, 2.0, 2.2],
            "PS4": [0.0, 0.0, 0.0, 0.0],
            "PS5": [9.5, 9.6, 9.5, 9.7],
            "EPS1": [2400.0, 2410.0, 2405.0, 2415.0],
            "FS1": [6.5, 6.6, 6.5, 6.7],
            "TS1": [36.0, 36.1, 36.2, 36.3],
            "TS2": [41.0, 41.1, 41.2, 41.3],
        }
    )
    return df.to_csv(index=False).encode("utf-8")


def test_phase3_scenarios_01_to_10_ingestion_failures_and_guards() -> None:
    """Verify Scenarios 1–10 fail cleanly with explicit diagnostics and never crash."""
    # 1. Missing file (empty file list)
    r1 = ingest_uploaded_files([])
    assert not r1.valid and r1.errors

    # 2. Empty file
    r2 = ingest_uploaded_files([("empty.csv", b"")])
    assert not r2.valid and r2.errors

    # 3. Malformed CSV (broken quotes / invalid UTF-8)
    r3 = ingest_uploaded_files([("broken.csv", b"\xff\xfe\x00\x80\x81")])
    assert not r3.valid and r3.errors

    # 4. Incorrect column names (unmappable)
    r4 = ingest_uploaded_files([("wrong_cols.csv", b"alpha,beta\n1.0,2.0\n3.0,4.0\n")])
    assert not r4.valid and any("No physical sensor" in e for e in r4.errors)

    # 5. Duplicate columns / mapping collision onto existing canonical column
    df_cols = pd.DataFrame(
        {
            "PS1": [150.0, 151.0],
            "PS2": [120.0, 121.0],
            "extra_alias": [41.0, 42.0],
            "TS2": [60.0, 61.0],
        }
    )
    r5 = ingest_uploaded_files(
        [("dup_collision.csv", df_cols.to_csv(index=False).encode("utf-8"))],
        column_mapping={"extra_alias": "TS2"},
    )
    assert not r5.valid and any("collision" in e.lower() for e in r5.errors)

    # 6. Missing sensors (9/14 valid -> PARTIAL, missing list tracked cleanly)
    r6 = ingest_uploaded_files([("partial9.csv", _valid_9ch_csv_bytes())])
    assert r6.valid and r6.coverage_status == "PARTIAL"
    assert len(r6.missing_sensors) == 5

    # 7. Unsupported file format & schemaless binary .32
    r7a = ingest_uploaded_files([("bad.xyz", b"\x00\x01\x02\x03")])
    r7b = ingest_uploaded_files([("raw.32", b"\xff\xfe\x00\x80" * 4)])
    assert not r7a.valid and not r7b.valid

    # 8. Invalid numerical values
    r8 = ingest_uploaded_files(
        [("strings.csv", b"PS1,PS2,PS3\nabc,def,ghi\nfoo,bar,baz\n")]
    )
    assert not r8.valid and r8.invalid_sensors

    # 9. NaN and infinity values (detected without crash)
    r9 = ingest_uploaded_files(
        [("nan_inf.csv", b"PS1,PS2,PS3,EPS1,FS1,TS1,TS2,TS3\n1,2,3,4,5,6,7,inf\n1,NaN,3,4,5,6,7,8\n")]
    )
    assert r9.valid and r9.n_non_finite_values >= 2

    # 10. Incorrect sensor mappings (duplicate targets + invalid channel target)
    r10 = ingest_uploaded_files(
        [("map_err.csv", b"c1,c2\n1,2\n3,4\n")],
        column_mapping={"c1": "PS1", "c2": "PS1"},
    )
    r10_bad_tgt = ingest_uploaded_files(
        [("map_err2.csv", b"c1,c2\n1,2\n3,4\n")],
        column_mapping={"c1": "INVALID_SENSOR_XYZ"},
    )
    assert not r10.valid and not r10_bad_tgt.valid


def test_phase3_scenarios_11_to_20_pipeline_abstention_state_and_recovery() -> None:
    """Verify Scenarios 11–20: coverage abstention, REJECT, failures, refresh, limits & config."""
    system = load_veyra_system()
    ra = system["ra_egcr"]

    # 11. Insufficient observation coverage (<8 sensors and >=8 same-2-modality check)
    # 6 pressure + 2 flow = 8 sensors across ONLY 2 modalities -> must abstain!
    low_mod = ingest_uploaded_files(
        [
            (
                "only_2_modalities.csv",
                pd.DataFrame(
                    {ch: [1.0, 2.0] for ch in ("PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "FS1", "FS2")}
                )
                .to_csv(index=False)
                .encode("utf-8"),
            )
        ]
    )
    assert low_mod.valid and low_mod.coverage_status == "INSUFFICIENT_COVERAGE"
    state11: dict[str, Any] = {}
    out11 = run_analysis_into_state(
        system,
        low_mod.feature_df,
        low_mod.metadata.to_dict(),
        uploaded_sensors=low_mod.metadata.sensor_names,
        source_signature="sig11",
        state_store=state11,
    )
    assert out11 is not None and out11["insufficient_coverage"] is True
    assert out11["coverage_summary"]["sensor_faults_confirmed"] == 0

    # 12 & 14. Pipeline exception and Interrupted processing preserve staged dataset
    row = system["test_df"][system["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()
    staged = {"source_signature": "sig12", "dataset_name": "test_row", "raw_df": row}
    for exc_cls, expected_status in ((RuntimeError, "FAILED"), (KeyboardInterrupt, "CANCELLED")):
        st_err: dict[str, Any] = {"veyra_staged": staged}

        class _Boom:
            def __init__(self, err_t: type[BaseException] = exc_cls) -> None:
                self._err_t = err_t

            def run(self, *_a: Any, **_k: Any) -> Any:
                raise self._err_t("Controlled fault")

        bad_sys = dict(system)
        bad_sys["ra_egcr"] = _Boom()
        res_err = run_analysis_into_state(
            bad_sys, row, {"dataset_or_upload_id": "test"}, source_signature="sig12", state_store=st_err
        )
        assert res_err is None
        assert st_err["veyra_staged"] is staged
        assert st_err["veyra_analysis_error"]["status"] == expected_status

    # 13. Reconstruction rejection (EvidenceGate REJECT when insufficient healthy peers remain)
    from dashboard.views.recovery_studio import apply_controlled_demo_fault

    outage_row = row.copy()
    for ch in ("PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1", "FS2"):
        outage_row, _ = apply_controlled_demo_fault(
            outage_row, ch, "Missing", 2.5, float(system["scales"][ch]), raw_waveform=np.full(10, np.nan)
        )
    rej_res = ra.run(outage_row, include_provenance=True)
    exps_rej = {e.sensor_identity: e for e in build_sensor_explanations(outage_row, rej_res, row_pos=0)}
    assert rej_res.gate_decisions["PS2"].iloc[0] == "REJECT"
    assert np.isnan(float(rej_res.gated_reconstructed_means["PS2"].iloc[0]))
    assert exps_rej["PS2"].reconstruction_available is False
    assert exps_rej["PS2"].reconstructed_value is None

    # 15 & 16. Repeated analysis cache hit + Stale analysis invalidation & export block
    st_rep: dict[str, Any] = {"veyra_staged": staged}
    a1 = run_analysis_into_state(system, row, {"dataset_or_upload_id": "x"}, source_signature="sigA", state_store=st_rep)
    a2 = run_analysis_into_state(system, row, {"dataset_or_upload_id": "x"}, source_signature="sigA", state_store=st_rep)
    assert a1 is not None and a2 is not None and a2["cache_hit"] is True and a2["analysis_id"] == a1["analysis_id"]

    staged["source_signature"] = "sigB"
    assert not is_analysis_current(staged, st_rep["veyra_analysis"])
    with pytest.raises(StaleAnalysisError):
        guard_export_freshness(staged, st_rep["veyra_analysis"])
    assert invalidate_stale_analysis(st_rep, "sigB") is True

    # 17. Cold browser refresh startup renders cleanly without orphan crashes
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=120)
    at.run(timeout=120)
    assert not at.exception and not at.error

    # 18. Missing optional dependency (.xlsx / .h5)
    if importlib.util.find_spec("openpyxl") is None:
        rx = ingest_uploaded_files([("sheet.xlsx", b"PK\x03\x04dummy")])
        assert not rx.valid and any("openpyxl" in e for e in rx.errors)
    if importlib.util.find_spec("h5py") is None:
        rh = ingest_uploaded_files([("data.h5", b"\x89HDF\r\n\x1a\n")])
        assert not rh.valid and any("h5py" in e for e in rh.errors)

    # 19. Large input file exceeding size threshold
    r19 = ingest_uploaded_files([("huge.csv", b"PS1\n" + b"1.0\n" * 100)], max_file_size_bytes=50)
    assert not r19.valid and any("exceeds maximum" in e for e in r19.errors)

    # 20. Invalid configurations (invalid policy, negative hz, invalid BinaryFormatSpec)
    r20_pol = ingest_uploaded_files([("ok.csv", _valid_9ch_csv_bytes())], missing_policy="bogus_mode")  # type: ignore[arg-type]
    r20_hz = ingest_uploaded_files([("ok.csv", _valid_9ch_csv_bytes())], expected_hz=-5.0)
    r20_bin = ingest_uploaded_files(
        [("bad.32", b"\x00\x01\x02\x03")], binary_spec=BinaryFormatSpec(n_channels=0, dtype="<f4")
    )
    assert not r20_pol.valid and not r20_hz.valid and not r20_bin.valid
