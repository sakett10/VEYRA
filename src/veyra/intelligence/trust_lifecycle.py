"""Dynamic 7-state sensor trust lifecycle and recovery validation (P26)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np


class TrustLifecycleState(StrEnum):
    HEALTHY = "HEALTHY"
    SUSPECT = "SUSPECT"
    DEGRADED = "DEGRADED"
    QUARANTINED = "QUARANTINED"
    RECOVERING = "RECOVERING"
    VALIDATED = "VALIDATED"


@dataclass
class TrustStepRecord:
    prev_state: TrustLifecycleState
    new_state: TrustLifecycleState
    trust_score: float
    clean_streak: int
    ewma_res: float
    recovery_attempts: int
    reason: str


class DynamicSensorTrustManager:
    """Persistent 7-state sensor trust lifecycle with hysteresis and recovery validation.

    Lifecycle:
    HEALTHY -> SUSPECT -> DEGRADED -> QUARANTINED -> RECOVERING -> VALIDATED -> HEALTHY
    Any validation failure during RECOVERING or VALIDATED returns to QUARANTINED.
    """

    def __init__(
        self,
        suspect_thresh: float = 0.25,
        degraded_thresh: float = 0.40,
        quarantine_thresh: float = 0.55,
        recovery_prob_thresh: float = 0.30,
        required_clean_cycles: int = 3,
        ewma_beta: float = 0.50,
        ewma_thresh: float = 0.85,
        max_escalation: int = 3,
    ) -> None:
        self.suspect_thresh = suspect_thresh
        self.degraded_thresh = degraded_thresh
        self.quarantine_thresh = quarantine_thresh
        self.recovery_prob_thresh = recovery_prob_thresh
        self.required_clean_cycles = required_clean_cycles
        self.ewma_beta = ewma_beta
        self.ewma_thresh = ewma_thresh
        self.max_escalation = max_escalation

    def step(
        self,
        prev_state: TrustLifecycleState,
        clean_streak: int,
        ewma_res: float,
        recovery_attempts: int,
        fault_prob: float,
        is_missing: bool,
        obs_mean: float,
        rec_mean: float,
        conformal_half_width: float,
        gate_rejected: bool = False,
        n_healthy_cross_modal: int = 1,
        regime_entropy: float = 0.0,
    ) -> TrustStepRecord:
        """Advance sensor trust lifecycle by one cycle with full audit record."""
        reg_pen = 1.0 - 0.15 * float(np.clip(regime_entropy, 0.0, 1.0))

        if is_missing or n_healthy_cross_modal < 1:
            new_att = recovery_attempts + (
                1
                if prev_state in (TrustLifecycleState.RECOVERING, TrustLifecycleState.VALIDATED)
                else 0
            )
            reason = "missing_observation" if is_missing else "insufficient_independent_evidence"
            return TrustStepRecord(
                prev_state=prev_state,
                new_state=TrustLifecycleState.QUARANTINED,
                trust_score=0.0,
                clean_streak=0,
                ewma_res=1.0,
                recovery_attempts=new_att,
                reason=reason,
            )

        hw = float(conformal_half_width)
        valid_vals = (
            np.isfinite(hw) and hw > 0.0 and np.isfinite(obs_mean) and np.isfinite(rec_mean)
        )
        if valid_vals:
            norm_res = abs(obs_mean - rec_mean) / max(hw, 1e-12)
            bounded_res = (
                min(norm_res, 2.0) if fault_prob >= self.recovery_prob_thresh else norm_res
            )
            new_ewma = self.ewma_beta * bounded_res + (1.0 - self.ewma_beta) * float(ewma_res)
            agrees = (abs(obs_mean - rec_mean) <= hw) and (new_ewma <= self.ewma_thresh)
        else:
            new_ewma = 1.0
            agrees = False

        looks_clean = (not gate_rejected) and (fault_prob < self.recovery_prob_thresh) and agrees
        req_cycles = self.required_clean_cycles + min(recovery_attempts, self.max_escalation)

        # Quarantine / Recovering / Validated transitions
        if prev_state == TrustLifecycleState.QUARANTINED:
            if looks_clean:
                return TrustStepRecord(
                    prev_state,
                    TrustLifecycleState.RECOVERING,
                    0.20 * reg_pen,
                    1,
                    new_ewma,
                    recovery_attempts,
                    "entered_recovering_streak_1",
                )
            return TrustStepRecord(
                prev_state,
                TrustLifecycleState.QUARANTINED,
                0.0,
                0,
                new_ewma,
                recovery_attempts,
                "remained_quarantined",
            )

        if prev_state == TrustLifecycleState.RECOVERING:
            if looks_clean:
                new_streak = clean_streak + 1
                if new_streak >= req_cycles:
                    return TrustStepRecord(
                        prev_state,
                        TrustLifecycleState.VALIDATED,
                        0.65 * reg_pen,
                        new_streak,
                        new_ewma,
                        recovery_attempts,
                        f"validated_after_{new_streak}_clean_cycles",
                    )
                return TrustStepRecord(
                    prev_state,
                    TrustLifecycleState.RECOVERING,
                    float(np.clip(0.20 + 0.10 * new_streak, 0.20, 0.55)) * reg_pen,
                    new_streak,
                    new_ewma,
                    recovery_attempts,
                    f"recovering_streak_{new_streak}_of_{req_cycles}",
                )
            return TrustStepRecord(
                prev_state,
                TrustLifecycleState.QUARANTINED,
                0.0,
                0,
                new_ewma,
                recovery_attempts + 1,
                "recovery_validation_failed",
            )

        if prev_state == TrustLifecycleState.VALIDATED:
            if looks_clean:
                return TrustStepRecord(
                    prev_state,
                    TrustLifecycleState.HEALTHY,
                    float(np.clip((1.0 - fault_prob) * reg_pen, 0.70, 1.0)),
                    clean_streak + 1,
                    new_ewma,
                    recovery_attempts,
                    "readmitted_to_healthy_after_validation",
                )
            return TrustStepRecord(
                prev_state,
                TrustLifecycleState.QUARANTINED,
                0.0,
                0,
                new_ewma,
                recovery_attempts + 1,
                "validated_confirmation_failed",
            )

        # HEALTHY / SUSPECT / DEGRADED transitions
        if fault_prob >= self.quarantine_thresh or gate_rejected:
            return TrustStepRecord(
                prev_state,
                TrustLifecycleState.QUARANTINED,
                0.0,
                0,
                new_ewma,
                recovery_attempts,
                "fault_or_gate_rejected_quarantined",
            )
        if fault_prob >= self.degraded_thresh or (
            valid_vals and new_ewma > self.ewma_thresh and abs(obs_mean - rec_mean) > hw
        ):
            return TrustStepRecord(
                prev_state,
                TrustLifecycleState.DEGRADED,
                float(np.clip((1.0 - fault_prob) * 0.65 * reg_pen, 0.15, 0.60)),
                0,
                new_ewma,
                recovery_attempts,
                "degraded_fault_or_ewma_exceedance",
            )
        if fault_prob >= self.suspect_thresh or (valid_vals and new_ewma > self.ewma_thresh):
            return TrustStepRecord(
                prev_state,
                TrustLifecycleState.SUSPECT,
                float(np.clip((1.0 - fault_prob) * 0.85 * reg_pen, 0.40, 0.80)),
                0,
                new_ewma,
                recovery_attempts,
                "suspect_elevated_prob_or_ewma",
            )

        # Clean observation from HEALTHY, SUSPECT, or DEGRADED
        if prev_state in (TrustLifecycleState.SUSPECT, TrustLifecycleState.DEGRADED):
            if looks_clean:
                return TrustStepRecord(
                    prev_state,
                    TrustLifecycleState.VALIDATED,
                    0.75 * reg_pen,
                    1,
                    new_ewma,
                    recovery_attempts,
                    "cleared_to_validated",
                )
            return TrustStepRecord(
                prev_state,
                prev_state,
                0.50 * reg_pen,
                0,
                new_ewma,
                recovery_attempts,
                "remained_non_healthy",
            )

        # prev_state == HEALTHY
        new_streak = clean_streak + 1 if looks_clean else 0
        new_att = 0 if new_streak >= self.required_clean_cycles else recovery_attempts
        return TrustStepRecord(
            TrustLifecycleState.HEALTHY,
            TrustLifecycleState.HEALTHY,
            float(np.clip((1.0 - fault_prob) * reg_pen, 0.0, 1.0)),
            new_streak,
            new_ewma,
            new_att,
            "healthy_confirmed",
        )
