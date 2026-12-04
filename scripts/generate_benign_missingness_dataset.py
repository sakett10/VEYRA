#!/usr/bin/env python
"""P08 Stage 2: Generate separate benign-missingness experimental dataset."""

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

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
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

BASE_BENIGN_SEED = 20261208
NON_MISSING_FAULTS = ("frozen", "noise", "drift", "bias")


def _inject_benign_missingness(
    signal_1d: np.ndarray,
    kind: str,
    rng: np.random.Generator,
    frac_range: tuple[float, float] | None = None,
) -> tuple[np.ndarray, float]:
    """Inject controlled benign NaN missingness into a 1D waveform without modifying input."""
    out = np.array(signal_1d, dtype=np.float64, copy=True)
    n_samples = out.shape[0]
    if kind == "samples":
        k = int(rng.integers(1, 4))  # 1 to 3 isolated samples
        idx = rng.choice(n_samples, size=min(k, n_samples), replace=False)
        out[idx] = np.nan
    elif kind == "interval":
        lo, hi = frac_range if frac_range is not None else (0.04, 0.12)
        frac = float(rng.uniform(lo, hi))
        length = max(1, min(n_samples, round(frac * n_samples)))
        start = int(rng.integers(0, max(1, n_samples - length + 1)))
        out[start : start + length] = np.nan
    elif kind == "random":
        lo, hi = frac_range if frac_range is not None else (0.03, 0.10)
        prob = float(rng.uniform(lo, hi))
        mask = rng.random(n_samples) < prob
        if not mask.any():
            mask[int(rng.integers(0, n_samples))] = True
        out[mask] = np.nan
    else:
        raise ValueError(f"Unsupported benign missingness kind: {kind!r}")
    return out, float(np.isnan(out).mean())


def _reconstruct_cycle_waveforms(
    channel_data: dict[str, np.ndarray],
    m_row: pd.Series,
    scales: dict[str, float],
    ps4_zero: bool,
) -> dict[str, np.ndarray]:
    """Reconstruct 14-channel waveforms for a base P02 row deterministically."""
    cyc = int(m_row["parent_cycle_index"])
    waveforms = {
        ch: np.array(channel_data[ch][cyc], dtype=np.float64, copy=True) for ch in PHYSICAL_CHANNELS
    }
    scenario_name = str(m_row["scenario_name"])
    if scenario_name == "clean_control":
        return waveforms

    vid = str(m_row["variant_id"])
    split_name = str(m_row["split"])
    fault_type = str(m_row["fault_type"])
    severity = str(m_row["severity"])
    v_seed = int(m_row["seed"])
    expected_seed = derive_variant_seed(
        split_name, scenario_name, cyc, vid, base_seed=BASE_FAULT_SEED
    )
    if v_seed != expected_seed:
        raise ValueError(f"Seed mismatch for {vid}: {v_seed} != {expected_seed}")

    chosen = json.loads(str(m_row["corrupted_sensors"]))
    v_rng = np.random.default_rng(v_seed)
    for ch in chosen:
        corrupted, _ = inject_fault_into_cycle(
            waveforms[ch],
            fault_type=fault_type,
            severity=severity,
            sigma_c=float(scales[ch]),
            rng=v_rng,
            ps4_native_zero=(ps4_zero and ch == "PS4"),
        )
        waveforms[ch] = corrupted
    return waveforms


def _compute_row_features(waveforms: dict[str, np.ndarray]) -> dict[str, float]:
    """Compute all 98 statistical + 56 missingness features for one 14-channel cycle."""
    feats: dict[str, float] = {}
    for ch in PHYSICAL_CHANNELS:
        arr_1d = waveforms[ch]
        stat_df = compute_cycle_features_for_channel(arr_1d.reshape(1, -1), ch)
        for suf in CYCLE_FEATURE_SUFFIXES:
            feats[f"{ch}_{suf}"] = float(stat_df[f"{ch}_{suf}"].iloc[0])
        miss_dict = extract_missingness_features(arr_1d)
        for m_name in MISSINGNESS_FEATURE_NAMES:
            feats[f"{ch}_{m_name}"] = float(miss_dict[m_name])
    return feats


