"""Operating-regime estimation and physical modality definitions for RA-EGCR."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES

SENSOR_MODALITY: dict[str, str] = {
    "PS1": "pressure",
    "PS2": "pressure",
    "PS3": "pressure",
    "PS4": "pressure",
    "PS5": "pressure",
    "PS6": "pressure",
    "EPS1": "power",
    "FS1": "flow",
    "FS2": "flow",
    "TS1": "temperature",
    "TS2": "temperature",
    "TS3": "temperature",
    "TS4": "temperature",
    "VS1": "vibration",
}

MODALITY_SENSORS: dict[str, tuple[str, ...]] = {
    "pressure": ("PS1", "PS2", "PS3", "PS4", "PS5", "PS6"),
    "power": ("EPS1",),
    "flow": ("FS1", "FS2"),
    "temperature": ("TS1", "TS2", "TS3", "TS4"),
    "vibration": ("VS1",),
}


def all_physical_feature_cols() -> list[str]:
    return [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]


class OperatingRegimeEstimator:
    """Predicts discrete operating regime (thermal/cooler state) from observed sensors.

    Trained strictly on `train` healthy cycles augmented with both random channel masking
    and whole-modality masking so inference remains robust under multi-sensor outages.
    Never accesses `profile.txt` labels at inference time.
    """

    def __init__(
        self,
        regime_col: str = "cooler",
        random_state: int = 20261201,
        mask_prob: float = 0.20,
        uncertainty_thresh: float = 0.70,
    ) -> None:
        self.regime_col = regime_col
        self.random_state = random_state
        self.mask_prob = mask_prob
        self.uncertainty_thresh = uncertainty_thresh
        self.feature_cols_: list[str] = all_physical_feature_cols()
        self.classes_: np.ndarray = np.array([], dtype=np.int64)
        self.model_: HistGradientBoostingClassifier | None = None

    def fit(self, train_df: pd.DataFrame) -> OperatingRegimeEstimator:
        if self.regime_col not in train_df.columns:
            raise ValueError(f"Missing regime column {self.regime_col!r} in train_df.")
        healthy = train_df[train_df["fault_type"] == "healthy"]
        if healthy.empty:
            healthy = train_df

        x_clean = healthy[self.feature_cols_].to_numpy(dtype=np.float64)
        y_clean = healthy[self.regime_col].to_numpy(dtype=np.int64)

        rng = np.random.default_rng(self.random_state)
        n_suf = len(CYCLE_FEATURE_SUFFIXES)

        # Augmentation 1: random channel masking
        x_rand = x_clean.copy()
        for row_i in range(len(x_rand)):
            for ch_j in range(len(PHYSICAL_CHANNELS)):
                if rng.random() < self.mask_prob:
                    x_rand[row_i, ch_j * n_suf : (ch_j + 1) * n_suf] = np.nan

        # Augmentation 2: whole-modality masking
        x_mod = x_clean.copy()
        modalities = list(MODALITY_SENSORS.keys())
        ch_to_idx = {ch: idx for idx, ch in enumerate(PHYSICAL_CHANNELS)}
        for row_i in range(len(x_mod)):
            mod_name = modalities[int(rng.integers(0, len(modalities)))]
            for ch in MODALITY_SENSORS[mod_name]:
                ch_j = ch_to_idx[ch]
                x_mod[row_i, ch_j * n_suf : (ch_j + 1) * n_suf] = np.nan

        x_fit = np.vstack([x_clean, x_rand, x_mod])
        y_fit = np.concatenate([y_clean, y_clean, y_clean])

        clf = HistGradientBoostingClassifier(
            max_iter=120,
            max_depth=5,
            learning_rate=0.08,
            random_state=self.random_state,
        )
        clf.fit(x_fit, y_fit)
        self.model_ = clf
        self.classes_ = np.asarray(clf.classes_, dtype=np.int64)
        return self

    def predict_regime(self, df: pd.DataFrame) -> dict[str, np.ndarray]:
        """Return regime_id, probs, max_prob, entropy (normalized [0,1]), and uncertain flag."""
        if self.model_ is None:
            raise RuntimeError("OperatingRegimeEstimator must be fitted before predict_regime().")
        x = df[self.feature_cols_].to_numpy(dtype=np.float64)
        if len(self.classes_) == 1:
            probs = np.ones((len(df), 1), dtype=np.float64)
        else:
            probs = self.model_.predict_proba(x)
        best_idx = np.argmax(probs, axis=1)
        regime_id = self.classes_[best_idx]
        max_prob = probs[np.arange(len(df)), best_idx]

        k = max(len(self.classes_), 2)
        p_clip = np.clip(probs, 1e-12, 1.0)
        entropy = -np.sum(p_clip * np.log(p_clip), axis=1) / np.log(k)
        entropy = np.clip(entropy, 0.0, 1.0)
        uncertain = max_prob < self.uncertainty_thresh

        return {
            "regime_id": regime_id,
            "probs": probs,
            "classes": self.classes_,
            "max_prob": max_prob,
            "entropy": entropy,
            "uncertain": uncertain,
        }
