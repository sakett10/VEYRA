"""P34.2-C Regression Tests: Terminology, Scale Verification, Serializers & KPI Separation."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from dashboard.app import load_veyra_system
from dashboard.state import load_p34_validation_artifacts
from veyra.product import (
    build_dataset_analysis_summary,
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
    ingest_uploaded_files,
    multi_cycle_summary_to_csv,
    multi_cycle_summary_to_json,
)

ROOT = Path(__file__).resolve().parents[1]


def test_p34_2c_serializers_and_provenance_use_accurate_score_terminology() -> None:
    """Ensure explanations, summaries, and provenance never claim uncalibrated fault probabilities."""
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    reasoner = sys_obj["reasoner"]
    sub = sys_obj["test_df"].iloc[:5].copy()

    res = ra.run(sub, include_provenance=True)
    for rec in res.provenance_records:
        assert "anomaly_score" in rec
        assert "detector_threshold" in rec
        assert "fault_prob" not in rec

    exps = build_sensor_explanations(sub, res, row_pos=0)
    exp_json = explanations_to_json(exps)
    exp_csv = explanations_to_csv(exps)
    assert "fault probability" not in exp_json.lower()
    assert "fault probability" not in exp_csv.lower()
    assert "detector score=" in exp_json.lower()

    jr_df = reasoner.reason(
        sub,
        res.detector_masks,
        res.detector_probs,
        res.reliability_scores,
        res.regime_predictions,
        res.diagnosis_predictions,
        res.diagnosis_confidence,
        res.diagnosis_abstain,
    )
    ds = build_dataset_analysis_summary(sub, res, jr_df)
    sum_json = multi_cycle_summary_to_json(ds)
    sum_csv = multi_cycle_summary_to_csv(ds)
    assert "mean_anomaly_score" in sum_json
    assert "cycles_flagged" in sum_json
    assert "alert_rate_pct" in sum_json
    assert "mean_fault_prob" not in sum_json
    assert "mean_fault_prob" not in sum_csv


def test_p34_2c_scale_verification_uci_alert_separation_and_file_inventory() -> None:
    """Verify 150.318 scale fix, separated observed UCI alert rates, and raw UCI file inventory."""
    arts = load_p34_validation_artifacts()
    assert "summary" in arts and "full_inf" in arts

    summ = arts["summary"]
    leak = summ["leakage_audit"]
    assert leak["leakage_checks_passed"] is True
    assert leak["channel_scales_train_only_max_diff"] < 1e-12

    fd = summ["test_df_fault_detection"]
    assert "non_faulty_channel_far" in fd
    assert "pure_healthy_cycle_alert_rate" in fd
    assert fd["non_faulty_channel_far"] == 0.00356
    assert fd["pure_healthy_cycle_alert_rate"] == 0.00103

    full_inf = arts["full_inf"]
    assert "clean_uci_far_overall" not in full_inf
    assert full_inf["observed_uci_alert_rate_heldout_test"] == 0.00103
    assert full_inf["observed_uci_alert_rate_all_2205_mixed_insample"] == 0.00042
    assert summ["all_seven_evidence_states_verified"] is True
    assert summ["runtime_memory"]["process_working_set_mb"] is not None

    # Verify raw file inventory dimensions on synthetic UCI channel & excluded virtual file
    raw_ps1 = b"100.0\t101.0\t102.0\t103.0\n104.0\t105.0\t106.0\t107.0\n"
    raw_ce = b"1.0\t2.0\t3.0\n4.0\t5.0\t6.0\n"
    ing = ingest_uploaded_files([("PS1.txt", raw_ps1), ("CE.txt", raw_ce)])
    inv = pd.DataFrame(ing.files_summary).set_index("filename")
    assert int(inv.loc["PS1.txt", "rows"]) == 2
    assert int(inv.loc["PS1.txt", "columns"]) == 4
    assert int(inv.loc["CE.txt", "rows"]) == 2
    assert int(inv.loc["CE.txt", "columns"]) == 3
    assert str(inv.loc["CE.txt", "status"]) == "EXCLUDED_NON_PHYSICAL"
