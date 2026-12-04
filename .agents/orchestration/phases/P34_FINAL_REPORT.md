# VEYRA P34: Full Scientific Model Audit, Dataset Verification & Product UI/UX Rebuild — Final Report

**Phase:** `P34`  
**Date:** 2026-12-03  
**Git Base:** `a723b28` (uncommitted working tree preserved + checkpointed at `.cache/p34_pre_rebuild_backup.zip`)  
**Final Readiness Verdict:** **`CONDITIONAL PASS`** *(Full dataset ingestion, 2,205-cycle inference, leakage audit, exhaustive 16,384 coverage gating, 56 automated tests, and live headless Chrome CDP browser verification all passed; per-sensor conformal undercoverage on 5 sensors and synthetic-only fault evaluation remain honestly documented)*

---

## 1. Executive Summary

P34 conducted a full forensic audit of VEYRA's data ingestion, feature extraction, `RA-EGCR` scientific pipeline, leakage boundaries, conformal uncertainty calibration, baseline comparisons, and Streamlit UI/UX, followed by targeted engineering fixes and a complete 6-page product UI/UX rebuild.

- **Dataset Scanning & Feature Integrity (`PASS`):** Verified all `18` UCI Hydraulic Systems files (`14` physical channels + `4` excluded non-physical files `CE.txt`, `CP.txt`, `SE.txt`, `profile.txt`) across `2,205` cycles and `95,917,500` raw samples (`0` NaN, `0` ±Inf, `0` parsing failures, `1,238` legitimate `PS4` zero-variance cycles preserved, `max_abs_diff = 4.547e-13` vs `data/processed/cycle_features_14ch.csv`).
- **Full-Dataset Inference (`PASS`):** Ran the exact application inference path across all `2,205` cycles (`2,205 / 2,205` analysed, `0` rejected, `0` failed, `30,870` provenance records, `0` NaN/Inf, deterministic repeatability verified, clean UCI FAR = `0.00042`).
- **Model Validation & Calibration (`CONDITIONAL PASS`):** Held-out `test_df` (`n = 828`) achieves `Precision = 0.9366`, `Recall = 0.8834`, `F1 = 0.9092`, `Healthy FAR = 0.00356`, and overall mean sensor conformal coverage `0.9158` (vs `0.90` target), but **5 individual sensors remain undercovered**: `VS1 (0.6667)`, `EPS1 (0.8409)`, `TS2 (0.8571)`, `FS2 (0.8689)`, `PS2 (0.8824)`.
- **UI/UX Rebuild & Live Browser Verification (`PASS`):** Rebuilt the dashboard into a clean 6-page industrial product (`Workspace`, `Dataset inspection`, `Analysis results`, `Model validation`, `Demonstration lab`, `Documentation`) with light-theme configuration (`.streamlit/config.toml`), content-hash ingestion caching, multi-cycle analysis, and verified live in headless Chrome CDP across all 6 pages, file upload, and 5 responsive viewports (`0` console errors, `0` uncaught exceptions, `0` horizontal overflow).

---

## 2. Original Problems Identified

1. **Defect A — Raw UCI Non-Finite Stripping & Missing Profiling:** `uci_adapter.py::summarize_uci_matrix_to_features` stripped non-finite entries before `np.diff` and `half_delta` (diverging from `veyra.data.ingestion.compute_cycle_features_for_channel`) and discarded raw sample statistics.
2. **Defect B — Missing Modality Check in Coverage Eligibility:** `registry.py` and `dashboard/app.py` checked only `>= 8` physical sensors without enforcing `>= 3` physical modalities (`PS1–PS6 + TS1–TS2` = 8 sensors, 2 modalities was misclassified as `PARTIAL`).
3. **Defect C — Silent Duplicate User Sensor Mapping:** `sensor_mapping.py::auto_detect_sensor_mapping` silently dropped duplicate target sensor assignments in `user_mapping`.
4. **Defect D — Single-Cycle UI Lock-In:** `dashboard/app.py` only displayed `row_pos = 0` even when 2,205-cycle datasets were uploaded.
5. **Defect E — Double Uncached Ingestion, Stale State & Inactive Tab Execution:** `dashboard/app.py` called `ingest_uploaded_files` twice per rerun without content-hash caching, retained stale `veyra_analysis` across new uploads, ran 200-row test inference inside an Analysis expander on every rerun, and executed all 4 `st.tabs` in Demonstration.
6. **Defect F — Dishonest Chart Plotting:** `dashboard/charts.py::plot_uncertainty_intervals_by_sensor` plotted `REJECTED`/`MISSING` sensors at `y = 0.0` and mixed incompatible physical units on one linear axis.
7. **Defect G — Incomplete Disk Cache Key:** `load_veyra_system()` cache key checked only data file sizes/mtimes, not code/config version.
8. **Defect H — Dark-Theme Contrast Mismatch (Caught in Browser Inspection):** Headless Chrome defaulted to Streamlit dark theme (`#FAFAFA` text) over our light `#FFFFFF`/`#F4F6F9` surfaces until `.streamlit/config.toml` (`base = "light"`) and explicit metric/button CSS rules were added.

