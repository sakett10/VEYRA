# VEYRA P34.2 Independent Release Verdict

**Date:** 2026-12-04  
**Phase:** `P34.2` Remediation and Continuous Verification  
**Previous Audit Verdict (`.agents/orchestration/phases/P34_1_INDEPENDENT_RELEASE_AUDIT.md`):** `NOT READY` (`5` Release Blockers)  
**Final P34.2 Verdict:** **`CONDITIONAL RELEASE`** *(Approved for Research Prototype & Interactive Demonstration Release; not certified for safety-critical production industrial control)*

---

## 1. Release Blocker Closure Matrix

| P34.1 Release Blocker | P34.2 Phase | Resolution & Objective Verification Evidence | Status |
| :--- | :---: | :--- | :---: |
| **1. Contaminated Reconstruction & Baseline Comparison (`0.0603` vs `0.0679` Ridge with `76` FNs)** | `P34.2-A` | Separated detection from reconstruction in `src/veyra/ra_egcr/evaluation.py` and `scripts/run_p34_model_validation.py`. Clean **Detected TP (`n=576`, `0` FN):** `RA-EGCR = 0.0246` vs `Ridge = 0.0820` (parent-cycle 95% CI `[-0.0718, -0.0434]`). Clean **Oracle-Masked (`n=652`):** `RA-EGCR = 0.0287` vs `Ridge = 0.0824` (95% CI `[-0.0683, -0.0408]`). Target exclusion `max_diff = 0.0`. See `reports/p34_2/metric_audit.json` and `reports/p34_2/metric_comparison.md`. | **CLOSED** |
| **2. Unreachable `PRESENT_AND_SUSPECT` State for `9/14` Sensors** | `P34.2-B` | Exposed per-sensor calibrated `detector_thresholds` on `RAEGCRResult`; implemented threshold-relative suspect band `[0.50 * tau_c, tau_c)` and sequential holdover consistency in `classify_sensor_evidence_state` (`src/veyra/product/explanations.py`). Verified across all `14` sensors (`tests/test_p34_2_evidence_states.py`) and real pipeline outputs (`34` suspect cells on `test_df`, all `7` states reached; `reports/p34_2/evidence_state_audit.md`). | **CLOSED** |
| **3. Misleading Terminology, Broken `150.318` Leakage Scale Metric & KPI Inconsistencies** | `P34.2-C` | Removed all `"fault probability"`, `mean_fault_prob`, `clean_uci_far`, and `"calibrated conformal uncertainty"` framing (`0` hits across `44` scanned files); fixed train-only scale audit (`1.11e-16` summary / `0.0` raw waveform diff), RSS reporting (`886.31 MB`), raw UCI inventory dimensions, and dynamic undercovered-sensor loading; added Section 4 Metric Definitions & Denominators to Documentation (`reports/p34_2/terminology_metric_audit.md`). | **CLOSED** |
| **4. Stale Analysis State, Unwired Progress & Slider Desync** | `P34.2-D` | Enforced signature-keyed invalidation & `StaleAnalysisError` export blocking (`dashboard/state.py`, `workspace.py`, `analysis_results.py`), wired real ingestion & analysis progress bars, bounded LRU caches, controlled error/cancellation dataset preservation, `ar_jump_flagged` -> `ar_cycle_idx` sync, post-render sidebar sync (`dashboard/app.py`), and Step 2 config persistence across navigation (`reports/p34_2/application_state_audit.md`). | **CLOSED** |
| **5. Severe KPI/Button Truncation & False Browser `PASS` / Unverified UI States** | `P34.2-E`, `P34.2-F` | Replaced rigid 4/5-column KPI rows with container-query CSS Grid `render_kpi_grid(...)` (`dashboard/theme.py`); fixed hero clearance, button columns, chart legend spacing, and Demo Lab Mode 1/2 reconstruction behaviour. Executed strict fail-closed headless Chrome CDP verification (`13/13` responsive checks + `24/24` E2E checks `PASS`, `0` console errors, `0` uncaught exceptions, `ps5_upload_verified = true`, live CSV mapping/duplicate/stale-block/download verification, `36` fresh screenshots visually inspected). See `reports/p34_2/responsive_ui_audit.md` and `reports/p34_2/browser_verification_report.md`. | **CLOSED** |

