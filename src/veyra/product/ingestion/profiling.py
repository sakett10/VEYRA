"""Full-dataset scanning, per-channel statistical profiling, and data-quality reporting."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CHANNEL_LENGTHS
from veyra.product.eligibility import CoverageEligibilityAssessment
from veyra.product.real_data import CHANNEL_UNITS
from veyra.ra_egcr.regime import SENSOR_MODALITY


class ScanStatus(StrEnum):
    """Explicit lifecycle states for a VEYRA dataset scan."""

    NOT_STARTED = "Not started"
    READING_FILES = "Reading files"
    PARSING = "Parsing"
    MAPPING_SENSORS = "Mapping sensors"
    PROFILING = "Profiling"
    VALIDATING = "Validating"
    COMPLETE = "Complete"
    COMPLETED_WITH_WARNINGS = "Completed with warnings"
    FAILED = "Failed"


@dataclass
class ChannelProfile:
    """Comprehensive statistical and structural profile of one physical sensor channel."""

    sensor: str
    modality: str
    unit: str
    n_files: int
    source_files: list[str]
    n_cycles_parsed: int
    expected_shape: str
    observed_shape: str
    total_raw_samples: int
    sampling_hz: float | None
    min_val: float | None
    max_val: float | None
    mean_val: float | None
    std_val: float | None
    median_val: float | None
    p05: float | None
    p25: float | None
    p75: float | None
    p95: float | None
    zero_count: int
    zero_pct: float
    nan_count: int
    pos_inf_count: int
    neg_inf_count: int
    non_finite_count: int
    repeated_value_count: int
    constant_cycle_count: int
    near_constant_cycle_count: int
    missing_cycle_count: int
    malformed_count: int
    parsing_failures: int
    mapping_status: str
    status: str  # VALID | WARNING | INVALID | MISSING
    representative_waveform: list[float] = field(default_factory=list)
    representative_raw_length: int = 0
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DataQualityFinding:
    """Severity-ordered data quality observation with actionable guidance."""

    severity: str  # CRITICAL | WARNING | INFO
    issue: str
    sensor: str
    affected_scope: str
    evidence: str
    recommended_action: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DatasetScanReport:
    """Complete dataset scan & data-quality report for an uploaded or bundled dataset."""

    dataset_identity: str
    scan_status: str
    scan_complete: bool
    total_files: int
    total_cycles_processed: int
    total_raw_samples_scanned: int
    physical_sensors_found: int
    missing_sensors_count: int
    invalid_sensors_count: int
    parsing_failures: int
    coverage_status: str
    present_modalities: list[str]
    missing_modalities: list[str]
    excluded_virtual_channels: list[str]
    file_inventory: list[dict[str, Any]]
    sensor_mapping: dict[str, str]
    channel_profiles: list[ChannelProfile]
    findings: list[DataQualityFinding]
    unsupported_or_ambiguous_formats: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_identity": self.dataset_identity,
            "scan_status": self.scan_status,
            "scan_complete": self.scan_complete,
            "total_files": self.total_files,
            "total_cycles_processed": self.total_cycles_processed,
            "total_raw_samples_scanned": self.total_raw_samples_scanned,
            "physical_sensors_found": self.physical_sensors_found,
            "missing_sensors_count": self.missing_sensors_count,
            "invalid_sensors_count": self.invalid_sensors_count,
            "parsing_failures": self.parsing_failures,
            "coverage_status": self.coverage_status,
            "present_modalities": self.present_modalities,
            "missing_modalities": self.missing_modalities,
            "excluded_virtual_channels": self.excluded_virtual_channels,
            "file_inventory": self.file_inventory,
            "sensor_mapping": self.sensor_mapping,
            "channel_profiles": [cp.to_dict() for cp in self.channel_profiles],
            "findings": [f.to_dict() for f in self.findings],
            "unsupported_or_ambiguous_formats": self.unsupported_or_ambiguous_formats,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def channel_profile_df(self) -> pd.DataFrame:
        rows: list[dict[str, Any]] = []
        for cp in self.channel_profiles:
            d = cp.to_dict()
            d.pop("representative_waveform", None)
            d["source_files"] = ", ".join(cp.source_files)
            d["notes"] = "; ".join(cp.notes)
            rows.append(d)
        return pd.DataFrame(rows)

    def file_inventory_df(self) -> pd.DataFrame:
        return pd.DataFrame(self.file_inventory)


def _downsample_waveform(vals: np.ndarray, max_points: int = 200) -> list[float]:
    if vals.size == 0:
        return []
    if vals.size <= max_points:
        return [float(x) if np.isfinite(x) else None for x in vals]  # type: ignore[misc]
    idx = np.linspace(0, vals.size - 1, num=max_points, dtype=int)
    return [float(vals[i]) if np.isfinite(vals[i]) else None for i in idx]  # type: ignore[misc]


def profile_raw_channel_matrix(
    channel: str,
    matrix: np.ndarray,
    *,
    filename: str,
    sampling_hz: float | None,
    unit: str | None = None,
    expected_samples_per_cycle: int | None = None,
) -> ChannelProfile:
    """Compute exact vectorized raw-sample statistics for a 2D (n_cycles, n_samples) matrix."""
    arr = np.asarray(matrix, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    n_cycles, n_steps = arr.shape
    total_samples = int(arr.size)

    nan_mask = np.isnan(arr)
    pos_inf_mask = np.isposinf(arr)
    neg_inf_mask = np.isneginf(arr)
    finite_mask = np.isfinite(arr)

    nan_count = int(nan_mask.sum())
    pos_inf_count = int(pos_inf_mask.sum())
    neg_inf_count = int(neg_inf_mask.sum())
    non_finite_count = nan_count + pos_inf_count + neg_inf_count

    finite_vals = arr[finite_mask]
    n_finite = int(finite_vals.size)

    exp_len = expected_samples_per_cycle or CHANNEL_LENGTHS.get(channel)
    expected_shape = f"({n_cycles}, {exp_len})" if exp_len is not None else f"({n_cycles}, N)"
    observed_shape = f"({n_cycles}, {n_steps})"

    notes: list[str] = []
    if exp_len is not None and n_steps != exp_len:
        notes.append(f"Observed {n_steps} samples/cycle vs standard UCI length {exp_len}.")

    if n_finite == 0:
        return ChannelProfile(
            sensor=channel,
            modality=SENSOR_MODALITY.get(channel, "unknown"),
            unit=unit or CHANNEL_UNITS.get(channel, ""),
            n_files=1,
            source_files=[filename],
            n_cycles_parsed=n_cycles,
            expected_shape=expected_shape,
            observed_shape=observed_shape,
            total_raw_samples=total_samples,
            sampling_hz=sampling_hz,
            min_val=None,
            max_val=None,
            mean_val=None,
            std_val=None,
            median_val=None,
            p05=None,
            p25=None,
            p75=None,
            p95=None,
            zero_count=0,
            zero_pct=0.0,
            nan_count=nan_count,
            pos_inf_count=pos_inf_count,
            neg_inf_count=neg_inf_count,
            non_finite_count=non_finite_count,
            repeated_value_count=0,
            constant_cycle_count=0,
            near_constant_cycle_count=0,
            missing_cycle_count=n_cycles,
            malformed_count=non_finite_count,
            parsing_failures=0,
            mapping_status="MAPPED",
            status="INVALID",
            representative_waveform=_downsample_waveform(arr[0]) if n_cycles > 0 else [],
            representative_raw_length=n_steps,
            notes=notes + ["No finite numeric values found in channel."],
        )

    zero_count = int((finite_vals == 0.0).sum())
    zero_pct = float(100.0 * zero_count / total_samples) if total_samples > 0 else 0.0
    min_val = float(np.min(finite_vals))
    max_val = float(np.max(finite_vals))
    mean_val = float(np.mean(finite_vals))
    std_val = float(np.std(finite_vals))
    p05, p25, median_val, p75, p95 = (
        float(v) for v in np.percentile(finite_vals, [5, 25, 50, 75, 95])
    )

    if n_steps > 1:
        # Adjacent identical finite samples within cycles
        same_adj = (arr[:, 1:] == arr[:, :-1]) & finite_mask[:, 1:] & finite_mask[:, :-1]
        repeated_count = int(same_adj.sum())
    else:
        repeated_count = 0

    row_has_finite = finite_mask.any(axis=1)
    missing_cycle_count = int((~row_has_finite).sum())

    arr_clean = np.where(finite_mask, arr, np.nan)
    with np.errstate(all="ignore"):
        cycle_stds = np.nanstd(arr_clean, axis=1)
    constant_cycle_count = int(np.sum(row_has_finite & (cycle_stds == 0.0)))
    near_constant_cycle_count = int(np.sum(row_has_finite & (cycle_stds > 0.0) & (cycle_stds < 1e-6)))

    status = "VALID"
    if non_finite_count > 0 or missing_cycle_count > 0:
        status = "WARNING"
        notes.append(f"{non_finite_count} non-finite sample(s) across {missing_cycle_count} fully empty cycle(s).")
    if channel == "PS4" and constant_cycle_count > 0:
        notes.append(
            f"PS4 has {constant_cycle_count}/{n_cycles} legitimate zero-variance cycle(s) (baseline atmospheric/idle state)."
        )

    return ChannelProfile(
        sensor=channel,
        modality=SENSOR_MODALITY.get(channel, "unknown"),
        unit=unit or CHANNEL_UNITS.get(channel, ""),
        n_files=1,
        source_files=[filename],
        n_cycles_parsed=n_cycles,
        expected_shape=expected_shape,
        observed_shape=observed_shape,
        total_raw_samples=total_samples,
        sampling_hz=sampling_hz,
        min_val=min_val,
        max_val=max_val,
        mean_val=mean_val,
        std_val=std_val,
        median_val=median_val,
        p05=p05,
        p25=p25,
        p75=p75,
        p95=p95,
        zero_count=zero_count,
        zero_pct=round(zero_pct, 4),
        nan_count=nan_count,
        pos_inf_count=pos_inf_count,
        neg_inf_count=neg_inf_count,
        non_finite_count=non_finite_count,
        repeated_value_count=repeated_count,
        constant_cycle_count=constant_cycle_count,
        near_constant_cycle_count=near_constant_cycle_count,
        missing_cycle_count=missing_cycle_count,
        malformed_count=0,
        parsing_failures=0,
        mapping_status="MAPPED",
        status=status,
        representative_waveform=_downsample_waveform(arr[0]) if n_cycles > 0 else [],
        representative_raw_length=n_steps,
        notes=notes,
    )


def profile_tabular_channel(
    channel: str,
    raw_series: pd.Series,
    *,
    filename: str,
    sampling_hz: float | None,
    source_col: str,
    unit: str | None = None,
) -> ChannelProfile:
    """Profile a single mapped column from a CSV/Parquet/JSON/etc. upload."""
    coerced = pd.to_numeric(raw_series, errors="coerce")
    malformed_count = int((raw_series.notna() & coerced.isna()).sum())
    vals = coerced.to_numpy(dtype=np.float64)
    prof = profile_raw_channel_matrix(
        channel,
        vals.reshape(1, -1),
        filename=filename,
        sampling_hz=sampling_hz,
        unit=unit,
        expected_samples_per_cycle=len(vals),
    )
    prof.n_cycles_parsed = 1
    prof.expected_shape = f"({len(vals)}, 1)"
    prof.observed_shape = f"({len(vals)}, 1)"
    prof.malformed_count = malformed_count
    prof.mapping_status = f"MAPPED ({source_col} -> {channel})"
    if malformed_count > 0 and prof.status == "VALID":
        prof.status = "WARNING"
        prof.notes.append(f"{malformed_count} malformed non-numeric token(s) coerced to NaN.")
    return prof


def build_missing_channel_profile(channel: str) -> ChannelProfile:
    return ChannelProfile(
        sensor=channel,
        modality=SENSOR_MODALITY.get(channel, "unknown"),
        unit=CHANNEL_UNITS.get(channel, ""),
        n_files=0,
        source_files=[],
        n_cycles_parsed=0,
        expected_shape=f"(N, {CHANNEL_LENGTHS.get(channel, 'M')})",
        observed_shape="(0, 0)",
        total_raw_samples=0,
        sampling_hz=None,
        min_val=None,
        max_val=None,
        mean_val=None,
        std_val=None,
        median_val=None,
        p05=None,
        p25=None,
        p75=None,
        p95=None,
        zero_count=0,
        zero_pct=0.0,
        nan_count=0,
        pos_inf_count=0,
        neg_inf_count=0,
        non_finite_count=0,
        repeated_value_count=0,
        constant_cycle_count=0,
        near_constant_cycle_count=0,
        missing_cycle_count=0,
        malformed_count=0,
        parsing_failures=0,
        mapping_status="MISSING_FROM_UPLOAD",
        status="MISSING",
        notes=["Channel was not included in the uploaded dataset."],
    )


def build_dataset_scan_report(
    *,
    dataset_identity: str,
    scan_status: ScanStatus,
    file_inventory: list[dict[str, Any]],
    sensor_mapping: dict[str, str],
    channel_profiles_by_ch: dict[str, ChannelProfile],
    eligibility: CoverageEligibilityAssessment,
    excluded_virtual_channels: list[str],
    parsing_failures: int,
    errors: list[str],
    warnings: list[str],
    unsupported_or_ambiguous: list[str] | None = None,
) -> DatasetScanReport:
    """Assemble severity-ordered data-quality findings and full DatasetScanReport."""
    ordered_profiles: list[ChannelProfile] = []
    for ch in PHYSICAL_CHANNELS:
        if ch in channel_profiles_by_ch:
            ordered_profiles.append(channel_profiles_by_ch[ch])
        else:
            ordered_profiles.append(build_missing_channel_profile(ch))

    findings: list[DataQualityFinding] = []
    for err in errors:
        findings.append(
            DataQualityFinding(
                severity="CRITICAL",
                issue="Ingestion / validation error",
                sensor="DATASET",
                affected_scope="Upload",
                evidence=err,
                recommended_action="Fix the file format, schema, or duplicate mapping before running analysis.",
            )
        )

    if not eligibility.eligible:
        findings.append(
            DataQualityFinding(
                severity="CRITICAL",
                issue="Insufficient multisensor coverage",
                sensor=", ".join(eligibility.missing_sensors) or "DATASET",
                affected_scope=f"{eligibility.n_present_sensors}/14 sensors, {eligibility.n_present_modalities}/5 modalities",
                evidence=" ".join(eligibility.reasons),
                recommended_action="Upload at least 8 physical sensors spanning at least 3 distinct modalities.",
            )
        )

    for cp in ordered_profiles:
        if cp.status == "INVALID":
            findings.append(
                DataQualityFinding(
                    severity="CRITICAL",
                    issue="Invalid / non-numeric uploaded channel",
                    sensor=cp.sensor,
                    affected_scope=f"{cp.n_cycles_parsed} cycles / {cp.total_raw_samples} samples",
                    evidence=f"non_finite={cp.non_finite_count}, malformed={cp.malformed_count}",
                    recommended_action=f"Verify numeric encoding and column mapping for {cp.sensor}.",
                )
            )
        elif cp.non_finite_count > 0 or cp.malformed_count > 0:
            findings.append(
                DataQualityFinding(
                    severity="WARNING",
                    issue="Non-finite or malformed readings in uploaded channel",
                    sensor=cp.sensor,
                    affected_scope=f"{cp.non_finite_count + cp.malformed_count} sample(s)",
                    evidence=f"NaN={cp.nan_count}, +Inf={cp.pos_inf_count}, -Inf={cp.neg_inf_count}, malformed={cp.malformed_count}",
                    recommended_action="Inspect affected cycles; VEYRA preserves missingness without silent zero imputation.",
                )
            )
        elif cp.status == "MISSING":
            findings.append(
                DataQualityFinding(
                    severity="WARNING" if eligibility.eligible else "INFO",
                    issue="Channel missing from upload",
                    sensor=cp.sensor,
                    affected_scope="All cycles",
                    evidence="MISSING_FROM_UPLOAD (not counted as a physical hardware fault)",
                    recommended_action=f"Upload {cp.sensor} if full 14-channel coverage is desired.",
                )
            )
        elif cp.sensor == "PS4" and cp.constant_cycle_count > 0:
            findings.append(
                DataQualityFinding(
                    severity="INFO",
                    issue="Legitimate zero-variance cycles observed on PS4",
                    sensor="PS4",
                    affected_scope=f"{cp.constant_cycle_count}/{cp.n_cycles_parsed} cycle(s)",
                    evidence=f"zero_count={cp.zero_count} ({cp.zero_pct:.1f}%), std=0.0 in idle/baseline cycles",
                    recommended_action="No action needed; preserved as valid physical baseline behavior.",
                )
            )

    if excluded_virtual_channels:
        findings.append(
            DataQualityFinding(
                severity="INFO",
                issue="Virtual/derived channels excluded to prevent leakage (D012)",
                sensor=", ".join(sorted(set(excluded_virtual_channels))),
                affected_scope="Excluded at ingestion",
                evidence="CE, CP, SE, and profile.txt cannot enter the physical sensor-integrity pipeline.",
                recommended_action="No action needed; virtual-channel exclusion is enforced automatically.",
            )
        )

    sev_rank = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    findings.sort(key=lambda f: sev_rank.get(f.severity, 9))

    total_cycles = max((cp.n_cycles_parsed for cp in ordered_profiles if cp.n_cycles_parsed > 0), default=0)
    total_raw_samples = sum(cp.total_raw_samples for cp in ordered_profiles)

    return DatasetScanReport(
        dataset_identity=dataset_identity,
        scan_status=str(scan_status),
        scan_complete=scan_status in (ScanStatus.COMPLETE, ScanStatus.COMPLETED_WITH_WARNINGS),
        total_files=len(file_inventory),
        total_cycles_processed=total_cycles,
        total_raw_samples_scanned=total_raw_samples,
        physical_sensors_found=eligibility.n_present_sensors,
        missing_sensors_count=eligibility.n_missing_sensors,
        invalid_sensors_count=eligibility.n_invalid_sensors,
        parsing_failures=parsing_failures,
        coverage_status=eligibility.coverage_status,
        present_modalities=eligibility.present_modalities,
        missing_modalities=eligibility.missing_modalities,
        excluded_virtual_channels=sorted(set(excluded_virtual_channels)),
        file_inventory=file_inventory,
        sensor_mapping=dict(sensor_mapping),
        channel_profiles=ordered_profiles,
        findings=findings,
        unsupported_or_ambiguous_formats=unsupported_or_ambiguous or [],
    )
