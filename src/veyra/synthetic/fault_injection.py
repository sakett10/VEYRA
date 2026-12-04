"""Reproducible synthetic sensor-failure injection (T007/T009)."""

from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import compute_cycle_features_for_channel

BASE_FAULT_SEED = 20261201

FAULT_TYPES: tuple[str, ...] = (
    "missing_interval",
    "missing_random",
    "frozen",
    "noise",
    "drift",
    "bias",
)

SEVERITY_TIERS: tuple[str, ...] = ("mild", "moderate", "severe")

_SEVERITY_PARAMS: dict[str, dict[str, float]] = {
    "missing_interval": {"mild": 0.10, "moderate": 0.30, "severe": 0.60},
    "missing_random": {"mild": 0.10, "moderate": 0.30, "severe": 0.50},
    "frozen": {"mild": 0.25, "moderate": 0.50, "severe": 1.00},
    "noise": {"mild": 0.25, "moderate": 0.75, "severe": 1.50},
    "drift": {"mild": 0.50, "moderate": 1.50, "severe": 3.00},
    "bias": {"mild": 0.50, "moderate": 1.50, "severe": 3.00},
}


def derive_variant_seed(
    split: str,
    scenario_name: str,
    cycle_index: int,
    variant_id: str,
    base_seed: int = BASE_FAULT_SEED,
) -> int:
    """Derive a split-isolated deterministic 64-bit integer seed."""
    payload = f"{base_seed}:{split}:{scenario_name}:{cycle_index}:{variant_id}".encode()
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], "little")


def compute_train_channel_scales(
    channel_data: dict[str, np.ndarray],
    manifest_df: pd.DataFrame,
    assignment_id: str = "primary",
) -> dict[str, float]:
    """Compute group-balanced per-channel std on non-purged training cycles only."""
    sub = manifest_df[
        (manifest_df["assignment_id"] == assignment_id)
        & (manifest_df["split"] == "train")
        & (~manifest_df["purged_from_training"].astype(bool))
    ]
    if sub.empty:
        raise ValueError(f"No non-purged training cycles found for {assignment_id!r}")

    train_idx = sub["cycle_index"].to_numpy(dtype=np.int64)
    group_ids = sub["group_id"].to_numpy(dtype=np.int64)
    unique_groups, counts = np.unique(group_ids, return_counts=True)
    # Weight each cycle inversely by its group size so 210-cycle CS groups do not dominate
    weight_map = {int(g): 1.0 / float(c) for g, c in zip(unique_groups, counts, strict=True)}
    weights = np.array([weight_map[int(g)] for g in group_ids], dtype=np.float64)
    weights /= weights.sum()

    scales: dict[str, float] = {}
    for ch in PHYSICAL_CHANNELS:
        arr = channel_data[ch][train_idx]
        cycle_means = arr.mean(axis=1)
        cycle_vars = arr.var(axis=1)
        w_mean = float(np.sum(weights * cycle_means))
        # Total variance = within-cycle variance + between-cycle variance (group-balanced)
        total_var = float(np.sum(weights * (cycle_vars + (cycle_means - w_mean) ** 2)))
        scales[ch] = float(np.sqrt(max(total_var, 1e-12)))
    return scales


