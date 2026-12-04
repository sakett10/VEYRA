"""Regression tests for P14 defect remediations."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.detection import MLSensorFaultDetector
from veyra.models.reconstruction import CrossSensorHGBReconstructor
from veyra.models.reliability_diagnosis import ReliabilityConditionDiagnoser
from veyra.pipeline import VeyraPipeline
from veyra.reliability.fusion import ReliabilityAwareFusion
from veyra.reliability.heteroscedastic_uncertainty import HeteroscedasticConformalEstimator


def _make_df(n_rows: int = 40, seed: int = 31) -> pd.DataFrame:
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
        data[f"fault_mask_{ch}"] = np.zeros(n_rows, dtype=np.int64)
    for i in range(n_rows - 10, n_rows):
        data["fault_type"][i] = "bias"
        data["PS1_mean"][i] += 6.0
        data["fault_mask_PS1"][i] = 1
    return pd.DataFrame(data)


def test_heteroscedastic_requires_feature_df_and_works_in_fusion() -> None:
    df = _make_df(40)
    clean_df = df.rename(columns={"parent_cycle_index": "cycle_index"}).copy()
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}
    train_df = df.iloc[:30].copy()
    val_df = df.iloc[30:].copy()
    train_healthy = train_df[train_df["fault_type"] == "healthy"]

    det = MLSensorFaultDetector(random_state=20261201).fit(train_df)
    rec = CrossSensorHGBReconstructor(random_state=20261201).fit(train_healthy)
    het = HeteroscedasticConformalEstimator(alpha=0.10, random_state=20261201, n_splits=2)
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(rec, val_df, clean_df, scales)

    with pytest.raises(ValueError, match="requires feature_df"):
        het.predict_intervals(np.array([0.0]), "PS1", np.array([13]), feature_df=None)

    pipe = VeyraPipeline(detector=det, reconstructor=rec, uncertainty_estimator=het)
    pipe.is_fitted_ = True
    medians = {ch: 0.0 for ch in PHYSICAL_CHANNELS}
    fusion = ReliabilityAwareFusion(pipe, uncertainty=het, train_medians=medians)
    out = fusion.fuse(val_df)
    assert "fused_means" in out
    assert "reliability_scores" in out


def test_reliability_diagnosis_handles_native_nans() -> None:
    df = _make_df(40)
    df.iloc[0, df.columns.get_loc("PS1_std")] = np.nan
    diag = ReliabilityConditionDiagnoser(random_state=20261201).fit(df.iloc[:30])
    df_test = df.iloc[30:].copy()
    df_test.iloc[0, df_test.columns.get_loc("PS2_iqr")] = np.nan
    preds, confs, abstains = diag.predict_with_confidence(df_test)
    assert preds.shape == (10, 4)
    assert confs.shape == (10, 4)
    assert abstains.shape == (10, 4)
