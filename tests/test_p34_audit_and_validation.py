"""P34 Scientific Audit, Full-Dataset Scan, Modality Eligibility & Leakage Regression Tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import compute_cycle_features_for_channel
from veyra.product import (
    BinaryFormatSpec,
    ScanStatus,
    assess_coverage_eligibility,
    build_dataset_analysis_summary,
    build_insufficient_coverage_assessment,
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
    ingest_uploaded_files,
)
from veyra.product.ingestion.uci_adapter import summarize_uci_matrix_to_features

ROOT = Path(__file__).resolve().parents[1]
RAW_EXTRACTED = ROOT / "data" / "raw" / "uci_hydraulic_447" / "extracted"


def test_p34_exhaustive_16384_coverage_eligibility_masks() -> None:
    total_eligible = 0
    for mask_int in range(1 << len(PHYSICAL_CHANNELS)):
        present = [PHYSICAL_CHANNELS[b] for b in range(len(PHYSICAL_CHANNELS)) if (mask_int >> b) & 1]
        el = assess_coverage_eligibility(present)
        if el.n_present_sensors < 8 or el.n_present_modalities < 3:
            assert not el.eligible
            assert el.coverage_status == "INSUFFICIENT_COVERAGE"
        else:
            assert el.eligible
            total_eligible += 1
    assert total_eligible == 6419

    # Specific modality-gate regressions: 8 or 10 sensors in only 2 modalities must be INSUFFICIENT_COVERAGE
    el_8_2m = assess_coverage_eligibility(["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "TS1", "TS2"])
    assert not el_8_2m.eligible
    assert el_8_2m.coverage_status == "INSUFFICIENT_COVERAGE"

    el_10_2m = assess_coverage_eligibility(["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "TS1", "TS2", "TS3", "TS4"])
    assert not el_10_2m.eligible
    assert el_10_2m.coverage_status == "INSUFFICIENT_COVERAGE"

    el_8_3m = assess_coverage_eligibility(["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "TS1"])
    assert el_8_3m.eligible
    assert el_8_3m.coverage_status == "PARTIAL"


def test_p34_uci_summary_parity_with_nan_and_constant_signals() -> None:
    mat = np.array(
        [
            [0.0, 0.0, 0.0, 0.0, 0.0],
            [10.0, 10.0, 10.0, 10.0, 10.0],
            [1.0, np.nan, 3.0, 4.0, 5.0],
        ],
        dtype=np.float64,
    )
    app_df = summarize_uci_matrix_to_features("PS1", mat)
    ref_df = compute_cycle_features_for_channel(mat, "PS1")
    assert np.allclose(app_df.to_numpy(), ref_df.to_numpy(), equal_nan=True)


def test_p34_adversarial_uploads_and_duplicate_mapping_rejection() -> None:
    # Duplicate CSV user mapping must be rejected
    csv_bytes = b"a,b,c\n1.0,2.0,3.0\n4.0,5.0,6.0\n"
    res_dup = ingest_uploaded_files(
        [("dup.csv", csv_bytes)],
        column_mapping={"a": "PS1", "b": "PS1", "c": "PS2"},
    )
    assert not res_dup.valid
    assert any("Duplicate sensor mapping" in e for e in res_dup.errors)

    # Empty & malformed files
    res_empty = ingest_uploaded_files([("empty.csv", b"")])
    assert not res_empty.valid
    assert res_empty.scan_status == str(ScanStatus.FAILED)

    res_bad_bin = ingest_uploaded_files([("raw.32", b"\x00\x01\x02\x03" * 14)])
    assert not res_bad_bin.valid
    assert any("BinaryFormatSpec" in e for e in res_bad_bin.errors)

    # Valid binary .32 with explicit BinaryFormatSpec
    arr = np.ones((5, 14), dtype="<f4")
    res_good_bin = ingest_uploaded_files(
        [("raw.32", arr.tobytes())],
        binary_spec=BinaryFormatSpec(n_channels=14, dtype="<f4", channel_names=list(PHYSICAL_CHANNELS)),
    )
    assert res_good_bin.valid
    assert res_good_bin.coverage_status == "COMPLETE"
    assert res_good_bin.total_raw_samples == 70


def test_p34_leakage_audit_zero_group_or_parent_overlap() -> None:
    manifest = pd.read_csv(ROOT / "data" / "splits" / "uci_hydraulic_split_manifest.csv")
    pri = manifest[manifest["assignment_id"] == "primary"]
    tr_g = set(pri[pri["split"] == "train"]["group_id"])
    va_g = set(pri[pri["split"] == "val"]["group_id"])
    te_g = set(pri[pri["split"] == "test"]["group_id"])
    assert not (tr_g & va_g)
    assert not (tr_g & te_g)
    assert not (va_g & te_g)

    bench = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    tr_p = set(bench[bench["split"] == "train"]["parent_cycle_index"])
    va_p = set(bench[bench["split"] == "val"]["parent_cycle_index"])
    te_p = set(bench[bench["split"] == "test"]["parent_cycle_index"])
    assert not (tr_p & va_p)
    assert not (tr_p & te_p)
    assert not (va_p & te_p)


@pytest.mark.skipif(not (RAW_EXTRACTED / "PS1.txt").exists(), reason="UCI raw files not present")
def test_p34_full_14ch_scan_report_and_export_roundtrip() -> None:
    from dashboard.app import load_veyra_system

    files = [(f"{ch}.txt", (RAW_EXTRACTED / f"{ch}.txt").read_bytes()) for ch in PHYSICAL_CHANNELS]
    ing = ingest_uploaded_files(files, upload_id="p34_full_test")
    assert ing.valid
    assert ing.scan_report is not None
    assert ing.total_raw_samples == 95_917_500
    assert ing.n_non_finite_values == 0
    assert int((ing.feature_df["PS4_std"] == 0.0).sum()) == 1238

    sys_obj = load_veyra_system()
    sub = ing.feature_df.iloc[:10].copy()
    res = sys_obj["ra_egcr"].run(sub, include_provenance=True)
    jr_df = sys_obj["reasoner"].reason(
        sub,
        res.detector_masks,
        res.detector_probs,
        res.reliability_scores,
        res.regime_predictions,
        res.diagnosis_predictions,
        res.diagnosis_confidence,
        res.diagnosis_abstain,
    )
    ds = build_dataset_analysis_summary(sub, res, jr_df, uploaded_sensors=list(PHYSICAL_CHANNELS))
    assert ds["n_cycles_available"] == 10
    assert ds["n_cycles_analysed"] == 10

    exps = build_sensor_explanations(sub, res, row_pos=0, uploaded_sensors=list(PHYSICAL_CHANNELS))
    parsed_json = json.loads(explanations_to_json(exps))
    assert len(parsed_json) == 14
    csv_str = explanations_to_csv(exps)
    assert "PRESENT_AND_HEALTHY" in csv_str or "PRESENT_AND_" in csv_str

    # Verify insufficient coverage summary includes modality counts
    _, cov_summ = build_insufficient_coverage_assessment(sub, uploaded_sensors=["PS1", "PS2", "TS1"])
    assert cov_summ["n_present_modalities"] == 2
    assert cov_summ["system_reconstruction_eligible"] is False
