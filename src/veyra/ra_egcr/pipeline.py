"""End-to-end RA-EGCR (Regime-Aware Evidence-Gated Conformal Reconstruction) pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.experimental.consistency_detector import ConsistencyAwareDetector
from veyra.experimental.consistency_features import CrossSensorConsistencyExtractor
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.models.detection import MLSensorFaultDetector
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.models.reconstruction import mask_faulty_channels
from veyra.models.reliability_diagnosis import ReliabilityConditionDiagnoser
from veyra.ra_egcr.conformal import RegimeAwareConformalEstimator
from veyra.ra_egcr.gating import EvidenceGate
from veyra.ra_egcr.reconstruction import MultiPathwayReconstructor
from veyra.ra_egcr.recovery import SequentialRecoveryMonitor
from veyra.ra_egcr.regime import MODALITY_SENSORS, SENSOR_MODALITY, OperatingRegimeEstimator
from veyra.ra_egcr.reliability import DynamicReliabilityEstimator
from veyra.reliability.recovery import SensorState
from veyra.unified_pipeline import DecisionState


@dataclass
class RAEGCRResult:
    """Complete auditable output of RAEGCRPipeline."""

    detector_probs: pd.DataFrame
    detector_masks: pd.DataFrame
    regime_predictions: pd.DataFrame
    reconstructed_means: pd.DataFrame
    cross_modal_means: pd.DataFrame
    gated_reconstructed_means: pd.DataFrame
    fused_means: pd.DataFrame
    reliability_scores: pd.DataFrame
    gate_decisions: pd.DataFrame
    sensor_decision_states: pd.DataFrame
    diagnosis_predictions: pd.DataFrame
    diagnosis_confidence: pd.DataFrame
    diagnosis_abstain: pd.DataFrame
    diagnosis_decision_states: pd.DataFrame
    uncertainty_intervals: dict[str, dict[str, np.ndarray]]
    provenance_records: list[dict[str, Any]]
    detector_thresholds: dict[str, float] = field(default_factory=dict)
    gated_fused_means: pd.DataFrame | None = None
    median_fallback_mask: pd.DataFrame | None = None
    recovery_states: pd.DataFrame | None = None
    holdover_uncertainty_intervals: dict[str, dict[Any, dict[str, float]]] = field(
        default_factory=dict
    )


class RAEGCRPipeline:
    """Regime-Aware Evidence-Gated Conformal Reconstruction (RA-EGCR) pipeline."""

    def __init__(
        self,
        channel_scales: dict[str, float],
        random_state: int = 20261201,
        alpha: float = 0.10,
        min_healthy_sensors: int = 8,
        accept_width_ratio: float = 0.45,
        reject_width_ratio: float = 0.65,
        pathway_agree_thresh: float = 2.0,
        diag_abstain_prob: float = 0.60,
        diag_min_reliability: float = 0.70,
        use_consistency_detector: bool = True,
        cv_splits: int = 4,
        sensor_specific_width_gate: bool = True,
        std_plausibility_margin_sigma: float = 1.0,
    ) -> None:
        self.channel_scales = dict(channel_scales)
        self.random_state = random_state
        self.alpha = alpha
        self.min_healthy_sensors = min_healthy_sensors
        self.accept_width_ratio = accept_width_ratio
        self.reject_width_ratio = reject_width_ratio
        self.pathway_agree_thresh = pathway_agree_thresh
        self.diag_abstain_prob = diag_abstain_prob
        self.diag_min_reliability = diag_min_reliability
        self.use_consistency_detector = use_consistency_detector
        self.cv_splits = cv_splits
        self.sensor_specific_width_gate = sensor_specific_width_gate
        self.std_plausibility_margin_sigma = std_plausibility_margin_sigma

        self.consistency_extractor_: CrossSensorConsistencyExtractor | None = None
        self.detector_: ConsistencyAwareDetector | MLSensorFaultDetector | None = None
        self.regime_estimator_: OperatingRegimeEstimator | None = None
        self.reconstructor_: MultiPathwayReconstructor | None = None
        self.uncertainty_: RegimeAwareConformalEstimator | None = None
        self.gate_: EvidenceGate | None = None
        self.reliability_est_: DynamicReliabilityEstimator | None = None
        self.diagnoser_: ReliabilityConditionDiagnoser | None = None
        self.train_medians_: dict[str, float] = {}
        self.train_std_max_: dict[str, float] = {}
        self.train_std_min_: dict[str, float] = {}
        self.train_rng_min_: dict[str, float] = {}
        self.accept_width_ratios_: dict[str, float] = {}
        self.reject_width_ratios_: dict[str, float] = {}
        self.is_fitted_ = False

    @staticmethod
    def _validate_inputs(df: pd.DataFrame) -> None:
        if df.empty:
            raise ValueError("Input DataFrame must not be empty.")
        if not df.index.is_unique:
            raise ValueError("Input DataFrame must have a unique index.")
        required = [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required physical channel features: {missing[:5]}")

    @staticmethod
    def _has_missingness_cols(df: pd.DataFrame) -> bool:
        return all(
            f"{ch}_{m}" in df.columns for ch in PHYSICAL_CHANNELS for m in MISSINGNESS_FEATURE_NAMES
        )

    def _prepare_detector_df(self, df: pd.DataFrame, cons_df: pd.DataFrame) -> pd.DataFrame:
        if not self.use_consistency_detector:
            return df
        parts = [df]
        if not self._has_missingness_cols(df):
            miss_data: dict[str, np.ndarray] = {}
            for ch in PHYSICAL_CHANNELS:
                is_nan_mask = np.isnan(df[f"{ch}_mean"].to_numpy(dtype=np.float64))
                fallback_vals = np.where(is_nan_mask, 1.0, np.nan)
                for m in MISSINGNESS_FEATURE_NAMES:
                    miss_data[f"{ch}_{m}"] = fallback_vals
            parts.append(pd.DataFrame(miss_data, index=df.index))
        new_cons = [c for c in cons_df.columns if c not in df.columns]
        if new_cons:
            parts.append(cons_df[new_cons])
        return pd.concat(parts, axis=1)

    def _apply_std_plausibility_guard(
        self,
        df: pd.DataFrame,
        probs: pd.DataFrame,
        masks: pd.DataFrame,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Flag OOD cycle variance (excessive noise, conditional freeze/clipping)."""
        if not self.train_std_max_ and not self.train_std_min_:
            return probs, masks
        out_probs = probs.copy()
        out_masks = masks.copy()
        for ch in PHYSICAL_CHANNELS:
            std_col = f"{ch}_std"
            if std_col not in df.columns:
                continue
            std_vals = df[std_col].to_numpy(dtype=np.float64)
            sigma = max(float(self.channel_scales[ch]), 1e-12)

            if ch in self.train_std_max_:
                thresh_std = self.train_std_max_[ch] + self.std_plausibility_margin_sigma * sigma
                hi_flagged = np.isfinite(std_vals) & (std_vals > thresh_std)
                if hi_flagged.any():
                    excess = (std_vals[hi_flagged] - self.train_std_max_[ch]) / sigma
                    p_std = np.clip(
                        0.50 + 0.25 * (excess - self.std_plausibility_margin_sigma), 0.50, 0.999
                    )
                    p_cur = out_probs.loc[df.index[hi_flagged], ch].to_numpy(dtype=np.float64)
                    out_probs.loc[df.index[hi_flagged], ch] = np.maximum(p_cur, p_std)
                    out_masks.loc[df.index[hi_flagged], ch] = 1

            # Conditional low-variance freeze/clipping guard:
            # Only applies to channels that are never zero-variance in train_healthy (excludes PS4)
            # AND only when at least one cross-modal channel shows active dynamics.
            min_col, max_col = f"{ch}_min", f"{ch}_max"
            if (
                ch in self.train_std_min_
                and self.train_std_min_[ch] > 1e-4
                and ch in self.train_rng_min_
                and min_col in df.columns
                and max_col in df.columns
            ):
                rng_vals = df[max_col].to_numpy(dtype=np.float64) - df[min_col].to_numpy(
                    dtype=np.float64
                )
                xm_std_cols = [
                    f"{c}_std"
                    for c in PHYSICAL_CHANNELS
                    if SENSOR_MODALITY[c] != SENSOR_MODALITY[ch] and f"{c}_std" in df.columns
                ]
                if xm_std_cols:
                    xm_active = (
                        np.nan_to_num(df[xm_std_cols].to_numpy(dtype=np.float64), nan=0.0) > 1e-6
                    ).any(axis=1)
                else:
                    xm_active = np.ones(len(df), dtype=bool)
                lo_flagged = (
                    np.isfinite(std_vals)
                    & np.isfinite(rng_vals)
                    & xm_active
                    & (std_vals < 0.50 * self.train_std_min_[ch])
                    & (rng_vals < 0.50 * self.train_rng_min_[ch])
                )
                if lo_flagged.any():
                    ratio = std_vals[lo_flagged] / max(self.train_std_min_[ch], 1e-12)
                    p_low = np.clip(0.95 - 0.80 * ratio, 0.55, 0.999)
                    p_cur = out_probs.loc[df.index[lo_flagged], ch].to_numpy(dtype=np.float64)
                    out_probs.loc[df.index[lo_flagged], ch] = np.maximum(p_cur, p_low)
                    out_masks.loc[df.index[lo_flagged], ch] = 1
        return out_probs, out_masks

    @staticmethod
    def _donor_counts(
        masks: pd.DataFrame, target_ch: str
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        n_healthy_total = (len(PHYSICAL_CHANNELS) - masks.sum(axis=1)).to_numpy(dtype=np.int64)
        ch_faulty = masks[target_ch].to_numpy(dtype=np.int64)
        n_neighbors = n_healthy_total - (1 - ch_faulty)

        target_mod = SENSOR_MODALITY[target_ch]
        same_peers = [c for c in MODALITY_SENSORS[target_mod] if c != target_ch]
        if same_peers:
            n_same = (len(same_peers) - masks[same_peers].sum(axis=1)).to_numpy(dtype=np.int64)
        else:
            n_same = np.zeros(len(masks), dtype=np.int64)

        xm_peers = [c for c in PHYSICAL_CHANNELS if SENSOR_MODALITY[c] != target_mod]
        n_xm = (len(xm_peers) - masks[xm_peers].sum(axis=1)).to_numpy(dtype=np.int64)
        return n_neighbors, n_same, n_xm

    def _fuse_and_gate(
        self,
        df: pd.DataFrame,
        probs: pd.DataFrame,
        masks: pd.DataFrame,
        masked_inputs: pd.DataFrame,
        regime_info: dict[str, np.ndarray],
        reconstructor: MultiPathwayReconstructor,
    ) -> tuple[
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        dict[str, dict[str, np.ndarray]],
    ]:
        assert self.uncertainty_ is not None
        assert self.gate_ is not None
        assert self.reliability_est_ is not None

        rec_means = pd.DataFrame(index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=np.float64)
        xm_means = pd.DataFrame(index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=np.float64)
        gated_rec = pd.DataFrame(
            np.nan, index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=np.float64
        )
        gated_fused = pd.DataFrame(
            np.nan, index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=np.float64
        )
        fused = pd.DataFrame(index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=np.float64)
        fallback_mask = pd.DataFrame(
            False, index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=bool
        )
        rel = pd.DataFrame(0.0, index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=np.float64)
        gate_df = pd.DataFrame(
            "OBSERVED", index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=object
        )
        states = pd.DataFrame(
            DecisionState.SUPPORTED,
            index=df.index,
            columns=list(PHYSICAL_CHANNELS),
            dtype=object,
        )
        iv_by_ch: dict[str, dict[str, np.ndarray]] = {}

        reg_id = regime_info["regime_id"]
        reg_probs = regime_info["probs"]
        reg_unc = regime_info["uncertain"]
        reg_ent = regime_info["entropy"]

        for ch in PHYSICAL_CHANNELS:
            obs = df[f"{ch}_mean"].to_numpy(dtype=np.float64).copy()
            obs_finite = np.isfinite(obs)
            p_ch = probs[ch].to_numpy(dtype=np.float64)
            is_faulty = masks[ch].to_numpy(dtype=bool)

            rec_col = obs.copy()
            xm_col = obs.copy()
            fused_col = obs.copy()
            gated_fused_col = np.where(obs_finite, obs, np.nan)
            fb_col = np.zeros(len(df), dtype=bool)

            obs_rel = self.reliability_est_.score_observed(p_ch, obs_finite, reg_ent)
            rel[ch] = obs_rel

            missing_unflagged = (~is_faulty) & (~obs_finite)
            if missing_unflagged.any():
                m_idx = df.index[missing_unflagged]
                states.loc[m_idx, ch] = DecisionState.INSUFFICIENT_EVIDENCE
                gate_df.loc[m_idx, ch] = "MISSING_UNFLAGGED"
                fused_col[missing_unflagged] = self.train_medians_[ch]
                gated_fused_col[missing_unflagged] = np.nan
                fb_col[missing_unflagged] = True

            if is_faulty.any():
                sub_df = masked_inputs.loc[is_faulty]
                y_p, y_xm = reconstructor.predict_both_pathways(sub_df, ch)
                iv = self.uncertainty_.predict_intervals(
                    y_p,
                    ch,
                    sub_df,
                    regime_id=reg_id[is_faulty],
                    regime_probs=reg_probs[is_faulty],
                    regime_uncertain=reg_unc[is_faulty],
                    regime_classes=regime_info.get("classes"),
                )
                n_neigh, n_same, n_xm = self._donor_counts(masks.loc[is_faulty], ch)
                gate_out = self.gate_.evaluate(
                    target_ch=ch,
                    y_primary=y_p,
                    y_cross_modal=y_xm,
                    interval_width=iv["width"],
                    channel_scale=self.channel_scales[ch],
                    train_bounds=reconstructor.train_bounds_[ch],
                    n_healthy_neighbors=n_neigh,
                    n_healthy_same_modality=n_same,
                    n_healthy_cross_modal=n_xm,
                    sparse_fallback=iv["sparse_fallback"],
                    regime_uncertain=reg_unc[is_faulty],
                )
                iv["abstain"] = gate_out["reject"]
                iv["gate_decision"] = gate_out["decision"]
                iv["path_discrepancy"] = gate_out["path_discrepancy"]
                iv["y_cross_modal"] = y_xm
                iv_by_ch[ch] = iv

                rec_col[is_faulty] = y_p
                xm_col[is_faulty] = y_xm

                rec_rel = self.reliability_est_.score_reconstructed(
                    target_ch=ch,
                    gate_decisions=gate_out["decision"],
                    norm_width=gate_out["norm_width"],
                    n_healthy_same_modality=n_same,
                    regime_entropy=reg_ent[is_faulty],
                )
                f_idx = df.index[is_faulty]
                rel.loc[f_idx, ch] = rec_rel
                gate_df.loc[f_idx, ch] = gate_out["decision"]

                acc_mask = gate_out["accept"]
                deg_mask = gate_out["degraded"]
                rej_mask = gate_out["reject"]

                gated_vals = np.where(rej_mask, np.nan, y_p)
                gated_rec.loc[f_idx, ch] = gated_vals

                gated_fused_col[is_faulty] = gated_vals
                fb_col[is_faulty] = rej_mask

                fused_faulty = np.where(rej_mask, self.train_medians_[ch], y_p)
                fused_col[is_faulty] = fused_faulty

                if acc_mask.any():
                    states.loc[f_idx[acc_mask], ch] = DecisionState.SUPPORTED_WITH_UNCERTAINTY
                if deg_mask.any():
                    states.loc[f_idx[deg_mask], ch] = DecisionState.SUPPORTED_WITH_UNCERTAINTY
                if rej_mask.any():
                    states.loc[f_idx[rej_mask], ch] = DecisionState.RECONSTRUCTION_REJECTED

            rec_means[ch] = rec_col
            xm_means[ch] = xm_col
            fused[ch] = fused_col
            gated_fused[ch] = gated_fused_col
            fallback_mask[ch] = fb_col

        return (
            rec_means,
            xm_means,
            gated_rec,
            gated_fused,
            fused,
            fallback_mask,
            rel,
            gate_df,
            states,
            iv_by_ch,
        )

    def fit(
        self,
        train_df: pd.DataFrame,
        val_df: pd.DataFrame,
        clean_features_df: pd.DataFrame,
        calibrate_thresholds: bool = True,
        include_healthy_val_calibration: bool = False,
    ) -> RAEGCRPipeline:
        """Fit all stages strictly on train_df and calibrate on val_df (test never touched)."""
        self.is_fitted_ = False
        self._validate_inputs(train_df)
        self._validate_inputs(val_df)
        train_healthy = train_df[train_df["fault_type"] == "healthy"].copy()
        if train_healthy.empty:
            raise ValueError("train_df must contain at least one healthy row.")

        self.train_medians_ = {
            ch: float(np.nanmedian(train_healthy[f"{ch}_mean"].to_numpy(dtype=np.float64)))
            for ch in PHYSICAL_CHANNELS
        }
        self.train_std_max_ = {
            ch: float(np.nanmax(train_healthy[f"{ch}_std"].to_numpy(dtype=np.float64)))
            for ch in PHYSICAL_CHANNELS
            if np.isfinite(train_healthy[f"{ch}_std"].to_numpy(dtype=np.float64)).any()
        }
        self.train_std_min_ = {
            ch: float(np.nanmin(train_healthy[f"{ch}_std"].to_numpy(dtype=np.float64)))
            for ch in PHYSICAL_CHANNELS
            if np.isfinite(train_healthy[f"{ch}_std"].to_numpy(dtype=np.float64)).any()
        }
        self.train_rng_min_ = {
            ch: float(
                np.nanmin(
                    train_healthy[f"{ch}_max"].to_numpy(dtype=np.float64)
                    - train_healthy[f"{ch}_min"].to_numpy(dtype=np.float64)
                )
            )
            for ch in PHYSICAL_CHANNELS
            if np.isfinite(train_healthy[f"{ch}_max"].to_numpy(dtype=np.float64)).any()
        }

        self.consistency_extractor_ = CrossSensorConsistencyExtractor(
            channel_scales=self.channel_scales,
            random_state=self.random_state,
            n_splits=self.cv_splits,
        )
        tr_cons = self.consistency_extractor_.fit_transform_train(train_df)
        va_cons = self.consistency_extractor_.transform(val_df)

        tr_det_df = self._prepare_detector_df(train_df, tr_cons)
        va_det_df = self._prepare_detector_df(val_df, va_cons)
        if self.use_consistency_detector:
            self.detector_ = ConsistencyAwareDetector(random_state=self.random_state).fit(tr_det_df)
            if calibrate_thresholds:
                self.detector_.calibrate_thresholds(va_det_df)
        else:
            self.detector_ = MLSensorFaultDetector(random_state=self.random_state).fit(tr_det_df)

        self.regime_estimator_ = OperatingRegimeEstimator(
            regime_col="cooler",
            random_state=self.random_state,
            mask_prob=0.20,
        ).fit(train_df)

        self.reconstructor_ = MultiPathwayReconstructor(
            random_state=self.random_state,
            mask_prob=0.20,
        ).fit(train_healthy)

        self.uncertainty_ = RegimeAwareConformalEstimator(
            alpha=self.alpha,
            random_state=self.random_state,
            mask_prob=0.20,
            n_splits=self.cv_splits,
        )
        self.uncertainty_.fit_difficulty(train_df, self.channel_scales)

        va_probs = self.detector_.predict_proba(va_det_df)
        va_masks = self.detector_.predict(va_det_df)
        _, va_masks = self._apply_std_plausibility_guard(val_df, va_probs, va_masks)
        va_masked = mask_faulty_channels(val_df, va_masks)
        va_regime = self.regime_estimator_.predict_regime(va_masked)
        self.uncertainty_.fit_calibration(
            self.reconstructor_,
            val_df,
            clean_features_df,
            self.channel_scales,
            regime_ids=va_regime["regime_id"],
            include_healthy_masked=include_healthy_val_calibration,
            selection_masks=va_masks,
            deduplicate_by_parent=True,
        )

        self.accept_width_ratios_ = {}
        self.reject_width_ratios_ = {}
        if self.sensor_specific_width_gate:
            for ch in PHYSICAL_CHANNELS:
                pm = va_masks[ch].to_numpy(dtype=bool)
                if pm.sum() >= 5:
                    sub_v = va_masked.loc[pm]
                    yp_v = self.reconstructor_.predict_channel(sub_v, ch)
                    iv_v = self.uncertainty_.predict_intervals(
                        yp_v,
                        ch,
                        sub_v,
                        regime_id=va_regime["regime_id"][pm],
                        regime_probs=va_regime["probs"][pm],
                        regime_uncertain=va_regime["uncertain"][pm],
                        regime_classes=va_regime.get("classes"),
                    )
                    nw_v = iv_v["width"] / max(float(self.channel_scales[ch]), 1e-12)
                    acc_ch = float(np.clip(np.quantile(nw_v, 0.75), self.accept_width_ratio, 1.00))
                    rej_ch = float(
                        np.clip(
                            max(self.reject_width_ratio, np.quantile(nw_v, 0.90) * 1.10),
                            acc_ch + 0.10,
                            1.50,
                        )
                    )
                    self.accept_width_ratios_[ch] = acc_ch
                    self.reject_width_ratios_[ch] = rej_ch
                else:
                    self.accept_width_ratios_[ch] = self.accept_width_ratio
                    self.reject_width_ratios_[ch] = self.reject_width_ratio

        self.gate_ = EvidenceGate(
            min_healthy_sensors=self.min_healthy_sensors,
            accept_width_ratio=self.accept_width_ratio,
            reject_width_ratio=self.reject_width_ratio,
            pathway_agree_thresh=self.pathway_agree_thresh,
            accept_width_ratios=self.accept_width_ratios_ or None,
            reject_width_ratios=self.reject_width_ratios_ or None,
        )
        self.reliability_est_ = DynamicReliabilityEstimator(
            reject_width_ratio=self.reject_width_ratio,
            reject_width_ratios=self.reject_width_ratios_ or None,
        )

        # Group-aware OOF features on train_df to train diagnoser without circularity
        gkf = GroupKFold(n_splits=min(self.cv_splits, len(np.unique(train_df["group_id"]))))
        groups = train_df["group_id"].to_numpy()
        oof_fused, oof_rel, oof_masks = [], [], []
        for f_idx, (tr_pos, va_pos) in enumerate(gkf.split(train_df, groups=groups)):
            tr_sub = tr_det_df.iloc[tr_pos]
            va_sub = tr_det_df.iloc[va_pos]
            tr_h = tr_sub[tr_sub["fault_type"] == "healthy"]
            if self.use_consistency_detector:
                f_det: Any = ConsistencyAwareDetector(
                    random_state=self.random_state + 100 * f_idx
                ).fit(tr_sub)
            else:
                f_det = MLSensorFaultDetector(random_state=self.random_state + 100 * f_idx).fit(
                    tr_sub
                )
            f_rec = MultiPathwayReconstructor(
                random_state=self.random_state + 100 * f_idx,
                mask_prob=0.20,
                max_iter=120,
            ).fit(tr_h)
            f_probs = f_det.predict_proba(va_sub)
            f_masks = f_det.predict(va_sub)
            f_masked = mask_faulty_channels(va_sub, f_masks)
            f_reg = self.regime_estimator_.predict_regime(f_masked)
            _, _, _, f_gated_fused, _, _, f_rel, _, _, _ = self._fuse_and_gate(
                va_sub, f_probs, f_masks, f_masked, f_reg, f_rec
            )
            oof_fused.append(f_gated_fused)
            oof_rel.append(f_rel)
            oof_masks.append(f_masks)

        self.diagnoser_ = ReliabilityConditionDiagnoser(
            random_state=self.random_state,
            abstain_prob_thresh=self.diag_abstain_prob,
            min_mean_reliability=self.diag_min_reliability,
        ).fit(
            train_df,
            fused_means=pd.concat(oof_fused).loc[train_df.index],
            reliability_scores=pd.concat(oof_rel).loc[train_df.index],
            fault_masks=pd.concat(oof_masks).loc[train_df.index],
        )
        self.is_fitted_ = True
        return self

    def _compute_diagnosis_outputs(
        self,
        df: pd.DataFrame,
        gated_fused_means: pd.DataFrame,
        fallback_mask: pd.DataFrame,
        rel_scores: pd.DataFrame,
        masks: pd.DataFrame,
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Run reliability-weighted diagnosis and enforce fallback/outage abstention."""
        assert self.diagnoser_ is not None
        diag_preds, diag_confs, diag_abstain = self.diagnoser_.predict_with_confidence(
            df,
            fused_means=gated_fused_means,
            reliability_scores=rel_scores,
            fault_masks=masks,
        )
        diag_states = pd.DataFrame(index=df.index, columns=list(EQUIPMENT_TARGETS), dtype=object)
        mean_rel = rel_scores.mean(axis=1).to_numpy(dtype=np.float64)
        usable_arr = (~fallback_mask).to_numpy(dtype=bool)
        n_usable_ch = usable_arr.sum(axis=1)
        ch_mods = [SENSOR_MODALITY[ch] for ch in PHYSICAL_CHANNELS]
        n_usable_mods = np.array(
            [len({ch_mods[j] for j in range(len(ch_mods)) if row_u[j]}) for row_u in usable_arr],
            dtype=np.int64,
        )
        insuff_diag = (n_usable_ch < self.min_healthy_sensors) | (n_usable_mods < 3)
        has_fallback = fallback_mask.any(axis=1).to_numpy(dtype=bool)
        for target in EQUIPMENT_TARGETS:
            abst = diag_abstain[target].to_numpy(dtype=bool) | insuff_diag
            diag_abstain[target] = abst
            uncert = (~abst) & ((mean_rel < 0.90) | has_fallback)
            diag_states[target] = np.where(
                abst,
                DecisionState.INSUFFICIENT_EVIDENCE,
                np.where(uncert, DecisionState.SUPPORTED_WITH_UNCERTAINTY, DecisionState.SUPPORTED),
            )
        return diag_preds, diag_confs, diag_abstain, diag_states

    def run(self, df: pd.DataFrame, include_provenance: bool = True) -> RAEGCRResult:
        if (
            not self.is_fitted_
            or self.consistency_extractor_ is None
            or self.detector_ is None
            or self.regime_estimator_ is None
            or self.reconstructor_ is None
            or self.uncertainty_ is None
            or self.gate_ is None
            or self.reliability_est_ is None
            or self.diagnoser_ is None
        ):
            raise RuntimeError("RAEGCRPipeline must be fitted before calling run().")
        self._validate_inputs(df)

        cons_df = self.consistency_extractor_.transform(df)
        det_df = self._prepare_detector_df(df, cons_df)
        probs = self.detector_.predict_proba(det_df)
        masks = self.detector_.predict(det_df)
        probs, masks = self._apply_std_plausibility_guard(df, probs, masks)
        masked_inputs = mask_faulty_channels(df, masks)
        reg_info = self.regime_estimator_.predict_regime(masked_inputs)

        reg_df = pd.DataFrame(
            {
                "regime_id": reg_info["regime_id"],
                "regime_max_prob": reg_info["max_prob"],
                "regime_entropy": reg_info["entropy"],
                "regime_uncertain": reg_info["uncertain"],
            },
            index=df.index,
        )

        (
            rec_means,
            xm_means,
            gated_rec,
            gated_fused_means,
            fused_means,
            fallback_mask,
            rel_scores,
            gate_df,
            sensor_states,
            iv_by_ch,
        ) = self._fuse_and_gate(df, probs, masks, masked_inputs, reg_info, self.reconstructor_)

        diag_preds, diag_confs, diag_abstain, diag_states = self._compute_diagnosis_outputs(
            df,
            gated_fused_means=gated_fused_means,
            fallback_mask=fallback_mask,
            rel_scores=rel_scores,
            masks=masks,
        )

        det_thresholds = (
            dict(self.detector_.thresholds_)
            if hasattr(self.detector_, "thresholds_")
            else {
                ch: float(getattr(self.detector_, "threshold", 0.50)) for ch in PHYSICAL_CHANNELS
            }
        )

        records: list[dict[str, Any]] = []
        if include_provenance:
            chs = tuple(PHYSICAL_CHANNELS)
            n_rows = len(df)
            n_chs = len(chs)
            cyc_arr = (
                df["parent_cycle_index"].to_numpy(dtype=np.int64)
                if "parent_cycle_index" in df.columns
                else np.arange(n_rows, dtype=np.int64)
            )
            masks_arr = masks.loc[:, chs].to_numpy(dtype=np.int8)
            obs_arr = df.loc[:, [f"{ch}_mean" for ch in chs]].to_numpy(dtype=np.float64)
            obs_ok_arr = np.isfinite(obs_arr)
            probs_arr = probs.loc[:, chs].to_numpy(dtype=np.float64)
            rel_arr = rel_scores.loc[:, chs].to_numpy(dtype=np.float64)
            fused_arr = fused_means.loc[:, chs].to_numpy(dtype=np.float64)
            gated_fused_arr = gated_fused_means.loc[:, chs].to_numpy(dtype=np.float64)
            fb_arr = fallback_mask.loc[:, chs].to_numpy(dtype=bool)
            gate_arr = gate_df.loc[:, chs].to_numpy(dtype=object)
            state_arr = sensor_states.loc[:, chs].to_numpy(dtype=object)
            reg_id_arr = reg_info["regime_id"]
            reg_prob_arr = reg_info["max_prob"]
            thresh_arr = tuple(float(det_thresholds[ch]) for ch in chs)
            rec_name = self.reconstructor_.name

            # Monotonic per-channel cursor into iv_by_ch[ch] arrays (O(1), zero index hash lookups)
            faulty_cursor = [0] * n_chs
            iv_packed: list[tuple[np.ndarray, ...] | None] = []
            for ch in chs:
                iv = iv_by_ch.get(ch)
                if iv is not None:
                    iv_packed.append(
                        (
                            iv["lower"],
                            iv["upper"],
                            iv["half_width"],
                            iv["q_eff"],
                            iv["sparse_fallback"],
                            iv["path_discrepancy"],
                            iv["abstain"],
                        )
                    )
                else:
                    iv_packed.append(None)

            for pos in range(n_rows):
                m_row = masks_arr[pos]
                healthy_chs = [chs[j] for j in range(n_chs) if m_row[j] == 0]
                cyc_val = int(cyc_arr[pos])
                r_id = int(reg_id_arr[pos])
                r_prob = float(reg_prob_arr[pos])
                for ch_i in range(n_chs):
                    ch = chs[ch_i]
                    is_f = m_row[ch_i] == 1
                    obs_val = float(obs_arr[pos, ch_i])
                    obs_ok = bool(obs_ok_arr[pos, ch_i])
                    g_dec = str(gate_arr[pos, ch_i])
                    st_val = str(state_arr[pos, ch_i])
                    pred_unc = None
                    if is_f:
                        k_pos = faulty_cursor[ch_i]
                        faulty_cursor[ch_i] = k_pos + 1
                        iv_t = iv_packed[ch_i]
                        assert iv_t is not None
                        pred_unc = {
                            "lower": float(iv_t[0][k_pos]),
                            "upper": float(iv_t[1][k_pos]),
                            "half_width": float(iv_t[2][k_pos]),
                            "q_eff": float(iv_t[3][k_pos]),
                            "sparse_fallback": bool(iv_t[4][k_pos]),
                            "pathway_discrepancy": float(iv_t[5][k_pos]),
                            "abstain": bool(iv_t[6][k_pos]),
                        }
                        h_state = "FAULTY"
                        m_status = "REJECTED" if g_dec == "REJECT" else "RECONSTRUCTED"
                        is_inf = True
                        contrib = [s for s in healthy_chs if s != ch]
                        rec_method = (
                            "rejected_train_median_fallback" if g_dec == "REJECT" else rec_name
                        )
                        val_status = "REJECTED" if g_dec == "REJECT" else f"RECONSTRUCTED_{g_dec}"
                        val_lifecycle = "REJECTED" if g_dec == "REJECT" else "RECONSTRUCTED"
                    elif not obs_ok:
                        h_state = "MISSING_UNFLAGGED"
                        m_status = "MISSING_FALLBACK"
                        is_inf = True
                        contrib = []
                        rec_method = "train_median_fallback"
                        val_status = "INSUFFICIENT_EVIDENCE"
                        val_lifecycle = "UNAVAILABLE"
                    else:
                        h_state = "HEALTHY"
                        m_status = "OBSERVED"
                        is_inf = False
                        contrib = [ch]
                        rec_method = "direct_observation"
                        val_status = "DIRECT_OBSERVATION"
                        val_lifecycle = "OBSERVED"
                    gf_val = float(gated_fused_arr[pos, ch_i])
                    is_fb = bool(fb_arr[pos, ch_i])
                    records.append(
                        {
                            "cycle_index": cyc_val,
                            "sensor": ch,
                            "regime_id": r_id,
                            "regime_max_prob": r_prob,
                            "health_state": h_state,
                            "measurement_status": m_status,
                            "value_lifecycle": val_lifecycle,
                            "median_fallback_used": is_fb,
                            "accepted_value": (
                                gf_val if (not is_fb and np.isfinite(gf_val)) else None
                            ),
                            "gate_decision": g_dec,
                            "decision_state": st_val,
                            "is_inferred": is_inf,
                            "anomaly_score": float(probs_arr[pos, ch_i]),
                            "detector_threshold": thresh_arr[ch_i],
                            "reliability_score": float(rel_arr[pos, ch_i]),
                            "observed_mean": obs_val,
                            "fused_mean": float(fused_arr[pos, ch_i]),
                            "contributing_sensors": contrib,
                            "reconstruction_method": rec_method,
                            "prediction_uncertainty": pred_unc,
                            "validation_status": val_status,
                        }
                    )

        return RAEGCRResult(
            detector_probs=probs,
            detector_masks=masks,
            regime_predictions=reg_df,
            reconstructed_means=rec_means,
            cross_modal_means=xm_means,
            gated_reconstructed_means=gated_rec,
            fused_means=fused_means,
            reliability_scores=rel_scores,
            gate_decisions=gate_df,
            sensor_decision_states=sensor_states,
            diagnosis_predictions=diag_preds,
            diagnosis_confidence=diag_confs,
            diagnosis_abstain=diag_abstain,
            diagnosis_decision_states=diag_states,
            uncertainty_intervals=iv_by_ch,
            provenance_records=records,
            detector_thresholds=det_thresholds,
            gated_fused_means=gated_fused_means,
            median_fallback_mask=fallback_mask,
        )

    def run_sequence(
        self,
        df: pd.DataFrame,
        monitor: SequentialRecoveryMonitor | None = None,
    ) -> tuple[RAEGCRResult, pd.DataFrame]:
        res = self.run(df, include_provenance=True)
        if (
            self.reconstructor_ is None
            or self.uncertainty_ is None
            or self.regime_estimator_ is None
            or self.gate_ is None
        ):
            raise RuntimeError("RAEGCRPipeline must be fitted before run_sequence().")
        mon = monitor or SequentialRecoveryMonitor()

        states = {ch: SensorState.HEALTHY for ch in PHYSICAL_CHANNELS}
        streaks = {ch: 0 for ch in PHYSICAL_CHANNELS}
        ewmas = {ch: 0.0 for ch in PHYSICAL_CHANNELS}
        attempts = {ch: 0 for ch in PHYSICAL_CHANNELS}

        masked_inputs = mask_faulty_channels(df, res.detector_masks)
        reg_info = self.regime_estimator_.predict_regime(masked_inputs)

        rec_by_ch: dict[str, np.ndarray] = {}
        hw_by_ch: dict[str, np.ndarray] = {}
        rej_by_ch: dict[str, np.ndarray] = {}
        for ch in PHYSICAL_CHANNELS:
            y_p, y_xm = self.reconstructor_.predict_both_pathways(masked_inputs, ch)
            iv = self.uncertainty_.predict_intervals(
                y_p,
                ch,
                masked_inputs,
                regime_id=reg_info["regime_id"],
                regime_probs=reg_info["probs"],
                regime_uncertain=reg_info["uncertain"],
                regime_classes=reg_info.get("classes"),
            )
            n_neigh, n_same, n_xm = self._donor_counts(res.detector_masks, ch)
            gate_out = self.gate_.evaluate(
                target_ch=ch,
                y_primary=y_p,
                y_cross_modal=y_xm,
                interval_width=iv["width"],
                channel_scale=self.channel_scales[ch],
                train_bounds=self.reconstructor_.train_bounds_[ch],
                n_healthy_neighbors=n_neigh,
                n_healthy_same_modality=n_same,
                n_healthy_cross_modal=n_xm,
                sparse_fallback=iv["sparse_fallback"],
                regime_uncertain=reg_info["uncertain"],
            )
            rec_by_ch[ch] = y_p
            hw_by_ch[ch] = iv["half_width"]
            rej_by_ch[ch] = gate_out["reject"]

        chs = tuple(PHYSICAL_CHANNELS)
        n_ch = len(chs)
        n_rows = len(df)
        obs_arr = df.loc[:, [f"{ch}_mean" for ch in chs]].to_numpy(dtype=np.float64)
        probs_arr = res.detector_probs.loc[:, chs].to_numpy(dtype=np.float64)
        rec_mat = [rec_by_ch[ch] for ch in chs]
        hw_mat = [hw_by_ch[ch] for ch in chs]
        rej_mat = [rej_by_ch[ch] for ch in chs]
        base_masks_arr = res.detector_masks.loc[:, chs].to_numpy(dtype=np.int8)
        min_healthy = int(getattr(self.gate_, "min_healthy_sensors", 8))

        dec_state_arr = res.sensor_decision_states.loc[:, chs].to_numpy(dtype=object).copy()
        rec_state_arr = np.empty((n_rows, n_ch), dtype=object)
        holdover_quar = np.zeros((n_rows, n_ch), dtype=bool)
        holdover_iv: dict[str, dict[Any, dict[str, float]]] = {}
        trace_rows: list[dict[str, Any]] = []

        eff_masks_full = res.detector_masks.copy()
        grec_rows: dict[Any, pd.Series] = {}
        gfused_rows: dict[Any, pd.Series] = {}
        fused_rows: dict[Any, pd.Series] = {}
        fb_rows: dict[Any, pd.Series] = {}
        rel_rows: dict[Any, pd.Series] = {}
        gate_rows: dict[Any, pd.Series] = {}

        for pos in range(n_rows):
            row_idx = df.index[pos]
            holdover_row = np.array(
                [
                    states[ch]
                    in (SensorState.QUARANTINED, SensorState.MISSING, SensorState.RECOVERING)
                    and base_masks_arr[pos, ch_i] == 0
                    for ch_i, ch in enumerate(chs)
                ],
                dtype=bool,
            )

            # Evaluate holdover rows causally under eff_masks so returning/quarantined channels
            # cannot leak unverified values into peer reconstructions or recovery validation.
            row_rec = [float(rec_mat[ch_i][pos]) for ch_i in range(n_ch)]
            row_hw = [float(hw_mat[ch_i][pos]) for ch_i in range(n_ch)]
            row_rej = [bool(rej_mat[ch_i][pos]) for ch_i in range(n_ch)]
            if holdover_row.any():
                holdover_quar[pos] = holdover_row
                row_df = df.iloc[[pos]]
                row_probs = res.detector_probs.iloc[[pos]]
                row_eff = res.detector_masks.iloc[[pos]].copy()
                for ch_i, ch in enumerate(chs):
                    if holdover_row[ch_i]:
                        row_eff.loc[row_idx, ch] = 1
                eff_masks_full.loc[row_idx, :] = row_eff.loc[row_idx, :]
                row_masked = mask_faulty_channels(row_df, row_eff)
                row_reg = self.regime_estimator_.predict_regime(row_masked)
                (
                    r_rec,
                    _,
                    r_grec,
                    r_gfused,
                    r_fused,
                    r_fb,
                    r_rel,
                    r_gate,
                    _,
                    r_iv,
                ) = self._fuse_and_gate(
                    row_df, row_probs, row_eff, row_masked, row_reg, self.reconstructor_
                )
                grec_rows[row_idx] = r_grec.loc[row_idx]
                gfused_rows[row_idx] = r_gfused.loc[row_idx]
                fused_rows[row_idx] = r_fused.loc[row_idx]
                fb_rows[row_idx] = r_fb.loc[row_idx]
                rel_rows[row_idx] = r_rel.loc[row_idx]
                gate_rows[row_idx] = r_gate.loc[row_idx]

                n_eff_healthy = n_ch - int(holdover_row.sum() + base_masks_arr[pos].sum())
                n_base_healthy = n_ch - int(base_masks_arr[pos].sum())
                # Use strictly verified healthy donors whenever >= min_healthy peers remain;
                # only after a >6-sensor outage clears (base healthy >= min_healthy) break
                # mutual holdover deadlock using unflagged consensus for RECOVERING transitions.
                use_eff_for_step = (n_eff_healthy >= min_healthy) or (n_base_healthy < min_healthy)
                for ch_i, ch in enumerate(chs):
                    if use_eff_for_step and holdover_row[ch_i]:
                        row_rec[ch_i] = float(r_rec.loc[row_idx, ch])
                        if ch in r_iv and len(r_iv[ch]["half_width"]) > 0:
                            row_hw[ch_i] = float(r_iv[ch]["half_width"][0])
                        row_rej[ch_i] = bool(r_gate.loc[row_idx, ch] == "REJECT")
                    elif use_eff_for_step and base_masks_arr[pos, ch_i] == 1:
                        row_rej[ch_i] = bool(r_gate.loc[row_idx, ch] == "REJECT")
                    elif use_eff_for_step:
                        # Refresh healthy peers' residual baselines with holdover channels masked
                        # so an unflagged returning/faulty sensor cannot poison peer EWMAs.
                        p_yp, _ = self.reconstructor_.predict_both_pathways(row_masked, ch)
                        p_iv = self.uncertainty_.predict_intervals(
                            p_yp,
                            ch,
                            row_masked,
                            regime_id=row_reg["regime_id"],
                            regime_probs=row_reg["probs"],
                            regime_uncertain=row_reg["uncertain"],
                            regime_classes=row_reg.get("classes"),
                        )
                        row_rec[ch_i] = float(p_yp[0])
                        row_hw[ch_i] = float(p_iv["half_width"][0])

                    if holdover_row[ch_i]:
                        g_dec = str(r_gate.loc[row_idx, ch])
                        gf_v = float(r_gfused.loc[row_idx, ch])
                        if ch in r_iv and len(r_iv[ch]["lower"]) > 0 and g_dec != "REJECT" and np.isfinite(gf_v):
                            holdover_iv.setdefault(ch, {})[row_idx] = {
                                "lower": float(r_iv[ch]["lower"][0]),
                                "upper": float(r_iv[ch]["upper"][0]),
                                "width": float(r_iv[ch]["width"][0]),
                                "half_width": float(r_iv[ch]["half_width"][0]),
                                "path_discrepancy": float(r_iv[ch]["path_discrepancy"][0]),
                                "sparse_fallback": bool(r_iv[ch]["sparse_fallback"][0]),
                            }

            for ch_i, ch in enumerate(chs):
                obs = float(obs_arr[pos, ch_i])
                is_miss = bool(np.isnan(obs))
                fp = float(probs_arr[pos, ch_i])
                prev_st = states[ch]
                # A healthy, unflagged observed channel does not depend on reconstruction gating;
                # gate_rejected only guards faulty/quarantined/recovering channels.
                gate_rej_step = (
                    False
                    if (prev_st == SensorState.HEALTHY and base_masks_arr[pos, ch_i] == 0)
                    else bool(row_rej[ch_i])
                )
                new_st, new_streak, new_ewma, new_att = mon.step(
                    prev_state=prev_st,
                    clean_streak=streaks[ch],
                    ewma_res=ewmas[ch],
                    recovery_attempts=attempts[ch],
                    fault_prob=fp,
                    is_missing=is_miss,
                    obs_mean=obs,
                    rec_mean=row_rec[ch_i],
                    conformal_half_width=row_hw[ch_i],
                    gate_rejected=gate_rej_step,
                )
                states[ch] = new_st
                streaks[ch] = new_streak
                ewmas[ch] = new_ewma
                attempts[ch] = new_att
                rec_validated = bool(
                    prev_st == SensorState.RECOVERING and new_st == SensorState.HEALTHY
                )
                rec_state_arr[pos, ch_i] = str(new_st)
                prov_rec = res.provenance_records[pos * n_ch + ch_i]
                prov_rec["recovery_state"] = str(new_st)
                prov_rec["recovery_validated"] = rec_validated

                if new_st == SensorState.RECOVERING:
                    dec_state_arr[pos, ch_i] = DecisionState.SENSOR_RECOVERY_PENDING
                    prov_rec["decision_state"] = str(DecisionState.SENSOR_RECOVERY_PENDING)
                elif new_st in (SensorState.QUARANTINED, SensorState.MISSING):
                    dec_state_arr[pos, ch_i] = DecisionState.SENSOR_UNRELIABLE
                    prov_rec["decision_state"] = str(DecisionState.SENSOR_UNRELIABLE)
                elif new_st == SensorState.DEGRADED:
                    dec_state_arr[pos, ch_i] = DecisionState.SUPPORTED_WITH_UNCERTAINTY
                    prov_rec["decision_state"] = str(DecisionState.SUPPORTED_WITH_UNCERTAINTY)

                trace_rows.append(
                    {
                        "step": pos,
                        "sensor": ch,
                        "sensor_state": str(new_st),
                        "anomaly_score": fp,
                        "clean_streak": new_streak,
                        "ewma_res": new_ewma,
                        "recovery_attempts": new_att,
                        "recovery_validated": rec_validated,
                        "conformal_half_width": row_hw[ch_i],
                    }
                )

        res.recovery_states = pd.DataFrame(
            rec_state_arr, index=df.index, columns=list(chs), dtype=object
        )

        # Synchronize holdover outputs so unflagged QUARANTINED/MISSING/RECOVERING cycles
        # never trust unverified returning observations or leak them into peer estimates.
        if holdover_quar.any():
            row_has_holdover = holdover_quar.any(axis=1)
            sub_idx = df.index[row_has_holdover]
            sub_df = df.loc[sub_idx]
            sub_masks = eff_masks_full.loc[sub_idx]
            sub_grec = pd.DataFrame.from_dict(grec_rows, orient="index").loc[sub_idx, list(chs)]
            sub_gfused = pd.DataFrame.from_dict(gfused_rows, orient="index").loc[sub_idx, list(chs)]
            sub_fused = pd.DataFrame.from_dict(fused_rows, orient="index").loc[sub_idx, list(chs)]
            sub_fb = pd.DataFrame.from_dict(fb_rows, orient="index").loc[sub_idx, list(chs)]
            sub_rel = pd.DataFrame.from_dict(rel_rows, orient="index").loc[sub_idx, list(chs)]
            sub_gate = pd.DataFrame.from_dict(gate_rows, orient="index").loc[sub_idx, list(chs)]

            assert res.gated_fused_means is not None
            assert res.median_fallback_mask is not None
            for ch in chs:
                res.gated_reconstructed_means.loc[sub_idx, ch] = sub_grec[ch]
                res.gated_fused_means.loc[sub_idx, ch] = sub_gfused[ch]
                res.fused_means.loc[sub_idx, ch] = sub_fused[ch]
                res.median_fallback_mask.loc[sub_idx, ch] = sub_fb[ch]
                res.reliability_scores.loc[sub_idx, ch] = sub_rel[ch]
                res.gate_decisions.loc[sub_idx, ch] = sub_gate[ch]

            d_preds, d_confs, d_abst, d_states = self._compute_diagnosis_outputs(
                sub_df,
                gated_fused_means=sub_gfused,
                fallback_mask=sub_fb,
                rel_scores=sub_rel,
                masks=sub_masks,
            )
            res.diagnosis_predictions.loc[sub_idx, :] = d_preds
            res.diagnosis_confidence.loc[sub_idx, :] = d_confs
            res.diagnosis_abstain.loc[sub_idx, :] = d_abst
            res.diagnosis_decision_states.loc[sub_idx, :] = d_states

            for ch_i, ch in enumerate(chs):
                for pos in np.where(holdover_quar[:, ch_i])[0]:
                    row_idx = df.index[pos]
                    g_dec = str(sub_gate.loc[row_idx, ch])
                    is_fb = bool(sub_fb.loc[row_idx, ch])
                    gf_v = float(sub_gfused.loc[row_idx, ch])
                    f_v = float(sub_fused.loc[row_idx, ch])
                    rel_v = float(sub_rel.loc[row_idx, ch])
                    prov_rec = res.provenance_records[pos * n_ch + ch_i]
                    prov_rec["gate_decision"] = g_dec
                    prov_rec["reliability_score"] = rel_v
                    prov_rec["fused_mean"] = f_v
                    prov_rec["median_fallback_used"] = is_fb
                    prov_rec["accepted_value"] = None if (is_fb or not np.isfinite(gf_v)) else gf_v
                    prov_rec["is_inferred"] = True
                    prov_rec["value_lifecycle"] = "REJECTED" if g_dec == "REJECT" else "RECONSTRUCTED"
                    prov_rec["measurement_status"] = (
                        "HOLDOVER_REJECTED" if g_dec == "REJECT" else "HOLDOVER_RECONSTRUCTED"
                    )
                    prov_rec["reconstruction_method"] = (
                        "rejected_train_median_fallback"
                        if g_dec == "REJECT"
                        else f"{self.reconstructor_.name}_Holdover"
                    )
                    prov_rec["validation_status"] = (
                        "REJECTED" if g_dec == "REJECT" else f"HOLDOVER_{g_dec}"
                    )

        res.holdover_uncertainty_intervals = holdover_iv
        res.sensor_decision_states = pd.DataFrame(
            dec_state_arr, index=df.index, columns=list(chs), dtype=object
        )
        return res, pd.DataFrame(trace_rows)
