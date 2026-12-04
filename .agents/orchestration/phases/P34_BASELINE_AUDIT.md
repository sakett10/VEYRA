# VEYRA P34: Forensic Baseline & Code Understanding Audit

**Phase:** `P34` (Phase 1 Baseline Audit)  
**Date:** 2026-12-03  
**Git HEAD:** `a723b28d3f7ac1fdd8fd2a24b22c157780ab39e3` (`chore: establish reproducible dataset storage structure`)  
**Recoverable Checkpoint:** `.cache/p34_pre_rebuild_backup.zip` (`137` files, `308,353` bytes, excluding `data/raw/`, `.venv/`, `.cache/`)

---

## 1. Environment, Versions, Hardware & Raw Dataset Integrity

| Item | Verified Baseline Value |
|---|---|
| **OS** | Windows 11 (AMD64) |
| **Active Python** | `C:\Python314\python.exe` — Python `3.14.7` (Note: `.venv\Scripts\python.exe` is Python `3.13.14` and its `pandas._libs.tslibs` DLL is blocked by Windows Application Control) |
| **Core Packages** | `numpy 2.5.3`, `pandas 2.3.3`, `scipy 1.18.1`, `scikit-learn 1.9.1`, `streamlit 1.67.0`, `plotly 7.2.0`, `pyarrow 26.0.1`, `pytest 9.1.1`, `ruff` installed |
| **Optional Packages** | `openpyxl`, `xlrd`, `h5py`, `matplotlib`, `playwright`, `selenium`, `psutil` — **NOT INSTALLED** |
| **Browser / JS Runtime** | Node.js `v24.19.0` (with native `WebSocket` & `fetch`), Chrome (`C:\Program Files\Google\Chrome\Application\chrome.exe`), Edge (`C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe`) |
| **Hardware** | Intel Core i7-14650HX (16 cores / 24 logical processors), NVIDIA GeForce RTX 5060 Laptop GPU (all scikit-learn models run on CPU) |
| **Raw Dataset Integrity** | `data/raw/uci_hydraulic_447/archive/condition+monitoring+of+hydraulic+systems.zip` SHA-256 `24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2`; `profile.txt` SHA-256 `867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a` |
| **Working Tree State** | Modified: `DECISIONS.md`, `EXPERIMENT_LOG.md`, `PROJECT_STATE.md`, `README.md`, `TASK_QUEUE.md`; Untracked: `.agents/orchestration/`, `.cache/`, `dashboard/`, `data/experimental/`, `docs/data/`, `experiments/`, `reports/`, `scripts/`, `src/`, `tests/` |

### Baseline Model Configuration (`dashboard/app.py::load_veyra_system`)
- `RAEGCRPipeline`: `random_state=20261201`, `alpha=0.10`, `min_healthy_sensors=8`, `accept_width_ratio=0.45`, `reject_width_ratio=0.65`, `pathway_agree_thresh=2.0`, `diag_abstain_prob=0.60`, `diag_min_reliability=0.70`, `use_consistency_detector=True`, `cv_splits=2` (in `dashboard/app.py` and `scripts/run_p29_benchmark.py`, vs class default `cv_splits=4`), `sensor_specific_width_gate=True`, `std_plausibility_margin_sigma=1.0`.
- `JointEquipmentSensorReasoner`: `min_healthy_sensors=8`, `min_healthy_modalities=3`, `min_mean_reliability=0.70`, `degradation_conf_thresh=0.55`.

### Baseline Regression Suite (Pre-Edit)
- Command: `python -m pytest -q tests/test_p32_recovery_and_evidence.py tests/test_p33_e2e_and_adversarial.py tests/test_universal_ingestion.py tests/test_p29_product.py tests/test_t008_ingestion_and_splits.py`
- Result: **`41 passed, 1 warning in 150.55s`** (exit code `0`).

---

## 2. End-to-End Dependency Map

`Uploaded files -> Format detection -> Parsing -> Sensor mapping -> Validation -> Dataset profiling -> Eligibility assessment -> Model inference -> Fault assessment -> Reconstruction -> Uncertainty -> Explanations -> Results -> Export`

