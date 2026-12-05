# VEYRA — Phase 0 Master Baseline Checkpoint

**Date:** 2026-12-04  
**Phase:** Phase Zero — Verified Repository, Environment & Scientific Baseline (Zero code, model, threshold, or dataset modifications performed during Phase 0)  
**Target Track:** SpectoV National Hackathon 2026 — `AI-04: SenseFusion` (Deadline: Dec 6, 2026)

---

## 1. Git & Working-Tree State

- **Branch:** `main`
- **`HEAD` Commit:** `d8f71ad6cc27f5a478aebdbdf9a88b49` (`d8f71ad`, `2026-12-04 20:11:15 +0530`, `"feat: finalize VEYRA evidence-gated multisensor intelligence system"`)
- **Staged Changes:** `0` files (`STAGED_COUNT = 0`)
- **Tracked Modified Files (`16`):**
  - `.streamlit/config.toml`
  - `DECISIONS.md`, `PROJECT_STATE.md`, `README.md`, `TASK_QUEUE.md`
  - `dashboard/app.py`, `dashboard/charts.py`, `dashboard/state.py`, `dashboard/theme.py`
  - `dashboard/views/__init__.py`, `dashboard/views/demonstration_lab.py`, `dashboard/views/model_validation.py`
  - `reports/p34_2/terminology_metric_audit.md`
  - `src/veyra/product/ingestion/registry.py` (contains pre-existing ingestion validation hardening plus `DEFECT-A1` fix)
  - `tests/test_p34_2_app_state_and_progress.py`, `tests/test_t021_dashboard_smoke.py`
- **Untracked User & Audit Paths:**
  - Dashboard views: `dashboard/views/{overview.py, sensor_intelligence.py, recovery_studio.py, evidence_audit.py}`
  - Docs: `docs/design/`, `docs/ui/`, `docs/submission/{AI_AND_TOOL_DISCLOSURE.md, DATASET_ATTRIBUTION.md, DEMO_SCRIPT.md, PHASE0_REPOSITORY_AND_ALIGNMENT_AUDIT.md, PRESENTATION_OUTLINE.md, SCIENTIFIC_LIMITATIONS.md}`
  - Reports & artifacts: `reports/final_audit/{FINAL_COMPETITION_READINESS_REPORT.md, browser_verification_report.json, deterministic_3min_demo.json, screenshots/}`, `reports/ui_transformation/`, `reports/scientific_audit/`, `reports/final_submission/{PHASE_1_REMEDIATION_AUDIT.md, PHASE_2_A1_REMEDIATION.md}`
  - Verification scripts: `scripts/{run_deterministic_3min_demo.py, run_final_competition_browser_verification.mjs, run_ui_transformation_browser_qa.mjs}`
  - New test files: `tests/{test_defect_a1_uci_nan_routing.py, test_phase3_reliability_matrix.py, test_phase4_deterministic_demo.py, test_phase4_ui_transformation.py}`

---

## 2. Environment & Dependency Versions

Verified in `.venv\Scripts\python.exe`:

| Component | Version |
| :--- | :--- |
| Python | `3.13.14` |
| `numpy` | `2.5.5` |
| `pandas` | `3.1.2` |
| `scikit-learn` | `1.9.1` |
| `scipy` | `1.18.1` |
| `streamlit` | `1.67.0` |
| `plotly` | `7.2.0` |
| `pytest` | `9.2.0` |
| `ruff` | `0.17.6` |

---

## 3. Baseline Test Inventory & Exact Results

- **Test Inventory:** `152` pytest items collected across `24` test files (`146` pre-remediation tests + `6` `DEFECT-A1` regression tests in `tests/test_defect_a1_uci_nan_routing.py`).
- **Dedicated `DEFECT-A1` Run (`.\.venv\Scripts\python.exe -m pytest tests\test_defect_a1_uci_nan_routing.py -v`):**
  - **`6 passed`** in `1.21s`.
- **Full Pytest Suite Run (`.\.venv\Scripts\python.exe -m pytest -q`):**
  - **`151 passed, 1 failed`** in `331.58s` (`0` skipped).
