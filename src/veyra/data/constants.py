"""Dataset constants, channel schemas, and provenance rules for UCI Hydraulic Systems (ID 447)."""

from __future__ import annotations

EXPECTED_CYCLES = 2205
CYCLE_DURATION_SEC = 60

PHYSICAL_CHANNELS: tuple[str, ...] = (
    "PS1",
    "PS2",
    "PS3",
    "PS4",
    "PS5",
    "PS6",
    "EPS1",
    "FS1",
    "FS2",
    "TS1",
    "TS2",
    "TS3",
    "TS4",
    "VS1",
)

EXCLUDED_VIRTUAL_CHANNELS: tuple[str, ...] = ("CE", "CP", "SE")

ALL_RAW_CHANNELS: tuple[str, ...] = PHYSICAL_CHANNELS + EXCLUDED_VIRTUAL_CHANNELS

VIRTUAL_CHANNEL_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    "CE": ("TS3", "TS4", "Tamb"),
    "CP": ("TS3", "TS4", "FS2"),
    "SE": ("EPS1", "FS1", "PS2"),
}

CHANNEL_RATES_HZ: dict[str, int] = {
    "PS1": 100,
    "PS2": 100,
    "PS3": 100,
    "PS4": 100,
    "PS5": 100,
    "PS6": 100,
    "EPS1": 100,
    "FS1": 10,
    "FS2": 10,
    "TS1": 1,
    "TS2": 1,
    "TS3": 1,
    "TS4": 1,
    "VS1": 1,
    "CE": 1,
    "CP": 1,
    "SE": 1,
}

CHANNEL_LENGTHS: dict[str, int] = {
    ch: rate * CYCLE_DURATION_SEC for ch, rate in CHANNEL_RATES_HZ.items()
}

CHANNEL_UNITS: dict[str, str] = {
    "PS1": "bar",
    "PS2": "bar",
    "PS3": "bar",
    "PS4": "bar",
    "PS5": "bar",
    "PS6": "bar",
    "EPS1": "W",
    "FS1": "l/min",
    "FS2": "l/min",
    "TS1": "degC",
    "TS2": "degC",
    "TS3": "degC",
    "TS4": "degC",
    "VS1": "mm/s",
    "CE": "%",
    "CP": "kW",
    "SE": "%",
}

PROFILE_COLUMNS: tuple[str, ...] = (
    "cooler",
    "valve",
    "pump",
    "accumulator",
    "stable",
)

PROFILE_VALID_VALUES: dict[str, frozenset[int]] = {
    "cooler": frozenset({3, 20, 100}),
    "valve": frozenset({73, 80, 90, 100}),
    "pump": frozenset({0, 1, 2}),
    "accumulator": frozenset({90, 100, 115, 130}),
    "stable": frozenset({0, 1}),
}

RAW_ARCHIVE_SHA256 = "24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2"
RAW_PROFILE_SHA256 = "867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a"
