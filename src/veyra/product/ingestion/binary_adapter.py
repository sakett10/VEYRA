"""Explicitly specified binary and .32 binary sensor adapter."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .base_adapter import (
    BaseFormatAdapter,
    BinaryFormatSpec,
    DatasetValidationError,
    RawDatasetPayload,
)


class BinarySensorAdapter(BaseFormatAdapter):
    """Parse binary ``.32`` or raw binary files ONLY when an explicit ``BinaryFormatSpec`` is supplied."""

    format_names = ("32_binary", "unknown_binary")

    def parse(
        self,
        raw_bytes: bytes,
        filename: str,
        *,
        binary_spec: BinaryFormatSpec | None = None,
        **kwargs: Any,
    ) -> RawDatasetPayload:
        if not raw_bytes:
            raise DatasetValidationError(f"File '{filename}' is empty.")

        fmt = str(kwargs.get("detected_format", "32_binary"))
        if binary_spec is None:
            raise DatasetValidationError(
                f"Binary file '{filename}' ({fmt}) cannot be interpreted safely without an explicit "
                "BinaryFormatSpec (n_channels and dtype, e.g. '<f4' float32). "
                "No silent float32/int32 guessing is permitted."
            )

        if binary_spec.n_channels <= 0:
            raise DatasetValidationError("BinaryFormatSpec.n_channels must be positive.")

        try:
            dt = np.dtype(binary_spec.dtype)
        except Exception as exc:
            raise DatasetValidationError(f"Invalid BinaryFormatSpec dtype '{binary_spec.dtype}': {exc}") from exc

        item_size = dt.itemsize
        row_bytes = item_size * binary_spec.n_channels
        if len(raw_bytes) < row_bytes or len(raw_bytes) % row_bytes != 0:
            raise DatasetValidationError(
                f"Binary file '{filename}' size ({len(raw_bytes)} bytes) is not an exact multiple of "
                f"frame size ({binary_spec.n_channels} channels x {item_size} bytes = {row_bytes} bytes)."
            )

        arr = np.frombuffer(raw_bytes, dtype=dt).reshape(-1, binary_spec.n_channels)
        if binary_spec.channel_names is not None:
            if len(binary_spec.channel_names) != binary_spec.n_channels:
                raise DatasetValidationError(
                    f"BinaryFormatSpec.channel_names length ({len(binary_spec.channel_names)}) "
                    f"does not match n_channels ({binary_spec.n_channels})."
                )
            cols = list(binary_spec.channel_names)
        else:
            cols = [f"ch_{i}" for i in range(binary_spec.n_channels)]

        df = pd.DataFrame(arr, columns=cols)
        return RawDatasetPayload(
            filename=filename,
            detected_format=fmt,
            file_size_bytes=len(raw_bytes),
            encoding=None,
            delimiter=None,
            dataframe=df,
            is_preprocessed_98f=False,
            notes=[
                f"Decoded binary file using explicit BinaryFormatSpec(n_channels={binary_spec.n_channels}, dtype={binary_spec.dtype!r})."
            ],
        )
