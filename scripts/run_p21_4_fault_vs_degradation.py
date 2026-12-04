#!/usr/bin/env python
"""P21.4: Sensor fault vs genuine equipment degradation vs normal variation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.models.diagnosis import evaluate_equipment_diagnosis  # noqa: E402
from veyra.unified_pipeline import UnifiedVeyraPipeline  # noqa: E402

SEED = 20261201
FAULT_MASK_COLS = [f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    exp_dir = ROOT / "data" / "experimental"
    proc_dir = ROOT / "data" / "processed"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(exp_dir / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    pipe = UnifiedVeyraPipeline(
        channel_scales=scales,
        random_state=SEED,
        alpha=0.10,
        min_healthy_sensors=8,
        abstain_width_ratio=0.45,
        use_consistency_detector=True,
        cv_splits=2,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)

    is_optimal_equip = (
        (test_df["cooler"] == 100)
        & (test_df["valve"] == 100)
        & (test_df["pump"] == 0)
        & (test_df["accumulator"] == 130)
    )
    is_healthy_sensor = test_df["fault_type"] == "healthy"

    slices = {
        "normal_operating_healthy": test_df[is_healthy_sensor & is_optimal_equip],
        "equipment_degradation_only": test_df[is_healthy_sensor & (~is_optimal_equip)],
        "sensor_fault_optimal_equip": test_df[(~is_healthy_sensor) & is_optimal_equip],
        "combined_fault_and_degradation": test_df[(~is_healthy_sensor) & (~is_optimal_equip)],
    }

    rows: list[dict] = []
    for name, sub in slices.items():
        if sub.empty:
            continue
        res = pipe.run(sub, include_provenance=False)
        yt = sub[FAULT_MASK_COLS].to_numpy(dtype=np.int64)
        yp = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
        far = float(yp[yt == 0].mean()) if (yt == 0).any() else float("nan")
        rec = (
            float(recall_score(yt.ravel(), yp.ravel(), zero_division=0))
            if yt.sum() > 0
            else float("nan")
        )
        f1 = (
            float(f1_score(yt.ravel(), yp.ravel(), zero_division=0))
            if yt.sum() > 0
            else float("nan")
        )
        diag = evaluate_equipment_diagnosis(sub, res.diagnosis_predictions)
        rows.append(
            {
                "condition_slice": name,
                "n_rows": int(len(sub)),
                "sensor_fault_far": far,
                "sensor_fault_recall": rec,
                "sensor_fault_f1": f1,
                "diag_mean_macro_f1": diag["mean_macro_f1"],
                "mean_reliability": float(res.reliability_scores.to_numpy().mean()),
            }
        )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(out_dir / "p21_4_fault_vs_degradation.csv", index=False)
    print(out_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
