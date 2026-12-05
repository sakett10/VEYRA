"""Automatic sensor column detection, alias matching, and virtual-channel exclusion."""

from __future__ import annotations

import re

import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES, EXCLUDED_VIRTUAL_CHANNELS
from veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES

TIMESTAMP_ALIASES = (
    "timestamp",
    "time",
    "datetime",
    "date_time",
    "ts",
    "t_sec",
    "time_s",
    "time_sec",
    "seconds",
    "t",
)

# Canonical 98-feature statistical columns (retained as prefix of 154-feature schema)
EXPECTED_98_FEATURE_COLS: list[str] = [
    f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES
]
EXPECTED_56_MISSINGNESS_COLS: list[str] = [
    f"{ch}_{m}" for ch in PHYSICAL_CHANNELS for m in MISSINGNESS_FEATURE_NAMES
]
EXPECTED_154_FEATURE_COLS: list[str] = EXPECTED_98_FEATURE_COLS + EXPECTED_56_MISSINGNESS_COLS

_SENSOR_ALIAS_PATTERNS: dict[str, tuple[str, ...]] = {
    "PS1": ("ps1", "ps_1", "pressure1", "pressure_1", "p1"),
    "PS2": ("ps2", "ps_2", "pressure2", "pressure_2", "p2"),
    "PS3": ("ps3", "ps_3", "pressure3", "pressure_3", "p3"),
    "PS4": ("ps4", "ps_4", "pressure4", "pressure_4", "p4"),
    "PS5": ("ps5", "ps_5", "pressure5", "pressure_5", "p5"),
    "PS6": ("ps6", "ps_6", "pressure6", "pressure_6", "p6"),
    "EPS1": ("eps1", "eps_1", "motor_power", "power", "eps"),
    "FS1": ("fs1", "fs_1", "flow1", "flow_1", "volume_flow_1"),
    "FS2": ("fs2", "fs_2", "flow2", "flow_2", "volume_flow_2"),
    "TS1": ("ts1", "ts_1", "temp1", "temp_1", "temperature1", "temperature_1"),
    "TS2": ("ts2", "ts_2", "temp2", "temp_2", "temperature2", "temperature_2"),
    "TS3": ("ts3", "ts_3", "temp3", "temp_3", "temperature3", "temperature_3"),
    "TS4": ("ts4", "ts_4", "temp4", "temp_4", "temperature4", "temperature_4"),
    "VS1": ("vs1", "vs_1", "vibration", "vibration1", "vibration_1", "vib1"),
}


def is_preprocessed_98_feature_df(df: pd.DataFrame) -> bool:
    """Return True if ``df`` contains all 98 VEYRA cycle-summary statistical columns."""
    cols = set(df.columns)
    return all(c in cols for c in EXPECTED_98_FEATURE_COLS)


def is_preprocessed_154_feature_df(df: pd.DataFrame) -> bool:
    """Return True if ``df`` contains all 98 stats + 56 sample-level missingness columns."""
    cols = set(df.columns)
    return all(c in cols for c in EXPECTED_154_FEATURE_COLS)


def detect_timestamp_column(df: pd.DataFrame, explicit_col: str | None = None) -> str | None:
    """Detect the timestamp column from explicit selection or common column names."""
    if explicit_col and explicit_col in df.columns:
        return explicit_col
    lower_map = {str(c).strip().lower(): str(c) for c in df.columns}
    for alias in TIMESTAMP_ALIASES:
        if alias in lower_map:
            return lower_map[alias]
    return None


def _normalize_token(col: str) -> str:
    return re.sub(r"[^a-z0-9_]", "", str(col).strip().lower())


def find_duplicate_sensor_mappings(user_mapping: dict[str, str] | None) -> dict[str, list[str]]:
    """Return any physical sensor targets assigned more than once in ``user_mapping``."""
    if not user_mapping:
        return {}
    by_target: dict[str, list[str]] = {}
    for src_col, target in user_mapping.items():
        if target in PHYSICAL_CHANNELS:
            by_target.setdefault(target, []).append(src_col)
    return {t: cols for t, cols in by_target.items() if len(cols) > 1}


def auto_detect_sensor_mapping(
    columns: list[str],
    user_mapping: dict[str, str] | None = None,
    timestamp_col: str | None = None,
) -> tuple[dict[str, str], list[str], list[str], list[str]]:
    """Map source columns to VEYRA physical sensors and flag virtual/unmapped columns.

    Returns ``(col_to_sensor, missing_sensors, unmapped_columns, excluded_virtual)``.
    """
    col_to_sensor: dict[str, str] = {}
    used_sensors: set[str] = set()
    excluded_virtual: list[str] = []

    if user_mapping:
        for src_col, target in user_mapping.items():
            if src_col in columns and target in PHYSICAL_CHANNELS and target not in used_sensors:
                col_to_sensor[src_col] = target
                used_sensors.add(target)

    for col in columns:
        if col == timestamp_col or col in col_to_sensor:
            continue
        norm = _normalize_token(col)
        upper = str(col).strip().upper()
        if upper in EXCLUDED_VIRTUAL_CHANNELS or norm in ("ce", "cp", "se", "profile"):
            excluded_virtual.append(col)
            continue

        # Exact canonical match first
        if upper in PHYSICAL_CHANNELS and upper not in used_sensors:
            col_to_sensor[col] = upper
            used_sensors.add(upper)
            continue

        # Alias match
        for sensor, aliases in _SENSOR_ALIAS_PATTERNS.items():
            if sensor in used_sensors:
                continue
            if norm in aliases or any(norm.endswith(f"_{a}") or norm.startswith(f"{a}_") for a in aliases):
                col_to_sensor[col] = sensor
                used_sensors.add(sensor)
                break

    missing_sensors = [ch for ch in PHYSICAL_CHANNELS if ch not in used_sensors]
    unmapped_columns = [
        c for c in columns if c != timestamp_col and c not in col_to_sensor and c not in excluded_virtual
    ]
    return col_to_sensor, missing_sensors, unmapped_columns, excluded_virtual
