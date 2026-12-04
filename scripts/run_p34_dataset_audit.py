"""P34 Phase 2: Complete 14-Channel UCI Dataset Scan, Feature Verification & Regression Audit."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import EXCLUDED_VIRTUAL_CHANNELS, PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import (  # noqa: E402
    CYCLE_FEATURE_SUFFIXES,
    compute_cycle_features_for_channel,
    verify_raw_integrity,
)
from veyra.product.ingestion import ingest_uploaded_files  # noqa: E402
from veyra.product.ingestion.uci_adapter import summarize_uci_matrix_to_features  # noqa: E402

RAW_DIR = ROOT / "data" / "raw" / "uci_hydraulic_447"
EXTRACTED_DIR = RAW_DIR / "extracted"
OUT_DIR = ROOT / "reports" / "p34_2"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _independent_cycle_stats(vals: np.ndarray) -> dict[str, float]:
    """Independent reference implementation of the 7 cycle summary statistics."""
    arr = np.asarray(vals, dtype=np.float64)
    arr = np.where(np.isfinite(arr), arr, np.nan)
    n = len(arr)
    mid = n // 2
    diffs = np.diff(arr) if n > 1 else np.array([0.0])
    fh = float(np.nanmean(arr[:mid])) if n > 1 else float(arr[0])
    lh = float(np.nanmean(arr[mid:])) if n > 1 else float(arr[0])
    q75, q25 = np.nanpercentile(arr, [75, 25])
    return {
        "mean": float(np.nanmean(arr)),
        "std": float(np.nanstd(arr)),
        "min": float(np.nanmin(arr)),
        "max": float(np.nanmax(arr)),
        "diff1_std": float(np.nanstd(diffs)) if n > 1 else 0.0,
        "half_delta": lh - fh if n > 1 else 0.0,
        "iqr": float(q75 - q25),
    }


def main() -> None:
    integrity = verify_raw_integrity(RAW_DIR)

    # 1. Full 14-channel + virtual/profile upload through universal ingestion
    t0 = time.perf_counter()
    all_files = [(f"{ch}.txt", (EXTRACTED_DIR / f"{ch}.txt").read_bytes()) for ch in PHYSICAL_CHANNELS]
    for vch in (*EXCLUDED_VIRTUAL_CHANNELS, "profile"):
        vp = EXTRACTED_DIR / f"{vch}.txt"
        if vp.exists():
            all_files.append((f"{vch}.txt", vp.read_bytes()))

    ing = ingest_uploaded_files(all_files, upload_id="UCI_Hydraulic_447_Full_14ch")
    scan_sec = time.perf_counter() - t0

    assert ing.valid, f"Full UCI ingestion failed: {ing.errors}"
    assert ing.scan_report is not None
    assert ing.feature_df.shape == (2205, 98)

    # Export required Phase 2 artifacts to reports/p34_2/ (preserving reports/p34/ intact)
    (OUT_DIR / "p34_2_dataset_scan_report.json").write_text(
        ing.scan_report.to_json(), encoding="utf-8"
    )
    ing.scan_report.channel_profile_df().to_csv(
        OUT_DIR / "p34_2_channel_profile.csv", index=False
    )
    ing.scan_report.file_inventory_df().to_csv(
        OUT_DIR / "p34_2_file_inventory.csv", index=False
    )

    # 2. Independent feature verification against processed CSV & raw files
    proc_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    feat_cols = [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]
    diff_matrix = np.abs(
        ing.feature_df[feat_cols].to_numpy(dtype=np.float64)
        - proc_df[feat_cols].to_numpy(dtype=np.float64)
    )
    max_diff_vs_processed = float(np.max(diff_matrix))

    # Spot-check independent raw cycle calculations
    ps4_std = ing.feature_df["PS4_std"].to_numpy()
    ps4_zero_cyc = int(np.where(ps4_std == 0.0)[0][0])
    spot_checks = [
        ("PS1", 0),
        ("PS4", ps4_zero_cyc),
        ("EPS1", 100),
        ("FS1", 500),
        ("TS1", 1200),
        ("VS1", 2204),
    ]
    spot_results = []
    for ch, cyc in spot_checks:
        raw_mat = np.loadtxt(EXTRACTED_DIR / f"{ch}.txt", delimiter="\t", dtype=np.float64)
        indep = _independent_cycle_stats(raw_mat[cyc])
        for suf in CYCLE_FEATURE_SUFFIXES:
            app_val = float(ing.feature_df.loc[cyc, f"{ch}_{suf}"])
            proc_val = float(proc_df.loc[cyc, f"{ch}_{suf}"])
            spot_results.append(
                {
                    "channel": ch,
                    "cycle": cyc,
                    "feature": suf,
                    "independent": indep[suf],
                    "app_ingested": app_val,
                    "processed_csv": proc_val,
                    "abs_diff_app": abs(indep[suf] - app_val),
                    "abs_diff_proc": abs(indep[suf] - proc_val),
                }
            )

    # 3. Edge-case parity check: summarize_uci_matrix_to_features vs compute_cycle_features_for_channel
    rng = np.random.default_rng(20261201)
    edge_mat = np.vstack(
        [
            np.zeros(11),  # all zeros, odd length
            np.full(11, 42.5),  # constant signal
            np.array([1.0, 2.0, np.nan, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0]),  # partial NaN
            rng.normal(100.0, 15.0, size=11),  # normal signal
        ]
    )
    app_edge = summarize_uci_matrix_to_features("PS1", edge_mat)
    ref_edge = compute_cycle_features_for_channel(edge_mat, "PS1")
    edge_max_diff = float(np.nanmax(np.abs(app_edge.to_numpy() - ref_edge.to_numpy())))

    # 4. P32 regression checks
    ps5_ing = ingest_uploaded_files([("PS5.txt", (EXTRACTED_DIR / "PS5.txt").read_bytes())])
    dup_uci = ingest_uploaded_files(
        [
            ("PS5.txt", b"1.0\t2.0\n3.0\t4.0\n"),
            ("PS5.txt", b"1.0\t2.0\n3.0\t4.0\n"),
        ]
    )
    dup_map = ingest_uploaded_files(
        [("d.csv", b"a,b\n1.0,2.0\n3.0,4.0\n")],
        column_mapping={"a": "PS1", "b": "PS1"},
    )
    inv_df = pd.DataFrame({"PS1": ["bad", "bad"], "PS2": [10.0, 11.0]})
    inv_ing = ingest_uploaded_files([("inv.csv", inv_df.to_csv(index=False).encode("utf-8"))])

    mod_2_ing = ingest_uploaded_files(
        [(f"{ch}.txt", (EXTRACTED_DIR / f"{ch}.txt").read_bytes()) for ch in ("PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "TS1", "TS2")]
    )

    summary = {
        "raw_integrity": integrity,
        "scan_duration_sec": round(scan_sec, 3),
        "scan_status": ing.scan_status,
        "total_files": ing.scan_report.total_files,
        "total_cycles": ing.scan_report.total_cycles_processed,
        "total_raw_samples": ing.total_raw_samples,
        "raw_non_finite_values": ing.raw_non_finite_values,
        "n_non_finite_values": ing.n_non_finite_values,
        "excluded_virtual_channels": ing.excluded_virtual_channels,
        "ps4_zero_variance_cycles": int((ing.feature_df["PS4_std"] == 0.0).sum()),
        "max_diff_vs_processed_csv": max_diff_vs_processed,
        "edge_case_max_diff": edge_max_diff,
        "spot_checks_max_diff": max(r["abs_diff_app"] for r in spot_results),
        "regressions": {
            "ps5_only_non_finite": ps5_ing.n_non_finite_values,
            "ps5_only_coverage": ps5_ing.coverage_status,
            "dup_uci_rejected": not dup_uci.valid,
            "dup_csv_mapping_rejected": not dup_map.valid,
            "invalid_sensor_detected": inv_ing.invalid_sensors,
            "eight_sensors_two_modalities_coverage": mod_2_ing.coverage_status,
            "eight_sensors_two_modalities_eligible": mod_2_ing.eligibility.eligible if mod_2_ing.eligibility else None,
        },
        "spot_checks": spot_results,
    }
    (OUT_DIR / "p34_2_feature_verification.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in summary.items() if k != "spot_checks"}, indent=2))


if __name__ == "__main__":
    main()
