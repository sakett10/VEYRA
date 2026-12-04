"""P11: Reliability-weighted & uncertainty-gated equipment condition diagnosis."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.models.reconstruction import mask_faulty_channels


def build_reliability_diagnosis_features(
    df: pd.DataFrame,
    fused_means: pd.DataFrame | None = None,
    reliability_scores: pd.DataFrame | None = None,
    fault_masks: pd.DataFrame | None = None,
) -> np.ndarray:
    """Build 112-feature matrix (98 masked/fused cycle stats + 14 reliability scores)."""
    aligned_masks = fault_masks.reindex(df.index) if fault_masks is not None else None
    work = mask_faulty_channels(df, aligned_masks) if aligned_masks is not None else df.copy()
    if fused_means is not None:
        aligned_fused = fused_means.reindex(df.index)
        has_short = all(ch in aligned_fused.columns for ch in PHYSICAL_CHANNELS)
        has_long = all(f"{ch}_mean" in aligned_fused.columns for ch in PHYSICAL_CHANNELS)
        if not has_short and not has_long:
            raise ValueError(
                "fused_means must contain all physical channels as <ch> or <ch>_mean."
            )
        for ch in PHYSICAL_CHANNELS:
            col = ch if has_short else f"{ch}_mean"
            work[f"{ch}_mean"] = aligned_fused[col].to_numpy(dtype=np.float64)

    stat_cols = [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]
    x_stats = work[stat_cols].to_numpy(dtype=np.float64)
    if reliability_scores is not None:
        aligned_rel = reliability_scores.reindex(df.index)
        x_rel = aligned_rel[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.float64)
    else:
        x_rel = np.ones((len(df), len(PHYSICAL_CHANNELS)), dtype=np.float64)
    return np.hstack([x_stats, x_rel])


class ReliabilityConditionDiagnoser:
    """Equipment condition diagnoser using 98 cycle stats + 14 sensor reliability scores.

    Supports confidence-gated abstention when prediction confidence or mean sensor
    reliability falls below configured thresholds.
    """

    def __init__(
        self,
        random_state: int = 20261201,
        abstain_prob_thresh: float = 0.60,
        min_mean_reliability: float = 0.70,
    ) -> None:
        self.random_state = random_state
        self.abstain_prob_thresh = abstain_prob_thresh
        self.min_mean_reliability = min_mean_reliability
        self.models_: dict[str, HistGradientBoostingClassifier] = {}

    def fit(
        self,
        train_df: pd.DataFrame,
        fused_means: pd.DataFrame | None = None,
        reliability_scores: pd.DataFrame | None = None,
        fault_masks: pd.DataFrame | None = None,
    ) -> ReliabilityConditionDiagnoser:
        """Fit per-target HGB classifiers on training cycles only."""
        x = build_reliability_diagnosis_features(
            train_df,
            fused_means=fused_means,
            reliability_scores=reliability_scores,
            fault_masks=fault_masks,
        )
        self.models_ = {}
        for idx, target in enumerate(EQUIPMENT_TARGETS):
            y = train_df[target].to_numpy(dtype=np.int64)
            clf = HistGradientBoostingClassifier(
                max_iter=150,
                max_depth=6,
                learning_rate=0.08,
                random_state=self.random_state + idx,
            )
            clf.fit(x, y)
            self.models_[target] = clf
        return self

    def predict_with_confidence(
        self,
        df: pd.DataFrame,
        fused_means: pd.DataFrame | None = None,
        reliability_scores: pd.DataFrame | None = None,
        fault_masks: pd.DataFrame | None = None,
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """Return (predictions, max_confidence, abstain_mask) DataFrames."""
        if not self.models_:
            raise RuntimeError(
                "ReliabilityConditionDiagnoser must be fit before calling predict_with_confidence."
            )
        x = build_reliability_diagnosis_features(
            df,
            fused_means=fused_means,
            reliability_scores=reliability_scores,
            fault_masks=fault_masks,
        )
        if reliability_scores is not None:
            aligned_rel = reliability_scores.reindex(df.index)
            mean_rel = (
                aligned_rel[list(PHYSICAL_CHANNELS)]
                .mean(axis=1, skipna=False)
                .to_numpy(dtype=np.float64)
            )
            low_rel = (~np.isfinite(mean_rel)) | (mean_rel < self.min_mean_reliability)
        else:
            low_rel = np.zeros(len(df), dtype=bool)

        preds: dict[str, np.ndarray] = {}
        confs: dict[str, np.ndarray] = {}
        abstains: dict[str, np.ndarray] = {}
        for target in EQUIPMENT_TARGETS:
            probs = self.models_[target].predict_proba(x)
            classes = self.models_[target].classes_
            best_idx = np.argmax(probs, axis=1)
            preds[target] = classes[best_idx]
            max_p = probs[np.arange(len(df)), best_idx]
            confs[target] = max_p
            abstains[target] = low_rel | (max_p < self.abstain_prob_thresh)

        return (
            pd.DataFrame(preds, index=df.index),
            pd.DataFrame(confs, index=df.index),
            pd.DataFrame(abstains, index=df.index),
        )
