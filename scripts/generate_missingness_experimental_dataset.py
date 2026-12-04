#!/usr/bin/env python
"""P02.3: Generate separate 154-feature missingness-aware experimental dataset."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import EXCLUDED_VIRTUAL_CHANNELS, PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import (  # noqa: E402
    CYCLE_FEATURE_SUFFIXES,
    compute_cycle_features_for_channel,
    load_physical_channels,
    sha256_file,
    verify_raw_integrity,
)
from veyra.experimental.missingness_features import (  # noqa: E402
    MISSINGNESS_FEATURE_NAMES,
    extract_missingness_features,
)
from veyra.synthetic.fault_injection import (  # noqa: E402
    BASE_FAULT_SEED,
    derive_variant_seed,
    inject_fault_into_cycle,
)


def main() -> int:
    raw_dir = ROOT / "data" / "raw" / "uci_hydraulic_447"
    syn_dir = ROOT / "data" / "synthetic"
    exp_dir = ROOT / "data" / "experimental"
    out_csv = exp_dir / "missingness_aware_benchmark_154f.csv"
    out_meta = exp_dir / "missingness_aware_metadata.json"

    if out_csv.exists() or out_meta.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing experimental artifact(s): {out_csv} / {out_meta}"
        )

    bench_path = syn_dir / "synthetic_benchmark_14ch.csv"
    meta_path = syn_dir / "synthetic_metadata.csv"
    scales_path = syn_dir / "channel_scales_train.json"

    checksums = verify_raw_integrity(raw_dir)
    bench_sha = sha256_file(bench_path)
    meta_sha = sha256_file(meta_path)

    bench_df = pd.read_csv(bench_path)
    meta_df = pd.read_csv(meta_path)
    scales = json.loads(scales_path.read_text(encoding="utf-8"))
    channel_data = load_physical_channels(raw_dir)

    if len(bench_df) != len(meta_df):
        raise ValueError(f"Row count mismatch: bench={len(bench_df)} vs meta={len(meta_df)}")
    if not (bench_df["variant_id"] == meta_df["variant_id"]).all():
        raise ValueError("variant_id alignment mismatch between benchmark and metadata")

    stat_cols = [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]
    miss_cols = [f"{ch}_{m}" for ch in PHYSICAL_CHANNELS for m in MISSINGNESS_FEATURE_NAMES]

    miss_matrix = np.zeros((len(bench_df), len(miss_cols)), dtype=np.float64)
    miss_col_idx = {col: j for j, col in enumerate(miss_cols)}

    for row_i in range(len(meta_df)):
        m_row = meta_df.iloc[row_i]
        b_row = bench_df.iloc[row_i]
        vid = str(m_row["variant_id"])
        cyc = int(m_row["parent_cycle_index"])
        split_name = str(m_row["split"])
        scenario_name = str(m_row["scenario_name"])
        fault_type = str(m_row["fault_type"])
        severity = str(m_row["severity"])
        v_seed = int(m_row["seed"])

        if int(b_row["parent_cycle_index"]) != cyc or str(b_row["split"]) != split_name:
            raise ValueError(f"Metadata alignment mismatch at row {row_i} ({vid})")

        if scenario_name == "clean_control":
            # Raw waveforms are verified finite with 0 NaNs; missingness features are 0.0
            continue

        expected_seed = derive_variant_seed(
            split_name, scenario_name, cyc, vid, base_seed=BASE_FAULT_SEED
        )
        if v_seed != expected_seed:
            raise ValueError(f"Seed mismatch for {vid}: {v_seed} != {expected_seed}")

        chosen = json.loads(str(m_row["corrupted_sensors"]))
        expected_params = json.loads(str(m_row["params_json"]))
        ps4_zero = bool(b_row["ps4_native_zero"])
        v_rng = np.random.default_rng(v_seed)

        for ch in chosen:
            corrupted_sig, realized_meta = inject_fault_into_cycle(
                channel_data[ch][cyc],
                fault_type=fault_type,
                severity=severity,
                sigma_c=scales[ch],
                rng=v_rng,
                ps4_native_zero=(ch == "PS4" and ps4_zero),
            )
            if realized_meta != expected_params[ch]:
                raise ValueError(f"Reproduced fault params mismatch for {vid}/{ch}")

            # Verify exact reproduction of the original 7 statistical features
            recomp_stats = compute_cycle_features_for_channel(
                corrupted_sig.reshape(1, -1), ch
            ).iloc[0]
            for suf in CYCLE_FEATURE_SUFFIXES:
                col = f"{ch}_{suf}"
                orig_val = float(b_row[col])
                new_val = float(recomp_stats[col]) if np.isfinite(recomp_stats[col]) else np.nan
                if not np.isclose(orig_val, new_val, rtol=1e-13, atol=1e-13, equal_nan=True):
                    raise ValueError(
                        f"Statistical feature mismatch for {vid}/{col}: {orig_val} vs {new_val}"
                    )

            m_feats = extract_missingness_features(corrupted_sig)
            for m_name, m_val in m_feats.items():
                miss_matrix[row_i, miss_col_idx[f"{ch}_{m_name}"]] = m_val

    miss_df = pd.DataFrame(miss_matrix, columns=miss_cols, index=bench_df.index)
    out_df = pd.concat([bench_df, miss_df], axis=1)

    exp_dir.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_csv, index=False)
    out_sha = sha256_file(out_csv)

    exp_meta = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_path": str(out_csv.relative_to(ROOT)),
        "dataset_sha256": out_sha,
        "generation_seed": BASE_FAULT_SEED,
        "source_benchmark_path": str(bench_path.relative_to(ROOT)),
        "source_benchmark_sha256": bench_sha,
        "source_metadata_path": str(meta_path.relative_to(ROOT)),
        "source_metadata_sha256": meta_sha,
        "source_raw_archive_sha256": checksums["archive_sha256"],
        "source_raw_profile_sha256": checksums["profile_sha256"],
        "row_count": int(out_df.shape[0]),
        "column_count": int(out_df.shape[1]),
        "n_statistical_features": len(stat_cols),
        "n_missingness_features": len(miss_cols),
        "total_model_features": len(stat_cols) + len(miss_cols),
        "physical_channels": list(PHYSICAL_CHANNELS),
        "excluded_virtual_channels": list(EXCLUDED_VIRTUAL_CHANNELS),
        "statistical_feature_columns": stat_cols,
        "missingness_feature_columns": miss_cols,
    }
    out_meta.write_text(json.dumps(exp_meta, indent=2), encoding="utf-8")

    print(f"Generated {out_csv} ({out_df.shape[0]} rows x {out_df.shape[1]} cols)")
    print(f"Dataset SHA-256: {out_sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
