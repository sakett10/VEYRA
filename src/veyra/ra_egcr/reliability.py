"""Non-double-counting dynamic reliability estimator for RA-EGCR."""

from __future__ import annotations

import numpy as np

from veyra.ra_egcr.gating import GateDecision
from veyra.ra_egcr.regime import MODALITY_SENSORS, SENSOR_MODALITY


class DynamicReliabilityEstimator:
    """Computes internal heuristic, non-double-counted reliability scores in [0, 1].

    Design (internal reliability weight, not a statistically calibrated probability):
    - Observed non-faulty sensors: scales `(1 - detector_score)` (where `detector_score`
      is the uncalibrated detector anomaly score incorporating missingness, variance, and
      consistency features) penalized only by orthogonal operating-regime uncertainty
      `1 - lambda * H_reg`. Does NOT multiply again by `exp(-c * |z|)` to avoid
      double-counting consistency residuals.
    - Reconstructed sensors:
      - `REJECT` -> `0.0`
      - `DEGRADED` -> capped at `0.25`
      - `ACCEPT` -> capped at `0.50`, scaled by width ratio, same-modality donor retention,
        and regime certainty.
    """

    def __init__(
        self,
        regime_entropy_weight: float = 0.15,
        reject_width_ratio: float = 0.65,
        reject_width_ratios: dict[str, float] | None = None,
    ) -> None:
        self.regime_entropy_weight = regime_entropy_weight
        self.reject_width_ratio = reject_width_ratio
        self.reject_width_ratios = dict(reject_width_ratios) if reject_width_ratios else {}

    def score_observed(
        self,
        fault_prob: np.ndarray,
        obs_finite: np.ndarray,
        regime_entropy: np.ndarray,
    ) -> np.ndarray:
        reg_factor = 1.0 - self.regime_entropy_weight * np.clip(regime_entropy, 0.0, 1.0)
        rel = (1.0 - np.clip(fault_prob, 0.0, 1.0)) * reg_factor
        rel = np.where(obs_finite, rel, 0.0)
        return np.clip(rel, 0.0, 1.0)

    def score_reconstructed(
        self,
        target_ch: str,
        gate_decisions: np.ndarray,
        norm_width: np.ndarray,
        n_healthy_same_modality: np.ndarray,
        regime_entropy: np.ndarray,
    ) -> np.ndarray:
        n = len(gate_decisions)
        reg_factor = 1.0 - self.regime_entropy_weight * np.clip(regime_entropy, 0.0, 1.0)
        rej_ratio = float(self.reject_width_ratios.get(target_ch, self.reject_width_ratio))
        width_factor = np.clip(
            1.0 - norm_width / max(rej_ratio, 1e-6), 0.10, 1.0
        )

        target_mod = SENSOR_MODALITY[target_ch]
        n_peers = max(len(MODALITY_SENSORS[target_mod]) - 1, 1)
        if len(MODALITY_SENSORS[target_mod]) > 1:
            donor_factor = 0.60 + 0.40 * np.clip(n_healthy_same_modality / n_peers, 0.0, 1.0)
        else:
            donor_factor = np.ones(n, dtype=np.float64)

        rel = np.zeros(n, dtype=np.float64)
        is_accept = gate_decisions == str(GateDecision.ACCEPT)
        is_degraded = gate_decisions == str(GateDecision.DEGRADED)

        rel[is_accept] = np.clip(
            0.50 * width_factor[is_accept] * donor_factor[is_accept] * reg_factor[is_accept],
            0.05,
            0.50,
        )
        rel[is_degraded] = np.clip(
            0.25 * width_factor[is_degraded] * donor_factor[is_degraded] * reg_factor[is_degraded],
            0.05,
            0.25,
        )
        return rel
