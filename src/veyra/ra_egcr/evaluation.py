"""Rigorous, contamination-free detection and reconstruction evaluation for RA-EGCR (P34.2-A).

Separates fault-detection evaluation from conditional and oracle-masked reconstruction
evaluation, enforces identical samples/masks/scales across primary and baseline models,
verifies zero target-channel input leakage, and computes paired cluster bootstrap
confidence intervals by independent ``parent_cycle_index`` (and ``group_id`` sensitivity).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.reconstruction import mask_faulty_channels
from veyra.ra_egcr.pipeline import RAEGCRPipeline, RAEGCRResult


def audit_benchmark_cell_populations(
    eval_df: pd.DataFrame,
    detector_masks: pd.DataFrame,
    gate_decisions: pd.DataFrame,
) -> dict[str, Any]:
    """Trace every (row, channel) observation in ``eval_df`` and record inclusion/exclusion."""
    y_true = eval_df[[f"fault_mask_{c}" for c in PHYSICAL_CHANNELS]].to_numpy(dtype=np.int64)
    y_pred = detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
    gates = gate_decisions[list(PHYSICAL_CHANNELS)].to_numpy(dtype=object)
    parents = eval_df["parent_cycle_index"].to_numpy(dtype=np.int64)
    groups = eval_df["group_id"].to_numpy(dtype=np.int64)

    n_rows, n_ch = y_true.shape
    total_cells = int(n_rows * n_ch)

    tn_mask = (y_true == 0) & (y_pred == 0)
    fp_mask = (y_true == 0) & (y_pred == 1)
    fn_mask = (y_true == 1) & (y_pred == 0)
    tp_mask = (y_true == 1) & (y_pred == 1)

    n_tn = int(tn_mask.sum())
    n_fp = int(fp_mask.sum())
    n_fn = int(fn_mask.sum())
    n_tp = int(tp_mask.sum())
    if n_tn + n_fp + n_fn + n_tp != total_cells:
        raise AssertionError("Cell partition does not sum to total cells.")

    tp_acc = int((tp_mask & (gates == "ACCEPT")).sum())
    tp_deg = int((tp_mask & (gates == "DEGRADED")).sum())
    tp_rej = int((tp_mask & (gates == "REJECT")).sum())
    if tp_acc + tp_deg + tp_rej != n_tp:
        raise AssertionError(
            f"TP gate partition mismatch: {tp_acc} + {tp_deg} + {tp_rej} != {n_tp}"
        )

    fp_acc = int((fp_mask & (gates == "ACCEPT")).sum())
    fp_deg = int((fp_mask & (gates == "DEGRADED")).sum())
    fp_rej = int((fp_mask & (gates == "REJECT")).sum())

    fn_by_sensor = {
        ch: int(fn_mask[:, j].sum())
        for j, ch in enumerate(PHYSICAL_CHANNELS)
        if fn_mask[:, j].any()
    }
    fn_by_fault_type: dict[str, int] = {}
    for ft, grp in eval_df.groupby("fault_type"):
        pos = eval_df.index.get_indexer(grp.index)
        cnt = int(fn_mask[pos].sum())
        if cnt > 0:
            fn_by_fault_type[str(ft)] = cnt

    parent_mat = np.repeat(parents[:, None], n_ch, axis=1)
    group_mat = np.repeat(groups[:, None], n_ch, axis=1)

    return {
        "n_rows": int(n_rows),
        "n_channels": int(n_ch),
        "total_channel_observations": total_cells,
        "unique_parent_cycles_total": int(len(np.unique(parents))),
        "unique_regime_groups_total": int(len(np.unique(groups))),
        "cell_counts": {
            "true_negative_tn": n_tn,
            "false_positive_fp": n_fp,
            "false_negative_fn": n_fn,
            "true_positive_tp": n_tp,
            "true_faults_total_tp_plus_fn": n_tp + n_fn,
            "detected_faults_total_tp_plus_fp": n_tp + n_fp,
            "partition_sum_verified": (n_tn + n_fp + n_fn + n_tp) == total_cells,
        },
        "tp_gate_breakdown": {
            "accept": tp_acc,
            "degraded": tp_deg,
            "reject": tp_rej,
            "selective_accepted_or_degraded": tp_acc + tp_deg,
        },
        "fp_gate_breakdown": {
            "accept": fp_acc,
            "degraded": fp_deg,
            "reject": fp_rej,
        },
        "fn_breakdown": {
            "total_fn_cells": n_fn,
            "by_fault_type": fn_by_fault_type,
            "by_sensor": fn_by_sensor,
        },
        "population_cluster_counts": {
            "detected_tp_parent_cycles": int(len(np.unique(parent_mat[tp_mask]))),
            "detected_tp_regime_groups": int(len(np.unique(group_mat[tp_mask]))),
            "oracle_fault_parent_cycles": int(len(np.unique(parent_mat[y_true == 1]))),
            "oracle_fault_regime_groups": int(len(np.unique(group_mat[y_true == 1]))),
            "selective_gated_tp_parent_cycles": int(
                len(np.unique(parent_mat[tp_mask & (gates != "REJECT")]))
            ),
        },
        "exclusion_reasons": {
            "true_negative_tn": (
                f"{n_tn} cells excluded from faulty-channel reconstruction metrics: "
                "channel is uncorrupted (y_true=0) and unflagged (y_pred=0; direct observation)."
            ),
            "false_positive_fp": (
                f"{n_fp} cells excluded from corrupted-target reconstruction metrics because "
                "y_true=0 (no synthetic fault injected); audited separately under "
                "false_positive_perturbation_audit."
            ),
            "false_negative_fn_in_conditional_tp": (
                f"{n_fn} cells excluded from conditional detected-and-reconstructed (TP) metrics "
                "because y_pred=0 (detector missed the fault, so RAEGCRPipeline did not invoke "
                "MultiPathwayReconstructor and passed through raw observed input). Included in "
                "oracle_masked_faults (with oracle masking) and end_to_end_symmetric_restoration."
            ),
            "rejected_tp_in_selective_gated": (
                f"{tp_rej} TP cells excluded from selective_gated_tp metrics because EvidenceGate "
                "issued REJECT (abstention due to insufficient donors, wide interval, or "
                "pathway disagreement)."
            ),
        },
    }


def verify_reconstructor_target_exclusion(
    reconstructors: dict[str, Any],
    sample_df: pd.DataFrame,
) -> dict[str, Any]:
    """Verify statically and via perturbation that target sensor features never leak into inputs."""
    sub = sample_df.iloc[: min(16, len(sample_df))].copy()
    max_perturbation_diff = 0.0
    static_violations: list[str] = []

    for model_name, rec in reconstructors.items():
        for ch in PHYSICAL_CHANNELS:
            target_cols = {f"{ch}_{suf}" for suf in CYCLE_FEATURE_SUFFIXES}
            for attr in ("feature_cols_", "primary_cols_", "cross_modal_cols_"):
                col_map = getattr(rec, attr, None)
                if isinstance(col_map, dict) and ch in col_map:
                    leaked = target_cols.intersection(col_map[ch])
                    if leaked:
                        static_violations.append(
                            f"{model_name}.{attr}[{ch}] leaked {sorted(leaked)}"
                        )

            base_pred = np.asarray(rec.predict_channel(sub, ch), dtype=np.float64)
            perturbed = sub.copy()
            for tc in target_cols:
                if tc in perturbed.columns:
                    perturbed[tc] = 1.0e6
            pert_pred = np.asarray(rec.predict_channel(perturbed, ch), dtype=np.float64)
            diff = float(np.max(np.abs(base_pred - pert_pred)))
            max_perturbation_diff = max(max_perturbation_diff, diff)

            if hasattr(rec, "predict_cross_modal_channel"):
                base_xm = np.asarray(rec.predict_cross_modal_channel(sub, ch), dtype=np.float64)
                pert_xm = np.asarray(
                    rec.predict_cross_modal_channel(perturbed, ch), dtype=np.float64
                )
                max_perturbation_diff = max(
                    max_perturbation_diff, float(np.max(np.abs(base_xm - pert_xm)))
                )

    passed = (len(static_violations) == 0) and (max_perturbation_diff == 0.0)
    if not passed:
        raise AssertionError(
            f"Target leakage detected: violations={static_violations}, "
            f"max_diff={max_perturbation_diff}"
        )
    return {
        "target_exclusion_verified": True,
        "models_checked": list(reconstructors.keys()),
        "channels_checked": len(PHYSICAL_CHANNELS),
        "static_column_violations": static_violations,
        "max_target_perturbation_prediction_diff": max_perturbation_diff,
    }


def paired_cluster_bootstrap_ci(
    err_a: np.ndarray,
    err_b: np.ndarray,
    eval_mask: np.ndarray,
    row_cluster_ids: np.ndarray,
    *,
    n_boot: int = 2000,
    seed: int = 20261201,
) -> dict[str, Any]:
    """Paired cluster bootstrap 95% CI for cell-mean difference resampling row clusters.

    Resamples independent ``parent_cycle_index`` (or ``group_id``) clusters with replacement,
    keeping all variant rows and multi-sensor cells derived from the same parent cycle together
    and computing exact ratio-of-sums cell averages in every bootstrap replicate.
    """
    if err_a.shape != err_b.shape or err_a.shape != eval_mask.shape:
        raise ValueError(
            "err_a, err_b, and eval_mask must have identical (n_rows, n_channels) shapes."
        )
    if len(row_cluster_ids) != err_a.shape[0]:
        raise ValueError("row_cluster_ids length must match err_a.shape[0].")

    sel_a = err_a[eval_mask]
    sel_b = err_b[eval_mask]
    if sel_a.size == 0:
        raise ValueError("eval_mask selected zero cells.")
    if not (np.isfinite(sel_a).all() and np.isfinite(sel_b).all()):
        raise ValueError("Non-finite error values encountered inside eval_mask.")

    cluster_mat = np.repeat(np.asarray(row_cluster_ids)[:, None], err_a.shape[1], axis=1)
    sel_clusters = cluster_mat[eval_mask]
    uniq_clusters = np.unique(sel_clusters)
    n_clusters = int(len(uniq_clusters))

    sum_a = np.array(
        [float(sel_a[sel_clusters == u].sum()) for u in uniq_clusters], dtype=np.float64
    )
    sum_b = np.array(
        [float(sel_b[sel_clusters == u].sum()) for u in uniq_clusters], dtype=np.float64
    )
    counts = np.array([int((sel_clusters == u).sum()) for u in uniq_clusters], dtype=np.float64)

    n_cells = int(sel_a.size)
    num_a = float(sum_a.sum())
    num_b = float(sum_b.sum())
    mean_a = num_a / float(n_cells)
    mean_b = num_b / float(n_cells)
    diff_pt = mean_a - mean_b

    rng = np.random.default_rng(seed)
    boot_idx = rng.integers(0, n_clusters, size=(n_boot, n_clusters))
    denom_boot = counts[boot_idx].sum(axis=1)
    boot_mean_a = sum_a[boot_idx].sum(axis=1) / denom_boot
    boot_mean_b = sum_b[boot_idx].sum(axis=1) / denom_boot
    boot_diffs = boot_mean_a - boot_mean_b
    ci_lo, ci_hi = np.percentile(boot_diffs, [2.5, 97.5])

    if ci_hi < 0.0:
        assessment = "RA-EGCR significantly lower error"
    elif ci_lo > 0.0:
        assessment = "Baseline significantly lower error"
    else:
        assessment = "No significant difference"

    return {
        "n_cells": n_cells,
        "n_clusters": n_clusters,
        "n_boot": int(n_boot),
        "seed": int(seed),
        "primary_numerator_sum": num_a,
        "baseline_numerator_sum": num_b,
        "denominator_count": n_cells,
        "primary_mean": mean_a,
        "baseline_mean": mean_b,
        "difference": diff_pt,
        "ci_95_lower": float(ci_lo),
        "ci_95_upper": float(ci_hi),
        "ci_95_formatted": f"[{ci_lo:.4f}, {ci_hi:.4f}]",
        "assessment": assessment,
    }


def _reproduce_historical_p34_contaminated(
    test_df: pd.DataFrame,
    ra_contam_norm_errs: np.ndarray,
    ri_det_norm_errs: np.ndarray,
    me_det_norm_errs: np.ndarray,
    gt_fault_mask: np.ndarray,
    n_boot: int = 500,
    seed: int = 20261201,
) -> dict[str, Any]:
    """Reproduce P34's defective row-averaged FN-contaminated comparison for audit traceability."""
    row_has_gt = gt_fault_mask.any(axis=1)
    ra_row = np.full(len(test_df), np.nan, dtype=np.float64)
    ri_row = np.full(len(test_df), np.nan, dtype=np.float64)
    me_row = np.full(len(test_df), np.nan, dtype=np.float64)
    gt_sub = gt_fault_mask[row_has_gt]
    ra_row[row_has_gt] = np.nanmean(
        np.where(gt_sub, ra_contam_norm_errs[row_has_gt], np.nan), axis=1
    )
    ri_row[row_has_gt] = np.nanmean(np.where(gt_sub, ri_det_norm_errs[row_has_gt], np.nan), axis=1)
    me_row[row_has_gt] = np.nanmean(np.where(gt_sub, me_det_norm_errs[row_has_gt], np.nan), axis=1)

    groups = test_df["group_id"].to_numpy()
    uniq_g = np.unique(groups)
    g_indices = {g: np.where((groups == g) & row_has_gt)[0] for g in uniq_g}
    non_empty_g = [g for g in uniq_g if len(g_indices[g]) > 0]

    out_models: dict[str, Any] = {}
    for bname, barr in [("CrossSensorRidge", ri_row), ("MedianImputer", me_row)]:
        rng = np.random.default_rng(seed)
        m_a = float(np.mean(ra_row[row_has_gt]))
        m_b = float(np.mean(barr[row_has_gt]))
        diffs = np.empty(n_boot, dtype=np.float64)
        for b in range(n_boot):
            sampled = rng.choice(non_empty_g, size=len(non_empty_g), replace=True)
            idx = np.concatenate([g_indices[g] for g in sampled])
            diffs[b] = float(np.mean(ra_row[idx]) - np.mean(barr[idx]))
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        out_models[bname] = {
            "ra_egcr_contaminated": round(m_a, 4),
            "baseline_reconstructed_on_fn": round(m_b, 4),
            "difference": round(m_a - m_b, 4),
            "n_faulty_rows": int(row_has_gt.sum()),
            "ci_95": f"[{lo:.4f}, {hi:.4f}]",
            "historical_assessment": (
                "RA-EGCR significantly lower error" if hi < 0 else "No significant difference"
            ),
        }

    return {
        "status": "INVALIDATED_HISTORICAL_DEFECT",
        "defect_explanation": (
            "P34 evaluated res_test.reconstructed_means across all 652 true faults (y_true=1), "
            "which passed through 76 un-reconstructed False Negatives (y_pred=0) as raw corrupted "
            "observations for RA-EGCR while calling predict_channel() to actively reconstruct all "
            "76 False Negatives for CrossSensorRidge and MedianImputer, then averaged equally by "
            "row (n=480) rather than by reconstructed channel-observation."
        ),
        "comparisons": out_models,
    }


