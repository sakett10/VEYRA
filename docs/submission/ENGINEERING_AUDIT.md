# VEYRA Multidisciplinary Engineering Audit

**Date:** 2026-12-04  
**Repository:** `C:\Users\saket\Documents\VEYRA` (branch `main`, HEAD `a723b28` + P08–P35 working tree)  
**Audit Role:** Multidisciplinary Engineering & Hackathon Technical Judging Review  
**Competition:** SpectoV National Hackathon 2026 — AI Track (*SenseFusion: AI for Missing-Sensor Intelligence*)

---

## A. Current Project Health Assessment

VEYRA is in **strong, verifiable engineering health** following P34.2 remediation and P35 algorithmic/documentation hardening:

- **Core Scientific Pipeline (`src/veyra/ra_egcr/`):** Sound, modular, leakage-audited `RA-EGCR` pipeline separating fault detection (`182`-feature `ConsistencyAwareDetector` + physical variance plausibility guard), operating-regime inference (`OperatingRegimeEstimator`), dual-pathway reconstruction (`MultiPathwayReconstructor`: primary + strict cross-modal HGBR), split-conformal uncertainty (`RegimeAwareConformalEstimator`, `alpha = 0.10`), evidence gating (`EvidenceGate`), heuristic reliability scoring (`DynamicReliabilityEstimator`), equipment-vs-sensor reasoning (`JointEquipmentSensorReasoner`), and sequential quarantine/recovery (`SequentialRecoveryMonitor`).
- **Data & Provenance Integrity:** Raw UCI Hydraulic Systems dataset (ID `447`, `76.6 MB` zip, `20` extracted files) verified bit-identical by SHA-256 (`24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2`); virtual channels (`CE`, `CP`, `SE`, `profile.txt`) excluded per `D012`; leakage-safe regime-group split verified (`0` group overlap, `0` parent-cycle overlap, train-only scale diff `1.11e-16` / raw `0.0`); all `28` historical `reports/p34/` files preserved unchanged alongside clean `reports/p34_2/` artifacts.
- **Product Application & UX (`dashboard/`):** Launches cleanly (`_stcore/health == ok`), 6-page architecture (`Workspace`, `Dataset inspection`, `Analysis results`, `Model validation`, `Demonstration lab`, `Documentation`), signature-keyed stale-analysis invalidation and export blocking, container-query CSS Grid responsive layout (`13/13` checks across `1600x1000`–`390x844`), and `24/24` fail-closed headless Chrome CDP end-to-end checks passing with `0` console errors and `0` uncaught exceptions.
- **Automated Verification:** `138` automated tests (`136` from P34.2 + `2` new P35 algorithmic/edge-case tests), `ruff` clean on all active code, `0` terminology violations across `44` scanned files, `0` secret hits.

---

## B. Critical Unresolved Problems Identified During Audit (and Resolution Status)

| ID | Category | Finding | Resolution in P35 |
| :--- | :---: | :--- | :--- |
| `PROB-001` | P0 | `README.md` was stale at P29 (claimed "9-page dashboard" and `76 passed` vs actual 6-page dashboard and `136+` tests). | **RESOLVED** — Rewrote `README.md` to match verified P34.2/P35 architecture, exact metrics, and Windows Python `3.14.7` commands. |
| `PROB-002` | P0 | Required submission engineering package (8 audit/readiness docs) did not exist; `EXPERIMENT_LOG.md` stopped at `EXP-001`. | **RESOLVED** — Created full `docs/submission/` package and logged `EXP-002` & `EXP-003` in `EXPERIMENT_LOG.md`. |
| `PROB-003` | P1 | `RAEGCRPipeline.run()` executed `~246,960` scalar pandas `.loc` lookups in provenance assembly (`72.8%` of total 2,205-cycle inference time). | **RESOLVED** — Vectorized array pre-extraction + monotonic `faulty_cursor` pointers (`6.68×` provenance speedup, bit-exact parity). |
| `PROB-004` | P1 | `summarize_uci_matrix_to_features()` called `np.nanpercentile` twice (`75`, `25`), triggering two Python-loop row passes over `13.23M` finite samples per 100 Hz channel. | **RESOLVED** — Added C-vectorized finite fast path + single-pass `[25, 75]` quantile call (`1.55×` speedup on `PS1.txt`, exact checksum match `1150102.11405515`). |
| `PROB-008` | P0 (Human) | Working tree (`src/`, `dashboard/`, `tests/`, `scripts/`, `reports/`) remains uncommitted in Git (`a723b28`). | **AWAITING HUMAN APPROVAL** — Cannot commit autonomously per `AGENTS.md` §8; documented in `SUBMISSION_READINESS.md`. |

