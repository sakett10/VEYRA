"""Universal multi-format dataset ingestion package for VEYRA."""

from .base_adapter import (
    BaseFormatAdapter,
    BinaryFormatSpec,
    DatasetValidationError,
    RawDatasetPayload,
    UnsupportedFormatError,
)
from .format_detection import FormatDetectionResult, detect_format, detect_text_encoding
from .profiling import (
    ChannelProfile,
    DataQualityFinding,
    DatasetScanReport,
    ScanStatus,
    profile_raw_channel_matrix,
    profile_tabular_channel,
)
from .registry import ADAPTER_REGISTRY, ingest_uploaded_files
from .sensor_mapping import (
    EXPECTED_56_MISSINGNESS_COLS,
    EXPECTED_98_FEATURE_COLS,
    EXPECTED_154_FEATURE_COLS,
    auto_detect_sensor_mapping,
    detect_timestamp_column,
    find_duplicate_sensor_mappings,
    is_preprocessed_98_feature_df,
    is_preprocessed_154_feature_df,
)
from .validation import MAX_FILE_SIZE_BYTES, MissingDataPolicy, UniversalIngestionResult

__all__ = [
    "ADAPTER_REGISTRY",
    "BaseFormatAdapter",
    "BinaryFormatSpec",
    "ChannelProfile",
    "DataQualityFinding",
    "DatasetScanReport",
    "DatasetValidationError",
    "EXPECTED_56_MISSINGNESS_COLS",
    "EXPECTED_98_FEATURE_COLS",
    "EXPECTED_154_FEATURE_COLS",
    "FormatDetectionResult",
    "MAX_FILE_SIZE_BYTES",
    "MissingDataPolicy",
    "RawDatasetPayload",
    "ScanStatus",
    "UniversalIngestionResult",
    "UnsupportedFormatError",
    "auto_detect_sensor_mapping",
    "detect_format",
    "detect_text_encoding",
    "detect_timestamp_column",
    "find_duplicate_sensor_mappings",
    "ingest_uploaded_files",
    "is_preprocessed_154_feature_df",
    "is_preprocessed_98_feature_df",
    "profile_raw_channel_matrix",
    "profile_tabular_channel",
]
