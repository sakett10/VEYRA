#!/usr/bin/env python
"""P05 & P06: Train 154-feature augmented detector and compare against 98-feature baseline."""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import sha256_file  # noqa: E402
from veyra.experimental.augmented_detector import (  # noqa: E402
    AugmentedMissingnessDetector,
    get_augmented_feature_columns,
)
from veyra.models.detection import MLSensorFaultDetector, get_feature_columns  # noqa: E402

SEED = 20261201
THRESHOLD = 0.5


def compute_detailed_metrics(
    df_eval: pd.DataFrame,
    y_pred_df: pd.DataFrame,
    model_name: str,
    split_name: str,
    train_sec: float,
    inf_sec: float,
) -> tuple[dict, list[dict], list[dict]]:
    """Compute overall, per-sensor, and per-fault-type metrics + confusion matrices."""
    all_true: list[np.ndarray] = []
    all_pred: list[np.ndarray] = []
    per_sensor_rows: list[dict] = []

    for ch in PHYSICAL_CHANNELS:
        yt = df_eval[f"fault_mask_{ch}"].to_numpy(dtype=np.int64)
        yp = y_pred_df[ch].to_numpy(dtype=np.int64)
        all_true.append(yt)
        all_pred.append(yp)
        tn, fp, fn, tp = confusion_matrix(yt, yp, labels=[0, 1]).ravel()
        per_sensor_rows.append(
            {
                "split": split_name,
                "model": model_name,
                "sensor": ch,
                "precision": float(precision_score(yt, yp, zero_division=0)),
                "recall": float(recall_score(yt, yp, zero_division=0)),
                "f1": float(f1_score(yt, yp, zero_division=0)),
                "support_fault": int(yt.sum()),
                "tn": int(tn),
                "fp": int(fp),
                "fn": int(fn),
                "tp": int(tp),
            }
        )

    yt_flat = np.concatenate(all_true)
    yp_flat = np.concatenate(all_pred)
    tn, fp, fn, tp = confusion_matrix(yt_flat, yp_flat, labels=[0, 1]).ravel()

    # Missing vs non-missing fault recall
    miss_mask = df_eval["fault_type"].isin(["missing_interval", "missing_random"])
    non_miss_mask = ~df_eval["fault_type"].isin(["healthy", "missing_interval", "missing_random"])

    def _group_recall(sub_df: pd.DataFrame) -> float:
        sub_pred = y_pred_df.loc[sub_df.index]
        yt_g = np.concatenate(
            [sub_df[f"fault_mask_{ch}"].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS]
        )
        yp_g = np.concatenate([sub_pred[ch].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS])
        return float(recall_score(yt_g, yp_g, zero_division=0))

    healthy_df = df_eval[df_eval["fault_type"] == "healthy"]
    healthy_pred = np.concatenate(
        [y_pred_df.loc[healthy_df.index, ch].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS]
    )

    overall = {
        "split": split_name,
        "model": model_name,
        "precision": float(precision_score(yt_flat, yp_flat, zero_division=0)),
        "recall": float(recall_score(yt_flat, yp_flat, zero_division=0)),
        "fault_f1": float(f1_score(yt_flat, yp_flat, zero_division=0)),
        "binary_macro_f1": float(f1_score(yt_flat, yp_flat, average="macro", zero_division=0)),
        "healthy_false_alarm_rate": float(healthy_pred.mean()),
        "missing_faults_recall": _group_recall(df_eval[miss_mask]),
        "non_missing_faults_recall": _group_recall(df_eval[non_miss_mask]),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
        "train_time_sec": round(train_sec, 4),
        "inference_time_sec": round(inf_sec, 4),
    }

    per_fault_rows: list[dict] = []
    for ftype in sorted(df_eval["fault_type"].unique().tolist()):
        sub = df_eval[df_eval["fault_type"] == ftype]
        sub_pred = y_pred_df.loc[sub.index]
        yt_f = np.concatenate(
            [sub[f"fault_mask_{ch}"].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS]
        )
        yp_f = np.concatenate([sub_pred[ch].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS])
        tn_f, fp_f, fn_f, tp_f = confusion_matrix(yt_f, yp_f, labels=[0, 1]).ravel()
        per_fault_rows.append(
            {
                "split": split_name,
                "model": model_name,
                "fault_type": ftype,
                "n_rows": int(len(sub)),
                "support_fault": int(yt_f.sum()),
                "recall_or_far": float(yp_f.mean())
                if ftype == "healthy"
                else float(recall_score(yt_f, yp_f, zero_division=0)),
                "precision": float(precision_score(yt_f, yp_f, zero_division=0)),
                "tn": int(tn_f),
                "fp": int(fp_f),
                "fn": int(fn_f),
                "tp": int(tp_f),
            }
        )

    return overall, per_sensor_rows, per_fault_rows


