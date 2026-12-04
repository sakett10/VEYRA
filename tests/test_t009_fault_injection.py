"""Tests for T009 synthetic sensor-fault simulation and leakage guards."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import EXCLUDED_VIRTUAL_CHANNELS, PHYSICAL_CHANNELS
from veyra.synthetic import (
    FAULT_TYPES,
    SEVERITY_TIERS,
    compute_train_channel_scales,
    derive_variant_seed,
    inject_fault_into_cycle,
)

SPLITS_DIR = Path(__file__).resolve().parents[1] / "data" / "splits"
SYN_DIR = Path(__file__).resolve().parents[1] / "data" / "synthetic"


def test_all_six_fault_types_on_deterministic_signal() -> None:
    sig = np.linspace(10.0, 20.0, 60, dtype=np.float64)
    for ftype in FAULT_TYPES:
        for sev in SEVERITY_TIERS:
            rng = np.random.default_rng(12345)
            out, meta = inject_fault_into_cycle(sig, ftype, sev, sigma_c=2.0, rng=rng)
            assert out.shape == sig.shape
            assert sig[0] == 10.0 and sig[-1] == 20.0  # input never mutated
            if ftype in ("missing_interval", "missing_random"):
                assert np.isnan(out).any()
            elif ftype == "frozen":
                s, e = meta["start_step"], meta["end_step"]
                assert np.all(out[s:e] == out[s])
            else:
                assert np.isfinite(out).all()
                assert not np.allclose(out, sig)


def test_ps4_native_zero_frozen_guard() -> None:
    zeros = np.zeros(6000, dtype=np.float64)
    rng = np.random.default_rng(42)
    with pytest.raises(ValueError, match="frozen"):
        inject_fault_into_cycle(zeros, "frozen", "mild", sigma_c=1.0, rng=rng, ps4_native_zero=True)


def test_train_scales_invariant_to_holdout_perturbation() -> None:
    manifest = pd.read_csv(SPLITS_DIR / "uci_hydraulic_split_manifest.csv")
    primary = manifest[manifest["assignment_id"] == "primary"].sort_values("cycle_index")
    rng = np.random.default_rng(99)
    fake_data = {ch: rng.normal(0.0, 1.0, size=(2205, 10)) for ch in PHYSICAL_CHANNELS}
    scales_a = compute_train_channel_scales(fake_data, manifest, assignment_id="primary")

    # Perturb val, test, and purged_from_training cycles heavily
    hold_or_purged = (primary["split"] != "train") | primary["purged_from_training"].astype(bool)
    idx = primary.loc[hold_or_purged, "cycle_index"].to_numpy()
    for ch in PHYSICAL_CHANNELS:
        fake_data[ch][idx] += 1000.0
    scales_b = compute_train_channel_scales(fake_data, manifest, assignment_id="primary")

    for ch in PHYSICAL_CHANNELS:
        assert np.isclose(scales_a[ch], scales_b[ch])


def test_split_isolated_seed_determinism() -> None:
    s1 = derive_variant_seed("val", "single_sensor_eval", 210, "val_0001")
    s2 = derive_variant_seed("val", "single_sensor_eval", 210, "val_0001")
    s3 = derive_variant_seed("test", "single_sensor_eval", 210, "val_0001")
    assert s1 == s2
    assert s1 != s3


def test_generated_synthetic_artifacts_integrity() -> None:
    bench_path = SYN_DIR / "synthetic_benchmark_14ch.csv"
    meta_path = SYN_DIR / "synthetic_metadata.csv"
    ep_path = SYN_DIR / "recovery_episodes.csv"
    assert bench_path.is_file()
    assert meta_path.is_file()
    assert ep_path.is_file()

    manifest = pd.read_csv(SPLITS_DIR / "uci_hydraulic_split_manifest.csv")
    primary = manifest[manifest["assignment_id"] == "primary"].set_index("cycle_index")

    bench = pd.read_csv(bench_path)
    assert bench["is_synthetic"].all()
    assert set(bench["split"]) == {"train", "val", "test"}
    # Every variant inherits parent group_id and split
    parent_idx = bench["parent_cycle_index"].to_numpy()
    assert (bench["group_id"].to_numpy() == primary.loc[parent_idx, "group_id"].to_numpy()).all()
    assert (bench["split"].to_numpy() == primary.loc[parent_idx, "split"].to_numpy()).all()

    # Virtual channels excluded
    for vch in EXCLUDED_VIRTUAL_CHANNELS:
        assert not any(col.startswith(f"{vch}_") for col in bench.columns)

    # Recovery episodes stay strictly inside single SW groups without purged/edge cycles
    ep = pd.read_csv(ep_path)
    assert ep["is_synthetic"].all()
    ep_parents = ep["parent_cycle_index"].to_numpy()
    assert not primary.loc[ep_parents, "edge"].astype(bool).any()
    assert not primary.loc[ep_parents, "purged_from_training"].astype(bool).any()
    assert ep.groupby("episode_id")["group_id"].nunique().max() == 1
