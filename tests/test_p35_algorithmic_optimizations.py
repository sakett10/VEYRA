"""Verification & adversarial edge-case tests for P35 algorithmic optimizations (PROB-003, PROB-004)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from dashboard.state import load_veyra_system
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES, compute_cycle_features_for_channel
from veyra.product.ingestion.uci_adapter import summarize_uci_matrix_to_features
from veyra.ra_egcr import SequentialRecoveryMonitor


def test_prob003_provenance_and_sequence_invariants_with_noncontiguous_indices() -> None:
    """Verify vectorized provenance & sequence state transitions match exact invariants."""
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]

    # Mix healthy, single-fault, and multi-fault test rows with non-contiguous custom indices
    test_df = sys_obj["test_df"]
    sample_rows = pd.concat(
        [
            test_df[test_df["fault_type"] == "healthy"].iloc[:3],
            test_df[test_df["fault_type"] == "bias"].iloc[:4],
            test_df[test_df["fault_type"] == "missing_interval"].iloc[:3],
        ]
    ).copy()
    sample_rows.index = [901, 14, 77, 502, 3, 888, 42, 120, 7, 305]

    res = ra.run(sample_rows, include_provenance=True)
    n_rows = len(sample_rows)
    n_ch = len(PHYSICAL_CHANNELS)
    assert len(res.provenance_records) == n_rows * n_ch

    # Independently verify every single provenance record against DataFrames & iv_by_ch
    faulty_counts = {ch: 0 for ch in PHYSICAL_CHANNELS}
    for pos, row_idx in enumerate(sample_rows.index):
        expected_cyc = int(sample_rows.loc[row_idx, "parent_cycle_index"])
        expected_healthy = [
            ch for ch in PHYSICAL_CHANNELS if int(res.detector_masks.loc[row_idx, ch]) == 0
        ]
        for ch_i, ch in enumerate(PHYSICAL_CHANNELS):
            rec = res.provenance_records[pos * n_ch + ch_i]
            assert rec["cycle_index"] == expected_cyc
            assert rec["sensor"] == ch
            assert rec["anomaly_score"] == float(res.detector_probs.loc[row_idx, ch])
            assert rec["detector_threshold"] == float(res.detector_thresholds[ch])
            assert rec["reliability_score"] == float(res.reliability_scores.loc[row_idx, ch])
            assert rec["fused_mean"] == float(res.fused_means.loc[row_idx, ch])
            assert rec["gate_decision"] == str(res.gate_decisions.loc[row_idx, ch])

            is_faulty = int(res.detector_masks.loc[row_idx, ch]) == 1
            if is_faulty:
                k = faulty_counts[ch]
                faulty_counts[ch] += 1
                iv = res.uncertainty_intervals[ch]
                assert rec["health_state"] == "FAULTY"
                assert rec["is_inferred"] is True
                assert rec["contributing_sensors"] == [s for s in expected_healthy if s != ch]
                pu = rec["prediction_uncertainty"]
                assert pu is not None
                assert pu["lower"] == float(iv["lower"][k])
                assert pu["upper"] == float(iv["upper"][k])
                assert pu["half_width"] == float(iv["half_width"][k])
                assert pu["q_eff"] == float(iv["q_eff"][k])
                assert pu["abstain"] == bool(iv["abstain"][k])
            else:
                assert rec["prediction_uncertainty"] is None

    # Verify cursor consumed every single interval slot cleanly
    for ch, iv in res.uncertainty_intervals.items():
        assert faulty_counts[ch] == len(iv["lower"])

    # Verify run_sequence with custom non-contiguous index preserves DataFrame index & provenance sync
    ep_test = sys_obj["episodes_df"][sys_obj["episodes_df"]["split"] == "test"]
    ep0 = (
        ep_test[ep_test["episode_id"] == sorted(ep_test["episode_id"].unique())[0]]
        .sort_values("episode_step")
        .copy()
    )
    ep0.index = [1000 + i * 7 for i in range(len(ep0))]
    seq_res, trace_df = ra.run_sequence(ep0, monitor=SequentialRecoveryMonitor())
    assert list(seq_res.sensor_decision_states.index) == list(ep0.index)
    assert len(trace_df) == len(ep0) * n_ch
    assert len(seq_res.provenance_records) == len(ep0) * n_ch
    for pos, row_idx in enumerate(ep0.index):
        for ch_i, ch in enumerate(PHYSICAL_CHANNELS):
            assert seq_res.provenance_records[pos * n_ch + ch_i]["decision_state"] == str(
                seq_res.sensor_decision_states.loc[row_idx, ch]
            )


def test_prob004_uci_feature_summarizer_exact_parity_and_edge_cases() -> None:
    """Verify fast finite path & single-pass non-finite path match reference exactly across edge cases."""
    rng = np.random.default_rng(20261204)

    # 1. Normal finite matrix (even & odd lengths, including constant zero-variance PS4-like rows)
    for n_steps in (1, 2, 5, 60, 600):
        mat = rng.normal(loc=50.0, scale=4.0, size=(12, n_steps))
        mat[0, :] = 0.0  # constant zero-variance cycle
        mat[1, :] = -12.5  # constant non-zero cycle
        fast_df = summarize_uci_matrix_to_features("PS1", mat)
        ref_df = compute_cycle_features_for_channel(mat, "PS1")
        for suf in CYCLE_FEATURE_SUFFIXES:
            col = f"PS1_{suf}"
            np.testing.assert_allclose(
                fast_df[col].to_numpy(dtype=np.float64),
                ref_df[col].to_numpy(dtype=np.float64),
                rtol=0.0,
                atol=1e-12,
                equal_nan=True,
            )

    # 2. Non-finite matrix: partial NaN, all-NaN row, +Inf, -Inf
    mat_nf = rng.normal(loc=10.0, scale=2.0, size=(6, 15))
    mat_nf[0, [2, 3, 9]] = np.nan
    mat_nf[1, :] = np.nan
    mat_nf[2, 4] = np.inf
    mat_nf[3, 7] = -np.inf
    mat_nf[4, :] = 5.0
    nf_df = summarize_uci_matrix_to_features("TS1", mat_nf)
    # Compare against clean reference where +/-Inf are masked to NaN
    mat_nf_clean = np.where(np.isfinite(mat_nf), mat_nf, np.nan)
    ref_nf = compute_cycle_features_for_channel(mat_nf_clean, "TS1")
    for suf in CYCLE_FEATURE_SUFFIXES:
        col = f"TS1_{suf}"
        np.testing.assert_allclose(
            nf_df[col].to_numpy(dtype=np.float64),
            ref_nf[col].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=1e-12,
            equal_nan=True,
        )

    # 3. Empty (n, 0) matrix and 1D input array
    empty_df = summarize_uci_matrix_to_features("PS1", np.empty((4, 0), dtype=np.float64))
    assert empty_df.empty
    assert list(empty_df.columns) == [f"PS1_{s}" for s in CYCLE_FEATURE_SUFFIXES]

    vec_df = summarize_uci_matrix_to_features("VS1", np.array([1.0, 2.0, 3.0, 4.0]))
    assert len(vec_df) == 1
    assert np.isclose(vec_df["VS1_mean"].iloc[0], 2.5)
    assert np.isclose(vec_df["VS1_iqr"].iloc[0], 1.5)