---

## 3. Changes Implemented

- `src/veyra/product/eligibility.py` *(new)*: `CoverageEligibilityAssessment` and `assess_coverage_eligibility` enforcing `>= 8` valid physical sensors AND `>= 3` physical modalities.
- `src/veyra/product/ingestion/profiling.py` *(new)*: `ScanStatus` lifecycle enum, `ChannelProfile`, `DataQualityFinding`, `DatasetScanReport`, vectorized `profile_raw_channel_matrix`, and `profile_tabular_channel`.
- `src/veyra/product/ingestion/uci_adapter.py`: Vectorized `summarize_uci_matrix_to_features` matching `compute_cycle_features_for_channel` (`edge_case_max_diff = 0.0`) and attached `ChannelProfile` per file.
- `src/veyra/product/ingestion/sensor_mapping.py`, `validation.py`, `registry.py`: Added `find_duplicate_sensor_mappings`, extended `UniversalIngestionResult` with `scan_status`, `scan_report`, `eligibility`, `total_raw_samples`, `raw_non_finite_values`, `file_mapping_table`, and enforced modality-aware coverage & raw non-finite accounting.
- `src/veyra/product/explanations.py` & `__init__.py`: Added `build_dataset_analysis_summary`, `min_required_modalities=3` in `build_insufficient_coverage_assessment`, and `multi_cycle_summary_to_csv/json`.
- `.streamlit/config.toml`, `dashboard/theme.py`, `dashboard/charts.py`, `dashboard/state.py`, `dashboard/views/*.py`, `dashboard/app.py`: Modular 6-page industrial UI, content-hash ingestion caching, stale-state clearing, multi-cycle exploration, scale-normalized uncertainty plots (never plotting `y=0` for missing/rejected), and isolated `Model validation` & `Demonstration lab`.
- `scripts/run_p34_dataset_audit.py`, `scripts/run_p34_model_validation.py`, `scripts/run_p34_browser_verification.mjs`, `tests/test_p34_audit_and_validation.py`, updated `tests/test_t021_dashboard_smoke.py`.

---

## 4. Dataset Scanning Results

- **Raw Integrity:** `archive_sha256 = 24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2` (unchanged).
- **Files Scanned:** `18` (`14` physical + `4` excluded: `CE`, `CP`, `SE`, `profile`).
- **Cycles & Samples:** `2,205` cycles, `95,917,500` raw samples scanned in `17.24 s` (`0` NaN, `0` ±Inf, `0` parsing failures).
- **Legitimate Zeros Preserved:** `PS4` `1,238 / 2,205` zero-variance cycles (`66.68%` zeros) preserved as `VALID`.
- **Feature Parity:** `max_diff_vs_processed_csv = 4.547e-13`; `edge_case_max_diff = 0.0`; `spot_checks_max_diff = 0.0`.
- **Exports:** `reports/p34/P34_dataset_scan_report.json`, `reports/p34/P34_channel_profile.csv`, `reports/p34/P34_file_inventory.csv`.

---

## 5. Full Dataset Inference Results (All 2,205 Cycles)

