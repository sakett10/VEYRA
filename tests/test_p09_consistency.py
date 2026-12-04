"""Tests for P09 CrossSensorConsistencyExtractor and ConsistencyAwareDetector."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.experimental.consistency_detector import (
    ConsistencyAwareDetector,
    get_consistency_augmented_feature_columns,
)
from veyra.experimental.consistency_features import (
    CrossSensorConsistencyExtractor,
    get_consistency_feature_columns,
)
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES


def _make_df(n_rows: int = 48, seed: int = 123) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data: dict[str, object] = {
        "group_id": np.repeat(np.arange(6), n_rows // 6),
        "fault_type": ["healthy"] * n_rows,
    }
    for ch in PHYSICAL_CHANNELS:
        for suf in CYCLE_FEATURE_SUFFIXES:
            data[f"{ch}_{suf}"] = rng.normal(0.0, 1.0, size=n_rows)
        for m in MISSINGNESS_FEATURE_NAMES:
            data[f"{ch}_{m}"] = np.zeros(n_rows, dtype=np.float64)
        data[f"fault_mask_{ch}"] = np.zeros(n_rows, dtype=np.int64)
    # Inject deterministic fault on last 12 rows (groups 4-5)
    for i in range(n_rows - 12, n_rows):
        data["fault_type"][i] = "bias"
        data["PS1_mean"][i] += 4.0
        data["fault_mask_PS1"][i] = 1
    return pd.DataFrame(data)


def test_consistency_extractor_oof_and_transform() -> None:
    df = _make_df(48)
    train_df = df.iloc[:32].copy()
    val_df = df.iloc[32:].copy()
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    ext = CrossSensorConsistencyExtractor(channel_scales=scales, random_state=20261201, n_splits=4)
    tr_res = ext.fit_transform_train(train_df)
    va_res = ext.transform(val_df)

    assert list(tr_res.columns) == get_consistency_feature_columns()
    assert len(tr_res.columns) == 28
    assert tr_res.index.equals(train_df.index)
    assert va_res.index.equals(val_df.index)
    assert np.isfinite(tr_res.to_numpy()).all()
    assert np.isfinite(va_res.to_numpy()).all()


def test_consistency_detector_whitelist_and_val_calibration() -> None:
    assert len(get_consistency_augmented_feature_columns()) == 182
    df = _make_df(48)
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}
    ext = CrossSensorConsistencyExtractor(channel_scales=scales, random_state=20261201, n_splits=4)

    train_df = df.iloc[:32].copy()
    val_df = df.iloc[32:].copy()
    train_aug = pd.concat([train_df, ext.fit_transform_train(train_df)], axis=1)
    val_aug = pd.concat([val_df, ext.transform(val_df)], axis=1)

    det = ConsistencyAwareDetector(random_state=20261201, threshold=0.5).fit(train_aug)
    cal = det.calibrate_thresholds(val_aug)
    assert set(cal.keys()) == set(PHYSICAL_CHANNELS)
    preds = det.predict(val_aug)
    assert preds.shape == (len(val_aug), len(PHYSICAL_CHANNELS))
