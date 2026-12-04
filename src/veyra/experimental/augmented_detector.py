"""Augmented 154-feature sensor integrity detector for P05/P06."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from veyra.data.constants import EXCLUDED_VIRTUAL_CHANNELS, PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES

FORBIDDEN_NON_FEATURE_PREFIXES: tuple[str, ...] = (
    "fault_mask_",
    *(f"{vch}_" for vch in EXCLUDED_VIRTUAL_CHANNELS),
)
FORBIDDEN_NON_FEATURE_COLUMNS: frozenset[str] = frozenset(
    {
        "variant_id",
        "parent_cycle_index",
        "group_id",
        "split",
        "is_synthetic",
        "scenario_name",
        "fault_type",
        "severity",
        "n_corrupted",
        "corrupted_sensors",
        "edge",
        "ps4_native_zero",
        "cooler",
        "valve",
        "pump",
        "accumulator",
        "stable",
    }
)


def get_augmented_feature_columns() -> list[str]:
    """Return explicit whitelist of 154 model input features (98 statistical + 56 missingness)."""
    stat_cols = [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]
    miss_cols = [f"{ch}_{m}" for ch in PHYSICAL_CHANNELS for m in MISSINGNESS_FEATURE_NAMES]
    cols = stat_cols + miss_cols
    for col in cols:
        if col in FORBIDDEN_NON_FEATURE_COLUMNS or col.startswith(FORBIDDEN_NON_FEATURE_PREFIXES):
            raise ValueError(f"Forbidden metadata/label/virtual column in feature list: {col!r}")
    return cols


class AugmentedMissingnessDetector:
    """Per-sensor ML fault detector using 154 features (98 statistical + 56 missingness).

    Uses the exact same model family, hyperparameters, imputer, random seed, and
    initial threshold as MLSensorFaultDetector (98-feature baseline).
    """

    def __init__(self, random_state: int = 20261201, threshold: float = 0.5) -> None:
        self.random_state = random_state
        self.threshold = threshold
        self.feature_cols_ = get_augmented_feature_columns()
        self.models_: dict[str, Pipeline] = {}

    def fit(self, train_df: pd.DataFrame) -> AugmentedMissingnessDetector:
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

    def predict_proba(self, df: pd.DataFrame) -> pd.DataFrame:
        """Return predicted fault probabilities in [0, 1] per physical sensor."""
        if not self.models_:
            raise RuntimeError(
                "AugmentedMissingnessDetector must be fit before calling predict_proba."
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
        """Predict binary fault mask (0=healthy, 1=faulty) per physical sensor."""
        probs = self.predict_proba(df)
        return (probs >= self.threshold).astype(np.int64)
