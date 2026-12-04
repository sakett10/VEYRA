"""P15–P16: Unified evidence-gated multisensor intelligence and recovery pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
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
from veyra.models.reconstruction import CrossSensorHGBReconstructor, mask_faulty_channels
from veyra.models.reliability_diagnosis import ReliabilityConditionDiagnoser
from veyra.reliability.heteroscedastic_uncertainty import HeteroscedasticConformalEstimator
from veyra.reliability.recovery import SensorRecoveryMonitor, SensorState


class DecisionState(StrEnum):
    """Explicit evidence-gated decision states (P16 Workstream D)."""

    SUPPORTED = "SUPPORTED"
    SUPPORTED_WITH_UNCERTAINTY = "SUPPORTED_WITH_UNCERTAINTY"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    SENSOR_UNRELIABLE = "SENSOR_UNRELIABLE"
    RECONSTRUCTION_REJECTED = "RECONSTRUCTION_REJECTED"
    SENSOR_RECOVERY_PENDING = "SENSOR_RECOVERY_PENDING"


@dataclass
class UnifiedPipelineResult:
    """Complete auditable output of UnifiedVeyraPipeline."""

    detector_probs: pd.DataFrame
    detector_masks: pd.DataFrame
    consistency_residuals: pd.DataFrame
    reconstructed_means: pd.DataFrame
    fused_means: pd.DataFrame
    reliability_scores: pd.DataFrame
    sensor_decision_states: pd.DataFrame
    diagnosis_predictions: pd.DataFrame
    diagnosis_confidence: pd.DataFrame
    diagnosis_abstain: pd.DataFrame
    diagnosis_decision_states: pd.DataFrame
    provenance_records: list[dict[str, Any]]
    uncertainty_intervals: dict[str, dict[str, np.ndarray]]


class UnifiedVeyraPipeline:
    """End-to-end evidence-gated pipeline integrating P08–P16 capabilities.

    Sequence:
    1. Input validation & missingness/consistency feature extraction (computed once)
    2. Sensor fault detection (ConsistencyAwareDetector 182f or MLSensorFaultDetector 98f)
    3. Faulty-channel masking & cross-sensor reconstruction
    4. Heteroscedastic split-conformal uncertainty & abstention
    5. Dynamic uncertainty-aware reliability scoring & multisensor fusion
    6. Reliability-aware equipment condition diagnosis with explicit abstention
    7. Auditable provenance & optional sequential recovery state tracking
    """

    def __init__(
        self,
        channel_scales: dict[str, float],
        random_state: int = 20261201,
        alpha: float = 0.10,
        min_healthy_sensors: int = 8,
        abstain_width_ratio: float = 0.45,
        diag_abstain_prob: float = 0.60,
        diag_min_reliability: float = 0.70,
        use_consistency_detector: bool = True,
        cv_splits: int = 4,
    ) -> None:
        self.channel_scales = dict(channel_scales)
        self.random_state = random_state
        self.alpha = alpha
        self.min_healthy_sensors = min_healthy_sensors
        self.abstain_width_ratio = abstain_width_ratio
        self.diag_abstain_prob = diag_abstain_prob
        self.diag_min_reliability = diag_min_reliability
        self.use_consistency_detector = use_consistency_detector
        self.cv_splits = cv_splits

        self.consistency_extractor_: CrossSensorConsistencyExtractor | None = None
        self.detector_: ConsistencyAwareDetector | MLSensorFaultDetector | None = None
        self.reconstructor_: CrossSensorHGBReconstructor | None = None
        self.uncertainty_: HeteroscedasticConformalEstimator | None = None
        self.diagnoser_: ReliabilityConditionDiagnoser | None = None
        self.train_medians_: dict[str, float] = {}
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
            f"{ch}_{m}" in df.columns
            for ch in PHYSICAL_CHANNELS
            for m in MISSINGNESS_FEATURE_NAMES
        )

    def _prepare_detector_df(self, df: pd.DataFrame, cons_df: pd.DataFrame) -> pd.DataFrame:
        if not self.use_consistency_detector:
            return df
        parts = [df]
        if not self._has_missingness_cols(df):
            # When running on 98f-only benchmark DataFrames, missingness stats are 0.0
            # unless observed means are NaN (in which case missing_fraction = 1.0).
            miss_data: dict[str, np.ndarray] = {}
            for ch in PHYSICAL_CHANNELS:
                is_nan = np.isnan(df[f"{ch}_mean"].to_numpy(dtype=np.float64)).astype(np.float64)
                for m in MISSINGNESS_FEATURE_NAMES:
                    miss_data[f"{ch}_{m}"] = is_nan
            parts.append(pd.DataFrame(miss_data, index=df.index))
        new_cons = [c for c in cons_df.columns if c not in df.columns]
        if new_cons:
            parts.append(cons_df[new_cons])
        return pd.concat(parts, axis=1)

    def _compute_dynamic_reliability_and_fusion(
        self,
        df: pd.DataFrame,
        probs: pd.DataFrame,
        masks: pd.DataFrame,
        rec_means: pd.DataFrame,
        cons_df: pd.DataFrame,
        iv_by_ch: dict[str, dict[str, np.ndarray]],
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Compute dynamic uncertainty-aware reliability, fused means, and decision states."""
        fused = rec_means.copy()
        rel = pd.DataFrame(0.0, index=df.index, columns=list(PHYSICAL_CHANNELS), dtype=np.float64)
        states = pd.DataFrame(
            DecisionState.SUPPORTED,
            index=df.index,
            columns=list(PHYSICAL_CHANNELS),
            dtype=object,
        )

        for ch in PHYSICAL_CHANNELS:
            p_ch = probs[ch].to_numpy(dtype=np.float64)
            is_faulty = masks[ch].to_numpy(dtype=bool)
            obs_mean = df[f"{ch}_mean"].to_numpy(dtype=np.float64)
            raw_abs_z = cons_df[f"{ch}_consistency_abs_z"].to_numpy(dtype=np.float64)
            obs_finite = np.isfinite(obs_mean) & np.isfinite(raw_abs_z)
            abs_z = np.where(obs_finite, raw_abs_z, 0.0)
            # Observed healthy sensors get penalized smoothly if consistency residual > 2 sigma
            obs_rel = (1.0 - p_ch) * np.exp(-0.1 * np.maximum(0.0, abs_z - 2.0))
            obs_rel = np.where(obs_finite, obs_rel, 0.0)
            rel[ch] = np.clip(obs_rel, 0.0, 1.0)
            missing_unflagged = (~is_faulty) & (~obs_finite)
            if missing_unflagged.any():
                states.loc[df.index[missing_unflagged], ch] = DecisionState.INSUFFICIENT_EVIDENCE

            if is_faulty.any():
                iv = iv_by_ch[ch]
                abstain = iv["abstain"]
                sigma = max(float(self.channel_scales[ch]), 1e-12)
                norm_w = iv["width"] / sigma
                width_factor = np.clip(1.0 - norm_w / max(self.abstain_width_ratio, 1e-6), 0.1, 1.0)

                f_idx = df.index[is_faulty]
                rec_rel = 0.5 * (1.0 - p_ch[is_faulty]) * width_factor
                rel.loc[f_idx, ch] = np.where(abstain, 0.0, np.clip(rec_rel, 0.0, 0.5))

                if abstain.any():
                    ab_idx = f_idx[abstain]
                    fused.loc[ab_idx, ch] = self.train_medians_[ch]
                    states.loc[ab_idx, ch] = DecisionState.RECONSTRUCTION_REJECTED
                if (~abstain).any():
                    ac_idx = f_idx[~abstain]
                    states.loc[ac_idx, ch] = DecisionState.SUPPORTED_WITH_UNCERTAINTY

        return fused, rel, states

    def fit(
        self,
        train_df: pd.DataFrame,
        val_df: pd.DataFrame,
        clean_features_df: pd.DataFrame,
        calibrate_thresholds: bool = True,
    ) -> UnifiedVeyraPipeline:
        """Fit all stages strictly on train_df and calibrate uncertainty/thresholds on val_df."""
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

        # 1. Cross-sensor consistency extractor (group-aware OOF on train)
        self.consistency_extractor_ = CrossSensorConsistencyExtractor(
            channel_scales=self.channel_scales,
            random_state=self.random_state,
            n_splits=self.cv_splits,
        )
        tr_cons = self.consistency_extractor_.fit_transform_train(train_df)
        va_cons = self.consistency_extractor_.transform(val_df)

        # 2. Fault detector
        tr_det_df = self._prepare_detector_df(train_df, tr_cons)
        va_det_df = self._prepare_detector_df(val_df, va_cons)
        if self.use_consistency_detector:
            self.detector_ = ConsistencyAwareDetector(random_state=self.random_state).fit(
                tr_det_df
            )
            if calibrate_thresholds:
                self.detector_.calibrate_thresholds(va_det_df)
        else:
            self.detector_ = MLSensorFaultDetector(random_state=self.random_state).fit(tr_det_df)

        # 3. Reconstructor & heteroscedastic conformal uncertainty
        self.reconstructor_ = CrossSensorHGBReconstructor(
            random_state=self.random_state, mask_prob=0.15
        ).fit(train_healthy)
        self.uncertainty_ = HeteroscedasticConformalEstimator(
            alpha=self.alpha,
            min_healthy_sensors=self.min_healthy_sensors,
            abstain_width_ratio=self.abstain_width_ratio,
            random_state=self.random_state,
            n_splits=self.cv_splits,
        )
        self.uncertainty_.fit_difficulty(train_df, self.channel_scales)
        self.uncertainty_.fit_calibration(
            self.reconstructor_, val_df, clean_features_df, self.channel_scales
        )

        # 4. OOF detector/fusion features on train_df to train diagnoser without circularity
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
            f_rec = CrossSensorHGBReconstructor(
                random_state=self.random_state + 100 * f_idx, mask_prob=0.15
            ).fit(tr_h)
            f_probs = f_det.predict_proba(va_sub)
            f_masks = f_det.predict(va_sub)
            f_masked = mask_faulty_channels(va_sub, f_masks)
            n_h = (len(PHYSICAL_CHANNELS) - f_masks.sum(axis=1)).to_numpy(dtype=np.int64)
            f_rec_means = pd.DataFrame(index=va_sub.index)
            f_iv: dict[str, dict[str, np.ndarray]] = {}
            for ch in PHYSICAL_CHANNELS:
                obs = va_sub[f"{ch}_mean"].to_numpy(dtype=np.float64).copy()
                bad = f_masks[ch].to_numpy(dtype=bool)
                if bad.any():
                    yr = f_rec.predict_channel(f_masked.loc[bad], ch)
                    obs[bad] = yr
                    f_iv[ch] = self.uncertainty_.predict_intervals(
                        yr, ch, n_h[bad], feature_df=f_masked.loc[bad]
                    )
                f_rec_means[ch] = obs
            f_fused, f_rel, _ = self._compute_dynamic_reliability_and_fusion(
                va_sub, f_probs, f_masks, f_rec_means, tr_cons.loc[va_sub.index], f_iv
            )
            oof_fused.append(f_fused)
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

    def run(
        self, df: pd.DataFrame, include_provenance: bool = True
    ) -> UnifiedPipelineResult:
        """Execute full unified inference pipeline on input DataFrame."""
        if (
            not self.is_fitted_
            or self.consistency_extractor_ is None
            or self.detector_ is None
            or self.reconstructor_ is None
            or self.uncertainty_ is None
            or self.diagnoser_ is None
        ):
            raise RuntimeError("UnifiedVeyraPipeline must be fitted before calling run().")
        self._validate_inputs(df)

        cons_df = self.consistency_extractor_.transform(df)
        det_df = self._prepare_detector_df(df, cons_df)
        probs = self.detector_.predict_proba(det_df)
        masks = self.detector_.predict(det_df)
        masked_inputs = mask_faulty_channels(df, masks)
        n_healthy = (len(PHYSICAL_CHANNELS) - masks.sum(axis=1)).to_numpy(dtype=np.int64)

        rec_means = pd.DataFrame(index=df.index)
        iv_by_ch: dict[str, dict[str, np.ndarray]] = {}
        for ch in PHYSICAL_CHANNELS:
            obs = df[f"{ch}_mean"].to_numpy(dtype=np.float64).copy()
            is_faulty = masks[ch].to_numpy(dtype=bool)
            if is_faulty.any():
                yr = self.reconstructor_.predict_channel(masked_inputs.loc[is_faulty], ch)
                obs[is_faulty] = yr
                iv_by_ch[ch] = self.uncertainty_.predict_intervals(
                    yr, ch, n_healthy[is_faulty], feature_df=masked_inputs.loc[is_faulty]
                )
            rec_means[ch] = obs

        fused_means, rel_scores, sensor_states = self._compute_dynamic_reliability_and_fusion(
            df, probs, masks, rec_means, cons_df, iv_by_ch
        )

        diag_preds, diag_confs, diag_abstain = self.diagnoser_.predict_with_confidence(
            df,
            fused_means=fused_means,
            reliability_scores=rel_scores,
            fault_masks=masks,
        )
        diag_states = pd.DataFrame(index=df.index, columns=list(EQUIPMENT_TARGETS), dtype=object)
        mean_rel = rel_scores.mean(axis=1).to_numpy(dtype=np.float64)
        for target in EQUIPMENT_TARGETS:
            abst = diag_abstain[target].to_numpy(dtype=bool)
            uncert = (~abst) & (mean_rel < 0.90)
            diag_states[target] = np.where(
                abst,
                DecisionState.INSUFFICIENT_EVIDENCE,
                np.where(uncert, DecisionState.SUPPORTED_WITH_UNCERTAINTY, DecisionState.SUPPORTED),
            )

        records: list[dict[str, Any]] = []
        if include_provenance:
            cyc_arr = (
                df["parent_cycle_index"].to_numpy(dtype=np.int64)
                if "parent_cycle_index" in df.columns
                else np.arange(len(df), dtype=np.int64)
            )
            faulty_pos = {
                ch: {idx: k for k, idx in enumerate(df.index[masks[ch].to_numpy(dtype=bool)])}
                for ch in PHYSICAL_CHANNELS
            }
            for pos, row_idx in enumerate(df.index):
                healthy_chs = [ch for ch in PHYSICAL_CHANNELS if int(masks.loc[row_idx, ch]) == 0]
                for ch in PHYSICAL_CHANNELS:
                    is_f = int(masks.loc[row_idx, ch]) == 1
                    st_val = str(sensor_states.loc[row_idx, ch])
                    pred_unc = None
                    val_status = "DIRECT_OBSERVATION"
                    if is_f:
                        k_pos = faulty_pos[ch][row_idx]
                        iv = iv_by_ch[ch]
                        ab_flag = bool(iv["abstain"][k_pos])
                        pred_unc = {
                            "lower": float(iv["lower"][k_pos]),
                            "upper": float(iv["upper"][k_pos]),
                            "half_width": float(iv["half_width"][k_pos]),
                            "abstain": ab_flag,
                        }
                        val_status = (
                            "ABSTAINED_INSUFFICIENT_EVIDENCE"
                            if ab_flag
                            else "RECONSTRUCTED_ACCEPTED"
                        )
                    records.append(
                        {
                            "cycle_index": int(cyc_arr[pos]),
                            "sensor": ch,
                            "health_state": "FAULTY" if is_f else "HEALTHY",
                            "measurement_status": "RECONSTRUCTED" if is_f else "OBSERVED",
                            "decision_state": st_val,
                            "is_inferred": is_f,
                            "fault_prob": float(probs.loc[row_idx, ch]),
                            "reliability_score": float(rel_scores.loc[row_idx, ch]),
                            "observed_mean": float(df.loc[row_idx, f"{ch}_mean"]),
                            "fused_mean": float(fused_means.loc[row_idx, ch]),
                            "contributing_sensors": (
                                [s for s in healthy_chs if s != ch] if is_f else [ch]
                            ),
                            "reconstruction_method": (
                                self.reconstructor_.name if is_f else "direct_observation"
                            ),
                            "prediction_uncertainty": pred_unc,
                            "validation_status": val_status,
                        }
                    )

        return UnifiedPipelineResult(
            detector_probs=probs,
            detector_masks=masks,
            consistency_residuals=cons_df,
            reconstructed_means=rec_means,
            fused_means=fused_means,
            reliability_scores=rel_scores,
            sensor_decision_states=sensor_states,
            diagnosis_predictions=diag_preds,
            diagnosis_confidence=diag_confs,
            diagnosis_abstain=diag_abstain,
            diagnosis_decision_states=diag_states,
            provenance_records=records,
            uncertainty_intervals=iv_by_ch,
        )

    def run_sequence(
        self,
        df: pd.DataFrame,
        monitor: SensorRecoveryMonitor | None = None,
    ) -> tuple[UnifiedPipelineResult, pd.DataFrame]:
        """Run unified pipeline on ordered cycles and track per-sensor recovery states."""
        res = self.run(df, include_provenance=True)
        if self.uncertainty_ is None or self.reconstructor_ is None:
            raise RuntimeError("UnifiedVeyraPipeline must be fitted before run_sequence().")
        mon = monitor or SensorRecoveryMonitor()

        states = {ch: SensorState.HEALTHY for ch in PHYSICAL_CHANNELS}
        streaks = {ch: 0 for ch in PHYSICAL_CHANNELS}
        masked_inputs = mask_faulty_channels(df, res.detector_masks)
        n_healthy = (len(PHYSICAL_CHANNELS) - res.detector_masks.sum(axis=1)).to_numpy(
            dtype=np.int64
        )

        # Vectorized per-channel reconstruction & uncertainty precomputation (14 calls total)
        rec_by_ch: dict[str, np.ndarray] = {}
        hw_by_ch: dict[str, np.ndarray] = {}
        ab_by_ch: dict[str, np.ndarray] = {}
        for ch in PHYSICAL_CHANNELS:
            rec_arr = self.reconstructor_.predict_channel(masked_inputs, ch)
            iv = self.uncertainty_.predict_intervals(
                rec_arr, ch, n_healthy, feature_df=masked_inputs
            )
            rec_by_ch[ch] = rec_arr
            hw_by_ch[ch] = iv["half_width"]
            ab_by_ch[ch] = iv["abstain"]

        n_ch = len(PHYSICAL_CHANNELS)
        trace_rows: list[dict[str, Any]] = []
        for pos, row_idx in enumerate(df.index):
            for ch_i, ch in enumerate(PHYSICAL_CHANNELS):
                obs = float(df.loc[row_idx, f"{ch}_mean"])
                is_miss = bool(np.isnan(obs))
                fp = float(res.detector_probs.loc[row_idx, ch])
                rec_val = float(rec_by_ch[ch][pos])
                hw = float(hw_by_ch[ch][pos])
                ab = bool(ab_by_ch[ch][pos])
                new_st, new_streak = mon.step(
                    states[ch],
                    streaks[ch],
                    fault_prob=fp,
                    is_missing=is_miss,
                    obs_mean=obs,
                    rec_mean=rec_val,
                    tol_scale=float(self.channel_scales[ch]),
                    conformal_half_width=hw,
                    abstain=ab,
                )
                states[ch] = new_st
                streaks[ch] = new_streak
                if new_st == SensorState.RECOVERING:
                    res.sensor_decision_states.loc[row_idx, ch] = (
                        DecisionState.SENSOR_RECOVERY_PENDING
                    )
                    res.provenance_records[pos * n_ch + ch_i]["decision_state"] = str(
                        DecisionState.SENSOR_RECOVERY_PENDING
                    )
                elif new_st == SensorState.QUARANTINED:
                    res.sensor_decision_states.loc[row_idx, ch] = DecisionState.SENSOR_UNRELIABLE
                    res.provenance_records[pos * n_ch + ch_i]["decision_state"] = str(
                        DecisionState.SENSOR_UNRELIABLE
                    )
                trace_rows.append(
                    {
                        "step": pos,
                        "sensor": ch,
                        "sensor_state": str(new_st),
                        "clean_streak": new_streak,
                        "conformal_half_width": hw,
                    }
                )
        return res, pd.DataFrame(trace_rows)