def main() -> int:
    raw_dir = ROOT / "data" / "raw" / "uci_hydraulic_447"
    syn_dir = ROOT / "data" / "synthetic"
    exp_dir = ROOT / "data" / "experimental"
    out_csv = exp_dir / "benign_missingness_benchmark_154f.csv"
    out_meta = exp_dir / "benign_missingness_metadata.json"

    if out_csv.exists() or out_meta.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing P08 artifact(s): {out_csv} / {out_meta}"
        )

    p02_csv = exp_dir / "missingness_aware_benchmark_154f.csv"
    syn_meta_csv = syn_dir / "synthetic_metadata.csv"
    scales_json = syn_dir / "channel_scales_train.json"

    raw_checksums = verify_raw_integrity(raw_dir)
    p02_sha = sha256_file(p02_csv)
    syn_meta_sha = sha256_file(syn_meta_csv)
    scales_sha = sha256_file(scales_json)

    base_df = pd.read_csv(p02_csv)
    meta_df = pd.read_csv(syn_meta_csv)
    scales = json.loads(scales_json.read_text(encoding="utf-8"))
    channel_data = load_physical_channels(raw_dir)

    if len(base_df) != len(meta_df) or not (base_df["variant_id"] == meta_df["variant_id"]).all():
        raise ValueError("Alignment mismatch between P02 benchmark and synthetic_metadata.csv")

    base_df = base_df.copy()
    base_df["has_benign_missingness"] = False
    base_df["benign_missing_type"] = "none"
    base_df["benign_missing_sensors"] = "[]"
    base_df["benign_missing_fraction"] = 0.0

    meta_by_vid = {str(r["variant_id"]): r for _, r in meta_df.iterrows()}
    new_rows: list[dict] = []

    for split_name in ("train", "val", "test"):
        split_rng = np.random.default_rng(
            derive_variant_seed(split_name, "p08_benign_select", 0, split_name, BASE_BENIGN_SEED)
        )

        # 1-3: Benign missingness on clean_control rows (disjoint subsets within each split)
        clean_mask = (base_df["split"] == split_name) & (
            base_df["scenario_name"] == "clean_control"
        )
        clean_indices = base_df.index[clean_mask].to_numpy()
        perm_clean = split_rng.permutation(clean_indices)
        n_clean = len(perm_clean)
        n_samples = round(0.15 * n_clean)
        n_interval = round(0.25 * n_clean)
        n_random = round(0.25 * n_clean)

        subsets = [
            ("benign_missing_samples", "samples", perm_clean[:n_samples], None),
            (
                "benign_missing_interval",
                "interval",
                perm_clean[n_samples : n_samples + n_interval],
                (0.04, 0.12),
            ),
            (
                "benign_missing_random",
                "random",
                perm_clean[n_samples + n_interval : n_samples + n_interval + n_random],
                (0.03, 0.10),
            ),
        ]

        for scen_name, kind, idxs, frac_range in subsets:
            for idx in idxs:
                row = base_df.loc[idx].to_dict()
                cyc = int(row["parent_cycle_index"])
                vid = f"p08_{scen_name}_{split_name}_c{cyc:04d}"
                v_seed = derive_variant_seed(split_name, scen_name, cyc, vid, BASE_BENIGN_SEED)
                v_rng = np.random.default_rng(v_seed)

                n_benign_ch = int(v_rng.integers(1, 3)) if kind == "samples" else 1
                chosen_ch = list(v_rng.choice(PHYSICAL_CHANNELS, size=n_benign_ch, replace=False))
                waveforms = {
                    ch: np.array(channel_data[ch][cyc], dtype=np.float64, copy=True)
                    for ch in PHYSICAL_CHANNELS
                }
                fracs = []
                for ch in chosen_ch:
                    corrupted_benign, frac = _inject_benign_missingness(
                        waveforms[ch], kind=kind, rng=v_rng, frac_range=frac_range
                    )
                    waveforms[ch] = corrupted_benign
                    fracs.append(frac)

                row.update(_compute_row_features(waveforms))
                row["variant_id"] = vid
                row["is_synthetic"] = True
                row["scenario_name"] = scen_name
                row["fault_type"] = "healthy"
                row["severity"] = "none"
                row["n_corrupted"] = 0
                row["corrupted_sensors"] = "[]"
                for ch in PHYSICAL_CHANNELS:
                    row[f"fault_mask_{ch}"] = 0
                row["has_benign_missingness"] = True
                row["benign_missing_type"] = kind
                row["benign_missing_sensors"] = json.dumps(chosen_ch)
                row["benign_missing_fraction"] = float(np.mean(fracs))
                new_rows.append(row)

        # 4: Non-missing faults with additional benign missingness on a healthy channel
        fault_mask = (base_df["split"] == split_name) & (
            base_df["fault_type"].isin(NON_MISSING_FAULTS)
        )
        fault_indices = base_df.index[fault_mask].to_numpy()
        perm_fault = split_rng.permutation(fault_indices)
        n_fault_benign = round(0.25 * len(perm_fault))

        for idx in perm_fault[:n_fault_benign]:
            row = base_df.loc[idx].to_dict()
            orig_vid = str(row["variant_id"])
            cyc = int(row["parent_cycle_index"])
            m_row = meta_by_vid[orig_vid]
            ps4_zero = bool(row["ps4_native_zero"])
            waveforms = _reconstruct_cycle_waveforms(channel_data, m_row, scales, ps4_zero)

            healthy_chs = [ch for ch in PHYSICAL_CHANNELS if int(row[f"fault_mask_{ch}"]) == 0]
            vid = f"p08_fault_benign_{orig_vid}"
            v_seed = derive_variant_seed(
                split_name, "fault_with_benign_missing", cyc, vid, BASE_BENIGN_SEED
            )
            v_rng = np.random.default_rng(v_seed)
            benign_ch = str(v_rng.choice(healthy_chs))
            waveforms[benign_ch], frac = _inject_benign_missingness(
                waveforms[benign_ch], kind="random", rng=v_rng, frac_range=(0.03, 0.08)
            )

            row.update(_compute_row_features(waveforms))
            row["variant_id"] = vid
            row["scenario_name"] = "fault_with_benign_missing"
            row["has_benign_missingness"] = True
            row["benign_missing_type"] = "random"
            row["benign_missing_sensors"] = json.dumps([benign_ch])
            row["benign_missing_fraction"] = float(frac)
            # fault_type, severity, n_corrupted, corrupted_sensors, fault_mask_* remain unchanged
            new_rows.append(row)

    out_df = pd.concat([base_df, pd.DataFrame(new_rows)], ignore_index=True)

    # Strict validation checks
    fault_mask_cols = [f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]
    healthy_benign = out_df[
        out_df["scenario_name"].isin(
            ("benign_missing_samples", "benign_missing_interval", "benign_missing_random")
        )
    ]
    if int(healthy_benign[fault_mask_cols].to_numpy().sum()) != 0:
        raise AssertionError("CRITICAL: Benign missingness labeled as sensor fault!")
    if (healthy_benign["fault_type"] != "healthy").any():
        raise AssertionError("CRITICAL: Benign missingness healthy row has non-healthy fault_type!")
    if out_df["variant_id"].nunique() != len(out_df):
        raise AssertionError("Duplicate variant_id detected!")

    exp_dir.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_csv, index=False)
    out_sha = sha256_file(out_csv)

    metadata = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "phase": "P08",
        "base_benign_seed": BASE_BENIGN_SEED,
        "base_fault_seed": BASE_FAULT_SEED,
        "row_count": int(len(out_df)),
        "column_count": int(out_df.shape[1]),
        "base_rows_preserved": int(len(base_df)),
        "benign_rows_added": int(len(new_rows)),
        "scenario_split_counts": {
            f"{s}:{sc}": int(c)
            for (s, sc), c in out_df.groupby(["split", "scenario_name"]).size().items()
        },
        "generation_parameters": {
            "benign_missing_samples": {"clean_fraction": 0.15, "sensors": "1-2", "samples": "1-3"},
            "benign_missing_interval": {
                "clean_fraction": 0.25,
                "sensors": 1,
                "frac_range": [0.04, 0.12],
            },
            "benign_missing_random": {
                "clean_fraction": 0.25,
                "sensors": 1,
                "prob_range": [0.03, 0.10],
            },
            "fault_with_benign_missing": {
                "non_missing_fault_fraction": 0.25,
                "sensors": "1 healthy channel",
                "prob_range": [0.03, 0.08],
            },
        },
        "input_hashes_sha256": {
            "p02_benchmark": p02_sha,
            "synthetic_metadata": syn_meta_sha,
            "channel_scales_train": scales_sha,
            "raw_uci_hydraulic": raw_checksums,
        },
        "output_hash_sha256": out_sha,
    }
    out_meta.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Wrote {out_csv} ({len(out_df)} x {out_df.shape[1]}), sha256={out_sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
