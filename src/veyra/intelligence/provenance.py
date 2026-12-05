"""Structured forensic decision provenance records for VEYRA (P26)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.ra_egcr.pipeline import RAEGCRResult
from veyra.ra_egcr.regime import SENSOR_MODALITY


@dataclass
class ForensicDecisionRecord:
    decision_id: str
    timestamp_or_cycle: int
    target_sensor: str
    original_value: float | None
    detected_fault_type: str
    fault_severity: float
    operating_regime: int
    sensor_reliability_before: float
    sensor_reliability_after: float
    supporting_sensors: list[str]
    supporting_modalities: list[str]
    rejected_evidence: list[str]
    selected_reconstruction_expert: str
    expert_predictions: dict[str, float | None]
    expert_disagreement: float | None
    reconstructed_value: float | None
    uncertainty_lower: float | None
    uncertainty_upper: float | None
    uncertainty_width: float | None
    evidence_gate_state: str
    decision_reason: str
    recovery_state: str
    model_version: str
    calibration_version: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_forensic_decision_traces(
    df: pd.DataFrame,
    result: RAEGCRResult,
    expert_outputs: dict[str, dict[str, np.ndarray]] | None = None,
    recovery_states: pd.DataFrame | None = None,
    model_version: str = "VEYRA-RA-EGCR-P26",
    calibration_version: str = "val-dedup-detector-v1",
) -> list[ForensicDecisionRecord]:
    """Build reproducible forensic decision records from RAEGCRResult outputs."""
    records: list[ForensicDecisionRecord] = []
    cyc_arr = (
        df["parent_cycle_index"].to_numpy(dtype=np.int64)
        if "parent_cycle_index" in df.columns
        else np.arange(len(df), dtype=np.int64)
    )
    faulty_pos = {
        ch: {
            idx: k for k, idx in enumerate(df.index[result.detector_masks[ch].to_numpy(dtype=bool)])
        }
        for ch in PHYSICAL_CHANNELS
    }

    for pos, row_idx in enumerate(df.index):
        cyc_id = int(cyc_arr[pos])
        reg_id = int(result.regime_predictions.loc[row_idx, "regime_id"])
        supporting = [
            ch for ch in PHYSICAL_CHANNELS if int(result.detector_masks.loc[row_idx, ch]) == 0
        ]
        rejected = [
            ch for ch in PHYSICAL_CHANNELS if int(result.detector_masks.loc[row_idx, ch]) == 1
        ]
        supp_mods = sorted({SENSOR_MODALITY[c] for c in supporting})

        for ch in PHYSICAL_CHANNELS:
            is_f = int(result.detector_masks.loc[row_idx, ch]) == 1
            obs_raw = float(df.loc[row_idx, f"{ch}_mean"])
            orig_val = obs_raw if np.isfinite(obs_raw) else None
            p_fault = float(result.detector_probs.loc[row_idx, ch])
            rel_after = float(result.reliability_scores.loc[row_idx, ch])
            rel_before = float(1.0 - p_fault) if orig_val is not None else 0.0
            gate_state = str(result.gate_decisions.loc[row_idx, ch])
            rec_state = (
                str(recovery_states.loc[row_idx, ch])
                if recovery_states is not None and ch in recovery_states.columns
                else ("QUARANTINED" if is_f else "HEALTHY")
            )

            if not is_f:
                fault_type = "MISSING_UNFLAGGED" if orig_val is None else "NONE"
                records.append(
                    ForensicDecisionRecord(
                        decision_id=f"C{cyc_id}-{ch}-{pos}",
                        timestamp_or_cycle=cyc_id,
                        target_sensor=ch,
                        original_value=orig_val,
                        detected_fault_type=fault_type,
                        fault_severity=p_fault,
                        operating_regime=reg_id,
                        sensor_reliability_before=rel_before,
                        sensor_reliability_after=rel_after,
                        supporting_sensors=[c for c in supporting if c != ch],
                        supporting_modalities=supp_mods,
                        rejected_evidence=rejected,
                        selected_reconstruction_expert="DIRECT_OBSERVATION",
                        expert_predictions={},
                        expert_disagreement=None,
                        reconstructed_value=None,
                        uncertainty_lower=None,
                        uncertainty_upper=None,
                        uncertainty_width=None,
                        evidence_gate_state=gate_state,
                        decision_reason="Observed finite sensor measurement"
                        if orig_val is not None
                        else "Missing unflagged reading",
                        recovery_state=rec_state,
                        model_version=model_version,
                        calibration_version=calibration_version,
                    )
                )
                continue

            k_pos = faulty_pos[ch][row_idx]
            iv = result.uncertainty_intervals[ch]
            lo = float(iv["lower"][k_pos])
            hi = float(iv["upper"][k_pos])
            w = float(iv["width"][k_pos])
            rec_raw = float(result.gated_reconstructed_means.loc[row_idx, ch])
            rec_val = rec_raw if np.isfinite(rec_raw) else None
            fault_type = "MISSING" if orig_val is None else "CORRUPTED_FAULT"

            exp_name = "RA_EGCR_PRIMARY"
            exp_preds: dict[str, float | None] = {
                "RA_EGCR_PRIMARY": float(result.reconstructed_means.loc[row_idx, ch])
            }
            disagree = float(iv["path_discrepancy"][k_pos]) if "path_discrepancy" in iv else None
            if expert_outputs and ch in expert_outputs:
                eo = expert_outputs[ch]
                exp_name = str(eo["selected_expert"][k_pos])
                exp_preds = {
                    "TEMPORAL": (
                        float(eo["y_temporal"][k_pos])
                        if np.isfinite(eo["y_temporal"][k_pos])
                        else None
                    ),
                    "CROSS_MODAL": (
                        float(eo["y_cross_modal"][k_pos])
                        if np.isfinite(eo["y_cross_modal"][k_pos])
                        else None
                    ),
                    "REGIME_CONDITIONED": (
                        float(eo["y_regime_conditioned"][k_pos])
                        if np.isfinite(eo["y_regime_conditioned"][k_pos])
                        else None
                    ),
                    "STATISTICAL": (
                        float(eo["y_statistical"][k_pos])
                        if np.isfinite(eo["y_statistical"][k_pos])
                        else None
                    ),
                }
                disagree = float(eo["disagreement_norm"][k_pos])
                if gate_state != "REJECT" and np.isfinite(eo["y_selected"][k_pos]):
                    rec_val = float(eo["y_selected"][k_pos])

            reason = (
                f"Gate={gate_state}; n_supp={len(supporting)}; "
                f"sparse_fallback={bool(iv['sparse_fallback'][k_pos])}; "
                f"pathway_discrepancy={float(iv['path_discrepancy'][k_pos]):.2f}"
            )
            records.append(
                ForensicDecisionRecord(
                    decision_id=f"C{cyc_id}-{ch}-{pos}",
                    timestamp_or_cycle=cyc_id,
                    target_sensor=ch,
                    original_value=orig_val,
                    detected_fault_type=fault_type,
                    fault_severity=p_fault,
                    operating_regime=reg_id,
                    sensor_reliability_before=rel_before,
                    sensor_reliability_after=rel_after,
                    supporting_sensors=supporting,
                    supporting_modalities=supp_mods,
                    rejected_evidence=rejected,
                    selected_reconstruction_expert=(
                        "NONE_REJECTED" if gate_state == "REJECT" else exp_name
                    ),
                    expert_predictions={} if gate_state == "REJECT" else exp_preds,
                    expert_disagreement=disagree if rec_val is not None else None,
                    reconstructed_value=rec_val,
                    uncertainty_lower=lo if rec_val is not None else None,
                    uncertainty_upper=hi if rec_val is not None else None,
                    uncertainty_width=w if rec_val is not None else None,
                    evidence_gate_state=gate_state,
                    decision_reason=reason,
                    recovery_state=rec_state,
                    model_version=model_version,
                    calibration_version=calibration_version,
                )
            )
    return records
