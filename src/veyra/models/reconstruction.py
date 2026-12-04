"""Cross-sensor reconstruction baselines and ML models (T011)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES


def _other_channel_features(target_ch: str) -> list[str]:
    return [
        f"{ch}_{suf}"
        for ch in PHYSICAL_CHANNELS
        if ch != target_ch
        for suf in CYCLE_FEATURE_SUFFIXES
    ]


class MedianImputerReconstructor:
    """Zero-intelligence baseline: reconstructs <ch>_mean using healthy training median."""

    name = "MedianBaseline"

    def __init__(self) -> None:
        self.medians_: dict[str, float] = {}

    def fit(self, train_healthy_df: pd.DataFrame) -> MedianImputerReconstructor:
        self.medians_ = {
            ch: float(np.nanmedian(train_healthy_df[f"{ch}_mean"].to_numpy(dtype=np.float64)))
            for ch in PHYSICAL_CHANNELS
        }
        return self

    def predict_channel(self, df: pd.DataFrame, target_ch: str) -> np.ndarray:
        return np.full(len(df), self.medians_[target_ch], dtype=np.float64)


class CrossSensorRidgeReconstructor:
    """Linear cross-sensor reconstruction baseline using Ridge regression."""

    name = "CrossSensorRidge"

    def __init__(self, alpha: float = 10.0) -> None:
        self.alpha = alpha
        self.models_: dict[str, Pipeline] = {}
        self.feature_cols_: dict[str, list[str]] = {}

    def fit(self, train_healthy_df: pd.DataFrame) -> CrossSensorRidgeReconstructor:
        self.models_ = {}
        self.feature_cols_ = {}
        for ch in PHYSICAL_CHANNELS:
            cols = _other_channel_features(ch)
            y_all = train_healthy_df[f"{ch}_mean"].to_numpy(dtype=np.float64)
            valid = np.isfinite(y_all)
            if not valid.any():
                raise ValueError(f"No finite training targets for channel {ch}_mean.")
            x = train_healthy_df.iloc[valid][cols].to_numpy(dtype=np.float64)
            y = y_all[valid]
            pipe = Pipeline(
                [
                    ("imputer", SimpleImputer(strategy="median")),
                    ("scaler", StandardScaler()),
                    ("ridge", Ridge(alpha=self.alpha)),
                ]
            )
            pipe.fit(x, y)
            self.models_[ch] = pipe
            self.feature_cols_[ch] = cols
        return self

    def predict_channel(self, df: pd.DataFrame, target_ch: str) -> np.ndarray:
        x = df[self.feature_cols_[target_ch]].to_numpy(dtype=np.float64)
        return self.models_[target_ch].predict(x)


class CrossSensorHGBReconstructor:
    """Non-linear cross-sensor reconstruction with native NaN support for masked neighbors."""

    name = "CrossSensorHGB"

    def __init__(self, random_state: int = 20261201, mask_prob: float = 0.15) -> None:
        self.random_state = random_state
        self.mask_prob = mask_prob
        self.models_: dict[str, HistGradientBoostingRegressor] = {}
        self.feature_cols_: dict[str, list[str]] = {}

    def fit(self, train_healthy_df: pd.DataFrame) -> CrossSensorHGBReconstructor:
        self.models_ = {}
        self.feature_cols_ = {}
        rng = np.random.default_rng(self.random_state)

        for idx, ch in enumerate(PHYSICAL_CHANNELS):
            cols = _other_channel_features(ch)
            y_all = train_healthy_df[f"{ch}_mean"].to_numpy(dtype=np.float64)
            valid = np.isfinite(y_all)
            if not valid.any():
                raise ValueError(f"No finite training targets for channel {ch}_mean.")
            x_clean = train_healthy_df.iloc[valid][cols].to_numpy(dtype=np.float64)
            y_clean = y_all[valid]

            # Augment with random neighbor-channel masking so model handles multi-sensor outages
            x_aug = x_clean.copy()
            other_chs = [c for c in PHYSICAL_CHANNELS if c != ch]
            n_suf = len(CYCLE_FEATURE_SUFFIXES)
            for row_i in range(len(x_aug)):
                for ch_j in range(len(other_chs)):
                    if rng.random() < self.mask_prob:
                        x_aug[row_i, ch_j * n_suf : (ch_j + 1) * n_suf] = np.nan

            x_fit = np.vstack([x_clean, x_aug])
            y_fit = np.concatenate([y_clean, y_clean])

            reg = HistGradientBoostingRegressor(
                max_iter=150,
                max_depth=6,
                learning_rate=0.08,
                random_state=self.random_state + idx,
            )
            reg.fit(x_fit, y_fit)
            self.models_[ch] = reg
            self.feature_cols_[ch] = cols
        return self

    def predict_channel(self, df: pd.DataFrame, target_ch: str) -> np.ndarray:
        x = df[self.feature_cols_[target_ch]].to_numpy(dtype=np.float64)
        return self.models_[target_ch].predict(x)


def mask_faulty_channels(
    df: pd.DataFrame,
    fault_mask_df: pd.DataFrame,
) -> pd.DataFrame:
    """Return a copy of df where features of detected-faulty channels are set to NaN."""
    masked = df.copy()
    for ch in PHYSICAL_CHANNELS:
        is_bad = fault_mask_df[ch].to_numpy(dtype=bool)
        if is_bad.any():
            ch_cols = [f"{ch}_{suf}" for suf in CYCLE_FEATURE_SUFFIXES]
            masked.loc[is_bad, ch_cols] = np.nan
    return masked


def evaluate_reconstruction(
    reconstructor: MedianImputerReconstructor
    | CrossSensorRidgeReconstructor
    | CrossSensorHGBReconstructor,
    eval_corrupted_df: pd.DataFrame,
    clean_features_df: pd.DataFrame,
    fault_mask_df: pd.DataFrame | None = None,
) -> dict:
    """Evaluate reconstruction MAE and RMSE against true clean <ch>_mean on corrupted sensors."""
    clean_indexed = clean_features_df.set_index("cycle_index")
    parent_idx = eval_corrupted_df["parent_cycle_index"].to_numpy(dtype=np.int64)

    if fault_mask_df is None:
        mask_df = pd.DataFrame(
            {ch: eval_corrupted_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
            index=eval_corrupted_df.index,
        )
    else:
        mask_df = fault_mask_df

    masked_inputs = mask_faulty_channels(eval_corrupted_df, mask_df)
    per_sensor: dict[str, dict[str, float]] = {}
    all_errors: list[np.ndarray] = []

    for ch in PHYSICAL_CHANNELS:
        target_mask = eval_corrupted_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not target_mask.any():
            continue
        y_true = clean_indexed.loc[parent_idx[target_mask], f"{ch}_mean"].to_numpy(dtype=np.float64)
        y_pred = reconstructor.predict_channel(masked_inputs.loc[target_mask], ch)
        mae = float(mean_absolute_error(y_true, y_pred))
        rmse = float(root_mean_squared_error(y_true, y_pred))
        per_sensor[ch] = {
            "mae": mae,
            "rmse": rmse,
            "n_corrupted": int(target_mask.sum()),
        }
        all_errors.append(np.abs(y_true - y_pred))

    mean_sensor_mae = (
        float(np.mean([v["mae"] for v in per_sensor.values()])) if per_sensor else float("nan")
    )
    mean_sensor_rmse = (
        float(np.mean([v["rmse"] for v in per_sensor.values()])) if per_sensor else float("nan")
    )
    return {
        "model": reconstructor.name,
        "mean_sensor_mae": mean_sensor_mae,
        "mean_sensor_rmse": mean_sensor_rmse,
        "per_sensor": per_sensor,
    }
