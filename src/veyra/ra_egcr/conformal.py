"""Regime-aware heteroscedastic split-conformal calibration for RA-EGCR."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.reconstruction import _other_channel_features, mask_faulty_channels
from veyra.ra_egcr.reconstruction import MultiPathwayReconstructor
from veyra.ra_egcr.regime import MODALITY_SENSORS, SENSOR_MODALITY


class RegimeAwareConformalEstimator:
    """Regime-aware, locally adaptive split-conformal uncertainty estimator.

    - Difficulty model `scale_models_[ch]` is fit on `train` OOF residuals under both
      random neighbor masking and whole-modality masking.
    - Conformal quantiles `regime_quantiles_[(regime_id, ch)]` are calibrated on `val`
      normalized nonconformity scores S(i,j) = |y - y_hat| / max(sigma_hat, eps).
    - Sparse calibration cells (where ceil((n+1)*(1-alpha)) > n) trigger an explicit
      documented conservative fallback (`sparse_fallback=True`) rather than silently
      borrowing an unrelated distribution.
    - Uncertain regime predictions (`max_prob < threshold`) use the conservative max
      quantile across plausible regimes and set `regime_uncertain=True`.
    """

    def __init__(
        self,
        alpha: float = 0.10,
        random_state: int = 20261201,
        mask_prob: float = 0.20,
        n_splits: int = 4,
    ) -> None:
        if not (0.0 < alpha < 1.0):
            raise ValueError(f"alpha must be in (0, 1), got {alpha}")
        self.alpha = alpha
        self.random_state = random_state
        self.mask_prob = mask_prob
        self.n_splits = n_splits

        self.channel_scales_: dict[str, float] = {}
        self.scale_models_: dict[str, HistGradientBoostingRegressor] = {}
        self.feature_cols_: dict[str, list[str]] = {}
        self.sensor_quantiles_: dict[str, float] = {}
        self.regime_quantiles_: dict[tuple[int, str], float] = {}
        self.regime_counts_: dict[tuple[int, str], int] = {}
        self.sparse_cells_: dict[tuple[int, str], bool] = {}
        self.known_regimes_: tuple[int, ...] = ()
        self.raw_calibration_counts_: dict[str, int] = {}
        self.deduplicated_calibration_counts_: dict[str, int] = {}

    @staticmethod
    def min_cell_samples(alpha: float) -> int:
        """Minimum n such that ceil((n+1)*(1-alpha)) <= n."""
        return int(np.ceil((1.0 - alpha) / alpha))

    def _augment_mask(
        self, x_clean: np.ndarray, target_ch: str, rng: np.random.Generator
    ) -> tuple[np.ndarray, np.ndarray]:
        other_chs = [c for c in PHYSICAL_CHANNELS if c != target_ch]
        ch_to_idx = {c: idx for idx, c in enumerate(other_chs)}
        n_suf = len(CYCLE_FEATURE_SUFFIXES)

        x_rand = x_clean.copy()
        for row_i in range(len(x_rand)):
            for ch_j in range(len(other_chs)):
                if rng.random() < self.mask_prob:
                    x_rand[row_i, ch_j * n_suf : (ch_j + 1) * n_suf] = np.nan

        x_mod = x_clean.copy()
        target_mod = SENSOR_MODALITY[target_ch]
        same_mod_others = [c for c in MODALITY_SENSORS[target_mod] if c != target_ch]
        for row_i in range(len(x_mod)):
            for ch in same_mod_others:
                j = ch_to_idx[ch]
                x_mod[row_i, j * n_suf : (j + 1) * n_suf] = np.nan
        return x_rand, x_mod

    def fit_difficulty(
        self,
        train_df: pd.DataFrame,
        channel_scales: dict[str, float],
    ) -> RegimeAwareConformalEstimator:
        self.channel_scales_ = dict(channel_scales)
        healthy = train_df[train_df["fault_type"] == "healthy"].copy()
        groups = healthy["group_id"].to_numpy()
        k = min(self.n_splits, len(np.unique(groups)))
        if k < 2:
            raise ValueError("Need at least 2 distinct healthy groups for OOF difficulty fit.")

        gkf = GroupKFold(n_splits=k)
        rng = np.random.default_rng(self.random_state)
        oof_x: dict[str, list[np.ndarray]] = {ch: [] for ch in PHYSICAL_CHANNELS}
        oof_res: dict[str, list[np.ndarray]] = {ch: [] for ch in PHYSICAL_CHANNELS}

        for fold_idx, (tr_pos, va_pos) in enumerate(gkf.split(healthy, groups=groups)):
            tr_sub = healthy.iloc[tr_pos]
            va_sub = healthy.iloc[va_pos]
            rec = MultiPathwayReconstructor(
                random_state=self.random_state + 100 * fold_idx,
                mask_prob=self.mask_prob,
                max_iter=120,
            ).fit(tr_sub)
            for ch in PHYSICAL_CHANNELS:
                cols = _other_channel_features(ch)
                y_va = va_sub[f"{ch}_mean"].to_numpy(dtype=np.float64)
                valid = np.isfinite(y_va)
                if not valid.any():
                    continue
                x_va_clean = va_sub.iloc[valid][cols].to_numpy(dtype=np.float64)
                x_va_rand, x_va_mod = self._augment_mask(x_va_clean, ch, rng)
                y_va_valid = y_va[valid]

                p_clean = rec.primary_models_[ch].predict(x_va_clean)
                p_rand = rec.primary_models_[ch].predict(x_va_rand)
                p_mod = rec.primary_models_[ch].predict(x_va_mod)

                oof_x[ch].append(np.vstack([x_va_clean, x_va_rand, x_va_mod]))
                oof_res[ch].append(
                    np.concatenate(
                        [
                            np.abs(y_va_valid - p_clean),
                            np.abs(y_va_valid - p_rand),
                            np.abs(y_va_valid - p_mod),
                        ]
                    )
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
        sigma = max(float(self.channel_scales_[target_ch]), 1e-12)
        floor = 0.05 * sigma
        if target_ch not in self.scale_models_:
            return np.full(len(df), sigma, dtype=np.float64)
        eps = 1e-4 * sigma
        x = df[self.feature_cols_[target_ch]].to_numpy(dtype=np.float64)
        log_pred = self.scale_models_[target_ch].predict(x)
        raw_scale = np.exp(np.clip(log_pred, -20.0, 20.0)) - eps
        return np.maximum(raw_scale, floor)

    @staticmethod
    def _finite_sample_quantile(scores: np.ndarray, alpha: float) -> tuple[float, bool]:
        n = len(scores)
        if n == 0:
            return float("nan"), True
        k = int(np.ceil((n + 1) * (1.0 - alpha)))
        if k > n:
            return float(np.max(scores)), True
        sorted_s = np.sort(scores)
        return float(sorted_s[k - 1]), False

    def fit_calibration(
        self,
        reconstructor: MultiPathwayReconstructor,
        val_df: pd.DataFrame,
        clean_features_df: pd.DataFrame,
        channel_scales: dict[str, float],
        regime_ids: np.ndarray,
        include_healthy_masked: bool = False,
        selection_masks: pd.DataFrame | None = None,
        deduplicate_by_parent: bool = True,
    ) -> RegimeAwareConformalEstimator:
        """Calibrate sensor-level and (regime, sensor) conformal quantiles on val_df.

        When `selection_masks` is provided (from a frozen detector), both channel masking
        and calibration-row selection use `selection_masks` rather than ground-truth
        `fault_mask_*`, matching inference. When `deduplicate_by_parent` is True,
        repeated variants sharing `parent_cycle_index` are deduplicated per channel
        (keeping the first occurrence) so duplicate parent cycles do not inflate n(g, j).
        """
        if not self.scale_models_:
            raise RuntimeError("fit_difficulty() must be called before fit_calibration().")
        self.channel_scales_ = dict(channel_scales)
        clean_indexed = clean_features_df.set_index("cycle_index")
        reg_arr = np.asarray(regime_ids, dtype=np.int64)
        unique_regimes = tuple(sorted(int(r) for r in np.unique(reg_arr)))
        self.known_regimes_ = unique_regimes

        if selection_masks is not None:
            mask_df = pd.DataFrame(
                {
                    ch: selection_masks.loc[val_df.index, ch].to_numpy(dtype=np.int64)
                    for ch in PHYSICAL_CHANNELS
                },
                index=val_df.index,
            )
        else:
            mask_df = pd.DataFrame(
                {ch: val_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
                index=val_df.index,
            )
        masked_val = mask_faulty_channels(val_df, mask_df)
        is_healthy_val = (val_df["fault_type"] == "healthy").to_numpy(dtype=bool)
        reg_series = pd.Series(reg_arr, index=val_df.index)

        self.sensor_quantiles_ = {}
        self.regime_quantiles_ = {}
        self.regime_counts_ = {}
        self.sparse_cells_ = {}
        self.raw_calibration_counts_ = {}
        self.deduplicated_calibration_counts_ = {}

        for ch in PHYSICAL_CHANNELS:
            fault_mask = mask_df[ch].to_numpy(dtype=bool)
            if include_healthy_masked and is_healthy_val.any():
                # Mask target_ch on healthy validation cycles to increase calibration sample size
                # without touching test data or duplicating parent cycles.
                cal_mask = fault_mask | is_healthy_val
                cal_df = masked_val.loc[cal_mask].copy()
                ch_cols = [f"{ch}_{suf}" for suf in CYCLE_FEATURE_SUFFIXES]
                cal_df[ch_cols] = np.nan
            else:
                cal_mask = fault_mask
                cal_df = masked_val.loc[cal_mask]

            self.raw_calibration_counts_[ch] = int(len(cal_df))
            if (
                deduplicate_by_parent
                and "parent_cycle_index" in cal_df.columns
                and not cal_df.empty
            ):
                keep_mask = ~cal_df["parent_cycle_index"].duplicated(keep="first")
                cal_df = cal_df.loc[keep_mask]
            self.deduplicated_calibration_counts_[ch] = int(len(cal_df))

            if cal_df.empty:
                self.sensor_quantiles_[ch] = float("inf")
                for g in unique_regimes:
                    self.regime_quantiles_[(g, ch)] = float("inf")
                    self.regime_counts_[(g, ch)] = 0
                    self.sparse_cells_[(g, ch)] = True
                continue

            cal_parents = cal_df["parent_cycle_index"].to_numpy(dtype=np.int64)
            y_true = clean_indexed.loc[cal_parents, f"{ch}_mean"].to_numpy(dtype=np.float64)
            y_pred = reconstructor.predict_channel(cal_df, ch)
            s_hat = self.predict_scale(cal_df, ch)
            scores = np.abs(y_true - y_pred) / s_hat
            cal_regs = reg_series.loc[cal_df.index].to_numpy(dtype=np.int64)

            q_sensor, sensor_sparse = self._finite_sample_quantile(scores, self.alpha)
            if np.isnan(q_sensor):
                q_sensor = 1.0
            self.sensor_quantiles_[ch] = q_sensor

            for g in unique_regimes:
                g_mask = cal_regs == g
                n_g = int(g_mask.sum())
                self.regime_counts_[(g, ch)] = n_g
                if n_g == 0:
                    self.regime_quantiles_[(g, ch)] = q_sensor
                    self.sparse_cells_[(g, ch)] = True
                else:
                    q_g, is_sparse = self._finite_sample_quantile(scores[g_mask], self.alpha)
                    if is_sparse or sensor_sparse:
                        # Conservative fallback: max of cell max and sensor-level quantile
                        self.regime_quantiles_[(g, ch)] = float(max(q_g, q_sensor))
                        self.sparse_cells_[(g, ch)] = True
                    else:
                        self.regime_quantiles_[(g, ch)] = q_g
                        self.sparse_cells_[(g, ch)] = False
        return self

    def predict_intervals(
        self,
        y_pred: np.ndarray,
        target_ch: str,
        feature_df: pd.DataFrame,
        regime_id: np.ndarray,
        regime_probs: np.ndarray | None = None,
        regime_uncertain: np.ndarray | None = None,
        regime_classes: np.ndarray | tuple[int, ...] | list[int] | None = None,
    ) -> dict[str, np.ndarray]:
        """Return lower, upper, half_width, width, scale_pred, q_eff, sparse_fallback."""
        s_hat = self.predict_scale(feature_df, target_ch)
        n = len(y_pred)
        q_eff = np.empty(n, dtype=np.float64)
        sparse_fb = np.zeros(n, dtype=bool)
        reg_arr = np.asarray(regime_id, dtype=np.int64)
        unc_arr = (
            np.asarray(regime_uncertain, dtype=bool)
            if regime_uncertain is not None
            else np.zeros(n, dtype=bool)
        )

        prob_classes: tuple[int, ...] | None = None
        if regime_probs is not None:
            if regime_classes is not None:
                prob_classes = tuple(int(c) for c in regime_classes)
                if len(prob_classes) != regime_probs.shape[1]:
                    raise ValueError(
                        "regime_classes length must match regime_probs.shape[1]."
                    )
            elif regime_probs.shape[1] == len(self.known_regimes_):
                prob_classes = self.known_regimes_
            else:
                raise ValueError(
                    "regime_classes must be provided when regime_probs.shape[1] "
                    "differs from known_regimes_."
                )

        q_sens = self.sensor_quantiles_[target_ch]
        for i in range(n):
            g = int(reg_arr[i])
            if unc_arr[i] and regime_probs is not None and prob_classes:
                plaus = [
                    pg
                    for k, pg in enumerate(prob_classes)
                    if regime_probs[i, k] >= 0.10
                ]
                if not plaus:
                    plaus = list(prob_classes)
                q_eff[i] = max(self.regime_quantiles_.get((pg, target_ch), q_sens) for pg in plaus)
                sparse_fb[i] = any(self.sparse_cells_.get((pg, target_ch), True) for pg in plaus)
            else:
                q_eff[i] = self.regime_quantiles_.get((g, target_ch), q_sens)
                sparse_fb[i] = self.sparse_cells_.get((g, target_ch), True)

        half_width = q_eff * s_hat
        width = 2.0 * half_width
        return {
            "lower": y_pred - half_width,
            "upper": y_pred + half_width,
            "half_width": half_width,
            "width": width,
            "scale_pred": s_hat,
            "q_eff": q_eff,
            "sparse_fallback": sparse_fb,
        }