---

## C. Algorithm and Data-Structure Audit

1. **Resolved Hotspots:**
   - **Provenance assembly (`src/veyra/ra_egcr/pipeline.py`):** Replaced `O(n · C)` scalar pandas `.loc` lookups and 14 intermediate `faulty_pos` dicts with contiguous `C`-order NumPy arrays and `O(1)` monotonic per-channel `faulty_cursor` pointers (`1.1966 s → 0.1792 s`, `6.68×` faster).
   - **Raw UCI feature extraction (`src/veyra/product/ingestion/uci_adapter.py`):** Replaced dual `np.nanpercentile` calls with C-level `np.percentile(arr, [25, 75], axis=1)` on finite matrices and single-pass `np.nanpercentile(..., [25, 75])` on non-finite matrices (`0.8529 s → 0.5508 s` on `PS1.txt`, `1.55×` faster, `max_diff = 0.0`).
2. **Remaining Non-Blocking Algorithmic Characteristics (Preserved Intentionally):**
   - `MultiPathwayReconstructor._augment_primary()` / `RegimeAwareConformalEstimator._augment_mask()` use Python row loops during offline `fit()` (`1,419 × 13` ≈ `18.4k` iterations, `< 0.05 s` total compared to HGBR tree training) — negligible runtime impact, preserved untouched to maintain exact PRNG draw ordering and deterministic seed reproducibility (`random_state = 20261201`).
   - `DatasetScanReport` and `build_dataset_analysis_summary()` already operate on vectorized NumPy channel slices in `O(n · C)` (`0.0044 s` per cycle explanation/export).

---

## D. Scientific Weaknesses (Transparently Disclosed)

1. **Synthetic Sensor-Fault Benchmark Scope (`D004`):** UCI Hydraulic Systems ID `447` provides native equipment-condition labels (`profile.txt`) but no native sensor-fault ground truth. All labelled precision/recall/F1/MAE/coverage numbers evaluate software-injected faults on held-out cycles (`test_df`, `n = 828` rows, `348` parent cycles). Observed raw UCI alerts (`5 / 4,872 = 0.00103` out-of-sample test; `13 / 30,870 = 0.00042` full `2,205` cycles) are explicitly separated as observed alert rates.
2. **Per-Sensor Split-Conformal Undercoverage on `5 / 14` Channels (`PROB-006`):** Although macro (`0.9158`), micro pooled (`0.9187`, `565/615`), and TP-only (`0.9375`, `540/576`) empirical coverages exceed the `90%` nominal target, `5` individual sensors fall below `90%` on `test_df`:
   - `VS1: 0.6667` (`n = 36`), `EPS1: 0.8409` (`n = 44`), `TS2: 0.8571` (`n = 42`), `FS2: 0.8689` (`n = 61`), `PS2: 0.8824` (`n = 34`).
   - **Root Cause Verified on `val_df`:** Because `fit_calibration()` calibrates on detector-flagged validation faults deduplicated by parent cycle (`include_healthy_masked=False`), **`38 / 42` `(regime, sensor)` calibration cells have `n_g < 20`** (`6 / 42` strictly sparse `< 9`). For example, `PS2` in `cooler = 20` has `n_g = 12` (`q = 0.081` vs `q_sens = 0.810`), and `EPS1` in `cooler = 100` has `n_g = 13` (`q = 0.435` vs `q_sens = 1.316`); `VS1` additionally exhibits cross-group vibration shift across hydraulic rig sweeps.
   - **Decision:** Do **not** tune conformal quantiles against `test_df` before submission; preserve frozen P34.2 calibration and disclose all 5 undercovered sensors dynamically in UI warnings and benchmark tables.
3. **Internal OOF Diagnoser Reuse (`PROB-007`):** `RAEGCRPipeline.fit()` (`pipeline.py:520-523`) reuses full-train `regime_estimator_` and val-calibrated `uncertainty_`/`gate_` inside the train OOF diagnoser loop. Held-out `test_df` is never touched during fit or calibration. Disclosed explicitly in `Model validation` and `RISK_REGISTER.md`.
4. **Frozen-Fault Recall (`0.5596`) & `VS1` Detection Recall (`0.6222`):** Documented honestly in `p34_2_fault_family_metrics.csv` and `p34_2_per_sensor_metrics.csv`; `PS4` naturally exhibits `1,238` zero-variance idle cycles so aggressive zero-variance flagging is intentionally guarded against false alarms.

