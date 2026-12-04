#!/usr/bin/env python
"""P10 Experiment: Homoscedastic vs Heteroscedastic Split-Conformal Uncertainty on EXP-001."""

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
from veyra.data.ingestion import sha256_file  # noqa: E402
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
MIN_HEALTHY = 8
ABSTAIN_RATIO = 2.0


def _evaluate_estimator(
    name: str,
    est: ConformalUncertaintyEstimator | HeteroscedasticConformalEstimator,
    rec: CrossSensorHGBReconstructor,
    test_corrupted: pd.DataFrame,
    clean_df: pd.DataFrame,
    scales: dict[str, float],
) -> tuple[dict, pd.DataFrame]:
    clean_idx = clean_df.set_index("cycle_index")
    parent_idx = test_corrupted["parent_cycle_index"].to_numpy(dtype=np.int64)
    mask_df = pd.DataFrame(
        {ch: test_corrupted[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
        index=test_corrupted.index,
    )
    masked_inputs = mask_faulty_channels(test_corrupted, mask_df)
    n_healthy = (len(PHYSICAL_CHANNELS) - mask_df.sum(axis=1)).to_numpy(dtype=np.int64)

    rows: list[dict] = []
    for ch in PHYSICAL_CHANNELS:
        target_mask = test_corrupted[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not target_mask.any():
            continue
        sub = masked_inputs.loc[target_mask]
        y_true = clean_idx.loc[parent_idx[target_mask], f"{ch}_mean"].to_numpy(dtype=np.float64)
        y_pred = rec.predict_channel(sub, ch)
        if isinstance(est, HeteroscedasticConformalEstimator):
            iv = est.predict_intervals(y_pred, ch, n_healthy[target_mask], feature_df=sub)
        else:
            iv = est.predict_intervals(y_pred, ch, n_healthy[target_mask])

        abs_err = np.abs(y_true - y_pred)
        covered = (y_true >= iv["lower"]) & (y_true <= iv["upper"])
        norm_err = abs_err / max(float(scales[ch]), 1e-12)
        norm_width = iv["width"] / max(float(scales[ch]), 1e-12)
        gids = test_corrupted.loc[target_mask, "group_id"].to_numpy(dtype=np.int64)

        for i in range(len(y_true)):
            rows.append(
                {
                    "group_id": int(gids[i]),
                    "sensor": ch,
                    "abs_err": float(abs_err[i]),
                    "norm_err": float(norm_err[i]),
                    "width": float(iv["width"][i]),
                    "norm_width": float(norm_width[i]),
                    "covered": int(covered[i]),
                    "abstain": int(iv["abstain"][i]),
                }
            )

    res_df = pd.DataFrame(rows)
    accepted = res_df[res_df["abstain"] == 0]
    unselective_mae = float(res_df["abs_err"].mean())
    selective_mae = float(accepted["abs_err"].mean()) if not accepted.empty else float("nan")
    unselective_nmae = float(res_df["norm_err"].mean())
    selective_nmae = float(accepted["norm_err"].mean()) if not accepted.empty else float("nan")

    # Risk-Coverage AURC (sorting by norm_width ascending = most confident first)
    sorted_df = res_df.sort_values("norm_width", ascending=True).reset_index(drop=True)
    cum_risk = sorted_df["norm_err"].expanding().mean().to_numpy()
    aurc_norm_err = float(np.mean(cum_risk))

    grp = res_df.groupby("group_id")["covered"].mean()
    summary = {
        "model": name,
        "n_predictions": int(len(res_df)),
        "marginal_coverage": float(res_df["covered"].mean()),
        "group_coverage_mean": float(grp.mean()),
        "group_coverage_std": float(grp.std(ddof=1)),
        "group_coverage_min": float(grp.min()),
        "mean_width": float(res_df["width"].mean()),
        "mean_norm_width": float(res_df["norm_width"].mean()),
        "abstention_rate": float(res_df["abstain"].mean()),
        "unselective_mae": unselective_mae,
        "selective_mae": selective_mae,
        "unselective_norm_mae": unselective_nmae,
        "selective_norm_mae": selective_nmae,
        "aurc_norm_err": aurc_norm_err,
    }
    return summary, grp.reset_index().assign(model=name)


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
    test_corrupted = df[(df["split"] == "test") & (df["fault_type"] != "healthy")].copy()

    rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)

    homo = ConformalUncertaintyEstimator(
        alpha=ALPHA, min_healthy_sensors=MIN_HEALTHY, abstain_width_ratio=ABSTAIN_RATIO
    ).fit_calibration(rec, val_df, clean_df, scales)

    het = HeteroscedasticConformalEstimator(
        alpha=ALPHA,
        min_healthy_sensors=MIN_HEALTHY,
        abstain_width_ratio=ABSTAIN_RATIO,
        random_state=SEED,
        mask_prob=0.15,
        n_splits=4,
    )
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(rec, val_df, clean_df, scales)

    s_homo, g_homo = _evaluate_estimator(
        "HomoscedasticConformal", homo, rec, test_corrupted, clean_df, scales
    )
    s_het, g_het = _evaluate_estimator(
        "HeteroscedasticConformal", het, rec, test_corrupted, clean_df, scales
    )

    p_sum = out_dir / "p10_uncertainty_comparison.csv"
    p_grp = out_dir / "p10_group_coverage.csv"
    p_cfg = out_dir / "p10_config.json"

    sum_df = pd.DataFrame([s_homo, s_het])
    grp_df = pd.concat([g_homo, g_het], ignore_index=True)
    sum_df.to_csv(p_sum, index=False)
    grp_df.to_csv(p_grp, index=False)

    cfg = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "phase": "P10",
        "seed": SEED,
        "alpha": ALPHA,
        "min_healthy_sensors": MIN_HEALTHY,
        "abstain_width_ratio": ABSTAIN_RATIO,
        "artifact_hashes_sha256": {
            str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p) for p in (p_sum, p_grp)
        },
    }
    p_cfg.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("P10 experiment complete.")
    print(sum_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
