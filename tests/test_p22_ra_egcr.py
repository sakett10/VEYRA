"""P22 RA-EGCR mathematical property, gating, reliability, recovery, and leakage tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import EXCLUDED_VIRTUAL_CHANNELS, PHYSICAL_CHANNELS
from veyra.ra_egcr import (
    SENSOR_MODALITY,
    DynamicReliabilityEstimator,
    EvidenceGate,
    GateDecision,
    OperatingRegimeEstimator,
    RAEGCRPipeline,
    RegimeAwareConformalEstimator,
    SequentialRecoveryMonitor,
    cross_modal_feature_cols,
)
from veyra.reliability.recovery import SensorState

ROOT = Path(__file__).resolve().parents[1]


def test_cross_modal_feature_cols_strict_separation() -> None:
    for ch in PHYSICAL_CHANNELS:
        cols = cross_modal_feature_cols(ch)
        target_mod = SENSOR_MODALITY[ch]
        for col in cols:
            src_ch = col.split("_")[0]
            assert SENSOR_MODALITY[src_ch] != target_mod
            assert src_ch not in EXCLUDED_VIRTUAL_CHANNELS


def test_regime_estimator_no_profile_leakage() -> None:
    est = OperatingRegimeEstimator()
    forbidden = {"cooler", "valve", "pump", "accumulator", "stable", *EXCLUDED_VIRTUAL_CHANNELS}
    for col in est.feature_cols_:
        assert col not in forbidden
        assert col.split("_")[0] in PHYSICAL_CHANNELS


def test_finite_sample_quantile_and_sparse_cell_detection() -> None:
    assert RegimeAwareConformalEstimator.min_cell_samples(0.10) == 9
    scores_sparse = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7])
    q_sp, is_sparse = RegimeAwareConformalEstimator._finite_sample_quantile(scores_sparse, 0.10)
    assert is_sparse is True
    assert q_sp == pytest.approx(0.7)

    scores_ok = np.arange(1, 21, dtype=np.float64)
    q_ok, is_sparse_ok = RegimeAwareConformalEstimator._finite_sample_quantile(scores_ok, 0.10)
    assert is_sparse_ok is False
    # ceil(21 * 0.9) = ceil(18.9) = 19 -> 19th order statistic = 19.0
    assert q_ok == pytest.approx(19.0)


def test_exchangeable_conformal_empirical_coverage() -> None:
    rng = np.random.default_rng(42)
    n_cal, n_test, n_trials = 50, 200, 200
    covs = []
    for _ in range(n_trials):
        cal_scores = np.abs(rng.standard_normal(n_cal))
        test_scores = np.abs(rng.standard_normal(n_test))
        q, is_sparse = RegimeAwareConformalEstimator._finite_sample_quantile(cal_scores, alpha=0.10)
        assert not is_sparse
        covs.append(float((test_scores <= q).mean()))
    mean_cov = float(np.mean(covs))
    assert 0.89 <= mean_cov <= 0.93


def test_evidence_gate_accept_degraded_reject() -> None:
    gate = EvidenceGate(
        min_healthy_sensors=8,
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        pathway_agree_thresh=2.0,
    )
    out = gate.evaluate(
        target_ch="PS1",
        y_primary=np.array([150.0, 150.0, 150.0, 150.0, 999.0]),
        y_cross_modal=np.array([150.1, 150.1, 170.0, 150.1, 150.0]),
        interval_width=np.array([2.0, 5.5, 2.0, 8.0, 2.0]),
        channel_scale=10.0,
        train_bounds=(120.0, 180.0),
        n_healthy_neighbors=np.array([12, 12, 12, 12, 12]),
        n_healthy_same_modality=np.array([4, 4, 4, 4, 4]),
        n_healthy_cross_modal=np.array([8, 8, 8, 8, 8]),
        sparse_fallback=np.array([False, False, False, False, False]),
        regime_uncertain=np.array([False, False, False, False, False]),
    )
    assert list(out["decision"]) == [
        str(GateDecision.ACCEPT),
        str(GateDecision.DEGRADED),  # width ratio 0.55 in (0.45, 0.65]
        str(GateDecision.DEGRADED),  # pathway discrepancy > 2.0
        str(GateDecision.REJECT),  # width ratio 0.80 > 0.65
        str(GateDecision.REJECT),  # physical plausibility violated (999.0)
    ]


def test_dynamic_reliability_bounds() -> None:
    rel_est = DynamicReliabilityEstimator()
    obs_rel = rel_est.score_observed(
        fault_prob=np.array([0.05, 0.90, 0.05]),
        obs_finite=np.array([True, True, False]),
        regime_entropy=np.array([0.0, 0.0, 0.0]),
    )
    assert obs_rel[0] == pytest.approx(0.95)
    assert obs_rel[1] == pytest.approx(0.10)
    assert obs_rel[2] == pytest.approx(0.0)

    rec_rel = rel_est.score_reconstructed(
        target_ch="PS1",
        gate_decisions=np.array(
            [str(GateDecision.ACCEPT), str(GateDecision.DEGRADED), str(GateDecision.REJECT)]
        ),
        norm_width=np.array([0.2, 0.5, 0.8]),
        n_healthy_same_modality=np.array([5, 0, 0]),
        regime_entropy=np.array([0.0, 0.0, 0.0]),
    )
    assert 0.05 <= rec_rel[0] <= 0.50
    assert 0.05 <= rec_rel[1] <= 0.25
    assert rec_rel[2] == pytest.approx(0.0)


def test_sequential_recovery_state_machine_properties() -> None:
    mon = SequentialRecoveryMonitor(required_clean_cycles=3, ewma_thresh=0.85)
    # Missing forces MISSING & streak=0
    st, streak, ewma, att = mon.step(
        SensorState.RECOVERING, 2, 0.2, 0, 0.05, True, np.nan, 100.0, 1.0, False
    )
    assert st == SensorState.MISSING and streak == 0 and att == 1

    # Gate rejected forces QUARANTINED & streak=0
    st, streak, ewma, att = mon.step(
        SensorState.RECOVERING, 2, 0.2, 0, 0.05, False, 100.0, 100.0, 1.0, True
    )
    assert st == SensorState.QUARANTINED and streak == 0 and att == 1

    # Persistent residual bias exceeding ewma_thresh blocks recovery even if < hw
    st, streak, ewma = SensorState.QUARANTINED, 0, 1.0
    att = 0
    for _ in range(5):
        st, streak, ewma, att = mon.step(
            st, streak, ewma, att, 0.05, False, 100.9, 100.0, 1.0, False
        )
    assert st != SensorState.HEALTHY

    # Clean sequence with attempts=0 completes in exactly 3 cycles
    st, streak, ewma, att = SensorState.QUARANTINED, 0, 0.0, 0
    for expected in (SensorState.RECOVERING, SensorState.RECOVERING, SensorState.HEALTHY):
        st, streak, ewma, att = mon.step(
            st, streak, ewma, att, 0.05, False, 100.1, 100.0, 1.0, False
        )
        assert st == expected


def test_ra_egcr_pipeline_end_to_end_smoke() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_sub = df[df["split"] == "train"].head(220).copy()
    val_sub = df[df["split"] == "val"].head(120).copy()
    test_sub = df[df["split"] == "test"].head(20).copy()

    pipe = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        cv_splits=2,
    ).fit(train_sub, val_sub, clean_df, calibrate_thresholds=False)

    res = pipe.run(test_sub, include_provenance=True)
    assert int(res.fused_means.isna().sum().sum()) == 0
    assert len(res.provenance_records) == len(test_sub) * len(PHYSICAL_CHANNELS)
    assert "regime_id" in res.regime_predictions.columns

    seq_res, trace_df = pipe.run_sequence(test_sub.head(5))
    assert len(trace_df) == 5 * len(PHYSICAL_CHANNELS)
    assert len(seq_res.provenance_records) == 5 * len(PHYSICAL_CHANNELS)


def test_predict_intervals_regime_classes_alignment() -> None:
    est = RegimeAwareConformalEstimator(alpha=0.10)
    est.channel_scales_ = {"PS1": 10.0}
    est.known_regimes_ = (3, 100)  # subset of 3 estimator classes
    est.sensor_quantiles_ = {"PS1": 2.0}
    est.regime_quantiles_ = {(3, "PS1"): 1.5, (20, "PS1"): 4.0, (100, "PS1"): 1.0}
    est.sparse_cells_ = {(3, "PS1"): False, (20, "PS1"): False, (100, "PS1"): False}

    y_pred = np.array([150.0])
    feat_df = pd.DataFrame({"dummy": [0.0]})
    probs = np.array([[0.05, 0.50, 0.45]])  # classes=[3, 20, 100] -> plausible={20, 100}

    with pytest.raises(ValueError, match="regime_classes"):
        est.predict_intervals(
            y_pred,
            "PS1",
            feat_df,
            regime_id=np.array([20]),
            regime_probs=probs,
            regime_uncertain=np.array([True]),
        )

    iv = est.predict_intervals(
        y_pred,
        "PS1",
        feat_df,
        regime_id=np.array([20]),
        regime_probs=probs,
        regime_uncertain=np.array([True]),
        regime_classes=[3, 20, 100],
    )
    assert iv["q_eff"][0] == pytest.approx(4.0)


def test_provenance_no_silent_observed_for_missing_unflagged() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_sub = df[df["split"] == "train"].head(220).copy()
    val_sub = df[df["split"] == "val"].head(120).copy()
    test_sub = df[df["split"] == "test"].head(2).copy()

    pipe = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        use_consistency_detector=False,
        cv_splits=2,
    ).fit(train_sub, val_sub, clean_df, calibrate_thresholds=False)

    # Inject an unflagged NaN (fault_mask_PS1 stays 0 and missingness features are 0)
    test_sub.loc[test_sub.index[0], "PS1_mean"] = np.nan
    res = pipe.run(test_sub, include_provenance=True)
    ps1_rec = [r for r in res.provenance_records if r["sensor"] == "PS1"][0]
    if res.detector_masks.loc[test_sub.index[0], "PS1"] == 0:
        assert ps1_rec["measurement_status"] == "MISSING_FALLBACK"
        assert ps1_rec["validation_status"] == "INSUFFICIENT_EVIDENCE"
        assert ps1_rec["is_inferred"] is True
        assert ps1_rec["reconstruction_method"] == "train_median_fallback"
