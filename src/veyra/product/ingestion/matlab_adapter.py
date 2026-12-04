"""MATLAB (.mat) dataset adapter using scipy.io.loadmat."""

from __future__ import annotations

import io
from typing import Any

import numpy as np
import pandas as pd
from scipy.io import loadmat

from .base_adapter import BaseFormatAdapter, DatasetValidationError, RawDatasetPayload


class MatlabSensorAdapter(BaseFormatAdapter):
    """Parse MATLAB ``.mat`` files into tabular sensor DataFrames."""

    format_names = ("mat",)

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        if not raw_bytes:
            raise DatasetValidationError(f"File '{filename}' is empty.")

        try:
            mat = loadmat(io.BytesIO(raw_bytes), squeeze_me=True, struct_as_record=False)
        except Exception as exc:
            raise DatasetValidationError(f"Failed to parse MATLAB .mat file '{filename}': {exc}") from exc

        numeric_vars: dict[str, np.ndarray] = {}
        for key, val in mat.items():
            if key.startswith("__"):
                continue
            arr = np.asarray(val)
            if np.issubdtype(arr.dtype, np.number) and arr.ndim in (1, 2):
                numeric_vars[key] = arr

        if not numeric_vars:
            raise DatasetValidationError(
                f"MATLAB file '{filename}' contains no 1D or 2D numeric sensor arrays."
            )

        max_rows = max(arr.shape[0] for arr in numeric_vars.values())
        frames: list[pd.DataFrame] = []
        used_keys: list[str] = []
        for key, arr in numeric_vars.items():
            if arr.shape[0] != max_rows:
                continue
            used_keys.append(key)
            if arr.ndim == 1:
                frames.append(pd.DataFrame({key: arr}))
            else:
                cols = [key if arr.shape[1] == 1 else f"{key}_{i}" for i in range(arr.shape[1])]
                frames.append(pd.DataFrame(arr, columns=cols))

        if not frames:
            first_k = next(iter(numeric_vars))
            arr = numeric_vars[first_k]
            cols = [first_k] if arr.ndim == 1 else [f"{first_k}_{i}" for i in range(arr.shape[1])]
            df = pd.DataFrame(arr, columns=cols)
            used_keys = [first_k]
        else:
            df = pd.concat(frames, axis=1)

        return RawDatasetPayload(
            filename=filename,
            detected_format="mat",
            file_size_bytes=len(raw_bytes),
            encoding=None,
            delimiter=None,
            dataframe=df,
            is_preprocessed_98f=False,
            notes=[f"Loaded MATLAB .mat variables: {used_keys}."],
        )
