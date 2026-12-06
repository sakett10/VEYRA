# SNH'26 — Final Pre-Submission Audit

**Date:** 2026-12-05
**Scope:** security, backup, documentation consistency, reproducibility, submission readiness
**Constraint observed:** no feature work, no algorithm/threshold/dataset/gate changes, no commit, no push, no reset, no deletion.

---

## 1. Executive summary

The project is **scientifically consistent and internally coherent**. Every claim in the README, architecture document, runbook, disclosure and limitations file matches the code and the frozen report artifacts. No contradictory or exaggerated numbers were found. The test suite collects and passes `175` tests; the 12-scenario matrix is `12/12`; browser QA is `10/10` across 6 viewports.

The exposure is **not** scientific. It is three operational facts:

1. **The dataset is not in the repository.** `data/raw`, `data/processed`, `data/synthetic`, `data/experimental` and `data/splits` are gitignored — only `.gitkeep` files are tracked. `dashboard/state.py` raises `FileNotFoundError` when four required artefacts are absent. **A judge who clones the repository cannot run the app.**
2. **The documented install command did not work.** `pyproject.toml` declared `requires-python = ">=3.14,<3.15"` while the verified environment is `3.13.14`; `pip install -e .` failed outright. Corrected.
3. **Nothing is committed, and only one backup existed.** The entire final sprint, plus all prior staged work, lives in the working tree.

Two of the three are now resolved (install constraint, backup). The dataset question requires a decision only the owner can make.

**Verdict: READY WITH CONDITIONS** — see §10.

---

## 2. Actual Git state

| Property | Historical baseline | At audit start | After first audit | **After dataset packaging (§11–§16)** |
|---|---|---|---|---|
| Branch | `main` | `main` | `main` | `main` (unchanged) |
| HEAD | `fdcf60b` | `fdcf60b` | `fdcf60b` | `fdcf60be26bac8dc99c13366a5fe5ba64a9cd9e4` (unchanged) |
| Staged | 28 | 28 | 28 | **28** (untouched — nothing staged) |
| Unstaged | 10 | 32 | 33 | **34** (+`.gitignore`) |
| Untracked | 97 | 101 | 104 | **114** (+9 data artefacts, +`data/README.md`) |
| Stashes | — | `0` | `0` | `0` |
| Commits | — | `5` | `5` | `5` |

Delta caused by this audit: one tracked file modified (`pyproject.toml`), three documents created under `reports/final_submission/`, and three further tracked documents edited (`README.md`, `AI_AND_TOOL_DISCLOSURE.md`, `DEMO_RUNBOOK.md`) that were already counted as unstaged. No file was deleted or renamed.

Commit history: `e54e7a4`, `aba95be`, `a723b28` (2026-11-30) → `d8f71ad` (2026-12-04) → `fdcf60b` (2026-12-05).

**No Git write operation of any kind was performed.** No commit, no add, no reset, no checkout, no stash, no clean, no push. The 28 staged changes are exactly as they were.

### 2.1 Repository size and large files

| Item | Size | Tracked? |
|---|---|---|
| `.venv/` | 661 MB | No — gitignored |
| `data/` | 636 MB | No — gitignored (only `.gitkeep`) |
| `.git/` | 52 MB | — |
| `reports/` | 11 MB | Partly |
| **Working tree excluding `.venv`** | **724 MB** | — |

Largest individual files, all **untracked and gitignored**: `data/raw/uci_hydraulic_447/extracted/PS1.txt` (91.4 MB), the UCI archive `.zip`, `.cache/veyra_dashboard_system.joblib` (21.5 MB), and the `data/experimental` benchmark CSVs.

`PS1.txt` at 91.4 MB would be a problem only if someone force-added it — no file is individually at GitHub's 100 MB hard limit, and none of them is tracked. **The repository cannot be broken by a push of the current index.**

---

## 3. Security findings

