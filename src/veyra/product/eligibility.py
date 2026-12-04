"""Multisensor coverage and modality eligibility assessment for VEYRA."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.ra_egcr.regime import MODALITY_SENSORS, SENSOR_MODALITY


@dataclass
class CoverageEligibilityAssessment:
    """Explicit sensor-count and modality-count eligibility evaluation."""

    coverage_status: str  # COMPLETE | PARTIAL | INSUFFICIENT_COVERAGE
    eligible: bool
    n_present_sensors: int
    n_missing_sensors: int
    n_invalid_sensors: int
    n_present_modalities: int
    min_healthy_sensors: int
    min_healthy_modalities: int
    present_sensors: list[str] = field(default_factory=list)
    missing_sensors: list[str] = field(default_factory=list)
    invalid_sensors: list[str] = field(default_factory=list)
    present_modalities: list[str] = field(default_factory=list)
    missing_modalities: list[str] = field(default_factory=list)
    per_sensor_donor_eligible: dict[str, bool] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def assess_coverage_eligibility(
    present_sensors: list[str] | tuple[str, ...] | set[str],
    invalid_sensors: list[str] | tuple[str, ...] | set[str] | None = None,
    *,
    min_healthy_sensors: int = 8,
    min_healthy_modalities: int = 3,
) -> CoverageEligibilityAssessment:
    """Assess whether uploaded physical sensors satisfy VEYRA multisensor requirements.

    Both ``n_present_sensors >= min_healthy_sensors`` (default 8) and
    ``n_present_modalities >= min_healthy_modalities`` (default 3) are required
    for cross-modal fault detection and system-wide reconstruction.
    """
    invalid_set = {ch for ch in (invalid_sensors or ()) if ch in PHYSICAL_CHANNELS}
    present_set = {ch for ch in present_sensors if ch in PHYSICAL_CHANNELS and ch not in invalid_set}

    ordered_present = [ch for ch in PHYSICAL_CHANNELS if ch in present_set]
    ordered_invalid = [ch for ch in PHYSICAL_CHANNELS if ch in invalid_set]
    ordered_missing = [
        ch for ch in PHYSICAL_CHANNELS if ch not in present_set and ch not in invalid_set
    ]

    all_modalities = tuple(MODALITY_SENSORS.keys())
    present_mods = [m for m in all_modalities if any(ch in present_set for ch in MODALITY_SENSORS[m])]
    missing_mods = [m for m in all_modalities if m not in present_mods]

    n_present = len(ordered_present)
    n_mods = len(present_mods)
    sensors_ok = n_present >= min_healthy_sensors
    modalities_ok = n_mods >= min_healthy_modalities
    eligible = sensors_ok and modalities_ok

    if n_present == len(PHYSICAL_CHANNELS) and not ordered_invalid:
        status = "COMPLETE"
    elif eligible:
        status = "PARTIAL"
    else:
        status = "INSUFFICIENT_COVERAGE"

    reasons: list[str] = []
    if not sensors_ok:
        reasons.append(
            f"Only {n_present}/{len(PHYSICAL_CHANNELS)} valid physical sensors present "
            f"(minimum {min_healthy_sensors} required)."
        )
    if not modalities_ok:
        reasons.append(
            f"Only {n_mods}/{len(all_modalities)} physical modalities covered "
            f"({', '.join(present_mods) or 'none'}; minimum {min_healthy_modalities} required)."
        )
    if ordered_invalid:
        reasons.append(f"Invalid/unusable uploaded channel(s): {', '.join(ordered_invalid)}.")
    if eligible and status == "PARTIAL":
        reasons.append(
            f"Partial coverage eligible ({n_present}/14 sensors across {n_mods}/5 modalities); "
            f"missing channels ({', '.join(ordered_missing)}) remain unavailable."
        )
    if status == "COMPLETE":
        reasons.append("All 14 physical sensors across all 5 modalities are present and valid.")

    per_sensor_donor_eligible: dict[str, bool] = {}
    for ch in PHYSICAL_CHANNELS:
        others = [c for c in ordered_present if c != ch]
        xm_others = [c for c in others if SENSOR_MODALITY[c] != SENSOR_MODALITY[ch]]
        per_sensor_donor_eligible[ch] = len(others) >= min_healthy_sensors and len(xm_others) >= 1

    return CoverageEligibilityAssessment(
        coverage_status=status,
        eligible=eligible,
        n_present_sensors=n_present,
        n_missing_sensors=len(ordered_missing),
        n_invalid_sensors=len(ordered_invalid),
        n_present_modalities=n_mods,
        min_healthy_sensors=min_healthy_sensors,
        min_healthy_modalities=min_healthy_modalities,
        present_sensors=ordered_present,
        missing_sensors=ordered_missing,
        invalid_sensors=ordered_invalid,
        present_modalities=present_mods,
        missing_modalities=missing_mods,
        per_sensor_donor_eligible=per_sensor_donor_eligible,
        reasons=reasons,
    )
