#!/usr/bin/env python
"""P21.1: Deep investigation of conformal under-coverage (group_id=9, TS2, PS1)."""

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
from veyra.models.reconstruction import (  # noqa: E402
    CrossSensorHGBReconstructor,
    mask_faulty_channels,
)
from veyra.reliability.heteroscedastic_uncertainty import (  # noqa: E402
    HeteroscedasticConformalEstimator,
)
from veyra.reliability.uncertainty import ConformalUncertaintyEstimator  # noqa: E402

SEED = 20261201
ALPHA = 0.10


def _collect_records(
    split_name: str,
    df_sub: pd.DataFrame,
    clean_df: pd.DataFrame,
    rec: CrossSensorHGBReconstructor,
    homo: ConformalUncertaintyEstimator,
    het: HeteroscedasticConformalEstimator,
    scales: dict[str, float],
) -> pd.DataFrame:
    clean_idx = clean_df.set_index("cycle_index")
    parent_idx = df_sub["parent_cycle_index"].to_numpy(dtype=np.int64)
    mask_df = pd.DataFrame(
        {ch: df_sub[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
        index=df_sub.index,
    )
    masked_inputs = mask_faulty_channels(df_sub, mask_df)
    n_healthy = (len(PHYSICAL_CHANNELS) - mask_df.sum(axis=1)).to_numpy(dtype=np.int64)

    rows: list[dict] = []
    for ch in PHYSICAL_CHANNELS:
        tm = df_sub[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not tm.any():
            continue
        sub = masked_inputs.loc[tm]
        y_true = clean_idx.loc[parent_idx[tm], f"{ch}_mean"].to_numpy(dtype=np.float64)
        y_pred = rec.predict_channel(sub, ch)
        iv_h = homo.predict_intervals(y_pred, ch, n_healthy[tm])
        iv_het = het.predict_intervals(y_pred, ch, n_healthy[tm], feature_df=sub)
        abs_err = np.abs(y_true - y_pred)
        sigma = max(float(scales[ch]), 1e-12)

        gids = df_sub.loc[tm, "group_id"].to_numpy(dtype=np.int64)
        coolers = df_sub.loc[tm, "cooler"].to_numpy(dtype=np.int64)
        ftypes = df_sub.loc[tm, "fault_type"].to_numpy()

        for i in range(len(y_true)):
            homo_cov = int(
                (y_true[i] >= iv_h["lower"][i]) and (y_true[i] <= iv_h["upper"][i])
            )
            het_cov = int(
                (y_true[i] >= iv_het["lower"][i]) and (y_true[i] <= iv_het["upper"][i])
            )
            rows.append(
                {
                    "split": split_name,
                    "group_id": int(gids[i]),
                    "cooler": int(coolers[i]),
                    "sensor": ch,
                    "fault_type": str(ftypes[i]),
                    "abs_err": float(abs_err[i]),
                    "norm_err": float(abs_err[i] / sigma),
                    "homo_covered": homo_cov,
                    "het_covered": het_cov,
                    "het_norm_res": float(abs_err[i] / iv_het["scale_pred"][i]),
                    "het_q": float(het.quantiles_[ch]),
                    "het_norm_width": float(iv_het["width"][i] / sigma),
                    "het_abstain_r045": int(iv_het["abstain"][i]),
                }
            )
    return pd.DataFrame(rows)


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
    val_corr = df[(df["split"] == "val") & (df["fault_type"] != "healthy")].copy()
    test_corr = df[(df["split"] == "test") & (df["fault_type"] != "healthy")].copy()

    rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)
    homo = ConformalUncertaintyEstimator(
        alpha=ALPHA, min_healthy_sensors=8, abstain_width_ratio=2.0
    ).fit_calibration(rec, val_corr, clean_df, scales)
    het = HeteroscedasticConformalEstimator(
        alpha=ALPHA, min_healthy_sensors=8, abstain_width_ratio=0.45, random_state=SEED
    )
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(rec, val_corr, clean_df, scales)

    val_rec = _collect_records("val", val_corr, clean_df, rec, homo, het, scales)
    test_rec = _collect_records("test", test_corr, clean_df, rec, homo, het, scales)
    both = pd.concat([val_rec, test_rec], ignore_index=True)

    grp = (
        both.groupby(["split", "group_id", "cooler"], as_index=False)
        .agg(
            n=("het_covered", "count"),
            homo_cov=("homo_covered", "mean"),
            het_cov=("het_covered", "mean"),
            mean_abs_err=("abs_err", "mean"),
            mean_norm_res=("het_norm_res", "mean"),
        )
    )
    sens = (
        both.groupby(["split", "sensor"], as_index=False)
        .agg(
            n=("het_covered", "count"),
            homo_cov=("homo_covered", "mean"),
            het_cov=("het_covered", "mean"),
            q90_norm_res=("het_norm_res", lambda s: float(np.quantile(s, 0.90))),
            het_q=("het_q", "first"),
            mean_abs_err=("abs_err", "mean"),
            abstain_r045=("het_abstain_r045", "mean"),
        )
    )
    flt = (
        both.groupby(["split", "fault_type"], as_index=False)
        .agg(
            n=("het_covered", "count"),
            homo_cov=("homo_covered", "mean"),
            het_cov=("het_covered", "mean"),
            mean_norm_err=("norm_err", "mean"),
        )
    )

    grp.to_csv(out_dir / "p21_1_group_coverage.csv", index=False)
    sens.to_csv(out_dir / "p21_1_sensor_diagnostics.csv", index=False)
    flt.to_csv(out_dir / "p21_1_fault_coverage.csv", index=False)

    print("=== GROUP COVERAGE (TEST) ===")
    print(grp[grp["split"] == "test"].to_string(index=False))
    print("=== SENSOR DIAGNOSTICS (VAL vs TEST) ===")
    piv = sens.pivot(index="sensor", columns="split", values=["n", "het_cov", "q90_norm_res"])
    print(piv.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
