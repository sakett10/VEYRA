# VEYRA Submission Readiness — Acceptance Matrix

**Competition:** SpectoV National Hackathon 2026 — AI Track, `SNH-AI-04: SenseFusion`
**Verified:** 2026-12-05, against the current working tree (branch `main`, HEAD `fdcf60b` + uncommitted work).
**Verdict:** `READY FOR RESEARCH-PROTOTYPE SUBMISSION` — a research prototype, not a safety-certified control system.

> Earlier revisions of this file cited `138/138` tests, `24/24` checks, a five-page navigation (`Workspace`, `Dataset inspection`, `Analysis results`, `Model validation`, `Demonstration lab`) and an unqualified "5/14 undercovered" claim. All four are superseded: the UI now has seven workspaces, the suite has 175 tests, browser QA covers six viewports, and coverage is reported with per-channel sample sizes and confidence intervals. Numbers below were produced in the session that wrote them.

---

## 1. Acceptance criteria

| # | Criterion | Status | Evidence produced this session |
|:--:|---|:--:|---|
| 1 | Application launches reproducibly from current source | **PASS** | `streamlit run dashboard/app.py` → `_stcore/health == ok`; server log clean |
| 2 | Primary workflow works end to end | **PASS** | CDP check `analyze_and_results_completed_run`: 4-step Analyze completes and Results & Explanation renders the sensor table |
| 3 | Invalid input fails safely | **PASS** | Covered by `tests/test_universal_ingestion.py` (20 cases) and duplicate-mapping rejection |
| 4 | Missing / degraded evidence handled correctly | **PASS** | CDP `recovery_studio_evidence_gate_reject`; `>= 8` sensors / `>= 3` modalities floor enforced; `REJECT` yields no value and no interval |
| 5 | Reconstruction evaluated on separated populations | **PASS** | Detected TP `n=576`: `0.0246` vs ridge `0.0820` (CI `[-0.0718, -0.0434]`) vs median `0.6238`; oracle `n=652`: `0.0287`. Independently recomputed from raw data — delta `0.0` |
| 6 | Uncertainty communicated honestly | **PASS** | Conformal `90%` intervals labelled as such; detector scores and reliability weights labelled uncalibrated |
| 7 | Per-sensor weaknesses disclosed | **PASS** | `VS1` statistically undercovered (`0.6667`, `n=36`, Wilson CI `[0.503, 0.798]`, `p=0.0001`); four further channels below nominal on point estimate with intervals containing `0.90`; all 14 listed |
| 8 | Explanations derive from real system outputs | **PASS** | Explanations built from `build_sensor_explanations` over live `res`/`feature_df`; gate reasons quote actual donor counts |
| 9 | Exported outputs are valid | **PASS** | CDP `evidence_audit_ledger_and_exports`: `downloadButtons=4`; exports freshness-guarded |
| 10 | No stale analysis presented as current | **PASS** | Signature-keyed `is_analysis_current` / `guard_export_freshness` (`dashboard/state.py`) |
| 11 | Automated tests pass | **PASS** | `175 passed`, `0 failed`, `0 skipped`, exit `0` |
| 12 | Browser workflows verified | **PASS** | `10/10` checks across `6` viewports (`1920x1080`, `1440x900`, `1366x768`, `1024x768`, `768x1024`, `390x844`); `24` route×viewport layout checks, `0` overflow, `0` overlap, `0` console/page/network errors |
| 13 | No known critical regression | **PASS** | Full suite green; `12/12` scenario matrix; deterministic demo byte-stable; `git diff --check` clean |
| 14 | Documentation matches implementation | **PASS** | `README.md` (13 sections), `docs/ARCHITECTURE.md`, `docs/submission/DEMO_RUNBOOK.md`, this matrix, `SCIENTIFIC_LIMITATIONS.md` |
| 15 | Competition eligibility & disclosures | **PASS** | Prototype scope `D009`; synthetic faults `D004`; UCI ID `447` CC BY 4.0 attribution; no deployment claim |
| 16 | Demo is performable under time pressure | **PASS** | `docs/submission/DEMO_RUNBOOK.md` — 6 steps, timings, verified values, failure recovery |

---

## 2. Scientific claims and how each is verified

| Claim | Verification |
|---|---|
| Detection P `0.9366`, R `0.8834`, F1 `0.9092`, FAR `0.00356` | Cold refit reproduced confusion counts exactly (`576/39/76/10901`) |
| Reconstruction `0.0246` / `0.0287` | Re-implemented from raw benchmark data with identical masking; both populations matched to machine precision |
| Bootstrap CI `[-0.0718, -0.0434]` | Paired parent-cluster bootstrap re-implemented (238 clusters, 2000 draws) — reproduced exactly |
| Coverage macro `0.9158` / micro `0.9187` | Arithmetic re-derived; per-channel Wilson intervals computed from counts |
| Zero split leakage | Per-assignment recomputation: `0` overlapping groups across all variants |
| Eligibility `6,419 / 16,384` | Enumerated exhaustively |

---

## 3. What is deliberately **not** claimed

- Real industrial deployment, customer use, or PLC integration.
- Native sensor-fault ground truth (UCI ID 447 provides equipment-condition labels only).
- Universal `90%` conformal coverage.
- Safety certification (`IEC 61508` / `ISO 13849`).
- That `REJECT` is always preferable in every plant context — it is a stated trade-off, not a universal law.

---

## 4. Pre-submission actions still owned by the human

1. **Commit decision.** This tree contains uncommitted work plus pre-existing staged changes. Review `git status` and commit deliberately; nothing in this sprint was committed or pushed.
2. **Restart before judging.** Streamlit caches imported view modules; any long-running instance may serve pre-edit UI.
3. **Rehearse the runbook once** on the presentation machine so the joblib cache is warm.