- **Exact Known Failure Diagnosis (`tests/test_final_csv_e2e.py::test_end_to_end_actual_uci_csv_workflow` line 65):**
  - **Symptom:** `AssertionError: assert 1000.0 == 1.0` (`ing.estimated_hz`).
  - **Verified Root Cause (Application Assumption under `pandas 3.1.2`, NOT a test fixture defect):**
    - `pd.to_datetime(work[ts_col], errors="coerce")` in `pandas 3.1.2` returns `datetime64[us, UTC]` (microseconds), whereas older Pandas defaulted to `datetime64[ns]` (nanoseconds).
    - `src/veyra/product/real_data.py:159` computes `diffs = np.diff(np.sort(parsed_ts.dropna().astype("int64").to_numpy())) / 1e9`, yielding `1,000,000 / 1e9 = 0.001 s` (`1000.0 Hz`) instead of `1.0 s` (`1.0 Hz`).
    - Exact same unit-assumption pattern (`dt_ts.astype("int64").to_numpy(dtype=np.float64) / 1e9`) verified in `src/veyra/product/ingestion/schema_detection.py:54`.
    - Direct timedelta division (`diff / timedelta64(1, 's')`) returns `1.0 Hz`. Scheduled for safe fix in Phase 1 ingestion repair (`real_data.py` & `schema_detection.py`).

---

## 4. Prior Reports Reviewed & Verified

1. `reports/scientific_audit/VEYRA_SCIENTIFIC_COMPREHENSION_REPORT.md` — RA-EGCR architecture, split boundaries (`0/0/0` overlap), evaluation estimands, and ranked scientific weaknesses.
2. `reports/scientific_audit/FINAL_SCIENTIFIC_CONSISTENCY_AUDIT.md` — Confirmed `98f` vs `154f`/`182f` discrepancy (`MISSINGNESS_FEATURE_NAMES` has `4` features/channel = `56` total, NOT `28`), `EvidenceGate` correlated-donor swap gap, and `5/14` undercovered channels.
3. `reports/final_submission/PHASE_1_REMEDIATION_AUDIT.md` — Prioritized defect map (`DEFECT-A1`, `DEFECT-A2`, `DEFECT-E1`, `DEFECT-B1`, `DEFECT-C1`, `DEFECT-B2`, `DEFECT-C2`).
4. `reports/final_submission/PHASE_2_A1_REMEDIATION.md` — Verified `DEFECT-A1` fix in `src/veyra/product/ingestion/registry.py:87-147` (`FAR` on raw `"nan"` UCI `.txt` reduced from `0.78890`/`0.85911` to `0.00297`/`0.00000`; remaining recall gap isolated strictly to `DEFECT-A2`).

---

## 5. Frozen Benchmark Metrics & Known Scientific Limitations

- **Held-Out Detection (`test_df`, `154f` -> `182f`, `828` rows / `11,592` channel-obs):** `TP=576`, `FP=39`, `TN=10,901`, `FN=76` | **Precision `0.9366`** | **Recall `0.8834`** | **F1 `0.9092`** | **Non-faulty FAR `0.00356`**.
  - `missing_interval` (`154f`): Recall `1.0000` (`111/111`); via current `98f` product `.txt`: Recall `0.1171` (`13/111`).
  - `missing_random` (`154f`): Recall `0.9905` (`104/105`); via current `98f` product `.txt`: Recall `0.0000` (`0/105`).
- **Held-Out Reconstruction (`test_df`):** Detected TP Norm MAE **`0.0246`** (`n=576`); Selective Gated TP Norm MAE **`0.0229`** (`n=556`, vs Ridge `0.0807`, Median `0.6279`).
- **Held-Out Conformal Uncertainty (`alpha=0.10`, calibrated strictly on `val_df`):** Micro pooled **`0.9187`** (`565/615`), TP-only **`0.9375`** (`540/576`), while **`5/14` channels under-cover nominal `0.90`**: `VS1` (`0.6667`), `EPS1` (`0.8409`), `TS2` (`0.8571`), `FS2` (`0.8689`), `PS2` (`0.8824`).
- **Key Limitations:** Synthetic-only sensor-fault ground truth (UCI Hydraulic 447 lacks native sensor-fault labels); `84.22%` of full 2,205 cycles used in train/val; `frozen` recall `0.5596` (`48/76` FNs); singleton modalities (`EPS1`, `VS1`) share identical `91` donor inputs across pathways; sequential recovery is currently isolated from `run_analysis_into_state`; `fused_means` substitutes `train_medians_` on `REJECT`.
