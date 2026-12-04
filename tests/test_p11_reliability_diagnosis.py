"""Tests for P11 ReliabilityConditionDiagnoser."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.diagnosis import EQUIPMENT_TARGETS, evaluate_equipment_diagnosis
from veyra.models.reliability_diagnosis import (
    ReliabilityConditionDiagnoser,
    build_reliability_diagnosis_features,
)


def _make_diag_df(n_rows: int = 40, seed: int = 99) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data: dict[str, object] = {}
    for ch in PHYSICAL_CHANNELS:
        for suf in CYCLE_FEATURE_SUFFIXES:
            data[f"{ch}_{suf}"] = rng.normal(0.0, 1.0, size=n_rows)
    data["cooler"] = np.where(np.arange(n_rows) % 2 == 0, 3, 100)
    data["valve"] = np.where(np.arange(n_rows) % 3 == 0, 73, 100)
    data["pump"] = np.where(np.arange(n_rows) % 2 == 0, 0, 2)
    data["accumulator"] = np.where(np.arange(n_rows) % 2 == 0, 90, 130)
    return pd.DataFrame(data)


def test_reliability_diagnosis_features_and_abstention() -> None:
    df = _make_diag_df(40)
    rel_ok = pd.DataFrame(1.0, index=df.index, columns=list(PHYSICAL_CHANNELS))
    x = build_reliability_diagnosis_features(df, reliability_scores=rel_ok)
    assert x.shape == (40, 112)

    diag = ReliabilityConditionDiagnoser(
        random_state=20261201, abstain_prob_thresh=0.55, min_mean_reliability=0.70
    ).fit(df.iloc[:24], reliability_scores=rel_ok.iloc[:24])

    preds, confs, abstains = diag.predict_with_confidence(
        df.iloc[24:], reliability_scores=rel_ok.iloc[24:]
    )
    assert list(preds.columns) == list(EQUIPMENT_TARGETS)
    scores = evaluate_equipment_diagnosis(df.iloc[24:], preds)
    assert "mean_macro_f1" in scores

    # Low reliability triggers abstention
    rel_low = pd.DataFrame(0.3, index=df.iloc[24:].index, columns=list(PHYSICAL_CHANNELS))
    _, _, abst_low = diag.predict_with_confidence(df.iloc[24:], reliability_scores=rel_low)
    assert abst_low.to_numpy().all()