- **Accounting:** `2,205 available / 2,205 scanned / 2,205 successfully analysed / 0 rejected / 0 failed`.
- **Provenance & Determinism:** `30,870` provenance records (`2,205 × 14`); `0` NaN/Inf in `detector_probs`, `reliability_scores`, or `fused_means`; bit-identical across repeated deterministic runs.
- **Clean Healthy UCI FAR:** `0.00042` overall (`train: 0.00038`, `val: 0.00000`, `test: 0.00103`).

---

## 6. Model Architecture Findings

- `RAEGCRPipeline` (`cv_splits=2` in dashboard/P29 vs `4` class default, `alpha=0.10`, `min_healthy_sensors=8`, `sensor_specific_width_gate=True`, `std_plausibility_margin_sigma=1.0`) + `JointEquipmentSensorReasoner(min_healthy_sensors=8, min_healthy_modalities=3)`.
- Cycle-level summarization (`7` scalar statistics per `60 s` cycle) discards spectral/harmonic content, sub-cycle phase timing, and inter-channel sub-cycle lag.

---

## 7. Leakage Audit

- `uci_hydraulic_split_manifest.csv` (`primary`): `0` `group_id` overlaps across `train`/`val`/`test`; `81` train cycles flagged `purged_from_training`, `81` holdout cycles flagged `edge`.
- `missingness_aware_benchmark_154f.csv`: `0` `parent_cycle_index` overlaps across `train`/`val`/`test`.
- `channel_scales_train.json`: Computed strictly from train-only raw waveforms via `compute_train_channel_scales()`.
- Documented `fit()` coupling: `RAEGCRPipeline.fit()` lines 525–526 reuse full-train `regime_estimator_` and `val`-calibrated `uncertainty_`/`gate_` in the train OOF diagnoser loop (`test_df` is never touched).

---

## 8. Fault Detection Performance (`test_df`, `n = 828` + Deterministic Synthetic Extra)

- **Overall `test_df`:** `Precision = 0.9366`, `Recall = 0.8834`, `F1 = 0.9092`, `Healthy FAR = 0.00356`, `CM [TN, FP, FN, TP] = [10901, 39, 76, 576]`.
- **By Family (all synthetic):** `missing_random` (`F1=0.9952`), `missing_interval` (`0.9867`), `noise` (`0.9730`), `drift` (`0.9124`), `synthetic_spikes` (`0.8899`), `bias` (`0.8611`), `synthetic_intermittent` (`0.7908`), `synthetic_clipping` (`0.7080`), `frozen` (`0.7052`). Clean `healthy` FAR = `0.00103`.

---

## 9. Reconstruction Performance

- **Faulty-Channel Normalized MAE (`n = 480` cycles):** `RA-EGCR = 0.0603`, `CrossSensorRidge = 0.0679`, `MedianImputer = 0.6420`.
- Best per-sensor `RA-EGCR` Norm MAE: `PS2 (0.0085)`, `PS5 (0.0111)`, `TS1 (0.0179)`, `FS1 (0.0225)`. Hardest: `VS1 (0.1814)`, `TS3 (0.1169)`.

---

## 10. Uncertainty Calibration (Nominal Target = `0.90`)

- **Overall Mean Sensor Coverage:** `0.9158` (`cooler=3`: `0.8939`, `cooler=20`: `0.9045`, `cooler=100`: `0.9541`).
- **Undercovered Sensors (< 0.90):** `VS1 (0.6667)`, `EPS1 (0.8409)`, `TS2 (0.8571)`, `FS2 (0.8689)`, `PS2 (0.8824)`.

---

## 11. Per-Sensor Assessment

- High F1 (`>= 0.94`): `PS5 (0.9912)`, `PS3 (0.9663)`, `FS1 (0.9630)`, `PS1 (0.9583)`, `EPS1 (0.9556)`, `PS2 (0.9444)`, `PS4 (0.9412)`.
- Moderate/Weak F1: `FS2 (0.9355)`, `PS6 (0.9184)`, `TS1 (0.9111)`, `TS4 (0.8706)`, `TS2 (0.8605)`, `TS3 (0.7872)`, `VS1 (0.6914)`.

---

## 12. Sensor-Coverage Assessment (Exhaustive `2^14 = 16,384` Masks)

