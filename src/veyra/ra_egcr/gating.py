"""Evidence-gated reconstruction acceptance (`ACCEPT`, `DEGRADED`, `REJECT`) for RA-EGCR."""

from __future__ import annotations

from enum import StrEnum

import numpy as np

from veyra.ra_egcr.regime import MODALITY_SENSORS, SENSOR_MODALITY


class GateDecision(StrEnum):
    ACCEPT = "ACCEPT"
    DEGRADED = "DEGRADED"
    REJECT = "REJECT"


class EvidenceGate:
    """Formal reconstruction acceptance gate checking:
    1. Donor sufficiency (total healthy donors >= min_healthy_sensors AND >= 1 cross-modal donor)
    2. Physical plausibility (prediction within train_bounds +/- margin * sigma)
    3. Conformal uncertainty width ratio (accept_width_ratio / reject_width_ratio)
    4. Independent pathway agreement (|y_primary - y_cross_modal| / max(half_width, eps))
    5. Calibration/regime support (sparse_fallback, regime_uncertain, same-modality loss)
    """

    def __init__(
        self,
        min_healthy_sensors: int = 8,
        accept_width_ratio: float = 0.45,
        reject_width_ratio: float = 0.65,
        pathway_agree_thresh: float = 2.0,
        reject_pathway_thresh: float = 25.0,
        plausibility_margin_sigma: float = 1.0,
        accept_width_ratios: dict[str, float] | None = None,
        reject_width_ratios: dict[str, float] | None = None,
    ) -> None:
        self.min_healthy_sensors = min_healthy_sensors
        self.accept_width_ratio = accept_width_ratio
        self.reject_width_ratio = reject_width_ratio
        self.pathway_agree_thresh = pathway_agree_thresh
        self.reject_pathway_thresh = reject_pathway_thresh
        self.plausibility_margin_sigma = plausibility_margin_sigma
        self.accept_width_ratios = dict(accept_width_ratios) if accept_width_ratios else {}
        self.reject_width_ratios = dict(reject_width_ratios) if reject_width_ratios else {}

    def evaluate(
        self,
        target_ch: str,
        y_primary: np.ndarray,
        y_cross_modal: np.ndarray,
        interval_width: np.ndarray,
        channel_scale: float,
        train_bounds: tuple[float, float],
        n_healthy_neighbors: np.ndarray,
        n_healthy_same_modality: np.ndarray,
        n_healthy_cross_modal: np.ndarray,
        sparse_fallback: np.ndarray | None = None,
        regime_uncertain: np.ndarray | None = None,
    ) -> dict[str, np.ndarray]:
        n = len(y_primary)
        sigma = max(float(channel_scale), 1e-12)
        lo_bound = train_bounds[0] - self.plausibility_margin_sigma * sigma
        hi_bound = train_bounds[1] + self.plausibility_margin_sigma * sigma

        finite_ok = np.isfinite(y_primary) & np.isfinite(interval_width)
        donors_ok = (n_healthy_neighbors >= self.min_healthy_sensors) & (
            n_healthy_cross_modal >= 1
        )
        plausible_ok = finite_ok & (y_primary >= lo_bound) & (y_primary <= hi_bound)

        norm_width = interval_width / sigma
        acc_ratio = float(self.accept_width_ratios.get(target_ch, self.accept_width_ratio))
        rej_ratio = float(self.reject_width_ratios.get(target_ch, self.reject_width_ratio))
        width_reject = norm_width > rej_ratio
        width_degraded = (norm_width > acc_ratio) & (~width_reject)

        half_w = np.maximum(0.5 * interval_width, 0.05 * sigma)
        xm_finite = np.isfinite(y_cross_modal)
        path_discrepancy = np.where(xm_finite, np.abs(y_primary - y_cross_modal) / half_w, np.inf)
        pathway_disagree = (~xm_finite) | (path_discrepancy > self.pathway_agree_thresh)
        pathway_reject = xm_finite & (path_discrepancy > self.reject_pathway_thresh)

        sparse_arr = (
            np.asarray(sparse_fallback, dtype=bool)
            if sparse_fallback is not None
            else np.zeros(n, dtype=bool)
        )
        reg_unc_arr = (
            np.asarray(regime_uncertain, dtype=bool)
            if regime_uncertain is not None
            else np.zeros(n, dtype=bool)
        )

        target_mod = SENSOR_MODALITY[target_ch]
        has_same_mod_peers = len(MODALITY_SENSORS[target_mod]) > 1
        same_mod_lost = has_same_mod_peers & (n_healthy_same_modality == 0)

        reject_mask = (
            (~finite_ok) | (~donors_ok) | (~plausible_ok) | width_reject | pathway_reject
        )
        degraded_mask = (~reject_mask) & (
            width_degraded | pathway_disagree | sparse_arr | reg_unc_arr | same_mod_lost
        )

        decisions = np.full(n, str(GateDecision.ACCEPT), dtype=object)
        decisions[degraded_mask] = str(GateDecision.DEGRADED)
        decisions[reject_mask] = str(GateDecision.REJECT)

        return {
            "decision": decisions,
            "reject": reject_mask,
            "degraded": degraded_mask,
            "accept": (~reject_mask) & (~degraded_mask),
            "norm_width": norm_width,
            "path_discrepancy": path_discrepancy,
            "donors_ok": donors_ok,
            "plausible_ok": plausible_ok,
        }
