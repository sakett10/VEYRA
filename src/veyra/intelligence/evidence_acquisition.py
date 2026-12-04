"""Advisory active evidence acquisition via counterfactual uncertainty reduction (P26)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.ra_egcr.conformal import RegimeAwareConformalEstimator
from veyra.ra_egcr.reconstruction import MultiPathwayReconstructor
from veyra.ra_egcr.regime import SENSOR_MODALITY, OperatingRegimeEstimator


class ActiveEvidenceAcquisitionEngine:
    """Ranks missing/unreliable candidate sensors by counterfactual uncertainty reduction.

    This is strictly an advisory recommendation engine; it never claims to physically
    actuate or repair sensors, and never confuses cross-sensor correlation with causation.
    """

    def __init__(
        self,
        reconstructor: MultiPathwayReconstructor,
        uncertainty: RegimeAwareConformalEstimator,
        regime_estimator: OperatingRegimeEstimator,
        channel_scales: dict[str, float],
        reference_medians: dict[str, float] | None = None,
    ) -> None:
        self.reconstructor = reconstructor
        self.uncertainty = uncertainty
        self.regime_estimator = regime_estimator
        self.channel_scales = dict(channel_scales)
        self.reference_medians = dict(reference_medians) if reference_medians else {}

    def recommend(
        self,
        masked_row_df: pd.DataFrame,
        row_masks: pd.Series,
        target_ch: str,
        candidate_values_df: pd.DataFrame | None = None,
    ) -> dict[str, object]:
        """Recommend which missing/faulty sensor would most reduce reconstruction width."""
        if len(masked_row_df) != 1:
            raise ValueError("masked_row_df must contain exactly 1 row.")

        sigma = max(float(self.channel_scales[target_ch]), 1e-12)
        reg_now = self.regime_estimator.predict_regime(masked_row_df)
        yp_now = self.reconstructor.predict_channel(masked_row_df, target_ch)
        iv_now = self.uncertainty.predict_intervals(
            yp_now,
            target_ch,
            masked_row_df,
            regime_id=reg_now["regime_id"],
            regime_probs=reg_now["probs"],
            regime_uncertain=reg_now["uncertain"],
            regime_classes=reg_now.get("classes"),
        )
        current_width = float(iv_now["width"][0])
        current_norm_width = current_width / sigma

        missing_candidates = [
            ch for ch in PHYSICAL_CHANNELS if ch != target_ch and int(row_masks[ch]) == 1
        ]
        avail_modalities = sorted(
            {
                SENSOR_MODALITY[ch]
                for ch in PHYSICAL_CHANNELS
                if ch != target_ch and int(row_masks[ch]) == 0
            }
        )

        if not missing_candidates:
            return {
                "target_sensor": target_ch,
                "current_width": current_width,
                "current_norm_width": current_norm_width,
                "missing_candidates": [],
                "available_modalities": avail_modalities,
                "recommended_sensor": None,
                "recommended_modality": None,
                "expected_new_width": current_width,
                "expected_width_reduction": 0.0,
                "expected_reduction_pct": 0.0,
                "rankings": [],
                "explanation": "All 13 neighbor sensors are already available.",
            }

        rankings: list[dict[str, object]] = []
        for cand in missing_candidates:
            cf_df = masked_row_df.copy()
            if candidate_values_df is not None:
                for suf in CYCLE_FEATURE_SUFFIXES:
                    col = f"{cand}_{suf}"
                    if col in candidate_values_df.columns:
                        cf_df[col] = candidate_values_df[col].to_numpy(dtype=np.float64)
            else:
                # Counterfactual nominal probe at training median (mean) and zero slope/std fallback
                med = self.reference_medians.get(cand, 0.0)
                for suf in CYCLE_FEATURE_SUFFIXES:
                    cf_df[f"{cand}_{suf}"] = (
                        med if suf in ("mean", "min", "max", "q25", "q75") else 0.0
                    )

            reg_cf = self.regime_estimator.predict_regime(cf_df)
            yp_cf = self.reconstructor.predict_channel(cf_df, target_ch)
            iv_cf = self.uncertainty.predict_intervals(
                yp_cf,
                target_ch,
                cf_df,
                regime_id=reg_cf["regime_id"],
                regime_probs=reg_cf["probs"],
                regime_uncertain=reg_cf["uncertain"],
                regime_classes=reg_cf.get("classes"),
            )
            new_w = float(iv_cf["width"][0])
            red = (
                current_width - new_w if np.isfinite(current_width) and np.isfinite(new_w) else 0.0
            )
            rankings.append(
                {
                    "sensor": cand,
                    "modality": SENSOR_MODALITY[cand],
                    "same_modality": SENSOR_MODALITY[cand] == SENSOR_MODALITY[target_ch],
                    "expected_new_width": new_w,
                    "width_reduction": red,
                    "reduction_pct": float(100.0 * red / max(current_width, 1e-12))
                    if np.isfinite(current_width)
                    else 0.0,
                }
            )

        rankings.sort(key=lambda r: (float(r["width_reduction"]), r["same_modality"]), reverse=True)
        best = rankings[0]
        rec_s = str(best["sensor"])
        rec_m = str(best["modality"])
        red_pct = float(best["reduction_pct"])
        explanation = (
            f"{target_ch} ({SENSOR_MODALITY[target_ch]}) reconstruction width is "
            f"{current_norm_width:.2f}*sigma with {len(avail_modalities)}/5 modalities available. "
            f"Acquiring {rec_s} ({rec_m}) yields the largest estimated conformal width reduction "
            f"({red_pct:.1f}%)."
        )
        return {
            "target_sensor": target_ch,
            "current_width": current_width,
            "current_norm_width": current_norm_width,
            "missing_candidates": missing_candidates,
            "available_modalities": avail_modalities,
            "recommended_sensor": rec_s,
            "recommended_modality": rec_m,
            "expected_new_width": float(best["expected_new_width"]),
            "expected_width_reduction": float(best["width_reduction"]),
            "expected_reduction_pct": red_pct,
            "rankings": rankings,
            "explanation": explanation,
        }