def inject_fault_into_cycle(
    signal_1d: np.ndarray,
    fault_type: str,
    severity: str,
    sigma_c: float,
    rng: np.random.Generator,
    ps4_native_zero: bool = False,
) -> tuple[np.ndarray, dict]:
    """Inject a single synthetic fault into a 1D cycle waveform without modifying input."""
    if fault_type not in FAULT_TYPES:
        raise ValueError(f"Unsupported fault_type {fault_type!r}")
    if severity not in SEVERITY_TIERS:
        raise ValueError(f"Unsupported severity {severity!r}")
    if fault_type == "frozen" and ps4_native_zero:
        raise ValueError("Cannot inject 'frozen' fault onto natively all-zero PS4 cycle.")

    out = np.array(signal_1d, dtype=np.float64, copy=True)
    if out.ndim != 1 or out.size < 1:
        raise ValueError(f"Expected non-empty 1D signal, got shape {out.shape}.")
    if np.isinf(out).any():
        raise ValueError("Input signal_1d contains +/-inf values.")
    if not np.isfinite(sigma_c) or sigma_c < 0.0:
        raise ValueError(f"sigma_c must be finite and >= 0, got {sigma_c!r}.")
    n_samples = out.shape[0]
    param = _SEVERITY_PARAMS[fault_type][severity]

    if fault_type == "missing_interval":
        length = max(1, round(param * n_samples))
        start = int(rng.integers(0, max(1, n_samples - length + 1)))
        end = start + length
        out[start:end] = np.nan
        meta = {"start_step": start, "end_step": end, "missing_fraction": param}
        return out, meta

    if fault_type == "missing_random":
        mask = rng.random(n_samples) < param
        if not mask.any():
            mask[int(rng.integers(0, n_samples))] = True
        out[mask] = np.nan
        meta = {
            "start_step": 0,
            "end_step": n_samples,
            "missing_prob": param,
            "n_missing": int(mask.sum()),
        }
        return out, meta

    if fault_type == "frozen":
        length = max(1, round(param * n_samples))
        start = int(rng.integers(0, max(1, n_samples - length + 1)))
        end = start + length
        held_val = float(out[start])
        out[start:end] = held_val
        meta = {
            "start_step": start,
            "end_step": end,
            "duration_fraction": param,
            "frozen_value": held_val,
        }
        return out, meta

    if fault_type == "noise":
        noise_std = param * sigma_c
        out = out + rng.normal(0.0, noise_std, size=n_samples)
        meta = {
            "start_step": 0,
            "end_step": n_samples,
            "alpha": param,
            "sigma_c": sigma_c,
            "noise_std": noise_std,
        }
        return out, meta

    if fault_type == "drift":
        sign = int(rng.choice([-1, 1]))
        length = n_samples
        ramp = np.linspace(0.0, 1.0, length, dtype=np.float64)
        out = out + sign * param * sigma_c * ramp
        meta = {
            "start_step": 0,
            "end_step": n_samples,
            "delta_sigma": param,
            "sigma_c": sigma_c,
            "sign": sign,
        }
        return out, meta

    # fault_type == "bias"
    sign = int(rng.choice([-1, 1]))
    offset = sign * param * sigma_c
    out = out + offset
    meta = {
        "start_step": 0,
        "end_step": n_samples,
        "beta_sigma": param,
        "sigma_c": sigma_c,
        "sign": sign,
        "offset": offset,
    }
    return out, meta


