# VEYRA P34.2-F End-to-End Live Browser Verification Report

**Date:** 2026-12-04 (`2026-12-04T07:13:13.951Z`)  
**Browser:** `Chrome/158.0.8127.89` (Headless Chrome CDP, fresh temporary profile)  
**Target URL:** `http://127.0.0.1:8501` (`dashboard/app.py`)  
**Verification Script:** `scripts/run_p34_2_browser_verification.mjs`  
**Machine-Readable Report:** `reports/p34_2/browser_verification_report.json`  
**Fresh Screenshots:** `reports/p34_2/screenshots/` (`23` fresh PNGs, all visually inspected)

---

## 1. Executive Summary

- **Overall Status:** `PASS` (`24 / 24` assertions passed, `0` failed, `0` skipped)
- **Console Errors:** `0`
- **Uncaught Exceptions:** `0`
- **Pass/Fail Strictness:** The verification harness exits non-zero and records `"status": "FAIL"` if any required interaction, download, scroll check, viewport check, or error check fails or is skipped.

### Live Bugs Caught & Fixed During P34.2-F Verification

1. **Same-Rerun Sidebar Status Lag (`dashboard/app.py`):** Visual inspection of `06_csv_mapping_duplicate_rejected.png` caught that rendering the sidebar status badge before executing the active page caused the sidebar to show the prior dataset (`Staged: PS5.txt`) during the rerun that staged a new CSV. Fixed by rendering a `st.sidebar.empty()` placeholder populated after page execution.
2. **Step 2 Configuration Reset on Page Navigation (`dashboard/views/workspace.py`):** Navigating `Workspace -> Analysis results -> Workspace` unmounted Step 2 widgets and reset `Missing data policy` / column mappings to defaults. Fixed by persisting `staged["saved_config"]` across navigation while still resetting cleanly on new uploads.
3. **Demo Lab Mode 2 `Missing` Fault Injection (`dashboard/views/demonstration_lab.py`):** Visual inspection of `15_demo_lab_mode2_fault_scenario.png` caught that injecting `Missing` cleared the 7 summary statistics to `NaN` but left the 4 missingness fraction columns (`*_missing_fraction`, `*_longest_missing_run_fraction`, `*_first_half_missing_fraction`, `*_second_half_missing_fraction`) at `0.0`, leaving `PS1` unflagged. Fixed by setting those 4 columns to `1.0`, verified live (`172.836` ground truth vs `172.902 +/- 2.107`, 90% interval `[170.795, 175.009]`).
4. **Short-Chart X-Axis / Legend Clearance (`dashboard/charts.py`):** Visual inspection of `05_dataset_inspection_ps5_scrolled.png` caught tight legend spacing below `Cycle Index`; bumped legend `y` from `-0.22` to `-0.28` (`margin.b = 96`) and re-verified clean separation.

---

## 2. End-to-End Verification Matrix (`24 / 24 PASS`)

