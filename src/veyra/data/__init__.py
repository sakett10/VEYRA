"""Data ingestion, validation, and leakage-safe splitting for VEYRA."""

from veyra.data.constants import (
    ALL_RAW_CHANNELS,
    CHANNEL_LENGTHS,
    CHANNEL_RATES_HZ,
    CHANNEL_UNITS,
    EXCLUDED_VIRTUAL_CHANNELS,
    EXPECTED_CYCLES,
    PHYSICAL_CHANNELS,
    VIRTUAL_CHANNEL_DEPENDENCIES,
)
from veyra.data.ingestion import (
    compute_cycle_features,
    load_physical_channels,
    load_profile,
    verify_raw_integrity,
)
from veyra.data.splits import (
    INNER_FOLDS,
    PRIMARY_TEST_GROUPS,
    PRIMARY_VAL_GROUPS,
    PURGE_MARGIN_M,
    SENSITIVITY_ASSIGNMENTS,
    SPLIT_SEED,
    build_full_manifest,
    build_regime_groups,
    build_split_manifest,
    validate_split_manifest,
)

__all__ = [
    "ALL_RAW_CHANNELS",
    "CHANNEL_LENGTHS",
    "CHANNEL_RATES_HZ",
    "CHANNEL_UNITS",
    "EXCLUDED_VIRTUAL_CHANNELS",
    "EXPECTED_CYCLES",
    "INNER_FOLDS",
    "PHYSICAL_CHANNELS",
    "PRIMARY_TEST_GROUPS",
    "PRIMARY_VAL_GROUPS",
    "PURGE_MARGIN_M",
    "SENSITIVITY_ASSIGNMENTS",
    "SPLIT_SEED",
    "VIRTUAL_CHANNEL_DEPENDENCIES",
    "build_full_manifest",
    "build_regime_groups",
    "build_split_manifest",
    "compute_cycle_features",
    "load_physical_channels",
    "load_profile",
    "validate_split_manifest",
    "verify_raw_integrity",
]