| Component | Input | Output | Main responsibility | Validation method | Known limitations |
|---|---|---|---|---|---|
| **Format detection** (`src/veyra/product/ingestion/format_detection.py`) | `filename`, `raw_bytes` | `FormatDetectionResult` (`format_name`, `is_binary`, `encoding`) | Magic-byte inspection + encoding detection + `.32` text/binary split | `tests/test_universal_ingestion.py` | Only inspects first 64B magic / 64KB text sample |
| **Archive extraction** (`archive_adapter.py`) | `.zip`/`.tar`/`.tar.gz`/`.gz` bytes | `list[(filename, bytes)]` | Safe in-memory extraction with path-traversal, file-count (`100`), size (`100 MB`), and expansion-ratio (`50x`) guards | `test_universal_ingestion.py` | Rejects nested archives > limits |
| **Parsing** (`uci_adapter.py`, `csv_adapter.py`, `text_adapter.py`, `json_adapter.py`, `parquet_adapter.py`, `numpy_adapter.py`, `matlab_adapter.py`, `binary_adapter.py`, `excel_adapter.py`, `hdf5_adapter.py`) | `(filename, raw_bytes)`, `BinaryFormatSpec` | `RawDatasetPayload` (`dataframe`, `detected_format`, `excluded_virtual_channels`) | Parse text, semi-structured, columnar, scientific arrays, explicit binary `.32`, or raw UCI `<CH>.txt` | `test_universal_ingestion.py`, `test_p32_recovery_and_evidence.py` | `XLSX`/`XLS`/`HDF5` require uninstalled optional packages; `uci_adapter.py` previously stripped NaNs before `np.diff` and discarded raw sample stats (**Defect A**) |
| **Sensor mapping** (`sensor_mapping.py`) | DataFrame columns, `user_mapping`, `timestamp_col` | `col_to_sensor`, `missing_sensors`, `unmapped_columns`, `excluded_virtual` | Canonical + alias matching; excludes `CE`, `CP`, `SE`, `profile` | `test_universal_ingestion.py` | `auto_detect_sensor_mapping` silently dropped duplicate `user_mapping` target assignments (**Defect C**) |
| **Validation** (`schema_detection.py`, `validation.py`, `registry.py`) | Mapped DataFrame, timestamps, `expected_hz`, `missing_policy` | `UniversalIngestionResult` | Timestamp/Hz validation, non-finite counting on uploaded channels, missing-data policy | `test_p32_recovery_and_evidence.py`, `test_universal_ingestion.py` | Previously no modality-count check in `coverage_status` (**Defect B**) |
| **Dataset profiling** *(Missing at baseline)* | Raw channel matrices / tabular columns | *(Not implemented at baseline)* | Full raw-sample scan, quantiles, zeros, NaNs/`±Inf`, constant cycles, waveforms | N/A at baseline | Baseline only stored `raw_preview_df = combined_df.head(100)` |
| **Eligibility assessment** (`registry.py`, `app.py`, `joint_reasoning.py`) | `present_sensors`, `invalid_sensors` | `coverage_status` (`COMPLETE` / `PARTIAL` / `INSUFFICIENT_COVERAGE`) | Gate cross-modal inference when evidence is insufficient | `test_p33_e2e_and_adversarial.py` | UI/registry checked `>= 8` sensors but omitted `>= 3` modalities (**Defect B**) |
| **Model inference** (`src/veyra/ra_egcr/pipeline.py::RAEGCRPipeline`) | `feature_df` `(n_cycles, 98)` | `RAEGCRResult` | Consistency residuals -> detector + std guard -> masking -> regime -> dual reconstruction -> conformal -> gate -> reliability -> diagnosis | `test_p22_ra_egcr.py`, `test_p23_8_remediation.py`, `test_p33_e2e_and_adversarial.py` | `fit()` OOF diagnoser loop reuses `regime_estimator_` and `uncertainty_`/`gate_` (**Defect H**); UI only displayed `row_pos=0` (**Defect D**) |
| **Fault assessment** (`consistency_detector.py`, `pipeline.py`, `joint_reasoning.py`) | `det_df` (182 features), `RAEGCRResult` | `detector_probs`, `detector_masks`, `jr_df` | Per-sensor fault probabilities/masks + physical variance guard + joint equipment/sensor state | `test_p25_intelligence.py`, `test_p29_phase1.py` | `JointEquipmentSensorReasoner` averages `rel_arr` across all 14 columns if `MISSING_FROM_UPLOAD` is `0.0` |
| **Reconstruction** (`ra_egcr/reconstruction.py`, `gating.py`) | `masked_inputs`, `regime_info` | `reconstructed_means`, `cross_modal_means`, `gated_reconstructed_means`, `gate_decisions` | Primary + strict cross-modal HGBR pathways + 5-check `EvidenceGate` (`ACCEPT`/`DEGRADED`/`REJECT`) | `test_p22_ra_egcr.py`, `test_p23_8_remediation.py` | `REJECT` falls back to `train_medians_` in `fused_means` while `gated_reconstructed_means` stays `NaN` |
| **Uncertainty** (`ra_egcr/conformal.py`) | `masked_inputs`, `regime_info` | `uncertainty_intervals` (`lower`, `upper`, `width`, `q_eff`, `sparse_fallback`) | Regime-aware heteroscedastic split-conformal intervals (`alpha=0.10`) | `test_p23_8_remediation.py` | Per-sensor undercoverage on `EPS1`, `FS2`, `PS2`, `VS1`, `TS2` on `test_df` |
| **Explanations** (`src/veyra/product/explanations.py`) | `feature_df`, `RAEGCRResult`, `uploaded_sensors`, `invalid_sensors` | `list[SensorExplanationRecord]` | 7-state `SensorEvidenceState` records & insufficient-coverage summary | `test_p32_recovery_and_evidence.py`, `test_p33_e2e_and_adversarial.py` | `build_sensor_explanations` builds for one `row_pos` at a time |
| **Results & Visualization** (`dashboard/app.py`, `dashboard/charts.py`) | `veyra_analysis` in `session_state` | Streamlit pages + Plotly figures | Render Workspace, Analysis, Demonstration | `test_t021_dashboard_smoke.py` | Single-cycle lock-in (**Defect D**), double uncached ingestion & stale state (**Defect E**), `y=0` plotted for rejected/missing (**Defect F**) |
| **Export** (`explanations.py`, `dashboard/app.py`) | `exps: list[SensorExplanationRecord]` | JSON & CSV download strings | Export per-sensor evidence records | `test_final_csv_e2e.py`, `test_p33_e2e_and_adversarial.py` | Only exported single cycle (`row_pos=0`) |

