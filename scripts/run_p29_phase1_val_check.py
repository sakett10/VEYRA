"""P29 Phase 1 val-only verification of freeze/clipping guard and conformal cell counts."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.ra_egcr.regime import SENSOR_MODALITY  # noqa: E402


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    benign_df = pd.read_csv(
        ROOT / "data" / "experimental" / "benign_missingness_benchmark_154f.csv"
    )
    train_h = df[(df["split"] == "train") & (df["fault_type"] == "healthy")]
    val_df = df[df["split"] == "val"]
    val_h = val_df[val_df["fault_type"] == "healthy"]
    benign_val_h = benign_df[(benign_df["split"] == "val") & (benign_df["fault_type"] == "healthy")]

    std_min = {ch: float(train_h[f"{ch}_std"].min()) for ch in PHYSICAL_CHANNELS}
    rng_min = {
        ch: float((train_h[f"{ch}_max"] - train_h[f"{ch}_min"]).min()) for ch in PHYSICAL_CHANNELS
    }

    def eval_low_var(sub: pd.DataFrame) -> dict[str, float]:
        fp = 0
        total = 0
        for ch in PHYSICAL_CHANNELS:
            if std_min[ch] <= 1e-4:
                continue
            s = sub[f"{ch}_std"].to_numpy(dtype=np.float64)
            r = (sub[f"{ch}_max"] - sub[f"{ch}_min"]).to_numpy(dtype=np.float64)
            xm_cols = [
                f"{c}_std" for c in PHYSICAL_CHANNELS if SENSOR_MODALITY[c] != SENSOR_MODALITY[ch]
            ]
            xm_active = (sub[xm_cols].to_numpy(dtype=np.float64) > 1e-6).any(axis=1)
            flagged = (
                np.isfinite(s)
                & np.isfinite(r)
                & xm_active
                & (s < 0.50 * std_min[ch])
                & (r < 0.50 * rng_min[ch])
            )
            fp += int(flagged.sum())
            total += len(sub)
        return {"flagged": fp, "total": total, "rate": fp / max(total, 1)}

    print("val_h:", eval_low_var(val_h))
    print("benign_val_h:", eval_low_var(benign_val_h))

    # Also check val_frozen recall on frozen channels
    val_frz = val_df[val_df["fault_type"] == "frozen"]
    frz_hits, frz_tot = 0, 0
    for ch in PHYSICAL_CHANNELS:
        if std_min[ch] <= 1e-4:
            continue
        m = val_frz[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not m.any():
            continue
        sub = val_frz.loc[m]
        s = sub[f"{ch}_std"].to_numpy(dtype=np.float64)
        r = (sub[f"{ch}_max"] - sub[f"{ch}_min"]).to_numpy(dtype=np.float64)
        xm_cols = [
            f"{c}_std" for c in PHYSICAL_CHANNELS if SENSOR_MODALITY[c] != SENSOR_MODALITY[ch]
        ]
        xm_active = (sub[xm_cols].to_numpy(dtype=np.float64) > 1e-6).any(axis=1)
        flagged = (
            np.isfinite(s)
            & np.isfinite(r)
            & xm_active
            & (s < 0.50 * std_min[ch])
            & (r < 0.50 * rng_min[ch])
        )
        frz_hits += int(flagged.sum())
        frz_tot += int(m.sum())
    print("val_frozen recall (non-PS4):", frz_hits, "/", frz_tot, "=", frz_hits / max(frz_tot, 1))


if __name__ == "__main__":
    main()
