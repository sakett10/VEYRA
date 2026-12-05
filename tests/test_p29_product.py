"""P29 tests for external adapter, CSV/manual ingestion, and evidence explanations."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.product import (
    PADERBORN_CHANNELS,
    SensorDisplayStatus,
    build_sensor_explanations,
    evaluate_external_multisignal_domain,
    explanations_to_csv,
    explanations_to_json,
    ingest_manual_input,
    summarize_window_features,
    validate_and_ingest_csv,
)
from veyra.ra_egcr import RAEGCRPipeline


def test_external_multisignal_adapter_paderborn_schema() -> None:
    rng = np.random.default_rng(20261201)
    rows = []
    for wid in range(40):
        base = rng.normal(0.0, 1.0)
        for _ in range(20):
            rows.append(
                {
                    "window_id": wid,
                    "condition_label": "healthy" if wid < 20 else "outer_race",
                    "MOTOR_CURR_1": 2.0 + 0.5 * base + rng.normal(0, 0.05),
                    "MOTOR_CURR_2": -2.0 - 0.5 * base + rng.normal(0, 0.05),
                    "VIBRATION_1": 0.4 * abs(base) + rng.normal(0, 0.02),
                    "TORQUE": 10.0 + 1.5 * base + rng.normal(0, 0.05),
                    "SPEED": 1500.0 + 5.0 * base + rng.normal(0, 0.5),
                    "TEMP_BEARING": 45.0 + 0.3 * base + rng.normal(0, 0.05),
                }
            )
    raw_ext = pd.DataFrame(rows)
    win_df = summarize_window_features(raw_ext, PADERBORN_CHANNELS)
    assert len(win_df) == 40
    report = evaluate_external_multisignal_domain(win_df)
    assert report.n_windows == 40
    assert len(report.modalities) == 5
    assert report.injected_fault_recall > 0.80
    assert 0.50 <= report.conformal_coverage <= 1.0


def test_csv_ingestion_validation_and_mapping() -> None:
    # 1. Empty CSV
    res_empty = validate_and_ingest_csv(pd.DataFrame())
    assert not res_empty.valid
    assert res_empty.errors

    # 2. Malformed + Inf + unit mismatch
    bad_df = pd.DataFrame({"PS1": ["bad", np.inf], "FS1": [10.0, 11.0]})
    res_bad = validate_and_ingest_csv(bad_df, declared_units={"PS1": "psi"})
    assert not res_bad.valid
    assert any("Unit mismatch" in e for e in res_bad.errors)
    assert any("malformed" in e for e in res_bad.errors)
    assert any("non-finite" in e for e in res_bad.errors)

    # 3. Valid CSV with timestamp, duplicate timestamp warning, and explicit column mapping
    good_df = pd.DataFrame(
        {
            "timestamp": ["2026-12-01T00:00:00", "2026-12-01T00:00:01", "2026-12-01T00:00:01"],
            "pressure_main": [150.0, 151.0, 151.0],
            "flow_main": [6.5, 6.6, 6.6],
            "extra_col": [1, 2, 3],
        }
    )
    res_ok = validate_and_ingest_csv(
        good_df,
        upload_id="pump_run_01",
        column_mapping={"pressure_main": "PS1", "flow_main": "FS1"},
        declared_units={"PS1": "bar", "FS1": "l/min"},
    )
    assert res_ok.valid
    assert res_ok.is_time_series
    assert res_ok.n_duplicate_timestamps == 1
    assert res_ok.metadata.dataset_or_upload_id == "pump_run_01"
    assert res_ok.feature_df.shape == (1, 154)


def test_manual_input_single_vs_timeseries_and_explanations() -> None:
    # Single dict rejected in time-series mode
    bad_man = ingest_manual_input({"PS1": 150.0}, is_time_series=True)
    assert not bad_man.valid

    # Single reading valid with warning
    single = {ch: 10.0 for ch in PHYSICAL_CHANNELS}
    ok_single = ingest_manual_input(single, is_time_series=False)
    assert ok_single.valid
    assert not ok_single.is_time_series
    assert any("Single-reading" in w for w in ok_single.warnings)

    # Explanations & export on fitted pipeline
    rng = np.random.default_rng(20261201)
    n_tr, n_va = 80, 30

    def _mk(n: int, start: int, groups: np.ndarray) -> pd.DataFrame:
        d = {
            f"{ch}_{s}": rng.normal(10.0, 1.0, n)
            for ch in PHYSICAL_CHANNELS
            for s in CYCLE_FEATURE_SUFFIXES
        }
        out = pd.DataFrame(d)
        out["cycle_index"] = np.arange(start, start + n)
        out["parent_cycle_index"] = np.arange(start, start + n)
        out["group_id"] = groups
        out["cooler"] = np.where(groups % 2 == 0, 100, 20)
        out["valve"] = 100
        out["pump"] = 0
        out["accumulator"] = 130
        out["fault_type"] = "healthy"
        for ch in PHYSICAL_CHANNELS:
            out[f"fault_mask_{ch}"] = 0
        return out

    train_df = _mk(n_tr, 0, np.repeat([0, 1, 2, 3], 20))
    train_f = train_df.iloc[:24].copy()
    train_f["cycle_index"] = np.arange(n_tr + 2 * n_va, n_tr + 2 * n_va + 24)
    train_f["fault_type"] = "missing_random"
    for ch in ("PS1", "PS2", "PS3"):
        for s in CYCLE_FEATURE_SUFFIXES:
            train_f[f"{ch}_{s}"] = np.nan
        train_f[f"fault_mask_{ch}"] = 1
    train_all = pd.concat([train_df, train_f], ignore_index=True)

    val_df = _mk(n_va, n_tr, np.repeat([4, 5], 15))
    val_f = val_df.copy()
    val_f["cycle_index"] = np.arange(n_tr + n_va, n_tr + 2 * n_va)
    val_f["fault_type"] = "missing_random"
    for ch in PHYSICAL_CHANNELS:
        for s in CYCLE_FEATURE_SUFFIXES:
            val_f.loc[val_f.index[:4], f"{ch}_{s}"] = np.nan
        val_f.loc[val_f.index[:4], f"fault_mask_{ch}"] = 1
    val_all = pd.concat([val_df, val_f], ignore_index=True)
    clean_df = pd.concat([train_df, val_df], ignore_index=True)
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}

    pipe = RAEGCRPipeline(channel_scales=scales, cv_splits=2).fit(
        train_all, val_all, clean_df, calibrate_thresholds=False
    )
    row = val_df.iloc[:1].copy()
    for s in CYCLE_FEATURE_SUFFIXES:
        row[f"PS1_{s}"] = np.nan
    res = pipe.run(row, include_provenance=False)
    exps = build_sensor_explanations(row, res, row_pos=0)
    assert len(exps) == len(PHYSICAL_CHANNELS)
    ps1_exp = [e for e in exps if e.sensor_identity == "PS1"][0]
    assert ps1_exp.detected_status in (
        str(SensorDisplayStatus.INFERRED),
        str(SensorDisplayStatus.DEGRADED),
        str(SensorDisplayStatus.REJECTED),
        str(SensorDisplayStatus.MISSING),
    )
    parsed = json.loads(explanations_to_json(exps))
    assert len(parsed) == 14
    csv_text = explanations_to_csv(exps)
    assert "sensor_identity" in csv_text
