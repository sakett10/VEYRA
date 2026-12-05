"""Schema inference, timestamp validation, and sampling-frequency verification."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class SchemaValidationSummary:
    n_rows: int
    n_cols: int
    timestamp_col: str | None
    estimated_hz: float | None
    n_duplicate_timestamps: int
    n_non_finite_values: int
    is_time_series: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def validate_timestamps_and_frequency(
    df: pd.DataFrame,
    timestamp_col: str | None,
    expected_hz: float | None = None,
) -> tuple[float | None, int, list[str], list[str]]:
    """Validate timestamps, detect duplicates, and estimate sampling rate in Hz."""
    warnings: list[str] = []
    errors: list[str] = []
    if not timestamp_col or timestamp_col not in df.columns:
        if expected_hz is not None and expected_hz > 0:
            return float(expected_hz), 0, warnings, errors
        return None, 0, warnings, errors

    raw_ts = df[timestamp_col]
    n_dup = int(raw_ts.duplicated().sum())
    if n_dup > 0:
        warnings.append(f"Detected {n_dup} duplicate timestamp(s) in column '{timestamp_col}'.")

    # Try numeric seconds first, then datetime parsing
    numeric_ts = pd.to_numeric(raw_ts, errors="coerce")
    if numeric_ts.notna().all():
        t_sec = numeric_ts.to_numpy(dtype=np.float64)
    else:
        dt_ts = pd.to_datetime(raw_ts, errors="coerce", utc=True)
        if dt_ts.isna().any():
            n_bad = int(dt_ts.isna().sum())
            errors.append(
                f"Timestamp column '{timestamp_col}' contains {n_bad} unparseable/invalid timestamp(s)."
            )
            return None, n_dup, warnings, errors
        t_sec = (dt_ts - dt_ts.iloc[0]).dt.total_seconds().to_numpy(dtype=np.float64)

    if len(t_sec) > 1 and np.any(np.diff(t_sec) < 0):
        warnings.append(f"Timestamps in '{timestamp_col}' are not monotonically increasing.")

    diffs = np.diff(t_sec)
    pos_diffs = diffs[diffs > 0]
    estimated_hz: float | None = None
    if len(pos_diffs) > 0:
        med_dt = float(np.median(pos_diffs))
        if med_dt > 0:
            estimated_hz = 1.0 / med_dt

    if expected_hz is not None and expected_hz > 0 and estimated_hz is not None:
        rel_err = abs(estimated_hz - expected_hz) / expected_hz
        if rel_err > 0.15:
            warnings.append(
                f"Sampling frequency mismatch: declared {expected_hz:.2f} Hz, "
                f"estimated {estimated_hz:.2f} Hz from '{timestamp_col}' ({rel_err:.0%} difference)."
            )

    return estimated_hz, n_dup, warnings, errors


def count_non_finite(df: pd.DataFrame, sensor_cols: list[str]) -> int:
    """Count NaN / +/-inf values across mapped numeric sensor columns."""
    total = 0
    for col in sensor_cols:
        if col not in df.columns:
            continue
        vals = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=np.float64)
        total += int(np.sum(~np.isfinite(vals)))
    return total
