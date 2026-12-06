# VEYRA Full-System Audit Report

**Audit Date:** 2026-12-04  
**Repository:** `C:\Users\saket\Documents\VEYRA` (branch `main`, HEAD `a723b28d3f7ac1fdd8fd2a24b22c157780ab39e3`)  
**Runtime Audited:** `C:\Python314\python.exe` (Python `3.14.7`, `pytest 9.1.1`)  
**Scope:** Independent full-system audit of data ingestion, sensor fault detection, reconstruction & uncertainty calibration, sensor recovery lifecycle, application state & UX, and scientific reporting ahead of the SpectoV National Hackathon 2026 submission deadline (2026-12-06).

---

## 1. Baseline & Integrity Verification

Before modifying any code, the existing repository state, raw dataset files, historical reports, and recovery backups were verified:

- **Raw UCI Hydraulic Dataset (`data/raw/uci_hydraulic_447/`):** Unmodified. Archive `condition+monitoring+of+hydraulic+systems.zip` (`76,601,704` bytes, SHA-256 `24128AAD2EE45EEA7E6B63EBBD9992CDF25D0483A2CEBEFBFC13BC69079AF1F2`) and `extracted/profile.txt` (`31,196` bytes, SHA-256 `867987CA884B2F0FD607AD3918329EBA887D095AF2BEFA21122CEA518EAA584A`) plus all 17 sensor files and 2 documentation files verified intact.
- **Historical P34 Reports (`reports/p34/`):** `28/28` files preserved untouched.
- **Recovery Backups (`.cache/`):** Both `p34_pre_rebuild_backup.zip` (`308,353` bytes) and `p34_2_pre_remediation_backup.zip` (`2,223,743` bytes) preserved intact.
- **Entry Points & Pipeline:**
  - Dashboard entry point: `dashboard/app.py` (6-page Streamlit application: `Workspace`, `Dataset inspection`, `Analysis results`, `Model validation`, `Demonstration lab`, `Documentation`).
  - Core inference pipeline: `src/veyra/ra_egcr/pipeline.py` (`RAEGCRPipeline`), `src/veyra/product/ingestion/` (17-module multi-format ingestion package), `src/veyra/product/explanations.py` (7-state evidence model & export builder), `src/veyra/product/analysis_runner.py` (progress-aware runner), `src/veyra/ra_egcr/recovery.py` (dwell-time quarantine & recovery monitor).
  - Model artifact: no standalone frozen joblib exists in the repository. The pipeline is reconstructed from the frozen raw UCI data by `dashboard.state.load_veyra_system()` and cached at `.cache/veyra_dashboard_system.joblib` (frozen configuration; not retrained or altered during this audit). *(Corrected 2026-12-05: an earlier revision cited `data/experimental/ra_egcr_p29/ra_egcr_pipeline_v1.joblib`, which does not exist.)*

---

## 2. Six-Area Independent Audit

### Area A — Data Ingestion (`src/veyra/product/ingestion/`)

| Check | Result | Evidence |
|---|---|---|
| Multi-format adapters (`CSV`, `TSV`, `TXT`, `JSON`, `Excel`, `Parquet`, `NumPy`, `MATLAB`, `HDF5`, `Binary`, `UCI`, `Archive`) | **PASS** | `tests/test_universal_ingestion.py` (20 cases), `tests/test_p33_e2e_and_adversarial.py`, `tests/test_p34_audit_and_validation.py`. |
| Channel identification & user mapping (duplicate rejection) | **PASS** | `sensor_mapping.py` enforces unique canonical 14-sensor mapping; duplicate assignments rejected in both unit tests and live Chrome CDP (`duplicate_mapping_rejected: true`). |
| Missing, malformed, non-finite values & invalid binary/empty inputs | **PASS** | Empty CSV, missing-columns CSV, binary float32 without schema, and non-numeric strings all produce `INVALID` status with Run Analysis disabled in live Chrome CDP (`4/4` failure cases verified). |
| Sampling-rate handling & UCI cycle summarization | **PASS** | 14 physical UCI channels (`7 × 100 Hz`, `2 × 10 Hz`, `5 × 1 Hz` = `43,500` raw samples/cycle; virtual sensors `CE`, `CP`, `SE` excluded per `D012`). Single-pass quantile summarization (`uci_adapter.py`) preserves exact numerical parity (`max_diff_vs_processed_csv = 4.547e-13`, `PS1.txt` checksum `1150102.11405515`). |
| Partial sensor coverage & modality eligibility | **PASS** | Enforced via `eligibility.py`: `>= 8` physical sensors AND `>= 3` modalities (`6,419` eligible / `9,965` ineligible masks out of `16,384`). Single-file `PS5.txt` upload (`1/14` sensors, `2,205` cycles, `13,230,000` samples) reports `INSUFFICIENT_COVERAGE` without inflating non-finite counts or emitting false faults. |
| Legitimate zero values (`PS4`) | **PASS** | `1,238 / 2,205` cycles where `PS4` is natively zero (`std == 0.0`) are preserved as valid observed measurements and exempt from flatline false positives. |

