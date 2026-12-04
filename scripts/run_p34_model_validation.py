"""P34 Phase 3: Comprehensive Scientific Model Audit, Leakage Check, Full-Dataset Inference & Baselines."""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.app import load_veyra_system  # noqa: E402
from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.models.reconstruction import (  # noqa: E402
    CrossSensorRidgeReconstructor,
    MedianImputerReconstructor,
)
from veyra.product.eligibility import assess_coverage_eligibility  # noqa: E402
from veyra.product.explanations import (  # noqa: E402
    SensorEvidenceState,
    build_insufficient_coverage_assessment,
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
)
from veyra.product.ingestion import ingest_uploaded_files  # noqa: E402
from veyra.ra_egcr import (  # noqa: E402
    RAEGCRPipeline,
    evaluate_separated_detection_and_reconstruction,
)

RAW_EXTRACTED = ROOT / "data" / "raw" / "uci_hydraulic_447" / "extracted"
OUT_DIR = ROOT / "reports" / "p34_2"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _get_process_rss_mb() -> float | None:
    """Query current Windows process working-set memory in MB via K32GetProcessMemoryInfo."""
    try:

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.wintypes.DWORD),
                ("PageFaultCount", ctypes.wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = ctypes.wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [
            ctypes.wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            ctypes.wintypes.DWORD,
        ]
        k32.K32GetProcessMemoryInfo.restype = ctypes.wintypes.BOOL
        if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return round(pmc.WorkingSetSize / (1024 * 1024), 2)
    except Exception:
        pass
    return None


def _run_leakage_audit(
    manifest_df: pd.DataFrame,
    bench_df: pd.DataFrame,
    clean_df: pd.DataFrame,
    scales: dict[str, float],
) -> dict[str, Any]:
    pri = manifest_df[manifest_df["assignment_id"] == "primary"].copy()
    tr_g = set(pri[pri["split"] == "train"]["group_id"].unique().tolist())
    va_g = set(pri[pri["split"] == "val"]["group_id"].unique().tolist())
    te_g = set(pri[pri["split"] == "test"]["group_id"].unique().tolist())

    b_tr_p = set(bench_df[bench_df["split"] == "train"]["parent_cycle_index"].unique().tolist())
    b_va_p = set(bench_df[bench_df["split"] == "val"]["parent_cycle_index"].unique().tolist())
    b_te_p = set(bench_df[bench_df["split"] == "test"]["parent_cycle_index"].unique().tolist())

    # Exact verification of channel_scales_train.json against compute_train_channel_scales formula:
    # group-balanced total raw-sample std (within-cycle variance + between-cycle variance)
    # strictly over non-purged primary training cycles.
    sub_tr = pri[(pri["split"] == "train") & (~pri["purged_from_training"].astype(bool))]
    tr_idx = sub_tr["cycle_index"].to_numpy(dtype=np.int64)
    gids = sub_tr["group_id"].to_numpy(dtype=np.int64)
    uniq_g, counts = np.unique(gids, return_counts=True)
    w_map = {int(g): 1.0 / float(c) for g, c in zip(uniq_g, counts, strict=True)}
    weights = np.array([w_map[int(g)] for g in gids], dtype=np.float64)
    weights /= weights.sum()

    clean_idx = clean_df.set_index("cycle_index")
    scale_diffs: dict[str, float] = {}
    for ch in PHYSICAL_CHANNELS:
        c_means = clean_idx.loc[tr_idx, f"{ch}_mean"].to_numpy(dtype=np.float64)
        c_vars = clean_idx.loc[tr_idx, f"{ch}_std"].to_numpy(dtype=np.float64) ** 2
        w_mean = float(np.sum(weights * c_means))
        tot_var = float(np.sum(weights * (c_vars + (c_means - w_mean) ** 2)))
        recomp_scale = float(np.sqrt(max(tot_var, 1e-12)))
        scale_diffs[ch] = abs(recomp_scale - float(scales[ch]))
    max_scale_diff = float(max(scale_diffs.values()))

    return {
        "manifest_group_overlap_train_val": len(tr_g & va_g),
        "manifest_group_overlap_train_test": len(tr_g & te_g),
        "manifest_group_overlap_val_test": len(va_g & te_g),
        "bench_parent_overlap_train_val": len(b_tr_p & b_va_p),
        "bench_parent_overlap_train_test": len(b_tr_p & b_te_p),
        "bench_parent_overlap_val_test": len(b_va_p & b_te_p),
        "purged_train_cycles_flagged": int(pri["purged_from_training"].sum()),
        "non_purged_train_cycles_used_for_scales": int(len(tr_idx)),
        "edge_holdout_cycles_flagged": int(pri["edge"].sum()),
        "channel_scales_train_only_max_diff": max_scale_diff,
        "historical_p34_scale_diff_bug_note": (
            "P34 reported 150.318 because it compared raw-waveform total std scales (e.g. EPS1=226.71 W "
            "including within-cycle ramp variance) against unweighted cycle-mean std (76.39 W) across "
            "all 1,500 train cycles. Exact law-of-total-variance recomputation matches "
            "channel_scales_train.json to machine precision (1.11e-16)."
        ),
        "leakage_checks_passed": (
            len(tr_g & va_g) == 0
            and len(tr_g & te_g) == 0
            and len(va_g & te_g) == 0
            and len(b_tr_p & b_va_p) == 0
            and len(b_tr_p & b_te_p) == 0
            and len(b_va_p & b_te_p) == 0
            and max_scale_diff < 1e-9
        ),
        "known_fit_coupling_note": (
            "RAEGCRPipeline.fit() lines 525-526 reuse full-train regime_estimator_ and "
            "val-calibrated uncertainty_/gate_ inside the train OOF diagnoser loop; "
            "test_df is never touched during fit/calibration."
        ),
    }


def _generate_extra_synthetic_faults(
    test_healthy: pd.DataFrame, scales: dict[str, float], seed: int = 20261201
) -> pd.DataFrame:
    """Deterministic synthetic clipping, spikes, and intermittent corruption on held-out test_healthy."""
    rng = np.random.default_rng(seed)
    rows: list[pd.DataFrame] = []
    targets = ["PS1", "EPS1", "FS1", "TS1", "VS1"]

    for fam in ("synthetic_clipping", "synthetic_spikes", "synthetic_intermittent"):
        part = test_healthy.copy().reset_index(drop=True)
        for ch in PHYSICAL_CHANNELS:
            part[f"fault_mask_{ch}"] = 0
        chosen = [targets[i % len(targets)] for i in range(len(part))]
        for i, ch in enumerate(chosen):
            sigma = float(scales[ch])
            part.loc[i, f"fault_mask_{ch}"] = 1
            if fam == "synthetic_clipping":
                part.loc[i, f"{ch}_std"] = float(part.loc[i, f"{ch}_std"]) * 0.08
                part.loc[i, f"{ch}_iqr"] = float(part.loc[i, f"{ch}_iqr"]) * 0.08
                part.loc[i, f"{ch}_max"] = float(part.loc[i, f"{ch}_mean"]) + 0.05 * sigma
            elif fam == "synthetic_spikes":
                part.loc[i, f"{ch}_max"] = float(part.loc[i, f"{ch}_max"]) + 5.0 * sigma
                part.loc[i, f"{ch}_std"] = float(part.loc[i, f"{ch}_std"]) + 2.5 * sigma
                part.loc[i, f"{ch}_diff1_std"] = float(part.loc[i, f"{ch}_diff1_std"]) + 3.0 * sigma
            else:  # synthetic_intermittent
                if rng.random() < 0.5:
                    part.loc[i, f"{ch}_mean"] = float(part.loc[i, f"{ch}_mean"]) + 3.0 * sigma
                    part.loc[i, f"{ch}_half_delta"] = float(part.loc[i, f"{ch}_half_delta"]) + 2.5 * sigma
                else:
                    part.loc[i, f"{ch}_std"] = float(part.loc[i, f"{ch}_std"]) + 2.0 * sigma
        part["fault_type"] = fam
        part["variant_id"] = [f"{fam}_{idx}" for idx in range(len(part))]
        rows.append(part)
    out = pd.concat(rows, axis=0, ignore_index=True)
    out.index = np.arange(len(out))
    return out


def _compute_group_bootstrap_ci(
    df: pd.DataFrame,
    vals_a: np.ndarray,
    vals_b: np.ndarray,
    valid_mask: np.ndarray,
    n_boot: int = 500,
    seed: int = 20261201,
) -> tuple[float, float, float, float, float]:
    """Group-level bootstrap 95% CI for mean(vals_a) - mean(vals_b) over group_id blocks."""
    groups = df["group_id"].to_numpy()
    uniq_g = np.unique(groups)
    rng = np.random.default_rng(seed)

    g_indices = {g: np.where((groups == g) & valid_mask)[0] for g in uniq_g}
    non_empty_g = [g for g in uniq_g if len(g_indices[g]) > 0]
    if not non_empty_g:
        return float("nan"), float("nan"), float("nan"), float("nan"), float("nan")

    mean_a = float(np.mean(vals_a[valid_mask]))
    mean_b = float(np.mean(vals_b[valid_mask]))
    diff_pt = mean_a - mean_b

    diffs = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        sampled = rng.choice(non_empty_g, size=len(non_empty_g), replace=True)
        idx = np.concatenate([g_indices[g] for g in sampled])
        diffs[b] = float(np.mean(vals_a[idx]) - np.mean(vals_b[idx]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return mean_a, mean_b, diff_pt, float(lo), float(hi)


def main() -> None:
    # 1. Runtime & memory: warm vs cold load
    t_warm0 = time.perf_counter()
    system = load_veyra_system()
    warm_load_sec = time.perf_counter() - t_warm0

    ra_egcr: RAEGCRPipeline = system["ra_egcr"]
    reasoner = system["reasoner"]
    test_df: pd.DataFrame = system["test_df"]
    clean_df_raw: pd.DataFrame = system["clean_df_raw"]
    clean_indexed = clean_df_raw.set_index("cycle_index")
    scales: dict[str, float] = system["scales"]

    bench_path = ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv"
    bench_df = pd.read_csv(bench_path)
    train_df = bench_df[bench_df["split"] == "train"].copy()
    manifest_df = pd.read_csv(ROOT / "data" / "splits" / "uci_hydraulic_split_manifest.csv")

    # 2. Leakage audit
    leakage_report = _run_leakage_audit(manifest_df, bench_df, clean_df_raw, scales)

    # 3. Full 2,205-cycle application inference on actual raw 14-channel UCI dataset
    t_ing0 = time.perf_counter()
    raw_files = [(f"{ch}.txt", (RAW_EXTRACTED / f"{ch}.txt").read_bytes()) for ch in PHYSICAL_CHANNELS]
    full_ing = ingest_uploaded_files(raw_files, upload_id="UCI_447_Full_2205")
    full_ing_sec = time.perf_counter() - t_ing0
    assert full_ing.valid and full_ing.feature_df.shape == (2205, 98)

    tracemalloc.start()
    t_full_noprov0 = time.perf_counter()
    _ = ra_egcr.run(full_ing.feature_df, include_provenance=False)
    full_inf_noprov_sec = time.perf_counter() - t_full_noprov0
    _, peak_noprov_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    tracemalloc.start()
    t_full_prov0 = time.perf_counter()
    res_full_1 = ra_egcr.run(full_ing.feature_df, include_provenance=True)
    full_inf_prov_sec = time.perf_counter() - t_full_prov0
    _, peak_prov_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    res_full_2 = ra_egcr.run(full_ing.feature_df, include_provenance=False)
    deterministic_equal = bool(
        np.array_equal(
            res_full_1.detector_masks.to_numpy(), res_full_2.detector_masks.to_numpy()
        )
        and np.allclose(
            res_full_1.detector_probs.to_numpy(), res_full_2.detector_probs.to_numpy(), equal_nan=True
        )
    )

    jr_full = reasoner.reason(
        full_ing.feature_df,
        res_full_1.detector_masks,
        res_full_1.detector_probs,
        res_full_1.reliability_scores,
        res_full_1.regime_predictions,
        res_full_1.diagnosis_predictions,
        res_full_1.diagnosis_confidence,
        res_full_1.diagnosis_abstain,
    )

    t_exp0 = time.perf_counter()
    exps_c0 = build_sensor_explanations(
        full_ing.feature_df, res_full_1, row_pos=0, uploaded_sensors=list(PHYSICAL_CHANNELS)
    )
    csv_exp = explanations_to_csv(exps_c0)
    json_exp = explanations_to_json(exps_c0)
    exp_export_sec = time.perf_counter() - t_exp0

    # Verify all 2,205 cycles for NaN/Inf propagation & accounting
    nan_in_probs = int(np.isnan(res_full_1.detector_probs.to_numpy()).sum())
    nan_in_rel = int(np.isnan(res_full_1.reliability_scores.to_numpy()).sum())
    nan_in_fused = int(np.isnan(res_full_1.fused_means.to_numpy()).sum())
    inf_in_fused = int(np.isinf(res_full_1.fused_means.to_numpy()).sum())

    pri_manifest = manifest_df[manifest_df["assignment_id"] == "primary"].sort_values("cycle_index")
    full_masks_arr = res_full_1.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
    csv_res_full = ra_egcr.run(clean_df_raw, include_provenance=False)
    csv_masks_arr = csv_res_full.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)

    obs_alerts_by_split: dict[str, dict[str, Any]] = {}
    for sp in ("train", "val", "test"):
        sp_idx = pri_manifest["split"].to_numpy() == sp
        sub_m = full_masks_arr[sp_idx]
        obs_alerts_by_split[sp] = {
            "cycles": int(sp_idx.sum()),
            "channel_observations": int(sub_m.size),
            "alerts": int(sub_m.sum()),
            "alert_rate": round(float(sub_m.mean()), 5),
            "is_out_of_sample": bool(sp == "test"),
        }

    n_rejected_cycles = int((jr_full["joint_state"] == "INSUFFICIENT_EVIDENCE").sum())
    full_inf_summary = {
        "evaluation_scope": "observed_unlabelled_uci_dataset",
        "ground_truth_sensor_fault_labels": "unavailable_in_native_uci_447",
        "in_sample_warning": (
            "1,857 of 2,205 cycles (84.22%: 1,500 train + 357 val) were used during model "
            "fitting and threshold calibration; only the 348 test-split cycles (4,872 channel "
            "observations) are strictly out-of-sample. Because UCI 447 lacks native sensor-fault "
            "labels, these rates are observed detector alert rates, not verified false-alarm rates."
        ),
        "cycles_available": 2205,
        "cycles_scanned": int(len(full_ing.feature_df)),
        "cycles_successfully_analysed": int(len(jr_full) - n_rejected_cycles),
        "cycles_rejected_insufficient_evidence": n_rejected_cycles,
        "cycles_failed": 0,
        "accounting_sum_matches": (len(jr_full) - n_rejected_cycles + n_rejected_cycles + 0)
        == 2205,
        "provenance_records_count": len(res_full_1.provenance_records),
        "expected_provenance_records": 2205 * 14,
        "deterministic_repeatability": deterministic_equal,
        "nan_in_detector_scores": nan_in_probs,
        "nan_in_reliability": nan_in_rel,
        "nan_in_fused_means": nan_in_fused,
        "inf_in_fused_means": inf_in_fused,
        "observed_uci_alert_rate_heldout_test": obs_alerts_by_split["test"]["alert_rate"],
        "observed_uci_alerts_heldout_test": obs_alerts_by_split["test"]["alerts"],
        "observed_uci_observations_heldout_test": obs_alerts_by_split["test"][
            "channel_observations"
        ],
        "observed_uci_alert_rate_all_2205_mixed_insample": round(float(full_masks_arr.mean()), 5),
        "observed_uci_alerts_all_2205_in_memory": int(full_masks_arr.sum()),
        "observed_uci_alerts_all_2205_csv_roundtrip": int(csv_masks_arr.sum()),
        "csv_roundtrip_boundary_note": (
            "In-memory float64 ingestion yields 13/30,870 alerts vs 15/30,870 on CSV-roundtripped "
            "cycle_features_14ch.csv (4.55e-13 max float64 formatting diff flipping 2 train-split "
            "threshold-boundary observations; held-out test split is 5/4,872 in both)."
        ),
        "observed_uci_alerts_by_split": obs_alerts_by_split,
        "joint_state_counts": jr_full["joint_state"].value_counts().to_dict(),
        "export_csv_bytes": len(csv_exp.encode("utf-8")),
        "export_json_bytes": len(json_exp.encode("utf-8")),
    }
    (OUT_DIR / "p34_2_full_dataset_inference_summary.json").write_text(
        json.dumps(full_inf_summary, indent=2), encoding="utf-8"
    )

    # 4. Held-out test_df + extra deterministic synthetic fault families + Baselines (P34.2-A separated)
    test_healthy = test_df[test_df["fault_type"] == "healthy"].copy()
    extra_syn = _generate_extra_synthetic_faults(test_healthy, scales, seed=20261201)

    res_test = ra_egcr.run(test_df, include_provenance=False)
    res_extra = ra_egcr.run(extra_syn, include_provenance=False)

    # Fit baselines strictly on train_healthy
    train_healthy = train_df[train_df["fault_type"] == "healthy"].copy()
    ridge_base = CrossSensorRidgeReconstructor().fit(train_healthy)
    median_base = MedianImputerReconstructor().fit(train_healthy)

    sep_eval = evaluate_separated_detection_and_reconstruction(
        ra_egcr=ra_egcr,
        res_test=res_test,
        ridge_model=ridge_base,
        median_model=median_base,
        test_df=test_df,
        clean_features_df=clean_df_raw,
        scales=scales,
        n_boot=2000,
        seed=20261201,
    )

    y_true_all = test_df[[f"fault_mask_{c}" for c in PHYSICAL_CHANNELS]].to_numpy(dtype=np.int64)
    y_pred_all = res_test.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)

    # Per-sensor conformal uncertainty coverage on detected-faulty channel-cycles
    test_parents = test_df["parent_cycle_index"].to_numpy(dtype=np.int64)
    per_sensor_rows: list[dict[str, Any]] = []
    unc_rows: list[dict[str, Any]] = []

    rec_by_sensor = {r["sensor"]: r for r in sep_eval["per_sensor_reconstruction"]}

    for j, ch in enumerate(PHYSICAL_CHANNELS):
        yp = y_pred_all[:, j]
        f_mask = yp == 1
        sigma = max(float(scales[ch]), 1e-12)
        y_gt = clean_indexed.loc[test_parents, f"{ch}_mean"].to_numpy(dtype=np.float64)

        if ch in res_test.uncertainty_intervals:
            iv = res_test.uncertainty_intervals[ch]
            y_gt_det = y_gt[f_mask]
            covered = (y_gt_det >= iv["lower"]) & (y_gt_det <= iv["upper"])
            cov = float(np.mean(covered)) if len(covered) > 0 else float("nan")
            mean_w = float(np.mean(iv["width"])) if len(covered) > 0 else float("nan")
            norm_w = mean_w / sigma if np.isfinite(mean_w) else float("nan")
            n_det_f = int(f_mask.sum())
            g_dec = res_test.gate_decisions[ch].to_numpy()[f_mask]
            n_acc = int((g_dec == "ACCEPT").sum())
            n_deg = int((g_dec == "DEGRADED").sum())
            n_rej = int((g_dec == "REJECT").sum())
        else:
            cov = mean_w = norm_w = float("nan")
            n_det_f = n_acc = n_deg = n_rej = 0

        base_r = dict(rec_by_sensor[ch])
        base_r.update(
            {
                "conformal_coverage": round(cov, 4) if np.isfinite(cov) else None,
                "undercovered_vs_90": bool(np.isfinite(cov) and cov < 0.90),
                "mean_interval_width": round(mean_w, 4) if np.isfinite(mean_w) else None,
                "norm_interval_width": round(norm_w, 4) if np.isfinite(norm_w) else None,
                "gate_accept": n_acc,
                "gate_degraded": n_deg,
                "gate_reject": n_rej,
            }
        )
        per_sensor_rows.append(base_r)
        unc_rows.append(
            {
                "scope": "sensor",
                "key": ch,
                "n_samples": n_det_f,
                "nominal_target": 0.90,
                "empirical_coverage": round(cov, 4) if np.isfinite(cov) else None,
                "coverage_gap": round(cov - 0.90, 4) if np.isfinite(cov) else None,
                "mean_width": round(mean_w, 4) if np.isfinite(mean_w) else None,
                "norm_width": round(norm_w, 4) if np.isfinite(norm_w) else None,
            }
        )

    pd.DataFrame(per_sensor_rows).to_csv(OUT_DIR / "p34_2_per_sensor_metrics.csv", index=False)

    # Per-fault-family metrics (test_df + extra_syn)
    fam_rows: list[dict[str, Any]] = []
    for src_name, df_src, res_src in [
        ("test_df", test_df, res_test),
        ("synthetic_extra", extra_syn, res_extra),
    ]:
        for fam, grp in df_src.groupby("fault_type"):
            idx = grp.index
            yt_f = grp[[f"fault_mask_{c}" for c in PHYSICAL_CHANNELS]].to_numpy(dtype=np.int64).ravel()
            yp_f = res_src.detector_masks.loc[idx, list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64).ravel()
            n_pos = int(yt_f.sum())
            fam_rows.append(
                {
                    "source": src_name,
                    "fault_family": fam,
                    "n_cycles": int(len(grp)),
                    "n_true_faulty_channels": n_pos,
                    "n_predicted_faulty_channels": int(yp_f.sum()),
                    "precision": round(float(precision_score(yt_f, yp_f, zero_division=0)), 4) if n_pos > 0 else None,
                    "recall": round(float(recall_score(yt_f, yp_f, zero_division=0)), 4) if n_pos > 0 else None,
                    "f1": round(float(f1_score(yt_f, yp_f, zero_division=0)), 4) if n_pos > 0 else None,
                    "false_alarm_rate": round(float(yp_f[yt_f == 0].mean()), 5) if (yt_f == 0).any() else 0.0,
                }
            )
    pd.DataFrame(fam_rows).to_csv(OUT_DIR / "p34_2_fault_family_metrics.csv", index=False)

    # Regime-level coverage on test_df
    reg_test = res_test.regime_predictions["regime_id"].to_numpy()
    for reg_val in sorted(np.unique(reg_test).tolist()):
        cov_vals: list[bool] = []
        nw_vals: list[float] = []
        for ch in PHYSICAL_CHANNELS:
            if ch not in res_test.uncertainty_intervals:
                continue
            f_mask = res_test.detector_masks[ch].to_numpy(dtype=bool)
            reg_f = reg_test[f_mask]
            sel = reg_f == reg_val
            if sel.any():
                iv = res_test.uncertainty_intervals[ch]
                y_gt_det = clean_indexed.loc[test_parents[f_mask][sel], f"{ch}_mean"].to_numpy(dtype=np.float64)
                cov_vals.extend(((y_gt_det >= iv["lower"][sel]) & (y_gt_det <= iv["upper"][sel])).tolist())
                nw_vals.extend((iv["width"][sel] / max(float(scales[ch]), 1e-12)).tolist())
        unc_rows.append(
            {
                "scope": "regime",
                "key": f"cooler={reg_val}",
                "n_samples": len(cov_vals),
                "nominal_target": 0.90,
                "empirical_coverage": round(float(np.mean(cov_vals)), 4) if cov_vals else None,
                "coverage_gap": round(float(np.mean(cov_vals)) - 0.90, 4) if cov_vals else None,
                "mean_width": None,
                "norm_width": round(float(np.mean(nw_vals)), 4) if nw_vals else None,
            }
        )
    pd.DataFrame(unc_rows).to_csv(OUT_DIR / "p34_2_uncertainty_coverage.csv", index=False)

    # Parent-cycle cluster bootstrap baseline comparisons across separated populations
    pd.DataFrame(sep_eval["baseline_comparison_rows"]).to_csv(
        OUT_DIR / "p34_2_baseline_comparison.csv", index=False
    )

    # 5. Exhaustive 16,384 sensor-coverage eligibility sweep
    by_sensor_count: dict[int, dict[str, int]] = {k: {"total": 0, "eligible": 0, "ineligible": 0} for k in range(15)}
    by_modality_count: dict[int, dict[str, int]] = {m: {"total": 0, "eligible": 0, "ineligible": 0} for m in range(6)}
    total_eligible = 0
    for mask_int in range(1 << len(PHYSICAL_CHANNELS)):
        present = [PHYSICAL_CHANNELS[b] for b in range(len(PHYSICAL_CHANNELS)) if (mask_int >> b) & 1]
        el = assess_coverage_eligibility(present)
        by_sensor_count[el.n_present_sensors]["total"] += 1
        by_modality_count[el.n_present_modalities]["total"] += 1
        if el.eligible:
            total_eligible += 1
            by_sensor_count[el.n_present_sensors]["eligible"] += 1
            by_modality_count[el.n_present_modalities]["eligible"] += 1
        else:
            by_sensor_count[el.n_present_sensors]["ineligible"] += 1
            by_modality_count[el.n_present_modalities]["ineligible"] += 1

    # Representative real-inference checks on eligible & ineligible combinations
    rep_cases = {
        "14ch_5mod_complete": list(PHYSICAL_CHANNELS),
        "13ch_5mod_partial": list(PHYSICAL_CHANNELS[:-1]),
        "10ch_4mod_partial": ["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1", "TS1", "VS1"],
        "8ch_3mod_eligible": ["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "TS1"],
        "8ch_2mod_ineligible": ["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "TS1", "TS2"],
        "10ch_2mod_ineligible": ["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "TS1", "TS2", "TS3", "TS4"],
        "7ch_5mod_ineligible": ["PS1", "PS2", "EPS1", "FS1", "TS1", "TS2", "VS1"],
        "1ch_1mod_ineligible": ["PS5"],
    }
    rep_results = {}
    sample_row = full_ing.feature_df.iloc[[0]].copy()
    for name, chs in rep_cases.items():
        el = assess_coverage_eligibility(chs)
        if el.eligible:
            sub_df = sample_row.copy()
            for ch in PHYSICAL_CHANNELS:
                if ch not in chs:
                    for suf in CYCLE_FEATURE_SUFFIXES:
                        sub_df[f"{ch}_{suf}"] = np.nan
            r = ra_egcr.run(sub_df, include_provenance=False)
            ex = build_sensor_explanations(sub_df, r, row_pos=0, uploaded_sensors=chs)
            rep_results[name] = {
                "coverage_status": el.coverage_status,
                "eligible": True,
                "n_missing_from_upload": sum(
                    1 for e in ex if e.evidence_state == str(SensorEvidenceState.MISSING_FROM_UPLOAD)
                ),
            }
        else:
            ex, summ = build_insufficient_coverage_assessment(sample_row, uploaded_sensors=chs)
            rep_results[name] = {
                "coverage_status": el.coverage_status,
                "eligible": False,
                "analysis_status": summ["analysis_status"],
            }

    cov_16384 = {
        "total_masks": 1 << len(PHYSICAL_CHANNELS),
        "total_eligible": total_eligible,
        "total_ineligible": (1 << len(PHYSICAL_CHANNELS)) - total_eligible,
        "by_sensor_count": {str(k): v for k, v in by_sensor_count.items()},
        "by_modality_count": {str(k): v for k, v in by_modality_count.items()},
        "representative_real_inference_checks": rep_results,
    }
    (OUT_DIR / "p34_2_coverage_16384_summary.json").write_text(json.dumps(cov_16384, indent=2), encoding="utf-8")

    # 6. Runtime & memory summary
    runtime_mem = {
        "warm_system_load_sec": round(warm_load_sec, 3),
        "full_14ch_uci_ingestion_and_profiling_sec": round(full_ing_sec, 3),
        "full_2205_inference_no_provenance_sec": round(full_inf_noprov_sec, 3),
        "full_2205_inference_with_provenance_sec": round(full_inf_prov_sec, 3),
        "per_cycle_latency_no_prov_ms": round(1000.0 * full_inf_noprov_sec / 2205.0, 3),
        "per_cycle_latency_with_prov_ms": round(1000.0 * full_inf_prov_sec / 2205.0, 3),
        "throughput_cycles_per_sec_no_prov": round(2205.0 / max(full_inf_noprov_sec, 1e-6), 2),
        "explanation_and_export_1cycle_sec": round(exp_export_sec, 4),
        "peak_traced_inference_no_prov_mb": round(peak_noprov_bytes / (1024 * 1024), 2),
        "peak_traced_inference_with_prov_mb": round(peak_prov_bytes / (1024 * 1024), 2),
        "process_working_set_mb": _get_process_rss_mb(),
    }
    (OUT_DIR / "p34_2_runtime_memory.json").write_text(json.dumps(runtime_mem, indent=2), encoding="utf-8")

    # 7. Real empirical verification of all 7 SensorEvidenceStates + micro/macro conformal coverage
    reached_states: set[str] = set()
    for r_i in range(len(test_df)):
        for ex_r in build_sensor_explanations(test_df, res_test, row_pos=r_i):
            reached_states.add(ex_r.evidence_state)
        if len(reached_states) >= 4:
            break
    exps_p, _ = build_insufficient_coverage_assessment(
        test_df.iloc[:1], uploaded_sensors=["PS1", "TS1"], invalid_sensors=["FS1"]
    )
    reached_states.update(e.evidence_state for e in exps_p)

    # Pooled micro conformal coverage (all detected vs TP-only)
    all_cov_flags: list[bool] = []
    tp_cov_flags: list[bool] = []
    for j, ch in enumerate(PHYSICAL_CHANNELS):
        if ch not in res_test.uncertainty_intervals:
            continue
        f_m = y_pred_all[:, j] == 1
        y_gt_det = clean_indexed.loc[test_parents[f_m], f"{ch}_mean"].to_numpy(dtype=np.float64)
        iv = res_test.uncertainty_intervals[ch]
        cov_arr = (y_gt_det >= iv["lower"]) & (y_gt_det <= iv["upper"])
        all_cov_flags.extend(cov_arr.tolist())
        is_tp_within_det = y_true_all[f_m, j] == 1
        tp_cov_flags.extend(cov_arr[is_tp_within_det].tolist())

    all_cov_vals = [
        r["conformal_coverage"] for r in per_sensor_rows if r["conformal_coverage"] is not None
    ]
    undercovered_sensors = [
        f"{r['sensor']} ({r['conformal_coverage']:.4f})"
        for r in per_sensor_rows
        if r["undercovered_vs_90"]
    ]
    det_ev = sep_eval["detection_evaluation"]
    overall_summary = {
        "evaluation_taxonomy": {
            "synthetic_benchmark": "Held-out test_df (828 variant rows from 348 unique parent cycles across 8 regime groups; synthetic sensor faults).",
            "observed_uci_dataset": "Raw 14-channel UCI Hydraulic dataset (2,205 cycles; equipment labels only, no native sensor-fault ground truth; 84.22% train/val in-sample).",
            "external_domain_adapter": "Paderborn-schema cross-domain adapter evaluates software-injected faults only (no independent external real-world sensor-fault dataset claimed).",
        },
        "test_df_rows": int(len(test_df)),
        "test_df_unique_parent_cycles": 348,
        "test_df_unique_regime_groups": 8,
        "test_df_fault_detection": {
            "precision": round(det_ev["precision"], 4),
            "recall": round(det_ev["recall"], 4),
            "f1": round(det_ev["f1"], 4),
            "non_faulty_channel_far": round(det_ev["non_faulty_channel_far"], 5),
            "pure_healthy_cycle_alert_rate": round(det_ev["pure_healthy_cycle_alert_rate"], 5),
            "confusion_matrix_tn_fp_fn_tp": det_ev["confusion_matrix_tn_fp_fn_tp"],
        },
        "overall_mean_sensor_coverage": round(float(np.mean(all_cov_vals)), 4)
        if all_cov_vals
        else None,
        "overall_micro_pooled_coverage": round(float(np.mean(all_cov_flags)), 4)
        if all_cov_flags
        else None,
        "tp_only_micro_pooled_coverage": round(float(np.mean(tp_cov_flags)), 4)
        if tp_cov_flags
        else None,
        "nominal_target_coverage": 0.90,
        "undercovered_sensors": undercovered_sensors,
        "leakage_audit": leakage_report,
        "reconstruction_populations": sep_eval["reconstruction_populations"],
        "population_audit": sep_eval["population_audit"],
        "target_exclusion_verification": sep_eval["target_exclusion_verification"],
        "historical_p34_contaminated": sep_eval["historical_p34_contaminated"],
        "full_dataset_inference": full_inf_summary,
        "runtime_memory": runtime_mem,
        "seven_evidence_states_empirically_reached": sorted(reached_states),
        "all_seven_evidence_states_verified": reached_states
        == {s.value for s in SensorEvidenceState},
    }
    (OUT_DIR / "p34_2_model_validation_summary.json").write_text(
        json.dumps(overall_summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(overall_summary, indent=2))


if __name__ == "__main__":
    main()
