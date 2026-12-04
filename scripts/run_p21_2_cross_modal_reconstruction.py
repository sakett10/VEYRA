#!/usr/bin/env python
"""P21.2: Controlled cross-modal reconstruction validation on clean held-out cycles."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.models.reconstruction import (  # noqa: E402
    CrossSensorHGBReconstructor,
    MedianImputerReconstructor,
)
from veyra.reliability.heteroscedastic_uncertainty import (  # noqa: E402
    HeteroscedasticConformalEstimator,
)

SEED = 20261201

MODALITY_MAP: dict[str, str] = {
    "PS1": "pressure",
    "PS2": "pressure",
    "PS3": "pressure",
    "PS4": "pressure",
    "PS5": "pressure",
    "PS6": "pressure",
    "TS1": "temperature",
    "TS2": "temperature",
    "TS3": "temperature",
    "TS4": "temperature",
    "FS1": "flow",
    "FS2": "flow",
    "VS1": "vibration",
    "EPS1": "power",
}

TARGET_SENSORS = ("PS1", "PS2", "TS1", "TS2", "FS1", "FS2", "VS1", "EPS1")


def _mask_channels(df: pd.DataFrame, channels_to_mask: list[str]) -> pd.DataFrame:
    out = df.copy()
    for ch in channels_to_mask:
        cols = [f"{ch}_{suf}" for suf in CYCLE_FEATURE_SUFFIXES]
        out[cols] = np.nan
    return out


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    proc_dir = ROOT / "data" / "processed"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(syn_dir / "synthetic_benchmark_14ch.csv")
    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))

    train_df = df[df["split"] == "train"].copy()
    train_healthy = train_df[train_df["fault_type"] == "healthy"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_clean = df[(df["split"] == "test") & (df["fault_type"] == "healthy")].copy()

    med_rec = MedianImputerReconstructor().fit(train_healthy)
    hgb_rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)
    het = HeteroscedasticConformalEstimator(
        alpha=0.10, min_healthy_sensors=8, abstain_width_ratio=0.45, random_state=SEED
    )
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(hgb_rec, val_df, clean_df, scales)

    rows: list[dict] = []
    for target in TARGET_SENSORS:
        mod = MODALITY_MAP[target]
        same_mod = [c for c in PHYSICAL_CHANNELS if MODALITY_MAP[c] == mod and c != target]
        diff_mod = [c for c in PHYSICAL_CHANNELS if MODALITY_MAP[c] != mod]
        y_true = test_clean[f"{target}_mean"].to_numpy(dtype=np.float64)
        sigma = max(float(scales[target]), 1e-12)

        scenarios = [
            ("MedianBaseline", [c for c in PHYSICAL_CHANNELS if c != target], med_rec),
            ("WithinModalityOnly", [target] + diff_mod, hgb_rec),
            ("CrossModalOnly", [target] + same_mod, hgb_rec),
            ("AllOther13Sensors", [target], hgb_rec),
        ]

        for scen_name, masked_chs, model in scenarios:
            if scen_name == "WithinModalityOnly" and not same_mod:
                continue  # Single-channel modality (VS1, EPS1) has no within-modality neighbors
            masked_df = _mask_channels(test_clean, masked_chs)
            avail_chs = [c for c in PHYSICAL_CHANNELS if c not in masked_chs and c != target]
            y_pred = model.predict_channel(masked_df, target)
            mae = float(mean_absolute_error(y_true, y_pred))
            rmse = float(root_mean_squared_error(y_true, y_pred))
            norm_mae = float(mae / sigma)

            if isinstance(model, CrossSensorHGBReconstructor):
                n_h = np.full(len(test_clean), len(avail_chs), dtype=np.int64)
                iv = het.predict_intervals(y_pred, target, n_h, feature_df=masked_df)
                cov = float(np.mean((y_true >= iv["lower"]) & (y_true <= iv["upper"])))
                mean_w = float(np.mean(iv["width"]))
                abst = float(np.mean(iv["abstain"]))
            else:
                cov, mean_w, abst = float("nan"), float("nan"), float("nan")

            rows.append(
                {
                    "target_sensor": target,
                    "modality": mod,
                    "scenario": scen_name,
                    "n_available_evidence": len(avail_chs),
                    "n_obs": len(y_true),
                    "mae": mae,
                    "rmse": rmse,
                    "norm_mae": norm_mae,
                    "coverage": cov,
                    "mean_width": mean_w,
                    "abstention_rate": abst,
                }
            )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(out_dir / "p21_2_cross_modal_reconstruction.csv", index=False)
    print(out_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
