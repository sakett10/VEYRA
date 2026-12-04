#!/usr/bin/env python
"""T009: Generate reproducible synthetic fault benchmarks and recovery episodes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.ingestion import load_physical_channels, verify_raw_integrity  # noqa: E402
from veyra.synthetic.fault_injection import (  # noqa: E402
    BASE_FAULT_SEED,
    compute_train_channel_scales,
    generate_recovery_episodes,
    generate_synthetic_variants,
)


def main() -> int:
    raw_dir = ROOT / "data" / "raw" / "uci_hydraulic_447"
    splits_path = ROOT / "data" / "splits" / "uci_hydraulic_split_manifest.csv"
    clean_feats_path = ROOT / "data" / "processed" / "cycle_features_14ch.csv"
    syn_dir = ROOT / "data" / "synthetic"
    syn_dir.mkdir(parents=True, exist_ok=True)

    verify_raw_integrity(raw_dir)
    manifest_df = pd.read_csv(splits_path)
    clean_features_df = pd.read_csv(clean_feats_path)
    channel_data = load_physical_channels(raw_dir)

    scales = compute_train_channel_scales(channel_data, manifest_df, assignment_id="primary")
    (syn_dir / "channel_scales_train.json").write_text(
        json.dumps(scales, indent=2), encoding="utf-8"
    )

    benchmark_df, metadata_df = generate_synthetic_variants(
        channel_data=channel_data,
        clean_features_df=clean_features_df,
        manifest_df=manifest_df,
        channel_scales=scales,
        assignment_id="primary",
        base_seed=BASE_FAULT_SEED,
    )
    benchmark_df.to_csv(syn_dir / "synthetic_benchmark_14ch.csv", index=False)
    metadata_df.to_csv(syn_dir / "synthetic_metadata.csv", index=False)

    episodes_df = generate_recovery_episodes(
        channel_data=channel_data,
        clean_features_df=clean_features_df,
        manifest_df=manifest_df,
        channel_scales=scales,
        assignment_id="primary",
        base_seed=BASE_FAULT_SEED,
    )
    episodes_df.to_csv(syn_dir / "recovery_episodes.csv", index=False)

    print(f"Wrote synthetic benchmark ({len(benchmark_df)} rows) -> {syn_dir}")
    ep_out = syn_dir / "recovery_episodes.csv"
    print(f"Wrote recovery episodes ({len(episodes_df)} rows) -> {ep_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
