"""NumPy (.npy / .npz) dataset adapter with allow_pickle=False security enforcement."""

from __future__ import annotations

import io
from typing import Any

import numpy as np
import pandas as pd

from .base_adapter import BaseFormatAdapter, DatasetValidationError, RawDatasetPayload


class NumpySensorAdapter(BaseFormatAdapter):
    """Parse ``.npy`` and ``.npz`` arrays safely with ``allow_pickle=False``."""

    format_names = ("npy", "npz")

    @staticmethod
    def _array_to_dataframe(arr: np.ndarray, prefix: str = "ch") -> pd.DataFrame:
        arr = np.asarray(arr)
        if arr.dtype == object:
            raise DatasetValidationError("Object arrays in NumPy files are rejected for security.")
        if arr.ndim == 0:
            raise DatasetValidationError("0-D scalar NumPy array cannot represent sensor measurements.")
        if arr.ndim == 1:
            return pd.DataFrame({f"{prefix}_0": arr})
        if arr.ndim == 2:
            cols = [f"{prefix}_{i}" for i in range(arr.shape[1])]
            return pd.DataFrame(arr, columns=cols)
        if arr.ndim == 3:
            # Flatten (n_cycles, n_steps, n_channels) or take summary? Keep tabular (n_cycles*n_steps, n_channels)
            n_cycles, n_steps, n_ch = arr.shape
            reshaped = arr.reshape(n_cycles * n_steps, n_ch)
            cols = [f"{prefix}_{i}" for i in range(n_ch)]
            df = pd.DataFrame(reshaped, columns=cols)
            df.insert(0, "cycle_id", np.repeat(np.arange(n_cycles), n_steps))
            return df
        raise DatasetValidationError(f"Unsupported NumPy array rank {arr.ndim} (expected 1D, 2D, or 3D).")

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        if not raw_bytes:
            raise DatasetValidationError(f"File '{filename}' is empty.")

        fmt = str(kwargs.get("detected_format", "")).lower()
        if not fmt:
            fmt = "npz" if filename.lower().endswith(".npz") else "npy"

        try:
            loaded = np.load(io.BytesIO(raw_bytes), allow_pickle=False)
        except Exception as exc:
            raise DatasetValidationError(
                f"Failed to load NumPy file '{filename}' with allow_pickle=False: {exc}"
            ) from exc

        notes: list[str] = ["Loaded NumPy array with allow_pickle=False."]
        if fmt == "npy":
            df = self._array_to_dataframe(loaded)
        else:
            try:
                keys = list(loaded.files)
                if not keys:
                    raise DatasetValidationError(f"NPZ archive '{filename}' contains no arrays.")
                frames: list[pd.DataFrame] = []
                max_rows = 0
                arrays: dict[str, np.ndarray] = {}
                for k in keys:
                    arr = np.asarray(loaded[k])
                    if arr.dtype == object or arr.ndim == 0:
                        continue
                    arrays[k] = arr
                    max_rows = max(max_rows, arr.shape[0])

                if not arrays:
                    raise DatasetValidationError(f"NPZ archive '{filename}' contains no valid numeric arrays.")

                for k, arr in arrays.items():
                    if arr.ndim == 1 and arr.shape[0] == max_rows:
                        frames.append(pd.DataFrame({k: arr}))
                    elif arr.ndim == 2 and arr.shape[0] == max_rows:
                        cols = [k if arr.shape[1] == 1 else f"{k}_{i}" for i in range(arr.shape[1])]
                        frames.append(pd.DataFrame(arr, columns=cols))
                if not frames:
                    first_k = next(iter(arrays))
                    df = self._array_to_dataframe(arrays[first_k], prefix=first_k)
                    notes.append(f"Selected primary array '{first_k}' from NPZ archive.")
                else:
                    df = pd.concat(frames, axis=1)
                    notes.append(f"Combined {len(frames)} aligned arrays from NPZ archive: {list(arrays.keys())}.")
            finally:
                loaded.close()

        return RawDatasetPayload(
            filename=filename,
            detected_format=fmt,
            file_size_bytes=len(raw_bytes),
            encoding=None,
            delimiter=None,
            dataframe=df,
            is_preprocessed_98f=False,
            notes=notes,
        )
