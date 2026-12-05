"""P32 Complete Engineering Recovery test suite: PS5 bug fix, 7-state evidence model, and UCI audit."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product.explanations import (
    SensorEvidenceState,
    build_insufficient_coverage_assessment,
)
from veyra.product.ingestion import ingest_uploaded_files

RAW_EXTRACTED = Path(__file__).resolve().parents[1] / "data" / "raw" / "uci_hydraulic_447" / "extracted"


@pytest.mark.skipif(not (RAW_EXTRACTED / "PS5.txt").exists(), reason="UCI raw PS5.txt not present")
def test_p32_ps5_only_upload_no_false_nonfinite_or_14_faults() -> None:
    raw = (RAW_EXTRACTED / "PS5.txt").read_bytes()
    res = ingest_uploaded_files([("PS5.txt", raw)])
    assert res.valid
    assert res.detected_formats == ["uci_txt"]
    assert res.n_non_finite_values == 0
    assert res.metadata is not None
    assert res.metadata.sensor_names == ["PS5"]
    assert len(res.missing_sensors) == 13
    assert res.coverage_status == "INSUFFICIENT_COVERAGE"

    exps, summary = build_insufficient_coverage_assessment(
        res.feature_df,
        uploaded_sensors=res.metadata.sensor_names,
        invalid_sensors=res.invalid_sensors,
    )
    assert summary["analysis_status"] == "INSUFFICIENT_SENSOR_COVERAGE"
    assert summary["n_uploaded"] == 1
    assert summary["n_missing"] == 13
    assert summary["sensor_faults_confirmed"] == 0
    assert summary["system_reconstruction_eligible"] is False
    by_ch = {e.sensor_identity: e for e in exps}
    assert by_ch["PS5"].evidence_state == str(SensorEvidenceState.INSUFFICIENT_EVIDENCE)
    assert by_ch["PS1"].evidence_state == str(SensorEvidenceState.MISSING_FROM_UPLOAD)
    assert by_ch["PS1"].reliability_estimate is None


@pytest.mark.skipif(not (RAW_EXTRACTED / "PS1.txt").exists(), reason="UCI raw files not present")
def test_p32_complete_14ch_uci_and_ps4_zero_variance_preserved() -> None:
    # Permute order (reverse) and include CE.txt virtual channel to verify exclusion
    files = [(f"{ch}.txt", (RAW_EXTRACTED / f"{ch}.txt").read_bytes()) for ch in reversed(PHYSICAL_CHANNELS)]
    files.append(("CE.txt", (RAW_EXTRACTED / "CE.txt").read_bytes()))

    res = ingest_uploaded_files(files)
    assert res.valid
    assert res.coverage_status == "COMPLETE"
    assert res.n_non_finite_values == 0
    assert len(res.missing_sensors) == 0
    assert "CE" in res.excluded_virtual_channels
    assert res.feature_df.shape == (2205, 154)
    # PS4 has legitimate zero-variance cycles where std == 0.0 and must remain finite
    assert res.feature_df["PS4_std"].notna().all()
    assert int((res.feature_df["PS4_std"] == 0.0).sum()) == 1238


def test_p32_duplicate_uci_channel_and_invalid_sensor_state() -> None:
    sample = "\n".join("\t".join(["10.0"] * 10) for _ in range(3)).encode("utf-8")
    res_dup = ingest_uploaded_files([("PS5.txt", sample), ("PS5.txt", sample)])
    assert not res_dup.valid
    assert any("Duplicate UCI channel" in e for e in res_dup.errors)

    df = pd.DataFrame(
        {
            "timestamp": [0.0, 0.1, 0.2],
            "PS1": ["bad", "bad", "bad"],
            "PS2": [120.0, 121.0, 122.0],
        }
    )
    res_inv = ingest_uploaded_files([("mixed.csv", df.to_csv(index=False).encode("utf-8"))])
    assert res_inv.valid
    assert "PS1" in res_inv.invalid_sensors
    assert "PS2" in res_inv.metadata.sensor_names
    exps, summary = build_insufficient_coverage_assessment(
        res_inv.feature_df,
        uploaded_sensors=res_inv.metadata.sensor_names,
        invalid_sensors=res_inv.invalid_sensors,
    )
    by_ch = {e.sensor_identity: e for e in exps}
    assert by_ch["PS1"].evidence_state == str(SensorEvidenceState.PRESENT_BUT_INVALID)
    assert by_ch["PS2"].evidence_state == str(SensorEvidenceState.INSUFFICIENT_EVIDENCE)
    assert by_ch["PS3"].evidence_state == str(SensorEvidenceState.MISSING_FROM_UPLOAD)
    assert summary["n_invalid"] == 1