def evaluate_separated_detection_and_reconstruction(
    ra_egcr: RAEGCRPipeline,
    res_test: RAEGCRResult,
    ridge_model: Any,
    median_model: Any,
    test_df: pd.DataFrame,
    clean_features_df: pd.DataFrame,
    scales: dict[str, float],
    *,
    n_boot: int = 2000,
    seed: int = 20261201,
) -> dict[str, Any]:
    """Run strictly separated detection and multi-population reconstruction evaluations."""
    if ra_egcr.reconstructor_ is None:
        raise RuntimeError("ra_egcr.reconstructor_ must be fitted.")

    clean_indexed = (
        clean_features_df.set_index("cycle_index")
        if "cycle_index" in clean_features_df.columns
        else clean_features_df
    )
    parents = test_df["parent_cycle_index"].to_numpy(dtype=np.int64)
    groups = test_df["group_id"].to_numpy(dtype=np.int64)

    y_true = test_df[[f"fault_mask_{c}" for c in PHYSICAL_CHANNELS]].to_numpy(dtype=np.int64)
    y_pred = res_test.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
    gates = res_test.gate_decisions[list(PHYSICAL_CHANNELS)].to_numpy(dtype=object)

    # 1. Strictly separated detection evaluation
    yt_flat = y_true.ravel()
    yp_flat = y_pred.ravel()
    cm = confusion_matrix(yt_flat, yp_flat, labels=[0, 1])
    tn, fp, fn, tp = int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1])

    healthy_rows_mask = (test_df["fault_type"] == "healthy").to_numpy()
    yp_pure_healthy = y_pred[healthy_rows_mask].ravel()

    detection_eval = {
        "n_rows": int(len(test_df)),
        "n_channel_observations": int(yt_flat.size),
        "precision": float(precision_score(yt_flat, yp_flat, zero_division=0)),
        "precision_numerator_tp": tp,
        "precision_denominator_tp_plus_fp": tp + fp,
        "recall": float(recall_score(yt_flat, yp_flat, zero_division=0)),
        "recall_numerator_tp": tp,
        "recall_denominator_tp_plus_fn": tp + fn,
        "f1": float(f1_score(yt_flat, yp_flat, zero_division=0)),
        "non_faulty_channel_far": float(yp_flat[yt_flat == 0].mean()),
        "non_faulty_channel_far_numerator_fp": fp,
        "non_faulty_channel_far_denominator_tn_plus_fp": tn + fp,
        "pure_healthy_cycle_alert_rate": float(yp_pure_healthy.mean()),
        "pure_healthy_cycle_alert_numerator": int(yp_pure_healthy.sum()),
        "pure_healthy_cycle_alert_denominator": int(yp_pure_healthy.size),
        "confusion_matrix_tn_fp_fn_tp": [tn, fp, fn, tp],
    }

    # 2. Target-exclusion audit across all reconstructors
    leakage_free = verify_reconstructor_target_exclusion(
        {
            "RA-EGCR-MultiPathway": ra_egcr.reconstructor_,
            "CrossSensorRidge": ridge_model,
            "MedianImputer": median_model,
        },
        test_df,
    )

    # 3. Population audit
    pop_audit = audit_benchmark_cell_populations(
        test_df, res_test.detector_masks, res_test.gate_decisions
    )

    # 4. Prepare identical masked inputs for detector-masked vs oracle-masked evaluations
    oracle_mask_df = pd.DataFrame(y_true, index=test_df.index, columns=list(PHYSICAL_CHANNELS))
    test_det_masked = mask_faulty_channels(test_df, res_test.detector_masks)
    test_ora_masked = mask_faulty_channels(test_df, oracle_mask_df)

    n_rows = len(test_df)
    n_ch = len(PHYSICAL_CHANNELS)
    y_gt_mat = np.empty((n_rows, n_ch), dtype=np.float64)
    obs_mat = np.empty((n_rows, n_ch), dtype=np.float64)
    ra_det_pred = np.empty((n_rows, n_ch), dtype=np.float64)
    ri_det_pred = np.empty((n_rows, n_ch), dtype=np.float64)
    me_det_pred = np.empty((n_rows, n_ch), dtype=np.float64)
    ra_ora_pred = np.empty((n_rows, n_ch), dtype=np.float64)
    ri_ora_pred = np.empty((n_rows, n_ch), dtype=np.float64)
    me_ora_pred = np.empty((n_rows, n_ch), dtype=np.float64)
    ra_contam_pred = np.empty((n_rows, n_ch), dtype=np.float64)
    sigmas = np.empty(n_ch, dtype=np.float64)

    for j, ch in enumerate(PHYSICAL_CHANNELS):
        sigmas[j] = max(float(scales[ch]), 1e-12)
        y_gt_mat[:, j] = clean_indexed.loc[parents, f"{ch}_mean"].to_numpy(dtype=np.float64)
        obs_mat[:, j] = test_df[f"{ch}_mean"].to_numpy(dtype=np.float64)
        ra_contam_pred[:, j] = res_test.reconstructed_means[ch].to_numpy(dtype=np.float64)

        ra_det_pred[:, j] = ra_egcr.reconstructor_.predict_channel(test_det_masked, ch)
        ri_det_pred[:, j] = ridge_model.predict_channel(test_det_masked, ch)
        me_det_pred[:, j] = median_model.predict_channel(test_det_masked, ch)

        ra_ora_pred[:, j] = ra_egcr.reconstructor_.predict_channel(test_ora_masked, ch)
        ri_ora_pred[:, j] = ridge_model.predict_channel(test_ora_masked, ch)
        me_ora_pred[:, j] = median_model.predict_channel(test_ora_masked, ch)

    tp_mask = (y_true == 1) & (y_pred == 1)
    fn_mask = (y_true == 1) & (y_pred == 0)
    fp_mask = (y_true == 0) & (y_pred == 1)
    gt_mask = y_true == 1
    sel_tp_mask = tp_mask & (gates != "REJECT")

    # Verify pipeline invariant: on y_pred == 1, res_test.reconstructed_means == ra_det_pred;
    # on y_pred == 0, res_test.reconstructed_means == obs_mat
    if not np.allclose(ra_contam_pred[y_pred == 1], ra_det_pred[y_pred == 1]):
        raise AssertionError(
            "Pipeline reconstructed_means diverged from reconstructor on y_pred==1."
        )
    if not np.allclose(ra_contam_pred[y_pred == 0], obs_mat[y_pred == 0], equal_nan=True):
        raise AssertionError("Pipeline reconstructed_means did not pass through obs on y_pred==0.")
    if int((tp_mask & fn_mask).sum()) != 0:
        raise AssertionError("TP and FN masks must be strictly disjoint.")

    ra_det_nerr = np.abs(y_gt_mat - ra_det_pred) / sigmas[None, :]
    ri_det_nerr = np.abs(y_gt_mat - ri_det_pred) / sigmas[None, :]
    me_det_nerr = np.abs(y_gt_mat - me_det_pred) / sigmas[None, :]

    ra_ora_nerr = np.abs(y_gt_mat - ra_ora_pred) / sigmas[None, :]
    ri_ora_nerr = np.abs(y_gt_mat - ri_ora_pred) / sigmas[None, :]
    me_ora_nerr = np.abs(y_gt_mat - me_ora_pred) / sigmas[None, :]

    obs_nerr = np.abs(y_gt_mat - obs_mat) / sigmas[None, :]
    ra_contam_nerr = np.abs(y_gt_mat - ra_contam_pred) / sigmas[None, :]
    ri_e2e_nerr = np.where(y_pred == 1, ri_det_nerr, obs_nerr)
    me_e2e_nerr = np.where(y_pred == 1, me_det_nerr, obs_nerr)

    def _summarize_pop(
        name: str,
        estimand: str,
        masking_source: str,
        mask: np.ndarray,
        ra_e: np.ndarray,
        ri_e: np.ndarray,
        me_e: np.ndarray,
    ) -> dict[str, Any]:
        p_ridge = paired_cluster_bootstrap_ci(ra_e, ri_e, mask, parents, n_boot=n_boot, seed=seed)
        p_median = paired_cluster_bootstrap_ci(ra_e, me_e, mask, parents, n_boot=n_boot, seed=seed)
        g_ridge = paired_cluster_bootstrap_ci(ra_e, ri_e, mask, groups, n_boot=n_boot, seed=seed)
        g_median = paired_cluster_bootstrap_ci(ra_e, me_e, mask, groups, n_boot=n_boot, seed=seed)
        return {
            "population_id": name,
            "estimand": estimand,
            "input_masking": masking_source,
            "n_channel_observations": int(mask.sum()),
            "n_rows_with_observation": int(mask.any(axis=1).sum()),
            "n_unique_parent_cycles": p_ridge["n_clusters"],
            "n_unique_regime_groups": g_ridge["n_clusters"],
            "fn_cells_included": int((mask & fn_mask).sum()),
            "fp_cells_included": int((mask & fp_mask).sum()),
            "ra_egcr_norm_mae": p_ridge["primary_mean"],
            "cross_sensor_ridge_norm_mae": p_ridge["baseline_mean"],
            "median_imputer_norm_mae": p_median["baseline_mean"],
            "exact_numerators": {
                "ra_egcr_sum_norm_abs_err": p_ridge["primary_numerator_sum"],
                "cross_sensor_ridge_sum_norm_abs_err": p_ridge["baseline_numerator_sum"],
                "median_imputer_sum_norm_abs_err": p_median["baseline_numerator_sum"],
                "denominator_n_cells": p_ridge["denominator_count"],
            },
            "vs_cross_sensor_ridge_parent_cycle_bootstrap": p_ridge,
            "vs_median_imputer_parent_cycle_bootstrap": p_median,
            "vs_cross_sensor_ridge_regime_group_bootstrap": g_ridge,
            "vs_median_imputer_regime_group_bootstrap": g_median,
        }

    populations = {
        "detected_tp_conditional": _summarize_pop(
            "detected_tp_conditional",
            (
                "Conditional reconstruction Normalized MAE on detected true sensor faults "
                "(y_true == 1 and y_pred == 1). Measures reconstruction accuracy on all "
                "genuinely corrupted observations where the detector triggered reconstruction, "
                "using identical detector-masked neighbor inputs across all models."
            ),
            "detector_masks (identical across RA-EGCR, CrossSensorRidge, MedianImputer)",
            tp_mask,
            ra_det_nerr,
            ri_det_nerr,
            me_det_nerr,
        ),
        "oracle_masked_faults": _summarize_pop(
            "oracle_masked_faults",
            (
                "Oracle-masked reconstruction Normalized MAE across all true synthetic faults "
                "(y_true == 1, including the 76 detector FNs). Purely isolates cross-sensor "
                "reconstructor quality from fault-detector recall and false alarms by supplying "
                "identical ground-truth fault masks to all models."
            ),
            "oracle_masks (y_true == 1 masked identically across all models)",
            gt_mask,
            ra_ora_nerr,
            ri_ora_nerr,
            me_ora_nerr,
        ),
        "selective_gated_tp": _summarize_pop(
            "selective_gated_tp",
            (
                "Evidence-gated conditional reconstruction Normalized MAE on detected true faults "
                "accepted or marked degraded by EvidenceGate (y_true == 1, y_pred == 1, "
                "gate_decision != 'REJECT'; 20 rejected abstentions excluded identically across "
                "models)."
            ),
            "detector_masks on non-rejected TP subset (selective coverage = 556/576 = 96.53%)",
            sel_tp_mask,
            ra_det_nerr,
            ri_det_nerr,
            me_det_nerr,
        ),
        "end_to_end_symmetric_detector_triggered": _summarize_pop(
            "end_to_end_symmetric_detector_triggered",
            (
                "End-to-end joint detection + reconstruction signal-restoration Normalized MAE "
                "across all 652 true faults (y_true == 1), where EVERY model is governed "
                "symmetrically by detector_masks (y_pred == 1 -> reconstruct from detector-masked "
                "neighbors; y_pred == 0 -> pass through raw observed value on all 76 FNs)."
            ),
            (
                "symmetric detector trigger (y_pred == 1 reconstructed, "
                "y_pred == 0 observed pass-through)"
            ),
            gt_mask,
            ra_contam_nerr,
            ri_e2e_nerr,
            me_e2e_nerr,
        ),
        "false_positive_perturbation_audit": _summarize_pop(
            "false_positive_perturbation_audit",
            (
                "Induced Normalized MAE on the 39 uncorrupted channel-observations falsely flagged "
                "by the detector (y_true == 0 and y_pred == 1), quantifying unnecessary "
                "replacement cost."
            ),
            "detector_masks on FP cells (y_true == 0 and y_pred == 1)",
            fp_mask,
            ra_det_nerr,
            ri_det_nerr,
            me_det_nerr,
        ),
    }

    # Per-sensor breakdown for both TP-conditional and Oracle-masked populations
    per_sensor_rows: list[dict[str, Any]] = []
    for j, ch in enumerate(PHYSICAL_CHANNELS):
        sigma = sigmas[j]
        yt_c = y_true[:, j]
        yp_c = y_pred[:, j]
        tp_c = tp_mask[:, j]
        gt_c = gt_mask[:, j]
        fn_c = fn_mask[:, j]
        fp_c = fp_mask[:, j]

        prec = float(precision_score(yt_c, yp_c, zero_division=0))
        rec = float(recall_score(yt_c, yp_c, zero_division=0))
        f1 = float(f1_score(yt_c, yp_c, zero_division=0))
        fpr = float(yp_c[yt_c == 0].mean()) if (yt_c == 0).any() else 0.0

        def _ch_stats(
            sel: np.ndarray,
            y_hat: np.ndarray,
            col_j: int = j,
            ch_sigma: float = sigma,
        ) -> tuple[float, float, float, float, float]:
            if not sel.any():
                return (float("nan"),) * 5
            err = y_gt_mat[sel, col_j] - y_hat[sel, col_j]
            mae = float(np.mean(np.abs(err)))
            rmse = float(np.sqrt(np.mean(err**2)))
            nmae = mae / ch_sigma
            bias = float(np.mean(err))
            corr = (
                float(np.corrcoef(y_gt_mat[sel, col_j], y_hat[sel, col_j])[0, 1])
                if np.std(y_gt_mat[sel, col_j]) > 1e-12 and np.std(y_hat[sel, col_j]) > 1e-12
                else float("nan")
            )
            return mae, rmse, nmae, bias, corr

        tp_mae, tp_rmse, tp_nmae, tp_bias, tp_corr = _ch_stats(tp_c, ra_det_pred)
        ora_mae, ora_rmse, ora_nmae, ora_bias, ora_corr = _ch_stats(gt_c, ra_ora_pred)

        per_sensor_rows.append(
            {
                "sensor": ch,
                "n_true_faults": int(gt_c.sum()),
                "n_detected_faults": int(yp_c.sum()),
                "n_tp_faults": int(tp_c.sum()),
                "n_fn_faults": int(fn_c.sum()),
                "n_fp_alerts": int(fp_c.sum()),
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
                "non_faulty_far": round(fpr, 5),
                # Primary conditional TP reconstruction (detector-masked, n = n_tp_faults)
                "ra_tp_mae": round(tp_mae, 4) if np.isfinite(tp_mae) else None,
                "ra_tp_rmse": round(tp_rmse, 4) if np.isfinite(tp_rmse) else None,
                "ra_tp_norm_mae": round(tp_nmae, 4) if np.isfinite(tp_nmae) else None,
                "ra_tp_bias": round(tp_bias, 4) if np.isfinite(tp_bias) else None,
                "ra_tp_corr": round(tp_corr, 4) if np.isfinite(tp_corr) else None,
                "ridge_tp_norm_mae": round(float(np.mean(ri_det_nerr[tp_c, j])), 4)
                if tp_c.any()
                else None,
                "median_tp_norm_mae": round(float(np.mean(me_det_nerr[tp_c, j])), 4)
                if tp_c.any()
                else None,
                # Pure oracle-masked reconstruction (oracle-masked, n = n_true_faults)
                "ra_oracle_mae": round(ora_mae, 4) if np.isfinite(ora_mae) else None,
                "ra_oracle_rmse": round(ora_rmse, 4) if np.isfinite(ora_rmse) else None,
                "ra_oracle_norm_mae": round(ora_nmae, 4) if np.isfinite(ora_nmae) else None,
                "ra_oracle_bias": round(ora_bias, 4) if np.isfinite(ora_bias) else None,
                "ra_oracle_corr": round(ora_corr, 4) if np.isfinite(ora_corr) else None,
                "ridge_oracle_norm_mae": round(float(np.mean(ri_ora_nerr[gt_c, j])), 4)
                if gt_c.any()
                else None,
                "median_oracle_norm_mae": round(float(np.mean(me_ora_nerr[gt_c, j])), 4)
                if gt_c.any()
                else None,
            }
        )

    # Baseline comparison table rows for CSV / UI export
    baseline_comparison_rows: list[dict[str, Any]] = []
    for pop_key, pop_label in [
        ("detected_tp_conditional", "Normalized MAE (Detected TP, detector-masked)"),
        ("oracle_masked_faults", "Normalized MAE (Oracle-masked, all true faults)"),
        ("selective_gated_tp", "Normalized MAE (Selective gated TP, non-rejected)"),
        (
            "end_to_end_symmetric_detector_triggered",
            "Normalized MAE (End-to-end symmetric detector-triggered)",
        ),
    ]:
        pop_d = populations[pop_key]
        for b_key, b_label in [
            ("vs_cross_sensor_ridge_parent_cycle_bootstrap", "CrossSensorRidge"),
            ("vs_median_imputer_parent_cycle_bootstrap", "MedianImputer"),
        ]:
            b_stats = pop_d[b_key]
            baseline_comparison_rows.append(
                {
                    "population_id": pop_key,
                    "metric": pop_label,
                    "primary_model": round(b_stats["primary_mean"], 4),
                    "baseline_name": b_label,
                    "baseline": round(b_stats["baseline_mean"], 4),
                    "difference": round(b_stats["difference"], 4),
                    "n_cells": b_stats["n_cells"],
                    "n_parent_cycles": b_stats["n_clusters"],
                    "ci_95_parent_cycle": b_stats["ci_95_formatted"],
                    "assessment": b_stats["assessment"],
                }
            )

    historical_invalidated = _reproduce_historical_p34_contaminated(
        test_df, ra_contam_nerr, ri_det_nerr, me_det_nerr, gt_mask, n_boot=500, seed=seed
    )

    return {
        "detection_evaluation": detection_eval,
        "target_exclusion_verification": leakage_free,
        "population_audit": pop_audit,
        "reconstruction_populations": populations,
        "per_sensor_reconstruction": per_sensor_rows,
        "baseline_comparison_rows": baseline_comparison_rows,
        "historical_p34_contaminated": historical_invalidated,
    }