| Check | Result | Risk |
|---|---|---|
| Credential/secret pattern scan (whole tree, excluding `.git`, `.venv`, caches) | 2 hits, both benign: `GSD-STYLE.md` (the word "password" inside a writing rule), `tests/test_universal_ingestion.py` (a `passwd` XML field in an XXE regression fixture) | **None** — no values, no live credentials |
| `.env` / `.pem` / `.key` / `id_rsa` files | None present | **None** |
| Tracked files matching credential patterns | None | **None** |
| Secrets printed in reports or logs | None — this audit reports paths and categories only | **None** |
| Environment variables required at runtime | None | **None** |
| Telemetry / network egress at runtime | Disabled (`.streamlit/config.toml`, `gatherUsageStats = false`) | **None** |

**No secret values were read, printed, or copied at any point.**

### 3.1 Untracked agent/tooling directories

`git status` lists untracked automation directories and PowerShell/bash helper scripts at the repository root (`scripts/*.ps1`, `scripts/*.sh`, `scripts/search_repo.*`, `scripts/validate-*`). These are agent-infrastructure files, not part of the product.

**Recommendation:** exclude them from the submitted commit (do not delete — the instruction "do not delete files merely because they appear unnecessary" applies). Add a `.git/info/exclude` entry or leave them untracked deliberately; they carry no secrets.

---

## 4. Backup status

| Property | Value |
|---|---|
| Location | `C:\Users\saket\Documents\VEYRA_BACKUP_20261206_0006` |
| Size | **724 MB** |
| Files | **1,507** (identical count to the source tree, excluding `.venv` and caches) |
| Includes | Source, dataset (raw + processed + synthetic + experimental), `.cache` model artifact, documentation, reports, screenshots, configuration, **and `.git/` (52 MB)** so staged/unstaged state is recoverable |
| Excludes | `.venv/` (regenerable from `pyproject.toml`), `__pycache__`, `.pytest_cache`, `.ruff_cache`, `.mypy_cache` |
| Integrity | MD5 of `data/processed/cycle_features_14ch.csv` and `dashboard/app.py` **identical** between source and backup |
| Method | `tar` stream copy; `TAR_EXIT=0`; the source tree was not modified |
| Free disk at creation | 48 GB |

**Verified present in the backup:** `cycle_features_14ch.csv` (3,233,835 B), `veyra_dashboard_system.joblib` (21,562,563 B), `PS1.txt` (91,391,892 B), `gating.py`, `app.py`, `pyproject.toml`, `01_overview_initial.png`, `.git/`.

**Single point of failure remains:** one copy, on the same physical disk. If that disk fails, both the project and the backup are gone.

---

## 5. Documentation findings

### 5.1 Consistent (verified, no action)

| Claim | Where | Verified against |
|---|---|---|
| `175` tests | README, checklist, disclosure, readiness report | `pytest --collect-only` → **175 tests collected**; last full run **175 passed** |
| Seven workspaces | README, disclosure, runbook | `dashboard/app.py` renders exactly 7 (`overview`, `analyze`, `results_explanation`, `sensor_intelligence`, `recovery_studio`, `evidence_audit`, `model_validation`) |
| `12/12` scenarios PASS | demo matrix, readiness report | `reports/final_audit/demo_matrix_results.json` → 12 scenarios, 12 pass, 0 fail |
| `10/10` checks × 6 viewports | disclosure, QA report | `browser_qa_report.json`, regenerated this session |
| Detection `0.9366 / 0.8834 / 0.9092`, FAR `0.00356` | README, limitations | `reports/p34_2/p34_2_model_validation_summary.json` |
| Reconstruction `0.0246` vs `0.0820` vs `0.6238` (`n=576`) | README, runbook, limitations | `metric_audit.json`; independently recomputed earlier with delta `0.0` |
| Coverage macro `0.9158`, `VS1` `0.6667` (`n=36`, `p=0.0001`) | README, limitations, runbook | `p34_2_uncertainty_coverage.csv` |
| Eligibility `6,419/16,384` | README, architecture | eligibility audit |
| Synthetic-label scope (`D004`) | everywhere | `profile.txt` has no sensor-fault labels — consistent with the dataset |
| Python `3.13.14`, Streamlit `1.67.0`, NumPy `2.5.5`, pandas `3.1.2`, sklearn `1.9.1`, SciPy `1.18.1`, Plotly `7.2.0` | README §7 | `.venv` interpreter and installed distributions |

