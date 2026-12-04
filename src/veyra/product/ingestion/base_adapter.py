"""Base classes, payload schema, and exceptions for universal dataset ingestion."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import pandas as pd


class UnsupportedFormatError(ValueError):
    """Raised when a file format is unsupported or requires a missing optional dependency."""


class DatasetValidationError(ValueError):
    """Raised when a dataset fails security, structural, or numeric validation."""


@dataclass
class BinaryFormatSpec:
    """Explicit specification required to decode unheadered raw binary sensor files (e.g., .32)."""

    n_channels: int
    dtype: str = "<f4"  # little-endian float32
    channel_names: list[str] | None = None


@dataclass
class RawDatasetPayload:
    """Normalized intermediate representation returned by every format adapter."""

    filename: str
    detected_format: str
    file_size_bytes: int
    encoding: str | None
    delimiter: str | None
    dataframe: pd.DataFrame
    is_preprocessed_98f: bool = False
    sampling_hz: float | None = None
    notes: list[str] = field(default_factory=list)
    excluded_virtual_channels: list[str] = field(default_factory=list)
    extra_metadata: dict[str, Any] = field(default_factory=dict)


class BaseFormatAdapter(ABC):
    """Abstract interface for format-specific dataset adapters."""

    supported_formats: tuple[str, ...] = ()

    @abstractmethod
    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        """Parse raw bytes into a RawDatasetPayload or raise an explicit error."""
