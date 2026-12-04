# VEYRA P34: Complete Dataset Ingestion & Scanning Audit

**Phase:** `P34` (Phase 2 Dataset Audit)  
**Date:** 2026-12-03  
**Artifacts Exported:**
- `reports/p34/P34_dataset_scan_report.json`
- `reports/p34/P34_channel_profile.csv`
- `reports/p34/P34_file_inventory.csv`
- `reports/p34/p34_feature_verification.json`

---

## 1. Dataset Identity & Full Scan Summary

- **Dataset:** UCI Condition Monitoring of Hydraulic Systems (`ID 447`, DOI `10.24432/C5CW21`, CC BY 4.0)
- **Raw Archive Integrity:** `archive_sha256 = 24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2`, `profile_sha256 = 867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a` (raw files untouched).
- **Files Scanned:** `18` (`14` physical channels `PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1` + `4` excluded non-physical files `CE.txt`, `CP.txt`, `SE.txt`, `profile.txt` per `D012`).
- **Scan Status:** `Completed with warnings` (warning strictly reflects intentional exclusion of `CE`, `CP`, `SE`, `profile` and `PS4` zero-variance informational note).
- **Total Cycles Processed:** `2,205` (all `60 s` cycles).
- **Total Raw Samples Scanned:** `95,917,500` across the 14 physical channels (`7 × 13,230,000 + 2 × 1,323,000 + 5 × 132,300`), with `0` NaN, `0` +Inf, `0` -Inf, `0` malformed entries, and `0` parsing failures.
- **Scan Duration:** `17.24 s` end-to-end through `ingest_uploaded_files`.

---

## 2. Per-Channel Raw Sample Statistics (All 14 Physical Sensors, 2,205 Cycles)

| Sensor | Modality | Unit | Hz | Observed Shape | Raw Samples | Min | Max | Mean | Std | Median | Zero % | Non-Finite | Constant Cycles |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `PS1` | pressure | bar | 100 | `(2205, 6000)` | 13,230,000 | 133.130 | 191.920 | 160.485 | 16.133 | 153.940 | 0.00% | 0 | 0 |
| `PS2` | pressure | bar | 100 | `(2205, 6000)` | 13,230,000 | 0.000 | 167.770 | 109.380 | 48.103 | 125.700 | 13.41% | 0 | 0 |
| `PS3` | pressure | bar | 100 | `(2205, 6000)` | 13,230,000 | 0.000 | 18.828 | 1.753 | 0.935 | 2.047 | 14.49% | 0 | 0 |
| `PS4` | pressure | bar | 100 | `(2205, 6000)` | 13,230,000 | 0.000 | 10.266 | 2.600 | 4.298 | 0.000 | 66.68% | 0 | **1,238** |
| `PS5` | pressure | bar | 100 | `(2205, 6000)` | 13,230,000 | 8.318 | 10.041 | 9.163 | 0.577 | 9.108 | 0.00% | 0 | 0 |
| `PS6` | pressure | bar | 100 | `(2205, 6000)` | 13,230,000 | 8.268 | 9.910 | 9.079 | 0.550 | 9.023 | 0.00% | 0 | 0 |
| `EPS1` | power | W | 100 | `(2205, 6000)` | 13,230,000 | 2097.800 | 2995.200 | 2495.509 | 218.222 | 2425.600 | 0.00% | 0 | 0 |
| `FS1` | flow | l/min | 10 | `(2205, 600)` | 1,323,000 | 0.000 | 20.479 | 6.199 | 3.214 | 7.641 | 5.65% | 0 | 0 |
| `FS2` | flow | l/min | 10 | `(2205, 600)` | 1,323,000 | 8.764 | 10.453 | 9.649 | 0.449 | 9.687 | 0.00% | 0 | 0 |
| `TS1` | temperature | degC | 1 | `(2205, 60)` | 132,300 | 34.984 | 58.207 | 45.425 | 7.993 | 44.859 | 0.00% | 0 | 0 |
| `TS2` | temperature | degC | 1 | `(2205, 60)` | 132,300 | 40.707 | 62.176 | 50.366 | 7.396 | 49.805 | 0.00% | 0 | 0 |
| `TS3` | temperature | degC | 1 | `(2205, 60)` | 132,300 | 38.145 | 59.539 | 47.662 | 7.451 | 47.090 | 0.00% | 0 | 0 |
| `TS4` | temperature | degC | 1 | `(2205, 60)` | 132,300 | 30.355 | 53.145 | 40.736 | 8.106 | 40.437 | 0.00% | 0 | 0 |
| `VS1` | vibration | mm/s | 1 | `(2205, 60)` | 132,300 | 0.483 | 2.546 | 0.613 | 0.080 | 0.599 | 0.00% | 0 | 0 |