---

## 2. Final Verification Gate Summary

- **Full Automated Test Suite:** `C:\Python314\python.exe -m pytest -v` -> **`136 passed, 0 failed, 0 skipped`** (`510.60s`).
- **Lint & Diff Hygiene:** `ruff check --ignore E501` across `src`, `dashboard`, and all P34.2 tests/scripts -> **`0` errors**; `git diff --check` -> **`0` issues**.
- **Terminology & Historical Preservation:** `scripts/run_p34_2c_terminology_audit.py` -> **`PASS`** (`0` prohibited phrases across `44` files; `28/28` historical `reports/p34/` files bit-identical).
- **Data Integrity, Backups & Security:** Raw UCI archive & `profile.txt` SHA-256 unchanged (`20` extracted files); `.cache/p34_pre_rebuild_backup.zip` (`137` entries) and `.cache/p34_2_pre_remediation_backup.zip` (`278` entries) intact; `0` secret hits.

---

## 3. Conditions Accompanying `CONDITIONAL RELEASE`

Every release blocker from P34.1 is resolved with objective evidence. The verdict is **`CONDITIONAL RELEASE`** rather than unconditional production release because of four explicit scientific and operational scope boundaries that must remain disclosed to every user and reviewer:

1. **Research Prototype Scope (Not Safety-Certified):** Consistent with `D009`, VEYRA is a research prototype developed on the UCI Condition Monitoring of Hydraulic Systems dataset (ID `447`) and is **not safety-certified** for closed-loop or production industrial control.
2. **Synthetic Sensor-Fault Evaluation Only:** All labelled sensor-fault detection, reconstruction, and conformal coverage benchmarks (`test_df`, `n = 828` rows, `348` parent cycles) evaluate **software-injected synthetic sensor failures** (`D004`), not naturally occurring labelled field sensor failures. Unlabelled raw UCI alert rates (`5 / 4,872 = 0.00103` on held-out test cycles; `13 / 30,870 = 0.00042` over all `2,205` cycles) are observed alert rates, not verified false-alarm rates.
3. **Per-Sensor Split-Conformal Undercoverage on 5 of 14 Channels:** While pooled coverage exceeds the `90%` nominal target (`macro = 0.9158`, `micro pooled = 565/615 = 0.9187`, `TP-only = 540/576 = 0.9375`), `5` individual channels fall below `0.90` on held-out `test_df` (`VS1: 0.6667`, `EPS1: 0.8409`, `TS2: 0.8571`, `FS2: 0.8689`, `PS2: 0.8824`). These sensors are dynamically flagged in UI explanations and validation tables; recalibrating per-sensor conformal quantiles or larger calibration pools is recommended if strict per-sensor coverage is required in future work.
4. **Operational & Repository Governance Notes:**
   - Verified Windows interpreter is system Python `3.14.7` (`C:\Python314\python.exe`); the pre-existing `.venv` (Python `3.13.14`) is blocked by Windows Application Control on `pandas._libs.tslibs`.
   - Optional ingestion formats `.xlsx`/`.xls` (`openpyxl`/`xlrd`) and `.h5`/`.hdf5` (`h5py`) are not installed in this environment and degrade with explicit dependency messages.
   - `RAEGCRPipeline.fit()` internal train OOF diagnoser loop reuses full-train `regime_estimator_` and val-calibrated `uncertainty_`/`gate_` (disclosed in `Model validation`; held-out `test_df` is never touched during fit or calibration).
   - Git staging/commit of the repository working tree (`src/`, `dashboard/`, `tests/`, `scripts/`, `reports/`, `.streamlit/`) awaits explicit human review and approval per `AGENTS.md` §8.

