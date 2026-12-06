# VEYRA — Final Submission Checklist

Deadline: **6 December 2026**. Tick every box before upload. Each line is verifiable from the repository; nothing here depends on memory.

## A. Integrity (do first)

- [ ] `git status --short` reviewed; staged changes and untracked agent directories **preserved**, not reset.
- [ ] No destructive Git operation performed (`reset --hard`, `checkout .`, `clean -fd`, `push --force`).
- [ ] `git diff --check` → exit `0` (no whitespace errors introduced).
- [ ] Scientific core untouched this sprint: no change to `src/veyra/ra_egcr/*` thresholds, conformal `α`, calibration, algorithm, dataset, labels, or `EvidenceGate` policy.

## B. Tests and reproducible evidence

- [ ] `.\.venv\Scripts\python.exe -m pytest -q` → **175 passed**, exit `0`.
- [ ] Documented Ruff command → `All checks passed!`.
- [ ] Ruff over `tests/` with project flags → `All checks passed!`.
- [ ] `scripts/run_deterministic_3min_demo.py` → exit `0`, artifact byte-stable.
- [ ] `scripts/run_final_audit_demo_matrix.py` → `12 / 12 PASS`, exit `0`.
- [ ] Browser QA → `10/10` checks, `0` console/page/network errors.

## C. Application readiness

- [ ] App started **from current source** (not a long-running session — Streamlit caches imported view modules).
- [ ] Sidebar shows Navigation (Overview / Analyze / Results & Explanation) and Specialist workspaces (4 tools).
- [ ] Overview first screen answers: what VEYRA is, the industrial problem, what is monitored, what happens on sensor failure, why not ordinary imputation.
- [ ] Both Recovery Studio presets rehearsed: permitted reconstruction (`DEGRADED`) and severe outage (`REJECT`, no value).
- [ ] Exports produce files and are blocked when inputs changed after analysis.
- [ ] No error banner anywhere on a clean run.

## D. Disclosures present and accurate

- [ ] Synthetic sensor-fault scope stated in app and docs (`D004`).
- [ ] Coverage limitation stated with `n` and confidence interval — **not** "universal 90%".
- [ ] No claim of real industrial deployment.
- [ ] No claim of native sensor-fault ground truth.
- [ ] Uncalibrated scores labelled as scores, not probabilities.
- [ ] Coordinated multi-peer corruption limitation disclosed.
- [ ] AI/tooling disclosure current (`docs/submission/AI_AND_TOOL_DISCLOSURE.md`).

## E. Documentation set

- [ ] `README.md` — 13 required sections present.
- [ ] `docs/ARCHITECTURE.md` — system and workflow diagrams.
- [ ] `docs/submission/DEMO_RUNBOOK.md` — 4–6 minute sequence with timings.
- [ ] `docs/submission/SCIENTIFIC_LIMITATIONS.md` — limitations with intervals.
- [ ] `docs/submission/AI_AND_TOOL_DISCLOSURE.md` — current.
- [ ] `docs/submission/SUBMISSION_READINESS.md` — acceptance matrix current.
- [ ] `reports/final_submission/SNH26_FINAL_READINESS_REPORT.md` — final report.
- [ ] `reports/ui_transformation/browser_qa_report.json` + screenshots regenerated from current source.

## F. Presentation assets

- [ ] Overview screenshot at 1920×1080 captured from current build.
- [ ] Recovery Studio screenshots for both presets captured from current build.
- [ ] Mobile and tablet screenshots captured (no horizontal overflow).
- [ ] Demo runbook printed or open on a second screen.

## G. Human gates (do not automate)

- [ ] Commit authored deliberately by the human owner.
- [ ] Submission uploaded and confirmed on the competition portal.
- [ ] Repository visibility/licence checked as intended.

---

**If any box in section A or B cannot be ticked, fix that before touching anything cosmetic.**