def main() -> int:
    exp_csv = ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(exp_csv)
    exp_sha = sha256_file(exp_csv)

    train_df = df[df["split"] == "train"]
    val_df = df[df["split"] == "val"]
    test_df = df[df["split"] == "test"]
    test_interior = test_df[~test_df["edge"].astype(bool)]

    t0 = time.perf_counter()
    det_98 = MLSensorFaultDetector(random_state=SEED, threshold=THRESHOLD).fit(train_df)
    train_98_sec = time.perf_counter() - t0

    t1 = time.perf_counter()
    det_154 = AugmentedMissingnessDetector(random_state=SEED, threshold=THRESHOLD).fit(train_df)
    train_154_sec = time.perf_counter() - t1

    overall_rows: list[dict] = []
    sensor_rows: list[dict] = []
    fault_rows: list[dict] = []
    test_preds: dict[str, pd.DataFrame] = {}

    for sp_name, sp_df in [("val", val_df), ("test", test_df), ("test_interior", test_interior)]:
        for mname, det, t_tr in [
            ("Baseline_98f", det_98, train_98_sec),
            ("Augmented_154f", det_154, train_154_sec),
        ]:
            ti0 = time.perf_counter()
            pred = det.predict(sp_df)
            inf_sec = time.perf_counter() - ti0
            if sp_name == "test":
                test_preds[mname] = pred
            ov, sr, fr = compute_detailed_metrics(sp_df, pred, mname, sp_name, t_tr, inf_sec)
            overall_rows.append(ov)
            sensor_rows.extend(sr)
            fault_rows.extend(fr)

    pd.DataFrame(overall_rows).to_csv(out_dir / "p06_overall_comparison.csv", index=False)
    pd.DataFrame(sensor_rows).to_csv(out_dir / "p06_per_sensor_comparison.csv", index=False)
    pd.DataFrame(fault_rows).to_csv(out_dir / "p06_per_fault_comparison.csv", index=False)

    # Validation-only threshold sensitivity check (never tuned on test)
    val_probs_154 = det_154.predict_proba(val_df)
    val_sweep_rows = []
    for thr in (0.3, 0.4, 0.5, 0.6, 0.7):
        vp = (val_probs_154 >= thr).astype(np.int64)
        ov_v, _, _ = compute_detailed_metrics(
            val_df, vp, f"Augmented_154f_thr{thr}", "val", 0.0, 0.0
        )
        ov_v["threshold"] = thr
        val_sweep_rows.append(ov_v)
    pd.DataFrame(val_sweep_rows).to_csv(out_dir / "p06_val_threshold_sweep.csv", index=False)

    # Error analysis on test by severity & fault_type
    err_analysis: dict[str, dict] = {}
    for mname, pred in test_preds.items():
        by_sev = {}
        for sev in ("none", "mild", "moderate", "severe"):
            sub = test_df[test_df["severity"] == sev]
            yt = np.concatenate(
                [sub[f"fault_mask_{ch}"].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS]
            )
            yp = np.concatenate(
                [pred.loc[sub.index, ch].to_numpy(dtype=np.int64) for ch in PHYSICAL_CHANNELS]
            )
            tn_s, fp_s, fn_s, tp_s = confusion_matrix(yt, yp, labels=[0, 1]).ravel()
            by_sev[sev] = {"tn": int(tn_s), "fp": int(fp_s), "fn": int(fn_s), "tp": int(tp_s)}
        err_analysis[mname] = {"test_by_severity": by_sev}
    (out_dir / "p06_error_analysis.json").write_text(
        json.dumps(err_analysis, indent=2), encoding="utf-8"
    )

    config_out = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "seed": SEED,
        "threshold": THRESHOLD,
        "model_family": "HistGradientBoostingClassifier (per physical sensor)",
        "hyperparameters": {
            "max_iter": 120,
            "max_depth": 6,
            "learning_rate": 0.08,
            "imputer": "SimpleImputer(strategy='median', add_indicator=True)",
        },
        "experimental_dataset_path": str(exp_csv.relative_to(ROOT)),
        "experimental_dataset_sha256": exp_sha,
        "n_baseline_features": len(get_feature_columns()),
        "n_augmented_features": len(get_augmented_feature_columns()),
        "augmented_feature_columns": get_augmented_feature_columns(),
        "train_time_98f_sec": round(train_98_sec, 4),
        "train_time_154f_sec": round(train_154_sec, 4),
        "output_hashes": {
            fname: sha256_file(out_dir / fname)
            for fname in (
                "p06_overall_comparison.csv",
                "p06_per_sensor_comparison.csv",
                "p06_per_fault_comparison.csv",
                "p06_val_threshold_sweep.csv",
                "p06_error_analysis.json",
            )
        },
    }
    (out_dir / "p05_augmented_config.json").write_text(
        json.dumps(config_out, indent=2), encoding="utf-8"
    )
    print(pd.DataFrame(overall_rows).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