---

## E. UX and Demonstration Assessment

- **Strengths:** Clean light industrial palette (`#F4F6F9`/`#FFFFFF`/`#172033`/`#2859C5`), 5-step guided Workspace workflow, responsive container-query KPI grids (`0` truncation from `1600px` down to `390px`), post-render sidebar status sync, persistent Step 2 config across navigation, strict stale-analysis export blocking, real JSON/CSV/Multi-Cycle downloads, and isolated Demonstration Lab with 3 working modes.
- **Minor UX Note:** Wide multi-column `st.dataframe` tables scroll horizontally inside their own container on narrow screens (`768px`/`390px`), which is standard Streamlit table behavior and causes zero page-level overflow.

---

## F. Competition Compliance Risks

1. **Git Packaging (`PROB-008`):** Uncommitted working tree must be reviewed and committed cleanly by the team prior to repository submission.
2. **Reproducibility on Windows (`PROB-009`):** Host `.venv` (`Python 3.13.14`) is blocked by Windows Application Control on `pandas._libs.tslibs`. Submission instructions explicitly specify `Python 3.14.x` (`pyproject.toml` `requires-python = ">=3.14,<3.15"`).
3. **Safety & AI Disclosure Compliance:** VEYRA clearly discloses prototype-only scope (`D009`), synthetic fault evaluation (`D004`), uncalibrated anomaly scores vs split-conformal intervals, and dataset licence (`UCI ID 447`, `CC BY 4.0`).

---

## G. Prioritised P0 / P1 / P2 Action Plan

See `docs/submission/PROBLEM_REGISTER.md` for full Priority Score calculations (`(Impact × Confidence) / (Cost × Risk)`):
- **P0 (Completed in P35):** `PROB-001` (`README.md` update, Score `25.0`), `PROB-002` (8 submission deliverables + `EXPERIMENT_LOG.md`, Score `12.5`).
- **P1 (Completed in P35):** `PROB-003` (Provenance vectorization, Score `20.0`), `PROB-005` (3-minute demo runbook & launch check, Score `20.0`), `PROB-004` (UCI single-pass quantile optimization, Score `15.0`).
- **P0 Human Gate (Pre-Submission):** `PROB-008` (Review `git status` & commit working tree).
- **Deferred (Do Not Change Before Dec 6):** `PROB-006` (Conformal recalibration), `PROB-007` (Nested OOF diagnoser refactor), `PROB-009` (Delete/rebuild `.venv`).

---

## H. Estimated Implementation & Verification Time

- Completed P35 work (`PROB-001` through `PROB-005` + full verification): ~`1.5` hours actual.
- Remaining human pre-submission tasks (Git commit approval, 3-minute live demo rehearsal, pitch slide export): ~`1.0–1.5` hours.

---

## I. Explicit List of Things That MUST NOT Be Changed Before Submission

1. **Raw dataset files** under `data/raw/uci_hydraulic_447/` (verified SHA-256 untouched).
2. **Preserved historical P34 artifacts** under `reports/p34/` (`28` files bit-identical) and backup zips under `.cache/`.
3. **Core `RA-EGCR` model architecture, split manifest (`D013`), and trained hyperparameters** (`random_state = 20261201`) — changing them now risks regressions and invalidating verified benchmarks without justified benefit.
4. **7-state sensor evidence classification & modality eligibility rules** (`>= 8` sensors AND `>= 3` modalities) — already exhaustively verified across all `16,384` masks and all `14` sensors.
5. **Dashboard 6-page visual architecture and light theme** — already verified across `13/13` responsive checks and `24/24` Chrome CDP E2E checks.
6. **Optional Excel/HDF5 dependencies** — do not install extra packages unnecessarily close to deadline.

---

## J. Final Strategic Recommendation

**Move directly to submission preparation and live demo rehearsal.**  
With `PROB-001`–`PROB-005` implemented and verified on top of P34.2, VEYRA has **zero unresolved technical, scientific-integrity, or UX blockers**. Further model or UI feature additions before December 6, 2026 carry higher regression risk than judging upside. Focus remaining human effort exclusively on Git commit sign-off (`PROB-008`), rehearsing the 3-minute live demo runbook in `docs/submission/SUBMISSION_READINESS.md`, and preparing concise judge Q&A slides.
