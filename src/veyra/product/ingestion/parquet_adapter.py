"""Parquet and Feather/Arrow IPC dataset adapter."""

from __future__ import annotations

import importlib.util
import io
from typing import Any

import pandas as pd

from .base_adapter import (
    BaseFormatAdapter,
    DatasetValidationError,
    RawDatasetPayload,
    UnsupportedFormatError,
)


class ParquetFeatherAdapter(BaseFormatAdapter):
    """Parse ``.parquet`` and ``.feather`` files using pyarrow."""

    format_names = ("parquet", "feather")

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        if not raw_bytes:
            raise DatasetValidationError(f"File '{filename}' is empty.")

        if importlib.util.find_spec("pyarrow") is None:
            raise UnsupportedFormatError(
                "Cannot parse columnar Parquet/Feather file because 'pyarrow' is not installed."
            )

        fmt = str(kwargs.get("detected_format", "")).lower()
        if not fmt:
            fmt = "feather" if filename.lower().endswith(".feather") else "parquet"

        try:
            buf = io.BytesIO(raw_bytes)
            df = pd.read_feather(buf) if fmt == "feather" else pd.read_parquet(buf, engine="pyarrow")
        except Exception as exc:
            raise DatasetValidationError(f"Failed to parse {fmt.upper()} file '{filename}': {exc}") from exc

        if df.empty:
            raise DatasetValidationError(f"{fmt.upper()} file '{filename}' contains no rows.")

        df.columns = [str(c).strip() for c in df.columns]
        return RawDatasetPayload(
            filename=filename,
            detected_format=fmt,
            file_size_bytes=len(raw_bytes),
            encoding=None,
            delimiter=None,
            dataframe=df,
            is_preprocessed_98f=False,
            notes=[f"Loaded {fmt} dataset ({df.shape[0]} rows x {df.shape[1]} columns)."],
        )