**Finding:** No new defects found in core ingestion.

---

### Area B — Sensor Fault Detection (`src/veyra/ra_egcr/detector.py`, `pipeline.py`, `dashboard/views/demonstration_lab.py`)

| Check | Result | Evidence |
|---|---|---|
| Held-out test evaluation (frozen `RA-EGCR`) | **PASS** | Held-out `test_df` (`652` faulty sensor-cycle instances): `Precision = 0.9366`, `Recall = 0.8834`, `F1 = 0.9092`; clean UCI uncorrupted flag rate = `0.00042` (`13 / 30,870` sensor-cycles). |
| 7-state evidence model & threshold-relative `PRESENT_AND_SUSPECT` | **PASS** | `detector_thresholds` exposed on `RAEGCRResult`; `PRESENT_AND_SUSPECT` uses `[0.50 * tau_c, tau_c)` across all 14 sensors; all 7 states empirically reachable (`reports/p34_2/evidence_state_audit.md`). |
| Multi-sensor simultaneous faults & zero false positives on healthy peers | **PASS** | Scenario 10 (`PS1` missing + `TS2` +bias + `FS1` noise on cycle `384`): `3/3` detected (`scores 0.9999, 0.9557, 0.9986`), `0/11` false positives on healthy peer sensors. |
| **Demonstration Lab Mode 2 Fault Injection** | **DEFECT FOUND (`DEF-001`) -> REMEDIATED** | Pre-fix Mode 2 applied physically inconsistent feature-only mutations (`mean > max`, untouched `diff1_std`/`min`/`half_delta`), causing `Clipping` to detect only `3/14` sensors and `Drift` only `9/14` (`PS1` scored `0.000` on both). Remediated by perturbing actual raw UCI waveforms and re-summarizing via `summarize_uci_matrix_to_features()` + `extract_missingness_features()`, raising detection to `Clipping 13/14`, `Drift 13/14`, `Noise 14/14` with zero model changes. |
| Per-sensor bias sensitivity at `±2.5σ` (honest model limitation) | **LIMITATION RECORDED** | Even with physically accurate waveform injection on cycle `384`, the frozen detector misses `positive_bias` on `PS5` (`0.007/0.15`), `PS6` (`0.002/0.50`), `VS1` (`0.403/0.50`); `negative_bias` on `TS1–TS4` (`10/14`); and `drift` on `VS1` (`0.181/0.50`). Documented transparently in `DEMONSTRATION_MATRIX.md` and `FINAL_RELEASE_VERDICT.md`. |

---

### Area C — Reconstruction, Provenance & Conformal Uncertainty (`src/veyra/ra_egcr/pipeline.py`, `evaluation.py`, `dashboard/views/demonstration_lab.py`)

