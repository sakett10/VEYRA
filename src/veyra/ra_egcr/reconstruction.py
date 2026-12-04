"""Dual-pathway cross-sensor and strict cross-modal reconstruction for RA-EGCR."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.reconstruction import _other_channel_features
from veyra.ra_egcr.regime import MODALITY_SENSORS, SENSOR_MODALITY


def cross_modal_feature_cols(target_ch: str) -> list[str]:
    """Return feature columns strictly from physical modalities other than target_ch's."""
    target_mod = SENSOR_MODALITY[target_ch]
    return [
        f"{ch}_{suf}"
        for ch in PHYSICAL_CHANNELS
        if SENSOR_MODALITY[ch] != target_mod
        for suf in CYCLE_FEATURE_SUFFIXES
    ]


class MultiPathwayReconstructor:
    """Fits two reconstruction pathways per channel:

    1. Primary pathway (`primary_models_`): uses all other physical channels, trained with
       both random masking and whole-modality masking so it handles cross-modal outages.
    2. Strict cross-modal pathway (`cross_modal_models_`): uses ONLY sensors from other
       physical modalities (never same-modality channels), providing an independent
       pathway for evidence-gating agreement checks and pure cross-modal reconstruction.
    """

    name = "RA-EGCR-MultiPathway"

    def __init__(
        self,
        random_state: int = 20261201,
        mask_prob: float = 0.20,
        max_iter: int = 150,
    ) -> None:
        self.random_state = random_state
        self.mask_prob = mask_prob
        self.max_iter = max_iter
        self.primary_models_: dict[str, HistGradientBoostingRegressor] = {}
        self.cross_modal_models_: dict[str, HistGradientBoostingRegressor] = {}
        self.primary_cols_: dict[str, list[str]] = {}
        self.cross_modal_cols_: dict[str, list[str]] = {}
        self.train_bounds_: dict[str, tuple[float, float]] = {}

    def _augment_primary(
        self, x_clean: np.ndarray, target_ch: str, rng: np.random.Generator
    ) -> np.ndarray:
        other_chs = [c for c in PHYSICAL_CHANNELS if c != target_ch]
        ch_to_idx = {c: idx for idx, c in enumerate(other_chs)}
        n_suf = len(CYCLE_FEATURE_SUFFIXES)

        # Random neighbor masking
        x_rand = x_clean.copy()
        for row_i in range(len(x_rand)):
            for ch_j in range(len(other_chs)):
                if rng.random() < self.mask_prob:
                    x_rand[row_i, ch_j * n_suf : (ch_j + 1) * n_suf] = np.nan

        # Whole-modality masking (including masking all same-modality neighbors)
        x_mod = x_clean.copy()
        target_mod = SENSOR_MODALITY[target_ch]
        same_mod_others = [c for c in MODALITY_SENSORS[target_mod] if c != target_ch]
        all_mods = list(MODALITY_SENSORS.keys())
        for row_i in range(len(x_mod)):
            if same_mod_others and rng.random() < 0.50:
                for ch in same_mod_others:
                    j = ch_to_idx[ch]
                    x_mod[row_i, j * n_suf : (j + 1) * n_suf] = np.nan
            else:
                mod_name = all_mods[int(rng.integers(0, len(all_mods)))]
                for ch in MODALITY_SENSORS[mod_name]:
                    if ch in ch_to_idx:
                        j = ch_to_idx[ch]
                        x_mod[row_i, j * n_suf : (j + 1) * n_suf] = np.nan

        return np.vstack([x_clean, x_rand, x_mod])

    def _augment_cross_modal(
        self, x_clean: np.ndarray, target_ch: str, rng: np.random.Generator
    ) -> np.ndarray:
        target_mod = SENSOR_MODALITY[target_ch]
        xm_chs = [c for c in PHYSICAL_CHANNELS if SENSOR_MODALITY[c] != target_mod]
        n_suf = len(CYCLE_FEATURE_SUFFIXES)
        x_rand = x_clean.copy()
        for row_i in range(len(x_rand)):
            for ch_j in range(len(xm_chs)):
                if rng.random() < self.mask_prob:
                    x_rand[row_i, ch_j * n_suf : (ch_j + 1) * n_suf] = np.nan
        return np.vstack([x_clean, x_rand])

    def fit(self, train_healthy_df: pd.DataFrame) -> MultiPathwayReconstructor:
        self.primary_models_ = {}
        self.cross_modal_models_ = {}
        self.primary_cols_ = {}
        self.cross_modal_cols_ = {}
        self.train_bounds_ = {}
        rng = np.random.default_rng(self.random_state)

        for idx, ch in enumerate(PHYSICAL_CHANNELS):
            y_all = train_healthy_df[f"{ch}_mean"].to_numpy(dtype=np.float64)
            valid = np.isfinite(y_all)
            if not valid.any():
                raise ValueError(f"No finite training targets for {ch}_mean.")
            sub = train_healthy_df.iloc[valid]
            y_clean = y_all[valid]
            self.train_bounds_[ch] = (float(np.min(y_clean)), float(np.max(y_clean)))

            p_cols = _other_channel_features(ch)
            x_p_clean = sub[p_cols].to_numpy(dtype=np.float64)
            x_p_fit = self._augment_primary(x_p_clean, ch, rng)
            y_p_fit = np.concatenate([y_clean, y_clean, y_clean])
            reg_p = HistGradientBoostingRegressor(
                max_iter=self.max_iter,
                max_depth=6,
                learning_rate=0.08,
                random_state=self.random_state + idx,
            )
            reg_p.fit(x_p_fit, y_p_fit)
            self.primary_models_[ch] = reg_p
            self.primary_cols_[ch] = p_cols

            xm_cols = cross_modal_feature_cols(ch)
            x_xm_clean = sub[xm_cols].to_numpy(dtype=np.float64)
            x_xm_fit = self._augment_cross_modal(x_xm_clean, ch, rng)
            y_xm_fit = np.concatenate([y_clean, y_clean])
            reg_xm = HistGradientBoostingRegressor(
                max_iter=self.max_iter,
                max_depth=6,
                learning_rate=0.08,
                random_state=self.random_state + 100 + idx,
            )
            reg_xm.fit(x_xm_fit, y_xm_fit)
            self.cross_modal_models_[ch] = reg_xm
            self.cross_modal_cols_[ch] = xm_cols

        return self

    def predict_channel(self, df: pd.DataFrame, target_ch: str) -> np.ndarray:
        """Primary pathway prediction (backward-compatible with Reconstructor interface)."""
        x = df[self.primary_cols_[target_ch]].to_numpy(dtype=np.float64)
        return self.primary_models_[target_ch].predict(x)

    def predict_cross_modal_channel(self, df: pd.DataFrame, target_ch: str) -> np.ndarray:
        """Strict cross-modal pathway prediction (never uses same-modality features)."""
        x = df[self.cross_modal_cols_[target_ch]].to_numpy(dtype=np.float64)
        return self.cross_modal_models_[target_ch].predict(x)

    def predict_both_pathways(
        self, df: pd.DataFrame, target_ch: str
    ) -> tuple[np.ndarray, np.ndarray]:
        return (
            self.predict_channel(df, target_ch),
            self.predict_cross_modal_channel(df, target_ch),
        )
