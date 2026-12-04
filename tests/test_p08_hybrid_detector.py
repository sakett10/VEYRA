"""Tests for P08 HybridMissingnessDetector routing and label isolation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.experimental.hybrid_detector import (
    HybridMissingnessDetector,
    get_missingness_feature_columns,
)
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES


def _make_synthetic_df(n_rows: int = 40, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data: dict[str, object] = {}
    for ch in PHYSICAL_CHANNELS:
        for suf in CYCLE_FEATURE_SUFFIXES:
            data[f"{ch}_{suf}"] = rng.normal(0.0, 1.0, size=n_rows)
        for m in MISSINGNESS_FEATURE_NAMES:
            data[f"{ch}_{m}"] = np.zeros(n_rows, dtype=np.float64)
        data[f"fault_mask_{ch}"] = np.zeros(n_rows, dtype=np.int64)

    # Half rows have missingness on PS1, half do not
    for i in range(n_rows // 2, n_rows):
        data["PS1_missing_fraction"][i] = 0.25
        data["fault_mask_PS1"][i] = 1
    # Add some non-missing faults on PS2 in first half
    for i in range(0, 6):
        data["PS2_mean"][i] += 5.0
        data["fault_mask_PS2"][i] = 1
    return pd.DataFrame(data)


def test_hybrid_routing_is_input_only_and_ignores_labels() -> None:
    df = _make_synthetic_df(n_rows=40)
    det = HybridMissingnessDetector(random_state=20261201, threshold=0.5).fit(df)

    mask_orig = det.route_mask(df)
    assert mask_orig[:20].sum() == 0
    assert mask_orig[20:].sum() == 20

    # Flipping fault_mask_* labels must NOT change routing
    df_flipped = df.copy()
    for ch in PHYSICAL_CHANNELS:
        df_flipped[f"fault_mask_{ch}"] = 1 - df_flipped[f"fault_mask_{ch}"]
    mask_flipped = det.route_mask(df_flipped)
    assert np.array_equal(mask_orig, mask_flipped)


def test_hybrid_non_missing_branch_matches_baseline_exact() -> None:
    df = _make_synthetic_df(n_rows=40)
    det = HybridMissingnessDetector(random_state=20261201, threshold=0.5).fit(df)
    assert det.baseline_branch_ is not None

    non_miss = df.iloc[:20].copy()
    hybrid_probs = det.predict_proba(non_miss)
    base_probs = det.baseline_branch_.predict_proba(non_miss)
    np.testing.assert_allclose(hybrid_probs.to_numpy(), base_probs.to_numpy(), atol=0.0, rtol=0.0)
    assert len(get_missingness_feature_columns()) == 56