| # | Check | Result | Live Evidence / Details |
| :---: | :--- | :---: | :--- |
| 1 | `app_loaded` | `PASS` | Workspace rendered hero (`01_workspace_initial.png`). |
| 2 | `export_before_analysis_blocked` | `PASS` | `Analysis results` shows `"No dataset has been analysed yet"` with `0` download buttons. |
| 3 | `failure_empty_csv_handled` | `PASS` | 0-byte CSV flagged `INVALID`; `Validate and Analyse Dataset` disabled (`run_disabled: true`). |
| 4 | `failure_missing_columns_handled` | `PASS` | Unmappable `foo,bar` CSV flagged `0/14`; run disabled (`run_disabled: true`). |
| 5 | `failure_binary_32_without_schema_handled` | `PASS` | Raw binary `.32` rejected (`INVALID`, `run_disabled: true`); explicit schema panel shown (`02_failure_binary_32.png`). |
| 6 | `failure_invalid_numeric_handled` | `PASS` | Non-numeric CSV flagged `INVALID`; run disabled (`run_disabled: true`). |
| 7 | `ps5_upload_verified` | `PASS` | Real raw `PS5.txt` (`74.2 MB`) uploaded via live `<input type="file">`: `INSUFFICIENT COVERAGE`, `1/14`, `2205` cycles, `13,230,000` raw samples (`03_upload_ps5_insufficient_coverage.png`). |
| 8 | `dataset_inspection_populated_after_ps5` | `PASS` | Populated `Sensor Inventory` + `PS5` (`100 Hz`, `2,205` cycles) + `Channel Deep-Dive` (`04_dataset_inspection_ps5_top.png`). |
| 9 | `dataset_inspection_scrolled_distinct` | `PASS` | Scrolled inner `[data-testid="stMain"]` to `scrollTop = 680` (`scrollHeight = 1934`, `05_dataset_inspection_ps5_scrolled.png`). |
| 10 | `external_csv_column_mapping_verified` | `PASS` | Uploaded external CSV with unmapped aliases + NaN; mapped `cool_temp_alias -> TS2` (`10/14` sensors, sidebar synced). |
| 11 | `duplicate_mapping_rejected` | `PASS` | Mapped `aux_flow_alias -> TS2`; red error `Duplicate sensor mapping detected: {'TS2': ...}` shown and run disabled (`06_csv_mapping_duplicate_rejected.png`). |
| 12 | `external_csv_analysis_completed` | `PASS` | Reverted `aux_flow_alias -> (Ignore)` and ran analysis (`Analysis ID: VEYRA-A12320E1`, `07_csv_mapped_analysis_complete.png`). |
| 13 | `stale_analysis_invalidated_and_exports_blocked` | `PASS` | Changed Step 2 `Missing data policy` to `forward_fill`; warning shown on Workspace, `Analysis results` blocked with `0` download buttons (`08_stale_analysis_blocked.png`). |
| 14 | `rerun_after_config_change_verified` | `PASS` | Step 2 choice persisted on return to Workspace; re-run produced fresh `Analysis ID: VEYRA-C64A83C8`. |
| 15 | `uci_sample_analysis_completed` | `PASS` | Loaded held-out UCI sample cycle and completed `RAEGCRPipeline` analysis. |
| 16 | `analysis_results_scrolled_distinct` | `PASS` | Scrolled `[data-testid="stMain"]` across 4 distinct views: `scrollTop = 0`, `680`, `1550`, `3313` (`09`, `10`, `11`, `11b`). |
| 17 | `export_downloads_verified` | `PASS` | Clicked and parsed actual downloaded files via Chrome CDP: `Cycle 0 Explanations (JSON)` (`14` sensors), `Cycle 0 Explanations (CSV)` (`>= 15` lines), and `Multi-Cycle Summary (JSON)`. |
| 18 | `model_validation_p34_2_metrics_rendered` | `PASS` | Verified P34.2 separated metrics (`0.0246`, `1.11e-16`), zero `"fault probability"` (`12_model_validation_top.png`). |
| 19 | `model_validation_scrolled_distinct` | `PASS` | Scrolled `[data-testid="stMain"]` cleanly to confusion matrix & fault-family chart (`13_model_validation_scrolled.png`). |
| 20 | `demonstration_lab_all_3_modes_verified` | `PASS` | Mode 1 Step 3 (`14`), Mode 2 `Missing PS1 -> 172.902 +/- 2.107` (`15`), Mode 3 recovery lifecycle (`16`). |
| 21 | `documentation_page_verified` | `PASS` | Verified Section 4 `Metric Definitions, Calibration Status & Denominators` and zero prohibited terms (`17_documentation.png`). |
| 22 | `all_5_viewports_clean` | `PASS` | `1600x1000`, `1366x768`, `1024x768`, `768x1024`, `390x844` — `0` overflow, `0` header overlap, `0` KPI/button/Plotly issues (`18`–`22`). |
| 23 | `zero_console_errors` | `PASS` | `0` browser console errors across the entire run. |
| 24 | `zero_uncaught_exceptions` | `PASS` | `0` uncaught JS exceptions across the entire run. |

---

## 3. Controlled Analysis Failure Verification Note

Controlled runtime failure and cancellation handling (preserving `veyra_staged` while clearing stale/partial `veyra_analysis` and blocking exports) is verified via automated unit & Streamlit `AppTest` tests in `tests/test_p34_2_app_state_and_progress.py` (`test_p34_2d_controlled_failure_and_cancellation_preserve_staged_dataset`, `PASS`), complementing the 4 live browser upload-failure tests above.

