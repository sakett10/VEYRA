"""Validation data structures and file-size / missing-data helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import pandas as pd

from veyra.product.eligibility import CoverageEligibilityAssessment
from veyra.product.ingestion.profiling import DatasetScanReport
from veyra.product.real_data import AnalysisMetadata

MAX_FILE_SIZE_BYTES = 100 * 1024 * 1024  # 100 MB safety cap per upload
MissingDataPolicy = Literal["preserve", "forward_fill", "interpolate"]


@dataclass
class UniversalIngestionResult:
    """Unified output returned by ``ingest_uploaded_files`` for UI and RA-EGCR pipeline."""

    valid: bool
    detected_formats: list[str]
    files_summary: list[dict[str, Any]]
    raw_preview_df: pd.DataFrame
    feature_df: pd.DataFrame
    is_time_series: bool
    is_preprocessed_98f: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sensor_mapping: dict[str, str] = field(default_factory=dict)
    unmapped_columns: list[str] = field(default_factory=list)
    missing_sensors: list[str] = field(default_factory=list)
    invalid_sensors: list[str] = field(default_factory=list)
    coverage_status: str = "COMPLETE"
    excluded_virtual_channels: list[str] = field(default_factory=list)
    timestamp_col: str | None = None
    estimated_hz: float | None = None
    n_duplicate_timestamps: int = 0
    n_non_finite_values: int = 0
    metadata: AnalysisMetadata | None = None
    scan_status: str = "Complete"
    scan_report: DatasetScanReport | None = None
    eligibility: CoverageEligibilityAssessment | None = None
    total_raw_samples: int = 0
    raw_non_finite_values: int = 0
    file_mapping_table: list[dict[str, Any]] = field(default_factory=list)


def apply_missing_data_policy(
    df: pd.DataFrame,
    sensor_cols: list[str],
    policy: MissingDataPolicy,
) -> tuple[pd.DataFrame, list[str]]:
    """Apply explicit missing-data handling policy without silent fabrication."""
    notes: list[str] = []
    if policy == "preserve" or not sensor_cols:
        return df, notes

    out = df.copy()
    if policy == "forward_fill":
        out[sensor_cols] = out[sensor_cols].ffill()
        notes.append("Applied explicit forward-fill to missing sensor samples (user-configured).")
    elif policy == "interpolate":
        out[sensor_cols] = out[sensor_cols].interpolate(method="linear", limit_area="inside")
        notes.append("Applied explicit linear interpolation to interior missing samples (user-configured).")
    return out, notes
