"""P25 unit tests for JointEquipmentSensorReasoner and AdaptiveReconstructionSystem."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.intelligence import (
    AdaptiveReconstructionSystem,
    JointEquipmentSensorReasoner,
    JointSystemState,
    ReconstructionExpert,
)
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.ra_egcr import MultiPathwayReconstructor, RegimeAwareConformalEstimator


def test_joint_reasoner_explicit_hypotheses() -> None:
    reasoner = JointEquipmentSensorReasoner(
        min_healthy_sensors=8,
        min_healthy_modalities=3,
        min_mean_reliability=0.70,
    )
    idx = pd.RangeIndex(6)
    df = pd.DataFrame({f"{ch}_mean": np.zeros(6) for ch in PHYSICAL_CHANNELS}, index=idx)

    # 0: healthy/healthy, 1: healthy/1 faulty, 2: degrading/healthy, 3: degrading/1 faulty,
    # 4: multi-fault (2), 5: insufficient evidence (8 faulty)
    masks = pd.DataFrame(0, index=idx, columns=list(PHYSICAL_CHANNELS))
    masks.loc[1, "PS1"] = 1
    masks.loc[3, "TS2"] = 1
    masks.loc[4, ["PS1", "TS2"]] = 1
    masks.loc[5, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"]] = 1

    probs = masks.astype(float) * 0.95
    rel = 1.0 - probs * 0.8
    rel.loc[5, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"]] = 0.0

    reg = pd.DataFrame({"regime_id": [100] * 6, "regime_uncertain": [False] * 6}, index=idx)
    diag_pred = pd.DataFrame(
        {
            "cooler": [100, 100, 20, 20, 100, 100],
            "valve": [100, 100, 100, 100, 100, 100],
            "pump": [0, 0, 0, 0, 0, 0],
            "accumulator": [130, 130, 130, 130, 130, 130],
        },
        index=idx,
    )
    diag_conf = pd.DataFrame(0.95, index=idx, columns=list(EQUIPMENT_TARGETS))
    diag_abst = pd.DataFrame(False, index=idx, columns=list(EQUIPMENT_TARGETS))

    out = reasoner.reason(df, masks, probs, rel, reg, diag_pred, diag_conf, diag_abst)
    assert list(out["joint_state"]) == [
        str(JointSystemState.HEALTHY_EQUIP_HEALTHY_SENSORS),
        str(JointSystemState.HEALTHY_EQUIP_FAULTY_SENSOR),
        str(JointSystemState.DEGRADING_EQUIP_HEALTHY_SENSORS),
        str(JointSystemState.DEGRADING_EQUIP_FAULTY_SENSOR),
        str(JointSystemState.MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS),
        str(JointSystemState.INSUFFICIENT_EVIDENCE),
    ]


def test_adaptive_experts_selection_and_disagreement() -> None:
    rng = np.random.default_rng(20261201)
    n_tr, n_va = 36, 20
    tr_data = {
        f"{ch}_{s}": rng.normal(10.0, 1.0, n_tr)
        for ch in PHYSICAL_CHANNELS
        for s in CYCLE_FEATURE_SUFFIXES
    }
    train_df = pd.DataFrame(tr_data)
    train_df["cycle_index"] = np.arange(n_tr)
    train_df["parent_cycle_index"] = np.arange(n_tr)
    train_df["group_id"] = np.repeat([0, 1, 2], 12)
    train_df["cooler"] = 100
    train_df["fault_type"] = "healthy"
    for ch in PHYSICAL_CHANNELS:
        train_df[f"fault_mask_{ch}"] = 0

    va_data = {
        f"{ch}_{s}": rng.normal(10.0, 1.0, n_va)
        for ch in PHYSICAL_CHANNELS
        for s in CYCLE_FEATURE_SUFFIXES
    }
    val_df = pd.DataFrame(va_data)
    val_df["cycle_index"] = np.arange(n_tr, n_tr + n_va)
    val_df["parent_cycle_index"] = np.arange(n_tr, n_tr + n_va)
    val_df["group_id"] = 3
    val_df["cooler"] = 100
    val_df["fault_type"] = "healthy"
    for ch in PHYSICAL_CHANNELS:
        val_df[f"fault_mask_{ch}"] = 0

    clean_df = pd.concat([train_df, val_df], ignore_index=True)
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}
    sel_masks = pd.DataFrame(1, index=val_df.index, columns=list(PHYSICAL_CHANNELS))

    mp = MultiPathwayReconstructor(random_state=20261201, max_iter=15).fit(train_df)
    unc = RegimeAwareConformalEstimator(alpha=0.10, n_splits=2).fit_difficulty(train_df, scales)
    unc.fit_calibration(
        mp,
        val_df,
        clean_df,
        scales,
        regime_ids=np.full(n_va, 100, dtype=np.int64),
        selection_masks=sel_masks,
        deduplicate_by_parent=True,
    )

    adaptive = AdaptiveReconstructionSystem().fit(train_df, mp)
    adaptive.calibrate_selector(
        val_df,
        clean_df,
        selection_masks=sel_masks,
        regime_ids=np.full(n_va, 100, dtype=np.int64),
        uncertainty=unc,
    )

    # Test sparse fallback forces REGIME_CONDITIONED to be ineligible
    out = adaptive.predict_and_select(
        val_df.iloc[:3],
        "PS1",
        regime_id=np.array([100, 100, 100]),
        regime_uncertain=np.array([False, False, False]),
        n_healthy_same_modality=np.array([5, 5, 0]),
        half_width=np.array([0.5, 0.5, 0.5]),
        channel_scale=1.0,
        sparse_fallback=np.array([False, True, False]),
        prev_means=np.array([10.0, 10.0, 10.0]),
    )
    assert len(out["y_selected"]) == 3
    assert out["selected_expert"][1] != str(ReconstructionExpert.REGIME_CONDITIONED)
    assert np.all(np.isfinite(out["disagreement_norm"]))