| Check | Result | Evidence |
|---|---|---|
| Separated detection vs. reconstruction evaluation | **PASS** | Verified in `reports/p34_2/metric_audit.json`: `Detected TP (n=576)` normalized MAE `0.0246` (`RA-EGCR`) vs `0.0820` (`CrossSensorRidge`), 95% parent-cycle cluster bootstrap CI `[-0.0718, -0.0434]`; `Oracle-Masked (n=652)` `0.0287` vs `0.0824`, CI `[-0.0683, -0.0408]`. Zero target leakage. |
| Observed vs. reconstructed provenance separation | **PASS** | `RAEGCRPipeline` emits explicit `ProvenanceRecord` fields (`is_inferred`, `evidence_state`, `contributing_sensors`, `reconstruction_method`, `conformal_half_width`, `gate_decision`). |
| Conformal calibration (90% nominal) | **PASS (with known per-sensor limitation)** | Aggregate empirical coverage meets target, while `5/14` individual sensors remain below `90%` on held-out `test_df` (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`). Model Validation view dynamically loads and discloses these channels. |
| **Demonstration Lab Mode 2 `REJECT` abstention & telemetry** | **DEFECT FOUND (`DEF-002`) -> REMEDIATED** | Pre-fix Mode 2 displayed `reconstructed_means[lab_ch]` unconditionally even when `gate_decisions[lab_ch] == "REJECT"`, and hid the detector score, calibrated threshold `tau_c`, and 7-state `evidence_state`. Remediated to withhold estimates (`Abstained (REJECT)`) on `REJECT` gates and render all telemetry explicitly. |

---

### Area D — Sensor Recovery Lifecycle (`src/veyra/ra_egcr/recovery.py`, `dashboard/views/demonstration_lab.py`)

| Check | Result | Evidence |
|---|---|---|
| Held-out recovery state machine (`HEALTHY -> QUARANTINED -> RECOVERING -> HEALTHY`) | **PASS** | All `4/4` held-out test episodes verified (`test_ep_05_TS2_genuine`, `test_ep_14_FS1_genuine`, `test_ep_09_PS5_false_intermittent`, `test_ep_21_TS3_false_intermittent`): `2/2` genuine recoveries readmitted to `HEALTHY` after 3-cycle dwell (`RECOVERING` × 2 -> `HEALTHY`); `2/2` false-intermittent recoveries reverted to `QUARANTINED` with `0` premature readmissions. |
| **Demonstration Lab Mode 1 Walkthrough Step Alignment** | **DEFECT FOUND (`DEF-003`) -> REMEDIATED** | Pre-fix Mode 1 sliced `ep_sub.iloc[: max(step_num, 2)]` on a 16-cycle episode where fault onset is at cycle `3` and readmission is at cycle `12`. As a result, Steps 2–3 rendered only baseline `HEALTHY` cycles (`0..2`) and Step 10 stopped at cycle `9` (`QUARANTINED`), contradicting the narration. Remediated via explicit milestone prefix mapping `WALKTHROUGH_PREFIX_LEN = {1:3, 2:4, 3:5, 4:6, 5:7, 6:8, 7:9, 8:10, 9:12, 10:16}` and live state/score readout in the step banner. |

---

### Area E — Application State, Exports & Responsive UX (`dashboard/`)

| Check | Result | Evidence |
|---|---|---|
| Stale-analysis invalidation & export gating | **PASS** | Signature-keyed invalidation (`state.py`), `StaleAnalysisError` export guard, `0` download buttons when stale, and unique Analysis IDs across reruns (`VEYRA-15DDA95A -> VEYRA-7A9D1BA0`) verified in live Chrome CDP (`stale_analysis_invalidated_and_exports_blocked: true`). |
| Export artifact validity (JSON explanations, CSV summary, JSON multi-cycle) | **PASS** | All 3 exports downloaded and parsed valid in live Chrome CDP (`export_downloads_verified: true`). |
| Responsive layout across 5 viewports (`1600×1000`, `1366×768`, `1024×768`, `768×1024`, `390×844`) | **PASS** | `13/13` checks passed in `scripts/run_p34_2e_responsive_audit.mjs` (`0` header overlap, `0` horizontal overflow, `0` KPI/button/Plotly issues, `0` console/page errors). Fresh screenshots visually inspected. |
| Dead code cleanup in `demonstration_lab.py` | **DEFECT FOUND (`DEF-004`) -> REMEDIATED** | Removed overwritten `orig_val` initialization line in Mode 2. |

---

### Area F — Scientific Reporting & Terminology Compliance

| Check | Result | Evidence |
|---|---|---|
| Prohibited terminology audit (no uncalibrated `"fault probability"`, no `clean_uci_far`) | **PASS** | `scripts/run_p34_2c_terminology_audit.py`: `0` violations across `44` scanned files. |
| Train-only scaler / no leakage audit | **PASS** | `raw_scale_max_diff = 0.0`, `summary_scale_max_diff = 1.11e-16`. |
| Synthetic-fault disclosure & prototype scope framing | **PASS** | Prominent `SYNTHETIC FAULT INJECTION DEMONSTRATION` banner on Demonstration Lab, explicit non-certified research prototype disclosure in sidebar, `README.md`, and `docs/submission/`. |
| Historical P34 report immutability | **PASS** | All `28/28` files under `reports/p34/` verified preserved intact. |