- **Eligible (`>= 8` sensors AND `>= 3` modalities):** `6,419 / 16,384` (`39.18%`).
- **Ineligible:** `9,965 / 16,384` (`60.82%`), including `46` 8-sensor, `10` 9-sensor, and `1` 10-sensor combinations (`PS1–PS6 + TS1–TS4`) that fail `< 3` modalities.
- All 7 `SensorEvidenceState` values verified.

---

## 13. Baseline Comparison (Cycle-Group Bootstrap 95% CI, `B = 500`, `n = 480`)

| Metric | `RA-EGCR` | Baseline | Difference | Sample count | 95% Group Bootstrap CI | Assessment |
|---|---:|---:|---:|---:|---|---|
| Normalized MAE | 0.0603 | 0.0679 (`CrossSensorRidge`) | -0.0076 | 480 | `[-0.0274, 0.0233]` | No significant difference |
| Normalized MAE | 0.0603 | 0.6420 (`MedianImputer`) | -0.5817 | 480 | `[-0.7809, -0.3092]` | `RA-EGCR` significantly lower error |

---

## 14. Runtime and Memory

- Warm disk-cache load: `1.024 s`
- Full 14-file UCI ingestion + profiling: `20.085 s` (`17.24 s` in standalone audit)
- Full 2,205-cycle inference (`include_provenance=False`): `2.120 s` (`0.961 ms/cycle`, `1,040.31 cyc/s`, `16.56 MB` peak traced)
- Full 2,205-cycle inference (`include_provenance=True`): `7.522 s` (`3.411 ms/cycle`, `29.40 MB` peak traced)

---

## 15. UI/UX Changes

- Rebuilt into 6 single-purpose pages (`Workspace`, `Dataset inspection`, `Analysis results`, `Model validation`, `Demonstration lab`, `Documentation`) with `.streamlit/config.toml` light theme (`#F4F6F9` bg, `#FFFFFF` surface, `#172033` text, `#2859C5` primary blue), 5-step stepper, sensor mapping & duplicate rejection, full raw scan drill-down, multi-cycle analysis & Result Validity card, and isolated synthetic Demonstration Lab.

---

## 16. Browser Verification and Screenshots (`PASS`)

- Executed `scripts/run_p34_browser_verification.mjs` against live `streamlit run dashboard/app.py` and headless Chrome CDP (`127.0.0.1:9222`).
- Verified all 6 pages, real `PS5.txt` upload (`task-227`), UCI sample analysis, `0` console errors, `0` uncaught exceptions, and `0` horizontal overflow across `1600x1000`, `1366x768`, `1024x768`, `768x1024`, and `390x844`.
- Screenshots saved under `reports/p34/screenshots/` (`01_workspace_empty.png` .. `15_responsive_390x844.png`).

---

## 17. Automated Testing Results

- Full regression suite (`12` test files including `test_p23_8_remediation`, `test_p25`, `test_p26`, `test_p29`, `test_universal_ingestion`, `test_p32`, `test_p33`, `test_t021_dashboard_smoke`, `test_final_csv_e2e`, `test_p34_audit_and_validation`, `test_t008`): **`56 passed, 1 warning in 673.14s`**.
- `ruff check --ignore E501` on all P34 modules/tests: **`All checks passed!`**.
- `git diff --check`: **`0` issues**.

---

## 18. Remaining Limitations

1. Synthetic sensor faults only (UCI ID 447 has native equipment labels only).
2. Per-sensor conformal undercoverage on `VS1` (`0.6667`), `EPS1` (`0.8409`), `TS2` (`0.8571`), `FS2` (`0.8689`), and `PS2` (`0.8824`).
3. Low recall on `frozen` (`0.5596`) and `synthetic_clipping` (`0.5575`).
4. Optional `openpyxl`, `xlrd`, and `h5py` are not installed (Excel/HDF5 raise actionable `UnsupportedFormatError`).
5. `.venv` Python 3.13.14 is blocked by Windows Application Control on `pandas._libs.tslibs`; system `C:\Python314\python.exe` (3.14.7) is used.

---

## 19. Final Readiness Verdict

**`CONDITIONAL PASS`** — VEYRA is scientifically audited, end-to-end verified across all 2,205 UCI cycles and 95.92M raw samples, browser-verified with 0 console/exception errors, and ready for human review of `git diff` prior to commit.
