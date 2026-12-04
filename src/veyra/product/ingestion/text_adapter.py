"""TXT, DAT, and text-encoded .32 numeric recording adapter (Phase 2A/2C)."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pandas as pd

from veyra.product.ingestion.base_adapter import (
    BaseFormatAdapter,
    DatasetValidationError,
    RawDatasetPayload,
)


def _detect_text_delimiter(lines: list[str]) -> str | None:
    sample = "\n".join(lines[:10])
    if "\t" in sample:
        return "\t"
    if "," in sample:
        return ","
    if ";" in sample:
        return ";"
    return None  # whitespace


class TextSensorAdapter(BaseFormatAdapter):
    supported_formats = ("txt", "dat", "text", "32_text")

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        encoding = str(kwargs.get("encoding") or "utf-8")
        fmt = str(kwargs.get("detected_format") or "txt")
        try:
            text = raw_bytes.decode(encoding)
        except UnicodeDecodeError as exc:
            raise DatasetValidationError(f"Encoding error decoding '{filename}': {exc}") from exc

        lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
        if not lines:
            raise DatasetValidationError(f"Text file '{filename}' contains no data lines.")

        delim = _detect_text_delimiter(lines)
        first_tokens = re.split(r"[\t,;]+|\s+", lines[0].strip())
        has_header = any(
            not _is_float_token(tok) for tok in first_tokens if tok
        )

        try:
            sep = delim if delim is not None else r"\s+"
            df = pd.read_csv(
                io.StringIO("\n".join(lines)),
                sep=sep,
                header=0 if has_header else None,
            )
        except Exception as exc:
            raise DatasetValidationError(f"Failed to parse text file '{filename}': {exc}") from exc

        if not has_header:
            stem = Path(filename).stem.upper()
            if df.shape[1] == 1:
                df.columns = [stem]
            else:
                df.columns = [f"{stem}_c{i}" if df.shape[1] > 14 else f"col_{i}" for i in range(df.shape[1])]

        notes = []
        if fmt == "32_text":
            notes.append("Decoded .32 file as UTF-8/ASCII delimited text after content inspection.")

        return RawDatasetPayload(
            filename=filename,
            detected_format=fmt,
            file_size_bytes=len(raw_bytes),
            encoding=encoding,
            delimiter=delim or "whitespace",
            dataframe=df,
            notes=notes,
        )


def _is_float_token(tok: str) -> bool:
    try:
        float(tok)
        return True
    except ValueError:
        return False
