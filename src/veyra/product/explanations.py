"""Evidence-grounded per-sensor explanation engine and export utilities (P29 Phase 4)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product.eligibility import assess_coverage_eligibility
from veyra.product.real_data import CHANNEL_UNITS
from veyra.ra_egcr.pipeline import RAEGCRResult
from veyra.ra_egcr.regime import SENSOR_MODALITY
from veyra.unified_pipeline import DecisionState

# Suspect score band is [SUSPECT_THRESHOLD_FRACTION * tau_c, tau_c) relative to each
# sensor's validation-calibrated fault decision threshold tau_c in (0, 1).
SUSPECT_THRESHOLD_FRACTION: float = 0.50


class SensorDisplayStatus(StrEnum):
    OBSERVED = "OBSERVED"
    INFERRED = "INFERRED"
    MISSING = "MISSING"
    DEGRADED = "DEGRADED"
    QUARANTINED = "QUARANTINED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    REJECTED = "REJECTED"


class SensorEvidenceState(StrEnum):
    """P32 explicit 7-state sensor evidence taxonomy."""

    PRESENT_AND_HEALTHY = "PRESENT_AND_HEALTHY"
    PRESENT_AND_SUSPECT = "PRESENT_AND_SUSPECT"
    PRESENT_AND_DEGRADED = "PRESENT_AND_DEGRADED"
    PRESENT_AND_QUARANTINED = "PRESENT_AND_QUARANTINED"
    MISSING_FROM_UPLOAD = "MISSING_FROM_UPLOAD"
    PRESENT_BUT_INVALID = "PRESENT_BUT_INVALID"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


@dataclass
class SensorExplanationRecord:
    sensor_identity: str
    physical_modality: str
    unit: str
    original_observed_value: float | None
    detected_status: str
    fault_hypothesis: str
    reliability_estimate: float | None
    supporting_evidence: list[str]
    conflicting_evidence: list[str]
    reconstruction_available: bool
    reconstructed_value: float | None
    uncertainty_lower: float | None
    uncertainty_upper: float | None
    uncertainty_width: float | None
    decision_state: str
    recovery_state: str
    justification: str
    reconstruction_method: str
    abstention_reason: str | None
    model_version: str
    calibration_version: str
    evidence_state: str = ""
    gate_decision: str = ""
    value_lifecycle: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_sensor_threshold(
    sensor: str,
    result: RAEGCRResult | None = None,
    detector_thresholds: dict[str, float] | None = None,
    default_threshold: float = 0.50,
) -> float:
    """Resolve the sensor-specific calibrated fault decision threshold tau_c in (0, 1)."""
    if detector_thresholds and sensor in detector_thresholds:
        tau = float(detector_thresholds[sensor])
    elif result is not None and result.detector_thresholds and sensor in result.detector_thresholds:
        tau = float(result.detector_thresholds[sensor])
    else:
        tau = float(default_threshold)
    if not (0.0 < tau < 1.0):
        raise ValueError(f"Detector threshold for {sensor} must be in (0, 1), got {tau!r}.")
    return tau


def classify_sensor_evidence_state(
    *,
    is_uploaded: bool,
    is_invalid: bool,
    system_coverage_eligible: bool,
    obs_is_finite: bool,
    is_faulty: bool,
    detector_score: float,
    detector_threshold: float,
    gate_decision: str,
    n_healthy_supporting_peers: int,
    min_supporting_peers: int = 8,
    recovery_state: str | None = None,
    decision_state: str | None = None,
    suspect_threshold_fraction: float = SUSPECT_THRESHOLD_FRACTION,
) -> tuple[SensorEvidenceState, str, float]:
    """Deterministically partition sensor status into 7 mutually exclusive evidence states.

    Returns ``(evidence_state, resolved_recovery_state, suspect_boundary)`` where
    ``suspect_boundary = suspect_threshold_fraction * detector_threshold`` strictly satisfies
    ``0 < suspect_boundary < detector_threshold < 1`` for every physical sensor.
    """
    if not (0.0 < detector_threshold < 1.0):
        raise ValueError(f"detector_threshold must lie in (0, 1), got {detector_threshold!r}.")
    if not (0.0 < suspect_threshold_fraction < 1.0):
        raise ValueError(
            f"suspect_threshold_fraction must lie in (0, 1), got {suspect_threshold_fraction!r}."
        )
    suspect_boundary = float(suspect_threshold_fraction * detector_threshold)

    # 1. Uploaded channel contained invalid / non-numeric tokens
    if is_invalid:
        return SensorEvidenceState.PRESENT_BUT_INVALID, "UNAVAILABLE", suspect_boundary

    # 2. Channel was omitted from upload
    if not is_uploaded:
        return SensorEvidenceState.MISSING_FROM_UPLOAD, "UNAVAILABLE", suspect_boundary

    # 3. Upload lacks minimum multisensor / cross-modal coverage (<8 sensors or <3 modalities)
    if not system_coverage_eligible:
        return SensorEvidenceState.INSUFFICIENT_EVIDENCE, "NOT_ASSESSED", suspect_boundary

    rec_norm = (
        recovery_state.upper() if isinstance(recovery_state, str) and recovery_state else None
    )

    # 4. Unflagged missing observation (NaN cycle summary without detector trigger)
    if not is_faulty and not obs_is_finite:
        return SensorEvidenceState.INSUFFICIENT_EVIDENCE, "UNAVAILABLE", suspect_boundary

    # 5. Active fault decision (detector_score >= detector_threshold or plausibility guard)
    if is_faulty:
        if gate_decision == "REJECT" and n_healthy_supporting_peers < min_supporting_peers:
            return (
                SensorEvidenceState.INSUFFICIENT_EVIDENCE,
                rec_norm or "QUARANTINED",
                suspect_boundary,
            )
        if rec_norm in ("QUARANTINED", "MISSING"):
            return SensorEvidenceState.PRESENT_AND_QUARANTINED, rec_norm, suspect_boundary
        if gate_decision == "DEGRADED":
            return (
                SensorEvidenceState.PRESENT_AND_DEGRADED,
                rec_norm or "DEGRADED",
                suspect_boundary,
            )
        return (
            SensorEvidenceState.PRESENT_AND_QUARANTINED,
            rec_norm or "QUARANTINED",
            suspect_boundary,
        )

    # 6. Sub-threshold finite observation under sequential trust/recovery holdover
    if rec_norm in ("QUARANTINED", "MISSING"):
        return SensorEvidenceState.PRESENT_AND_QUARANTINED, rec_norm, suspect_boundary
    if rec_norm == "DEGRADED":
        return SensorEvidenceState.PRESENT_AND_DEGRADED, "DEGRADED", suspect_boundary
    if rec_norm in ("RECOVERING", "SUSPECT") or decision_state == str(
        DecisionState.SENSOR_RECOVERY_PENDING
    ):
        return (
            SensorEvidenceState.PRESENT_AND_SUSPECT,
            rec_norm or "RECOVERING",
            suspect_boundary,
        )

    # 7. Sub-threshold finite observation partitioned by sensor-calibrated threshold
    if float(detector_score) >= suspect_boundary:
        return SensorEvidenceState.PRESENT_AND_SUSPECT, "SUSPECT", suspect_boundary

    return SensorEvidenceState.PRESENT_AND_HEALTHY, "HEALTHY", suspect_boundary


def build_sensor_explanations(
    df: pd.DataFrame,
    result: RAEGCRResult,
    row_pos: int = 0,
    recovery_states: dict[str, str] | None = None,
    uploaded_sensors: list[str] | None = None,
    invalid_sensors: list[str] | None = None,
    detector_thresholds: dict[str, float] | None = None,
    model_version: str = "VEYRA-RA-EGCR-P29",
    calibration_version: str = "val-dedup-detector-v1",
) -> list[SensorExplanationRecord]:
    """Generate evidence-grounded explanations strictly from actual RAEGCRResult records."""
    row_idx = df.index[row_pos]
    uploaded_set = set(uploaded_sensors) if uploaded_sensors is not None else None
    invalid_set = set(invalid_sensors) if invalid_sensors is not None else set()

    effective_present = [
        c
        for c in PHYSICAL_CHANNELS
        if (uploaded_set is None or c in uploaded_set) and c not in invalid_set
    ]
    sys_elig = assess_coverage_eligibility(effective_present, list(invalid_set))
    if not sys_elig.eligible:
        exps_insuff, _ = build_insufficient_coverage_assessment(
            df,
            uploaded_sensors=effective_present,
            invalid_sensors=list(invalid_set),
            row_pos=row_pos,
            model_version=model_version,
            calibration_version=calibration_version,
        )
        return exps_insuff

    supporting_all = [
        c
        for c in PHYSICAL_CHANNELS
        if int(result.detector_masks.loc[row_idx, c]) == 0
        and (uploaded_set is None or c in uploaded_set)
        and c not in invalid_set
    ]
    faulty_all = [
        c
        for c in PHYSICAL_CHANNELS
        if int(result.detector_masks.loc[row_idx, c]) == 1
        and (uploaded_set is None or c in uploaded_set)
        and c not in invalid_set
    ]
    reg_id = int(result.regime_predictions.loc[row_idx, "regime_id"])
    reg_unc = bool(result.regime_predictions.loc[row_idx, "regime_uncertain"])

    faulty_pos = {
        ch: {
            idx: k for k, idx in enumerate(df.index[result.detector_masks[ch].to_numpy(dtype=bool)])
        }
        for ch in PHYSICAL_CHANNELS
    }

    records: list[SensorExplanationRecord] = []
    for ch in PHYSICAL_CHANNELS:
        mod = SENSOR_MODALITY[ch]
        unit = CHANNEL_UNITS[ch]
        obs_raw = float(df.loc[row_idx, f"{ch}_mean"])
        orig_val = obs_raw if np.isfinite(obs_raw) else None

        if ch in invalid_set:
            records.append(
                SensorExplanationRecord(
                    sensor_identity=ch,
                    physical_modality=mod,
                    unit=unit,
                    original_observed_value=None,
                    detected_status=str(SensorDisplayStatus.REJECTED),
                    fault_hypothesis="Invalid or malformed measurements in upload",
                    reliability_estimate=None,
                    supporting_evidence=[],
                    conflicting_evidence=[
                        "Uploaded values for this channel could not be parsed as finite numbers."
                    ],
                    reconstruction_available=False,
                    reconstructed_value=None,
                    uncertainty_lower=None,
                    uncertainty_upper=None,
                    uncertainty_width=None,
                    decision_state="INVALID_INPUT",
                    recovery_state="UNAVAILABLE",
                    justification=(
                        f"{ch} ({mod}) was uploaded but contained invalid/unusable values; "
                        "classified as PRESENT_BUT_INVALID rather than a confirmed physical sensor fault."
                    ),
                    reconstruction_method="NONE",
                    abstention_reason="Invalid uploaded channel values",
                    model_version=model_version,
                    calibration_version=calibration_version,
                    evidence_state=str(SensorEvidenceState.PRESENT_BUT_INVALID),
                    gate_decision="INVALID_INPUT",
                    value_lifecycle="UNAVAILABLE",
                )
            )
            continue

        if uploaded_set is not None and ch not in uploaded_set:
            records.append(
                SensorExplanationRecord(
                    sensor_identity=ch,
                    physical_modality=mod,
                    unit=unit,
                    original_observed_value=None,
                    detected_status=str(SensorDisplayStatus.MISSING),
                    fault_hypothesis="Not included in uploaded dataset",
                    reliability_estimate=None,
                    supporting_evidence=[],
                    conflicting_evidence=[],
                    reconstruction_available=False,
                    reconstructed_value=None,
                    uncertainty_lower=None,
                    uncertainty_upper=None,
                    uncertainty_width=None,
                    decision_state="NOT_UPLOADED",
                    recovery_state="UNAVAILABLE",
                    justification=(
                        f"{ch} ({mod}) was not included in the uploaded dataset (MISSING_FROM_UPLOAD). "
                        "Reliability is unavailable and it is not counted as an active sensor fault."
                    ),
                    reconstruction_method="NONE",
                    abstention_reason="Channel not uploaded",
                    model_version=model_version,
                    calibration_version=calibration_version,
                    evidence_state=str(SensorEvidenceState.MISSING_FROM_UPLOAD),
                    gate_decision="NOT_UPLOADED",
                    value_lifecycle="UNAVAILABLE",
                )
            )
            continue
        is_faulty = int(result.detector_masks.loc[row_idx, ch]) == 1
        p_fault = float(result.detector_probs.loc[row_idx, ch])
        det_thresh = resolve_sensor_threshold(
            ch, result=result, detector_thresholds=detector_thresholds
        )
        rel = float(result.reliability_scores.loc[row_idx, ch])
        gate_dec = str(result.gate_decisions.loc[row_idx, ch])
        dec_state = str(result.sensor_decision_states.loc[row_idx, ch])
        explicit_rec = recovery_states[ch] if recovery_states and ch in recovery_states else None
        supp_peers = [c for c in supporting_all if c != ch]
        supp_mods = sorted({SENSOR_MODALITY[c] for c in supp_peers})

        ev_enum, rec_state, suspect_thresh = classify_sensor_evidence_state(
            is_uploaded=True,
            is_invalid=False,
            system_coverage_eligible=True,
            obs_is_finite=(orig_val is not None),
            is_faulty=is_faulty,
            detector_score=p_fault,
            detector_threshold=det_thresh,
            gate_decision=gate_dec,
            n_healthy_supporting_peers=len(supp_peers),
            recovery_state=explicit_rec,
            decision_state=dec_state,
        )
        ev_state = str(ev_enum)

        if not is_faulty:
            hold_iv = (
                getattr(result, "holdover_uncertainty_intervals", {}).get(ch, {}).get(row_idx)
            )
            rec_avail_hold = False
            rec_val_hold: float | None = None
            lo_h: float | None = None
            hi_h: float | None = None
            w_h: float | None = None
            rec_method_hold = "NONE_UNAVAILABLE" if orig_val is None else "DIRECT_OBSERVATION"
            val_lifecycle_hold = "UNAVAILABLE" if orig_val is None else "OBSERVED"

            if orig_val is None:
                status = str(SensorDisplayStatus.MISSING)
                hyp = "Missing measurement (unflagged by ML detector)"
                just = (
                    f"{ch} ({mod}) has a missing (NaN) observation. Reconstruction was not invoked "
                    f"by the detector mask; system reports INSUFFICIENT_EVIDENCE."
                )
                abst_reason = "Unflagged missing observation"
            elif ev_enum in (
                SensorEvidenceState.PRESENT_AND_QUARANTINED,
                SensorEvidenceState.PRESENT_AND_DEGRADED,
                SensorEvidenceState.PRESENT_AND_SUSPECT,
            ) and (
                rec_state in ("QUARANTINED", "MISSING", "RECOVERING")
                or dec_state == str(DecisionState.SENSOR_RECOVERY_PENDING)
            ):
                if gate_dec == "REJECT":
                    status = str(SensorDisplayStatus.QUARANTINED)
                    rec_method_hold = "NONE_REJECTED"
                    val_lifecycle_hold = "REJECTED"
                    abst_reason = f"Holdover reconstruction rejected by EvidenceGate (state={rec_state})"
                elif hold_iv is not None:
                    raw_h = float(result.gated_reconstructed_means.loc[row_idx, ch])
                    if np.isfinite(raw_h):
                        rec_avail_hold = True
                        rec_val_hold = raw_h
                        lo_h = float(hold_iv["lower"])
                        hi_h = float(hold_iv["upper"])
                        w_h = float(hold_iv["width"])
                        rec_method_hold = "RA_EGCR_MultiPathway_Holdover"
                        val_lifecycle_hold = "RECONSTRUCTED"
                    abst_reason = None
                else:
                    abst_reason = None

                if ev_enum == SensorEvidenceState.PRESENT_AND_QUARANTINED:
                    status = str(SensorDisplayStatus.QUARANTINED)
                    hyp = (
                        f"Sequential quarantine holdover (state={rec_state}, "
                        f"detector score={p_fault:.3f} < threshold={det_thresh:.3f})"
                    )
                    just = (
                        f"{ch} ({mod}) observed at {orig_val:.3f} {unit} has detector anomaly score "
                        f"{p_fault:.3f} (< single-cycle fault threshold {det_thresh:.3f}), "
                        f"but remains in {rec_state} pending sequential recovery validation "
                        f"(raw reliability weight={rel:.3f}, regime={reg_id})."
                    )
                elif ev_enum == SensorEvidenceState.PRESENT_AND_DEGRADED:
                    status = str(SensorDisplayStatus.DEGRADED)
                    hyp = (
                        f"Sequential degraded trust holdover (detector score={p_fault:.3f}, "
                        f"threshold={det_thresh:.3f})"
                    )
                    just = (
                        f"{ch} ({mod}) observed at {orig_val:.3f} {unit} remains in sequential "
                        f"DEGRADED trust state until dwell validation completes "
                        f"(detector score={p_fault:.3f}, reliability score={rel:.3f}, regime={reg_id})."
                    )
                else:
                    status = str(SensorDisplayStatus.OBSERVED)
                    hyp = (
                        f"Recovery probation pending dwell validation "
                        f"(detector score={p_fault:.3f} < threshold={det_thresh:.3f})"
                    )
                    just = (
                        f"{ch} ({mod}) observed at {orig_val:.3f} {unit} agrees with single-cycle "
                        f"bounds (detector score={p_fault:.3f} < threshold={det_thresh:.3f}), "
                        f"but sequential recovery dwell validation is pending (PRESENT_AND_SUSPECT, "
                        f"reliability score={rel:.3f}, regime={reg_id})."
                    )
            elif ev_enum == SensorEvidenceState.PRESENT_AND_DEGRADED:
                status = str(SensorDisplayStatus.DEGRADED)
                hyp = (
                    f"Sequential degraded trust holdover (detector score={p_fault:.3f}, "
                    f"threshold={det_thresh:.3f})"
                )
                just = (
                    f"{ch} ({mod}) observed at {orig_val:.3f} {unit} remains in sequential "
                    f"DEGRADED trust state until dwell validation completes "
                    f"(detector score={p_fault:.3f}, reliability score={rel:.3f}, regime={reg_id})."
                )
                abst_reason = None
            elif ev_enum == SensorEvidenceState.PRESENT_AND_SUSPECT:
                status = str(SensorDisplayStatus.OBSERVED)
                hyp = (
                    f"Suspect signal: elevated anomaly score "
                    f"(score={p_fault:.3f} in [{suspect_thresh:.3f}, {det_thresh:.3f}))"
                )
                just = (
                    f"{ch} ({mod}) observed at {orig_val:.3f} {unit} exhibits an elevated "
                    f"anomaly score (detector score={p_fault:.3f} >= suspect boundary "
                    f"{suspect_thresh:.3f}, below fault threshold {det_thresh:.3f}); retained "
                    f"as direct observation under heightened monitoring "
                    f"(reliability score={rel:.3f}, regime={reg_id})."
                )
                abst_reason = None
            else:
                status = str(SensorDisplayStatus.OBSERVED)
                hyp = "Consistent with cross-modal expectations (no anomaly flagged)"
                just = (
                    f"{ch} ({mod}) observed at {orig_val:.3f} {unit} is statistically consistent "
                    f"with cross-modal expectations (detector score={p_fault:.3f} < suspect "
                    f"boundary {suspect_thresh:.3f}, fault threshold={det_thresh:.3f}, "
                    f"reliability score={rel:.3f}, regime={reg_id})."
                )
                abst_reason = None
            records.append(
                SensorExplanationRecord(
                    sensor_identity=ch,
                    physical_modality=mod,
                    unit=unit,
                    original_observed_value=orig_val,
                    detected_status=status,
                    fault_hypothesis=hyp,
                    reliability_estimate=rel,
                    supporting_evidence=[f"{len(supp_peers)} consistent peers across {supp_mods}"],
                    conflicting_evidence=[],
                    reconstruction_available=rec_avail_hold,
                    reconstructed_value=rec_val_hold,
                    uncertainty_lower=lo_h,
                    uncertainty_upper=hi_h,
                    uncertainty_width=w_h,
                    decision_state=dec_state,
                    recovery_state=rec_state,
                    justification=just,
                    reconstruction_method=rec_method_hold,
                    abstention_reason=abst_reason,
                    model_version=model_version,
                    calibration_version=calibration_version,
                    evidence_state=ev_state,
                    gate_decision=gate_dec,
                    value_lifecycle=val_lifecycle_hold,
                )
            )
            continue

        # Faulty / masked sensor
        k_pos = faulty_pos[ch][row_idx]
        iv = result.uncertainty_intervals[ch]
        lo = float(iv["lower"][k_pos])
        hi = float(iv["upper"][k_pos])
        w = float(iv["width"][k_pos])
        disc = float(iv["path_discrepancy"][k_pos])
        sparse_fb = bool(iv["sparse_fallback"][k_pos])
        rec_raw = float(result.gated_reconstructed_means.loc[row_idx, ch])
        rec_avail = bool(np.isfinite(rec_raw) and gate_dec != "REJECT")
        rec_val = rec_raw if rec_avail else None

        score_cmp = (
            f"detector anomaly score={p_fault:.3f} >= calibrated threshold={det_thresh:.3f}"
            if p_fault >= det_thresh
            else f"flagged by plausibility guard (detector anomaly score={p_fault:.3f} < calibrated threshold={det_thresh:.3f})"
        )
        hyp = (
            "Missing sensor signal"
            if orig_val is None
            else f"Cross-modal anomaly / divergence ({score_cmp})"
        )
        other_faulty = [c for c in faulty_all if c != ch]
        conflicts = [
            f"Other faulty/unavailable peer channels: {other_faulty}"
            if other_faulty
            else "Other faulty/unavailable peer channels: none (isolated single-sensor fault)"
        ]
        is_singleton = ch in ("EPS1", "VS1")
        if is_singleton:
            conflicts.append(
                "Singleton modality (0 same-modality peers; cross-modal inference without same-modality redundancy)"
            )
        if disc > 2.0:
            conflicts.append(f"Primary vs. cross-modal pathway discrepancy={disc:.2f} half-widths")
        if sparse_fb:
            conflicts.append(f"Sparse calibration cell for regime={reg_id} (conservative fallback)")
        if reg_unc:
            conflicts.append("Operating regime prediction uncertain (max_prob < 0.70)")

        singleton_note = (
            " Note: singleton modality with 0 same-modality peers (cross-modal evidence only)."
            if is_singleton
            else ""
        )

        if gate_dec == "REJECT":
            status = (
                str(SensorDisplayStatus.INSUFFICIENT_EVIDENCE)
                if len(supp_peers) < 8
                else str(SensorDisplayStatus.REJECTED)
            )
            abst_reason = (
                f"Only {len(supp_peers)}/13 healthy neighbors (<8 required)"
                if len(supp_peers) < 8
                else (
                    f"EvidenceGate rejected reconstruction "
                    f"(width={w:.3f} {unit}, discrepancy={disc:.2f})"
                )
            )
            just = (
                f"{ch} ({mod}) was classified as {status} because {abst_reason}. "
                f"Inferred value and uncertainty interval were withheld (never silently imputed)."
                f"{singleton_note}"
            )
        elif gate_dec == "DEGRADED":
            status = str(SensorDisplayStatus.DEGRADED)
            abst_reason = None
            just = (
                f"{ch} ({mod}) was classified as DEGRADED ({score_cmp}). "
                f"Cross-modal reconstruction ({rec_val:.3f} {unit}, "
                f"90% interval [{lo:.3f}, {hi:.3f}]) "
                f"was accepted with reduced trust (post-reconstruction reliability weight={rel:.3f}) due to: "
                f"{'; '.join(conflicts) if conflicts else 'elevated uncertainty width'}."
            )
        else:
            status = str(SensorDisplayStatus.INFERRED)
            abst_reason = None
            just = (
                f"{ch} ({mod}) diverged from cross-modal expectations ({score_cmp}). "
                f"Cross-modal reconstruction ({rec_val:.3f} {unit}, 90% interval [{lo:.3f}, {hi:.3f}]) "
                f"was ACCEPTED for downstream use from {len(supp_peers)} supporting sensors across {supp_mods} "
                f"(post-reconstruction reliability weight={rel:.3f}; does not verify physical sensor recovery)."
                f"{singleton_note}"
            )

        records.append(
            SensorExplanationRecord(
                sensor_identity=ch,
                physical_modality=mod,
                unit=unit,
                original_observed_value=orig_val,
                detected_status=status,
                fault_hypothesis=hyp,
                reliability_estimate=rel,
                supporting_evidence=[
                    f"{len(supp_peers)} consistent sensors ({', '.join(supp_mods)})"
                ],
                conflicting_evidence=conflicts,
                reconstruction_available=rec_avail,
                reconstructed_value=rec_val,
                uncertainty_lower=lo if rec_avail else None,
                uncertainty_upper=hi if rec_avail else None,
                uncertainty_width=w if rec_avail else None,
                decision_state=dec_state,
                recovery_state=rec_state,
                justification=just,
                reconstruction_method=(
                    "NONE_REJECTED" if gate_dec == "REJECT" else "RA_EGCR_MultiPathway"
                ),
                abstention_reason=abst_reason,
                model_version=model_version,
                calibration_version=calibration_version,
                evidence_state=ev_state,
                gate_decision=gate_dec,
                value_lifecycle=("REJECTED" if gate_dec == "REJECT" else "RECONSTRUCTED"),
            )
        )
    return records


def build_insufficient_coverage_assessment(
    df: pd.DataFrame,
    uploaded_sensors: list[str],
    invalid_sensors: list[str] | None = None,
    row_pos: int = 0,
    min_required_channels: int = 8,
    min_required_modalities: int = 3,
    model_version: str = "VEYRA-RA-EGCR-P29",
    calibration_version: str = "val-dedup-detector-v1",
) -> tuple[list[SensorExplanationRecord], dict[str, Any]]:
    """Build an honest assessment when uploaded channels are below the multisensor evidence threshold."""
    uploaded_set = set(uploaded_sensors)
    invalid_set = set(invalid_sensors or [])
    row_idx = df.index[row_pos] if len(df) > 0 else 0
    present_modalities = sorted(
        {SENSOR_MODALITY[ch] for ch in uploaded_set if ch in SENSOR_MODALITY}
    )

    records: list[SensorExplanationRecord] = []
    for ch in PHYSICAL_CHANNELS:
        mod = SENSOR_MODALITY[ch]
        unit = CHANNEL_UNITS[ch]
        if ch in invalid_set:
            records.append(
                SensorExplanationRecord(
                    sensor_identity=ch,
                    physical_modality=mod,
                    unit=unit,
                    original_observed_value=None,
                    detected_status=str(SensorDisplayStatus.REJECTED),
                    fault_hypothesis="Invalid or malformed measurements in upload",
                    reliability_estimate=None,
                    supporting_evidence=[],
                    conflicting_evidence=[
                        "Uploaded values for this channel could not be parsed as finite numbers."
                    ],
                    reconstruction_available=False,
                    reconstructed_value=None,
                    uncertainty_lower=None,
                    uncertainty_upper=None,
                    uncertainty_width=None,
                    decision_state="INVALID_INPUT",
                    recovery_state="UNAVAILABLE",
                    justification=f"{ch} ({mod}) was uploaded with invalid/unusable values (PRESENT_BUT_INVALID).",
                    reconstruction_method="NONE",
                    abstention_reason="Invalid uploaded channel values",
                    model_version=model_version,
                    calibration_version=calibration_version,
                    evidence_state=str(SensorEvidenceState.PRESENT_BUT_INVALID),
                    gate_decision="INVALID_INPUT",
                    value_lifecycle="UNAVAILABLE",
                )
            )
        elif ch in uploaded_set:
            obs_raw = (
                float(df.loc[row_idx, f"{ch}_mean"])
                if f"{ch}_mean" in df.columns and len(df) > 0
                else np.nan
            )
            orig_val = obs_raw if np.isfinite(obs_raw) else None
            records.append(
                SensorExplanationRecord(
                    sensor_identity=ch,
                    physical_modality=mod,
                    unit=unit,
                    original_observed_value=orig_val,
                    detected_status=str(SensorDisplayStatus.INSUFFICIENT_EVIDENCE),
                    fault_hypothesis="Not established (insufficient cross-modal coverage)",
                    reliability_estimate=None,
                    supporting_evidence=[
                        f"Observed channel present ({len(uploaded_set)}/{len(PHYSICAL_CHANNELS)} uploaded)"
                    ],
                    conflicting_evidence=[],
                    reconstruction_available=False,
                    reconstructed_value=None,
                    uncertainty_lower=None,
                    uncertainty_upper=None,
                    uncertainty_width=None,
                    decision_state="ABSTAINED_INSUFFICIENT_COVERAGE",
                    recovery_state="NOT_ASSESSED",
                    justification=(
                        f"{ch} ({mod}) was uploaded ({f'{orig_val:.3f} {unit}' if orig_val is not None else 'N/A'}), "
                        f"but only {len(uploaded_set)}/{len(PHYSICAL_CHANNELS)} physical channels are available "
                        f"(minimum {min_required_channels} required for cross-modal fault detection)."
                    ),
                    reconstruction_method="NONE",
                    abstention_reason=f"Insufficient multisensor coverage ({len(uploaded_set)}/{min_required_channels} required)",
                    model_version=model_version,
                    calibration_version=calibration_version,
                    evidence_state=str(SensorEvidenceState.INSUFFICIENT_EVIDENCE),
                    gate_decision="SYSTEM_ABSTAINED",
                    value_lifecycle=("OBSERVED" if orig_val is not None else "UNAVAILABLE"),
                )
            )
        else:
            records.append(
                SensorExplanationRecord(
                    sensor_identity=ch,
                    physical_modality=mod,
                    unit=unit,
                    original_observed_value=None,
                    detected_status=str(SensorDisplayStatus.MISSING),
                    fault_hypothesis="Not included in uploaded dataset",
                    reliability_estimate=None,
                    supporting_evidence=[],
                    conflicting_evidence=[],
                    reconstruction_available=False,
                    reconstructed_value=None,
                    uncertainty_lower=None,
                    uncertainty_upper=None,
                    uncertainty_width=None,
                    decision_state="NOT_UPLOADED",
                    recovery_state="UNAVAILABLE",
                    justification=(
                        f"{ch} ({mod}) was not uploaded (MISSING_FROM_UPLOAD). "
                        "Reliability is unavailable and it is not classified as a sensor fault."
                    ),
                    reconstruction_method="NONE",
                    abstention_reason="Channel not uploaded",
                    model_version=model_version,
                    calibration_version=calibration_version,
                    evidence_state=str(SensorEvidenceState.MISSING_FROM_UPLOAD),
                    gate_decision="NOT_UPLOADED",
                    value_lifecycle="UNAVAILABLE",
                )
            )

    missing_list = [
        ch for ch in PHYSICAL_CHANNELS if ch not in uploaded_set and ch not in invalid_set
    ]
    summary = {
        "analysis_status": "INSUFFICIENT_SENSOR_COVERAGE",
        "uploaded_sensors": [ch for ch in PHYSICAL_CHANNELS if ch in uploaded_set],
        "missing_sensors": missing_list,
        "invalid_sensors": [ch for ch in PHYSICAL_CHANNELS if ch in invalid_set],
        "n_uploaded": len(uploaded_set),
        "n_missing": len(missing_list),
        "n_invalid": len(invalid_set),
        "n_present_modalities": len(present_modalities),
        "present_modalities": present_modalities,
        "min_required_channels": min_required_channels,
        "min_required_modalities": min_required_modalities,
        "sensor_faults_confirmed": 0,
        "sensor_faults_suspected": "Not established",
        "health_assessments_unavailable": len(PHYSICAL_CHANNELS) - len(uploaded_set),
        "system_reconstruction_eligible": False,
        "mean_reliability": None,
        "explanation": (
            f"The uploaded dataset contains {len(uploaded_set)} of {len(PHYSICAL_CHANNELS)} physical sensor "
            f"channel(s) ({', '.join(ch for ch in PHYSICAL_CHANNELS if ch in uploaded_set) or 'none'}) "
            f"across {len(present_modalities)}/5 modalities. "
            f"At least {min_required_channels} physical channels across at least {min_required_modalities} "
            "distinct modalities are required for cross-modal fault detection, reliability scoring, and system-wide reconstruction."
        ),
    }
    return records, summary


def _load_known_undercovered_sensors(
    fallback: tuple[str, ...] = ("EPS1", "FS2", "PS2", "VS1", "TS2"),
) -> tuple[str, ...]:
    """Load empirically undercovered sensor IDs dynamically from validation summary artifacts."""
    root = Path(__file__).resolve().parents[3]
    candidates = (
        root / "reports" / "p34_2" / "p34_2_model_validation_summary.json",
        root / "reports" / "p34" / "p34_model_validation_summary.json",
    )
    for cand in candidates:
        if cand.exists():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                raw_list = data.get("undercovered_sensors", [])
                parsed = tuple(str(item).split(" ", 1)[0].strip() for item in raw_list if item)
                if parsed:
                    return parsed
            except Exception:
                continue
    return fallback


def build_dataset_analysis_summary(
    df: pd.DataFrame,
    result: RAEGCRResult,
    jr_df: pd.DataFrame,
    *,
    uploaded_sensors: list[str] | None = None,
    invalid_sensors: list[str] | None = None,
    n_non_finite_values: int = 0,
    undercovered_sensors_known: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Summarize multi-cycle inference across analysed cycles plus derived Result Validity."""
    if undercovered_sensors_known is None:
        undercovered_sensors_known = _load_known_undercovered_sensors()
    uploaded_set = set(uploaded_sensors) if uploaded_sensors is not None else set(PHYSICAL_CHANNELS)
    invalid_set = set(invalid_sensors or [])
    valid_uploaded = [
        ch for ch in PHYSICAL_CHANNELS if ch in uploaded_set and ch not in invalid_set
    ]
    present_mods = sorted({SENSOR_MODALITY[ch] for ch in valid_uploaded})

    n_cycles = int(len(df))
    n_rejected = (
        int((jr_df["joint_state"] == "INSUFFICIENT_EVIDENCE").sum()) if not jr_df.empty else 0
    )
    n_analysed = n_cycles - n_rejected

    per_sensor_rows: list[dict[str, Any]] = []
    flagged_cycles_set: set[int] = set()
    all_valid_rels: list[float] = []

    for ch in PHYSICAL_CHANNELS:
        if ch in invalid_set:
            per_sensor_rows.append(
                {
                    "sensor": ch,
                    "modality": SENSOR_MODALITY[ch],
                    "unit": CHANNEL_UNITS[ch],
                    "status": "PRESENT_BUT_INVALID",
                    "cycles_flagged": 0,
                    "alert_rate_pct": 0.0,
                    "mean_anomaly_score": None,
                    "mean_reliability": None,
                    "reconstructions_accepted": 0,
                    "reconstructions_degraded": 0,
                    "reconstructions_rejected": 0,
                }
            )
            continue
        if ch not in uploaded_set:
            per_sensor_rows.append(
                {
                    "sensor": ch,
                    "modality": SENSOR_MODALITY[ch],
                    "unit": CHANNEL_UNITS[ch],
                    "status": "MISSING_FROM_UPLOAD",
                    "cycles_flagged": 0,
                    "alert_rate_pct": 0.0,
                    "mean_anomaly_score": None,
                    "mean_reliability": None,
                    "reconstructions_accepted": 0,
                    "reconstructions_degraded": 0,
                    "reconstructions_rejected": 0,
                }
            )
            continue

        masks_ch = result.detector_masks[ch].to_numpy(dtype=int) == 1
        probs_ch = result.detector_probs[ch].to_numpy(dtype=float)
        rels_ch = result.reliability_scores[ch].to_numpy(dtype=float)
        gates_ch = result.gate_decisions[ch].to_numpy(dtype=object)

        n_faulty = int(masks_ch.sum())
        if n_faulty > 0:
            flagged_cycles_set.update(int(x) for x in np.where(masks_ch)[0])
        mean_rel = float(np.nanmean(rels_ch)) if len(rels_ch) > 0 else None
        if mean_rel is not None and np.isfinite(mean_rel):
            all_valid_rels.append(mean_rel)

        n_acc = int((gates_ch == "ACCEPT").sum())
        n_deg = int((gates_ch == "DEGRADED").sum())
        n_rej = int((gates_ch == "REJECT").sum())
        status = "ANOMALY_FLAGGED" if n_faulty > 0 else "CONSISTENT"
        per_sensor_rows.append(
            {
                "sensor": ch,
                "modality": SENSOR_MODALITY[ch],
                "unit": CHANNEL_UNITS[ch],
                "status": status,
                "cycles_flagged": n_faulty,
                "alert_rate_pct": round(100.0 * n_faulty / max(n_cycles, 1), 2),
                "mean_anomaly_score": round(float(np.nanmean(probs_ch)), 4),
                "mean_reliability": round(mean_rel, 4) if mean_rel is not None else None,
                "reconstructions_accepted": n_acc,
                "reconstructions_degraded": n_deg,
                "reconstructions_rejected": n_rej,
            }
        )

    total_rec_acc = sum(
        r["reconstructions_accepted"] + r["reconstructions_degraded"] for r in per_sensor_rows
    )
    total_rec_rej = sum(r["reconstructions_rejected"] for r in per_sensor_rows)
    mean_rel_overall = float(np.mean(all_valid_rels)) if all_valid_rels else None

    has_warnings = bool(
        invalid_set or len(valid_uploaded) < 14 or n_non_finite_values > 0 or n_rejected > 0
    )
    if n_analysed == 0:
        overall_status = "INSUFFICIENT_EVIDENCE"
    elif has_warnings:
        overall_status = "ASSESSMENT_COMPLETE_WITH_WARNINGS"
    else:
        overall_status = "ASSESSMENT_COMPLETE"

    data_quality_state = (
        "Fail"
        if len(valid_uploaded) == 0
        else ("Warning" if (invalid_set or n_non_finite_values > 0) else "Pass")
    )
    coverage_state = "Pass" if (len(valid_uploaded) >= 8 and len(present_mods) >= 3) else "Fail"
    model_app_state = (
        "Supported"
        if len(valid_uploaded) == 14 and n_cycles >= 1
        else ("Limited" if coverage_state == "Pass" else "Unsupported")
    )
    flagged_undercovered = [
        r["sensor"]
        for r in per_sensor_rows
        if r["sensor"] in undercovered_sensors_known
        and (r["reconstructions_accepted"] + r["reconstructions_degraded"]) > 0
    ]
    if total_rec_acc + total_rec_rej == 0:
        unc_state = "Unavailable (no reconstruction needed)"
    elif flagged_undercovered:
        unc_state = (
            f"Undercovered warning ({', '.join(flagged_undercovered)} < 90% empirical benchmark)"
        )
    else:
        unc_state = "Acceptable"

    return {
        "overall_status": overall_status,
        "n_cycles_available": n_cycles,
        "n_cycles_analysed": n_analysed,
        "n_cycles_rejected": n_rejected,
        "n_cycles_failed": 0,
        "n_valid_sensors": len(valid_uploaded),
        "n_missing_sensors": len(PHYSICAL_CHANNELS) - len(valid_uploaded) - len(invalid_set),
        "n_invalid_sensors": len(invalid_set),
        "n_present_modalities": len(present_mods),
        "mean_reliability_uploaded": round(mean_rel_overall, 4)
        if mean_rel_overall is not None
        else None,
        "flagged_cycle_indices": sorted(flagged_cycles_set),
        "per_sensor_summary": per_sensor_rows,
        "result_validity": {
            "data_quality": data_quality_state,
            "coverage_eligibility": coverage_state,
            "model_applicability": model_app_state,
            "reconstruction_uncertainty": unc_state,
            "overall_evidence_sufficiency": "Sufficient"
            if n_analysed > 0 and coverage_state == "Pass"
            else "Insufficient",
        },
    }


def multi_cycle_summary_to_json(summary: dict[str, Any]) -> str:
    return json.dumps(summary, indent=2)


def multi_cycle_summary_to_csv(summary: dict[str, Any]) -> str:
    return pd.DataFrame(summary.get("per_sensor_summary", [])).to_csv(index=False)


def explanations_to_json(records: list[SensorExplanationRecord]) -> str:
    return json.dumps([r.to_dict() for r in records], indent=2)


def explanations_to_csv(records: list[SensorExplanationRecord]) -> str:
    return pd.DataFrame([r.to_dict() for r in records]).to_csv(index=False)
