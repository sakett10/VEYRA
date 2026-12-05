"""Native UCI Hydraulic Systems raw sensor file adapter."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CHANNEL_LENGTHS, CYCLE_FEATURE_SUFFIXES, EXCLUDED_VIRTUAL_CHANNELS
from veyra.experimental.missingness_features import (
    MISSINGNESS_FEATURE_NAMES,
    extract_missingness_features,
)

from .base_adapter import BaseFormatAdapter, DatasetValidationError, RawDatasetPayload
from .profiling import profile_raw_channel_matrix

UCI_CHANNEL_RATES_HZ: dict[str, float] = {
    "PS1": 100.0,
    "PS2": 100.0,
    "PS3": 100.0,
    "PS4": 100.0,
    "PS5": 100.0,
    "PS6": 100.0,
    "EPS1": 100.0,
    "FS1": 10.0,
    "FS2": 10.0,
    "TS1": 1.0,
    "TS2": 1.0,
    "TS3": 1.0,
    "TS4": 1.0,
    "VS1": 1.0,
}

UCI_KNOWN_STEMS = set(PHYSICAL_CHANNELS) | set(EXCLUDED_VIRTUAL_CHANNELS) | {"profile"}


def is_uci_channel_filename(filename: str) -> str | None:
    """Return canonical UCI channel name if ``filename`` is a UCI ``<CHANNEL>.txt`` file."""
    p = Path(filename)
    if p.suffix.lower() not in (".txt", ".dat", ".tsv"):
        return None
    stem_upper = p.stem.upper()
    if stem_upper in set(PHYSICAL_CHANNELS) | set(EXCLUDED_VIRTUAL_CHANNELS):
        return stem_upper
    if p.stem.lower() == "profile":
        return "profile"
    return None


def summarize_uci_matrix_to_features(
    channel: str,
    matrix: np.ndarray,
    *,
    include_missingness: bool = False,
) -> pd.DataFrame:
    """Compute the 7 VEYRA cycle summary features (and optionally 4 missingness features) per cycle.

    Vectorized to match ``veyra.data.ingestion.compute_cycle_features_for_channel`` exactly
    (preserving NaN positions for diff1_std and half_delta; masking +/-Inf to NaN for stats
    while raw non-finite counts are tracked separately in ``ChannelProfile``).
    """
    arr = np.asarray(matrix, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    n_cycles, n_steps = arr.shape
    if n_steps < 1:
        cols_empty = [f"{channel}_{suf}" for suf in CYCLE_FEATURE_SUFFIXES]
        if include_missingness:
            cols_empty.extend(f"{channel}_{m}" for m in MISSINGNESS_FEATURE_NAMES)
        return pd.DataFrame(columns=cols_empty)

    mid = n_steps // 2
    all_finite = bool(np.isfinite(arr).all())

    if all_finite:
        # C-level vectorized fast path: avoids Python-loop per-row NaN filtering in np.nanpercentile
        # while producing IEEE-754 identical outputs on all finite matrices.
        mean = np.mean(arr, axis=1)
        std = np.std(arr, axis=1)
        vmin = np.min(arr, axis=1)
        vmax = np.max(arr, axis=1)
        if n_steps == 1:
            diff1_std = np.zeros(n_cycles, dtype=np.float64)
            half_delta = np.zeros(n_cycles, dtype=np.float64)
        else:
            diffs = np.diff(arr, axis=1)
            diff1_std = np.std(diffs, axis=1)
            first_half = np.mean(arr[:, :mid], axis=1)
            second_half = np.mean(arr[:, mid:], axis=1)
            half_delta = second_half - first_half
        q25, q75 = np.percentile(arr, [25, 75], axis=1)
        iqr = q75 - q25
    else:
        arr_clean = np.where(np.isfinite(arr), arr, np.nan)
        with np.errstate(all="ignore"):
            mean = np.nanmean(arr_clean, axis=1)
            std = np.nanstd(arr_clean, axis=1)
            vmin = np.nanmin(arr_clean, axis=1)
            vmax = np.nanmax(arr_clean, axis=1)
            if n_steps == 1:
                diff1_std = np.where(np.isfinite(arr_clean[:, 0]), 0.0, np.nan)
                half_delta = np.where(np.isfinite(arr_clean[:, 0]), 0.0, np.nan)
            else:
                diffs = np.diff(arr_clean, axis=1)
                diff1_std = np.nanstd(diffs, axis=1)
                first_half = np.nanmean(arr_clean[:, :mid], axis=1)
                second_half = np.nanmean(arr_clean[:, mid:], axis=1)
                half_delta = second_half - first_half
            q25, q75 = np.nanpercentile(arr_clean, [25, 75], axis=1)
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
    if include_missingness:
        if all_finite:
            for m_name in MISSINGNESS_FEATURE_NAMES:
                cols[f"{channel}_{m_name}"] = np.zeros(n_cycles, dtype=np.float64)
        else:
            miss_arrays = {
                m_name: np.zeros(n_cycles, dtype=np.float64) for m_name in MISSINGNESS_FEATURE_NAMES
            }
            for i in range(n_cycles):
                if not np.all(np.isfinite(arr_clean[i])):
                    m_feats = extract_missingness_features(arr_clean[i])
                    for m_name, m_val in m_feats.items():
                        miss_arrays[m_name][i] = m_val
            for m_name in MISSINGNESS_FEATURE_NAMES:
                cols[f"{channel}_{m_name}"] = miss_arrays[m_name]
    return pd.DataFrame(cols, index=np.arange(n_cycles))


class UciHydraulicAdapter(BaseFormatAdapter):
    """Parse native UCI Hydraulic Systems tab-delimited ``<CHANNEL>.txt`` files."""

    format_names = ("uci_txt",)

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        if not raw_bytes:
            raise DatasetValidationError(f"UCI file '{filename}' is empty.")

        channel = is_uci_channel_filename(filename)
        if channel is None:
            raise DatasetValidationError(f"File '{filename}' is not a recognized UCI Hydraulic channel file.")

        if channel in EXCLUDED_VIRTUAL_CHANNELS or channel == "profile":
            text_ex = raw_bytes.decode("utf-8", errors="ignore")
            lines_ex = [ln for ln in text_ex.splitlines() if ln.strip()]
            raw_rows = len(lines_ex)
            raw_cols = len(lines_ex[0].split("\t")) if lines_ex else 0
            return RawDatasetPayload(
                filename=filename,
                detected_format="uci_txt",
                file_size_bytes=len(raw_bytes),
                encoding="utf-8",
                delimiter="\t",
                dataframe=pd.DataFrame(),
                is_preprocessed_98f=False,
                excluded_virtual_channels=[channel],
                notes=[
                    f"Excluded non-physical UCI file '{filename}' ({channel}) "
                    "to prevent virtual-channel leakage."
                ],
                extra_metadata={
                    "uci_channel": channel,
                    "excluded": True,
                    "raw_rows": raw_rows,
                    "raw_columns": raw_cols,
                },
            )

        try:
            text = raw_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            text = raw_bytes.decode("latin-1")

        try:
            mat = np.loadtxt(io.StringIO(text), delimiter="\t")
        except Exception:
            try:
                mat = np.loadtxt(io.StringIO(text))
            except Exception as exc:
                raise DatasetValidationError(f"Failed to parse UCI channel file '{filename}': {exc}") from exc

        if mat.ndim == 1:
            mat = mat.reshape(1, -1)

        expected_len = CHANNEL_LENGTHS.get(channel)
        notes = [f"Loaded UCI physical channel {channel} ({mat.shape[0]} cycle(s) x {mat.shape[1]} samples/cycle)."]
        if expected_len is not None and mat.shape[1] != expected_len:
            notes.append(
                f"Channel {channel} has {mat.shape[1]} samples/cycle (standard UCI length is {expected_len})."
            )

        hz = UCI_CHANNEL_RATES_HZ.get(channel)
        profile = profile_raw_channel_matrix(
            channel,
            mat,
            filename=filename,
            sampling_hz=hz,
            expected_samples_per_cycle=expected_len,
        )
        feat_df = summarize_uci_matrix_to_features(channel, mat, include_missingness=True)
        n_cyc, n_smp = int(mat.shape[0]), int(mat.shape[1])
        del mat
        return RawDatasetPayload(
            filename=filename,
            detected_format="uci_txt",
            file_size_bytes=len(raw_bytes),
            encoding="utf-8",
            delimiter="\t",
            dataframe=feat_df,
            is_preprocessed_98f=False,
            sampling_hz=hz,
            notes=notes,
            extra_metadata={
                "uci_channel": channel,
                "n_cycles": n_cyc,
                "samples_per_cycle": n_smp,
                "channel_profile": profile,
            },
        )
