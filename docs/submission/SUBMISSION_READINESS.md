# VEYRA Hackathon Submission Readiness & Live Demo Runbook

**Competition:** SpectoV National Hackathon 2026 — AI Track (*SenseFusion: AI for Missing-Sensor Intelligence*)  
**Submission Readiness Verdict:** **`READY FOR RESEARCH PROTOTYPE SUBMISSION`** *(pending only Human Git Commit Gate `PROB-008`)*  
**Last Verified:** 2026-12-04

---

## 1. Final Acceptance Criteria Matrix (Section 14)

| # | Acceptance Criterion | Status | Objective Verification Evidence |
| :---: | :--- | :---: | :--- |
| 1 | Application launches reproducibly | **PASS** | `C:\Python314\python.exe -m streamlit run dashboard/app.py` → `_stcore/health == ok` (`APP_LAUNCH_HEALTH_OK=True`). |
| 2 | Main workflow works from input to output | **PASS** | Verified live in Chrome CDP (`24/24` checks): UCI sample, external CSV upload + mapping, real `74.2 MB` `PS5.txt`, full analysis, exports. |
| 3 | Invalid inputs fail safely | **PASS** | Verified live in browser & unit tests: empty CSV, unmappable columns, binary `.32` without schema, non-numeric CSV, duplicate sensor mappings all blocked cleanly (`run_disabled = true`). |
| 4 | Missing & degraded sensor evidence handled correctly | **PASS** | Exhaustive `16,384`-mask eligibility (`>= 8` sensors AND `>= 3` modalities), 7-state model across all `14` sensors (`PRESENT_AND_SUSPECT` on `[0.50·τ_c, τ_c)`), zero fabrication for missing channels. |
| 5 | Reconstruction evaluated on valid populations | **PASS** | Separated Detected TP (`n=576`, `0` FN: `RA 0.0246` vs `Ridge 0.0820`, 95% CI `[-0.0718, -0.0434]`) & Oracle-Masked (`n=652`: `RA 0.0287` vs `Ridge 0.0824`); zero target leakage (`max_diff = 0.0`). |
| 6 | Uncertainty communicated honestly | **PASS** | Split-conformal intervals (`alpha = 0.10`) clearly distinguished from uncalibrated detector anomaly scores & heuristic reliability weights (`0` prohibited terms across `44` scanned files). |
| 7 | Sensor-level weaknesses disclosed | **PASS** | `5/14` undercovered channels (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`) and frozen/VS1 recall limitations dynamically flagged in UI and reports. |
| 8 | Explanations correspond to actual system behaviour | **PASS** | Verified per-sensor provenance parity (`30,870` records), `detector_thresholds` alignment, and live Demo Lab Mode 1/2/3 behaviour. |
| 9 | Exported outputs are valid | **PASS** | Live browser downloads verified on disk: `Cycle 0 Explanations (JSON)` (`14` records), `Cycle 0 Explanations (CSV)`, `Multi-Cycle Summary (JSON)`. |
| 10 | No stale analysis presented as current | **PASS** | Verified via `AppTest` + live browser: changing Step 2 policy/mapping invalidates analysis, warns on Workspace, and blocks exports (`0` download buttons) on `Analysis results`. |
| 11 | Critical automated tests pass | **PASS** | `138 / 138` `pytest` tests passing (`0` failed, `0` skipped), `ruff` clean (`0` errors). |
| 12 | Browser workflows verified | **PASS** | `24 / 24` live Chrome CDP E2E checks + `13 / 13` responsive checks (`1600x1000`–`390x844`), `0` console errors, `0` uncaught exceptions, all `36` fresh screenshots visually inspected. |
| 13 | No known critical regression remains | **PASS** | Full regression suite + raw UCI SHA-256 + `28/28` historical `reports/p34/` files verified unchanged. |
| 14 | Documentation matches implementation | **PASS** | `README.md`, `PROJECT_STATE.md`, `TASK_QUEUE.md`, `DECISIONS.md`, `EXPERIMENT_LOG.md`, and `docs/submission/*.md` synchronized with P34.2/P35 reality. |
| 15 | Competition eligibility & disclosures addressed | **PASS** | Prototype scope (`D009`), synthetic fault disclosure (`D004`), UCI ID `447` (`CC BY 4.0`) attribution, and honest limitations prominently documented. |
| 16 | Final demo can be performed reliably | **PASS** | Verified 3-minute live demo script below + offline fallback screenshots in `reports/p34_2/screenshots/`. |

---

## 2. Human Pre-Submission Checklist (Action Required Before Final Upload)

1. **Git Review & Commit (`PROB-008`):** Inspect `git status` and commit the active codebase (`src/`, `dashboard/`, `tests/`, `scripts/`, `docs/`, `reports/p34_2/`, `.streamlit/`, updated Markdown files) onto `main` (exclude `.cache/` via `.gitignore` if large binary caches are not intended for Git).
2. **Launch Smoke Rehearsal:** Run `C:\Python314\python.exe -m streamlit run dashboard/app.py` once on the presentation machine 15 minutes before judging so `.cache/veyra_dashboard_system.joblib` is warm (`1.03 s` load).
3. **Optional Pitch Deck:** Pull verified figures and numbers directly from `reports/p34_2/screenshots/` and `docs/submission/PERFORMANCE_COMPARISON.md` (never alter denominators or hide the 5 undercovered sensors).

---

## 3. Reproducible 3-Minute Live Demo Runbook (Judge Walkthrough)

1. **0:00–0:30 — Workspace & Honest Abstention (`Workspace` → `Dataset inspection`):**
   - Show the clean landing page and explain the problem: missing/corrupted sensors break naive industrial pipelines.
   - *(Optional live upload or show screenshot `03_upload_ps5_insufficient_coverage.png`):* Uploading single-sensor `PS5.txt` (`2,205` cycles, `13.23M` raw samples) immediately triggers `INSUFFICIENT COVERAGE` (`1/14` sensors, `1/5` modalities) — VEYRA refuses to hallucinate reconstructions when cross-modal evidence (`>= 8` sensors, `>= 3` modalities) is absent.
2. **0:30–1:30 — End-to-End Detection, Reconstruction, Uncertainty & Provenance (`Workspace` → `Analysis results`):**
   - Click **`Load UCI Sample Dataset`** → click **`Validate and Analyse Dataset`** (`< 1 s`).
   - Open **`Analysis results`**: walk judges through the Result Validity cards, 7-state Sensor Health Overview (`FS1` flagged `PRESENT_AND_QUARANTINED` while 13 healthy peers remain `PRESENT_AND_HEALTHY`), heuristic reliability bar chart, observed-vs-reconstructed plot with 90% split-conformal error bars, per-sensor JSON provenance, and live JSON/CSV exports.
3. **1:30–2:15 — Scientific Rigor & Honest Limitations (`Model validation`):**
   - Highlight zero leakage (`0 / 0 / 0` group/parent overlap, train-scale max diff `1.11e-16`), separated reconstruction benchmark (**RA-EGCR `0.0246`** vs Ridge `0.0820`, 95% CI `[-0.0718, -0.0434]`, `0` FN contamination), and proactively point out the **5 undercovered sensors** (`VS1 0.6667`, etc.) and synthetic-fault scope disclosure. Judges consistently reward scientific honesty!
4. **2:15–3:00 — Interactive Fault Injection & Sensor Recovery (`Demonstration lab`):**
   - Show **Mode 2 (`Controlled Fault Scenarios`, `PS1` `Missing`)**: ground truth `172.836 bar` withheld → reconstructed **`172.902 ± 2.107 bar`** (`[170.795, 175.009]`, `0.066 bar` error!).
   - Show **Mode 3 (`Sensor Recovery Lifecycle`)**: blue reconstruction + conformal band appear *only* while `TS2` is corrupted (steps 3–8), then sequential quarantine dwell validation safely readmits the restored sensor (steps 9–15).

---

## 4. Concise Judge Q&A Cheat Sheet

- **Q: Why didn't you tune conformal quantiles so `VS1` reaches 90% on test?**  
  *A: Tuning calibration on `test_df` would leak test distribution into our intervals. Our audit traced the undercoverage to small per-regime validation cells (`38/42` with `n_g < 20`) plus cross-group vibration shift on `VS1`, which has no same-modality peer. We disclose all 5 undercovered sensors dynamically in the UI rather than hiding them behind pooled `91.9%` coverage.*
- **Q: Are your sensor faults real or synthetic?**  
  *A: Labelled sensor-fault detection/reconstruction benchmarks use software-injected synthetic faults on held-out UCI cycles (`D004`), strictly separated from UCI's native equipment-condition labels (`profile.txt`). Unlabelled raw UCI alerts (`0.00103` on held-out test) are reported strictly as observed alert rates.*
- **Q: How fast does VEYRA run on CPU?**  
  *A: After our P35 NumPy vectorization of provenance assembly (`6.68×` speedup), full `2,205`-cycle inference with all `30,870` provenance records completes in **`0.998 s`** (`0.453 ms/cycle`, `2,209 cycles/sec`) on standard CPU with `< 30 MB` peak traced inference memory.*
