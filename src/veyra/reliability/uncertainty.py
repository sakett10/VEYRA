"""Split conformal prediction intervals and confidence-based abstention (T015)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.reconstruction import CrossSensorHGBReconstructor, mask_faulty_channels


class ConformalUncertaintyEstimator:
    """Split-conformal interval estimator with evidence-gated abstention (D007).

    Calibrated strictly on held-out validation residuals (never test data).
    """

    def __init__(
        self,
        alpha: float = 0.10,
        min_healthy_sensors: int = 8,
        abstain_width_ratio: float = 2.0,
    ) -> None:
        self.alpha = alpha
        self.min_healthy_sensors = min_healthy_sensors
        self.abstain_width_ratio = abstain_width_ratio
        self.quantiles_: dict[str, float] = {}
        self.channel_scales_: dict[str, float] = {}

    def fit_calibration(
        self,
        reconstructor: CrossSensorHGBReconstructor,
        val_df: pd.DataFrame,
        clean_features_df: pd.DataFrame,
        channel_scales: dict[str, float],
    ) -> ConformalUncertaintyEstimator:
        """Calibrate per-channel conformal quantiles on validation residuals."""
        if not (0.0 < self.alpha < 1.0):
            raise ValueError(f"alpha must be in (0, 1), got {self.alpha}")
        self.channel_scales_ = dict(channel_scales)
        clean_indexed = clean_features_df.set_index("cycle_index")
        parent_idx = val_df["parent_cycle_index"].to_numpy(dtype=np.int64)

        mask_df = pd.DataFrame(
            {ch: val_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
            index=val_df.index,
        )
        masked_inputs = mask_faulty_channels(val_df, mask_df)

        self.quantiles_ = {}
        for ch in PHYSICAL_CHANNELS:
            target_mask = val_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
            if not target_mask.any():
                self.quantiles_[ch] = float(channel_scales[ch])
                continue
            y_true = clean_indexed.loc[parent_idx[target_mask], f"{ch}_mean"].to_numpy(
                dtype=np.float64
            )
            y_pred = reconstructor.predict_channel(masked_inputs.loc[target_mask], ch)
            residuals = np.abs(y_true - y_pred)
            n = len(residuals)
            # Finite-sample conformal quantile level ceil((n+1)*(1-alpha))/n
            q_level = min(1.0, float(np.ceil((n + 1) * (1.0 - self.alpha)) / n))
            self.quantiles_[ch] = float(np.quantile(residuals, q_level, method="higher"))
        return self

    def predict_intervals(
        self,
        y_pred: np.ndarray,
        target_ch: str,
        n_healthy_neighbors: np.ndarray,
    ) -> dict[str, np.ndarray]:
        """Return lower, upper, half_width, and abstain boolean mask."""
        base_q = self.quantiles_[target_ch]
        # Inflate uncertainty smoothly when fewer healthy neighbor sensors are available
        neighbor_factor = np.sqrt(13.0 / np.maximum(n_healthy_neighbors, 1))
        half_width = base_q * neighbor_factor
        width = 2.0 * half_width

        insufficient_neighbors = n_healthy_neighbors < self.min_healthy_sensors
        excessive_width = width > (self.abstain_width_ratio * self.channel_scales_[target_ch])
        abstain = insufficient_neighbors | excessive_width

        return {
            "lower": y_pred - half_width,
            "upper": y_pred + half_width,
            "half_width": half_width,
            "width": width,
            "abstain": abstain,
        }


def evaluate_uncertainty_and_abstention(
    estimator: ConformalUncertaintyEstimator,
    reconstructor: CrossSensorHGBReconstructor,
    eval_df: pd.DataFrame,
    clean_features_df: pd.DataFrame,
    fault_mask_df: pd.DataFrame | None = None,
) -> dict:
    """Evaluate empirical prediction-interval coverage, width, and selective risk."""
    clean_indexed = clean_features_df.set_index("cycle_index")
    parent_idx = eval_df["parent_cycle_index"].to_numpy(dtype=np.int64)

    if fault_mask_df is None:
        mask_df = pd.DataFrame(
            {ch: eval_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
            index=eval_df.index,
        )
    else:
        mask_df = fault_mask_df

    masked_inputs = mask_faulty_channels(eval_df, mask_df)
    all_covered: list[np.ndarray] = []
    all_widths: list[np.ndarray] = []
    all_abstain: list[np.ndarray] = []
    all_abs_err: list[np.ndarray] = []
    per_sensor: dict[str, dict[str, float]] = {}

    n_healthy_total = (14 - mask_df.sum(axis=1)).to_numpy(dtype=np.int64)

    for ch in PHYSICAL_CHANNELS:
        target_mask = eval_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not target_mask.any():
            continue
        y_true = clean_indexed.loc[parent_idx[target_mask], f"{ch}_mean"].to_numpy(dtype=np.float64)
        y_pred = reconstructor.predict_channel(masked_inputs.loc[target_mask], ch)

        # Number of healthy neighbors (excluding target_ch if it was healthy)
        ch_faulty = mask_df.loc[target_mask, ch].to_numpy(dtype=np.int64)
        n_neighbors = n_healthy_total[target_mask] - (1 - ch_faulty)

        if hasattr(estimator, "fit_difficulty"):
            iv = estimator.predict_intervals(
                y_pred, ch, n_neighbors, feature_df=masked_inputs.loc[target_mask]
            )
        else:
            iv = estimator.predict_intervals(y_pred, ch, n_neighbors)
        covered = (y_true >= iv["lower"]) & (y_true <= iv["upper"])
        abs_err = np.abs(y_true - y_pred)
        accepted = ~iv["abstain"]

        all_covered.append(covered)
        all_widths.append(iv["width"])
        all_abstain.append(iv["abstain"])
        all_abs_err.append(abs_err)

        per_sensor[ch] = {
            "coverage": float(covered.mean()),
            "selective_interval_coverage": (
                float(covered[accepted].mean()) if accepted.any() else float("nan")
            ),
            "mean_width": float(iv["width"].mean()),
            "abstention_rate": float(iv["abstain"].mean()),
            "selective_mae": float(abs_err[accepted].mean()) if accepted.any() else float("nan"),
        }

    if not all_covered:
        return {
            "empirical_coverage": float("nan"),
            "target_coverage": 1.0 - estimator.alpha,
            "mean_interval_width": float("nan"),
            "selective_coverage": float("nan"),
            "acceptance_rate": float("nan"),
            "selective_interval_coverage": float("nan"),
            "abstention_rate": float("nan"),
            "selective_mae": float("nan"),
            "unselective_mae": float("nan"),
            "per_sensor": per_sensor,
        }

    cov_cat = np.concatenate(all_covered)
    wid_cat = np.concatenate(all_widths)
    abs_cat = np.concatenate(all_abstain)
    err_cat = np.concatenate(all_abs_err)
    acc_cat = ~abs_cat

    return {
        "empirical_coverage": float(cov_cat.mean()),
        "target_coverage": 1.0 - estimator.alpha,
        "mean_interval_width": float(wid_cat.mean()),
        "selective_coverage": float(acc_cat.mean()),
        "acceptance_rate": float(acc_cat.mean()),
        "selective_interval_coverage": (
            float(cov_cat[acc_cat].mean()) if acc_cat.any() else float("nan")
        ),
        "abstention_rate": float(abs_cat.mean()),
        "selective_mae": float(err_cat[acc_cat].mean()) if acc_cat.any() else float("nan"),
        "unselective_mae": float(err_cat.mean()),
        "per_sensor": per_sensor,
    }
