"""User-facing real-data CSV upload, schema mapping, and manual input ingestion (P29 Phase 3)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.experimental.missingness_features import (
    MISSINGNESS_FEATURE_NAMES,
    extract_missingness_features,
)

CHANNEL_UNITS: dict[str, str] = {
    "PS1": "bar",
    "PS2": "bar",
    "PS3": "bar",
    "PS4": "bar",
    "PS5": "bar",
    "PS6": "bar",
    "EPS1": "W",
    "FS1": "l/min",
    "FS2": "l/min",
    "TS1": "degC",
    "TS2": "degC",
    "TS3": "degC",
    "TS4": "degC",
    "VS1": "mm/s",
}


@dataclass
class AnalysisMetadata:
    input_source: str
    dataset_or_upload_id: str
    sensor_names: list[str]
    units: dict[str, str]
    sampling_info: str
    processing_config: dict[str, Any]
    model_version: str
    analysis_timestamp: str
    fault_injection_config: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class IngestionValidationResult:
    valid: bool
    is_time_series: bool
    feature_df: pd.DataFrame
    errors: list[str]
    warnings: list[str]
    unmapped_columns: list[str]
    missing_sensors: list[str]
    timestamp_col: str | None
    estimated_hz: float | None
    n_duplicate_timestamps: int
    n_non_finite_values: int
    metadata: AnalysisMetadata


def _summarize_series_to_cycle_row(df: pd.DataFrame, present_sensors: list[str]) -> pd.DataFrame:
    """Summarize a multi-row time-series recording into 154 VEYRA cycle features (98 stats + 56 missingness)."""
    row: dict[str, float] = {}
    miss_row: dict[str, float] = {}
    for ch in PHYSICAL_CHANNELS:
        if ch not in present_sensors or ch not in df.columns:
            for suf in CYCLE_FEATURE_SUFFIXES:
                row[f"{ch}_{suf}"] = np.nan
            for m_name in MISSINGNESS_FEATURE_NAMES:
                miss_row[f"{ch}_{m_name}"] = 1.0
            continue
        vals = df[ch].to_numpy(dtype=np.float64)
        vals_clean = np.where(np.isfinite(vals), vals, np.nan)
        m_feats = (
            extract_missingness_features(vals_clean)
            if vals_clean.size > 0
            else {m_name: 1.0 for m_name in MISSINGNESS_FEATURE_NAMES}
        )
        for m_name in MISSINGNESS_FEATURE_NAMES:
            miss_row[f"{ch}_{m_name}"] = float(m_feats[m_name])

        finite = vals[np.isfinite(vals)]
        if len(finite) == 0:
            for suf in CYCLE_FEATURE_SUFFIXES:
                row[f"{ch}_{suf}"] = np.nan
            continue
        mid = max(len(finite) // 2, 1)
        fh = float(np.mean(finite[:mid]))
        lh = float(np.mean(finite[-mid:]))
        diffs = np.diff(finite) if len(finite) > 1 else np.array([0.0])
        q75, q25 = np.percentile(finite, [75, 25])
        row[f"{ch}_mean"] = float(np.mean(finite))
        row[f"{ch}_std"] = float(np.std(finite))
        row[f"{ch}_min"] = float(np.min(finite))
        row[f"{ch}_max"] = float(np.max(finite))
        row[f"{ch}_diff1_std"] = float(np.std(diffs))
        row[f"{ch}_half_delta"] = lh - fh
        row[f"{ch}_iqr"] = float(q75 - q25)
    row.update(miss_row)
    return pd.DataFrame([row])


def validate_and_ingest_csv(
    raw_df: pd.DataFrame,
    upload_id: str = "uploaded_csv",
    column_mapping: dict[str, str] | None = None,
    declared_units: dict[str, str] | None = None,
    expected_hz: float | None = None,
    model_version: str = "VEYRA-RA-EGCR-P29",
) -> IngestionValidationResult:
    """Validate uploaded CSV (time-series or pre-summarized cycle features) without guessing."""
    errors: list[str] = []
    warnings: list[str] = []

    if raw_df.empty:
        errors.append("Uploaded CSV is empty (0 rows). Supply at least 1 measurement row.")
        meta = AnalysisMetadata(
            input_source="csv_upload",
            dataset_or_upload_id=upload_id,
            sensor_names=[],
            units={},
            sampling_info="unknown (empty)",
            processing_config={"column_mapping": column_mapping or {}},
            model_version=model_version,
            analysis_timestamp=datetime.now(UTC).isoformat(),
        )
        return IngestionValidationResult(
            valid=False,
            is_time_series=False,
            feature_df=pd.DataFrame(),
            errors=errors,
            warnings=warnings,
            unmapped_columns=[],
            missing_sensors=list(PHYSICAL_CHANNELS),
            timestamp_col=None,
            estimated_hz=None,
            n_duplicate_timestamps=0,
            n_non_finite_values=0,
            metadata=meta,
        )

    work = raw_df.copy()
    if column_mapping:
        # Never silently overwrite if target already exists
        work = work.rename(columns=column_mapping)

    # Timestamp detection
    ts_candidates = [c for c in work.columns if c.lower() in ("timestamp", "time", "datetime", "t")]
    ts_col = ts_candidates[0] if ts_candidates else None
    n_dup_ts = 0
    est_hz: float | None = None
    if ts_col is not None:
        parsed_ts = pd.to_datetime(work[ts_col], errors="coerce")
        if parsed_ts.isna().all():
            num_ts = pd.to_numeric(work[ts_col], errors="coerce")
            if num_ts.isna().any():
                errors.append(
                    f"Timestamp column '{ts_col}' contains malformed non-numeric values."
                )
            else:
                n_dup_ts = int(num_ts.duplicated().sum())
                diffs = np.diff(np.sort(num_ts.dropna().to_numpy(dtype=np.float64)))
                pos_diffs = diffs[diffs > 0]
                if len(pos_diffs) > 0:
                    est_hz = float(1.0 / np.median(pos_diffs))
        else:
            n_dup_ts = int(parsed_ts.duplicated().sum())
            parsed_valid = parsed_ts.dropna().sort_values()
            if len(parsed_valid) > 1:
                diffs = np.diff(
                    (parsed_valid - parsed_valid.iloc[0]).dt.total_seconds().to_numpy(dtype=np.float64)
                )
                pos_diffs = diffs[diffs > 0]
                if len(pos_diffs) > 0:
                    est_hz = float(1.0 / np.median(pos_diffs))
        if n_dup_ts > 0:
            warnings.append(f"Detected {n_dup_ts} duplicate timestamp(s) in '{ts_col}'.")
        if (
            expected_hz is not None
            and est_hz is not None
            and abs(est_hz - expected_hz) / expected_hz > 0.25
        ):
            warnings.append(
                f"Estimated rate ({est_hz:.2f} Hz) differs from expected ({expected_hz:.2f} Hz)."
            )

    # Check whether pre-summarized 154/98-feature schema or raw sensor columns
    req_98 = [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]
    req_56 = [f"{ch}_{m}" for ch in PHYSICAL_CHANNELS for m in MISSINGNESS_FEATURE_NAMES]
    req_154 = req_98 + req_56
    is_pre_154 = all(c in work.columns for c in req_154)
    is_pre_summarized = all(c in work.columns for c in req_98)
    present_raw = [c for c in PHYSICAL_CHANNELS if c in work.columns]
    known_cols = set(req_154) if is_pre_154 else set(req_98)
    unmapped = [
        c for c in work.columns if c not in PHYSICAL_CHANNELS and c not in known_cols and c != ts_col
    ]
    if unmapped:
        warnings.append(
            f"Unsupported/unmapped columns ignored (use mapping): {unmapped[:8]}"
        )

    # Validate declared units if provided
    if declared_units:
        for ch, u in declared_units.items():
            if ch in CHANNEL_UNITS and u.strip() and u.strip().lower() != CHANNEL_UNITS[ch].lower():
                errors.append(f"Unit mismatch for {ch}: got '{u}', expected '{CHANNEL_UNITS[ch]}'.")

    if not is_pre_summarized and not present_raw:
        errors.append(
            "No supported VEYRA physical sensor columns (PS1–PS6, EPS1, FS1–FS2, TS1–TS4, VS1) "
            "found. Please map your CSV columns explicitly."
        )

    # Check numeric types, ±Inf, and missingness
    check_cols = (req_154 if is_pre_154 else req_98) if is_pre_summarized else present_raw
    n_non_finite = 0
    for c in check_cols:
        coerced = pd.to_numeric(work[c], errors="coerce")
        malformed = work[c].notna() & coerced.isna()
        if malformed.any():
            errors.append(
                f"Column '{c}' contains {int(malformed.sum())} malformed non-numeric value(s)."
            )
        arr = coerced.to_numpy(dtype=np.float64)
        n_inf = int(np.isinf(arr).sum())
        if n_inf > 0:
            errors.append(f"Column '{c}' contains {n_inf} non-finite (+/-Inf) value(s).")
            n_non_finite += n_inf
        n_non_finite += int(np.isnan(arr).sum())
        work[c] = arr

    missing_sensors = (
        [] if is_pre_summarized else [ch for ch in PHYSICAL_CHANNELS if ch not in present_raw]
    )
    if not is_pre_summarized and len(present_raw) < 8:
        warnings.append(
            f"Only {len(present_raw)}/14 physical sensors supplied (< 8 minimum); "
            "system will report INSUFFICIENT_EVIDENCE for unsupported targets."
        )

    if errors:
        feature_df = pd.DataFrame()
    elif is_pre_154:
        feature_df = work[req_154].copy()
    elif is_pre_summarized:
        warnings.append(
            "Uploaded pre-summarized 98-feature CSV lacks sample-level missingness columns; "
            "sub-cycle missingness is recorded as NaN (1.0 when channel mean is NaN)."
        )
        feature_df = work[req_98].copy()
        for ch in PHYSICAL_CHANNELS:
            col_miss = np.where(np.isfinite(feature_df[f"{ch}_mean"].to_numpy(dtype=np.float64)), np.nan, 1.0)
            for m_name in MISSINGNESS_FEATURE_NAMES:
                feature_df[f"{ch}_{m_name}"] = col_miss
    else:
        feature_df = _summarize_series_to_cycle_row(work, present_raw)

    meta = AnalysisMetadata(
        input_source="csv_upload",
        dataset_or_upload_id=upload_id,
        sensor_names=list(PHYSICAL_CHANNELS) if is_pre_summarized else present_raw,
        units={
            c: CHANNEL_UNITS[c] for c in (PHYSICAL_CHANNELS if is_pre_summarized else present_raw)
        },
        sampling_info=(
            f"pre-summarized ({len(work)} cycle(s))"
            if is_pre_summarized
            else f"time-series ({len(work)} rows, est_hz={est_hz:.2f})"
            if est_hz is not None
            else f"time-series ({len(work)} rows, hz=unknown)"
        ),
        processing_config={
            "column_mapping": column_mapping or {},
            "is_pre_summarized": is_pre_summarized,
        },
        model_version=model_version,
        analysis_timestamp=datetime.now(UTC).isoformat(),
    )
    return IngestionValidationResult(
        valid=len(errors) == 0,
        is_time_series=(not is_pre_summarized) and len(work) > 1,
        feature_df=feature_df,
        errors=errors,
        warnings=warnings,
        unmapped_columns=unmapped,
        missing_sensors=missing_sensors,
        timestamp_col=ts_col,
        estimated_hz=est_hz,
        n_duplicate_timestamps=n_dup_ts,
        n_non_finite_values=n_non_finite,
        metadata=meta,
    )


def ingest_manual_input(
    readings: dict[str, float] | pd.DataFrame,
    is_time_series: bool = False,
    sampling_hz: float | None = None,
    input_id: str = "manual_input",
    model_version: str = "VEYRA-RA-EGCR-P29",
) -> IngestionValidationResult:
    """Ingest manual sensor input, explicitly distinguishing single reading vs time-series."""
    if isinstance(readings, dict):
        if is_time_series:
            return IngestionValidationResult(
                valid=False,
                is_time_series=True,
                feature_df=pd.DataFrame(),
                errors=["Time-series mode requires a multi-row table, not a single reading dict."],
                warnings=[],
                unmapped_columns=[],
                missing_sensors=list(PHYSICAL_CHANNELS),
                timestamp_col=None,
                estimated_hz=sampling_hz,
                n_duplicate_timestamps=0,
                n_non_finite_values=0,
                metadata=AnalysisMetadata(
                    input_source="manual_single_error",
                    dataset_or_upload_id=input_id,
                    sensor_names=[],
                    units={},
                    sampling_info="invalid",
                    processing_config={},
                    model_version=model_version,
                    analysis_timestamp=datetime.now(UTC).isoformat(),
                ),
            )
        raw_df = pd.DataFrame([readings])
    else:
        raw_df = readings.copy()

    res = validate_and_ingest_csv(
        raw_df,
        upload_id=input_id,
        expected_hz=sampling_hz,
        model_version=model_version,
    )
    res.metadata.input_source = "manual_time_series" if is_time_series else "manual_single_reading"
    if not is_time_series and len(raw_df) == 1:
        res.warnings.append(
            "Single-reading manual input has zero within-cycle variance (std=0); "
            "temporal/within-cycle dynamics are unavailable."
        )
    return res
