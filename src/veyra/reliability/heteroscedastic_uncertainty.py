"""P10: Locally adaptive (heteroscedastic) split-conformal uncertainty estimator."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.reconstruction import (
    CrossSensorHGBReconstructor,
    _other_channel_features,
    mask_faulty_channels,
)


class HeteroscedasticConformalEstimator:
    """Residual-normalized split-conformal estimator with train-only difficulty model.

    1. `fit_difficulty(train_df, channel_scales)`: fits 4-fold group-aware OOF
       `CrossSensorHGBReconstructor` on healthy training cycles (with neighbor
       masking) to obtain unbiased OOF residuals, then trains a per-channel
       difficulty model predicting log(eps + |y - y_hat_oof|).
    2. `fit_calibration(reconstructor, val_df, clean_features_df, channel_scales)`:
       calibrates finite-sample conformal quantiles on validation normalized
       conformity scores |y - y_hat| / s_hat(x). Never touches test data.
    """

    def __init__(
        self,
        alpha: float = 0.10,
        min_healthy_sensors: int = 8,
        abstain_width_ratio: float = 2.0,
        random_state: int = 20261201,
        mask_prob: float = 0.15,
        n_splits: int = 4,
    ) -> None:
        self.alpha = alpha
        self.min_healthy_sensors = min_healthy_sensors
        self.abstain_width_ratio = abstain_width_ratio
        self.random_state = random_state
        self.mask_prob = mask_prob
        self.n_splits = n_splits
        self.scale_models_: dict[str, HistGradientBoostingRegressor] = {}
        self.feature_cols_: dict[str, list[str]] = {}
        self.quantiles_: dict[str, float] = {}
        self.channel_scales_: dict[str, float] = {}

    def _mask_neighbors(
        self, x_clean: np.ndarray, target_ch: str, rng: np.random.Generator
    ) -> np.ndarray:
        x_aug = x_clean.copy()
        other_chs = [c for c in PHYSICAL_CHANNELS if c != target_ch]
        n_suf = len(CYCLE_FEATURE_SUFFIXES)
        for row_i in range(len(x_aug)):
            for ch_j in range(len(other_chs)):
                if rng.random() < self.mask_prob:
                    x_aug[row_i, ch_j * n_suf : (ch_j + 1) * n_suf] = np.nan
        return x_aug

    def fit_difficulty(
        self,
        train_df: pd.DataFrame,
        channel_scales: dict[str, float],
    ) -> HeteroscedasticConformalEstimator:
        """Fit train-only local residual-scale models using group-aware OOF residuals."""
        if not (0.0 < self.alpha < 1.0):
            raise ValueError(f"alpha must be in (0, 1), got {self.alpha}")
        self.channel_scales_ = dict(channel_scales)
        healthy_train = train_df[train_df["fault_type"] == "healthy"].copy()
        groups = healthy_train["group_id"].to_numpy()
        k = min(self.n_splits, len(np.unique(groups)))
        if k < 2:
            raise ValueError("Need at least 2 distinct healthy groups for OOF difficulty fit.")

        gkf = GroupKFold(n_splits=k)
        rng = np.random.default_rng(self.random_state)

        oof_x: dict[str, list[np.ndarray]] = {ch: [] for ch in PHYSICAL_CHANNELS}
        oof_res: dict[str, list[np.ndarray]] = {ch: [] for ch in PHYSICAL_CHANNELS}

        for fold_idx, (tr_pos, va_pos) in enumerate(gkf.split(healthy_train, groups=groups)):
            tr_sub = healthy_train.iloc[tr_pos]
            va_sub = healthy_train.iloc[va_pos]
            rec = CrossSensorHGBReconstructor(
                random_state=self.random_state + 100 * fold_idx,
                mask_prob=self.mask_prob,
            ).fit(tr_sub)
            for ch in PHYSICAL_CHANNELS:
                cols = _other_channel_features(ch)
                x_va_clean = va_sub[cols].to_numpy(dtype=np.float64)
                x_va_masked = self._mask_neighbors(x_va_clean, ch, rng)
                y_va = va_sub[f"{ch}_mean"].to_numpy(dtype=np.float64)

                pred_clean = rec.models_[ch].predict(x_va_clean)
                pred_masked = rec.models_[ch].predict(x_va_masked)
                oof_x[ch].append(np.vstack([x_va_clean, x_va_masked]))
                oof_res[ch].append(
                    np.concatenate([np.abs(y_va - pred_clean), np.abs(y_va - pred_masked)])
                )

        self.scale_models_ = {}
        self.feature_cols_ = {}
        for idx, ch in enumerate(PHYSICAL_CHANNELS):
            sigma = max(float(self.channel_scales_[ch]), 1e-12)
            eps = 1e-4 * sigma
            x_all = np.vstack(oof_x[ch])
            r_all = np.concatenate(oof_res[ch])
            y_log = np.log(eps + r_all)
            model = HistGradientBoostingRegressor(
                max_iter=100,
                max_depth=4,
                learning_rate=0.08,
                random_state=self.random_state + idx,
            )
            model.fit(x_all, y_log)
            self.scale_models_[ch] = model
            self.feature_cols_[ch] = _other_channel_features(ch)
        return self

    def predict_scale(self, df: pd.DataFrame, target_ch: str) -> np.ndarray:
        """Predict local residual scale s_hat(x), floored at 0.05 * sigma_c."""
        sigma = max(float(self.channel_scales_[target_ch]), 1e-12)
        floor = 0.05 * sigma
        if target_ch not in self.scale_models_:
            return np.full(len(df), sigma, dtype=np.float64)
        eps = 1e-4 * sigma
        x = df[self.feature_cols_[target_ch]].to_numpy(dtype=np.float64)
        log_pred = self.scale_models_[target_ch].predict(x)
        raw_scale = np.exp(np.clip(log_pred, -20.0, 20.0)) - eps
        return np.maximum(raw_scale, floor)

    def fit_calibration(
        self,
        reconstructor: CrossSensorHGBReconstructor,
        val_df: pd.DataFrame,
        clean_features_df: pd.DataFrame,
        channel_scales: dict[str, float],
    ) -> HeteroscedasticConformalEstimator:
        """Calibrate per-channel normalized conformal quantiles on validation residuals."""
        if not (0.0 < self.alpha < 1.0):
            raise ValueError(f"alpha must be in (0, 1), got {self.alpha}")
        if not self.scale_models_:
            raise RuntimeError("fit_difficulty() must be called before fit_calibration().")
        self.channel_scales_ = dict(channel_scales)
        clean_indexed = clean_features_df.set_index("cycle_index")
        parent_idx = val_df["parent_cycle_index"].to_numpy(dtype=np.int64)

        mask_df = pd.DataFrame(
            {ch: val_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
            index=val_df.index,
        )
        masked_inputs = mask_faulty_channels(val_df, mask_df)

        self.quantiles_ = {}
        for ch in PHYSICAL_CHANNELS:
            target_mask = val_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
            if not target_mask.any():
                self.quantiles_[ch] = 1.0
                continue
            sub = masked_inputs.loc[target_mask]
            y_true = clean_indexed.loc[parent_idx[target_mask], f"{ch}_mean"].to_numpy(
                dtype=np.float64
            )
            y_pred = reconstructor.predict_channel(sub, ch)
            s_hat = self.predict_scale(sub, ch)
            norm_res = np.abs(y_true - y_pred) / s_hat
            n = len(norm_res)
            q_level = min(1.0, float(np.ceil((n + 1) * (1.0 - self.alpha)) / n))
            self.quantiles_[ch] = float(np.quantile(norm_res, q_level, method="higher"))
        return self

    def predict_intervals(
        self,
        y_pred: np.ndarray,
        target_ch: str,
        n_healthy_neighbors: np.ndarray,
        feature_df: pd.DataFrame | None = None,
    ) -> dict[str, np.ndarray]:
        """Return lower, upper, half_width, width, abstain, and scale_pred."""
        q_c = self.quantiles_[target_ch]
        if feature_df is None:
            raise ValueError(
                "HeteroscedasticConformalEstimator.predict_intervals requires feature_df."
            )
        s_hat = self.predict_scale(feature_df, target_ch)

        half_width = q_c * s_hat
        width = 2.0 * half_width
        insufficient_neighbors = n_healthy_neighbors < self.min_healthy_sensors
        excessive_width = width > (self.abstain_width_ratio * self.channel_scales_[target_ch])
        abstain = insufficient_neighbors | excessive_width

        return {
            "lower": y_pred - half_width,
            "upper": y_pred + half_width,
            "half_width": half_width,
            "width": width,
            "abstain": abstain,
            "scale_pred": s_hat,
        }