---

## 3. Real User Interface vs. Benchmark-Only Functions

| Function / Class | Called by Real UI (`dashboard/app.py`)? | Called by Benchmark Scripts Only? |
|---|---|---|
| `ingest_uploaded_files`, `ingest_manual_input` | **Yes** (Workspace upload / manual input) | No (benchmarks read prebuilt CSVs) |
| `RAEGCRPipeline.fit`, `RAEGCRPipeline.run` | **Yes** (`load_veyra_system`, `_run_analysis_into_state`) | **Yes** (`run_p22_evaluation.py`, `run_p23_8_evaluation.py`, `run_p29_benchmark.py`) |
| `RAEGCRPipeline.run_sequence` | **Yes** (Demonstration Guided Demo & Recovery Lifecycle only) | **Yes** (`run_p21_5_recovery_validation.py`) |
| `JointEquipmentSensorReasoner.reason` | **Yes** (`_run_analysis_into_state`) | **Yes** (`run_p25_evaluation.py`) |
| `AdaptiveReconstructionSystem`, `ActiveEvidenceAcquisitionEngine`, `build_forensic_decision_traces` | **Yes** (Demonstration Fault Scenarios & Forensic Audit) | **Yes** (`run_p25_evaluation.py`, `run_p26_evaluation.py`) |
| `build_sensor_explanations`, `build_insufficient_coverage_assessment`, `explanations_to_csv/json` | **Yes** (`_run_analysis_into_state`, Analysis export) | No |
| `evaluate_external_multisignal_domain` | **Yes** (Demonstration Benchmark button) | **Yes** (`run_p29_benchmark.py`) |
| `load_physical_channels`, `compute_cycle_features` (`src/veyra/data/ingestion.py`) | No | **Yes** (`build_data_foundation.py`) |
| `CrossSensorRidgeReconstructor`, `MedianImputer` (`src/veyra/models/reconstruction.py`) | No | **Yes** (`run_veyra_benchmark.py`) |

---

## 4. Baseline Defects Confirmed for P34 Remediation

1. **Defect A — Raw UCI Non-Finite Stripping & Missing Channel Profiling:** `uci_adapter.py::summarize_uci_matrix_to_features` strips non-finite values before `np.diff` and `half_delta` (diverging from `veyra.data.ingestion.compute_cycle_features_for_channel`) and discards raw sample-level statistics.
2. **Defect B — Missing Modality Check in Coverage Eligibility:** `registry.py` and `dashboard/app.py` only check `>= 8` physical sensors without enforcing `>= 3` physical modalities (`PS1–PS6 + TS1–TS2` = 8 sensors, 2 modalities is wrongly marked `PARTIAL`).
3. **Defect C — Silent Duplicate User Sensor Mapping:** `sensor_mapping.py::auto_detect_sensor_mapping` silently drops duplicate target assignments in `user_mapping`.
4. **Defect D — Single-Cycle UI Lock-In:** `dashboard/app.py` only inspects `row_pos=0` when multi-cycle datasets (e.g. 2,205 cycles) are uploaded.
5. **Defect E — Double Uncached Ingestion, Stale State & Expensive Inactive Reruns:** `dashboard/app.py` calls `ingest_uploaded_files` twice per rerun, retains stale `veyra_analysis` on new uploads, runs 200-row test inference inside an Analysis expander on every rerun, and executes all 4 `st.tabs` bodies in Demonstration.
6. **Defect F — Dishonest Chart Plotting:** `dashboard/charts.py::plot_uncertainty_intervals_by_sensor` plots `REJECTED`/`MISSING` sensors at `y = 0.0` and mixes disparate physical units on one linear axis.
7. **Defect G — Incomplete Disk Cache Key:** `load_veyra_system()` cache key checks only data file sizes/mtimes, not code/config version.
8. **Defect H — Train-OOF Diagnoser Coupling (`RAEGCRPipeline.fit`):** Lines 525–526 reuse `self.regime_estimator_` and `self.uncertainty_`/`self.gate_` inside the train OOF diagnoser loop (zero test leakage, documented honestly).
