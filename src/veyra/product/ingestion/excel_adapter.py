"""Excel (.xls / .xlsx) dataset adapter with explicit optional-dependency checking."""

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


class ExcelSensorAdapter(BaseFormatAdapter):
    """Parse ``.xlsx`` and ``.xls`` spreadsheets using openpyxl / xlrd when installed."""

    format_names = ("xlsx", "xls")

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        *,
        sheet_name: str | int = 0,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        if not raw_bytes:
            raise DatasetValidationError(f"File '{filename}' is empty.")

        fmt = str(kwargs.get("detected_format", "")).lower()
        if not fmt:
            fmt = "xlsx" if filename.lower().endswith(".xlsx") else "xls"

        if fmt == "xlsx":
            if importlib.util.find_spec("openpyxl") is None:
                raise UnsupportedFormatError(
                    "Cannot parse '.xlsx' spreadsheet because optional dependency 'openpyxl' is not installed. "
                    "Install 'openpyxl' or convert the file to CSV, Parquet, or TSV."
                )
            engine = "openpyxl"
        else:
            if importlib.util.find_spec("xlrd") is None:
                raise UnsupportedFormatError(
                    "Cannot parse '.xls' spreadsheet because optional dependency 'xlrd' is not installed. "
                    "Install 'xlrd' or convert the file to CSV, Parquet, or TSV."
                )
            engine = "xlrd"

        try:
            df = pd.read_excel(io.BytesIO(raw_bytes), sheet_name=sheet_name, engine=engine)
        except Exception as exc:
            raise DatasetValidationError(f"Failed to parse Excel file '{filename}': {exc}") from exc

        if not isinstance(df, pd.DataFrame) or df.empty:
            raise DatasetValidationError(f"Excel file '{filename}' contains no rows.")

        df.columns = [str(c).strip() for c in df.columns]
        return RawDatasetPayload(
            filename=filename,
            detected_format=fmt,
            file_size_bytes=len(raw_bytes),
            encoding=None,
            delimiter=None,
            dataframe=df,
            is_preprocessed_98f=False,
            notes=[f"Loaded Excel ({fmt}) sheet={sheet_name!r} with engine={engine}."],
        )