def generate_synthetic_variants(
    channel_data: dict[str, np.ndarray],
    clean_features_df: pd.DataFrame,
    manifest_df: pd.DataFrame,
    channel_scales: dict[str, float],
    assignment_id: str = "primary",
    n_single_per_split: dict[str, int] | None = None,
    n_multi_per_split: dict[str, int] | None = None,
    base_seed: int = BASE_FAULT_SEED,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate deterministic post-split synthetic fault variants and clean controls.

    Returns (benchmark_df, metadata_df) where benchmark_df contains 14-channel summary
    features, binary fault_mask_<ch> labels, native condition labels (unchanged), and
    split/group provenance.
    """
    if n_single_per_split is None:
        n_single_per_split = {"train": 900, "val": 360, "test": 360}
    if n_multi_per_split is None:
        n_multi_per_split = {"train": 240, "val": 120, "test": 120}

    sub_manifest = (
        manifest_df[manifest_df["assignment_id"] == assignment_id]
        .sort_values("cycle_index")
        .set_index("cycle_index")
    )
    clean_indexed = clean_features_df.set_index("cycle_index")

    bench_rows: list[dict] = []
    meta_rows: list[dict] = []

    for split_name in ("train", "val", "test"):
        split_mask = sub_manifest["split"] == split_name
        if split_name == "train":
            split_mask = split_mask & (~sub_manifest["purged_from_training"].astype(bool))
        eligible_cycles = sub_manifest.index[split_mask].to_numpy(dtype=np.int64)

        split_rng = np.random.default_rng(
            derive_variant_seed(split_name, "selector", 0, "pool", base_seed=base_seed)
        )

        # 1. Clean control rows (all eligible cycles in split)
        for cyc in eligible_cycles:
            row_meta = sub_manifest.loc[cyc]
            vid = f"{split_name}_clean_{cyc:04d}"
            feat_dict = clean_indexed.loc[cyc].to_dict()
            row = {
                "variant_id": vid,
                "parent_cycle_index": int(cyc),
                "group_id": int(row_meta["group_id"]),
                "split": split_name,
                "is_synthetic": True,
                "scenario_name": "clean_control",
                "fault_type": "healthy",
                "severity": "none",
                "n_corrupted": 0,
                "corrupted_sensors": "",
                "edge": bool(row_meta["edge"]),
                "ps4_native_zero": bool(row_meta["ps4_native_zero"]),
                "cooler": int(row_meta["cooler"]),
                "valve": int(row_meta["valve"]),
                "pump": int(row_meta["pump"]),
                "accumulator": int(row_meta["accumulator"]),
                "stable": int(row_meta["stable"]),
            }
            for ch in PHYSICAL_CHANNELS:
                row[f"fault_mask_{ch}"] = 0
            row.update(feat_dict)
            bench_rows.append(row)
            meta_rows.append(
                {
                    "variant_id": vid,
                    "parent_cycle_index": int(cyc),
                    "group_id": int(row_meta["group_id"]),
                    "split": split_name,
                    "is_synthetic": True,
                    "scenario_name": "clean_control",
                    "corrupted_sensors": "[]",
                    "fault_type": "healthy",
                    "severity": "none",
                    "start_step": 0,
                    "end_step": 0,
                    "params_json": "{}",
                    "seed": 0,
                }
            )

        # 2. Single-sensor and multi-sensor synthetic fault variants
        plan = [
            ("single_sensor_eval", n_single_per_split[split_name], 1),
            ("multi_sensor_stress", n_multi_per_split[split_name], None),
        ]
        for scenario_name, n_variants, fixed_k in plan:
            for idx in range(n_variants):
                cyc = int(split_rng.choice(eligible_cycles))
                row_meta = sub_manifest.loc[cyc]
                ps4_zero = bool(row_meta["ps4_native_zero"])
                fault_type = str(FAULT_TYPES[idx % len(FAULT_TYPES)])
                severity = str(SEVERITY_TIERS[(idx // len(FAULT_TYPES)) % len(SEVERITY_TIERS)])
                k = fixed_k if fixed_k is not None else int(split_rng.choice([2, 3]))

                candidate_channels = [
                    ch
                    for ch in PHYSICAL_CHANNELS
                    if not (ch == "PS4" and ps4_zero and fault_type == "frozen")
                ]
                chosen = split_rng.choice(candidate_channels, size=k, replace=False).tolist()
                vid = f"{split_name}_{scenario_name}_{idx:04d}"
                v_seed = derive_variant_seed(
                    split_name, scenario_name, cyc, vid, base_seed=base_seed
                )
                v_rng = np.random.default_rng(v_seed)

                feat_dict = clean_indexed.loc[cyc].to_dict()
                params_per_sensor: dict[str, dict] = {}
                for ch in chosen:
                    corrupted_sig, meta = inject_fault_into_cycle(
                        channel_data[ch][cyc],
                        fault_type=fault_type,
                        severity=severity,
                        sigma_c=channel_scales[ch],
                        rng=v_rng,
                        ps4_native_zero=(ch == "PS4" and ps4_zero),
                    )
                    ch_feats = compute_cycle_features_for_channel(
                        corrupted_sig.reshape(1, -1), ch
                    ).iloc[0]
                    for col_name, val in ch_feats.items():
                        feat_dict[col_name] = float(val) if np.isfinite(val) else np.nan
                    params_per_sensor[ch] = meta

                row = {
                    "variant_id": vid,
                    "parent_cycle_index": cyc,
                    "group_id": int(row_meta["group_id"]),
                    "split": split_name,
                    "is_synthetic": True,
                    "scenario_name": scenario_name,
                    "fault_type": fault_type,
                    "severity": severity,
                    "n_corrupted": k,
                    "corrupted_sensors": ",".join(chosen),
                    "edge": bool(row_meta["edge"]),
                    "ps4_native_zero": ps4_zero,
                    "cooler": int(row_meta["cooler"]),
                    "valve": int(row_meta["valve"]),
                    "pump": int(row_meta["pump"]),
                    "accumulator": int(row_meta["accumulator"]),
                    "stable": int(row_meta["stable"]),
                }
                chosen_set = set(chosen)
                for ch in PHYSICAL_CHANNELS:
                    row[f"fault_mask_{ch}"] = int(ch in chosen_set)
                row.update(feat_dict)
                bench_rows.append(row)

                first_meta = params_per_sensor[chosen[0]]
                meta_rows.append(
                    {
                        "variant_id": vid,
                        "parent_cycle_index": cyc,
                        "group_id": int(row_meta["group_id"]),
                        "split": split_name,
                        "is_synthetic": True,
                        "scenario_name": scenario_name,
                        "corrupted_sensors": json.dumps(chosen),
                        "fault_type": fault_type,
                        "severity": severity,
                        "start_step": int(first_meta["start_step"]),
                        "end_step": int(first_meta["end_step"]),
                        "params_json": json.dumps(params_per_sensor),
                        "seed": v_seed,
                    }
                )

    return pd.DataFrame(bench_rows), pd.DataFrame(meta_rows)


def generate_recovery_episodes(
    channel_data: dict[str, np.ndarray],
    clean_features_df: pd.DataFrame,
    manifest_df: pd.DataFrame,
    channel_scales: dict[str, float],
    assignment_id: str = "primary",
    base_seed: int = BASE_FAULT_SEED,
) -> pd.DataFrame:
    """Generate multi-cycle recovery episodes strictly inside single interior SW groups.

    Produces both genuine recovery (fault -> healthy) and false/intermittent recovery
    (fault -> brief healthy -> persistent bias/noise) sequences for T016/T019.
    """
    sub = manifest_df[manifest_df["assignment_id"] == assignment_id].sort_values("cycle_index")
    clean_indexed = clean_features_df.set_index("cycle_index")
    rows: list[dict] = []

    for split_name in ("val", "test"):
        interior = sub[
            (sub["split"] == split_name)
            & (sub["group_type"] == "SW")
            & (~sub["edge"].astype(bool))
            & (~sub["purged_from_training"].astype(bool))
        ]
        # Pick 4 SW groups per holdout split for recovery episodes
        gids = sorted(interior["group_id"].unique().tolist())[:4]
        for ep_idx, gid in enumerate(gids):
            g_cycles = (
                interior[interior["group_id"] == gid]
                .sort_values("cycle_index")["cycle_index"]
                .to_numpy(dtype=np.int64)
            )
            if len(g_cycles) < 16:
                continue
            ep_cycles = g_cycles[:16]
            sensor = ("TS2", "PS5", "FS1", "TS3")[ep_idx % 4]
            recovery_mode = "genuine" if ep_idx % 2 == 0 else "false_intermittent"
            ep_id = f"{split_name}_ep_{gid:02d}_{sensor}_{recovery_mode}"
            ep_seed = derive_variant_seed(
                split_name, "recovery_episode", int(ep_cycles[0]), ep_id, base_seed=base_seed
            )
            rng = np.random.default_rng(ep_seed)

            for step_t, cyc in enumerate(ep_cycles):
                # Phases: 0..2 healthy baseline, 3..8 faulted, 9..15 recovery test
                if step_t < 3:
                    is_faulted = False
                    ftype = "healthy"
                elif step_t < 9:
                    is_faulted = True
                    ftype = "bias" if ep_idx % 2 == 0 else "noise"
                elif recovery_mode == "genuine":
                    is_faulted = False
                    ftype = "healthy"
                else:
                    # Brief 2-cycle lull (9, 10), then relapse (11..15)
                    is_faulted = step_t >= 11
                    ftype = "bias" if is_faulted else "healthy"

                feat_dict = clean_indexed.loc[int(cyc)].to_dict()
                if is_faulted:
                    sig, _ = inject_fault_into_cycle(
                        channel_data[sensor][int(cyc)],
                        fault_type=ftype,
                        severity="moderate",
                        sigma_c=channel_scales[sensor],
                        rng=rng,
                    )
                    ch_feats = compute_cycle_features_for_channel(
                        sig.reshape(1, -1), sensor
                    ).iloc[0]
                    for col_name, val in ch_feats.items():
                        feat_dict[col_name] = float(val)

                row = {
                    "episode_id": ep_id,
                    "episode_step": step_t,
                    "parent_cycle_index": int(cyc),
                    "group_id": int(gid),
                    "split": split_name,
                    "is_synthetic": True,
                    "target_sensor": sensor,
                    "recovery_mode": recovery_mode,
                    "true_fault_active": int(is_faulted),
                    "fault_type": ftype,
                    "seed": ep_seed,
                }
                row.update(feat_dict)
                rows.append(row)

    return pd.DataFrame(rows)
