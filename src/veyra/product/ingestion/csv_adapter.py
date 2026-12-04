"""CSV and TSV delimited adapters (Phase 2A)."""

from __future__ import annotations

import csv
import io
from typing import Any

import pandas as pd

from veyra.product.ingestion.base_adapter import (
    BaseFormatAdapter,
    DatasetValidationError,
    RawDatasetPayload,
)


def _sniff_delimiter(sample_text: str, default: str = ",") -> str:
    try:
        dialect = csv.Sniffer().sniff(sample_text[:8192], delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return default


class CsvTsvAdapter(BaseFormatAdapter):
    supported_formats = ("csv", "tsv")

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        encoding = str(kwargs.get("encoding") or "utf-8")
        fmt = str(kwargs.get("detected_format") or ("tsv" if filename.lower().endswith(".tsv") else "csv"))
        try:
            text = raw_bytes.decode(encoding)
        except UnicodeDecodeError as exc:
            raise DatasetValidationError(f"Encoding error decoding '{filename}' as {encoding}: {exc}") from exc

        if not text.strip():
            raise DatasetValidationError(f"File '{filename}' is empty.")

        delim = "\t" if fmt == "tsv" else _sniff_delimiter(text, default=",")
        try:
            df = pd.read_csv(io.StringIO(text), sep=delim)
        except Exception as exc:
            raise DatasetValidationError(f"Failed to parse '{filename}' as {fmt.upper()}: {exc}") from exc

        return RawDatasetPayload(
            filename=filename,
            detected_format=fmt,
            file_size_bytes=len(raw_bytes),
            encoding=encoding,
            delimiter=delim,
            dataframe=df,
        )
