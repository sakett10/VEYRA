#!/usr/bin/env python
"""P08 Stages 3 & 4: Hybrid detector experiment and group-level robustness evaluation."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import sha256_file  # noqa: E402
from veyra.experimental.augmented_detector import AugmentedMissingnessDetector  # noqa: E402
from veyra.experimental.hybrid_detector import HybridMissingnessDetector  # noqa: E402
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


def _compute_slice_metrics(df: pd.DataFrame, preds: pd.DataFrame) -> dict[str, float]:
    """Compute sensor-cycle metrics on an arbitrary DataFrame slice."""
    y_true = df[FAULT_MASK_COLS].to_numpy(dtype=np.int64)
    y_pred = preds[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)

    y_t_flat = y_true.ravel()
    y_p_flat = y_pred.ravel()

    prec = float(precision_score(y_t_flat, y_p_flat, zero_division=0))
    rec = float(recall_score(y_t_flat, y_p_flat, zero_division=0))
    fault_f1 = float(f1_score(y_t_flat, y_p_flat, zero_division=0))
    macro_f1 = float(f1_score(y_t_flat, y_p_flat, average="macro", zero_division=0))

    healthy_mask = y_t_flat == 0
    healthy_far = float(y_p_flat[healthy_mask].mean()) if healthy_mask.any() else float("nan")

    miss_rows = df["fault_type"].isin(MISSING_FAULTS).to_numpy()
    if miss_rows.any():
        yt_m = y_true[miss_rows].ravel()
        yp_m = y_pred[miss_rows].ravel()
        pos_m = yt_m == 1
        miss_rec = float(yp_m[pos_m].mean()) if pos_m.any() else float("nan")
    else:
        miss_rec = float("nan")

    nm_rows = df["fault_type"].isin(NON_MISSING_FAULTS).to_numpy()
    if nm_rows.any():
        yt_nm = y_true[nm_rows].ravel()
        yp_nm = y_pred[nm_rows].ravel()
        pos_nm = yt_nm == 1
        nm_rec = float(yp_nm[pos_nm].mean()) if pos_nm.any() else float("nan")
    else:
        nm_rec = float("nan")

    drift_rows = (df["fault_type"] == "drift").to_numpy()
    if drift_rows.any():
        yt_d = y_true[drift_rows].ravel()
        yp_d = y_pred[drift_rows].ravel()
        pos_d = yt_d == 1
        drift_rec = float(yp_d[pos_d].mean()) if pos_d.any() else float("nan")
    else:
        drift_rec = float("nan")

    benign_h = df["scenario_name"].isin(BENIGN_HEALTHY_SCENARIOS).to_numpy()
    if benign_h.any():
        benign_far = float(y_pred[benign_h].ravel().mean())
    else:
        benign_far = float("nan")

    clean_h = (df["scenario_name"] == "clean_control").to_numpy()
    clean_far = float(y_pred[clean_h].ravel().mean()) if clean_h.any() else float("nan")

    # Benign-missing channel inside fault_with_benign_missing rows
    fb_rows = df[df["scenario_name"] == "fault_with_benign_missing"]
    if not fb_rows.empty:
        fb_fps = []
        for idx, row in fb_rows.iterrows():
            for ch in json.loads(str(row["benign_missing_sensors"])):
                fb_fps.append(int(preds.loc[idx, ch]))
        fb_benign_ch_far = float(np.mean(fb_fps)) if fb_fps else float("nan")
    else:
        fb_benign_ch_far = float("nan")

    return {
        "precision": prec,
        "recall": rec,
        "fault_f1": fault_f1,
        "binary_macro_f1": macro_f1,
        "missing_recall": miss_rec,
        "non_missing_recall": nm_rec,
        "drift_recall": drift_rec,
        "healthy_far": healthy_far,
        "benign_missing_far": benign_far,
        "clean_control_far": clean_far,
        "fault_benign_channel_far": fb_benign_ch_far,
    }


def _bootstrap_mean_ci(values: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    """Nonparametric group-level bootstrap 95% CI for the mean."""
    valid = values[~np.isnan(values)]
    g = len(valid)
    if g < 2:
        return float("nan"), float("nan")
    idx = rng.integers(0, g, size=(N_BOOT, g))
    boot_means = valid[idx].mean(axis=1)
    lo, hi = np.percentile(boot_means, [2.5, 97.5])
    return float(lo), float(hi)


def main() -> int:
    data_path = ROOT / "data" / "experimental" / "benign_missingness_benchmark_154f.csv"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(data_path)
    test_df = df[df["split"] == "test"].copy()

    # Regime A: trained on P02 train (no benign missingness seen in training)
    # Regime B: trained on P08 train (benign missingness included with fault_mask=0)
    regimes = {
        "regime_a_unseen_benign": df[
            (df["split"] == "train") & (~df["has_benign_missingness"].astype(bool))
        ].copy(),
        "regime_b_benign_aware": df[df["split"] == "train"].copy(),
    }

    overall_rows: list[dict] = []
    scenario_rows: list[dict] = []
    group_rows: list[dict] = []
    fp_analysis: dict[str, object] = {}

    preds_store: dict[tuple[str, str], pd.DataFrame] = {}

    for regime_name, train_df in regimes.items():
        models = {
            "Baseline_98f": MLSensorFaultDetector(
                random_state=SEED, threshold=THRESHOLD
            ).fit(train_df),
            "Augmented_154f": AugmentedMissingnessDetector(
                random_state=SEED, threshold=THRESHOLD
            ).fit(train_df),
            "Hybrid": HybridMissingnessDetector(
                random_state=SEED, threshold=THRESHOLD
            ).fit(train_df),
        }

        fp_analysis[regime_name] = {}
        for model_name, model in models.items():
            preds = model.predict(test_df)
            preds_store[(regime_name, model_name)] = preds

            m = _compute_slice_metrics(test_df, preds)
            overall_rows.append(
                {"regime": regime_name, "model": model_name, "n_rows": len(test_df), **m}
            )

            for scen_name, sub_df in test_df.groupby("scenario_name", sort=True):
                sm = _compute_slice_metrics(sub_df, preds.loc[sub_df.index])
                scenario_rows.append(
                    {
                        "regime": regime_name,
                        "model": model_name,
                        "scenario_name": str(scen_name),
                        "n_rows": int(len(sub_df)),
                        "fault_f1": sm["fault_f1"],
                        "recall": sm["recall"],
                        "healthy_far": sm["healthy_far"],
                    }
                )

            for gid, g_df in test_df.groupby("group_id", sort=True):
                gm = _compute_slice_metrics(g_df, preds.loc[g_df.index])
                group_rows.append(
                    {
                        "regime": regime_name,
                        "model": model_name,
                        "group_id": int(gid),
                        "n_rows": int(len(g_df)),
                        "fault_f1": gm["fault_f1"],
                        "missing_recall": gm["missing_recall"],
                        "non_missing_recall": gm["non_missing_recall"],
                        "healthy_far": gm["healthy_far"],
                        "benign_missing_far": gm["benign_missing_far"],
                    }
                )

            # Detailed FP analysis on benign healthy rows
            benign_h = test_df[test_df["scenario_name"].isin(BENIGN_HEALTHY_SCENARIOS)]
            b_preds = preds.loc[benign_h.index]
            fp_by_scen: dict[str, dict[str, float]] = {}
            for scen_name, s_df in benign_h.groupby("scenario_name", sort=True):
                sp = b_preds.loc[s_df.index].to_numpy(dtype=np.int64)
                fp_by_scen[str(scen_name)] = {
                    "n_rows": int(len(s_df)),
                    "total_fp_sensor_cycles": int(sp.sum()),
                    "rows_with_any_fp": int((sp.sum(axis=1) > 0).sum()),
                    "far": float(sp.mean()),
                }

            # Benign-missing sensor vs other healthy sensors in benign_h
            bm_sensor_fps = 0
            bm_sensor_total = 0
            other_sensor_fps = 0
            other_sensor_total = 0
            for idx, row in benign_h.iterrows():
                bm_chs = set(json.loads(str(row["benign_missing_sensors"])))
                for ch in PHYSICAL_CHANNELS:
                    val = int(b_preds.loc[idx, ch])
                    if ch in bm_chs:
                        bm_sensor_fps += val
                        bm_sensor_total += 1
                    else:
                        other_sensor_fps += val
                        other_sensor_total += 1

            fp_info: dict[str, object] = {
                "by_scenario": fp_by_scen,
                "benign_missing_sensor_far": (
                    float(bm_sensor_fps / bm_sensor_total) if bm_sensor_total else 0.0
                ),
                "benign_missing_sensor_fp_count": int(bm_sensor_fps),
                "other_healthy_sensor_far": (
                    float(other_sensor_fps / other_sensor_total) if other_sensor_total else 0.0
                ),
                "other_healthy_sensor_fp_count": int(other_sensor_fps),
            }
            if isinstance(model, HybridMissingnessDetector):
                rmask = model.route_mask(test_df)
                bmask = model.route_mask(benign_h)
                fp_info["hybrid_test_routed_to_154f_count"] = int(rmask.sum())
                fp_info["hybrid_benign_healthy_routed_to_154f_count"] = int(bmask.sum())
            fp_analysis[regime_name][model_name] = fp_info

    # Group-level summary & paired differences with group-level bootstrap 95% CI
    group_df = pd.DataFrame(group_rows)
    boot_rng = np.random.default_rng(BOOT_SEED)
    summary_rows: list[dict] = []
    metric_cols = (
        "fault_f1",
        "missing_recall",
        "non_missing_recall",
        "healthy_far",
        "benign_missing_far",
    )

    for regime_name in regimes:
        sub_r = group_df[group_df["regime"] == regime_name]
        for model_name in ("Baseline_98f", "Augmented_154f", "Hybrid"):
            sub_m = sub_r[sub_r["model"] == model_name].sort_values("group_id")
            for col in metric_cols:
                vals = sub_m[col].to_numpy(dtype=np.float64)
                lo, hi = _bootstrap_mean_ci(vals, boot_rng)
                summary_rows.append(
                    {
                        "regime": regime_name,
                        "comparison": model_name,
                        "metric": col,
                        "n_groups": int(np.sum(~np.isnan(vals))),
                        "mean": float(np.nanmean(vals)),
                        "std": float(np.nanstd(vals, ddof=1)),
                        "boot_ci_low": lo,
                        "boot_ci_high": hi,
                    }
                )

        pairs = [
            ("Hybrid_minus_Baseline_98f", "Hybrid", "Baseline_98f"),
            ("Hybrid_minus_Augmented_154f", "Hybrid", "Augmented_154f"),
            ("Augmented_154f_minus_Baseline_98f", "Augmented_154f", "Baseline_98f"),
        ]
        for comp_name, m_a, m_b in pairs:
            df_a = sub_r[sub_r["model"] == m_a].sort_values("group_id").reset_index(drop=True)
            df_b = sub_r[sub_r["model"] == m_b].sort_values("group_id").reset_index(drop=True)
            if not (df_a["group_id"] == df_b["group_id"]).all():
                raise AssertionError("Group alignment mismatch in paired comparison")
            for col in metric_cols:
                diff = df_a[col].to_numpy(dtype=np.float64) - df_b[col].to_numpy(dtype=np.float64)
                lo, hi = _bootstrap_mean_ci(diff, boot_rng)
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

    p_overall = out_dir / "p08_overall_comparison.csv"
    p_scen = out_dir / "p08_scenario_comparison.csv"
    p_group = out_dir / "p08_group_level_metrics.csv"
    p_gsummary = out_dir / "p08_group_level_summary.csv"
    p_fp = out_dir / "p08_false_positive_analysis.json"
    p_cfg = out_dir / "p08_config.json"

    pd.DataFrame(overall_rows).to_csv(p_overall, index=False)
    pd.DataFrame(scenario_rows).to_csv(p_scen, index=False)
    group_df.to_csv(p_group, index=False)
    pd.DataFrame(summary_rows).to_csv(p_gsummary, index=False)
    p_fp.write_text(json.dumps(fp_analysis, indent=2), encoding="utf-8")

    cfg = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "phase": "P08",
        "seed": SEED,
        "bootstrap_seed": BOOT_SEED,
        "bootstrap_iterations": N_BOOT,
        "threshold": THRESHOLD,
        "dataset_path": str(data_path.relative_to(ROOT)).replace("\\", "/"),
        "dataset_sha256": sha256_file(data_path),
        "artifact_hashes_sha256": {
            str(p.relative_to(ROOT)).replace("\\", "/"): sha256_file(p)
            for p in (p_overall, p_scen, p_group, p_gsummary, p_fp)
        },
    }
    p_cfg.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print("P08 experiment complete.")
    print(pd.DataFrame(overall_rows).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