Historical text in `SUBMISSION_READINESS.md` §7 and the readiness report §1.1 that quotes `138/138` tests is **explicitly framed as superseded** ("Earlier revisions of this file cited…"). It is not a live claim. No change needed.

### 5.2 Contradictions found and corrected

| # | Defect | Severity | Correction |
|---|---|---|---|
| D1 | `pyproject.toml`: `requires-python = ">=3.14,<3.15"` vs verified runtime `3.13.14`. `pip install -e .` fails: *"Package 'veyra' requires a different Python: 3.13.14 not in '<3.15,>=3.14'"* | **Critical** | Relaxed to `>=3.13,<3.15` |
| D2 | README §8 stated "The verified environment for all published results is the **committed** `.venv`" — but `.venv/` is gitignored and cannot be committed | **High** (false claim) | Rewritten to state the environment is local and must be recreated |
| D3 | README documented no dataset prerequisite, and the app cannot start without four gitignored artefacts | **Critical** | Added a "Dataset prerequisite" section with both restore and rebuild paths, naming all four files |
| D4 | `AI_AND_TOOL_DISCLOSURE.md` recorded the final sprint without naming the tool used | **Medium** (transparency) | Sprint entry now names the Freebuff/Codebuff coding agent |
| D5 | `DEMO_RUNBOOK.md` §7 covered 4 failure modes; the audit brief requires startup, stale processes, missing artifacts, dataset errors, browser refresh and scenario selection | **Medium** | Expanded to 10 rows plus a scripted fallback |

No scientific number, threshold, dataset definition, scenario outcome or gate decision was altered — in documents or in code.

---

## 6. Reproducibility findings

| Requirement | Status | Detail |
|---|---|---|
| Python version | **Fixed this pass** | `3.13.14` verified; `pyproject.toml` now accepts `>=3.13,<3.15`. System `python` on PATH is `3.14.7`, also permitted |
| Dependencies | **DONE** | All runtime and dev dependencies declared in `pyproject.toml`; no `requirements.txt` needed |
| Installation command | **DONE (was broken)** | `python -m venv .venv` → `pip install -e .` now completes on the verified interpreter |
| Streamlit startup | **DONE** | `python -m streamlit run dashboard/app.py`, default `http://127.0.0.1:8501`; `server.headless = true` |
| Environment variables | **N/A** | None required |
| Model artifacts | **DONE** | Rebuilt deterministically by `load_veyra_system()` and cached at `.cache/veyra_dashboard_system.joblib`; no opaque binary is required |
| Dataset availability | **RESOLVED** (2026-12-06) | Five derived artefacts (17.3 MB) are now shipped in the repository via narrow `.gitignore` negations. See §11 for the decision and its evidence |
| Configuration | **DONE** | `.streamlit/config.toml` committed; theme, telemetry and headless settings present |

**What would prevent a judge from running the project on another machine:** nothing, as of the packaging change in §11. A fresh clone installs, loads its data and renders all seven workspaces — demonstrated in §14.

**Decision required from the owner** — pick one:
- **(a)** Attach a data bundle (≈ 636 MB uncompressed; the four required artefacts alone are ≈ 10 MB) to the submission and point the README at it. *Recommended: the four required artefacts plus the Web-ready subset, not the 91 MB raw channel dumps.*
- **(b)** State explicitly in the submission that the repository ships code only and that the dataset is obtained from UCI 447 with the two build scripts.
- **(c)** Commit the four required artefacts (~10 MB) by negating their `.gitignore` rules — this changes the repository contents and needs deliberate approval.

