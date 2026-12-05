"""Central adapter registry and unified multi-format ingestion orchestrator."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from veyra.product.eligibility import assess_coverage_eligibility
from veyra.product.real_data import (
    CHANNEL_UNITS,
    AnalysisMetadata,
    _summarize_series_to_cycle_row,
)

from .archive_adapter import extract_archive_entries
from .base_adapter import (
    BaseFormatAdapter,
    BinaryFormatSpec,
    DatasetValidationError,
    RawDatasetPayload,
    UnsupportedFormatError,
)
from .binary_adapter import BinarySensorAdapter
from .csv_adapter import CsvTsvAdapter
from .excel_adapter import ExcelSensorAdapter
from .format_detection import detect_format
from .hdf5_adapter import Hdf5SensorAdapter
from .json_adapter import JsonXmlAdapter
from .matlab_adapter import MatlabSensorAdapter
from .numpy_adapter import NumpySensorAdapter
from .parquet_adapter import ParquetFeatherAdapter
from .profiling import (
    ChannelProfile,
    ScanStatus,
    build_dataset_scan_report,
    profile_tabular_channel,
)
from .schema_detection import count_non_finite, validate_timestamps_and_frequency
from .sensor_mapping import (
    EXPECTED_154_FEATURE_COLS,
    auto_detect_sensor_mapping,
    detect_timestamp_column,
    find_duplicate_sensor_mappings,
    is_preprocessed_98_feature_df,
    is_preprocessed_154_feature_df,
)
from .text_adapter import TextSensorAdapter
from .uci_adapter import UciHydraulicAdapter, is_uci_channel_filename
from .validation import (
    MAX_FILE_SIZE_BYTES,
    MissingDataPolicy,
    UniversalIngestionResult,
    apply_missing_data_policy,
)

ARCHIVE_FORMATS = {"zip", "tar", "tar.gz", "gz"}


def _build_registry() -> dict[str, BaseFormatAdapter]:
    adapters: list[BaseFormatAdapter] = [
        CsvTsvAdapter(),
        TextSensorAdapter(),
        JsonXmlAdapter(),
        ExcelSensorAdapter(),
        ParquetFeatherAdapter(),
        NumpySensorAdapter(),
        MatlabSensorAdapter(),
        Hdf5SensorAdapter(),
        BinarySensorAdapter(),
        UciHydraulicAdapter(),
    ]
    reg: dict[str, BaseFormatAdapter] = {}
    for adapter in adapters:
        fmts = getattr(adapter, "supported_formats", None) or getattr(adapter, "format_names", ())
        for fmt in fmts:
            reg[fmt] = adapter
    return reg


ADAPTER_REGISTRY: dict[str, BaseFormatAdapter] = _build_registry()


def _is_uci_numeric_token(token: str) -> bool:
    """Return True if ``token`` parses as a float (including 'nan'/'inf') without underscores."""
    if not token or "_" in token:
        return False
    try:
        float(token)
        return True
    except ValueError:
        return False


def _looks_like_headerless_uci_channel(raw_bytes: bytes, encoding: str | None = None) -> bool:
    """Return True when the first data line contains tab/whitespace-delimited numeric/NaN tokens."""
    if not raw_bytes:
        return False
    enc = encoding or "utf-8-sig"
    max_probe = min(len(raw_bytes), 262144)
    text = raw_bytes[:max_probe].decode(enc, errors="ignore")
    first_data_line: str | None = None
    truncated = False
    lines = text.splitlines(keepends=True)
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        first_data_line = stripped
        truncated = (
            (idx == len(lines) - 1)
            and (max_probe < len(raw_bytes))
            and not line.endswith(("\n", "\r"))
        )
        break
    if not first_data_line:
        return False
    if ("," in first_data_line or ";" in first_data_line) and "\t" not in first_data_line:
        return False
    tokens = first_data_line.split()
    if truncated and len(tokens) > 1:
        tokens = tokens[:-1]
    return bool(tokens) and all(_is_uci_numeric_token(tok) for tok in tokens)


def _parse_single_file(
    filename: str,
    raw_bytes: bytes,
    *,
    binary_spec: BinaryFormatSpec | None = None,
    delimiter: str | None = None,
    sheet_name: str | int = 0,
) -> RawDatasetPayload:
    uci_channel = is_uci_channel_filename(filename)
    det = detect_format(filename, raw_bytes)

    if det.format_name in ARCHIVE_FORMATS:
        raise UnsupportedFormatError(f"Archive '{filename}' should be extracted before single-file parsing.")

    # Prefer UCI adapter only when file looks like a headerless UCI channel file
    if uci_channel is not None and det.format_name in ("txt", "dat", "tsv", "text"):
        if uci_channel in ("CE", "CP", "SE", "profile") or _looks_like_headerless_uci_channel(
            raw_bytes, det.encoding
        ):
            return ADAPTER_REGISTRY["uci_txt"].parse(raw_bytes, filename)

    adapter = ADAPTER_REGISTRY.get(det.format_name)
    if adapter is None:
        raise UnsupportedFormatError(f"Unsupported or unrecognized file format for '{filename}' ({det.format_name}).")

    payload = adapter.parse(
        raw_bytes,
        filename,
        detected_format=det.format_name,
        encoding=det.encoding,
        binary_spec=binary_spec,
        delimiter=delimiter,
        sheet_name=sheet_name,
    )
    if is_preprocessed_98_feature_df(payload.dataframe):
        payload.is_preprocessed_98f = True
    return payload


def _expand_inputs(
    files: list[tuple[str, bytes]],
    max_file_size_bytes: int,
) -> tuple[list[tuple[str, bytes]], list[str]]:
    expanded: list[tuple[str, bytes]] = []
    notes: list[str] = []
    for fname, raw_bytes in files:
        if len(raw_bytes) > max_file_size_bytes:
            raise DatasetValidationError(
                f"File '{fname}' ({len(raw_bytes)} bytes) exceeds maximum allowed size ({max_file_size_bytes} bytes)."
            )
        det = detect_format(fname, raw_bytes)
        if det.format_name in ARCHIVE_FORMATS:
            entries = extract_archive_entries(raw_bytes, fname, det.format_name)
            notes.append(f"Extracted {len(entries)} file(s) from {det.format_name.upper()} archive '{fname}'.")
            expanded.extend(entries)
        else:
            expanded.append((fname, raw_bytes))
    return expanded, notes


def ingest_uploaded_files(
    files: list[tuple[str, bytes]],
    *,
    upload_id: str = "uploaded_dataset",
    mode: str = "auto",
    column_mapping: dict[str, str] | None = None,
    timestamp_col: str | None = None,
    declared_units: dict[str, str] | None = None,
    expected_hz: float | None = None,
    missing_policy: MissingDataPolicy = "preserve",
    binary_spec: BinaryFormatSpec | None = None,
    delimiter: str | None = None,
    sheet_name: str | int = 0,
    max_file_size_bytes: int = MAX_FILE_SIZE_BYTES,
    model_version: str = "VEYRA-RA-EGCR-P29",
    progress_callback: Callable[[ScanStatus, str, int, int], None] | None = None,
) -> UniversalIngestionResult:
    """Ingest one or more uploaded sensor files (including archives & UCI raw files)."""
    errors: list[str] = []
    warnings: list[str] = []

    def _notify(stage: ScanStatus, detail: str, cur: int = 0, tot: int = 1) -> None:
        if progress_callback is not None:
            progress_callback(stage, detail, cur, tot)

    if not files:
        _notify(ScanStatus.FAILED, "No files provided", 0, 1)
        return UniversalIngestionResult(
            valid=False,
            detected_formats=[],
            files_summary=[],
            raw_preview_df=pd.DataFrame(),
            feature_df=pd.DataFrame(columns=EXPECTED_154_FEATURE_COLS),
            is_time_series=False,
            is_preprocessed_98f=False,
            errors=["No files were provided for ingestion."],
            scan_status=str(ScanStatus.FAILED),
        )

    _notify(ScanStatus.READING_FILES, f"Reading {len(files)} uploaded item(s)...", 0, len(files))
    try:
        expanded_files, archive_notes = _expand_inputs(files, max_file_size_bytes=max_file_size_bytes)
        warnings.extend(archive_notes)
    except (DatasetValidationError, UnsupportedFormatError) as exc:
        _notify(ScanStatus.FAILED, str(exc), 0, 1)
        return UniversalIngestionResult(
            valid=False,
            detected_formats=[],
            files_summary=[],
            raw_preview_df=pd.DataFrame(),
            feature_df=pd.DataFrame(columns=EXPECTED_154_FEATURE_COLS),
            is_time_series=False,
            is_preprocessed_98f=False,
            errors=[str(exc)],
            scan_status=str(ScanStatus.FAILED),
        )

    dup_user_map = find_duplicate_sensor_mappings(column_mapping)
    for target_ch, src_cols in dup_user_map.items():
        errors.append(
            f"Duplicate sensor mapping for {target_ch}: columns {src_cols} cannot map to the same physical sensor."
        )
    if missing_policy not in ("preserve", "forward_fill", "interpolate"):
        errors.append(
            f"Invalid missing_policy {missing_policy!r}; expected 'preserve', 'forward_fill', or 'interpolate'."
        )
    if expected_hz is not None and (not np.isfinite(float(expected_hz)) or float(expected_hz) <= 0.0):
        errors.append(f"Invalid expected_hz {expected_hz!r}; sampling rate must be a positive finite number.")
    if column_mapping:
        bad_targets = {
            src: tgt for src, tgt in column_mapping.items() if tgt not in PHYSICAL_CHANNELS
        }
        if bad_targets:
            errors.append(
                f"Invalid physical sensor target(s) in column_mapping: {bad_targets}."
            )

    payloads: list[RawDatasetPayload] = []
    files_summary: list[dict[str, Any]] = []
    file_mapping_table: list[dict[str, Any]] = []
    excluded_virtual: list[str] = []
    detected_formats: list[str] = []
    parsing_failures = 0
    unsupported_or_ambiguous: list[str] = []

    total_exp = max(len(expanded_files), 1)
    for idx_f, (fname, raw_bytes) in enumerate(expanded_files, start=1):
        _notify(ScanStatus.PARSING, f"Parsing {fname} ({idx_f}/{total_exp})...", idx_f, total_exp)
        try:
            payload = _parse_single_file(
                fname,
                raw_bytes,
                binary_spec=binary_spec,
                delimiter=delimiter,
                sheet_name=sheet_name,
            )
            payloads.append(payload)
            if payload.detected_format not in detected_formats:
                detected_formats.append(payload.detected_format)
            excluded_virtual.extend(payload.excluded_virtual_channels)
            warnings.extend(payload.notes)
            uci_ch = payload.extra_metadata.get("uci_channel")
            is_excl = bool(payload.extra_metadata.get("excluded"))
            raw_r = payload.extra_metadata.get("n_cycles") or payload.extra_metadata.get("raw_rows")
            raw_c = payload.extra_metadata.get("samples_per_cycle") or payload.extra_metadata.get(
                "raw_columns"
            )
            files_summary.append(
                {
                    "filename": payload.filename,
                    "format": payload.detected_format,
                    "size_bytes": payload.file_size_bytes,
                    "encoding": payload.encoding or "binary",
                    "rows": int(raw_r) if raw_r is not None else int(payload.dataframe.shape[0]),
                    "columns": int(raw_c) if raw_c is not None else int(payload.dataframe.shape[1]),
                    "status": "EXCLUDED_NON_PHYSICAL" if is_excl else "INGESTED",
                }
            )
            file_mapping_table.append(
                {
                    "filename": payload.filename,
                    "detected_format": payload.detected_format,
                    "detected_columns": ", ".join(str(c) for c in payload.dataframe.columns[:8])
                    + ("..." if payload.dataframe.shape[1] > 8 else ""),
                    "suggested_sensor": uci_ch or "(auto-column)",
                    "selected_sensor": ("EXCLUDED_VIRTUAL" if is_excl else (uci_ch or "(column-mapped)")),
                    "parsing_result": f"OK ({payload.dataframe.shape[0]}x{payload.dataframe.shape[1]})",
                    "mapping_status": "EXCLUDED" if is_excl else ("MAPPED" if uci_ch else "PENDING_COLUMNS"),
                }
            )
        except (DatasetValidationError, UnsupportedFormatError) as exc:
            parsing_failures += 1
            errors.append(str(exc))
            if isinstance(exc, UnsupportedFormatError) or "BinaryFormatSpec" in str(exc):
                unsupported_or_ambiguous.append(f"{fname}: {exc}")
            file_mapping_table.append(
                {
                    "filename": fname,
                    "detected_format": detect_format(fname, raw_bytes).format_name,
                    "detected_columns": "",
                    "suggested_sensor": "N/A",
                    "selected_sensor": "N/A",
                    "parsing_result": f"FAILED: {exc}",
                    "mapping_status": "FAILED",
                }
            )

    active_payloads = [p for p in payloads if not p.dataframe.empty]
    if errors and not active_payloads:
        _notify(ScanStatus.FAILED, "Parsing failed", 1, 1)
        elig_empty = assess_coverage_eligibility([], [])
        scan_rep_fail = build_dataset_scan_report(
            dataset_identity=upload_id,
            scan_status=ScanStatus.FAILED,
            file_inventory=files_summary,
            sensor_mapping={},
            channel_profiles_by_ch={},
            eligibility=elig_empty,
            excluded_virtual_channels=excluded_virtual,
            parsing_failures=parsing_failures,
            errors=errors,
            warnings=warnings,
            unsupported_or_ambiguous=unsupported_or_ambiguous,
        )
        return UniversalIngestionResult(
            valid=False,
            detected_formats=detected_formats,
            files_summary=files_summary,
            raw_preview_df=pd.DataFrame(),
            feature_df=pd.DataFrame(columns=EXPECTED_154_FEATURE_COLS),
            is_time_series=False,
            is_preprocessed_98f=False,
            errors=errors,
            warnings=warnings,
            excluded_virtual_channels=sorted(set(excluded_virtual)),
            scan_status=str(ScanStatus.FAILED),
            scan_report=scan_rep_fail,
            eligibility=elig_empty,
            file_mapping_table=file_mapping_table,
        )

    # Combine multiple payloads if needed
    all_uci = all(p.detected_format == "uci_txt" for p in active_payloads)
    if len(active_payloads) == 1:
        combined_df = active_payloads[0].dataframe.copy()
        is_98f = active_payloads[0].is_preprocessed_98f
    elif all_uci:
        seen_channels: list[str] = []
        dup_channels: list[str] = []
        for p in active_payloads:
            ch = str(p.extra_metadata.get("uci_channel", ""))
            if ch in seen_channels:
                dup_channels.append(ch)
            elif ch:
                seen_channels.append(ch)
        if dup_channels:
            errors.append(
                f"Duplicate UCI channel file(s) uploaded: {sorted(set(dup_channels))}. "
                "Upload only one file per physical sensor channel."
            )
            return UniversalIngestionResult(
                valid=False,
                detected_formats=detected_formats,
                files_summary=files_summary,
                raw_preview_df=pd.DataFrame(),
                feature_df=pd.DataFrame(columns=EXPECTED_154_FEATURE_COLS),
                is_time_series=False,
                is_preprocessed_98f=False,
                errors=errors,
                warnings=warnings,
                excluded_virtual_channels=sorted(set(excluded_virtual)),
            )

        row_counts = {p.dataframe.shape[0] for p in active_payloads}
        if len(row_counts) > 1:
            errors.append(
                f"Incompatible UCI channel cycle counts across files: {sorted(row_counts)}."
            )
            return UniversalIngestionResult(
                valid=False,
                detected_formats=detected_formats,
                files_summary=files_summary,
                raw_preview_df=pd.DataFrame(),
                feature_df=pd.DataFrame(columns=EXPECTED_154_FEATURE_COLS),
                is_time_series=False,
                is_preprocessed_98f=False,
                errors=errors,
                warnings=warnings,
                excluded_virtual_channels=sorted(set(excluded_virtual)),
            )
        combined_df = pd.concat([p.dataframe for p in active_payloads], axis=1)
        is_98f = True
    else:
        # Multi-file sensor combination: align on timestamp if shared, else require equal row count
        ts_cols = [detect_timestamp_column(p.dataframe, timestamp_col) for p in active_payloads]
        if all(t is not None for t in ts_cols):
            merged = active_payloads[0].dataframe.copy()
            base_ts = ts_cols[0]
            for idx in range(1, len(active_payloads)):
                rhs = active_payloads[idx].dataframe.copy()
                rhs_ts = ts_cols[idx]
                if rhs_ts != base_ts:
                    rhs = rhs.rename(columns={rhs_ts: base_ts})
                merged = pd.merge(merged, rhs, on=base_ts, how="inner", suffixes=("", f"_f{idx}"))
            if merged.empty:
                errors.append("Multi-file timestamp alignment produced zero overlapping timestamps.")
            combined_df = merged
        else:
            row_counts = {p.dataframe.shape[0] for p in active_payloads}
            if len(row_counts) > 1:
                errors.append(
                    f"Multi-file upload has incompatible row counts without shared timestamps: {sorted(row_counts)}."
                )
                return UniversalIngestionResult(
                    valid=False,
                    detected_formats=detected_formats,
                    files_summary=files_summary,
                    raw_preview_df=pd.DataFrame(),
                    feature_df=pd.DataFrame(columns=EXPECTED_154_FEATURE_COLS),
                    is_time_series=False,
                    is_preprocessed_98f=False,
                    errors=errors,
                    warnings=warnings,
                    excluded_virtual_channels=sorted(set(excluded_virtual)),
                )
            combined_df = pd.concat([p.dataframe.reset_index(drop=True) for p in active_payloads], axis=1)
            combined_df = combined_df.loc[:, ~combined_df.columns.duplicated()]
        is_98f = is_preprocessed_98_feature_df(combined_df)

    # If UCI or pre-summarized (98f / 154f) cycle matrix
    _notify(ScanStatus.MAPPING_SENSORS, "Mapping physical sensors...", 1, 1)
    is_154f = (not all_uci) and is_preprocessed_154_feature_df(combined_df)
    if is_98f or is_154f or all_uci:
        feat_cols: dict[str, Any] = {}
        present_sensors: list[str] = []
        invalid_sensors: list[str] = []
        uploaded_cols: list[str] = []
        profiles_by_ch: dict[str, ChannelProfile] = {}

        for p in active_payloads:
            uci_ch = p.extra_metadata.get("uci_channel")
            cp = p.extra_metadata.get("channel_profile")
            if isinstance(uci_ch, str) and isinstance(cp, ChannelProfile):
                profiles_by_ch[uci_ch] = cp

        _notify(ScanStatus.PROFILING, "Profiling all cycles and raw samples...", 1, 1)
        for ch in PHYSICAL_CHANNELS:
            ch_cols = [f"{ch}_{suf}" for suf in ("mean", "std", "min", "max", "diff1_std", "half_delta", "iqr")]
            if all(c in combined_df.columns for c in ch_cols):
                for c in ch_cols:
                    feat_cols[c] = pd.to_numeric(combined_df[c], errors="coerce").to_numpy(dtype=np.float64)
                    uploaded_cols.append(c)
                ch_mean = pd.Series(feat_cols[f"{ch}_mean"], index=combined_df.index)
                if ch_mean.notna().any():
                    present_sensors.append(ch)
                else:
                    invalid_sensors.append(ch)
                if ch not in profiles_by_ch:
                    profiles_by_ch[ch] = profile_tabular_channel(
                        ch,
                        ch_mean,
                        filename=files_summary[0]["filename"] if files_summary else upload_id,
                        sampling_hz=expected_hz,
                        source_col=f"{ch}_mean",
                    )
                    profiles_by_ch[ch].n_cycles_parsed = len(combined_df)
                    profiles_by_ch[ch].notes.append("Profiled from pre-summarized cycle means.")
            else:
                for c in ch_cols:
                    feat_cols[c] = np.full(len(combined_df), np.nan, dtype=np.float64)

        used_98f_proxy_fallback = False
        for ch in PHYSICAL_CHANNELS:
            m_cols = [f"{ch}_{m}" for m in MISSINGNESS_FEATURE_NAMES]
            if all(c in combined_df.columns for c in m_cols):
                for c in m_cols:
                    feat_cols[c] = pd.to_numeric(combined_df[c], errors="coerce").to_numpy(dtype=np.float64)
                    uploaded_cols.append(c)
            elif all_uci or ch not in present_sensors:
                ones = np.ones(len(combined_df), dtype=np.float64)
                for c in m_cols:
                    feat_cols[c] = ones
            else:
                used_98f_proxy_fallback = True
                col_miss = np.where(np.isfinite(feat_cols[f"{ch}_mean"]), np.nan, 1.0)
                for c in m_cols:
                    feat_cols[c] = col_miss

        feature_df = pd.DataFrame(feat_cols, index=combined_df.index)

        if used_98f_proxy_fallback:
            warnings.append(
                "Pre-summarized 98-feature upload omits sample-level missingness columns; "
                "sub-cycle missingness is recorded as NaN (1.0 where channel mean is NaN)."
            )

        raw_non_finite = sum(cp.non_finite_count for cp in profiles_by_ch.values())
        total_raw_samples = sum(cp.total_raw_samples for cp in profiles_by_ch.values())
        n_uploaded_non_finite = int(feature_df[uploaded_cols].isna().sum().sum()) if uploaded_cols else 0
        if all_uci:
            n_uploaded_non_finite = max(n_uploaded_non_finite, raw_non_finite)

        _notify(ScanStatus.VALIDATING, "Validating coverage and modality eligibility...", 1, 1)
        elig = assess_coverage_eligibility(present_sensors, invalid_sensors)
        coverage_status = elig.coverage_status
        missing_sensors = elig.missing_sensors

        if invalid_sensors:
            warnings.append(f"Uploaded channel(s) contain unusable/non-numeric values: {invalid_sensors}.")
        if raw_non_finite > 0:
            warnings.append(f"Detected {raw_non_finite} non-finite raw sample(s) across uploaded channel(s).")
        if missing_sensors:
            warnings.append(
                f"Missing from upload ({len(missing_sensors)}/14 physical channels not uploaded): {missing_sensors}."
            )
        if coverage_status == "INSUFFICIENT_COVERAGE":
            warnings.append(" ".join(elig.reasons))

        scan_status = (
            ScanStatus.FAILED
            if (len(errors) > 0 or len(present_sensors) == 0)
            else (ScanStatus.COMPLETED_WITH_WARNINGS if warnings else ScanStatus.COMPLETE)
        )
        scan_report = build_dataset_scan_report(
            dataset_identity=upload_id,
            scan_status=scan_status,
            file_inventory=files_summary,
            sensor_mapping={s: s for s in present_sensors},
            channel_profiles_by_ch=profiles_by_ch,
            eligibility=elig,
            excluded_virtual_channels=excluded_virtual,
            parsing_failures=parsing_failures,
            errors=errors,
            warnings=warnings,
            unsupported_or_ambiguous=unsupported_or_ambiguous,
        )
        _notify(scan_status, "Dataset scan complete", 1, 1)

        meta = AnalysisMetadata(
            input_source=(
                "uci_raw_archive"
                if all_uci
                else ("preprocessed_154_features" if is_154f else "preprocessed_98_features")
            ),
            dataset_or_upload_id=upload_id,
            sensor_names=present_sensors,
            units={s: (declared_units or {}).get(s, CHANNEL_UNITS.get(s, "")) for s in present_sensors},
            sampling_info=f"{len(feature_df)} cycle(s); formats={detected_formats}",
            processing_config={
                "mode": mode,
                "coverage_status": coverage_status,
                "present_modalities": elig.present_modalities,
                "excluded_virtual": sorted(set(excluded_virtual)),
            },
            model_version=model_version,
            analysis_timestamp=datetime.now(UTC).isoformat(),
        )
        return UniversalIngestionResult(
            valid=len(errors) == 0 and len(present_sensors) > 0,
            detected_formats=detected_formats,
            files_summary=files_summary,
            raw_preview_df=combined_df.head(100),
            feature_df=feature_df,
            is_time_series=False,
            is_preprocessed_98f=True,
            errors=errors,
            warnings=warnings,
            sensor_mapping={s: s for s in present_sensors},
            unmapped_columns=[],
            missing_sensors=missing_sensors,
            invalid_sensors=invalid_sensors,
            coverage_status=coverage_status,
            excluded_virtual_channels=sorted(set(excluded_virtual)),
            timestamp_col=None,
            estimated_hz=expected_hz,
            n_duplicate_timestamps=0,
            n_non_finite_values=n_uploaded_non_finite,
            metadata=meta,
            scan_status=str(scan_status),
            scan_report=scan_report,
            eligibility=elig,
            total_raw_samples=total_raw_samples,
            raw_non_finite_values=raw_non_finite,
            file_mapping_table=file_mapping_table,
        )

    # Tabular / time-series sensor DataFrame
    if combined_df.columns.duplicated().any():
        dup_cols = sorted(set(str(c) for c in combined_df.columns[combined_df.columns.duplicated()]))
        errors.append(f"Dataset contains duplicate column name(s): {dup_cols}. Rename columns uniquely.")
        combined_df = combined_df.loc[:, ~combined_df.columns.duplicated()].copy()

    if column_mapping:
        existing_upper = {str(c).strip().upper(): str(c) for c in combined_df.columns}
        for src_col, tgt_ch in column_mapping.items():
            if src_col in combined_df.columns and tgt_ch in PHYSICAL_CHANNELS:
                canonical_col = existing_upper.get(tgt_ch)
                if canonical_col is not None and canonical_col != src_col:
                    errors.append(
                        f"Mapping collision: cannot map '{src_col}' to '{tgt_ch}' because column "
                        f"'{canonical_col}' already exists in dataset."
                    )

    resolved_ts = detect_timestamp_column(combined_df, timestamp_col)
    col_to_sensor, _, unmapped_cols, virt_cols = auto_detect_sensor_mapping(
        list(combined_df.columns),
        user_mapping=column_mapping,
        timestamp_col=resolved_ts,
    )
    excluded_virtual.extend(virt_cols)
    if virt_cols:
        warnings.append(f"Excluded virtual/derived columns to prevent leakage: {virt_cols}.")

    if not col_to_sensor:
        errors.append(
            "No physical sensor columns could be mapped to VEYRA sensors (PS1..PS6, EPS1, FS1..FS2, TS1..TS4, VS1)."
        )

    estimated_hz, n_dup, ts_warnings, ts_errors = validate_timestamps_and_frequency(
        combined_df, resolved_ts, expected_hz=expected_hz if expected_hz and expected_hz > 0 else None
    )
    warnings.extend(ts_warnings)
    errors.extend(ts_errors)

    _notify(ScanStatus.PROFILING, "Profiling uploaded columns...", 1, 1)
    src_for_sensor = {sensor: col for col, sensor in col_to_sensor.items()}
    profiles_by_ch = {}
    fname_label = files_summary[0]["filename"] if files_summary else upload_id
    for ch, src_col in src_for_sensor.items():
        profiles_by_ch[ch] = profile_tabular_channel(
            ch,
            combined_df[src_col],
            filename=fname_label,
            sampling_hz=estimated_hz,
            source_col=src_col,
            unit=(declared_units or {}).get(ch),
        )

    renamed_df = combined_df.rename(columns=col_to_sensor)
    renamed_df = renamed_df.loc[:, ~renamed_df.columns.duplicated()].copy()
    mapped_sensors = [ch for ch in PHYSICAL_CHANNELS if ch in renamed_df.columns]
    present_sensors = []
    invalid_sensors = []
    for s in mapped_sensors:
        renamed_df[s] = pd.to_numeric(renamed_df[s], errors="coerce")
        if renamed_df[s].notna().any():
            present_sensors.append(s)
        else:
            invalid_sensors.append(s)

    n_non_finite = count_non_finite(renamed_df, mapped_sensors)
    raw_non_finite = sum(cp.non_finite_count for cp in profiles_by_ch.values())
    total_raw_samples = sum(cp.total_raw_samples for cp in profiles_by_ch.values())

    if invalid_sensors:
        warnings.append(f"Uploaded sensor column(s) contain no valid numeric values: {invalid_sensors}.")
    if n_non_finite > 0:
        warnings.append(f"Detected {n_non_finite} non-finite (NaN/inf) sensor reading(s).")

    if missing_policy in ("preserve", "forward_fill", "interpolate"):
        renamed_df, missing_notes = apply_missing_data_policy(renamed_df, present_sensors, missing_policy)
        warnings.extend(missing_notes)

    _notify(ScanStatus.VALIDATING, "Validating coverage and modality eligibility...", 1, 1)
    elig = assess_coverage_eligibility(present_sensors, invalid_sensors)
    coverage_status = elig.coverage_status
    missing_sensors = elig.missing_sensors

    if missing_sensors:
        warnings.append(
            f"Missing from upload ({len(missing_sensors)}/14 physical channels not uploaded): {missing_sensors}."
        )
    if coverage_status == "INSUFFICIENT_COVERAGE" and present_sensors:
        warnings.append(" ".join(elig.reasons))

    is_ts = len(renamed_df) > 1
    feature_df = _summarize_series_to_cycle_row(renamed_df, present_sensors) if present_sensors else pd.DataFrame(
        columns=EXPECTED_154_FEATURE_COLS
    )

    scan_status = (
        ScanStatus.FAILED
        if (len(errors) > 0 or len(present_sensors) == 0)
        else (ScanStatus.COMPLETED_WITH_WARNINGS if warnings else ScanStatus.COMPLETE)
    )
    scan_report = build_dataset_scan_report(
        dataset_identity=upload_id,
        scan_status=scan_status,
        file_inventory=files_summary,
        sensor_mapping=col_to_sensor,
        channel_profiles_by_ch=profiles_by_ch,
        eligibility=elig,
        excluded_virtual_channels=excluded_virtual,
        parsing_failures=parsing_failures,
        errors=errors,
        warnings=warnings,
        unsupported_or_ambiguous=unsupported_or_ambiguous,
    )
    _notify(scan_status, "Dataset scan complete", 1, 1)

    units = {s: (declared_units or {}).get(s, CHANNEL_UNITS.get(s, "")) for s in present_sensors}
    hz_text = f"~{estimated_hz:.2f} Hz" if estimated_hz is not None else "unspecified rate"
    meta = AnalysisMetadata(
        input_source="universal_multi_format",
        dataset_or_upload_id=upload_id,
        sensor_names=present_sensors,
        units=units,
        sampling_info=f"{len(renamed_df)} row(s), {hz_text}, formats={detected_formats}",
        processing_config={
            "mode": mode,
            "missing_policy": missing_policy,
            "coverage_status": coverage_status,
            "present_modalities": elig.present_modalities,
            "excluded_virtual": sorted(set(excluded_virtual)),
        },
        model_version=model_version,
        analysis_timestamp=datetime.now(UTC).isoformat(),
    )
    return UniversalIngestionResult(
        valid=len(errors) == 0 and len(present_sensors) > 0,
        detected_formats=detected_formats,
        files_summary=files_summary,
        raw_preview_df=combined_df.head(100),
        feature_df=feature_df,
        is_time_series=is_ts,
        is_preprocessed_98f=False,
        errors=errors,
        warnings=warnings,
        sensor_mapping=col_to_sensor,
        unmapped_columns=unmapped_cols,
        missing_sensors=missing_sensors,
        invalid_sensors=invalid_sensors,
        coverage_status=coverage_status,
        excluded_virtual_channels=sorted(set(excluded_virtual)),
        timestamp_col=resolved_ts,
        estimated_hz=estimated_hz,
        n_duplicate_timestamps=n_dup,
        n_non_finite_values=n_non_finite,
        metadata=meta,
        scan_status=str(scan_status),
        scan_report=scan_report,
        eligibility=elig,
        total_raw_samples=total_raw_samples,
        raw_non_finite_values=raw_non_finite,
        file_mapping_table=file_mapping_table,
    )
