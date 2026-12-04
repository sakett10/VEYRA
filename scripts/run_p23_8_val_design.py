"""P23.8 train/val-only design check for FS1 noise detection and sensor-specific width gates."""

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

OUT_DIR = ROOT / "experiments" / "results" / "p23_8"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    benign_df = pd.read_csv(ROOT / "data" / "experimental" / "benign_missingness_benchmark_154f.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_h = df[(df["split"] == "train") & (df["fault_type"] == "healthy")]
    val_h = df[(df["split"] == "val") & (df["fault_type"] == "healthy")]
    benign_val_h = benign_df[(benign_df["split"] == "val") & (benign_df["fault_type"] == "healthy")]

    rows = []
    for ch in PHYSICAL_CHANNELS:
        tr_s = train_h[f"{ch}_std"].dropna().to_numpy()
        va_s = val_h[f"{ch}_std"].dropna().to_numpy()
        bv_s = benign_val_h[f"{ch}_std"].dropna().to_numpy()
        tr_hd = train_h[f"{ch}_half_delta"].dropna().to_numpy()
        # Check std / sigma and std_max_ratio
        rows.append(
            {
                "sensor": ch,
                "sigma": float(scales[ch]),
                "train_std_q50": float(np.median(tr_s)),
                "train_std_q99": float(np.quantile(tr_s, 0.99)),
                "train_std_max": float(np.max(tr_s)),
                "val_h_std_max": float(np.max(va_s)),
                "benign_val_h_std_max": float(np.max(bv_s)),
                "train_std_max_plus_1sigma": float(np.max(tr_s) + scales[ch]),
                "frac_val_h_gt_max_plus_1sigma": float((va_s > np.max(tr_s) + scales[ch]).mean()),
                "frac_benign_val_h_gt_max_plus_1sigma": float((bv_s > np.max(tr_s) + scales[ch]).mean()),
                "train_hd_abs_q99": float(np.quantile(np.abs(tr_hd), 0.99)),
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(OUT_DIR / "train_val_std_bounds.csv", index=False)
    print(out[["sensor", "sigma", "train_std_max", "val_h_std_max", "benign_val_h_std_max", "frac_val_h_gt_max_plus_1sigma", "frac_benign_val_h_gt_max_plus_1sigma"]].to_string(index=False))


if __name__ == "__main__":
    main()
