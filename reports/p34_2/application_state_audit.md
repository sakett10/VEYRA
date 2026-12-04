# P34.2-D Application State, Cache Invalidation & Progress Handling Audit

## 1. Root Causes Identified in P34

1. **Stale `veyra_analysis` after Step 2 edits (`dashboard/views/workspace.py`):** Changing Step 2 sensor mappings, `expected_hz`, `timestamp_col`, or `missing_policy` updated `staged["source_signature"]`, but never invalidated `st.session_state["veyra_analysis"]`.
2. **Unprotected Exports (`dashboard/views/analysis_results.py`):** `render_analysis_results` rendered all four JSON/CSV download buttons without checking whether `analysis["source_signature"] == staged["source_signature"]`, allowing exports generated from outdated configurations.
3. **Vanishing Step 2 Mapping Widgets (`dashboard/views/workspace.py`):** Overwriting `staged["ing"] = ing` after mapping an unmapped column caused `ing0.unmapped_columns` to shrink on the next rerun, unmounting the user's selectbox and dropping the mapping on subsequent reruns.
4. **Unwired `progress_callback` (`dashboard/state.py`, `dashboard/views/workspace.py`):** `cached_ingest_files` called `ingest_uploaded_files` without wiring `progress_callback`, and `run_analysis_into_state` emitted no stage progress callbacks.
5. **Non-Deterministic Manual Input Signatures & Unhandled Failures:** Manual single-reading inputs used Python's process-salted `hash()`, manual time-series used `len(edited_ts)` (ignoring value edits), and exceptions during `run_analysis_into_state` were unhandled rather than preserving `veyra_staged`.
6. **Flagged-Cycle Jump Slider Desync (`dashboard/views/analysis_results.py`):** `ar_jump_flagged` overrode `sel_cycle` locally without syncing `ar_cycle_idx`.

---

## 2. Configuration Dependency & Invalidation Matrix

Every input affecting ingestion or inference enters `source_signature`:

| Input / Configuration | Signature Function | Invalidates `veyra_analysis`? |
|---|---|---|
| Uploaded file names & raw SHA-256 bytes | `compute_files_signature` | Yes |
| `upload_mode` (`Single` vs `Multiple`) | `compute_files_signature` | Yes |
| `binary_spec` (`n_channels`, `dtype`, `channel_names`) | `compute_files_signature` | Yes |
| Step 2 `column_mapping` (`unmapped -> PHYSICAL_CHANNELS`) | `compute_files_signature` | Yes |
| Step 2 `timestamp_col` | `compute_files_signature` | Yes |
| Step 2 `expected_hz` | `compute_files_signature` | Yes |
| Step 2 `missing_policy` (`preserve` / `forward_fill` / `interpolate`) | `compute_files_signature` | Yes |
| UCI sample `variant_id` | `uci_sample:{variant_id}` | Yes |
| Manual single reading / edited time-series values | `compute_manual_signature` (SHA-256) | Yes |

- `invalidate_stale_analysis(state_store, current_source_signature)` clears `veyra_analysis` whenever `prev_sig != current_source_signature` and records an explicit user-facing invalidation notice (`veyra_analysis_invalidated_reason`).
- `is_analysis_current(staged, analysis)` and `guard_export_freshness(staged, analysis)` (raising `StaleAnalysisError`) hard-block stale or failed exports both programmatically and in `dashboard/views/analysis_results.py`.
- `staged["base_unmapped_columns"]` preserves the original unmapped column list across Step 2 remapping reruns so mapping controls remain stably mounted until a new upload or reset.

---

## 3. Progress Callbacks, Error Handling & Cache Reuse

- **Real Ingestion Progress (`ingest_files_with_progress`):** Wires `progress_callback` directly into `veyra.product.ingestion.registry.ingest_uploaded_files`, updating `st.progress` across actual completed pipeline stages (`READING_FILES` -> per-file `PARSING (i/N)` -> `MAPPING_SENSORS` -> `PROFILING` -> `VALIDATING` -> `COMPLETE`/`COMPLETED_WITH_WARNINGS`/`FAILED`).
- **Real Analysis Progress (`run_analysis_into_state`):** Emits 5 real discrete pipeline stage completions (`ELIGIBILITY (1/5)` -> `INFERENCE (2/5)` -> `EXPLANATIONS (3/5)` -> `REASONING (4/5)` -> `SUMMARY (5/5)`).
- **Controlled Failure & Cancellation:** `run_analysis_into_state` catches `KeyboardInterrupt` (`status="CANCELLED"`) and `Exception` (`status="FAILED"`), clears any partial/stale `veyra_analysis`, records structured diagnostics in `veyra_analysis_error`, emits a terminal callback event, and **preserves `veyra_staged` intact** so the user's dataset remains usable without re-uploading.
- **Bounded Cache Reuse:** Both `_INGESTION_LRU_CACHE` (`max_entries = 8`) and `veyra_analysis_cache` (`max_entries = 8`) reuse validated results when `source_signature` is unchanged (`cache_hit = True`) while guaranteeing recomputation on any file or Step 2 configuration change.

---

## 4. Verification Gate D Test Results

Command: `C:\Python314\python.exe -m pytest -v tests/test_p34_2_app_state_and_progress.py tests/test_t021_dashboard_smoke.py`

- `tests/test_p34_2_app_state_and_progress.py::test_p34_2d_mapping_config_invalidation_export_guard_progress_and_cache` — **`PASSED`**
  - Verified real ingestion progress stages (`READING_FILES`, `PARSING`, `PROFILING`, `VALIDATING`), ingestion cache reuse (`hit=True`), real 5-stage analysis progress (`ELIGIBILITY..SUMMARY`), analysis cache reuse (`cache_hit=True`, identical `analysis_id`), sensor remapping invalidation (`extra_temp_probe -> TS2`, `n_valid_sensors = 9`), missing-policy reconfiguration (`preserve` `PS1_mean=154.5` -> `interpolate` `PS1_mean=154.0`), and `StaleAnalysisError` blocking exports before reanalysis.
- `tests/test_p34_2_app_state_and_progress.py::test_p34_2d_controlled_failure_and_cancellation_preserve_staged_dataset` — **`PASSED`**
  - Verified `RuntimeError` and `KeyboardInterrupt` clear `veyra_analysis`, block exports, record `FAILED`/`CANCELLED` status, and preserve `veyra_staged`.
- `tests/test_p34_2_app_state_and_progress.py::test_p34_2d_apptest_blocks_stale_exports_after_config_change` — **`PASSED`**
  - Verified live Streamlit `AppTest` blocks Analysis Results rendering/exports with a stale-state warning when `staged["source_signature"]` diverges from `veyra_analysis["source_signature"]`.
- `tests/test_t021_dashboard_smoke.py::test_dashboard_apptest_renders_and_interacts_without_errors` — **`PASSED`**
- `ruff check --ignore E501` on all modified dashboard modules and tests — **`All checks passed!`**

