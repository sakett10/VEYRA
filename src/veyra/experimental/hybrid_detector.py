"""P08 Stage 3: Hybrid sensor integrity detector (98f baseline + 154f missingness branch)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.experimental.augmented_detector import AugmentedMissingnessDetector
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.models.detection import MLSensorFaultDetector


def get_missingness_feature_columns() -> list[str]:
    """Return ordered 56 missingness feature column names across 14 physical channels."""
    return [f"{ch}_{m}" for ch in PHYSICAL_CHANNELS for m in MISSINGNESS_FEATURE_NAMES]


class HybridMissingnessDetector:
    """Input-routed hybrid detector for P08 robustness evaluation.

    Routing rule (strictly input-only, never uses ground-truth labels):
    - Observations with zero missingness (`sum(missingness_features) == 0`) are
      routed to `MLSensorFaultDetector` (98 statistical features), preserving
      unmodified baseline performance on non-missing faults (e.g., drift, frozen).
    - Observations containing any missingness (`sum(missingness_features) > 0`)
      are routed to `AugmentedMissingnessDetector` (154 features).
    """

    def __init__(self, random_state: int = 20261201, threshold: float = 0.5) -> None:
        self.random_state = random_state
        self.threshold = threshold
        self.miss_cols_ = get_missingness_feature_columns()
        self.baseline_branch_: MLSensorFaultDetector | None = None
        self.missingness_branch_: AugmentedMissingnessDetector | None = None

    def route_mask(self, df: pd.DataFrame) -> np.ndarray:
        """Return boolean mask: True -> missingness branch (154f), False -> baseline (98f)."""
        miss_vals = df[self.miss_cols_].to_numpy(dtype=np.float64)
        if not np.isfinite(miss_vals).all():
            raise ValueError("Missingness routing features must be finite (no NaN or Inf).")
        return np.sum(miss_vals, axis=1) > 0.0

    def fit(self, train_df: pd.DataFrame) -> HybridMissingnessDetector:
        """Fit both branches on training rows only."""
        self.baseline_branch_ = MLSensorFaultDetector(
            random_state=self.random_state,
            threshold=self.threshold,
        ).fit(train_df)
        self.missingness_branch_ = AugmentedMissingnessDetector(
            random_state=self.random_state,
            threshold=self.threshold,
        ).fit(train_df)
        return self

    def predict_proba(self, df: pd.DataFrame) -> pd.DataFrame:
        """Return per-sensor fault probabilities in [0, 1] via input-only routing."""
        if self.baseline_branch_ is None or self.missingness_branch_ is None:
            raise RuntimeError(
                "HybridMissingnessDetector must be fit before calling predict_proba."
            )

        to_miss = self.route_mask(df)
        out_arr = np.zeros((len(df), len(PHYSICAL_CHANNELS)), dtype=np.float64)

        if (~to_miss).any():
            base_probs = self.baseline_branch_.predict_proba(df.iloc[~to_miss])
            out_arr[~to_miss] = base_probs[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.float64)
        if to_miss.any():
            miss_probs = self.missingness_branch_.predict_proba(df.iloc[to_miss])
            out_arr[to_miss] = miss_probs[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.float64)
        return pd.DataFrame(out_arr, index=df.index, columns=list(PHYSICAL_CHANNELS))

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Predict binary fault mask (0=healthy, 1=faulty) per physical sensor."""
        probs = self.predict_proba(df)
        return (probs >= self.threshold).astype(np.int64)
