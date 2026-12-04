"""Deterministic sample-level missingness feature extractor for 1D sensor waveforms."""

from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike

MISSINGNESS_FEATURE_NAMES: tuple[str, ...] = (
    "missing_fraction",
    "longest_missing_run_fraction",
    "first_half_missing_fraction",
    "second_half_missing_fraction",
)


def _longest_true_run(mask: np.ndarray) -> int:
    """Return the length of the longest contiguous True run in a 1D boolean array."""
    if not np.any(mask):
        return 0
    if np.all(mask):
        return int(mask.size)

    padded = np.empty(mask.size + 2, dtype=np.int8)
    padded[0] = 0
    padded[1:-1] = mask
    padded[-1] = 0
    diffs = np.diff(padded)
    starts = np.flatnonzero(diffs == 1)
    ends = np.flatnonzero(diffs == -1)
    return int(np.max(ends - starts))


def extract_missingness_features(waveform: ArrayLike) -> dict[str, float]:
    """Compute four sample-level missingness features from a 1D sensor waveform.

    Half-window boundary convention:
    - For waveform length ``n >= 2``, ``mid = n // 2``; the first half is
      ``waveform[:mid]`` (``mid`` samples) and the second half is
      ``waveform[mid:]`` (``n - mid`` samples).
    - For a single-sample waveform (``n == 1``), both halves evaluate over the
      single available sample so both half fractions equal ``missing_fraction``.

    Args:
        waveform: One-dimensional numeric array-like sensor waveform. ``NaN``
            values are treated as missing.

    Returns:
        Dictionary with keys ``missing_fraction``, ``longest_missing_run_fraction``,
        ``first_half_missing_fraction``, and ``second_half_missing_fraction``.

    Raises:
        ValueError: If ``waveform`` is not 1D, is empty, is non-numeric/boolean,
            or contains positive/negative infinite values.
    """
    arr = np.asarray(waveform)
    if arr.ndim != 1:
        raise ValueError(f"Expected a 1D waveform, got {arr.ndim}D array with shape {arr.shape}.")
    if arr.size == 0:
        raise ValueError("Waveform must not be empty.")
    is_real_numeric = np.issubdtype(arr.dtype, np.integer) or np.issubdtype(
        arr.dtype, np.floating
    )
    if not is_real_numeric:
        raise ValueError(f"Expected a real numeric 1D waveform, got dtype {arr.dtype}.")

    arr_f = arr.astype(np.float64, copy=False)
    if np.isinf(arr_f).any():
        raise ValueError("Waveform must not contain infinite (+/-inf) values.")

    n = int(arr_f.size)
    is_missing = np.isnan(arr_f)

    missing_fraction = float(np.sum(is_missing) / n)
    longest_missing_run_fraction = float(_longest_true_run(is_missing) / n)

    if n == 1:
        first_half_missing_fraction = missing_fraction
        second_half_missing_fraction = missing_fraction
    else:
        mid = n // 2
        first_half_missing_fraction = float(np.sum(is_missing[:mid]) / mid)
        second_half_missing_fraction = float(np.sum(is_missing[mid:]) / (n - mid))

    return {
        "missing_fraction": missing_fraction,
        "longest_missing_run_fraction": longest_missing_run_fraction,
        "first_half_missing_fraction": first_half_missing_fraction,
        "second_half_missing_fraction": second_half_missing_fraction,
    }
