#!/usr/bin/env python
"""P14.2: Uncertainty remediation with active abstention threshold + per-sensor/fault coverage."""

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


def _eval_detailed(
    name: str,
    est: ConformalUncertaintyEstimator | HeteroscedasticConformalEstimator,
    rec: CrossSensorHGBReconstructor,
    test_corr: pd.DataFrame,
    clean_df: pd.DataFrame,
    scales: dict[str, float],
) -> tuple[dict, pd.DataFrame]:
    clean_idx = clean_df.set_index("cycle_index")
    parent_idx = test_corr["parent_cycle_index"].to_numpy(dtype=np.int64)
    mask_df = pd.DataFrame(
        {ch: test_corr[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
        index=test_corr.index,
    )
    masked_inputs = mask_faulty_channels(test_corr, mask_df)
    n_healthy = (len(PHYSICAL_CHANNELS) - mask_df.sum(axis=1)).to_numpy(dtype=np.int64)

    rows: list[dict] = []
    for ch in PHYSICAL_CHANNELS:
        tm = test_corr[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not tm.any():
            continue
        sub = masked_inputs.loc[tm]
        y_true = clean_idx.loc[parent_idx[tm], f"{ch}_mean"].to_numpy(dtype=np.float64)
        y_pred = rec.predict_channel(sub, ch)
        if isinstance(est, HeteroscedasticConformalEstimator):
            iv = est.predict_intervals(y_pred, ch, n_healthy[tm], feature_df=sub)
        else:
            iv = est.predict_intervals(y_pred, ch, n_healthy[tm])
        abs_err = np.abs(y_true - y_pred)
        covered = (y_true >= iv["lower"]) & (y_true <= iv["upper"])
        ftypes = test_corr.loc[tm, "fault_type"].to_numpy()
        gids = test_corr.loc[tm, "group_id"].to_numpy(dtype=np.int64)
        for i in range(len(y_true)):
            rows.append(
                {
                    "model": name,
                    "group_id": int(gids[i]),
                    "sensor": ch,
                    "fault_type": str(ftypes[i]),
                    "abs_err": float(abs_err[i]),
                    "norm_err": float(abs_err[i] / max(float(scales[ch]), 1e-12)),
                    "norm_width": float(iv["width"][i] / max(float(scales[ch]), 1e-12)),
                    "covered": int(covered[i]),
                    "abstain": int(iv["abstain"][i]),
                }
            )
    rdf = pd.DataFrame(rows)
    acc = rdf[rdf["abstain"] == 0]
    rej = rdf[rdf["abstain"] == 1]
    summary = {
        "model": name,
        "marginal_coverage": float(rdf["covered"].mean()),
        "mean_norm_width": float(rdf["norm_width"].mean()),
        "abstention_rate": float(rdf["abstain"].mean()),
        "unselective_mae": float(rdf["abs_err"].mean()),
        "selective_mae": float(acc["abs_err"].mean()) if not acc.empty else float("nan"),
        "unselective_norm_mae": float(rdf["norm_err"].mean()),
        "selective_norm_mae": float(acc["norm_err"].mean()) if not acc.empty else float("nan"),
        "rejected_norm_mae": float(rej["norm_err"].mean()) if not rej.empty else float("nan"),
    }
    return summary, rdf


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    proc_dir = ROOT / "data" / "processed"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    df = pd.read_csv(syn_dir / "synthetic_benchmark_14ch.csv")
    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))

    train_df = df[df["split"] == "train"].copy()
    train_healthy = train_df[train_df["fault_type"] == "healthy"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_corr = df[(df["split"] == "test") & (df["fault_type"] != "healthy")].copy()

    rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)
    homo = ConformalUncertaintyEstimator(
        alpha=ALPHA, min_healthy_sensors=8, abstain_width_ratio=2.0
    ).fit_calibration(rec, val_df, clean_df, scales)

    het_20 = HeteroscedasticConformalEstimator(
        alpha=ALPHA, min_healthy_sensors=8, abstain_width_ratio=2.0, random_state=SEED
    )
    het_20.fit_difficulty(train_df, scales)
    het_20.fit_calibration(rec, val_df, clean_df, scales)

    het_045 = HeteroscedasticConformalEstimator(
        alpha=ALPHA, min_healthy_sensors=8, abstain_width_ratio=0.45, random_state=SEED
    )
    het_045.scale_models_ = het_20.scale_models_
    het_045.feature_cols_ = het_20.feature_cols_
    het_045.quantiles_ = het_20.quantiles_
    het_045.channel_scales_ = het_20.channel_scales_

    summaries, all_rows = [], []
    for name, est in [
        ("Homoscedastic_r2.0", homo),
        ("Heteroscedastic_r2.0", het_20),
        ("Heteroscedastic_r0.45", het_045),
    ]:
        s, r = _eval_detailed(name, est, rec, test_corr, clean_df, scales)
        summaries.append(s)
        all_rows.append(r)

    full = pd.concat(all_rows, ignore_index=True)
    sum_df = pd.DataFrame(summaries)
    per_sensor = (
        full.groupby(["model", "sensor"], as_index=False)[["covered", "norm_width", "abstain"]]
        .mean()
    )
    per_fault = (
        full.groupby(["model", "fault_type"], as_index=False)[["covered", "norm_width", "abstain"]]
        .mean()
    )
    sum_df.to_csv(out_dir / "p14_p10_uncertainty_summary.csv", index=False)
    per_sensor.to_csv(out_dir / "p14_p10_per_sensor_coverage.csv", index=False)
    per_fault.to_csv(out_dir / "p14_p10_per_fault_coverage.csv", index=False)
    print(sum_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
