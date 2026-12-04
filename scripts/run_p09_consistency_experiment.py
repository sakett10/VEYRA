#!/usr/bin/env python
"""P09 Experiment: Cross-sensor physical consistency residuals & val calibration."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import sha256_file  # noqa: E402
from veyra.experimental.augmented_detector import AugmentedMissingnessDetector  # noqa: E402
from veyra.experimental.consistency_detector import ConsistencyAwareDetector  # noqa: E402
from veyra.experimental.consistency_features import CrossSensorConsistencyExtractor  # noqa: E402
from veyra.models.detection import MLSensorFaultDetector  # noqa: E402

SEED = 20261201
BOOT_SEED = 20261208
N_BOOT = 2000
THRESHOLD = 0.5
FAULT_MASK_COLS = [f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]
BENIGN_HEALTHY_SCENARIOS = (
    "benign_missing_samples",
    "benign_missing_interval",
    "benign_missing_random",
)
MISSING_FAULTS = ("missing_interval", "missing_random")
NON_MISSING_FAULTS = ("frozen", "noise", "drift", "bias")


def _compute_metrics(
    df: pd.DataFrame, preds: pd.DataFrame, probs: pd.DataFrame
) -> dict[str, float]:
    y_true = df[FAULT_MASK_COLS].to_numpy(dtype=np.int64)
    y_pred = preds[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
    y_prob = probs[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.float64)

    y_t_flat = y_true.ravel()
    y_p_flat = y_pred.ravel()
    y_pr_flat = y_prob.ravel()

    micro_pr_auc = float(average_precision_score(y_t_flat, y_pr_flat))
    macro_pr_auc = float(
        np.mean(
            [
                average_precision_score(y_true[:, i], y_prob[:, i])
                for i in range(len(PHYSICAL_CHANNELS))
                if y_true[:, i].sum() > 0
            ]
        )
    )

    prec = float(precision_score(y_t_flat, y_p_flat, zero_division=0))
    rec = float(recall_score(y_t_flat, y_p_flat, zero_division=0))
    fault_f1 = float(f1_score(y_t_flat, y_p_flat, zero_division=0))
    healthy_far = float(y_p_flat[y_t_flat == 0].mean())

    def _fault_rec(ftype_list: tuple[str, ...]) -> float:
        m = df["fault_type"].isin(ftype_list).to_numpy()
        if not m.any():
            return float("nan")
        yt = y_true[m].ravel()
        yp = y_pred[m].ravel()
        pos = yt == 1
        return float(yp[pos].mean()) if pos.any() else float("nan")

    benign_h = df["scenario_name"].isin(BENIGN_HEALTHY_SCENARIOS).to_numpy()
    benign_far = float(y_pred[benign_h].ravel().mean()) if benign_h.any() else float("nan")

    # Specific benign-missing sensor FAR on benign_h rows
    bm_fps = 0
    bm_tot = 0
    for idx, row in df.loc[benign_h].iterrows():
        for ch in json.loads(str(row["benign_missing_sensors"])):
            bm_fps += int(preds.loc[idx, ch])
            bm_tot += 1
    bm_sensor_far = float(bm_fps / bm_tot) if bm_tot else float("nan")

    fb_rows = df[df["scenario_name"] == "fault_with_benign_missing"]
    fb_fps = []
    for idx, row in fb_rows.iterrows():
        for ch in json.loads(str(row["benign_missing_sensors"])):
            fb_fps.append(int(preds.loc[idx, ch]))
    fb_far = float(np.mean(fb_fps)) if fb_fps else float("nan")

    return {
        "precision": prec,
        "recall": rec,
        "fault_f1": fault_f1,
        "micro_pr_auc": micro_pr_auc,
        "macro_pr_auc": macro_pr_auc,
        "missing_recall": _fault_rec(MISSING_FAULTS),
        "non_missing_recall": _fault_rec(NON_MISSING_FAULTS),
        "frozen_recall": _fault_rec(("frozen",)),
        "drift_recall": _fault_rec(("drift",)),
        "healthy_far": healthy_far,
        "benign_missing_far": benign_far,
        "benign_missing_sensor_far": bm_sensor_far,
        "fault_benign_channel_far": fb_far,
    }


def _bootstrap_ci(vals: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    v = vals[~np.isnan(vals)]
    g = len(v)
    if g < 2:
        return float("nan"), float("nan")
    idx = rng.integers(0, g, size=(N_BOOT, g))
    lo, hi = np.percentile(v[idx].mean(axis=1), [2.5, 97.5])
    return float(lo), float(hi)


def main() -> int:
    data_path = ROOT / "data" / "experimental" / "benign_missingness_benchmark_154f.csv"
    scales_path = ROOT / "data" / "synthetic" / "channel_scales_train.json"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(data_path)
    scales = json.loads(scales_path.read_text(encoding="utf-8"))
    test_df = df[df["split"] == "test"].copy()

    regimes = {
        "regime_a_unseen_benign": (
            df[(df["split"] == "train") & (~df["has_benign_missingness"].astype(bool))].copy(),
            df[(df["split"] == "val") & (~df["has_benign_missingness"].astype(bool))].copy(),
        ),
        "regime_b_benign_aware": (
            df[df["split"] == "train"].copy(),
            df[df["split"] == "val"].copy(),
        ),
    }

    overall_rows: list[dict] = []
    group_rows: list[dict] = []
    calibrated_thresholds: dict[str, dict[str, float]] = {}

    for regime_name, (train_df, val_df) in regimes.items():
        ext = CrossSensorConsistencyExtractor(
            channel_scales=scales, random_state=SEED, n_splits=4
        )
        train_182 = pd.concat([train_df, ext.fit_transform_train(train_df)], axis=1)
        val_182 = pd.concat([val_df, ext.transform(val_df)], axis=1)
        test_182 = pd.concat([test_df, ext.transform(test_df)], axis=1)

        m_98 = MLSensorFaultDetector(random_state=SEED, threshold=THRESHOLD).fit(train_df)
        m_154 = AugmentedMissingnessDetector(random_state=SEED, threshold=THRESHOLD).fit(train_df)
        m_182 = ConsistencyAwareDetector(random_state=SEED, threshold=THRESHOLD).fit(train_182)
        m_182_cal = ConsistencyAwareDetector(random_state=SEED, threshold=THRESHOLD).fit(train_182)
        calibrated_thresholds[regime_name] = m_182_cal.calibrate_thresholds(val_182)

        eval_map = {
            "Baseline_98f": (m_98, test_df),
            "Augmented_154f": (m_154, test_df),
            "Consistency_182f": (m_182, test_182),
            "Consistency_182f_ValCal": (m_182_cal, test_182),
        }

        for model_name, (model, t_df) in eval_map.items():
            probs = model.predict_proba(t_df)
            preds = model.predict(t_df)
            m = _compute_metrics(t_df, preds, probs)
            overall_rows.append(
                {"regime": regime_name, "model": model_name, "n_rows": len(t_df), **m}
            )
            for gid, g_df in t_df.groupby("group_id", sort=True):
                gm = _compute_metrics(g_df, preds.loc[g_df.index], probs.loc[g_df.index])
                group_rows.append(
                    {
                        "regime": regime_name,
                        "model": model_name,
                        "group_id": int(gid),
                        "n_rows": int(len(g_df)),
                        "fault_f1": gm["fault_f1"],
                        "missing_recall": gm["missing_recall"],
                        "non_missing_recall": gm["non_missing_recall"],
                        "frozen_recall": gm["frozen_recall"],
                        "drift_recall": gm["drift_recall"],
                        "benign_missing_far": gm["benign_missing_far"],
                    }
                )

    group_df = pd.DataFrame(group_rows)
    boot_rng = np.random.default_rng(BOOT_SEED)
    summary_rows: list[dict] = []
    metric_cols = (
        "fault_f1",
        "missing_recall",
        "non_missing_recall",
        "frozen_recall",
        "drift_recall",
        "benign_missing_far",
    )
    pairs = [
        ("Consistency182_minus_Augmented154", "Consistency_182f", "Augmented_154f"),
        ("Consistency182ValCal_minus_Augmented154", "Consistency_182f_ValCal", "Augmented_154f"),
        ("Consistency182ValCal_minus_Baseline98", "Consistency_182f_ValCal", "Baseline_98f"),
    ]
    for regime_name in regimes:
        sub_r = group_df[group_df["regime"] == regime_name]
        for comp_name, m_a, m_b in pairs:
            df_a = sub_r[sub_r["model"] == m_a].sort_values("group_id").reset_index(drop=True)
            df_b = sub_r[sub_r["model"] == m_b].sort_values("group_id").reset_index(drop=True)
            for col in metric_cols:
                diff = df_a[col].to_numpy(dtype=np.float64) - df_b[col].to_numpy(dtype=np.float64)
                lo, hi = _bootstrap_ci(diff, boot_rng)
                summary_rows.append(
                    {
                        "regime": regime_name,
                        "comparison": comp_name,
                        "metric": col,
                        "n_groups": int(np.sum(~np.isnan(diff))),
                        "mean": float(np.nanmean(diff)),
                        "std": float(np.nanstd(diff, ddof=1)),
                        "boot_ci_low": lo,
                        "boot_ci_high": hi,
                    }
                )

    p_overall = out_dir / "p09_overall_comparison.csv"
    p_group = out_dir / "p09_group_level_metrics.csv"
    p_gsummary = out_dir / "p09_group_level_summary.csv"
    p_cfg = out_dir / "p09_config.json"

    pd.DataFrame(overall_rows).to_csv(p_overall, index=False)
    group_df.to_csv(p_group, index=False)
    pd.DataFrame(summary_rows).to_csv(p_gsummary, index=False)

    cfg = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "phase": "P09",
        "seed": SEED,
        "bootstrap_seed": BOOT_SEED,
        "bootstrap_iterations": N_BOOT,
        "default_threshold": THRESHOLD,
        "calibrated_thresholds": calibrated_thresholds,
        "dataset_sha256": sha256_file(data_path),
        "artifact_hashes_sha256": {
            str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
            for p in (p_overall, p_group, p_gsummary)
        },
    }
    p_cfg.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("P09 experiment complete.")
    print(pd.DataFrame(overall_rows).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