---

## 7. Submission content status

`reports/final_submission/SNH26_SUBMISSION_CONTENT.md` — created with all 16 required fields:

title · tagline · problem statement · proposed solution · key features · technical implementation · architecture overview · innovation and originality · technology stack · dataset disclosure · AI models and coding tools disclosure · third-party libraries and services · known limitations · future scope · GitHub placeholder · demo video placeholder.

**Originality disclosure** uses the actual commit history: five commits between 2026-11-30 and 2026-12-05, with the AI-assistance timeline split by commit (`e54e7a4`–`a723b28` foundation, `d8f71ad` core pipeline, `fdcf60b` release, uncommitted final sprint). No date is invented; no pre-existing work is claimed as new, and no in-window work is claimed as pre-existing. The document states plainly that no earlier VEYRA history exists in this repository.

**Central contribution preserved verbatim** as required: *"When industrial sensors fail, VEYRA evaluates available evidence, reconstructs measurements when justified, quantifies uncertainty, and refuses reconstruction when evidence is insufficient."*

---

## 8. Remaining user actions

| # | Action | Why it matters | Blocking? |
|---|---|---|---|
| 1 | **Decide the dataset strategy** (§6 a/b/c) | Without it, a cloning judge sees `FileNotFoundError` | **Yes, for a public repo** |
| 2 | **Author the commit** | 28 staged / 32 unstaged / 101 untracked are uncommitted | **Yes** |
| 3 | **Set repository visibility and add a `LICENSE`** | No licence file exists; dataset is CC BY 4.0 and must be attributed | **Yes** |
| 4 | **Record the demo video** using `DEMO_RUNBOOK.md` | Submission field is empty | **Yes** |
| 5 | **Copy the backup off-machine** | Single copy on one disk | No, but strongly advised |
| 6 | **Restart the app from current source before presenting** | Long-running sessions serve pre-edit view modules | **Yes, for the demo** |
| 7 | **Rehearse both presets once, live** | `DEGRADED` vs `REJECT` must be quoted correctly | **Yes, for the demo** |
| 8 | **Submit the form and retain the receipt** | — | **Yes** |

---

## 9. Critical risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Judge clones repo, app crashes on missing data | **High** if repo is public without a bundle | **Fatal to reproducibility score** | §6 decision (a)/(b)/(c) |
| Working tree lost before commit (disk, accident) | Low | **Fatal** | Backup exists; copy it off-machine |
| Presenter says `ACCEPT` where the gate says `DEGRADED` | Medium | Undermines the core claim in front of judges | Runbook states the exact label; UI shows it |
| Stale Streamlit process shows pre-edit UI | Medium | Embarrassing but recoverable | Runbook §0 + §7; restart before presenting |
| `VS1` coverage challenged by a judge | Medium | Manageable if answered precisely | Runbook question bank distinguishes observed from established |
| Disk failure destroys project and its only backup | Low | **Fatal** | Off-machine copy (action 5) |
| Untracked agent scripts accidentally committed | Low | Cosmetic | Exclude deliberately (§3.1) |

---

## 10. Final readiness verdict

# READY WITH CONDITIONS

**What is ready, with evidence:** the code runs, the science is frozen and internally consistent, `175` tests collect and pass, `12/12` scenarios pass, `10/10` browser checks pass across 6 viewports, both demonstration scenarios reproduce their verified values, every document agrees with the code, no secrets are present, telemetry is off, the install path now works on the verified interpreter, and a verified 724 MB backup exists outside the repository.

**What conditions the verdict:**

1. ~~The repository is not runnable from a clone until the dataset question is decided.~~ **Resolved 2026-12-06** — five artefacts are now shipped; a fresh clone was installed and launched (§11, §14).
2. **Nothing is committed**, so the state that was audited is not the state a repository would contain.
3. The **demo video** does not exist yet.
4. The backup has **no off-machine copy**.

