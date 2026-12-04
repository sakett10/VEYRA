#!/usr/bin/env python
"""T008: Reproducible dataset ingestion, validation, and split manifest generation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import (  # noqa: E402
    CHANNEL_LENGTHS,
    CHANNEL_RATES_HZ,
    EXCLUDED_VIRTUAL_CHANNELS,
    EXPECTED_CYCLES,
    PHYSICAL_CHANNELS,
)
from veyra.data.ingestion import (  # noqa: E402
    compute_cycle_features,
    load_physical_channels,
    load_profile,
    verify_raw_integrity,
)
from veyra.data.splits import (  # noqa: E402
    PURGE_MARGIN_M,
    SPLIT_SEED,
    build_full_manifest,
    validate_split_manifest,
)


def main() -> int:
    raw_dir = ROOT / "data" / "raw" / "uci_hydraulic_447"
    splits_dir = ROOT / "data" / "splits"
    processed_dir = ROOT / "data" / "processed"
    splits_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    checksums = verify_raw_integrity(raw_dir)
    profile_df = load_profile(raw_dir)
    channel_data = load_physical_channels(raw_dir)

    manifest_df = build_full_manifest(
        profile_df,
        ps4_data=channel_data["PS4"],
        profile_sha256=checksums["profile_sha256"],
    )
    validate_split_manifest(manifest_df)

    manifest_path = splits_dir / "uci_hydraulic_split_manifest.csv"
    manifest_df.to_csv(manifest_path, index=False)

    manifest_meta = {
        "dataset": "UCI Condition Monitoring of Hydraulic Systems (ID 447)",
        "raw_archive_sha256": checksums["archive_sha256"],
        "raw_profile_sha256": checksums["profile_sha256"],
        "expected_cycles": EXPECTED_CYCLES,
        "physical_channels": list(PHYSICAL_CHANNELS),
        "excluded_virtual_channels": list(EXCLUDED_VIRTUAL_CHANNELS),
        "purge_margin_m": PURGE_MARGIN_M,
        "seed": SPLIT_SEED,
        "assignments": manifest_df["assignment_id"].unique().tolist(),
        "total_manifest_rows": int(len(manifest_df)),
    }
    (splits_dir / "manifest_metadata.json").write_text(
        json.dumps(manifest_meta, indent=2), encoding="utf-8"
    )

    features_df = compute_cycle_features(channel_data)
    features_df.insert(0, "cycle_index", profile_df["cycle_index"].to_numpy())
    features_path = processed_dir / "cycle_features_14ch.csv"
    features_df.to_csv(features_path, index=False)

    features_meta = {
        "physical_channels": list(PHYSICAL_CHANNELS),
        "excluded_virtual_channels": list(EXCLUDED_VIRTUAL_CHANNELS),
        "channel_rates_hz": {ch: CHANNEL_RATES_HZ[ch] for ch in PHYSICAL_CHANNELS},
        "channel_lengths": {ch: CHANNEL_LENGTHS[ch] for ch in PHYSICAL_CHANNELS},
        "n_cycles": int(len(features_df)),
        "n_feature_columns": int(features_df.shape[1] - 1),
        "feature_columns": [c for c in features_df.columns if c != "cycle_index"],
    }
    (processed_dir / "cycle_features_metadata.json").write_text(
        json.dumps(features_meta, indent=2), encoding="utf-8"
    )

    print(f"Verified raw integrity: {checksums}")
    print(f"Wrote split manifest ({len(manifest_df)} rows) -> {manifest_path}")
    n_rows, n_cols = features_df.shape[0], features_df.shape[1] - 1
    print(f"Wrote cycle features ({n_rows} x {n_cols} features) -> {features_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
