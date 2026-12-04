"""Dataset ingestion, integrity verification, and cycle-level feature extraction."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from veyra.data.constants import (
    CHANNEL_LENGTHS,
    EXCLUDED_VIRTUAL_CHANNELS,
    EXPECTED_CYCLES,
    PHYSICAL_CHANNELS,
    PROFILE_COLUMNS,
    PROFILE_VALID_VALUES,
    RAW_ARCHIVE_SHA256,
    RAW_PROFILE_SHA256,
)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_raw_integrity(raw_dir: Path) -> dict[str, str]:
    """Verify raw archive and profile.txt checksums without modifying raw data."""
    archive_path = raw_dir / "archive" / "condition+monitoring+of+hydraulic+systems.zip"
    extracted_dir = raw_dir / "extracted"
    profile_path = extracted_dir / "profile.txt"

    if not archive_path.is_file():
        raise FileNotFoundError(f"Missing raw archive: {archive_path}")
    if not profile_path.is_file():
        raise FileNotFoundError(f"Missing raw profile.txt: {profile_path}")

    archive_sha = sha256_file(archive_path)
    if archive_sha != RAW_ARCHIVE_SHA256:
        raise ValueError(
            f"Raw archive SHA-256 mismatch: expected {RAW_ARCHIVE_SHA256}, got {archive_sha}"
        )

    profile_sha = sha256_file(profile_path)
    if profile_sha != RAW_PROFILE_SHA256:
        raise ValueError(
            f"Raw profile.txt SHA-256 mismatch: expected {RAW_PROFILE_SHA256}, got {profile_sha}"
        )

    for ch in PHYSICAL_CHANNELS:
        ch_path = extracted_dir / f"{ch}.txt"
        if not ch_path.is_file():
            raise FileNotFoundError(f"Missing physical sensor file: {ch_path}")

    return {"archive_sha256": archive_sha, "profile_sha256": profile_sha}


def load_profile(raw_dir: Path) -> pd.DataFrame:
    """Load and validate native equipment-condition labels and stable flag from profile.txt."""
    profile_path = raw_dir / "extracted" / "profile.txt"
    arr = np.loadtxt(profile_path, delimiter="\t", dtype=np.int64)
    if arr.shape != (EXPECTED_CYCLES, len(PROFILE_COLUMNS)):
        raise ValueError(
            f"Expected profile.txt shape {(EXPECTED_CYCLES, len(PROFILE_COLUMNS))}, got {arr.shape}"
        )

    df = pd.DataFrame(arr, columns=list(PROFILE_COLUMNS))
    df.insert(0, "cycle_index", np.arange(EXPECTED_CYCLES, dtype=np.int64))

    for col in PROFILE_COLUMNS:
        observed = set(df[col].unique().tolist())
        allowed = PROFILE_VALID_VALUES[col]
        if not observed.issubset(allowed):
            raise ValueError(f"Invalid values in profile column {col!r}: {observed - allowed}")

    return df


def load_physical_channels(
    raw_dir: Path,
    channels: tuple[str, ...] | list[str] | None = None,
) -> dict[str, np.ndarray]:
    """Load and validate physical sensor matrices from extracted raw files.

    Virtual channels (CE, CP, SE) are explicitly rejected per DECISIONS.md D012.
    """
    selected = tuple(PHYSICAL_CHANNELS if channels is None else channels)
    forbidden = set(selected).intersection(EXCLUDED_VIRTUAL_CHANNELS)
    if forbidden:
        raise ValueError(
            f"Virtual channels {sorted(forbidden)} are excluded from the primary benchmark (D012)."
        )
    unknown = set(selected) - set(PHYSICAL_CHANNELS)
    if unknown:
        raise ValueError(f"Unknown channel(s): {sorted(unknown)}")

    extracted_dir = raw_dir / "extracted"
    data: dict[str, np.ndarray] = {}
    for ch in selected:
        path = extracted_dir / f"{ch}.txt"
        arr = np.loadtxt(path, delimiter="\t", dtype=np.float64)
        expected_shape = (EXPECTED_CYCLES, CHANNEL_LENGTHS[ch])
        if arr.shape != expected_shape:
            raise ValueError(f"{ch}: expected shape {expected_shape}, got {arr.shape}")
        if not np.isfinite(arr).all():
            raise ValueError(f"{ch}: contains NaN or Inf values")
        data[ch] = arr
    return data


CYCLE_FEATURE_SUFFIXES: tuple[str, ...] = (
    "mean",
    "std",
    "min",
    "max",
    "diff1_std",
    "half_delta",
    "iqr",
)


def compute_cycle_features_for_channel(arr: np.ndarray, channel: str) -> pd.DataFrame:
    """Compute cycle-level summary features for one sensor matrix (n_cycles, n_samples).

    Designed for both clean and NaN-masked (missing_interval / missing_random) inputs.
    """
    arr_f = np.asarray(arr, dtype=np.float64)
    if arr_f.ndim != 2:
        raise ValueError(f"Expected 2D array (n_cycles, n_samples), got shape {arr_f.shape}.")
    n_cycles, n_samples = arr_f.shape
    if n_samples < 1:
        raise ValueError("Waveform matrix must have at least 1 sample per cycle.")
    if np.isinf(arr_f).any():
        raise ValueError(f"Channel {channel!r} contains +/-inf values.")
    mid = n_samples // 2

    with np.errstate(all="ignore"):
        mean = np.nanmean(arr_f, axis=1)
        std = np.nanstd(arr_f, axis=1)
        vmin = np.nanmin(arr_f, axis=1)
        vmax = np.nanmax(arr_f, axis=1)
        if n_samples == 1:
            diff1_std = np.where(np.isfinite(arr_f[:, 0]), 0.0, np.nan)
            half_delta = np.where(np.isfinite(arr_f[:, 0]), 0.0, np.nan)
        else:
            diffs = np.diff(arr_f, axis=1)
            diff1_std = np.nanstd(diffs, axis=1)
            first_half = np.nanmean(arr_f[:, :mid], axis=1)
            second_half = np.nanmean(arr_f[:, mid:], axis=1)
            half_delta = second_half - first_half
        q75 = np.nanpercentile(arr_f, 75, axis=1)
        q25 = np.nanpercentile(arr_f, 25, axis=1)
        iqr = q75 - q25

    cols = {
        f"{channel}_mean": mean,
        f"{channel}_std": std,
        f"{channel}_min": vmin,
        f"{channel}_max": vmax,
        f"{channel}_diff1_std": diff1_std,
        f"{channel}_half_delta": half_delta,
        f"{channel}_iqr": iqr,
    }
    return pd.DataFrame(cols, index=np.arange(n_cycles))


def compute_cycle_features(
    channel_data: dict[str, np.ndarray],
    channels: tuple[str, ...] | None = None,
) -> pd.DataFrame:
    """Compute cycle-level summary features across all provided physical channels."""
    ordered = PHYSICAL_CHANNELS if channels is None else channels
    frames = [compute_cycle_features_for_channel(channel_data[ch], ch) for ch in ordered]
    return pd.concat(frames, axis=1)
