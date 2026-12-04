"""Tests for T008 dataset ingestion, validation, and leakage-safe split manifest."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from veyra.data import (
    EXCLUDED_VIRTUAL_CHANNELS,
    EXPECTED_CYCLES,
    INNER_FOLDS,
    PHYSICAL_CHANNELS,
    build_full_manifest,
    build_regime_groups,
    compute_cycle_features,
    load_physical_channels,
    load_profile,
    validate_split_manifest,
    verify_raw_integrity,
)

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "uci_hydraulic_447"
SPLITS_DIR = Path(__file__).resolve().parents[1] / "data" / "splits"
PROCESSED_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"


def test_raw_integrity_and_profile() -> None:
    checksums = verify_raw_integrity(RAW_DIR)
    assert len(checksums["archive_sha256"]) == 64
    assert len(checksums["profile_sha256"]) == 64

    profile = load_profile(RAW_DIR)
    assert profile.shape == (EXPECTED_CYCLES, 6)
    assert list(profile.columns) == [
        "cycle_index",
        "cooler",
        "valve",
        "pump",
        "accumulator",
        "stable",
    ]


def test_virtual_channels_excluded_from_loader() -> None:
    assert len(PHYSICAL_CHANNELS) == 14
    assert set(EXCLUDED_VIRTUAL_CHANNELS) == {"CE", "CP", "SE"}
    for vch in EXCLUDED_VIRTUAL_CHANNELS:
        with pytest.raises(ValueError, match="excluded"):
            load_physical_channels(RAW_DIR, channels=[vch])


def test_load_physical_channels_and_features() -> None:
    # Load 1 Hz + 10 Hz + PS4 subset for fast unit test, plus full check on processed CSV
    subset = ("PS4", "FS1", "TS1", "VS1")
    data = load_physical_channels(RAW_DIR, channels=subset)
    assert set(data.keys()) == set(subset)
    assert data["PS4"].shape == (EXPECTED_CYCLES, 6000)
    assert data["FS1"].shape == (EXPECTED_CYCLES, 600)
    assert data["TS1"].shape == (EXPECTED_CYCLES, 60)

    feats = compute_cycle_features(data, channels=subset)
    assert feats.shape == (EXPECTED_CYCLES, len(subset) * 7)
    assert np.isfinite(feats.to_numpy()).all()


def test_regime_groups_and_manifest_validation() -> None:
    profile = load_profile(RAW_DIR)
    groups = build_regime_groups(profile)
    assert len(groups) == 39
    assert sum(1 for g in groups if g.group_type == "SW") == 36
    assert sum(1 for g in groups if g.group_type == "CS") == 3
    assert sum(g.length for g in groups) == EXPECTED_CYCLES

    ps4 = load_physical_channels(RAW_DIR, channels=["PS4"])["PS4"]
    manifest = build_full_manifest(profile, ps4_data=ps4)
    validate_split_manifest(manifest)

    primary = manifest[manifest["assignment_id"] == "primary"].sort_values("cycle_index")
    assert primary["split"].value_counts().to_dict() == {
        "train": 1500,
        "val": 357,
        "test": 348,
    }
    assert int(primary["purged_from_training"].sum()) == 81
    assert int(primary["edge"].sum()) == 81
    assert int(primary["ps4_native_zero"].sum()) == 1238
    assert int(primary["is_acc_settling_tail"].sum()) == 90
    assert int(primary["is_first_cycle_of_sweep"].sum()) == 36

    # Inner K-fold disjointness and outer isolation
    train_sw = {g.group_id for g in groups if g.group_type == "SW"} - {
        1, 11, 16, 17, 23, 32, 34, 38, 5, 9, 14, 21, 25, 29, 30, 36
    }
    fold_union = set().union(*INNER_FOLDS.values())
    assert sum(len(v) for v in INNER_FOLDS.values()) == len(fold_union) == 20
    assert fold_union == train_sw


def test_generated_artifacts_exist_and_consistent() -> None:
    manifest_path = SPLITS_DIR / "uci_hydraulic_split_manifest.csv"
    features_path = PROCESSED_DIR / "cycle_features_14ch.csv"
    assert manifest_path.is_file()
    assert features_path.is_file()

    manifest = pd.read_csv(manifest_path)
    validate_split_manifest(manifest)

    feats = pd.read_csv(features_path)
    assert feats.shape == (EXPECTED_CYCLES, 1 + 14 * 7)
    assert np.isfinite(feats.to_numpy()).all()
    for vch in EXCLUDED_VIRTUAL_CHANNELS:
        assert not any(col.startswith(f"{vch}_") for col in feats.columns)

    # Check inner_F1..F4 outer holdout isolation and loco_c* assignments
    for fid in INNER_FOLDS:
        fsub = manifest[manifest["assignment_id"] == fid]
        assert set(fsub["split"]).issubset({"train", "val", "excluded_outer_holdout"})
        assert int((fsub["split"] == "excluded_outer_holdout").sum()) == 357 + 348
    for cooler_lvl in (3, 20, 100):
        lsub = manifest[manifest["assignment_id"] == f"loco_c{cooler_lvl}"]
        assert set(lsub[lsub["cooler"] == cooler_lvl]["split"]) == {"test"}


def test_nan_masked_cycle_features() -> None:
    from veyra.data.ingestion import compute_cycle_features_for_channel

    arr = np.arange(60, dtype=np.float64).reshape(1, 60)
    arr[0, 10:20] = np.nan
    df = compute_cycle_features_for_channel(arr, "TS1")
    assert df.shape == (1, 7)
    assert np.isfinite(df.to_numpy()).all()
