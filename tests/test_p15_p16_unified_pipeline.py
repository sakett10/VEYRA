"""Integration tests for P15-P16 UnifiedVeyraPipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.models.diagnosis import EQUIPMENT_TARGETS
from veyra.unified_pipeline import DecisionState, UnifiedVeyraPipeline


def _make_df(n_rows: int = 48, seed: int = 101) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data: dict[str, object] = {
        "parent_cycle_index": np.arange(n_rows, dtype=np.int64),
        "group_id": np.repeat(np.arange(6), n_rows // 6),
        "fault_type": ["healthy"] * n_rows,
        "cooler": np.where(np.arange(n_rows) % 2 == 0, 3, 100),
        "valve": np.where(np.arange(n_rows) % 2 == 0, 73, 100),
        "pump": np.where(np.arange(n_rows) % 2 == 0, 0, 2),
        "accumulator": np.where(np.arange(n_rows) % 2 == 0, 90, 130),
    }
    for ch in PHYSICAL_CHANNELS:
        for suf in CYCLE_FEATURE_SUFFIXES:
            data[f"{ch}_{suf}"] = rng.normal(0.0, 1.0, size=n_rows)
        data[f"fault_mask_{ch}"] = np.zeros(n_rows, dtype=np.int64)
    for i in range(n_rows - 12, n_rows):
        data["fault_type"][i] = "bias"
        data["PS1_mean"][i] += 6.0
        data["fault_mask_PS1"][i] = 1
    return pd.DataFrame(data)


def test_unified_pipeline_end_to_end_and_sequence() -> None:
    df = _make_df(48)
    clean_df = df.rename(columns={"parent_cycle_index": "cycle_index"}).copy()
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    train_df = df.iloc[:32].copy()
    val_df = df.iloc[32:40].copy()
    test_df = df.iloc[40:].copy()

    pipe = UnifiedVeyraPipeline(channel_scales=scales, random_state=20261201)
    pipe.fit(train_df, val_df, clean_df, calibrate_thresholds=True)

    res = pipe.run(test_df, include_provenance=True)
    assert res.detector_masks.shape == (8, 14)
    assert res.consistency_residuals.shape == (8, 28)
    assert res.fused_means.shape == (8, 14)
    assert res.reliability_scores.shape == (8, 14)
    assert res.diagnosis_predictions.shape == (8, len(EQUIPMENT_TARGETS))
    assert len(res.provenance_records) == 8 * 14
    valid_states = {str(s) for s in DecisionState}
    assert all(r["decision_state"] in valid_states for r in res.provenance_records)

    res_seq, trace_df = pipe.run_sequence(test_df)
    assert len(trace_df) == 8 * 14
    assert res_seq.sensor_decision_states.shape == (8, 14)
