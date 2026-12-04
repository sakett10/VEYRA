"""P09: 182-feature detector with cross-sensor consistency residuals & val calibration."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import f1_score
from sklearn.pipeline import Pipeline

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.experimental.augmented_detector import (
    FORBIDDEN_NON_FEATURE_COLUMNS,
    FORBIDDEN_NON_FEATURE_PREFIXES,
    get_augmented_feature_columns,
)
from veyra.experimental.consistency_features import get_consistency_feature_columns


def get_consistency_augmented_feature_columns() -> list[str]:
    """Return explicit whitelist of 182 features (98 stat + 56 miss + 28 consistency)."""
    cols = get_augmented_feature_columns() + get_consistency_feature_columns()
    for col in cols:
        if col in FORBIDDEN_NON_FEATURE_COLUMNS or col.startswith(FORBIDDEN_NON_FEATURE_PREFIXES):
            raise ValueError(f"Forbidden column in 182-feature whitelist: {col!r}")
    return cols


class ConsistencyAwareDetector:
    """Per-sensor ML detector using 182 features + optional val-calibrated thresholds."""

    def __init__(self, random_state: int = 20261201, threshold: float = 0.5) -> None:
        self.random_state = random_state
        self.threshold = threshold
        self.feature_cols_ = get_consistency_augmented_feature_columns()
        self.models_: dict[str, Pipeline] = {}
        self.thresholds_: dict[str, float] = {ch: threshold for ch in PHYSICAL_CHANNELS}

    def fit(self, train_df: pd.DataFrame) -> ConsistencyAwareDetector:
        """Fit one binary classifier per physical sensor on training rows only."""
        x_train = train_df[self.feature_cols_].to_numpy(dtype=np.float64)
        self.models_ = {}
        for idx, ch in enumerate(PHYSICAL_CHANNELS):
            y_train = train_df[f"fault_mask_{ch}"].to_numpy(dtype=np.int64)
            pipe = Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
                    (
                        "clf",
                        HistGradientBoostingClassifier(
                            max_iter=120,
                            max_depth=6,
                            learning_rate=0.08,
                            random_state=self.random_state + idx,
                        ),
                    ),
                ]
            )
            pipe.fit(x_train, y_train)
            self.models_[ch] = pipe
        return self

    def calibrate_thresholds(
        self,
        val_df: pd.DataFrame,
        grid: np.ndarray | None = None,
    ) -> dict[str, float]:
        """Calibrate per-sensor thresholds on validation split only (tie-break closest to 0.5)."""
        candidates = (
            np.round(np.arange(0.10, 0.901, 0.05), 4) if grid is None else np.asarray(grid)
        )
        probs = self.predict_proba(val_df)
        calibrated: dict[str, float] = {}
        for ch in PHYSICAL_CHANNELS:
            y_true = val_df[f"fault_mask_{ch}"].to_numpy(dtype=np.int64)
            p_ch = probs[ch].to_numpy(dtype=np.float64)
            best_t = float(self.threshold)
            best_f1 = -1.0
            for t in candidates:
                score = float(f1_score(y_true, (p_ch >= t).astype(np.int64), zero_division=0))
                if score > best_f1 + 1e-12 or (
                    abs(score - best_f1) <= 1e-12 and abs(float(t) - 0.5) < abs(best_t - 0.5)
                ):
                    best_f1 = score
                    best_t = float(t)
            calibrated[ch] = best_t
        self.thresholds_ = calibrated
        return dict(calibrated)

    def predict_proba(self, df: pd.DataFrame) -> pd.DataFrame:
        """Return uncalibrated classifier anomaly scores in [0, 1] per physical sensor."""
        if not self.models_:
            raise RuntimeError(
                "ConsistencyAwareDetector must be fit before calling predict_proba."
            )
        x = df[self.feature_cols_].to_numpy(dtype=np.float64)
        probs: dict[str, np.ndarray] = {}
        for ch in PHYSICAL_CHANNELS:
            model = self.models_[ch]
            classes = list(model.named_steps["clf"].classes_)
            if 1 in classes:
                probs[ch] = model.predict_proba(x)[:, classes.index(1)]
            else:
                probs[ch] = np.zeros(len(x), dtype=np.float64)
        return pd.DataFrame(probs, index=df.index)

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Predict binary fault mask per sensor using calibrated or default thresholds."""
        probs = self.predict_proba(df)
        preds = {
            ch: (probs[ch].to_numpy(dtype=np.float64) >= self.thresholds_[ch]).astype(np.int64)
            for ch in PHYSICAL_CHANNELS
        }
        return pd.DataFrame(preds, index=df.index)
