# VEYRA P34.1: Independent Release Audit

**Audit Phase:** `P34.1` (Independent Release Audit — Audit-Only, Zero Code Modifications)  
**Date:** 2026-12-03  
**Git Base:** `a723b28` (`chore: establish reproducible dataset storage structure`, uncommitted working tree)  
**Final Verdict:** **`NOT READY`**

---

## 1. Executive Verdict

**Verdict: `NOT READY`**

Independent inspection of the P34 source code, validation runners, exported CSV/JSON artifacts, browser-verification logs, and live screenshots establishes that while VEYRA's core `RA-EGCR` pipeline, raw UCI data integrity (`archive_sha256` exact match), leakage-safe regime-group split isolation (`0` group/parent overlap), and `16,384`-mask eligibility combinatorics (`6,419` eligible) are fundamentally sound, **five Release Blockers** prevent approval for release:

1. **False Browser Verification `PASS` (`RELEASE BLOCKER`):** [browser_verification_report.json](file:///c:/Users/saket/Documents/VEYRA/reports/p34/browser_verification_report.json) reports `"status": "PASS"` even though `"ps5_upload_verified": false`, `02_upload_mapping_ps5.png` is a stale dark-theme screenshot from an earlier run, `03_dataset_scan_inventory.png` / `04_dataset_quality_report.png` show an empty `"No dataset staged yet"` page, and `05`/`06`/`07` Analysis captures are unscrolled duplicates.
2. **Severe Live UI Truncation (`RELEASE BLOCKER`):** At standard laptop (`1366x768`), KPI cards truncate critical values (`Supp...`, `Acce...`, `Suffic...`, `2205 / 2...`) and buttons (`Load Full 14-Ch Raw UC...`); at tablet portrait (`768x1024`), all 10 KPI cards collapse to 1–2 characters (`Cycl... 1...`, `Data... P..`, `Unc... A..`, `Evid... S..`).
3. **Contaminated Reconstruction & Baseline Comparison (`RELEASE BLOCKER`):** [run_p34_model_validation.py](file:///c:/Users/saket/Documents/VEYRA/scripts/run_p34_model_validation.py) evaluates `RA-EGCR` on `res_test.reconstructed_means` across all `652` true faults, including `76` un-reconstructed False Negatives (`FN`) where `reconstructed_means` passes through corrupted input values. This inflates `RA-EGCR` Normalized MAE from true `0.0246` (TP-only, `n = 576`) / `0.0287` (oracle-masked, `n = 652`) to `0.0603` and invalidates the `"No significant difference"` vs. `CrossSensorRidge` (`0.0679`) claim displayed in [P34_FINAL_REPORT.md](file:///c:/Users/saket/Documents/VEYRA/.agents/orchestration/phases/P34_FINAL_REPORT.md) and the live `Model validation` page.
4. **Unreachable `PRESENT_AND_SUSPECT` State & Unverified State Transitions (`RELEASE BLOCKER`):** [explanations.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/product/explanations.py#L204-L208) assigns `PRESENT_AND_SUSPECT` when `not is_faulty` and `p_fault >= 0.30`. However, `9/14` sensors have calibrated thresholds `< 0.30` (`PS1=0.20, PS3=0.20, PS5=0.15, EPS1=0.25, FS1=0.20, FS2=0.15, TS1=0.15, TS3=0.10, TS4=0.15`), making `PRESENT_AND_SUSPECT` mathematically unreachable for those 9 sensors. Additionally, `seven_evidence_states_verified` in [p34_model_validation_summary.json](file:///c:/Users/saket/Documents/VEYRA/reports/p34/p34_model_validation_summary.json#L79-L87) merely serializes `[s.value for s in SensorEvidenceState]` without executing transition tests.
5. **Misleading Terminology, Broken Leakage Diff & Stale-State UX Gaps (`RELEASE BLOCKER`):** Uncalibrated classifier+guard scores are labelled `"fault probability"` ([explanations.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/product/explanations.py#L212)); unlabeled in-sample/mixed alert frequency is labelled `"clean_uci_far"`; Step 2 mapping/policy edits in [workspace.py](file:///c:/Users/saket/Documents/VEYRA/dashboard/views/workspace.py) do not invalidate stale `veyra_analysis`; `progress_callback` in [registry.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/product/ingestion/registry.py#L156) is never wired in the UI; and [p34_model_validation_summary.json](file:///c:/Users/saket/Documents/VEYRA/reports/p34/p34_model_validation_summary.json#L33-L34) reports `"channel_scales_train_only_max_diff": 150.318` alongside `"leakage_checks_passed": true`.

---

## 2. Scientific Integrity (Audit Questions 1–10)

| # | Audit Question | Classification | Evidence & Source-Code Verification |
|---|---|---|---|
| 1 | Was the full 2,205-cycle inference run using the same pipeline called by the application? | **`VERIFIED`** | [run_p34_model_validation.py](file:///c:/Users/saket/Documents/VEYRA/scripts/run_p34_model_validation.py#L199-L260) calls `load_veyra_system()` -> `ingest_uploaded_files()` -> `ra_egcr.run(full_ing.feature_df, include_provenance=True)` -> `reasoner.reason()` -> `build_sensor_explanations()`, matching [state.py](file:///c:/Users/saket/Documents/VEYRA/dashboard/state.py#L229-L260). |
| 2 | Does full-dataset inference include cycles used during model fitting? | **`DEFECT`** | **Yes.** The 2,205 cycles consist of `1,500` train (`68.0%`) + `357` val (`16.2%`) + `348` test (`15.8%`). `84.2%` (`1,857/2,205`) were used during fitting/calibration. [P34_FINAL_REPORT.md](file:///c:/Users/saket/Documents/VEYRA/.agents/orchestration/phases/P34_FINAL_REPORT.md) headlines `clean_uci_far = 0.00042` over all 2,205 cycles without prominently warning that `84.2%` are in-sample. |
| 3 | Are held-out results genuinely independent (including P29 vs. P34 identical metrics)? | **`VERIFIED`** | `test_df` (`828` rows, `348` unique parent cycles, `8` groups) has `0` group/parent overlap with `train`/`val`. Independent re-execution of `RAEGCRPipeline(cv_splits=2, random_state=20261201)` reproduces `Precision=0.9366`, `Recall=0.8834`, `F1=0.9092` identically to [p29_benchmark_summary.json](file:///c:/Users/saket/Documents/VEYRA/experiments/results/p29/p29_benchmark_summary.json). Identical results reflect deterministic re-execution on the unchanged benchmark, not copied numbers. |
| 4 | Were normalization, feature transforms, and thresholds fitted exclusively on permitted training/val data? | **`PARTIALLY VERIFIED`** | `test_df` is never touched. `channel_scales_train.json` matches train-only raw waveforms (`max_diff = 0.0`). `SimpleImputer`, `CrossSensorConsistencyExtractor`, `MultiPathwayReconstructor`, and `scale_models_` fit on `train` only; detector thresholds and conformal quantiles calibrate on `val` only. **Two caveats:** (a) [pipeline.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/pipeline.py#L525-L526) reuses full-train `regime_estimator_` and `val`-calibrated `uncertainty_`/`gate_` inside the train OOF diagnoser loop; (b) [run_p34_model_validation.py](file:///c:/Users/saket/Documents/VEYRA/scripts/run_p34_model_validation.py#L88-L94) wrote a broken `150.318` diff by comparing raw-waveform scales against cycle-mean stds. |
| 5 | Are parent-cycle and group separation enforced throughout evaluation? | **`VERIFIED`** | `0` `group_id` overlap and `0` `parent_cycle_index` overlap across `train`/`val`/`test`. Note: `test_df` has `828` variant rows derived from `348` unique parent cycles (`8` groups); `test_df` rows are not 828 independent cycles. |
| 6 | Are reconstruction targets excluded from reconstruction inputs? | **`VERIFIED`** | `_other_channel_features(target_ch)` ([reconstruction.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/models/reconstruction.py#L18-L24)) and `cross_modal_feature_cols(target_ch)` ([ra_egcr/reconstruction.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/reconstruction.py#L15-L23)) strictly exclude `target_ch`, enforced in `MultiPathwayReconstructor.fit()` ([ra_egcr/reconstruction.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/reconstruction.py#L116-L130)). |
| 7 | Are conformal calibration samples independent of test samples? | **`VERIFIED`** | Calibrated strictly on `val_df` using frozen detector `selection_masks` and `deduplicate_by_parent=True` (`32–52` unique parent cycles per sensor, `0` overlap with `test_df`). |
| 8 | Are bootstrap confidence intervals calculated by cycle group? | **`PARTIALLY VERIFIED`** | `_compute_group_bootstrap_ci()` ([run_p34_model_validation.py](file:///c:/Users/saket/Documents/VEYRA/scripts/run_p34_model_validation.py#L140-L162)) resamples `group_id` blocks (`8` test groups), not individual sensors. However, its `ra_row_nmae` input was contaminated by `76` un-reconstructed FNs, invalidating the published CI `[-0.0274, 0.0233]`. |
| 9 | Are sensor reliability scores statistically calibrated, or internal scores? | **`DEFECT`** | [reliability.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/reliability.py#L36-L83) computes an internal heuristic score in `[0, 1]` (scaling `1 - p_fault`, `norm_width`, `donor_factor`, and `regime_entropy`), not a calibrated probability. Moreover, [explanations.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/product/explanations.py#L212) mislabels uncalibrated classifier+guard scores as `"fault probability"`. |
| 10 | Are synthetic fault labels and real dataset observations clearly distinguished? | **`PARTIALLY VERIFIED`** | Separated in `test_df`, `Demonstration lab`, and `Analysis results` equipment expander, but `clean_uci_far` conflates unlabeled raw UCI alerts with verified false alarms (`DEFECT`). |

---

## 3. Dataset Integrity

- **`VERIFIED` — Raw Archive & `profile.txt` Integrity:** `archive_sha256 = 24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2` and `profile_sha256 = 867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a` verified unchanged.
- **`VERIFIED` — Full 14-Channel Scan & Feature Parity:** `95,917,500` raw samples across `14` physical files (`2,205` cycles), `0` NaN/±Inf, `CE/CP/SE/profile` excluded, `1,238` `PS4` zero-variance cycles preserved, `max_diff_vs_processed_csv = 4.547e-13`, `edge_case_max_diff = 0.0`, `spot_checks_max_diff = 0.0`.
- **`VERIFIED` — Train-Only Channel Scales:** Independent recomputation via `compute_train_channel_scales(raw_chs, manifest, assignment_id="primary")` matches [channel_scales_train.json](file:///c:/Users/saket/Documents/VEYRA/data/synthetic/channel_scales_train.json) with `max_diff = 0.0`.
- **`DEFECT` — Misleading `P34_file_inventory.csv` Dimensions:** [P34_file_inventory.csv](file:///c:/Users/saket/Documents/VEYRA/reports/p34/P34_file_inventory.csv) reports `columns = 7` for raw UCI files (post-summarization feature count rather than raw sample counts `6000`/`600`/`60`) and `rows = 0, columns = 0` for excluded files `CE.txt`, `CP.txt`, `SE.txt`, `profile.txt`.

---

## 4. Inference Correctness

- **`VERIFIED` — Full 2,205-Cycle Execution:** `2,205/2,205` cycles executed via real application ingestion + `RAEGCRPipeline.run(..., include_provenance=True)` + `JointEquipmentSensorReasoner.reason()`, yielding `30,870` provenance records (`2,205 × 14`), `0` NaN/Inf in `detector_probs`, `reliability_scores`, or `fused_means`, and bit-identical repeatability on `ing.feature_df`.
- **`DEFECT` — Numerical Boundary Sensitivity (`13` vs. `15` Alerts):** Running the identical cached model on `ing.feature_df` (in-memory `float64`) yields **`13`** alerts (`13/30,870 = 0.000421`), whereas running on `data/processed/cycle_features_14ch.csv` (CSV-roundtripped `float64`, `4.547e-13` max diff) yields **`15`** alerts (`15/30,870 = 0.000486`), flipping 2 `train`-split cycles near a split/threshold boundary.
- **`DEFECT` — Incomplete Runtime/Memory Telemetry:** `process_working_set_mb` is `null` in [p34_runtime_memory.json](file:///c:/Users/saket/Documents/VEYRA/reports/p34/p34_runtime_memory.json#L12) (`psapi.GetProcessMemoryInfo` failed silently) and cold-start `fit()` duration was not measured in P34.

---

## 5. Metric Verification

Every metric reported in P34 was independently recomputed against raw predictions and ground-truth labels:

| Metric | Reported | Verified Numerator / Denominator | Dataset & Split | Independent Cycles / Groups | Data Type | Scope | Audit Status |
|---|---:|---|---|---|---|---|---|
| **Precision (`test_df`)** | `0.9366` | `576 / 615` (`0.936585`) | `missingness_aware_benchmark_154f.csv` (`test`) | `828` rows / `348` parent cycles / `8` groups | Synthetic | Model | **`VERIFIED`** |
| **Recall (`test_df`)** | `0.8834` | `576 / 652` (`0.883436`) | `missingness_aware_benchmark_154f.csv` (`test`) | `828` rows / `348` parent cycles / `8` groups | Synthetic | Model | **`VERIFIED`** |
| **Fault F1 (`test_df`)** | `0.9092` | `1,152 / 1,267` (`0.909234`) | `missingness_aware_benchmark_154f.csv` (`test`) | `828` rows / `348` parent cycles / `8` groups | Synthetic | Model | **`VERIFIED`** |
| **Non-faulty-channel FAR (`test_df`)** | `0.00356` | `39 / 10,940` (`0.003565`) | `test_df` all `828` rows (non-faulty channels) | `348` parent cycles / `8` groups | Mixed | Model | **`VERIFIED`** |
| **Pure-healthy-cycle alert rate (`test_df`)** | `0.00103` | `5 / 4,872` (`0.001026`) | `test_df` (`fault_type == "healthy"`) | `348` unique cycles / `8` groups | Real (unlabeled) | Model | **`PARTIALLY VERIFIED`** |
| **Raw 2,205-cycle alert rate (`clean_uci_far`)** | `0.00042` | `13 / 30,870` (`train: 8/21,000`, `val: 0/4,998`, `test: 5/4,872`) | Raw 14-ch UCI (`ing.feature_df`) | `2,205` cycles (`84.2%` train/val) | Real (unlabeled) | Pipeline | **`DEFECT`** *(mislabeled FAR; mostly in-sample)* |
| **Overall Conformal Coverage (Macro vs. Micro)** | `0.9158` | Macro mean of 14 sensors = `0.915828`; Pooled micro = `565 / 615 = 0.918699` | `test_df` detected faulty channels (`615` = `576 TP + 39 FP`) | `348` parent cycles / `8` groups | Synthetic + FP | Model | **`PARTIALLY VERIFIED`** *(conceals 5 undercovered sensors)* |
| **Fault-family Recall** | `0.5575`–`1.0000` | `missing_interval 111/111`, `missing_random 104/105`, `noise 108/110`, `drift 99/110`, `bias 93/107`, `frozen 61/109`, `spikes 283/348`, `intermittent 259/348`, `clipping 194/348` | `test_df` + `synthetic_extra` | `348` parent cycles / `8` groups | Synthetic | Model | **`VERIFIED`** |
| **Faulty-Ch Norm MAE (`RA-EGCR` vs. Ridge / Median)** | `0.0603` vs. `0.0679` / `0.6420` | Contaminated (`n = 480` cycles, includes `76` un-reconstructed FNs). Fair TP-only (`n = 576`): `RA=0.0246` vs. `Ridge=0.0820` / `Median=0.6238`. Oracle-masked (`n = 652`): `RA=0.0287` vs. `Ridge=0.0824` / `Median=0.6400` | `test_df` | `348` parent cycles / `8` groups | Synthetic | Model | **`RELEASE BLOCKER`** |
| **Sensor Eligibility (`16,384` masks)** | `6,419 / 16,384` | `sum C(14, 8..14) = 6,476` minus `57` 2-modality subsets (`46 + 10 + 1`) = `6,419` | Combinatorial (`2^14`) | N/A | Analytical | Eligibility | **`VERIFIED`** |

---

## 6. Leakage and Split Integrity

- **`VERIFIED` — Primary Split & Benchmark Isolation:** `uci_hydraulic_split_manifest.csv` (`primary`) and `missingness_aware_benchmark_154f.csv` enforce `0` `group_id` and `0` `parent_cycle_index` overlaps across `train`/`val`/`test`, with `81` train cycles flagged `purged_from_training` and `81` holdout cycles flagged `edge`.
- **`PARTIALLY VERIFIED` — `fit()` Internal Coupling:** [pipeline.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/pipeline.py#L525-L526) reuses full-train `regime_estimator_` and `val`-calibrated `uncertainty_`/`gate_` inside the train OOF diagnoser loop (`test_df` remains untouched).
- **`DEFECT` — Broken Scale Leakage Metric:** [run_p34_model_validation.py](file:///c:/Users/saket/Documents/VEYRA/scripts/run_p34_model_validation.py#L88-L94) compares raw-waveform `channel_scales_train.json` against cycle-mean stds, writing `"channel_scales_train_only_max_diff": 150.318` while setting `"leakage_checks_passed": true`.

---

## 7. Reconstruction Validity

- **`VERIFIED` — Target Exclusion & Non-Fabrication on `REJECT`:** Target channels are excluded from reconstruction inputs; `EvidenceGate` sets `gated_reconstructed_means` to `NaN` on `REJECT` while recording `rejected_train_median_fallback` in provenance.
- **`RELEASE BLOCKER` — Contaminated Evaluation in P34 Validation Script:** [run_p34_model_validation.py](file:///c:/Users/saket/Documents/VEYRA/scripts/run_p34_model_validation.py#L292-L325) compares `res_test.reconstructed_means` (which equals the corrupted observed input on all `76` undetected FN channel-cycles) against `ridge_base` and `median_base` evaluated on `test_masked`. This invalidates the reported `RA-EGCR` MAE, RMSE, Norm MAE, Bias, Correlation, and Bootstrap CI in `p34_per_sensor_metrics.csv`, `p34_baseline_comparison.csv`, `P34_MODEL_VALIDATION.md`, `P34_FINAL_REPORT.md`, and the live `Model validation` UI page.

---

## 8. Uncertainty Calibration

- **`VERIFIED` — Split-Conformal Mechanics:** `RegimeAwareConformalEstimator` calibrates exclusively on `val_df` with `deduplicate_by_parent=True` (`32–52` samples/sensor) and flags `6` sparse `(regime, sensor)` cells.
- **`DEFECT` — Material Per-Sensor Undercoverage & FP Distortion:** Five sensors fall below the `0.90` target on `test_df`: `VS1` (`24/36 = 0.6667`, distorted by `8` FPs where `0/8` were covered vs. TP-only `24/28 = 0.8571`), `EPS1` (`37/44 = 0.8409`), `TS2` (`36/42 = 0.8571`), `FS2` (`53/61 = 0.8689`), and `PS2` (`30/34 = 0.8824`).
- **`DEFECT` — Hardcoded Undercovered Sensor Lists:** [explanations.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/product/explanations.py#L552) hardcodes `("EPS1", "FS2", "PS2", "VS1", "TS2")` and [analysis_results.py](file:///c:/Users/saket/Documents/VEYRA/dashboard/views/analysis_results.py#L213) hardcodes static coverage percentages in UI text instead of reading `reports/p34/p34_model_validation_summary.json`.

---

## 9. Sensor Eligibility

- **`VERIFIED` — Eligibility Rules & Non-Fabrication:** [eligibility.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/product/eligibility.py) enforces `>= 8` valid physical sensors AND `>= 3` modalities (`6,419 / 16,384` eligible), distinguishes `MISSING_FROM_UPLOAD` from `PRESENT_BUT_INVALID`, and never fabricates reliability for missing channels.
- **`RELEASE BLOCKER` — `PRESENT_AND_SUSPECT` Unreachable for 9/14 Sensors:** [explanations.py](file:///c:/Users/saket/Documents/VEYRA/src/veyra/product/explanations.py#L204-L208) triggers `PRESENT_AND_SUSPECT` only when `not is_faulty` (`p_fault < threshold`) AND `p_fault >= 0.30`. Calibrated thresholds are `< 0.30` for `PS1 (0.20)`, `PS3 (0.20)`, `PS5 (0.15)`, `EPS1 (0.25)`, `FS1 (0.20)`, `FS2 (0.15)`, `TS1 (0.15)`, `TS3 (0.10)`, and `TS4 (0.15)`. Furthermore, `seven_evidence_states_verified` in `p34_model_validation_summary.json` did not test transitions.

---

## 10. Browser Verification

- **`RELEASE BLOCKER` — False `PASS` & Incomplete/Stale Evidence:**
  - [browser_verification_report.json](file:///c:/Users/saket/Documents/VEYRA/reports/p34/browser_verification_report.json) reports `"status": "PASS"` even though `"ps5_upload_verified": false`.
  - `02_upload_mapping_ps5.png` is a stale dark-theme capture (`19:22:34`) not updated by the final light-theme run (`19:25:07–19:26:24`).
  - `03_dataset_scan_inventory.png` and `04_dataset_quality_report.png` (both `45,172` bytes) show an empty Dataset Inspection page (`"No dataset staged yet"`).
  - `05_analysis_overview.png`, `06_analysis_sensor_health.png`, and `07_analysis_reconstruction_uncertainty.png` are unscrolled duplicates (`window.scrollTo` failed to scroll Streamlit's inner container).
  - Never verified in browser: CSV column mapping, duplicate mapping rejection, invalid/binary `.32` uploads, export download buttons, multi-cycle UCI scan, or Demo Lab modes 2 & 3.
- **`PARTIALLY VERIFIED` — Live Runtime Smoke:** Real Streamlit server (`127.0.0.1:8501`) rendered all 6 pages with `0` console errors and `0` uncaught JS exceptions across 5 viewports (`horizontal_overflow: false`).

---

## 11. UI/UX Assessment

- **Visual System & IA (`PARTIALLY VERIFIED`):** Light palette (`#F4F6F9`/`#FFFFFF`/`#172033`/`#2859C5`), typography, and 6-page sidebar structure are clean and calm, but visual inspection of actual screenshots revealed major usability defects:
- **Severe KPI & Button Truncation (`RELEASE BLOCKER`):** At `1366x768`, `Supp...`, `Acce...`, `Suffic...` (`05_analysis_overview.png`), `2205 / 2...` (`08_model_validation.png`), and `Load Full 14-Ch Raw UC...` (`01_workspace_empty.png`) are truncated; at `768x1024` (`14_responsive_768x1024.png`), all 10 KPI cards collapse to `Cycl... 1...`, `Data... P..`, `Unc... A..`, `Evid... S..`.
- **Layout & Chart Defects (`DEFECT`):** Hero card top border is clipped under Streamlit's header (`01_workspace_empty.png`); Demonstration Lab Step 1 chart legend overlaps the plot title (`09_demonstration_lab.png`) and draws `Inferred Reconstruction` directly over healthy baseline observations.
- **User-Journey Logic Defects (`DEFECT`):**
  1. `progress_callback` in `registry.py` is never wired into [workspace.py](file:///c:/Users/saket/Documents/VEYRA/dashboard/views/workspace.py) (no live scan stage indicators).
  2. Editing Step 2 mapping/timestamp/Hz/missing-policy in `workspace.py` does not clear stale `veyra_analysis` in `session_state`.
  3. `ar_jump_flagged` in [analysis_results.py](file:///c:/Users/saket/Documents/VEYRA/dashboard/views/analysis_results.py#L130) overrides `sel_cycle` without updating the `ar_cycle_idx` slider.

---

## 12. Repository Integrity

- **`VERIFIED` — Clean Git Diff & Backup Checkpoint:** `git diff --check` exited `0`; `data/raw/` is untouched; no project secrets exist; `.cache/p34_pre_rebuild_backup.zip` (`308,353` bytes, `137` files, `testzip() == None`) is cleanly listable and recoverable without overwriting the working tree.
- **`DEFECT` — Environment & Cache Governance:** `.venv` (Python 3.13.14) is blocked on Windows by Application Control (`pandas._libs.tslibs`), creating ambiguity vs. system Python `3.14.7`; `.cache/veyra_dashboard_system.joblib` relies on manual `CACHE_CODE_VERSION` bumps; `src/`, `dashboard/`, `tests/`, `scripts/`, `reports/`, `.streamlit/` remain untracked; `02_upload_mapping_ps5.png` is stale.

---

## 13. Critical Defects

1. **`DEFECT` — In-Sample `clean_uci_far` Framing (`run_p34_model_validation.py`, `P34_FINAL_REPORT.md`):** Headlines `0.00042` alert rate over 2,205 cycles (`84.2%` train/val) as a false-alarm rate without ground-truth sensor-fault labels.
2. **`DEFECT` — Uncalibrated Score Mislabeled `"fault probability"` (`explanations.py:212`).**
3. **`DEFECT` — Broken Scale Leakage Diff (`run_p34_model_validation.py:88-94`):** Reports `150.318` by comparing raw-waveform scales against cycle-mean stds.
4. **`DEFECT` — `process_working_set_mb: null` (`p34_runtime_memory.json:12`) & missing cold `fit()` timing.**
5. **`DEFECT` — Numerical Boundary Flip (`13` vs. `15` alerts) between in-memory `ing.feature_df` and CSV-roundtripped `cycle_features_14ch.csv`.**
6. **`DEFECT` — `P34_file_inventory.csv` reports `columns=7` for raw UCI files.**
7. **`DEFECT` — Hardcoded undercovered sensor list (`explanations.py:552`) and static coverage text (`analysis_results.py:213`).**
8. **`DEFECT` — Stale `veyra_analysis` on Step 2 config edits, unwired `progress_callback`, `ar_jump_flagged` slider desync, clipped hero top, and overlapping Demo Lab chart legend.**
9. **`DEFECT` — Broken `.venv` (Python 3.13.14) vs. system Python 3.14.7 and stale `02_upload_mapping_ps5.png`.**

---

## 14. Release Blockers

1. **False Browser `PASS` & Unverified Upload/Scan/Chart States** (`ps5_upload_verified: false`, empty `03`/`04` Dataset Inspection screenshots, unscrolled `05`/`06`/`07` Analysis screenshots, stale `02` screenshot, untested mapping/error/export flows).
2. **Severe KPI & Button Truncation Across Laptop (`1366x768`) and Tablet (`768x1024`)** (`Supp...`, `Acce...`, `Suffic...`, `2205 / 2...`, `Load Full 14-Ch Raw UC...`, and all 10 tablet KPIs collapsed to 1–2 chars).
3. **Contaminated Reconstruction & Baseline Comparison (`0.0603` vs. `0.0679` Ridge)** caused by including `76` un-reconstructed FNs in `RA-EGCR` error/bootstrap calculations (`run_p34_model_validation.py:292-325`).
4. **Unreachable `PRESENT_AND_SUSPECT` Evidence State for 9/14 Sensors** (`explanations.py:206` vs. calibrated thresholds `< 0.30`) and missing state-transition verification.
5. **Misleading Terminology & Stale-State UX Gaps** (`"fault probability"` on uncalibrated scores, `"clean_uci_far"` on unlabeled in-sample cycles, broken `150.318` leakage metric, and stale `veyra_analysis` after Step 2 edits).

---

## 15. Recommended Next Steps (P34.2 Remediation)

1. Fix `run_p34_model_validation.py`: compute reconstruction & baseline bootstrap comparisons strictly on fair common masks (both TP-only and oracle-masked), fix `channel_scales_train_only_max_diff` to compare against `compute_train_channel_scales()`, separate unlabeled `2,205`-cycle alert counts from `test`-only alert rate, and add real 7-state transition verification.
2. Fix `explanations.py`: define `PRESENT_AND_SUSPECT` relative to each sensor's calibrated threshold (e.g., `0.5 * threshold <= p_fault < threshold`), replace `"fault probability"` with `"detector score"`, and read undercovered sensors dynamically from `reports/p34/`.
3. Fix UI/UX & Responsiveness: replace 5-column KPI rows with responsive grids / compact labels so zero values truncate at `1366x768` and `768x1024`, add top padding for the hero card, fix Demo Lab legend overlap, wire `progress_callback`, and clear `veyra_analysis` when Step 2 configuration changes.
4. Re-run true end-to-end headless Chrome CDP browser verification: scroll Streamlit's actual `[data-testid="stAppViewContainer"]` container, verify `ps5_upload_verified === true`, verify Dataset Inspection after real upload, test CSV mapping + duplicate rejection + export downloads, and inspect every refreshed screenshot before re-evaluating release readiness.
