# Final End-to-End Product Verification Report — VEYRA

**Date:** 2026-12-04  
**Runtime Interpreter Verified:** `.\.venv\Scripts\python.exe` (`Python 3.13.14`), Node `v24.19.0`, Chrome `158.0.8127.89`

---

## 1. Automated Repository Test Suite & Static Checks

- **Complete Test Suite (`.\.venv\Scripts\python.exe -m pytest -q`, `task-2070`):**  
  **`168 passed, 0 failed, 0 skipped` in `402.48s` (`0:06:42`).**
  - Includes all P0–P35 suites plus 6 new defect-regression & adversarial test files:
    - `tests/test_defect_a1_uci_nan_routing.py` (`6` tests)
    - `tests/test_defect_a2_missingness_propagation.py` (`7` tests)
    - `tests/test_defect_e1_rejected_contamination.py` (`2` tests)
    - `tests/test_defect_b1_sequential_recovery.py` (`3` tests)
    - `tests/test_defect_c1_evidence_audit.py` (`3` tests)
    - `tests/test_defect_b2_dashboard_cycles.py` (`1` test)
- **Lint (`.\.venv\Scripts\ruff.exe check --ignore E501 ...`):** `All checks passed!` (`RUFF_EXIT=0`).
- **Terminology & Historical Integrity Audit (`.\.venv\Scripts\python.exe scripts/run_p34_2c_terminology_audit.py`):**  
  `status = PASS`, `raw_scale_max_diff = 0.0`, `summary_scale_max_diff = 1.11e-16`, `scanned_files = 48`, `historical_p34_files_verified_intact = 28` (`TERM_EXIT=0`).

---

## 2. Reproducible CLI & Partial-Dropout E2E Checks

- **Deterministic 3-Minute Live Demo Runner (`.\.venv\Scripts\python.exe scripts/run_deterministic_3min_demo.py`):** `DEMO_EXIT=0`.
  - Baseline cycle `384`: `14/14` physical channels healthy, `flagged_cycles = 0`, `joint_state = DEGRADING_EQUIP_HEALTHY_SENSORS`.
  - Controlled `PS1` Missing (`2.5σ`, raw waveform): `detector_score = 0.9999 >= tau_c = 0.20`, `ps1_reliability = 0.1536`, `ps2_peer_reliability = 0.9999`, `evidence_state = PRESENT_AND_DEGRADED`, `reconstructed_value = 172.90174 bar` vs withheld truth `172.83617 bar` (`|error| = 0.06557 bar`), `conformal_interval_90 = [170.79463, 175.00885]` (`ground_truth_covered = true`, `provenance_is_inferred = true`).
  - Recovery milestones (`test_ep_05_TS2_genuine`): `step_1 = HEALTHY`, `step_2 = QUARANTINED`, `step_9 = RECOVERING`, `step_10 = HEALTHY`.
- **Direct Product E2E Parity Checks (`ingest_uploaded_files` -> `run_analysis_into_state` -> JSON/CSV exports):**
  - 1-cycle 14-sensor CSV with 50% `PS1` NaN dropout (`partial_dropout.csv`): detected cleanly (`PS1_mask=1`, `flagged=[0]`), strict provenance & export counts verified (`14` JSON explanation objects, `15`-line CSV).
  - 14-channel headerless UCI `.txt` with literal `"nan"` dropout (`4` cycles × `154` features): cleanly routed through `UciHydraulicAdapter` without zero-collapsing (`shape=(4, 154)`, `PS1_mask=1` on cycle 2).
  - 1-channel `PS5.txt` (`nan`-padded): cleanly abstained (`insufficient_coverage=True`).

---

## 3. Live Headless Chrome CDP Verification (`http://127.0.0.1:8501`)

1. **Current Industrial UI Workstation QA (`node scripts/run_ui_transformation_browser_qa.mjs`, `task-2131`):**  
   **`PASSED: 10/10` functional checks + `10/10` layout checks across `5` viewports (`1600×1000`, `1366×768`, `1024×768`, `768×1024`, `390×844`).**
   - `bgColor = rgb(11, 16, 27)` (`#0B101B` graphite-navy theme), `0` console errors, `0` page errors, `0` failed network requests, `0` header overlaps/overflows/chart clipping.
   - Verified end-to-end Overview load & run, cross-workspace jump to `Sensor Intelligence` (`All 14 Physical Sensors Matrix` + Pressure filter + 10-point inspection), `Recovery Studio` valid `PS1` recovery + severe outage `EVIDENCE GATE: REJECT` / `REJECTED` abstention, `Model Validation` 4-row ground-truth distinction (`MAE = 0.0246`), and `Evidence & Audit` (`downloadButtons=4`).
2. **Legacy Pre-UI-Transformation Competition Script (`node scripts/run_final_competition_browser_verification.mjs`, `task-2126`):**  
   **`18/21` checks passed (`0` console errors, `0` uncaught exceptions, `all_5_viewports_clean: true`),** including `ps5_upload_verified`, `external_csv_column_mapping_verified`, `duplicate_mapping_rejected`, `external_csv_analysis_completed`, `stale_analysis_invalidated_and_exports_blocked`, `rerun_after_config_change_verified`, `model_validation_verified`, and `evidence_audit_and_downloads_verified`. The 3 failed assertions in that script check outdated pre-UI-transformation DOM tokens (`rgb(11, 17, 30)` vs updated `#0B101B`, legacy inline 14-sensor header, and legacy 9-step Studio header, all already superseded and verified passing in `run_ui_transformation_browser_qa.mjs`).
