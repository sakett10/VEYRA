"""P29 Phase 7 Benchmark, Latency, Memory, and External Domain Validation Script."""

from __future__ import annotations

import json
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.product import (  # noqa: E402
    PADERBORN_CHANNELS,
    evaluate_external_multisignal_domain,
    summarize_window_features,
)
from veyra.ra_egcr import RAEGCRPipeline  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p29"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    t_fit0 = time.perf_counter()
    pipe = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        use_consistency_detector=True,
        cv_splits=2,
        sensor_specific_width_gate=True,
        std_plausibility_margin_sigma=1.0,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)
    fit_sec = time.perf_counter() - t_fit0

    tracemalloc.start()
    t_inf0 = time.perf_counter()
    res = pipe.run(test_df, include_provenance=False)
    inf_sec = time.perf_counter() - t_inf0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    y_true = (
        test_df[[f"fault_mask_{c}" for c in PHYSICAL_CHANNELS]].to_numpy(dtype=np.int64).ravel()
    )
    y_pred = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64).ravel()

    # External Paderborn-compatible schema evaluation
    rng = np.random.default_rng(20261201)
    ext_rows = []
    for wid in range(60):
        b = rng.normal(0.0, 1.0)
        for _ in range(20):
            ext_rows.append(
                {
                    "window_id": wid,
                    "condition_label": "healthy" if wid < 30 else "outer_race",
                    "MOTOR_CURR_1": 2.0 + 0.5 * b + rng.normal(0, 0.05),
                    "MOTOR_CURR_2": -2.0 - 0.5 * b + rng.normal(0, 0.05),
                    "VIBRATION_1": 0.4 * abs(b) + rng.normal(0, 0.02),
                    "TORQUE": 10.0 + 1.5 * b + rng.normal(0, 0.05),
                    "SPEED": 1500.0 + 5.0 * b + rng.normal(0, 0.5),
                    "TEMP_BEARING": 45.0 + 0.3 * b + rng.normal(0, 0.05),
                }
            )
    win_df = summarize_window_features(pd.DataFrame(ext_rows), PADERBORN_CHANNELS)
    ext_rep = evaluate_external_multisignal_domain(win_df)

    summary = {
        "fit_sec": round(fit_sec, 2),
        "n_test_rows": len(test_df),
        "inference_sec": round(inf_sec, 3),
        "latency_ms_per_cycle": round(1000.0 * inf_sec / max(len(test_df), 1), 3),
        "peak_inference_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        "test_fault_precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "test_fault_recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "test_fault_f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "test_healthy_far": round(float(y_pred[y_true == 0].mean()), 5),
        "external_paderborn_schema": {
            "n_windows": ext_rep.n_windows,
            "injected_fault_recall": round(ext_rep.injected_fault_recall, 4),
            "conformal_coverage": round(ext_rep.conformal_coverage, 4),
            "cross_modal_mae": {k: round(v, 4) for k, v in ext_rep.cross_modal_mae.items()},
        },
    }
    (OUT_DIR / "p29_benchmark_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
