"""P33 Full 14-channel E2E, coverage eligibility, adversarial fault, and scientific integrity tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dashboard.app import load_veyra_system
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product.explanations import (
    SensorEvidenceState,
    build_insufficient_coverage_assessment,
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
)
from veyra.product.ingestion import ingest_uploaded_files
from veyra.ra_egcr import SequentialRecoveryMonitor

RAW_EXTRACTED = Path(__file__).resolve().parents[1] / "data" / "raw" / "uci_hydraulic_447" / "extracted"


@pytest.mark.skipif(not (RAW_EXTRACTED / "PS1.txt").exists(), reason="UCI raw files not present")
def test_p33_full_14ch_uci_end_to_end_to_exports() -> None:
    sys_obj = load_veyra_system()
    files = [(f"{ch}.txt", (RAW_EXTRACTED / f"{ch}.txt").read_bytes()) for ch in PHYSICAL_CHANNELS]
    ing = ingest_uploaded_files(files, upload_id="uci_full_14ch")
    assert ing.valid
    assert ing.coverage_status == "COMPLETE"
    assert ing.n_non_finite_values == 0
    assert ing.feature_df.shape == (2205, 154)

    sub = ing.feature_df.iloc[:3].copy()
    ra_res = sys_obj["ra_egcr"].run(sub, include_provenance=True)
    jr_df = sys_obj["reasoner"].reason(
        sub,
        ra_res.detector_masks,
        ra_res.detector_probs,
        ra_res.reliability_scores,
        ra_res.regime_predictions,
        ra_res.diagnosis_predictions,
        ra_res.diagnosis_confidence,
        ra_res.diagnosis_abstain,
    )
    exps = build_sensor_explanations(sub, ra_res, row_pos=0, uploaded_sensors=ing.metadata.sensor_names)
    assert len(exps) == 14
    assert len(jr_df) == 3

    csv_text = explanations_to_csv(exps)
    json_list = json.loads(explanations_to_json(exps))
    assert len(json_list) == 14
    assert "PS1" in csv_text and "VS1" in csv_text


@pytest.mark.skipif(not (RAW_EXTRACTED / "PS1.txt").exists(), reason="UCI raw files not present")
@pytest.mark.parametrize("k_channels", [1, 4, 7, 8, 10, 13])
def test_p33_coverage_eligibility_thresholds(k_channels: int) -> None:
    sys_obj = load_veyra_system()
    chs = list(PHYSICAL_CHANNELS[:k_channels])
    files = [(f"{ch}.txt", (RAW_EXTRACTED / f"{ch}.txt").read_bytes()) for ch in chs]
    ing = ingest_uploaded_files(files)
    assert ing.valid
    assert ing.n_non_finite_values == 0

    if k_channels < 8:
        assert ing.coverage_status == "INSUFFICIENT_COVERAGE"
        exps, summary = build_insufficient_coverage_assessment(
            ing.feature_df.iloc[:1], uploaded_sensors=ing.metadata.sensor_names
        )
        assert summary["system_reconstruction_eligible"] is False
        assert summary["sensor_faults_confirmed"] == 0
        assert sum(1 for e in exps if e.evidence_state == str(SensorEvidenceState.MISSING_FROM_UPLOAD)) == 14 - k_channels
    else:
        assert ing.coverage_status == "PARTIAL"
        ra_res = sys_obj["ra_egcr"].run(ing.feature_df.iloc[:1], include_provenance=True)
        exps = build_sensor_explanations(
            ing.feature_df.iloc[:1], ra_res, row_pos=0, uploaded_sensors=ing.metadata.sensor_names
        )
        missing_from_up = [e for e in exps if e.evidence_state == str(SensorEvidenceState.MISSING_FROM_UPLOAD)]
        assert len(missing_from_up) == 14 - k_channels
        assert all(e.reliability_estimate is None for e in missing_from_up)


def test_p33_healthy_and_synthetic_fault_separation_and_lifecycle() -> None:
    sys_obj = load_veyra_system()
    test_df = sys_obj["test_df"]

    healthy = test_df[test_df["fault_type"] == "healthy"].iloc[:20].copy()
    h_res = sys_obj["ra_egcr"].run(healthy, include_provenance=False)
    h_masks = h_res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy()
    fpr = float(h_masks.mean())
    assert fpr < 0.05, f"Healthy false positive rate too high: {fpr:.3f}"

    # Verify simulated faults on held-out test set are detected without mutating original labels
    faulty = test_df[test_df["fault_type"] != "healthy"].iloc[:30].copy()
    f_res = sys_obj["ra_egcr"].run(faulty, include_provenance=True)
    y_true = faulty[[f"fault_mask_{c}" for c in PHYSICAL_CHANNELS]].to_numpy().ravel()
    y_pred = f_res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy().ravel()
    recall = float(y_pred[y_true == 1].mean()) if (y_true == 1).any() else 1.0
    assert recall > 0.70, f"Synthetic fault recall unexpectedly low: {recall:.3f}"

    # Recovery lifecycle check on recovery_episodes.csv
    ep_df = sys_obj["episodes_df"]
    ep0 = ep_df[ep_df["episode_id"] == ep_df["episode_id"].iloc[0]].sort_values("episode_step")
    seq_res, seq_trace = sys_obj["ra_egcr"].run_sequence(ep0, monitor=SequentialRecoveryMonitor())
    assert len(seq_trace) > 0
    assert "sensor_state" in seq_trace.columns
    assert seq_res.gated_reconstructed_means.shape[0] == len(ep0)


def test_p33_no_silent_zero_imputation_on_missing_csv_channel() -> None:
    df = pd.DataFrame(
        {
            "timestamp": [0.0, 0.1, 0.2],
            "PS1": [150.0, np.nan, 152.0],
            "PS2": [120.0, 121.0, 122.0],
        }
    )
    ing = ingest_uploaded_files([("partial_nan.csv", df.to_csv(index=False).encode("utf-8"))])
    assert ing.valid
    assert ing.n_non_finite_values == 1
    assert np.isnan(ing.feature_df["PS3_mean"].iloc[0])
