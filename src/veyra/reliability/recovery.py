"""Sensor quarantine and recovery validation state machine (T016)."""

from __future__ import annotations

from enum import StrEnum

import numpy as np
import pandas as pd

from veyra.models.detection import MLSensorFaultDetector
from veyra.models.reconstruction import CrossSensorHGBReconstructor, mask_faulty_channels


class SensorState(StrEnum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    MISSING = "MISSING"
    QUARANTINED = "QUARANTINED"
    RECOVERING = "RECOVERING"


class SensorRecoveryMonitor:
    """Tracks per-sensor health transitions and validates returning sensors before trust."""

    def __init__(
        self,
        degraded_thresh: float = 0.35,
        quarantine_thresh: float = 0.50,
        recovery_prob_thresh: float = 0.30,
        validation_tol: float = 2.0,
        required_clean_cycles: int = 3,
    ) -> None:
        self.degraded_thresh = degraded_thresh
        self.quarantine_thresh = quarantine_thresh
        self.recovery_prob_thresh = recovery_prob_thresh
        self.validation_tol = validation_tol
        self.required_clean_cycles = required_clean_cycles

    def step(
        self,
        prev_state: SensorState,
        clean_streak: int,
        fault_prob: float,
        is_missing: bool,
        obs_mean: float,
        rec_mean: float,
        tol_scale: float,
        conformal_half_width: float | None = None,
        abstain: bool = False,
    ) -> tuple[SensorState, int]:
        """Advance one cycle in the quarantine/recovery state machine."""
        if is_missing:
            return SensorState.MISSING, 0

        tol_bound = (
            float(conformal_half_width)
            if conformal_half_width is not None
            else self.validation_tol * tol_scale
        )
        tol_ok = (
            np.isfinite(tol_bound)
            and tol_bound >= 0.0
            and np.isfinite(obs_mean)
            and np.isfinite(rec_mean)
        )
        agrees_with_neighbors = bool(tol_ok and abs(obs_mean - rec_mean) <= tol_bound)
        looks_clean = fault_prob < self.recovery_prob_thresh

        if prev_state in (SensorState.QUARANTINED, SensorState.MISSING, SensorState.RECOVERING):
            if not abstain and looks_clean and agrees_with_neighbors:
                new_streak = clean_streak + 1
                if new_streak >= self.required_clean_cycles:
                    return SensorState.HEALTHY, new_streak
                return SensorState.RECOVERING, new_streak
            return SensorState.QUARANTINED, 0

        if prev_state == SensorState.DEGRADED:
            if fault_prob >= self.degraded_thresh:
                return SensorState.QUARANTINED, 0
            if not abstain and looks_clean and agrees_with_neighbors:
                new_streak = clean_streak + 1
                if new_streak >= self.required_clean_cycles:
                    return SensorState.HEALTHY, new_streak
                return SensorState.RECOVERING, new_streak
            return SensorState.QUARANTINED, 0

        # prev_state is HEALTHY
        if fault_prob >= self.quarantine_thresh:
            return SensorState.QUARANTINED, 0
        if fault_prob >= self.degraded_thresh:
            return SensorState.DEGRADED, 0
        return SensorState.HEALTHY, 0


def evaluate_recovery_episodes(
    episodes_df: pd.DataFrame,
    detector: MLSensorFaultDetector,
    reconstructor: CrossSensorHGBReconstructor,
    channel_scales: dict[str, float],
    monitor: SensorRecoveryMonitor | None = None,
    uncertainty_estimator: object | None = None,
) -> dict:
    """Evaluate recovery delay and false re-admission rate on multi-cycle episodes."""
    mon = monitor or SensorRecoveryMonitor()
    probs_df = detector.predict_proba(episodes_df)

    genuine_delays: list[int] = []
    genuine_total = 0
    false_readmissions = 0
    false_episodes = 0
    trace_rows: list[dict] = []

    for ep_id, ep in episodes_df.groupby("episode_id", sort=False):
        ep = ep.sort_values("episode_step")
        sensor = str(ep["target_sensor"].iloc[0])
        mode = str(ep["recovery_mode"].iloc[0])
        if mode == "false_intermittent":
            false_episodes += 1
        elif mode == "genuine":
            genuine_total += 1

        state = SensorState.HEALTHY
        streak = 0
        first_healthy_after_fault: int | None = None
        readmitted_step: int | None = None
        ever_quarantined = False
        counted_false = False

        # Mask target sensor and any detector-flagged co-occurring faulty neighbors
        mask_df = (probs_df.loc[ep.index] >= detector.threshold).astype(np.int64)
        mask_df[sensor] = 1
        masked_ep = mask_faulty_channels(ep, mask_df)
        rec_vals = reconstructor.predict_channel(masked_ep, sensor)

        hws = None
        abstains = None
        if uncertainty_estimator is not None:
            n_healthy = (mask_df.shape[1] - mask_df.sum(axis=1)).to_numpy(dtype=np.int64)
            if hasattr(uncertainty_estimator, "fit_difficulty"):
                iv = uncertainty_estimator.predict_intervals(
                    rec_vals, sensor, n_healthy, feature_df=masked_ep
                )
            else:
                iv = uncertainty_estimator.predict_intervals(rec_vals, sensor, n_healthy)
            hws = iv["half_width"]
            abstains = iv["abstain"]

        for pos, row_idx in enumerate(ep.index):
            step_t = int(ep.loc[row_idx, "episode_step"])
            true_fault = int(ep.loc[row_idx, "true_fault_active"])
            obs_mean = float(ep.loc[row_idx, f"{sensor}_mean"])
            is_missing = not np.isfinite(obs_mean)
            f_prob = float(probs_df.loc[row_idx, sensor])
            rec_mean = float(rec_vals[pos])

            state, streak = mon.step(
                prev_state=state,
                clean_streak=streak,
                fault_prob=f_prob,
                is_missing=is_missing,
                obs_mean=obs_mean,
                rec_mean=rec_mean,
                tol_scale=channel_scales[sensor],
                conformal_half_width=float(hws[pos]) if hws is not None else None,
                abstain=bool(abstains[pos]) if abstains is not None else False,
            )
            if state in (SensorState.QUARANTINED, SensorState.MISSING):
                ever_quarantined = True

            if mode == "genuine" and step_t >= 9 and true_fault == 0:
                if first_healthy_after_fault is None:
                    first_healthy_after_fault = step_t
                if state == SensorState.HEALTHY and readmitted_step is None and ever_quarantined:
                    readmitted_step = step_t

            if (
                mode == "false_intermittent"
                and not counted_false
                and ever_quarantined
                and state == SensorState.HEALTHY
                and (true_fault == 1 or (step_t >= 9 and true_fault == 0))
            ):
                false_readmissions += 1
                counted_false = True

            trace_rows.append(
                {
                    "episode_id": ep_id,
                    "episode_step": step_t,
                    "sensor": sensor,
                    "recovery_mode": mode,
                    "true_fault_active": true_fault,
                    "fault_prob": f_prob,
                    "state": str(state),
                    "clean_streak": streak,
                }
            )

        if (
            mode == "genuine"
            and first_healthy_after_fault is not None
            and readmitted_step is not None
        ):
            genuine_delays.append(readmitted_step - first_healthy_after_fault + 1)

    return {
        "n_episodes": int(episodes_df["episode_id"].nunique()),
        "recovery_completion_rate": (
            float(len(genuine_delays) / genuine_total) if genuine_total > 0 else float("nan")
        ),
        "mean_recovery_delay_cycles": (
            float(np.mean(genuine_delays)) if genuine_delays else float("nan")
        ),
        "false_readmission_rate": (
            float(false_readmissions / false_episodes) if false_episodes > 0 else 0.0
        ),
        "false_readmissions": int(false_readmissions),
        "false_episodes": int(false_episodes),
        "trace": pd.DataFrame(trace_rows),
    }
