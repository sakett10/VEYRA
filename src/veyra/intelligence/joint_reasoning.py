"""Joint equipment-condition and sensor-health reasoning for VEYRA (P25)."""

from __future__ import annotations

from enum import StrEnum

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.ra_egcr.regime import MODALITY_SENSORS


class JointSystemState(StrEnum):
    HEALTHY_EQUIP_HEALTHY_SENSORS = "HEALTHY_EQUIP_HEALTHY_SENSORS"
    HEALTHY_EQUIP_FAULTY_SENSOR = "HEALTHY_EQUIP_FAULTY_SENSOR"
    DEGRADING_EQUIP_HEALTHY_SENSORS = "DEGRADING_EQUIP_HEALTHY_SENSORS"
    DEGRADING_EQUIP_FAULTY_SENSOR = "DEGRADING_EQUIP_FAULTY_SENSOR"
    MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS = "MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


# Optimal UCI Hydraulic Equipment baseline state (cooler=100, valve=100, pump=0, accumulator=130)
OPTIMAL_EQUIPMENT_STATE: dict[str, int] = {
    "cooler": 100,
    "valve": 100,
    "pump": 0,
    "accumulator": 130,
}


class JointEquipmentSensorReasoner:
    """Explicitly reasons about joint equipment-condition and sensor-health states.

    Combines:
    - Sensor fault masks and uncalibrated detector anomaly scores
    - Cross-modal consistency residuals (`consistency_abs_z`)
    - Temporal / within-cycle stability (`half_delta`, `std`)
    - Operating regime certainty (`regime_id`, `regime_max_prob`)
    - Equipment-condition predictions & confidences (`cooler`, `valve`, `pump`, `accumulator`)
    - Per-modality healthy donor availability and mean sensor reliability

    Never treats native `profile.txt` equipment labels as sensor-fault annotations.
    """

    def __init__(
        self,
        min_healthy_sensors: int = 8,
        min_healthy_modalities: int = 3,
        min_mean_reliability: float = 0.70,
        degradation_conf_thresh: float = 0.55,
    ) -> None:
        self.min_healthy_sensors = min_healthy_sensors
        self.min_healthy_modalities = min_healthy_modalities
        self.min_mean_reliability = min_mean_reliability
        self.degradation_conf_thresh = degradation_conf_thresh

    def reason(
        self,
        df: pd.DataFrame,
        detector_masks: pd.DataFrame,
        detector_probs: pd.DataFrame,
        reliability_scores: pd.DataFrame,
        regime_predictions: pd.DataFrame,
        diagnosis_predictions: pd.DataFrame,
        diagnosis_confidence: pd.DataFrame,
        diagnosis_abstain: pd.DataFrame,
        consistency_df: pd.DataFrame | None = None,
    ) -> pd.DataFrame:
        """Return per-cycle joint reasoning table with explicit hypotheses and attribution."""
        n = len(df)
        masks_arr = detector_masks.loc[df.index, list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
        rel_arr = reliability_scores.loc[df.index, list(PHYSICAL_CHANNELS)].to_numpy(
            dtype=np.float64
        )
        probs_arr = detector_probs.loc[df.index, list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.float64)

        n_faulty_sensors = masks_arr.sum(axis=1)
        n_healthy_sensors = len(PHYSICAL_CHANNELS) - n_faulty_sensors
        mean_rel = np.nanmean(rel_arr, axis=1)

        # Modality health: count modalities with >= 1 healthy sensor
        mod_healthy_counts = np.zeros(n, dtype=np.int64)
        mod_fracs: dict[str, np.ndarray] = {}
        for mod_name, chs in MODALITY_SENSORS.items():
            idx_list = [PHYSICAL_CHANNELS.index(c) for c in chs]
            healthy_in_mod = (1 - masks_arr[:, idx_list]).sum(axis=1)
            mod_healthy_counts += (healthy_in_mod >= 1).astype(np.int64)
            mod_fracs[f"modality_health_{mod_name}"] = healthy_in_mod / max(len(chs), 1)

        # Equipment degradation evidence from non-abstained targets
        degraded_votes = np.zeros(n, dtype=np.int64)
        abstained_targets = np.zeros(n, dtype=np.int64)
        equip_confs = []
        for target in EQUIPMENT_TARGETS:
            pred_t = diagnosis_predictions.loc[df.index, target].to_numpy(dtype=np.int64)
            conf_t = diagnosis_confidence.loc[df.index, target].to_numpy(dtype=np.float64)
            abst_t = diagnosis_abstain.loc[df.index, target].to_numpy(dtype=bool)
            abstained_targets += abst_t.astype(np.int64)
            equip_confs.append(np.where(abst_t, np.nan, conf_t))
            is_non_opt = pred_t != OPTIMAL_EQUIPMENT_STATE[target]
            degraded_votes += (
                (~abst_t) & is_non_opt & (conf_t >= self.degradation_conf_thresh)
            ).astype(np.int64)

        conf_mat = np.vstack(equip_confs)
        has_conf = np.isfinite(conf_mat).any(axis=0)
        mean_equip_conf = np.zeros(n, dtype=np.float64)
        if has_conf.any():
            mean_equip_conf[has_conf] = np.nanmean(conf_mat[:, has_conf], axis=0)
        equip_degraded = degraded_votes >= 1
        all_diag_abstained = abstained_targets == len(EQUIPMENT_TARGETS)

        # Cross-modal & temporal consistency summary
        if consistency_df is not None:
            abs_z_cols = [f"{c}_consistency_abs_z" for c in PHYSICAL_CHANNELS]
            avail_z = [c for c in abs_z_cols if c in consistency_df.columns]
            if avail_z:
                z_vals = consistency_df.loc[df.index, avail_z].to_numpy(dtype=np.float64)
                max_abs_z = np.nanmax(z_vals, axis=1)
            else:
                max_abs_z = np.zeros(n, dtype=np.float64)
        else:
            max_abs_z = np.zeros(n, dtype=np.float64)

        reg_unc = regime_predictions.loc[df.index, "regime_uncertain"].to_numpy(dtype=bool)
        reg_id = regime_predictions.loc[df.index, "regime_id"].to_numpy(dtype=np.int64)

        joint_states: list[str] = []
        reasons: list[str] = []
        confounding_scores = np.zeros(n, dtype=np.float64)

        for i in range(n):
            nf = int(n_faulty_sensors[i])
            nh = int(n_healthy_sensors[i])
            nm = int(mod_healthy_counts[i])
            mr = float(mean_rel[i])
            eq_deg = bool(equip_degraded[i])

            # Confounding score: high cross-modal residual even on unflagged sensors, or
            # simultaneous equipment degradation + sensor faults
            unflagged_max_p = float(np.max(probs_arr[i] * (1 - masks_arr[i])))
            confounding_scores[i] = float(
                np.clip(
                    0.5 * unflagged_max_p
                    + (0.35 if (eq_deg and nf > 0) else 0.0)
                    + (0.15 if reg_unc[i] else 0.0),
                    0.0,
                    1.0,
                )
            )

            if (
                nh < self.min_healthy_sensors
                or nm < self.min_healthy_modalities
                or mr < self.min_mean_reliability
                or bool(all_diag_abstained[i])
            ):
                joint_states.append(str(JointSystemState.INSUFFICIENT_EVIDENCE))
                reasons.append(
                    f"healthy_sensors={nh}/{len(PHYSICAL_CHANNELS)}, healthy_modalities={nm}/5, "
                    f"mean_rel={mr:.3f}"
                )
            elif nf >= 2:
                joint_states.append(str(JointSystemState.MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS))
                faulty_names = [
                    PHYSICAL_CHANNELS[j]
                    for j in range(len(PHYSICAL_CHANNELS))
                    if masks_arr[i, j] == 1
                ]
                reasons.append(
                    f"n_faulty={nf} ({','.join(faulty_names[:4])}), equip_degraded={eq_deg}, "
                    f"regime={int(reg_id[i])}"
                )
            elif nf == 1 and eq_deg:
                joint_states.append(str(JointSystemState.DEGRADING_EQUIP_FAULTY_SENSOR))
                f_name = PHYSICAL_CHANNELS[int(np.argmax(masks_arr[i]))]
                reasons.append(
                    f"sensor={f_name} faulty + {int(degraded_votes[i])} degraded equip target(s)"
                )
            elif nf == 1 and not eq_deg:
                joint_states.append(str(JointSystemState.HEALTHY_EQUIP_FAULTY_SENSOR))
                f_name = PHYSICAL_CHANNELS[int(np.argmax(masks_arr[i]))]
                reasons.append(f"isolated sensor fault ({f_name}) under optimal equipment state")
            elif nf == 0 and eq_deg:
                joint_states.append(str(JointSystemState.DEGRADING_EQUIP_HEALTHY_SENSORS))
                reasons.append(
                    f"all {nh} sensors healthy; {int(degraded_votes[i])} equip target(s) degraded"
                )
            else:
                joint_states.append(str(JointSystemState.HEALTHY_EQUIP_HEALTHY_SENSORS))
                reasons.append(f"all {nh} sensors healthy; optimal equipment state")

        out = pd.DataFrame(
            {
                "joint_state": joint_states,
                "equipment_degraded": equip_degraded,
                "degraded_target_votes": degraded_votes,
                "mean_equipment_confidence": np.nan_to_num(mean_equip_conf, nan=0.0),
                "n_faulty_sensors": n_faulty_sensors,
                "n_healthy_sensors": n_healthy_sensors,
                "n_healthy_modalities": mod_healthy_counts,
                "mean_reliability": mean_rel,
                "max_consistency_abs_z": np.nan_to_num(max_abs_z, nan=0.0),
                "confounding_risk": confounding_scores,
                "regime_id": reg_id,
                "regime_uncertain": reg_unc,
                "reason": reasons,
            },
            index=df.index,
        )
        for col, arr in mod_fracs.items():
            out[col] = arr
        return out