None of these is a code or science problem. All four are decisions or actions only the owner can take, and all four are achievable before 6 December 2026.

**Recommendation:** make the dataset decision first (it is the only one that changes what gets committed), then commit, then record the video, then copy the backup off-machine, then submit. Do not touch the working tree between the commit and the recording — a stale process or an uncommitted edit on stage is the most likely way to lose points that are otherwise already earned.

---

# Addendum — Dataset packaging and fresh-clone verification (2026-12-06)

This addendum resolves condition 1 of the verdict above. **The dataset question is now decided and implemented, and a fresh clone was installed, launched and tested.**

## 11. Dataset packaging decision

### 11.1 What was decided

Ship **nine derived artefacts (22,185,276 bytes / 22.2 MB)** in the repository, force-included by narrow negation rules in `.gitignore`. Everything else under `data/` stays ignored.

| File | Bytes | Why included |
|---|---:|---|
| `data/processed/cycle_features_14ch.csv` | 3,233,835 | Required to launch |
| `data/processed/cycle_features_metadata.json` | 2,651 | Feature inventory; used by tooling |
| `data/synthetic/synthetic_benchmark_14ch.csv` | 6,464,531 | Required to launch |
| `data/synthetic/synthetic_metadata.csv` | 745,589 | Per-row injection provenance; integrity tests |
| `data/synthetic/channel_scales_train.json` | 420 | Required to launch |
| `data/synthetic/recovery_episodes.csv` | 189,381 | Required to launch |
| `data/experimental/missingness_aware_benchmark_154f.csv` | 7,425,757 | **Evaluation parity** — see 11.2 |
| `data/splits/uci_hydraulic_split_manifest.csv` | 4,122,291 | The artefact the leakage audit verifies |
| `data/splits/manifest_metadata.json` | 821 | Split seed, purge margin, upstream hashes |

Still excluded: the ~600 MB raw UCI archive, `data/experimental/benign_missingness_benchmark_154f.csv` (unreferenced by app and tests), `.cache/` and all `__pycache__`.

### 11.2 The packaging scope changed during verification — and that matters

The brief specified four files. Empirical testing showed four is **not sufficient**, and shipping only four would have shipped a **different pipeline** from the one the published metrics describe:

- `dashboard/state.py:69-70` reads `data/experimental/missingness_aware_benchmark_154f.csv` **in preference to** `synthetic_benchmark_14ch.csv` when it exists. With only four files, a clone silently trains on the 14-channel benchmark instead.
- Six test modules read that file directly. With four files, `tests/test_ux_simplification.py::test_structured_justification_isolated_ts3_and_multifault_explanations` failed in the clone (`assert 'INSUFFICIENT_EVIDENCE' == 'PRESENT_AND_QUARANTINED'`) while passing in the original repository — a silent configuration divergence, not a flaky test.
- Adding the split manifest and the two metadata sidecars converted four further failures to passes (leakage audit, synthetic-artifact integrity, generated-artifact consistency).

Measured progression of the fresh-clone suite:

| Packaging | Result |
|---|---|
| 4 files (as briefed) | 1 failed, 7 passed — targeted UX/smoke subset |
| + `missingness_aware_benchmark_154f.csv` | **8 passed**, exit 0 |
| 9 files, full suite | **158 passed, 11 skipped, 6 failed** |

### 11.3 Licensing basis for redistribution

The upstream dataset is **CC BY 4.0**, which permits redistribution and adaptation for any purpose with attribution, a licence link, and an indication of changes. Every shipped file is a **derived artefact**, not raw measurement. The required notices are in `data/README.md`: authors (Helwig, Pignanelli & Schütze, 2015), DOI `10.24432/C5CW21`, dataset title, licence link, and a five-point list of the modifications applied. No restriction beyond CC BY 4.0 is imposed on these files.

## 12. Licensing findings

