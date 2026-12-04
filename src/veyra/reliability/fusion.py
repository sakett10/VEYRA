"""Reliability-aware multisensor fusion (T014)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.reconstruction import mask_faulty_channels
from veyra.pipeline import VeyraPipeline
from veyra.reliability.uncertainty import ConformalUncertaintyEstimator


class ReliabilityAwareFusion:
    """Computes per-sensor reliability scores and fuses observed vs. reconstructed evidence."""

    def __init__(
        self,
        pipeline: VeyraPipeline,
        uncertainty: ConformalUncertaintyEstimator | None = None,
        train_medians: dict[str, float] | None = None,
    ) -> None:
        self.pipeline = pipeline
        self.uncertainty = uncertainty
        self.train_medians = train_medians or {}

    def fuse(self, df: pd.DataFrame) -> dict[str, pd.DataFrame]:
        """Return fused means, reliability weights [0,1], and measurement status per sensor."""
        out = self.pipeline.run(df, include_provenance=False)
        probs = out.predicted_fault_probs
        masks = out.predicted_fault_masks
        rec_means = out.reconstructed_means

        reliability = (1.0 - probs).clip(0.0, 1.0)
        fused = rec_means.copy()
        status = pd.DataFrame(index=df.index)

        n_healthy_total = (len(PHYSICAL_CHANNELS) - masks.sum(axis=1)).to_numpy(dtype=np.int64)
        masked_inputs = mask_faulty_channels(df, masks)

        for ch in PHYSICAL_CHANNELS:
            is_faulty = masks[ch].to_numpy(dtype=bool)
            ch_status = np.where(is_faulty, "RECONSTRUCTED", "OBSERVED")

            if self.uncertainty is not None and is_faulty.any():
                n_neighbors = n_healthy_total[is_faulty]
                y_rec = fused.loc[is_faulty, ch].to_numpy(dtype=np.float64)
                if hasattr(self.uncertainty, "fit_difficulty"):
                    iv = self.uncertainty.predict_intervals(
                        y_rec,
                        ch,
                        n_neighbors,
                        feature_df=masked_inputs.loc[is_faulty],
                    )
                else:
                    iv = self.uncertainty.predict_intervals(y_rec, ch, n_neighbors)
                abstain_mask = iv["abstain"]
                if abstain_mask.any():
                    faulty_idx = df.index[is_faulty][abstain_mask]
                    ch_status_idx = np.where(is_faulty)[0][abstain_mask]
                    ch_status[ch_status_idx] = "ABSTAINED"
                    # Abstained readings receive zero reliability and fall back to train median
                    reliability.loc[faulty_idx, ch] = 0.0
                    fused.loc[faulty_idx, ch] = self.train_medians.get(ch, np.nan)
                # Accepted reconstructions get reliability scaled by conformal interval width
                accepted_idx = df.index[is_faulty][~abstain_mask]
                if len(accepted_idx) > 0:
                    scale_c = max(float(self.uncertainty.channel_scales_.get(ch, 1.0)), 1e-12)
                    norm_w = iv["width"][~abstain_mask] / scale_c
                    width_factor = np.clip(
                        1.0 - norm_w / max(self.uncertainty.abstain_width_ratio, 1e-6), 0.1, 1.0
                    )
                    reliability.loc[accepted_idx, ch] = 0.5 * width_factor

            status[ch] = ch_status

        return {
            "fused_means": fused,
            "reliability_scores": reliability,
            "status": status,
            "fault_probs": probs,
            "fault_masks": masks,
        }
