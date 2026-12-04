"""End-to-end VEYRA detection + reconstruction pipeline with strict provenance (T012)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.detection import MLSensorFaultDetector
from veyra.models.reconstruction import (
    CrossSensorHGBReconstructor,
    mask_faulty_channels,
)


@dataclass
class PipelineOutput:
    """Structured output preserving observed vs. reconstructed provenance (D006)."""

    reconstructed_means: pd.DataFrame
    predicted_fault_masks: pd.DataFrame
    predicted_fault_probs: pd.DataFrame
    provenance_records: list[dict]


class VeyraPipeline:
    """Connects sensor fault detection and cross-sensor reconstruction."""

    def __init__(
        self,
        detector: MLSensorFaultDetector | None = None,
        reconstructor: CrossSensorHGBReconstructor | None = None,
        uncertainty_estimator: Any | None = None,
    ) -> None:
        self.detector = detector or MLSensorFaultDetector()
        self.reconstructor = reconstructor or CrossSensorHGBReconstructor()
        self.uncertainty_estimator = uncertainty_estimator
        self.is_fitted_ = False

    def fit(self, train_df: pd.DataFrame, clean_features_df: pd.DataFrame) -> VeyraPipeline:
        """Fit detector on full training benchmark and reconstructor on healthy train cycles."""
        self.detector.fit(train_df)
        # Fit reconstructor strictly on clean healthy non-purged train rows
        healthy_train = train_df[train_df["fault_type"] == "healthy"]
        self.reconstructor.fit(healthy_train)
        self.is_fitted_ = True
        return self

    def run(self, df: pd.DataFrame, include_provenance: bool = True) -> PipelineOutput:
        """Run fault detection, mask unreliable sensors, reconstruct, and emit provenance."""
        if not self.is_fitted_:
            raise RuntimeError("VeyraPipeline must be fitted before calling run().")

        probs_df = self.detector.predict_proba(df)
        pred_mask_df = (probs_df >= self.detector.threshold).astype(np.int64)
        masked_inputs = mask_faulty_channels(df, pred_mask_df)

        rec_means = pd.DataFrame(index=df.index)
        iv_by_ch: dict[str, dict[str, np.ndarray]] = {}
        n_healthy_total = (len(PHYSICAL_CHANNELS) - pred_mask_df.sum(axis=1)).to_numpy(
            dtype=np.int64
        )
        for ch in PHYSICAL_CHANNELS:
            obs = df[f"{ch}_mean"].to_numpy(dtype=np.float64).copy()
            is_faulty = pred_mask_df[ch].to_numpy(dtype=bool)
            if is_faulty.any():
                y_rec = self.reconstructor.predict_channel(masked_inputs.loc[is_faulty], ch)
                obs[is_faulty] = y_rec
                if self.uncertainty_estimator is not None:
                    if hasattr(self.uncertainty_estimator, "fit_difficulty"):
                        iv = self.uncertainty_estimator.predict_intervals(
                            y_rec,
                            ch,
                            n_healthy_total[is_faulty],
                            feature_df=masked_inputs.loc[is_faulty],
                        )
                    else:
                        iv = self.uncertainty_estimator.predict_intervals(
                            y_rec, ch, n_healthy_total[is_faulty]
                        )
                    iv_by_ch[ch] = iv
            rec_means[ch] = obs

        records: list[dict] = []
        if include_provenance:
            cycle_indices = df["parent_cycle_index"].to_numpy(dtype=np.int64)
            faulty_pos_map = {
                ch: {
                    idx: k
                    for k, idx in enumerate(df.index[pred_mask_df[ch].to_numpy(dtype=bool)])
                }
                for ch in PHYSICAL_CHANNELS
            }
            for pos, row_idx in enumerate(df.index):
                healthy_sensors = [
                    ch for ch in PHYSICAL_CHANNELS if int(pred_mask_df.loc[row_idx, ch]) == 0
                ]
                for ch in PHYSICAL_CHANNELS:
                    is_f = int(pred_mask_df.loc[row_idx, ch]) == 1
                    contrib = [s for s in healthy_sensors if s != ch] if is_f else [ch]
                    pred_unc = None
                    val_status = "DIRECT_OBSERVATION"
                    if is_f:
                        if ch in iv_by_ch:
                            k_pos = faulty_pos_map[ch][row_idx]
                            iv = iv_by_ch[ch]
                            abstain_flag = bool(iv["abstain"][k_pos])
                            pred_unc = {
                                "lower": float(iv["lower"][k_pos]),
                                "upper": float(iv["upper"][k_pos]),
                                "half_width": float(iv["half_width"][k_pos]),
                                "abstain": abstain_flag,
                            }
                            val_status = (
                                "ABSTAINED_INSUFFICIENT_EVIDENCE"
                                if abstain_flag
                                else "RECONSTRUCTED_ACCEPTED"
                            )
                        else:
                            val_status = "UNVALIDATED_RECONSTRUCTION"
                    records.append(
                        {
                            "cycle_index": int(cycle_indices[pos]),
                            "sensor": ch,
                            "health_state": "FAULTY" if is_f else "HEALTHY",
                            "measurement_status": "RECONSTRUCTED" if is_f else "OBSERVED",
                            "is_inferred": is_f,
                            "fault_prob": float(probs_df.loc[row_idx, ch]),
                            "value_mean": float(rec_means.loc[row_idx, ch]),
                            "contributing_sensors": contrib,
                            "reconstruction_method": (
                                self.reconstructor.name if is_f else "direct_observation"
                            ),
                            "prediction_uncertainty": pred_unc,
                            "validation_status": val_status,
                        }
                    )

        return PipelineOutput(
            reconstructed_means=rec_means,
            predicted_fault_masks=pred_mask_df,
            predicted_fault_probs=probs_df,
            provenance_records=records,
        )
