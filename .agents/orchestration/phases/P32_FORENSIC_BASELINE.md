# P32 Forensic Baseline

## 1. Repository & Git State
- **Branch:** `main` (HEAD `a723b28 chore: establish reproducible dataset storage structure`).
- **Modified tracked files:** `DECISIONS.md`, `EXPERIMENT_LOG.md`, `PROJECT_STATE.md`, `README.md`, `TASK_QUEUE.md`.
- **Untracked modules & artifacts:** `.agents/orchestration/`, `.cache/`, `dashboard/`, `data/experimental/`, `docs/data/`, `experiments/`, `reports/`, `scripts/`, `src/`, `tests/`.
- **Raw dataset on disk (`data/raw/uci_hydraulic_447/extracted/`):** Complete UCI Condition Monitoring of Hydraulic Systems (UCI ID 447): 14 physical sensor files (`PS1.txt`–`PS6.txt`, `EPS1.txt`, `FS1.txt`–`FS2.txt`, `TS1.txt`–`TS4.txt`, `VS1.txt`), 3 excluded virtual files (`CE.txt`, `CP.txt`, `SE.txt`), and `profile.txt`, plus `condition+monitoring+of+hydraulic+systems.zip`.

## 2. Existing Architecture & Working Capabilities
- **Scientific Core (`src/veyra/ra_egcr/`, `src/veyra/intelligence/`):** `RAEGCRPipeline` (detector, consistency features, regime estimator, cross-modal reconstructor, conformal uncertainty, evidence gating), `JointEquipmentSensorReasoner`, `AdaptiveReconstructionSystem`, `ActiveEvidenceAcquisitionEngine`, `SequentialRecoveryMonitor`.
- **Universal Ingestion (`src/veyra/product/ingestion/`):** Modular format detection and adapters for CSV, TSV, TXT, DAT, JSON, JSONL, XML, Parquet, Feather, NPY, NPZ, MAT, `.32`, ZIP/TAR/TAR.GZ/GZ, UCI `.txt`, and dependency-checked XLSX/XLS/HDF5.
- **Dashboard (`dashboard/app.py`, `dashboard/charts.py`):** 3-section Streamlit UI (`Workspace`, `Analysis`, `Demonstration`) with disk-cached `load_veyra_system()`.

## 3. Known Defects Reproduced in Phase 0/1
1. **PS5-Only Upload Misdiagnosis (Reproduced):**
   - Raw `data/raw/uci_hydraulic_447/extracted/PS5.txt` has shape `(2205, 6000)`, `float64`, `0` non-finite values (`min=8.318`, `max=10.041`).
   - `ingest_uploaded_files([("PS5.txt", raw)])` fills the `13` un-uploaded physical channels with `np.nan` across all `2,205` cycles × `7` summary features = `13 * 7 * 2205 = 200,655` parser-created `NaN`s, and reports `n_non_finite_values = 200,655`.
   - Passing that `feature_df` unconditionally to `RAEGCRPipeline.run()` causes all 13 missing-from-upload channels to be scored as faulty (`detector_masks == 1`), plus `PS5` fails cross-modal checks (`< 8` healthy sensors), producing `14/14` active sensor faults and `0.000` mean reliability.
2. **Missing Sensor-State Taxonomy Separation:**
   - `SensorExplanationRecord` / `dashboard/app.py` does not distinguish `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, and `INSUFFICIENT_EVIDENCE` from `PRESENT_AND_HEALTHY`, `PRESENT_AND_SUSPECT`, `PRESENT_AND_DEGRADED`, and `PRESENT_AND_QUARANTINED`.
3. **Browser Automation:** Chrome DevTools MCP could not attach in this environment (`DevToolsActivePort` ENOENT).

## 4. Test Baseline
- `tests/test_universal_ingestion.py`: 20 passed.
- `tests/test_p29_product.py`: 3 passed.
- `tests/test_t008_ingestion_and_splits.py`: 6 passed.
- `tests/test_t021_dashboard_smoke.py` + `tests/test_final_csv_e2e.py`: 2 passed.

## 5. Proposed Remediation Sequence
1. **Phase 1:** Complete raw data audit of all 14 UCI physical files (including `PS4.txt` zero-variance cycles) and fix `n_non_finite_values` accounting in `src/veyra/product/ingestion/registry.py` so only genuinely present-channel non-finite values are counted.
2. **Phase 2:** Implement explicit 7-state sensor evidence model (`PRESENT_AND_HEALTHY`, `PRESENT_AND_SUSPECT`, `PRESENT_AND_DEGRADED`, `PRESENT_AND_QUARANTINED`, `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`) and multisensor coverage gating (`min_healthy_sensors` / uploaded channel count) in `src/veyra/product/` and `dashboard/app.py`.
3. **Phase 3–4:** Harden ingestion alignment/sampling checks and run scientific validation & adversarial tests (data integrity, PS4 zero-variance, healthy FPR, synthetic faults, cross-modal reconstruction, calibration/leakage, lifecycle, performance).
4. **Phase 5–6:** Simplify UI around `UPLOAD -> CONFIGURE -> VALIDATE -> ANALYSE -> RESULTS` with explicit `INSUFFICIENT EVIDENCE` status, and execute end-to-end tests across Scenarios A–H.
5. **Phase 7–8:** Run full quality gates and produce `P32_FINAL_REPORT.md` + update state files.
