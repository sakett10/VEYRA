#!/usr/bin/env python
"""P21.3: Simultaneous multi-sensor failure stress validation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import (  # noqa: E402
    CYCLE_FEATURE_SUFFIXES,
    compute_cycle_features_for_channel,
    load_physical_channels,
)
from veyra.experimental.missingness_features import (  # noqa: E402
    MISSINGNESS_FEATURE_NAMES,
    extract_missingness_features,
)
from veyra.synthetic.fault_injection import inject_fault_into_cycle  # noqa: E402
from veyra.unified_pipeline import DecisionState, UnifiedVeyraPipeline  # noqa: E402

SEED = 20261201
FAULT_MASK_COLS = [f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]


def _build_multi_fault_df(
    base_clean: pd.DataFrame,
    channel_data: dict[str, np.ndarray],
    scales: dict[str, float],
    fault_spec: dict[str, tuple[str, str]],
    seed_offset: int,
) -> pd.DataFrame:
    df = base_clean.copy().reset_index(drop=True)
    rng = np.random.default_rng(SEED + seed_offset)
    for ch in PHYSICAL_CHANNELS:
        df[f"fault_mask_{ch}"] = 0
        for m in MISSINGNESS_FEATURE_NAMES:
            df[f"{ch}_{m}"] = 0.0

    for row_i in range(len(df)):
        cyc = int(df.loc[row_i, "parent_cycle_index"])
        ps4_zero = bool(df.loc[row_i, "ps4_native_zero"])
        for ch, (ftype, sev) in fault_spec.items():
            raw_sig = channel_data[ch][cyc]
            corrupted, _ = inject_fault_into_cycle(
                raw_sig,
                fault_type=ftype,
                severity=sev,
                sigma_c=float(scales[ch]),
                rng=rng,
                ps4_native_zero=(ps4_zero and ch == "PS4"),
            )
            st = compute_cycle_features_for_channel(corrupted.reshape(1, -1), ch)
            for suf in CYCLE_FEATURE_SUFFIXES:
                df.loc[row_i, f"{ch}_{suf}"] = float(st[f"{ch}_{suf}"].iloc[0])
            ms = extract_missingness_features(corrupted)
            for m in MISSINGNESS_FEATURE_NAMES:
                df.loc[row_i, f"{ch}_{m}"] = float(ms[m])
            df.loc[row_i, f"fault_mask_{ch}"] = 1
    return df


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    exp_dir = ROOT / "data" / "experimental"
    proc_dir = ROOT / "data" / "processed"
    raw_dir = ROOT / "data" / "raw" / "uci_hydraulic_447"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(exp_dir / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))
    channel_data = load_physical_channels(raw_dir)

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_clean = df[(df["split"] == "test") & (df["fault_type"] == "healthy")].copy()

    pipe = UnifiedVeyraPipeline(
        channel_scales=scales,
        random_state=SEED,
        alpha=0.10,
        min_healthy_sensors=8,
        abstain_width_ratio=0.45,
        use_consistency_detector=True,
        cv_splits=2,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)

    scenarios: dict[str, dict[str, tuple[str, str]]] = {
        "clean_control": {},
        "two_pressure_missing": {
            "PS1": ("missing_interval", "moderate"),
            "PS2": ("missing_interval", "moderate"),
        },
        "pressure_temp_missing": {
            "PS1": ("missing_interval", "moderate"),
            "TS1": ("missing_interval", "moderate"),
        },
        "flow_vibration_missing": {
            "FS1": ("missing_interval", "moderate"),
            "VS1": ("missing_interval", "moderate"),
        },
        "four_modality_missing": {
            "PS1": ("missing_interval", "moderate"),
            "TS1": ("missing_interval", "moderate"),
            "FS1": ("missing_interval", "moderate"),
            "VS1": ("missing_interval", "moderate"),
        },
        "missing_plus_noise_drift": {
            "PS1": ("missing_interval", "moderate"),
            "TS2": ("noise", "moderate"),
            "FS1": ("drift", "moderate"),
        },
        "insufficient_evidence_8_missing": {
            ch: ("missing_interval", "moderate")
            for ch in ("PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "TS1", "TS2")
        },
    }

    rows: list[dict] = []
    clean_idx = clean_df.set_index("cycle_index")
    for s_idx, (sname, spec) in enumerate(scenarios.items()):
        sdf = _build_multi_fault_df(
            test_clean, channel_data, scales, spec, seed_offset=1000 + s_idx
        )
        res = pipe.run(sdf, include_provenance=False)

        yt = sdf[FAULT_MASK_COLS].to_numpy(dtype=np.int64)
        yp = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
        fault_f1 = float(f1_score(yt.ravel(), yp.ravel(), zero_division=0))
        rec = (
            float(recall_score(yt.ravel(), yp.ravel(), zero_division=0))
            if yt.sum() > 0
            else float("nan")
        )
        far = float(yp[yt == 0].mean()) if (yt == 0).any() else float("nan")

        norm_errs = []
        rej_flags = []
        faulty_rels = []
        healthy_rels = []
        p_idx = sdf["parent_cycle_index"].to_numpy(dtype=np.int64)
        for ch_i, ch in enumerate(PHYSICAL_CHANNELS):
            is_f = yt[:, ch_i] == 1
            if is_f.any():
                y_true = clean_idx.loc[p_idx[is_f], f"{ch}_mean"].to_numpy(dtype=np.float64)
                y_rec = res.reconstructed_means.loc[sdf.index[is_f], ch].to_numpy(dtype=np.float64)
                norm_errs.append(np.abs(y_true - y_rec) / max(float(scales[ch]), 1e-12))
                st = res.sensor_decision_states.loc[sdf.index[is_f], ch].to_numpy()
                rej_flags.append(st == str(DecisionState.RECONSTRUCTION_REJECTED))
                faulty_rels.append(res.reliability_scores.loc[sdf.index[is_f], ch].to_numpy())
            if (~is_f).any():
                healthy_rels.append(res.reliability_scores.loc[sdf.index[~is_f], ch].to_numpy())

        rows.append(
            {
                "scenario": sname,
                "n_faulty_channels": len(spec),
                "fault_f1": fault_f1,
                "recall": rec,
                "healthy_far": far,
                "mean_norm_mae": (
                    float(np.mean(np.concatenate(norm_errs))) if norm_errs else float("nan")
                ),
                "rejection_rate": (
                    float(np.mean(np.concatenate(rej_flags))) if rej_flags else float("nan")
                ),
                "faulty_mean_rel": (
                    float(np.mean(np.concatenate(faulty_rels))) if faulty_rels else float("nan")
                ),
                "healthy_mean_rel": (
                    float(np.mean(np.concatenate(healthy_rels))) if healthy_rels else float("nan")
                ),
                "fused_nan_count": int(np.isnan(res.fused_means.to_numpy()).sum()),
            }
        )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(out_dir / "p21_3_multi_fault_validation.csv", index=False)
    print(out_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
