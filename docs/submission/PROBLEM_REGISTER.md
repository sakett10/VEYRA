# VEYRA Prioritised Problem Register

**Date:** 2026-12-04  
**Scoring Heuristic:** `Priority Score = (Expected Impact × Confidence) / (Implementation Cost × Risk)` using a `1–5` scale per factor (heuristic prioritisation guide, not a scientific metric).

---

## Prioritised Register

| ID | Priority | Problem Description | Impact (1–5) | Confidence (1–5) | Cost (1–5) | Risk (1–5) | Priority Score | Status |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`PROB-001`** | **P0** | `README.md` severely outdated (P29, "9-page dashboard", `76` tests) — directly contradicts the live P34.2 6-page app (`138` tests) for judges opening the repo first. | 5 | 5 | 1 | 1 | **25.0** | **RESOLVED (P35)** |
| **`PROB-003`** | **P1** | `RAEGCRPipeline.run()` executes `~246,960` scalar pandas `.loc` lookups in provenance assembly (`72.8%` of 2,205-cycle runtime). Zero-behavior-change NumPy array + cursor optimization yields `6.68×` provenance speedup. | 4 | 5 | 1 | 1 | **20.0** | **RESOLVED (P35)** |
| **`PROB-005`** | **P1** | No concise 3-minute hackathon live demo runbook & judge verification checklist consolidating Windows Python `3.14.7` commands, fallback flows, and key Q&A disclosures. | 4 | 5 | 1 | 1 | **20.0** | **RESOLVED (P35)** |
| **`PROB-004`** | **P1** | `summarize_uci_matrix_to_features()` invokes `np.nanpercentile` twice (`75`, `25`), triggering two Python-loop row sorts over `13.23M` finite samples per 100 Hz channel. Single-pass finite fast path yields `1.55×` speedup with `max_diff = 0.0`. | 3 | 5 | 1 | 1 | **15.0** | **RESOLVED (P35)** |
| **`PROB-002`** | **P0** | Missing 8 submission-grade audit/readiness deliverables (`docs/submission/*.md`) and stale `EXPERIMENT_LOG.md` (stopped at `EXP-001`). | 5 | 5 | 2 | 1 | **12.5** | **RESOLVED (P35)** |
| **`PROB-008`** | **P0 (Human)** | Active codebase (`src/`, `dashboard/`, `tests/`, `scripts/`, `reports/`) is untracked in Git (`main` at `a723b28`). Requires explicit human approval to stage and commit per `AGENTS.md` §8. | 5 | 5 | 1 | 2 | **12.5** | **OPEN — AWAITING HUMAN APPROVAL** |
| **`PROB-009`** | **P2** | Local `.venv` (`Python 3.13.14`) blocked by Windows Application Control on `pandas._libs.tslibs` vs verified system `C:\Python314\python.exe` (`3.14.7`). | 3 | 4 | 2 | 2 | **3.0** | **MITIGATED (Documented; do not delete `.venv` without consent)** |
| **`PROB-006`** | **P2 (Deferred)** | Per-sensor split-conformal undercoverage on `5/14` channels (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`) driven by small `val` cells (`38/42` with `n_g < 20`) + `VS1` group shift. Tuning now risks test leakage and cache churn. | 3 | 3 | 3 | 4 | **0.75** | **DEFERRED & DISCLOSED (Frozen P34.2 model preserved)** |
| **`PROB-007`** | **P2 (Deferred)** | `RAEGCRPipeline.fit()` internal train OOF diagnoser reuses full-train `regime_estimator_` and val `uncertainty_`/`gate_` (`test_df` never touched). Full nested refit quadruples `fit()` runtime for minimal diagnosis delta. | 2 | 4 | 4 | 3 | **0.67** | **DEFERRED & DISCLOSED** |

---

## Decision Rule Applied

- Every task with **Priority Score `>= 12.5`** that was autonomously authorised inside the repository (`PROB-001`, `PROB-002`, `PROB-003`, `PROB-004`, `PROB-005`) was implemented and verified.
- Tasks with **Priority Score `< 1.0`** (`PROB-006`, `PROB-007`) were intentionally deferred to prevent late-stage overfitting, test-leakage risk, or unnecessary architectural churn prior to December 6, 2026.
- `PROB-008` (Git commit) requires explicit human sign-off under `AGENTS.md` §8 and is highlighted at the top of `docs/submission/SUBMISSION_READINESS.md`.