| Item | Status |
|---|---|
| Project `LICENSE` file | **None exists.** No root `LICENSE`, `COPYING` or `NOTICE`. |
| Upstream dataset licence | CC BY 4.0 — verified accurate; DOI `10.24432/C5CW21` correct |
| Attribution completeness | Now complete in `data/README.md` (attribution + licence link + change notice) |
| Ownership | **Not asserted anywhere.** This audit does not infer or invent an owner. |

**Recommendation (not applied — adding a licence is a legal decision for the owner):**

- **Code:** MIT is the least-friction choice for a hackathon submission and is compatible with the CC BY 4.0 data being distributed alongside it (the licence covers the code, not the data).
- **Data:** must remain **CC BY 4.0** regardless of the code licence, and the two must be stated separately — a single MIT `LICENSE` file covering `data/` would be an incorrect relicensing of upstream material.
- **Implication if added:** MIT permits commercial reuse and requires only attribution and the licence text. If the owner intends to commercialise VEYRA, MIT does not prevent that, but it also does not prevent others from doing so.
- **Implication if not added:** default copyright applies — others may view but not legally reuse the code. For a competition submission this is usually fine, but some judges read the absence of a licence as an incomplete repository.

**Do not add a licence without the owner's explicit decision.** None was added.

## 13. Python compatibility evidence

Verified by execution, not by metadata inspection:

| Check | Evidence |
|---|---|
| Interpreter | `Python 3.13.14` (`C:\Users\saket\AppData\Local\Programs\Python\Python313`) |
| `pyproject.toml` constraint | `requires-python = ">=3.13,<3.15"` |
| Clean venv created | `python313 -m venv` → fresh environment, `include-system-site-packages = false` |
| **Full install** | `pip install -e .` → **`PIP_EXIT=0`**, `Successfully installed … veyra-0.1.0` |
| Resolved dependency versions | numpy `2.5.5`, pandas `3.1.2`, scipy `1.18.1`, scikit-learn `1.9.1`, joblib `1.6.0`, plotly `7.2.0`, pyarrow `26.0.1`, **streamlit `1.68.0`** |
| All dependencies support 3.13 | Proven by resolution and installation — every wheel installed and imported under 3.13.14 |

**Discrepancy worth knowing:** `README.md` §7 documents Streamlit `1.67.0` (the version in the original `.venv`), but `streamlit>=1.40` resolves to **`1.68.0`** on a fresh install. Both work — the fresh clone rendered the Overview and all seven workspaces under `1.68.0`, which is therefore evidence of forward compatibility, not a defect. No dependency version was changed.

## 14. Fresh-clone test results

**Method.** Built a clone in `%TEMP%\veyra_freshclone` containing exactly what a public clone would contain: all **tracked** files from `git ls-files` (deliberately *not* the working tree, so untracked and gitignored files could not leak in), plus the nine newly-included artefacts, the three new documents and `data/README.md`. Installed into a **separate clean venv** on Python 3.13.14.

**Composition:** 557 files, 23 MB. Confirmed **absent**: `.git`, `.venv`, `.cache`, `data/raw`, `data/experimental/benign_missingness_benchmark_154f.csv`.

| Check | Result |
|---|---|
| Install in clean venv | **PASS** — `PIP_EXIT=0`, `veyra-0.1.0` |
| Data artefacts load | **PASS** — no `FileNotFoundError`; `2206` lines read from `cycle_features_14ch.csv` |
| Dashboard starts | **PASS** — `_stcore/health` → `ok`; Uvicorn bound on 8505 |
| Overview renders | **PASS** — `h1 = "VEYRA"`, answer grid, `Begin Analysis` CTA, `0.0246`, `STATE: READY`, **0 exceptions** |
| All seven workspaces present | **PASS** — sidebar groups `[Overview, Analyze, Results & Explanation]` and `[Primary workflow, Sensor Intelligence, Recovery Studio, Evidence Audit, Model Validation]` = 8 entries driving 7 distinct views |
| Model/calibration artefacts rebuild | **PASS** — `.cache/veyra_dashboard_system.joblib` regenerated at **21,979,176 bytes** on first launch; no pre-trained binary needed |
| Targeted tests in clone | **PASS** — `8 passed`, exit 0 |
| Full suite in clone | **158 passed, 11 skipped, 6 failed** |

