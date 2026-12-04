"""P34.2-A Regression Tests: Reconstruction Contamination & Parent-Cycle Bootstrap."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from dashboard.app import load_veyra_system
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.models.reconstruction import (
    CrossSensorRidgeReconstructor,
    MedianImputerReconstructor,
)
from veyra.ra_egcr import (
    evaluate_separated_detection_and_reconstruction,
    paired_cluster_bootstrap_ci,
)

ROOT = Path(__file__).resolve().parents[1]


def test_p34_2a_reproduces_contamination_and_verifies_clean_populations() -> None:
    """Reproduce historical FN contamination (0.0603) and verify TP (0.0246) & Oracle (0.0287)."""
    system = load_veyra_system()
    ra_egcr = system["ra_egcr"]
    test_df = system["test_df"]
    clean_df_raw = system["clean_df_raw"]
    scales = system["scales"]

    bench_df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    train_healthy = bench_df[
        (bench_df["split"] == "train") & (bench_df["fault_type"] == "healthy")
    ].copy()
    ridge = CrossSensorRidgeReconstructor().fit(train_healthy)
    median = MedianImputerReconstructor().fit(train_healthy)
    res_test = ra_egcr.run(test_df, include_provenance=False)

    out = evaluate_separated_detection_and_reconstruction(
        ra_egcr=ra_egcr,
        res_test=res_test,
        ridge_model=ridge,
        median_model=median,
        test_df=test_df,
        clean_features_df=clean_df_raw,
        scales=scales,
        n_boot=2000,
        seed=20261201,
    )

    # 1. Detection precision, recall, F1 remain unchanged
    det = out["detection_evaluation"]
    assert det["confusion_matrix_tn_fp_fn_tp"] == [10901, 39, 76, 576]
    assert round(det["precision"], 4) == 0.9366
    assert round(det["recall"], 4) == 0.8834
    assert round(det["f1"], 4) == 0.9092

    # 2. Target-channel exclusion verified (zero input leakage)
    tex = out["target_exclusion_verification"]
    assert tex["target_exclusion_verified"] is True
    assert tex["max_target_perturbation_prediction_diff"] == 0.0

    # 3. Historical contaminated metric reproduced & explicitly invalidated
    hist = out["historical_p34_contaminated"]
    assert hist["status"] == "INVALIDATED_HISTORICAL_DEFECT"
    assert hist["comparisons"]["CrossSensorRidge"]["ra_egcr_contaminated"] == 0.0603
    assert hist["comparisons"]["CrossSensorRidge"]["baseline_reconstructed_on_fn"] == 0.0679

    # 4. Conditional TP reconstruction has 0 FN cells and exact numerators/denominators
    tp_pop = out["reconstruction_populations"]["detected_tp_conditional"]
    assert tp_pop["n_channel_observations"] == 576
    assert tp_pop["fn_cells_included"] == 0
    assert tp_pop["fp_cells_included"] == 0
    assert round(tp_pop["ra_egcr_norm_mae"], 4) == 0.0246
    assert round(tp_pop["cross_sensor_ridge_norm_mae"], 4) == 0.0820
    assert round(tp_pop["median_imputer_norm_mae"], 4) == 0.6238
    assert np.isclose(
        tp_pop["exact_numerators"]["ra_egcr_sum_norm_abs_err"]
        / tp_pop["exact_numerators"]["denominator_n_cells"],
        tp_pop["ra_egcr_norm_mae"],
        atol=1e-12,
    )
    assert tp_pop["vs_cross_sensor_ridge_parent_cycle_bootstrap"]["ci_95_upper"] < 0.0, (
        "RA-EGCR must have significantly lower error than Ridge on clean TP population"
    )
    assert tp_pop["vs_cross_sensor_ridge_regime_group_bootstrap"]["ci_95_upper"] < 0.0, (
        "RA-EGCR must also beat Ridge under regime-group block bootstrap"
    )

    # 5. Oracle-masked reconstruction evaluates all 652 true faults under identical oracle masks
    ora_pop = out["reconstruction_populations"]["oracle_masked_faults"]
    assert ora_pop["n_channel_observations"] == 652
    assert ora_pop["fp_cells_included"] == 0
    assert round(ora_pop["ra_egcr_norm_mae"], 4) == 0.0287
    assert round(ora_pop["cross_sensor_ridge_norm_mae"], 4) == 0.0824
    assert round(ora_pop["median_imputer_norm_mae"], 4) == 0.6400
    assert ora_pop["vs_cross_sensor_ridge_parent_cycle_bootstrap"]["ci_95_upper"] < 0.0

    # 6. Per-sensor TP counts + FN counts sum to true fault counts
    ps_rows = out["per_sensor_reconstruction"]
    assert len(ps_rows) == len(PHYSICAL_CHANNELS)
    assert sum(r["n_tp_faults"] for r in ps_rows) == 576
    assert sum(r["n_fn_faults"] for r in ps_rows) == 76
    assert sum(r["n_true_faults"] for r in ps_rows) == 652


def test_p34_2a_parent_cycle_cluster_bootstrap_couples_variant_rows() -> None:
    """Verify parent-cycle bootstrap resamples independent parent cycles without splitting."""
    # Construct 4 variant rows generated from only 2 unique parent cycles (100 and 200).
    # Within each parent cycle, model A beats model B by -1.0 on average, even though
    # individual rows/channels fluctuate (+0.5 vs -2.5). Cluster bootstrap over parent_cycle_index
    # yields zero variance across all draws because each parent cluster has identical mean -1.0.
    n_ch = len(PHYSICAL_CHANNELS)
    err_a = np.zeros((4, n_ch), dtype=np.float64)
    err_b = np.zeros((4, n_ch), dtype=np.float64)
    eval_mask = np.zeros((4, n_ch), dtype=bool)

    # Parent cycle 100 (rows 0 and 1): diffs +0.5 and -2.5 -> cluster sum -2.0 / 2 cells = -1.0
    eval_mask[0, 0] = True
    err_a[0, 0], err_b[0, 0] = 1.5, 1.0
    eval_mask[1, 1] = True
    err_a[1, 1], err_b[1, 1] = 0.5, 3.0

    # Parent cycle 200 (rows 2 and 3): diffs +0.5 and -2.5 -> cluster sum -2.0 / 2 cells = -1.0
    eval_mask[2, 2] = True
    err_a[2, 2], err_b[2, 2] = 2.5, 2.0
    eval_mask[3, 3] = True
    err_a[3, 3], err_b[3, 3] = 1.5, 4.0

    parent_ids = np.array([100, 100, 200, 200], dtype=np.int64)
    res = paired_cluster_bootstrap_ci(err_a, err_b, eval_mask, parent_ids, n_boot=500, seed=42)
    assert res["n_cells"] == 4
    assert res["n_clusters"] == 2
    assert np.isclose(res["difference"], -1.0)
    # Because sibling variant rows (0,1) and (2,3) are never split apart, every bootstrap sample
    # of parent clusters {100, 200} has exact mean difference -1.0!
    assert np.isclose(res["ci_95_lower"], -1.0)
    assert np.isclose(res["ci_95_upper"], -1.0)