### Legitimate Zero-Value & Zero-Variance Verification
- `PS4` contains `8,821,451` zero samples (`66.68%`) and `1,238` legitimate zero-variance cycles (`PS4_std == 0.0`). These are preserved as finite physical baseline measurements (`status = VALID`, `INFO` finding), never misclassified as missing or faulty.
- `PS2` (`13.41%` zeros), `PS3` (`14.49%` zeros), and `FS1` (`5.65%` zeros) also contain legitimate zero-flow/zero-pressure intervals during cycle idle phases.

---

## 3. Derived Feature Verification & Information Loss Analysis

1. **Defect A Fixed (`uci_adapter.py::summarize_uci_matrix_to_features`):**
   - Previously, `uci_adapter.py` filtered `vals[np.isfinite(vals)]` before `np.diff` and `half_delta`, diverging from `veyra.data.ingestion.compute_cycle_features_for_channel` on partial NaNs, `±Inf`, and odd-length arrays.
   - Vectorized `summarize_uci_matrix_to_features` now matches `compute_cycle_features_for_channel` exactly (`edge_case_max_diff = 0.0` across zeros, constant signals, partial NaNs, and odd lengths).
2. **Full 2,205 × 98 Parity Check:**
   - Comparing `ingest_uploaded_files()` output across all 14 raw files against `data/processed/cycle_features_14ch.csv` yields `max_abs_diff = 4.547e-13` (floating-point rounding only).
   - Independent raw-file spot checks on `PS1` (cycle 0), `PS4` (zero-variance cycle), `EPS1` (cycle 100), `FS1` (cycle 500), `TS1` (cycle 1200), and `VS1` (cycle 2204) yield `max_abs_diff = 0.0`.
3. **Information Lost During Cycle-Level Summarization (Documented Limitation):**
   - Summarizing `6,000` (100 Hz), `600` (10 Hz), or `60` (1 Hz) raw samples per cycle into `7` scalar statistics (`mean`, `std`, `min`, `max`, `diff1_std`, `half_delta`, `iqr`) discards:
     - Spectral / frequency-domain content (harmonics, vibration resonances, pump-stroke periodicity).
     - Exact transient phase timing within the `60 s` load cycle (e.g., valve switching edges at specific seconds).
     - Inter-channel sub-cycle phase lags and cross-correlation.
     - Single-sample spikes that do not materially shift cycle `mean` or `std` (though extreme spikes affect `min`/`max`).
   - Therefore, VEYRA's inference model (`RAEGCRPipeline`) evaluates **cycle-level summary features**, while `DatasetScanReport` inspects **all raw samples** for data quality and representative waveforms.

---

## 4. P32 & P34 Ingestion Regressions Verified

- `PS5.txt`-only upload: `n_non_finite_values = 0`, `coverage_status = INSUFFICIENT_COVERAGE`, `13` missing channels never counted as faults.
- Duplicate UCI channel upload (`PS5.txt` × 2): rejected with explicit error (`dup_uci_rejected = True`).
- Duplicate CSV user mapping (`a -> PS1, b -> PS1`): rejected with explicit error (`dup_csv_mapping_rejected = True`).
- Invalid uploaded channel (`PS1` all `"bad"`): classified as `PRESENT_BUT_INVALID`, distinct from `MISSING_FROM_UPLOAD`.
- Modality-aware coverage gate: `8` sensors across `2` modalities (`PS1–PS6 + TS1–TS2`) classified as `INSUFFICIENT_COVERAGE` (`eligible = False`).
