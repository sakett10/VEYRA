# VEYRA Independent Verification & Hostile Review Report

**Date:** 2026-12-04  
**Scope:** Automated unit/integration/regression test execution, static analysis, terminology & data-integrity audits, live browser verification, and hostile self-review of P34.2 & P35 work.

---

## 1. Automated Verification Results

| Verification Suite | Exact Command | Actual Output / Result | Status |
| :--- | :--- | :--- | :---: |
| **Full P34.2 Regression Baseline** | `C:\Python314\python.exe -m pytest -v` | `136 passed, 0 failed, 0 skipped` (`510.60 s`) | `PASS` |
| **P35 Targeted + Regression Suite (Batch 1)** | `C:\Python314\python.exe -m pytest -v tests/test_p35_algorithmic_optimizations.py tests/test_p34_audit_and_validation.py tests/test_p34_2_evidence_states.py tests/test_p22_ra_egcr.py tests/test_universal_ingestion.py tests/test_t008_ingestion_and_splits.py` | `57/58` on first run (caught reversed arg order in new test), then fixed & re-verified | `PASS` |
| **P35 Fixed Optimizations + P34.2 Gate Suite** | `C:\Python314\python.exe -m pytest -v tests/test_p35_algorithmic_optimizations.py tests/test_t021_dashboard_smoke.py tests/test_p34_2_app_state_and_progress.py tests/test_p34_2_reconstruction_metrics.py tests/test_p34_2_terminology_and_kpis.py` | **`10 passed, 0 failed`** (`20.19 s`; total suite now `138` passing tests) | `PASS` |
| **Code Linting** | `C:\Python314\python.exe -m ruff check --ignore E501 src dashboard tests/test_p34_2_*.py tests/test_p35_algorithmic_optimizations.py scripts/run_p34_2*.py` | **`All checks passed!`** (`0` errors) | `PASS` |
| **Terminology & Historical Integrity Audit** | `C:\Python314\python.exe scripts/run_p34_2c_terminology_audit.py` | **`PASS`** (`0` prohibited terms across `44` files; `raw_scale_max_diff = 0.0`, `summary_scale_max_diff = 1.11e-16`; `28/28` historical `reports/p34/` files intact) | `PASS` |
| **Live Responsive Layout Audit (5 Viewports)** | `node scripts/run_p34_2e_responsive_audit.mjs` | **`PASS`** (`13 / 13` checks across `1600x1000`, `1366x768`, `1024x768`, `768x1024`, `390x844`; `0` overflow/truncation/overlap; `13` screenshots visually inspected) | `PASS` |
| **Live End-to-End Browser Verification** | `node scripts/run_p34_2_browser_verification.mjs` | **`PASS`** (`24 / 24` fail-closed Chrome CDP checks; `ps5_upload_verified = true`; live JSON/CSV/Multi-Cycle downloads verified; `0` console errors; `0` uncaught exceptions; `23` screenshots visually inspected) | `PASS` |
| **Live App Launch Smoke Check** | Streamlit headless launch on `127.0.0.1:8502/_stcore/health` | `APP_LAUNCH_HEALTH_OK=True` | `PASS` |
| **Raw Dataset & Backup Integrity** | SHA-256 + `zipfile.testzip()` + secret scan | Archive SHA-256 `24128aad...9af1f2` (`PASS`), `profile.txt` SHA-256 `867987ca...a584a` (`PASS`), `20` extracted files, `.cache/p34_pre_rebuild_backup.zip` (`137` entries) & `.cache/p34_2_pre_remediation_backup.zip` (`278` entries) intact, `0` secret hits | `PASS` |
| **Git Diff Hygiene** | `git diff --check` | `0` whitespace/conflict issues (after removing 2 trailing spaces in `README.md`) | `PASS` |

---

## 2. Independent Hostile Review (Phase F Adversarial Audit)

| Hostile Review Question | Independent Adversarial Check Performed | Verdict |
| :--- | :--- | :---: |
| **1. Could the `PROB-003` provenance cursor misalign on custom/shuffled DataFrame indices?** | Tested `RAEGCRPipeline.run()` and `run_sequence()` on non-contiguous indices `[901, 14, 77, 502, 3, 888, 42, 120, 7, 305]` and `[1000, 1007, ...]`, asserting every `provenance_records[pos * 14 + ch_i]` field matches `detector_probs`, `reliability_scores`, `fused_means`, `gate_decisions`, `uncertainty_intervals[ch][k]`, and `sensor_decision_states` 1-to-1, and that `faulty_cursor` consumes every slot exactly. | **PASS** |
| **2. Could the `PROB-004` finite fast path silently diverge on `NaN`, `±Inf`, constant, or odd-length signals?** | Tested `summarize_uci_matrix_to_features()` against `compute_cycle_features_for_channel()` across `n_steps ∈ {0, 1, 2, 5, 60, 600}`, constant zero (`PS4`) rows, partial `NaN`, all-`NaN` rows, `+Inf`, `-Inf`, and 1D inputs (`atol = 1e-12`, `equal_nan = True`) plus bit-exact `PS1.txt` checksum match (`1150102.11405515`). | **PASS** |
| **3. Is any metric misleading or contaminated by un-reconstructed false negatives?** | Confirmed `reports/p34_2/metric_audit.json` separates Detected TP (`n=576`, `0` FN: `RA 0.0246` vs `Ridge 0.0820`), Oracle-Masked (`n=652`: `RA 0.0287` vs `Ridge 0.0824`), Selective Gated TP (`n=556`: `0.0229`), and Symmetric End-to-End (`n=652`: `RA 0.0585` vs `Ridge 0.1092`). | **PASS** |
| **4. Is there hidden test-set leakage or uncalibrated probability language?** | Confirmed `0/0/0` regime-group & parent-cycle overlap, train-only scale diff `1.11e-16` (`0.0` raw), target-exclusion perturbation `max_diff = 0.0`, and `0` prohibited probability/FAR terms across `44` scanned files. Disclosed internal train-OOF diagnoser reuse honestly (`RISK-003`). | **PASS** |
| **5. Can stale analysis be exported or invalid inputs bypass validation?** | Verified in both Streamlit `AppTest` and live Chrome CDP (`08_stale_analysis_blocked.png`, `02_failure_binary_32.png`, `06_csv_mapping_duplicate_rejected.png`): changing Step 2 config invalidates `veyra_analysis` and removes all download buttons (`0` buttons); empty, unmappable, non-numeric, binary `.32` without schema, and duplicate-mapped uploads all disable `Validate and Analyse Dataset`. | **PASS** |
| **6. Are claimed P35 speedups reproducible under comparable conditions?** | Benchmarked before and after on identical warm CPU host (`3`-trial medians): provenance overhead `1.1966 s → 0.1792 s` (`6.68×`), total `2,205`-cycle inference `1.6444 s → 0.9984 s` (`1.65×`), `PS1.txt` summarization `0.8529 s → 0.5508 s` (`1.55×`). | **PASS** |
| **7. Did any change break an unrelated feature or historical artifact?** | All `138` automated tests (`136` baseline + `2` new P35 tests) pass, all `28` historical `reports/p34/` files are bit-identical, and raw UCI SHA-256 hashes are unchanged. | **PASS** |
