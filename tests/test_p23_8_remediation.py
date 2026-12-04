"""P23.8 targeted statistical remediation tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.ra_egcr import (
    EvidenceGate,
    GateDecision,
    MultiPathwayReconstructor,
    RAEGCRPipeline,
    RegimeAwareConformalEstimator,
)


def _make_synthetic_split(
    rng: np.random.Generator,
    n_rows: int,
    start_idx: int,
    parent_ids: np.ndarray,
    groups: np.ndarray,
) -> pd.DataFrame:
    data = {
        f"{ch}_{s}": rng.normal(10.0, 1.0, n_rows)
        for ch in PHYSICAL_CHANNELS
        for s in CYCLE_FEATURE_SUFFIXES
    }
    df = pd.DataFrame(data)
    df["cycle_index"] = np.arange(start_idx, start_idx + n_rows)
    df["parent_cycle_index"] = parent_ids
    df["group_id"] = groups
    df["fault_type"] = "healthy"
    for ch in PHYSICAL_CHANNELS:
        df[f"fault_mask_{ch}"] = 0
    return df


def test_calibration_uses_selection_masks_deduplicates_and_is_reproducible() -> None:
    rng = np.random.default_rng(20261201)
    train_df = _make_synthetic_split(
        rng, 24, 0, np.arange(24), np.repeat([0, 1, 2, 3], 6)
    )
    # 12 val rows with only 6 unique parent_cycle_index values (each duplicated 2x)
    val_parents = np.repeat(np.arange(6), 2)
    val_df = _make_synthetic_split(rng, 12, 24, val_parents, np.full(12, 4))
    # Oracle fault_mask_PS1 is all 0, while frozen detector selection_masks has PS1=1 on all 12 rows
    sel_masks = pd.DataFrame(
        {ch: np.zeros(12, dtype=np.int64) for ch in PHYSICAL_CHANNELS}, index=val_df.index
    )
    sel_masks["PS1"] = 1

    clean_df = pd.concat(
        [
            train_df[["cycle_index"] + [f"{ch}_mean" for ch in PHYSICAL_CHANNELS]],
            val_df.iloc[:6][["cycle_index"] + [f"{ch}_mean" for ch in PHYSICAL_CHANNELS]].assign(
                cycle_index=np.arange(6)
            ),
        ],
        ignore_index=True,
    ).drop_duplicates(subset=["cycle_index"])
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    rec = MultiPathwayReconstructor(random_state=20261201, max_iter=15).fit(train_df)
    est1 = RegimeAwareConformalEstimator(alpha=0.10, n_splits=2).fit_difficulty(train_df, scales)
    est1.fit_calibration(
        rec,
        val_df,
        clean_df,
        scales,
        regime_ids=np.full(12, 100, dtype=np.int64),
        selection_masks=sel_masks,
        deduplicate_by_parent=True,
    )
    est2 = RegimeAwareConformalEstimator(alpha=0.10, n_splits=2).fit_difficulty(train_df, scales)
    est2.fit_calibration(
        rec,
        val_df,
        clean_df,
        scales,
        regime_ids=np.full(12, 100, dtype=np.int64),
        selection_masks=sel_masks,
        deduplicate_by_parent=True,
    )

    assert est1.raw_calibration_counts_["PS1"] == 12
    assert est1.deduplicated_calibration_counts_["PS1"] == 6
    assert est1.regime_counts_[(100, "PS1")] == 6
    assert est1.sensor_quantiles_["PS1"] == pytest.approx(est2.sensor_quantiles_["PS1"])
    assert est1.regime_quantiles_[(100, "PS1")] == pytest.approx(
        est2.regime_quantiles_[(100, "PS1")]
    )


def test_evidence_gate_sensor_specific_width_ratios() -> None:
    gate = EvidenceGate(
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        accept_width_ratios={"FS1": 1.0},
        reject_width_ratios={"FS1": 1.2},
    )
    # Normalized width 0.80: rejected under global (0.65), accepted under FS1-specific (1.0)
    out_fs1 = gate.evaluate(
        target_ch="FS1",
        y_primary=np.array([10.0]),
        y_cross_modal=np.array([10.0]),
        interval_width=np.array([0.80]),
        channel_scale=1.0,
        train_bounds=(5.0, 15.0),
        n_healthy_neighbors=np.array([13]),
        n_healthy_same_modality=np.array([1]),
        n_healthy_cross_modal=np.array([12]),
    )
    out_ps1 = gate.evaluate(
        target_ch="PS1",
        y_primary=np.array([10.0]),
        y_cross_modal=np.array([10.0]),
        interval_width=np.array([0.80]),
        channel_scale=1.0,
        train_bounds=(5.0, 15.0),
        n_healthy_neighbors=np.array([13]),
        n_healthy_same_modality=np.array([5]),
        n_healthy_cross_modal=np.array([8]),
    )
    assert out_fs1["decision"][0] == str(GateDecision.ACCEPT)
    assert out_ps1["decision"][0] == str(GateDecision.REJECT)


def test_std_plausibility_guard_flags_extreme_variance_only() -> None:
    pipe = RAEGCRPipeline(channel_scales={ch: 1.0 for ch in PHYSICAL_CHANNELS})
    pipe.train_std_max_ = {ch: 2.0 for ch in PHYSICAL_CHANNELS}
    df = pd.DataFrame({"FS1_std": [2.5, 3.5], "PS1_std": [1.5, 2.0]})
    probs = pd.DataFrame({ch: [0.01, 0.01] for ch in PHYSICAL_CHANNELS}, index=df.index)
    masks = pd.DataFrame({ch: [0, 0] for ch in PHYSICAL_CHANNELS}, index=df.index)

    out_p, out_m = pipe._apply_std_plausibility_guard(df, probs, masks)
    assert out_m.loc[0, "FS1"] == 0
    assert out_m.loc[1, "FS1"] == 1
    assert out_p.loc[1, "FS1"] >= 0.50
    assert out_m["PS1"].sum() == 0
