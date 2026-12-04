"""Tests for P05 augmented 154-feature detector and leakage guards."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from veyra.data.constants import EXCLUDED_VIRTUAL_CHANNELS, PHYSICAL_CHANNELS
from veyra.experimental.augmented_detector import (
    FORBIDDEN_NON_FEATURE_COLUMNS,
    AugmentedMissingnessDetector,
    get_augmented_feature_columns,
)

EXP_CSV = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "experimental"
    / "missingness_aware_benchmark_154f.csv"
)


def test_augmented_feature_whitelist_has_154_features_and_no_leakage() -> None:
    cols = get_augmented_feature_columns()
    assert len(cols) == 154
    assert len(set(cols)) == 154
    for col in cols:
        assert col not in FORBIDDEN_NON_FEATURE_COLUMNS
        assert not col.startswith("fault_mask_")
        for vch in EXCLUDED_VIRTUAL_CHANNELS:
            assert not col.startswith(f"{vch}_")


def test_augmented_detector_trains_on_train_and_predicts_on_val() -> None:
    df = pd.read_csv(EXP_CSV)
    train_df = df[df["split"] == "train"]
    val_df = df[df["split"] == "val"]

    det = AugmentedMissingnessDetector(random_state=20261201, threshold=0.5).fit(train_df)
    probs = det.predict_proba(val_df)
    preds = det.predict(val_df)

    assert list(probs.columns) == list(PHYSICAL_CHANNELS)
    assert probs.shape == (len(val_df), 14)
    assert ((probs >= 0.0) & (probs <= 1.0)).all().all()
    assert set(preds.to_numpy().ravel().tolist()).issubset({0, 1})
