"""Comprehensive P20 regression tests covering DEF-001 through DEF-013."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES, compute_cycle_features_for_channel
from veyra.experimental.augmented_detector import AugmentedMissingnessDetector
from veyra.experimental.consistency_detector import ConsistencyAwareDetector
from veyra.experimental.hybrid_detector import HybridMissingnessDetector
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.models.detection import MLSensorFaultDetector
from veyra.models.reconstruction import (
    CrossSensorHGBReconstructor,
    CrossSensorRidgeReconstructor,
    evaluate_reconstruction,
)
from veyra.models.reliability_diagnosis import (
    ReliabilityConditionDiagnoser,
    build_reliability_diagnosis_features,
)
from veyra.reliability.heteroscedastic_uncertainty import HeteroscedasticConformalEstimator
from veyra.reliability.recovery import SensorRecoveryMonitor, SensorState
from veyra.reliability.uncertainty import (
    ConformalUncertaintyEstimator,
    evaluate_uncertainty_and_abstention,
)
from veyra.synthetic.fault_injection import inject_fault_into_cycle
from veyra.unified_pipeline import DecisionState, UnifiedVeyraPipeline


def _make_df(n_rows: int = 32, seed: int = 55) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data: dict[str, object] = {
        "parent_cycle_index": np.arange(n_rows, dtype=np.int64),
        "group_id": np.repeat(np.arange(4), n_rows // 4),
        "fault_type": ["healthy"] * n_rows,
        "cooler": np.where(np.arange(n_rows) % 2 == 0, 3, 100),
        "valve": np.where(np.arange(n_rows) % 2 == 0, 73, 100),
        "pump": np.where(np.arange(n_rows) % 2 == 0, 0, 2),
        "accumulator": np.where(np.arange(n_rows) % 2 == 0, 90, 130),
    }
    for ch in PHYSICAL_CHANNELS:
        for suf in CYCLE_FEATURE_SUFFIXES:
            data[f"{ch}_{suf}"] = rng.normal(0.0, 1.0, size=n_rows)
        for m in MISSINGNESS_FEATURE_NAMES:
            data[f"{ch}_{m}"] = np.zeros(n_rows, dtype=np.float64)
        data[f"{ch}_consistency_signed_z"] = rng.normal(0.0, 1.0, size=n_rows)
        data[f"{ch}_consistency_abs_z"] = np.abs(data[f"{ch}_consistency_signed_z"])
        data[f"fault_mask_{ch}"] = np.zeros(n_rows, dtype=np.int64)
    return pd.DataFrame(data)


def test_def001_recovery_degraded_requires_validation_and_respects_abstain() -> None:
    mon = SensorRecoveryMonitor(required_clean_cycles=3)
    st, streak = mon.step(SensorState.HEALTHY, 0, 0.40, False, 10.0, 10.0, 1.0)
    assert st == SensorState.DEGRADED

    # Disagreeing observation cannot jump DEGRADED -> HEALTHY
    st2, _ = mon.step(st, streak, 0.10, False, 999.0, 10.0, 1.0)
    assert st2 == SensorState.QUARANTINED

    # Abstain or infinite half-width blocks recovery
    st3, _ = mon.step(
        SensorState.QUARANTINED,
        0,
        0.05,
        False,
        10.0,
        10.0,
        1.0,
        conformal_half_width=0.5,
        abstain=True,
    )
    assert st3 == SensorState.QUARANTINED
    st4, _ = mon.step(
        SensorState.QUARANTINED, 0, 0.05, False, 10.0, 10.0, 1.0, conformal_half_width=float("inf")
    )
    assert st4 == SensorState.QUARANTINED


def test_def002_diagnosis_nan_reliability_and_column_alignment() -> None:
    df = _make_df(32)
    diag = ReliabilityConditionDiagnoser(
        random_state=20261201, abstain_prob_thresh=0.0, min_mean_reliability=0.70
    )
    with pytest.raises(RuntimeError, match="must be fit"):
        diag.predict_with_confidence(df)

    diag.fit(df)
    rel = pd.DataFrame(0.95, index=df.index, columns=list(PHYSICAL_CHANNELS))
    rel.iloc[0, 0] = np.nan
    _, _, abst = diag.predict_with_confidence(df, reliability_scores=rel)
    assert abst.iloc[0].all()
    assert not abst.iloc[1].any()

    # Supports <ch>_mean column names and reindexes properly
    fused_long = pd.DataFrame(
        {f"{ch}_mean": np.full(len(df), 3.14) for ch in PHYSICAL_CHANNELS},
        index=df.index[::-1],
    )
    x = build_reliability_diagnosis_features(df, fused_means=fused_long)
    assert np.allclose(x[:, 0], 3.14)


def test_def003_single_class_detectors_and_unfitted_guard() -> None:
    df = _make_df(16)  # all fault_mask_* == 0 (single-class!)
    for cls in (MLSensorFaultDetector, AugmentedMissingnessDetector, ConsistencyAwareDetector):
        det = cls(random_state=20261201)
        with pytest.raises(RuntimeError, match="must be fit"):
            det.predict_proba(df)
        det.fit(df)
        probs = det.predict_proba(df)
        assert probs.shape == (16, 14)
        assert np.all(probs.to_numpy() == 0.0)


def test_def005_def012_uncertainty_eval_and_preconditions() -> None:
    df = _make_df(32)
    clean_df = df.rename(columns={"parent_cycle_index": "cycle_index"}).copy()
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}
    rec = CrossSensorHGBReconstructor(random_state=20261201).fit(df)

    with pytest.raises(RuntimeError, match="fit_difficulty"):
        HeteroscedasticConformalEstimator(alpha=0.10).fit_calibration(rec, df, clean_df, scales)

    # Empty faulty evaluation returns NaNs instead of crashing
    homo = ConformalUncertaintyEstimator(alpha=0.10).fit_calibration(rec, df, clean_df, scales)
    res_empty = evaluate_uncertainty_and_abstention(homo, rec, df, clean_df)
    assert np.isnan(res_empty["empirical_coverage"])
    assert "selective_interval_coverage" in res_empty


def test_def007_def010_def013_edge_guards() -> None:
    # 1-sample cycle returns finite 0.0 for diff1_std and half_delta; 0-sample or inf raises
    f1 = compute_cycle_features_for_channel(np.array([[5.0]]), "PS1")
    assert float(f1["PS1_diff1_std"].iloc[0]) == 0.0
    assert float(f1["PS1_half_delta"].iloc[0]) == 0.0
    with pytest.raises(ValueError):
        compute_cycle_features_for_channel(np.empty((1, 0)), "PS1")
    with pytest.raises(ValueError):
        inject_fault_into_cycle(np.array([]), "frozen", "mild", 1.0, np.random.default_rng(0))

    # Reconstructor handles NaN targets and empty evaluate_reconstruction
    df = _make_df(16)
    df.iloc[0, df.columns.get_loc("PS1_mean")] = np.nan
    ridge = CrossSensorRidgeReconstructor().fit(df)
    hgb = CrossSensorHGBReconstructor().fit(df)
    assert np.isfinite(ridge.predict_channel(df, "PS1")).all()
    assert np.isfinite(hgb.predict_channel(df, "PS1")).all()
    clean_copy = df.rename(columns={"parent_cycle_index": "cycle_index"})
    ev_empty = evaluate_reconstruction(hgb, df, clean_copy)
    assert np.isnan(ev_empty["mean_sensor_mae"])

    # Hybrid route_mask rejects NaN missingness features
    hyb = HybridMissingnessDetector()
    df_bad = df.copy()
    df_bad.iloc[0, df_bad.columns.get_loc("PS1_missing_fraction")] = np.nan
    with pytest.raises(ValueError, match="must be finite"):
        hyb.route_mask(df_bad)


def test_def009_unified_pipeline_validation_and_nan_gate() -> None:
    df = _make_df(32)
    df.iloc[24:, df.columns.get_loc("fault_type")] = "bias"
    df.iloc[24:, df.columns.get_loc("PS1_mean")] += 5.0
    df.iloc[24:, df.columns.get_loc("fault_mask_PS1")] = 1
    clean_df = df.rename(columns={"parent_cycle_index": "cycle_index"}).copy()
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    pipe = UnifiedVeyraPipeline(channel_scales=scales, random_state=20261201)
    pipe.fit(df.iloc[:28], df.iloc[28:], clean_df, calibrate_thresholds=False)

    with pytest.raises(ValueError, match="empty"):
        pipe.run(df.iloc[:0])
    dup_df = pd.concat([df.iloc[[0]], df.iloc[[0]]])
    with pytest.raises(ValueError, match="unique index"):
        pipe.run(dup_df)

    # Unflagged NaN <ch>_mean must yield reliability=0.0 and INSUFFICIENT_EVIDENCE (not SUPPORTED)
    test_one = df.iloc[[0]].copy()
    test_one.iloc[0, test_one.columns.get_loc("TS1_mean")] = np.nan
    res = pipe.run(test_one, include_provenance=True)
    if int(res.detector_masks["TS1"].iloc[0]) == 0:
        assert float(res.reliability_scores["TS1"].iloc[0]) == 0.0
        assert res.sensor_decision_states["TS1"].iloc[0] == DecisionState.INSUFFICIENT_EVIDENCE
