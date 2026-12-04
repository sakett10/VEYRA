"""Competing adaptive reconstruction experts, selector, and disagreement handling (P25)."""

from __future__ import annotations

from enum import StrEnum

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.reconstruction import (
    CrossSensorRidgeReconstructor,
    MedianImputerReconstructor,
    mask_faulty_channels,
)
from veyra.ra_egcr.conformal import RegimeAwareConformalEstimator
from veyra.ra_egcr.reconstruction import MultiPathwayReconstructor
from veyra.ra_egcr.regime import MODALITY_SENSORS, SENSOR_MODALITY


class ReconstructionExpert(StrEnum):
    TEMPORAL = "TEMPORAL"
    CROSS_MODAL = "CROSS_MODAL"
    REGIME_CONDITIONED = "REGIME_CONDITIONED"
    STATISTICAL = "STATISTICAL"


class TemporalExpertReconstructor:
    """Strictly causal AR(1) + regime temporal expert fit on train_healthy cycles."""

    def __init__(self, regime_col: str = "cooler") -> None:
        self.regime_col = regime_col
        self.models_: dict[str, Ridge] = {}
        self.channel_medians_: dict[str, float] = {}

    def fit(self, train_healthy_df: pd.DataFrame) -> TemporalExpertReconstructor:
        self.models_ = {}
        self.channel_medians_ = {}
        sort_cols = (
            ["group_id", "cycle_index"]
            if "cycle_index" in train_healthy_df.columns
            else (
                ["group_id", "parent_cycle_index"]
                if "parent_cycle_index" in train_healthy_df.columns
                else ["group_id"]
            )
        )
        ordered = train_healthy_df.sort_values(sort_cols)
        for ch in PHYSICAL_CHANNELS:
            col = f"{ch}_mean"
            self.channel_medians_[ch] = float(np.nanmedian(ordered[col].to_numpy(dtype=np.float64)))
            prev_vals = (
                ordered.groupby("group_id", sort=False)[col].shift(1).to_numpy(dtype=np.float64)
            )
            cur_vals = ordered[col].to_numpy(dtype=np.float64)
            reg_vals = ordered[self.regime_col].to_numpy(dtype=np.float64)
            valid = np.isfinite(prev_vals) & np.isfinite(cur_vals) & np.isfinite(reg_vals)
            x = np.column_stack([prev_vals[valid], reg_vals[valid]])
            y = cur_vals[valid]
            reg = Ridge(alpha=1.0).fit(x, y)
            self.models_[ch] = reg
        return self

    def predict_channel(
        self,
        prev_means: np.ndarray | None,
        regime_id: np.ndarray,
        target_ch: str,
    ) -> np.ndarray:
        n = len(regime_id)
        if prev_means is None:
            return np.full(n, np.nan, dtype=np.float64)
        prev_arr = np.asarray(prev_means, dtype=np.float64)
        reg_arr = np.asarray(regime_id, dtype=np.float64)
        valid = np.isfinite(prev_arr) & np.isfinite(reg_arr)
        out = np.full(n, np.nan, dtype=np.float64)
        if valid.any():
            x = np.column_stack([prev_arr[valid], reg_arr[valid]])
            out[valid] = self.models_[target_ch].predict(x)
        return out