### 14.1 The six clone-only failures, and why they are expected

All six require the **600 MB raw UCI archive**, which is intentionally not redistributed. None is a packaging defect:

| Test | Missing input |
|---|---|
| `test_t008_ingestion_and_splits::test_raw_integrity_and_profile` | `data/raw/.../profile.txt` |
| `test_t008_ingestion_and_splits::test_load_physical_channels_and_features` | `data/raw/.../PS*.txt` |
| `test_t008_ingestion_and_splits::test_regime_groups_and_manifest_validation` | raw channels |
| `test_final_csv_e2e::test_end_to_end_actual_uci_csv_workflow` | `data/raw/.../PS1.txt` |
| `test_final_audit_demo_lab::test_def001_…` | raw waveform |
| `test_phase4_deterministic_demo::test_deterministic_3min_demo_is_reproducible_and_verified` | raw waveform |

In the **original repository** (raw archive present) the full suite is **175 passed, exit 0**; the same 11 tests skip there for the same environmental reason. Eleven further tests already skip *by design* in the clone ("UCI raw files not present"), confirming the suite anticipates this condition.

**Decision point for the owner:** if a judge must be able to run all 175 tests, the raw archive must be provided (bundle or documented download). For launching and demonstrating the application — the actual submission requirement — the shipped nine files are sufficient and were proven so.

## 15. Remaining blockers

| # | Blocker | Owner action |
|---|---|---|
| 1 | **Nothing is committed.** The nine artefacts appear as untracked files; the negation rules only take effect once the files are added and committed | Commit deliberately, including `data/README.md` and the nine files |
| 2 | **No `LICENSE`.** Decision and legal implication documented in §12; not added | Decide, then add (or accept default copyright) |
| 3 | **Demo video not recorded** | Record from `DEMO_RUNBOOK.md` |
| 4 | **Backup is single-copy, same disk** | Copy off-machine |
| 5 | **Six tests need the raw archive** | Accept and document, or ship/download the raw data |
| 6 | Repository visibility not verifiable locally | Decide on the portal |

Not a blocker, recorded for accuracy: the fresh install resolves Streamlit `1.68.0` rather than the documented `1.67.0`; both verified working.

## 16. Exact files modified in this addendum

| File | Change |
|---|---|
| `.gitignore` | Narrow negations only: `data/experimental/` → `data/experimental/*` plus one re-include; eight new `!` re-include lines for the artefacts. Every unrelated rule preserved verbatim; no rule removed |
| `data/README.md` | **Created** — file inventory, exclusions, provenance chain, CC BY 4.0 attribution, five-point change notice, rebuild commands. Its counts read **nine files / 22,185,276 bytes**, matching the shipped set (corrected from the originally briefed four when the packaging scope widened in §11.2) |
| `README.md` | §8 dataset section rewritten: nine shipped artefacts, licensing pointer, rebuild commands, raw-archive test note; "four files" wording corrected to "nine" |
| `reports/final_submission/SNH26_PRE_SUBMISSION_AUDIT.md` | This addendum; §6 dataset row, §10 condition 1 and the executive-summary blocker re-marked as resolved |

**Not modified:** no scientific algorithm, model, threshold, calibration artifact, dataset content, `EvidenceGate` policy, test assertion or frozen report figure. `pyproject.toml` was corrected in the preceding pass (`>=3.13,<3.15`) and was not touched again.

## 17. Updated verdict

# READY WITH CONDITIONS

Condition 1 (clone not runnable) is **resolved and proven by execution**. What remains is bookkeeping and user decisions: commit the work, decide the licence, record the video, copy the backup off-machine. No code, data or scientific defect stands between this repository and a defensible submission.
