"""P29 Phase 1 train/val-only diagnostics for freeze, clipping, and conformal coverage."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p29"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_h = df[(df["split"] == "train") & (df["fault_type"] == "healthy")]
    val_h = df[(df["split"] == "val") & (df["fault_type"] == "healthy")]
    val_frozen = df[(df["split"] == "val") & (df["fault_type"] == "frozen")]

    rows = []
    for ch in PHYSICAL_CHANNELS:
        tr_s = train_h[f"{ch}_std"].dropna().to_numpy()
        va_s = val_h[f"{ch}_std"].dropna().to_numpy()
        tr_rng = (train_h[f"{ch}_max"] - train_h[f"{ch}_min"]).dropna().to_numpy()
        va_rng = (val_h[f"{ch}_max"] - val_h[f"{ch}_min"]).dropna().to_numpy()
        tr_hd = np.abs(train_h[f"{ch}_half_delta"].dropna().to_numpy())

        # Per-regime min std on train_h
        reg_mins = {int(g): float(grp[f"{ch}_std"].min()) for g, grp in train_h.groupby("cooler")}
        rows.append(
            {
                "sensor": ch,
                "sigma": float(scales[ch]),
                "train_std_min": float(np.min(tr_s)),
                "train_std_q01": float(np.quantile(tr_s, 0.01)),
                "train_std_q05": float(np.quantile(tr_s, 0.05)),
                "val_h_std_min": float(np.min(va_s)),
                "train_rng_min": float(np.min(tr_rng)),
                "val_h_rng_min": float(np.min(va_rng)),
                "train_hd_min": float(np.min(tr_hd)),
                "frac_train_h_zero_std": float((tr_s <= 1e-9).mean()),
                "frac_val_h_zero_std": float((va_s <= 1e-9).mean()),
                "reg_min_std_3": reg_mins.get(3, float("nan")),
                "reg_min_std_20": reg_mins.get(20, float("nan")),
                "reg_min_std_100": reg_mins.get(100, float("nan")),
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(OUT_DIR / "phase1_train_val_low_var_bounds.csv", index=False)
    print(
        out[
            [
                "sensor",
                "train_std_min",
                "train_std_q01",
                "val_h_std_min",
                "frac_train_h_zero_std",
                "frac_val_h_zero_std",
            ]
        ].to_string(index=False)
    )
    print("\nval_frozen count:", len(val_frozen))


if __name__ == "__main__":
    main()
