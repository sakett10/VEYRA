#!/usr/bin/env python
"""P18: Stage-by-stage profiling and integrated UnifiedVeyraPipeline robustness evaluation."""

from __future__ import annotations

import json
import sys
import time
import tracemalloc
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import sha256_file  # noqa: E402
from veyra.models.diagnosis import evaluate_equipment_diagnosis  # noqa: E402
from veyra.models.reconstruction import mask_faulty_channels  # noqa: E402
from veyra.unified_pipeline import UnifiedVeyraPipeline  # noqa: E402

SEED = 20261201
FAULT_MASK_COLS = [f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    proc_dir = ROOT / "data" / "processed"
    exp_dir = ROOT / "data" / "experimental"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))
    p08_df = pd.read_csv(exp_dir / "benign_missingness_benchmark_154f.csv")

    train_df = p08_df[p08_df["split"] == "train"].copy()
    val_df = p08_df[p08_df["split"] == "val"].copy()
    test_df = p08_df[p08_df["split"] == "test"].copy()

    # 1. Profile full fit (runtime + peak memory)
    tracemalloc.start()
    t0 = time.perf_counter()
    pipe = UnifiedVeyraPipeline(
        channel_scales=scales,
        random_state=SEED,
        alpha=0.10,
        min_healthy_sensors=8,
        abstain_width_ratio=0.45,
        use_consistency_detector=True,
        cv_splits=4,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)
    fit_sec = time.perf_counter() - t0
    _, fit_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # 2. Profile stage-by-stage inference on test_df (1,134 rows)
    assert pipe.consistency_extractor_ is not None
    assert pipe.detector_ is not None
    assert pipe.reconstructor_ is not None
    assert pipe.uncertainty_ is not None
    assert pipe.diagnoser_ is not None

    tracemalloc.start()
    t_s1 = time.perf_counter()
    cons_df = pipe.consistency_extractor_.transform(test_df)
    t_cons = time.perf_counter() - t_s1

    t_s2 = time.perf_counter()
    det_df = pipe._prepare_detector_df(test_df, cons_df)
    probs = pipe.detector_.predict_proba(det_df)
    masks = pipe.detector_.predict(det_df)
    t_det = time.perf_counter() - t_s2

    masked_inputs = mask_faulty_channels(test_df, masks)
    n_h = (len(PHYSICAL_CHANNELS) - masks.sum(axis=1)).to_numpy(dtype=np.int64)
    rec_means = pd.DataFrame(index=test_df.index)
    iv_by_ch = {}
    t_rec = 0.0
    t_unc = 0.0
    for ch in PHYSICAL_CHANNELS:
        obs = test_df[f"{ch}_mean"].to_numpy(dtype=np.float64).copy()
        bad = masks[ch].to_numpy(dtype=bool)
        if bad.any():
            tr0 = time.perf_counter()
            yr = pipe.reconstructor_.predict_channel(masked_inputs.loc[bad], ch)
            t_rec += time.perf_counter() - tr0
            obs[bad] = yr
            tu0 = time.perf_counter()
            iv_by_ch[ch] = pipe.uncertainty_.predict_intervals(
                yr, ch, n_h[bad], feature_df=masked_inputs.loc[bad]
            )
            t_unc += time.perf_counter() - tu0
        rec_means[ch] = obs

    t_s4 = time.perf_counter()
    fused_means, rel_scores, _ = pipe._compute_dynamic_reliability_and_fusion(
        test_df, probs, masks, rec_means, cons_df, iv_by_ch
    )
    t_fus = time.perf_counter() - t_s4

    t_s5 = time.perf_counter()
    pipe.diagnoser_.predict_with_confidence(
        test_df, fused_means=fused_means, reliability_scores=rel_scores, fault_masks=masks
    )
    t_diag = time.perf_counter() - t_s5

    t_full0 = time.perf_counter()
    res = pipe.run(test_df, include_provenance=False)
    t_full = time.perf_counter() - t_full0
    _, inf_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    n_rows = len(test_df)
    peak_fit_mb = fit_peak_bytes / 1e6
    peak_inf_mb = inf_peak_bytes / 1e6
    stage_timings = [
        ("fit_full_pipeline", fit_sec, len(train_df), peak_fit_mb),
        ("infer_consistency_28f", t_cons, n_rows, peak_inf_mb),
        ("infer_detection_182f", t_det, n_rows, peak_inf_mb),
        ("infer_reconstruction", t_rec, n_rows, peak_inf_mb),
        ("infer_uncertainty", t_unc, n_rows, peak_inf_mb),
        ("infer_fusion", t_fus, n_rows, peak_inf_mb),
        ("infer_diagnosis", t_diag, n_rows, peak_inf_mb),
        ("infer_full_unified_no_prov", t_full, n_rows, peak_inf_mb),
    ]
    prof_rows = [
        {
            "stage": name,
            "seconds": sec,
            "ms_per_cycle": (sec / denom) * 1000.0,
            "peak_mb": mb,
        }
        for name, sec, denom, mb in stage_timings
    ]
    prof_df = pd.DataFrame(prof_rows)
    prof_df.to_csv(out_dir / "p18_profiling.csv", index=False)

    # 3. Group-level & per-fault robustness on test_df (1,134 rows, G=8 groups)
    yt = test_df[FAULT_MASK_COLS].to_numpy(dtype=np.int64)
    yp = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
    grp_rows = []
    for gid, g_df in test_df.groupby("group_id", sort=True):
        idx = test_df.index.get_indexer(g_df.index)
        gf1 = float(f1_score(yt[idx].ravel(), yp[idx].ravel(), zero_division=0))
        d_eval = evaluate_equipment_diagnosis(g_df, res.diagnosis_predictions.loc[g_df.index])
        grp_rows.append(
            {
                "group_id": int(gid),
                "n_rows": int(len(g_df)),
                "sensor_fault_f1": gf1,
                "diag_mean_macro_f1": d_eval["mean_macro_f1"],
                "mean_reliability": float(res.reliability_scores.loc[g_df.index].to_numpy().mean()),
            }
        )
    grp_df = pd.DataFrame(grp_rows)
    grp_df.to_csv(out_dir / "p18_group_robustness.csv", index=False)

    cfg = {
        "created_at_utc": datetime.now(UTC).isoformat(),
        "phase": "P18",
        "seed": SEED,
        "overall_sensor_fault_f1": float(f1_score(yt.ravel(), yp.ravel(), zero_division=0)),
        "overall_diag_mean_macro_f1": evaluate_equipment_diagnosis(
            test_df, res.diagnosis_predictions
        )["mean_macro_f1"],
        "profiling_sha256": sha256_file(out_dir / "p18_profiling.csv"),
        "group_robustness_sha256": sha256_file(out_dir / "p18_group_robustness.csv"),
    }
    (out_dir / "p18_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print(prof_df.to_string(index=False))
    print(grp_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
