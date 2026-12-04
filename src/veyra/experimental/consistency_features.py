"""P09: Cross-sensor physical consistency residual feature extractor (28 features)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.reconstruction import CrossSensorHGBReconstructor

CONSISTENCY_SUFFIXES: tuple[str, str] = ("consistency_signed_z", "consistency_abs_z")


def get_consistency_feature_columns() -> list[str]:
    """Return ordered 28 cross-sensor physical consistency feature names."""
    return [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CONSISTENCY_SUFFIXES]


class CrossSensorConsistencyExtractor:
    """Extracts 28 leakage-safe cross-sensor consistency residuals.

    Uses 4-fold group-aware OOF cross-fitting on training healthy rows to generate
    train residuals without in-sample overfitting shift, and a full-train
    reconstructor for validation/test rows.
    """

    def __init__(
        self,
        channel_scales: dict[str, float],
        random_state: int = 20261201,
        n_splits: int = 4,
    ) -> None:
        for ch in PHYSICAL_CHANNELS:
            val = float(channel_scales[ch])
            if not np.isfinite(val) or val <= 0.0:
                raise ValueError(f"channel_scales[{ch!r}] must be finite and > 0, got {val!r}.")
        self.channel_scales = dict(channel_scales)
        self.random_state = random_state
        self.n_splits = n_splits
        self.full_reconstructor_: CrossSensorHGBReconstructor | None = None

    def _compute_residuals(
        self, df: pd.DataFrame, rec: CrossSensorHGBReconstructor
    ) -> pd.DataFrame:
        out: dict[str, np.ndarray] = {}
        for ch in PHYSICAL_CHANNELS:
            obs = df[f"{ch}_mean"].to_numpy(dtype=np.float64)
            pred = rec.predict_channel(df, ch)
            sigma = max(float(self.channel_scales[ch]), 1e-12)
            signed_z = (obs - pred) / sigma
            abs_z = np.abs(signed_z)
            out[f"{ch}_consistency_signed_z"] = signed_z
            out[f"{ch}_consistency_abs_z"] = abs_z
        return pd.DataFrame(out, index=df.index)

    def fit_transform_train(self, train_df: pd.DataFrame) -> pd.DataFrame:
        """Fit full reconstructor and compute group-aware OOF residuals on train_df."""
        if not train_df.index.is_unique:
            raise ValueError("train_df must have a unique index for OOF residual alignment.")
        groups = train_df["group_id"].to_numpy()
        unique_groups = np.unique(groups)
        k = min(self.n_splits, len(unique_groups))
        if k < 2:
            raise ValueError("Need at least 2 distinct groups in train_df for OOF cross-fitting.")

        gkf = GroupKFold(n_splits=k)
        oof_parts: list[pd.DataFrame] = []
        for fold_idx, (tr_pos, val_pos) in enumerate(gkf.split(train_df, groups=groups)):
            tr_sub = train_df.iloc[tr_pos]
            tr_healthy = tr_sub[tr_sub["fault_type"] == "healthy"]
            if tr_healthy.empty:
                raise ValueError(f"OOF fold {fold_idx} has zero healthy training rows.")
            val_sub = train_df.iloc[val_pos]
            fold_rec = CrossSensorHGBReconstructor(
                random_state=self.random_state + 100 * fold_idx,
                mask_prob=0.15,
            ).fit(tr_healthy)
            oof_parts.append(self._compute_residuals(val_sub, fold_rec))

        train_healthy_all = train_df[train_df["fault_type"] == "healthy"]
        if train_healthy_all.empty:
            raise ValueError("train_df has zero healthy rows.")
        self.full_reconstructor_ = CrossSensorHGBReconstructor(
            random_state=self.random_state,
            mask_prob=0.15,
        ).fit(train_healthy_all)
        return pd.concat(oof_parts, axis=0).loc[train_df.index]

    def transform(self, df: pd.DataFrame) -> pd.DataFrame:
        """Transform validation or test rows using the full-train reconstructor."""
        if self.full_reconstructor_ is None:
            raise RuntimeError("CrossSensorConsistencyExtractor must be fit before transform().")
        return self._compute_residuals(df, self.full_reconstructor_)