class AdaptiveReconstructionSystem:
    """Manages 4 competing reconstruction experts, val-calibrated selection, and disagreement."""

    def __init__(
        self,
        disagreement_degrade_thresh: float = 2.0,
        disagreement_reject_thresh: float = 15.0,
    ) -> None:
        self.disagreement_degrade_thresh = disagreement_degrade_thresh
        self.disagreement_reject_thresh = disagreement_reject_thresh

        self.temporal_expert_: TemporalExpertReconstructor | None = None
        self.multipathway_: MultiPathwayReconstructor | None = None
        self.statistical_expert_: CrossSensorRidgeReconstructor | None = None
        self.median_baseline_: MedianImputerReconstructor | None = None
        self.selected_expert_same_mod_: dict[str, ReconstructionExpert] = {}
        self.selected_expert_cross_mod_: dict[str, ReconstructionExpert] = {}
        self.val_expert_mae_: dict[tuple[str, str, str], float] = {}

    def fit(
        self,
        train_healthy_df: pd.DataFrame,
        multipathway: MultiPathwayReconstructor,
    ) -> AdaptiveReconstructionSystem:
        self.multipathway_ = multipathway
        self.temporal_expert_ = TemporalExpertReconstructor().fit(train_healthy_df)
        self.statistical_expert_ = CrossSensorRidgeReconstructor().fit(train_healthy_df)
        self.median_baseline_ = MedianImputerReconstructor().fit(train_healthy_df)
        return self

    def calibrate_selector(
        self,
        val_df: pd.DataFrame,
        clean_features_df: pd.DataFrame,
        selection_masks: pd.DataFrame,
        regime_ids: np.ndarray,
        uncertainty: RegimeAwareConformalEstimator,
    ) -> AdaptiveReconstructionSystem:
        """Select best eligible expert per (channel, modality_availability) strictly on val_df."""
        assert self.multipathway_ is not None
        assert self.statistical_expert_ is not None

        clean_indexed = clean_features_df.set_index("cycle_index")
        masked_val = mask_faulty_channels(val_df, selection_masks)
        reg_series = pd.Series(np.asarray(regime_ids, dtype=np.int64), index=val_df.index)

        self.selected_expert_same_mod_ = {}
        self.selected_expert_cross_mod_ = {}
        self.val_expert_mae_ = {}

        for ch in PHYSICAL_CHANNELS:
            sel_m = selection_masks.loc[val_df.index, ch].to_numpy(dtype=bool)
            sub_df = masked_val.loc[sel_m]
            if "parent_cycle_index" in sub_df.columns and not sub_df.empty:
                sub_df = sub_df.loc[~sub_df["parent_cycle_index"].duplicated(keep="first")]

            if sub_df.empty:
                self.selected_expert_same_mod_[ch] = ReconstructionExpert.REGIME_CONDITIONED
                self.selected_expert_cross_mod_[ch] = ReconstructionExpert.CROSS_MODAL
                continue

            yt = clean_indexed.loc[
                sub_df["parent_cycle_index"].to_numpy(dtype=np.int64), f"{ch}_mean"
            ].to_numpy(dtype=np.float64)
            yp_primary, yp_xm = self.multipathway_.predict_both_pathways(sub_df, ch)
            yp_stat = self.statistical_expert_.predict_channel(sub_df, ch)

            # Evaluate under normal (all-available-neighbors) validation context
            sub_regs = reg_series.loc[sub_df.index].to_numpy(dtype=np.int64)
            adequacy = np.array(
                [not uncertainty.sparse_cells_.get((int(g), ch), True) for g in sub_regs],
                dtype=bool,
            )
            candidates_norm = {
                ReconstructionExpert.REGIME_CONDITIONED: yp_primary if adequacy.any() else yp_xm,
                ReconstructionExpert.CROSS_MODAL: yp_xm,
                ReconstructionExpert.STATISTICAL: yp_stat,
            }
            best_norm = ReconstructionExpert.REGIME_CONDITIONED
            reg_mae_norm = float(np.mean(np.abs(yt - yp_primary)))
            self.val_expert_mae_[(ch, "same_mod_avail", str(best_norm))] = reg_mae_norm
            best_mae_norm = reg_mae_norm * 0.95  # require >5% val gain to override RA_EGCR
            for exp_name, preds in candidates_norm.items():
                mae = float(np.mean(np.abs(yt - preds)))
                self.val_expert_mae_[(ch, "same_mod_avail", str(exp_name))] = mae
                if exp_name != best_norm and mae < best_mae_norm:
                    best_mae_norm = mae
                    best_norm = exp_name
            self.selected_expert_same_mod_[ch] = best_norm

            # Evaluate under strict cross-modal context (same-modality peers masked on val)
            target_mod = SENSOR_MODALITY[ch]
            same_peers = [c for c in MODALITY_SENSORS[target_mod] if c != ch]
            if same_peers:
                xm_mask = selection_masks.loc[sub_df.index].copy()
                for peer in same_peers:
                    xm_mask[peer] = 1
                sub_xm = mask_faulty_channels(sub_df, xm_mask)
                yp_p_xm, yp_xm_strict = self.multipathway_.predict_both_pathways(sub_xm, ch)
                yp_stat_xm = self.statistical_expert_.predict_channel(sub_xm, ch)
            else:
                yp_p_xm, yp_xm_strict, yp_stat_xm = yp_primary, yp_xm, yp_stat

            candidates_xm = {
                ReconstructionExpert.REGIME_CONDITIONED: yp_p_xm,
                ReconstructionExpert.CROSS_MODAL: yp_xm_strict,
                ReconstructionExpert.STATISTICAL: yp_stat_xm,
            }
            best_xm = ReconstructionExpert.CROSS_MODAL
            best_mae_xm = float("inf")
            for exp_name, preds in candidates_xm.items():
                mae = float(np.mean(np.abs(yt - preds)))
                self.val_expert_mae_[(ch, "cross_modal_only", str(exp_name))] = mae
                if mae < best_mae_xm:
                    best_mae_xm = mae
                    best_xm = exp_name
            self.selected_expert_cross_mod_[ch] = best_xm

        return self

    def predict_and_select(
        self,
        sub_df: pd.DataFrame,
        target_ch: str,
        regime_id: np.ndarray,
        regime_uncertain: np.ndarray,
        n_healthy_same_modality: np.ndarray,
        half_width: np.ndarray,
        channel_scale: float,
        sparse_fallback: np.ndarray,
        prev_means: np.ndarray | None = None,
    ) -> dict[str, np.ndarray]:
        """Run all eligible experts, select best val-calibrated expert, and score disagreement."""
        assert self.multipathway_ is not None
        assert self.statistical_expert_ is not None
        assert self.temporal_expert_ is not None

        y_reg_cond, y_xm = self.multipathway_.predict_both_pathways(sub_df, target_ch)
        y_stat = self.statistical_expert_.predict_channel(sub_df, target_ch)
        y_temp = self.temporal_expert_.predict_channel(prev_means, regime_id, target_ch)

        n = len(sub_df)
        y_selected = np.empty(n, dtype=np.float64)
        selected_names = np.empty(n, dtype=object)
        disagreement_norm = np.zeros(n, dtype=np.float64)
        disagreement_spread = np.zeros(n, dtype=np.float64)

        sigma = max(float(channel_scale), 1e-12)
        hw_eff = np.maximum(half_width, 0.05 * sigma)

        has_same_peers = len(MODALITY_SENSORS[SENSOR_MODALITY[target_ch]]) > 1
        base_norm_exp = self.selected_expert_same_mod_.get(
            target_ch, ReconstructionExpert.REGIME_CONDITIONED
        )
        base_xm_exp = self.selected_expert_cross_mod_.get(
            target_ch, ReconstructionExpert.CROSS_MODAL
        )

        for i in range(n):
            eligible: dict[ReconstructionExpert, float] = {
                ReconstructionExpert.REGIME_CONDITIONED: float(y_reg_cond[i]),
                ReconstructionExpert.CROSS_MODAL: float(y_xm[i]),
                ReconstructionExpert.STATISTICAL: float(y_stat[i]),
            }
            if np.isfinite(y_temp[i]):
                eligible[ReconstructionExpert.TEMPORAL] = float(y_temp[i])

            same_mod_ok = (not has_same_peers) or (int(n_healthy_same_modality[i]) > 0)
            pref = base_norm_exp if same_mod_ok else base_xm_exp
            if pref not in eligible:
                pref = (
                    ReconstructionExpert.CROSS_MODAL
                    if not same_mod_ok
                    else ReconstructionExpert.STATISTICAL
                )

            y_selected[i] = eligible[pref]
            selected_names[i] = str(pref)

            vals = np.array([v for v in eligible.values() if np.isfinite(v)], dtype=np.float64)
            if len(vals) >= 2:
                spread = float(np.max(vals) - np.min(vals))
                disagreement_spread[i] = spread
                disagreement_norm[i] = spread / float(hw_eff[i])

        disagree_degraded = disagreement_norm > self.disagreement_degrade_thresh
        disagree_reject = disagreement_norm > self.disagreement_reject_thresh

        return {
            "y_selected": y_selected,
            "selected_expert": selected_names,
            "y_temporal": y_temp,
            "y_cross_modal": y_xm,
            "y_regime_conditioned": y_reg_cond,
            "y_statistical": y_stat,
            "disagreement_norm": disagreement_norm,
            "disagreement_spread": disagreement_spread,
            "disagree_degraded": disagree_degraded,
            "disagree_reject": disagree_reject,
        }
