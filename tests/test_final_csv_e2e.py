"""Final Competition Verification: End-to-End CSV Test on Actual UCI Hydraulic Recording."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product import (
    SensorDisplayStatus,
    build_sensor_explanations,
    explanations_to_csv,
    explanations_to_json,
    validate_and_ingest_csv,
)
from veyra.ra_egcr import RAEGCRPipeline

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "uci_hydraulic_447" / "extracted"


def _load_actual_uci_cycle_as_1hz_df(cycle_idx: int) -> tuple[pd.DataFrame, dict[str, float]]:
    """Load an actual 60s UCI Hydraulic cycle from raw extracted/*.txt at 1 Hz alignment."""
    data: dict[str, object] = {
        "timestamp": pd.date_range("2026-12-01T00:00:00Z", periods=60, freq="1s").astype(str)
    }
    true_means: dict[str, float] = {}
    for ch in PHYSICAL_CHANNELS:
        with (RAW_DIR / f"{ch}.txt").open("r", encoding="utf-8") as fh:
            for idx, line in enumerate(fh):
                if idx == cycle_idx:
                    vals = np.fromstring(line.strip(), sep="\t", dtype=np.float64)
                    break
        true_means[ch] = float(np.mean(vals))
        # Downsample 6000 (100Hz) or 600 (10Hz) to 60 (1Hz) by block mean
        if len(vals) != 60:
            vals = vals.reshape(60, -1).mean(axis=1)
        data[f"custom_{ch.lower()}"] = vals
    return pd.DataFrame(data), true_means


def test_end_to_end_actual_uci_csv_workflow(tmp_path: Path) -> None:
    # Load actual held-out UCI test cycle 384 (split == "test")
    raw_df, true_means = _load_actual_uci_cycle_as_1hz_df(384)
    # Introduce simulated missingness on PS1 in the uploaded CSV
    raw_df["custom_ps1"] = np.nan

    csv_path = tmp_path / "uci_cycle_384_ps1_missing.csv"
    raw_df.to_csv(csv_path, index=False)

    # 1. Upload CSV & 2. Validate & 3. Map sensor columns
    uploaded_df = pd.read_csv(csv_path)
    col_map = {f"custom_{ch.lower()}": ch for ch in PHYSICAL_CHANNELS}
    ing = validate_and_ingest_csv(
        uploaded_df,
        upload_id="uci_cycle_384_ps1_missing.csv",
        column_mapping=col_map,
        expected_hz=1.0,
    )
    assert ing.valid, f"Validation failed unexpectedly: {ing.errors}"
    assert ing.is_time_series is True
    assert ing.estimated_hz == 1.0
    assert ing.feature_df.shape == (1, 154)

    # 4-8. Fit RA-EGCR strictly on train/val and run on actual ingested CSV measurements
    bench = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())

    pipe = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        cv_splits=2,
        sensor_specific_width_gate=True,
    ).fit(
        bench[bench["split"] == "train"].copy(),
        bench[bench["split"] == "val"].copy(),
        clean_df,
        calibrate_thresholds=True,
    )
    res = pipe.run(ing.feature_df, include_provenance=True)

    # 5. Detect sensor anomaly on PS1, 6. Reliability, 7. Reconstruct, 8. Uncertainty
    assert int(res.detector_masks.loc[0, "PS1"]) == 1
    assert float(res.reliability_scores.loc[0, "PS1"]) <= 0.50
    ps1_rec = float(res.reconstructed_means.loc[0, "PS1"])
    assert np.isfinite(ps1_rec)
    # Reconstructed PS1 must track actual withheld UCI cycle 384 mean closely (within 10 bar)
    assert abs(ps1_rec - true_means["PS1"]) < 10.0

    # 9. Evidence-grounded explanations & 10. JSON/CSV Export
    exps = build_sensor_explanations(ing.feature_df, res, row_pos=0)
    ps1_exp = [e for e in exps if e.sensor_identity == "PS1"][0]
    assert ps1_exp.original_observed_value is None
    assert ps1_exp.detected_status in (
        str(SensorDisplayStatus.INFERRED),
        str(SensorDisplayStatus.DEGRADED),
    )
    assert "PS1" in ps1_exp.justification

    json_out = json.loads(explanations_to_json(exps))
    assert len(json_out) == 14
    csv_out = explanations_to_csv(exps)
    assert "sensor_identity" in csv_out and "PS1" in csv_out

    # Test invalid CSV and insufficient evidence (< 8 sensors)
    bad_ing = validate_and_ingest_csv(pd.DataFrame({"PS1": ["err", np.inf]}))
    assert not bad_ing.valid and len(bad_ing.errors) >= 2

    sparse_cols = [
        c
        for c in uploaded_df.columns
        if c in ("timestamp", "custom_ps1", "custom_fs1", "custom_ts1")
    ]
    ins_ing = validate_and_ingest_csv(
        uploaded_df[sparse_cols],
        column_mapping={"custom_ps1": "PS1", "custom_fs1": "FS1", "custom_ts1": "TS1"},
    )
    assert ins_ing.valid
    assert any("INSUFFICIENT_EVIDENCE" in w for w in ins_ing.warnings)
    res_ins = pipe.run(ins_ing.feature_df, include_provenance=False)
    assert str(res_ins.gate_decisions.loc[0, "PS2"]) == "REJECT"
