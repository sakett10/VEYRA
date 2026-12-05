"""Sequential sensor recovery state machine with EWMA residual check and escalation."""

from __future__ import annotations

import numpy as np

from veyra.reliability.recovery import SensorState


class SequentialRecoveryMonitor:
    """Formal sequential recovery monitor with:
    - Mandatory minimum clean dwell time `required_clean_cycles` (escalating on repeated failures)
    - Single-cycle conformal bound check (`|obs - rec| <= conformal_half_width`)
    - Sequential EWMA normalized residual check (`ewma_res <= ewma_thresh`) to catch
      persistent low-magnitude bias or drift
    - Strict quarantine on missingness or `REJECT` gate decision
    """

    def __init__(
        self,
        degraded_thresh: float = 0.35,
        quarantine_thresh: float = 0.50,
        recovery_prob_thresh: float = 0.30,
        required_clean_cycles: int = 3,
        ewma_beta: float = 0.50,
        ewma_thresh: float = 0.85,
        max_escalation: int = 3,
    ) -> None:
        self.degraded_thresh = degraded_thresh
        self.quarantine_thresh = quarantine_thresh
        self.recovery_prob_thresh = recovery_prob_thresh
        self.required_clean_cycles = required_clean_cycles
        self.ewma_beta = ewma_beta
        self.ewma_thresh = ewma_thresh
        self.max_escalation = max_escalation

    def step(
        self,
        prev_state: SensorState,
        clean_streak: int,
        ewma_res: float,
        recovery_attempts: int,
        fault_prob: float,
        is_missing: bool,
        obs_mean: float,
        rec_mean: float,
        conformal_half_width: float,
        gate_rejected: bool = False,
    ) -> tuple[SensorState, int, float, int]:
        """Advance one cycle: returns (new_state, new_streak, new_ewma, new_attempts)."""
        if is_missing:
            new_att = recovery_attempts + (1 if prev_state == SensorState.RECOVERING else 0)
            return SensorState.MISSING, 0, 1.0, new_att

        hw = float(conformal_half_width)
        valid_vals = (
            np.isfinite(hw)
            and hw > 0.0
            and np.isfinite(obs_mean)
            and np.isfinite(rec_mean)
        )
        if valid_vals and not gate_rejected:
            norm_res = abs(obs_mean - rec_mean) / max(hw, 1e-12)
            # Clamp single-step contribution while quarantined/faulty so pre-recovery
            # fault magnitude does not create unbounded decay lag after true repair.
            bounded_res = (
                min(norm_res, 2.0)
                if (
                    fault_prob >= self.recovery_prob_thresh
                    or prev_state in (SensorState.QUARANTINED, SensorState.MISSING)
                )
                else norm_res
            )
            new_ewma = self.ewma_beta * bounded_res + (1.0 - self.ewma_beta) * float(ewma_res)
            agrees = (abs(obs_mean - rec_mean) <= hw) and (new_ewma <= self.ewma_thresh)
        else:
            new_ewma = 1.0
            agrees = False

        looks_clean = (not gate_rejected) and (fault_prob < self.recovery_prob_thresh) and agrees
        req_cycles = self.required_clean_cycles + min(recovery_attempts, self.max_escalation)

        if prev_state in (SensorState.QUARANTINED, SensorState.MISSING, SensorState.RECOVERING):
            if looks_clean:
                new_streak = clean_streak + 1
                if new_streak >= req_cycles:
                    return SensorState.HEALTHY, new_streak, new_ewma, recovery_attempts
                return SensorState.RECOVERING, new_streak, new_ewma, recovery_attempts
            new_att = recovery_attempts + (1 if prev_state == SensorState.RECOVERING else 0)
            return SensorState.QUARANTINED, 0, new_ewma, new_att

        if prev_state == SensorState.DEGRADED:
            if fault_prob >= self.degraded_thresh or gate_rejected:
                return SensorState.QUARANTINED, 0, new_ewma, recovery_attempts
            if looks_clean:
                new_streak = clean_streak + 1
                if new_streak >= req_cycles:
                    return SensorState.HEALTHY, new_streak, new_ewma, recovery_attempts
                return SensorState.RECOVERING, new_streak, new_ewma, recovery_attempts
            return SensorState.QUARANTINED, 0, new_ewma, recovery_attempts

        # prev_state == HEALTHY
        if fault_prob >= self.quarantine_thresh or gate_rejected:
            return SensorState.QUARANTINED, 0, new_ewma, recovery_attempts
        if fault_prob >= self.degraded_thresh or (
            valid_vals and new_ewma > self.ewma_thresh and abs(obs_mean - rec_mean) > hw
        ):
            return SensorState.DEGRADED, 0, new_ewma, recovery_attempts
        new_streak = clean_streak + 1 if looks_clean else 0
        new_att = 0 if new_streak >= self.required_clean_cycles else recovery_attempts
        return SensorState.HEALTHY, new_streak, new_ewma, new_att
