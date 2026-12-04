"""HDF5 (.h5 / .hdf5) dataset adapter with explicit optional-dependency checking."""

from __future__ import annotations

import importlib.util
import io
from typing import Any

import numpy as np
import pandas as pd

from .base_adapter import (
    BaseFormatAdapter,
    DatasetValidationError,
    RawDatasetPayload,
    UnsupportedFormatError,
)


class Hdf5SensorAdapter(BaseFormatAdapter):
    """Parse ``.h5`` / ``.hdf5`` datasets when ``h5py`` is installed."""

    format_names = ("hdf5",)

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        if not raw_bytes:
            raise DatasetValidationError(f"File '{filename}' is empty.")

        if importlib.util.find_spec("h5py") is None:
            raise UnsupportedFormatError(
                "Cannot parse HDF5 file because optional dependency 'h5py' is not installed. "
                "Install 'h5py' or convert the dataset to Parquet, CSV, or NPZ."
            )

        import h5py

        try:
            with h5py.File(io.BytesIO(raw_bytes), "r") as hf:
                datasets: dict[str, np.ndarray] = {}

                def _visitor(name: str, obj: Any) -> None:
                    if isinstance(obj, h5py.Dataset) and obj.ndim in (1, 2):
                        arr = np.asarray(obj[()])
                        if np.issubdtype(arr.dtype, np.number):
                            datasets[name.replace("/", "_")] = arr

                hf.visititems(_visitor)
        except Exception as exc:
            raise DatasetValidationError(f"Failed to parse HDF5 file '{filename}': {exc}") from exc

        if not datasets:
            raise DatasetValidationError(f"HDF5 file '{filename}' contains no 1D/2D numeric datasets.")

        max_rows = max(a.shape[0] for a in datasets.values())
        frames: list[pd.DataFrame] = []
        for name, arr in datasets.items():
            if arr.shape[0] != max_rows:
                continue
            if arr.ndim == 1:
                frames.append(pd.DataFrame({name: arr}))
            else:
                cols = [name if arr.shape[1] == 1 else f"{name}_{i}" for i in range(arr.shape[1])]
                frames.append(pd.DataFrame(arr, columns=cols))

        if not frames:
            first_name, arr = next(iter(datasets.items()))
            cols = [first_name] if arr.ndim == 1 else [f"{first_name}_{i}" for i in range(arr.shape[1])]
            df = pd.DataFrame(arr, columns=cols)
        else:
            df = pd.concat(frames, axis=1)

        return RawDatasetPayload(
            filename=filename,
            detected_format="hdf5",
            file_size_bytes=len(raw_bytes),
            encoding=None,
            delimiter=None,
            dataframe=df,
            is_preprocessed_98f=False,
            notes=[f"Loaded HDF5 datasets: {list(datasets.keys())}."],
        )
