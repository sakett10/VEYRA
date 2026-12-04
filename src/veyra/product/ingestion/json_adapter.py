"""JSON, JSONL, and XXE-safe XML adapters (Phase 2A)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from typing import Any

import pandas as pd

from veyra.product.ingestion.base_adapter import (
    BaseFormatAdapter,
    DatasetValidationError,
    RawDatasetPayload,
)


class JsonXmlAdapter(BaseFormatAdapter):
    supported_formats = ("json", "jsonl", "xml")

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        encoding = str(kwargs.get("encoding") or "utf-8")
        fmt = str(kwargs.get("detected_format") or "json")
        try:
            text = raw_bytes.decode(encoding)
        except UnicodeDecodeError as exc:
            raise DatasetValidationError(f"Encoding error decoding '{filename}': {exc}") from exc

        if fmt == "jsonl":
            records = []
            for idx, line in enumerate(text.splitlines()):
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise DatasetValidationError(
                        f"Malformed JSONL at line {idx + 1} in '{filename}': {exc}"
                    ) from exc
                if not isinstance(obj, dict):
                    raise DatasetValidationError(f"JSONL line {idx + 1} must be a JSON object.")
                records.append(obj)
            df = pd.DataFrame(records)
        elif fmt == "json":
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise DatasetValidationError(f"Malformed JSON in '{filename}': {exc}") from exc
            if isinstance(obj, dict) and "records" in obj and isinstance(obj["records"], list):
                df = pd.DataFrame(obj["records"])
            elif isinstance(obj, dict) and "data" in obj and isinstance(obj["data"], list):
                df = pd.DataFrame(obj["data"])
            elif isinstance(obj, (list, dict)):
                df = pd.DataFrame(obj)
            else:
                raise DatasetValidationError(f"Unsupported JSON root type in '{filename}'.")
        else:
            # XML with strict DTD / ENTITY rejection (XXE prevention)
            upper_head = text[:4096].upper()
            if "<!DOCTYPE" in upper_head or "<!ENTITY" in upper_head:
                raise DatasetValidationError(
                    f"Rejected XML '{filename}': DTD / ENTITY declarations are prohibited for security."
                )
            try:
                root = ET.fromstring(text)
            except ET.ParseError as exc:
                raise DatasetValidationError(f"Malformed XML in '{filename}': {exc}") from exc
            rows = []
            for child in list(root):
                row: dict[str, Any] = {}
                for sub in list(child):
                    row[sub.tag] = sub.text
                if not row and child.attrib:
                    row.update(child.attrib)
                if row:
                    rows.append(row)
            if not rows:
                raise DatasetValidationError(f"No tabular records found in XML '{filename}'.")
            df = pd.DataFrame(rows)

        return RawDatasetPayload(
            filename=filename,
            detected_format=fmt,
            file_size_bytes=len(raw_bytes),
            encoding=encoding,
            delimiter=None,
            dataframe=df,
        )
