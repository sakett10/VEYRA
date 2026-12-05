# VEYRA Industrial UI Transformation — Final Test Report

**Date:** 2026-12-04  
**Test Execution Environment:** Windows 11, Python `3.14.7` (`C:\Python314\python.exe`), `pytest 9.1.1`, Node.js + Headless Chrome `158.0.8127.89` (CDP port `9222`), Streamlit `127.0.0.1:8501`.

---

## 1. Automated Verification Summary (All Runs Executed After Final Code Edit)

| Check / Command | Scope | Result | Timing | Notes / Artifacts |
|---|---|---|---|---|
| `C:\Python314\python.exe -m pytest -v` | Entire repository test suite (`146` collected items across `23` test files) | **PASS (`146 passed`, `0 failed`, `0 skipped`)** | `391.22 s` (`0:06:31`) | Includes `test_phase4_ui_transformation.py` (5 workspaces + 12 negative scenarios + execution states), `test_phase3_reliability_matrix.py` (20 scenarios), `test_phase4_deterministic_demo.py`, `test_t021_dashboard_smoke.py`, `test_p34_2_app_state_and_progress.py`, `test_p35_algorithmic_optimizations.py`, `test_universal_ingestion.py`, `test_p22_ra_egcr.py` |
| `node scripts/run_ui_transformation_browser_qa.mjs` | Live Chrome CDP functional, provenance, outage `REJECT`, export & 5-viewport QA | **PASS (`10/10` functional/runtime + `10/10` viewport checks)** | `44 s` | `0` console errors, `0` uncaught JS exceptions, `0` failed requests, `0` horizontal overflow across `1600×1000`, `1366×768`, `1024×768`, `768×1024`, `390×844`; report at [browser_qa_report.json](file:///C:/Users/saket/Documents/VEYRA/reports/ui_transformation/browser_qa_report.json) |
| `C:\Python314\python.exe scripts/run_deterministic_3min_demo.py` | Offline 3-minute demonstration (`Cycle 384`, `PS1` Missing `2.5 sigma`, Episode `test_ep_05_TS2_genuine`) | **PASS** | ~`19 s` (incl. audits) | Withheld `172.83617`, inferred `172.90174` (`abs_error = 0.06557`), 90% CI `[170.79463, 175.00885]` (`ground_truth_covered = true`), `provenance_is_inferred = true`; TS2 recovery milestones `0.0004 HEALTHY` -> `0.9918 QUARANTINED` -> `0.0001 RECOVERING` -> `0.0001 HEALTHY` |
| `C:\Python314\python.exe scripts/run_p34_2c_terminology_audit.py` | Scientific terminology, train-only scale & historical preservation audit | **PASS (`0` hits across `48` scanned files)** | Inline | `raw_scale_max_diff = 0.0`, `summary_scale_max_diff = 1.11e-16`, `process_rss_mb = 886.31`, `historical_p34_files_verified_intact = 28` |
| `C:\Python314\python.exe -m ruff check --ignore E501 ...` | `src/`, `dashboard/`, Phase 3–4 & UI tests, `run_deterministic_3min_demo.py` | **PASS (`All checks passed!`)** | Inline | Zero lint warnings or style violations |
| `git diff --check` + repository preservation check | Whitespace, staged files (`STAGED_COUNT`), raw UCI integrity | **PASS** | Inline | `0` diff check errors, `STAGED_COUNT=0`, raw UCI tree (`22` files) untouched |

---

## 2. Phase 4 Negative & Execution-State Matrix Coverage (`tests/test_phase4_ui_transformation.py`)

Verified in both isolated unit tests and Streamlit `AppTest`:
1. Malformed CSV upload cleanly rejected.
2. Duplicate channel column upload (`PS1,PS1,PS2...`) cleanly rejected (`duplicate_column` warning/error).
3. Missing required physical channels / `< 8` channels routes through `INSUFFICIENT_SENSOR_COVERAGE` (`>= 8` ch and `>= 3` modalities enforced).
4. Conflicting or invalid `missing_policy` / negative `expected_hz` / unknown mapping target raises `ValueError`.
5. Empty CSV & whitespace-only text cleanly rejected without unhandled crash.
6. Non-numeric string values in numeric sensor columns (`badnum.csv`) flagged (`valid=False`, `invalid_sensors == ["PS1", "PS2"]`).
7. Controlled outage (`Severe Multi-Sensor Outage`: 8/14 channels dropped) produces live **`EVIDENCE GATE: REJECT`** and **`STATE: REJECTED`** in `Recovery Studio`, withholding reconstructed point values cleanly.
8. Explicit execution-state lifecycle transitions verified (`Ready` -> `Completed` -> `Ready` on dataset clear; stale analysis blocks `guard_export_freshness` via `StaleAnalysisError`).

---

## 3. Known Limitations & Non-Functional Notes

- Pytest logs expected `RuntimeWarning` entries in intentional 100%-NaN synthetic dropout cases (`src/veyra/data/ingestion.py` & `uci_adapter.py`) and scikit-learn `delayed`/`Parallel` deprecation notices; zero functional failures occur.
- `run_ui_transformation_browser_qa.mjs` exercises desktop (`1600×1000`, `1366×768`, `1024×768`) and mobile/tablet (`768×1024`, `390×844`) responsive checks across primary `Overview` and `Recovery Studio` routes plus full desktop E2E across all 5 routes; `390×844` responsiveness for deep `Sensor Intelligence` / `Model Validation` tables was checked via responsive CSS rules (`@media (max-width: 900px)`) and `Overview`/`Recovery Studio` DOM geometry (`Partially verified` at 390px for routes 2, 4, 5).
