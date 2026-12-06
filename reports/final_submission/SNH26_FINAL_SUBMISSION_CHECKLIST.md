# SNH'26 — Final Submission Checklist (Status Board)

**Deadline:** 6 December 2026
**Audited:** 2026-12-05 (final pre-submission pass)
**Rule applied:** a box is ticked only where evidence exists in the repository or was produced by a command in this session.

Legend — **DONE** · **PENDING (user)** · **BLOCKED** · **N/A**

---

## A. Repository security

| # | Item | Status | Evidence |
|---|---|---|---|
| A1 | No credentials, API keys, tokens, or passwords in the tree | **DONE** | Pattern scan over the whole tree (excluding `.git`, `.venv`, caches) returned two files, both benign keywords: `GSD-STYLE.md` (the word "password" in a style rule) and `tests/test_universal_ingestion.py` (a `passwd` field inside an XXE regression fixture). No values present. |
| A2 | No `.env` / `.pem` / `.key` / private-key files present | **DONE** | `find` over the tree returned none; `.gitignore` blocks `.env` and `.env.*` |
| A3 | No tracked file matching credential patterns | **DONE** | `git ls-files` filtered for `.env`, `credential`, `secret`, `.pem`, `.key`, `token` → no results |
| A4 | Virtual environment not committed | **DONE** | `.venv/` in `.gitignore`; 661 MB present locally, untracked |
| A5 | Telemetry disabled (offline claim is true) | **DONE** | `.streamlit/config.toml` → `[browser] gatherUsageStats = false` |
| A6 | Secrets passed to the app via environment | **N/A** | The application requires no credentials to run |

## B. Backup verification

| # | Item | Status | Evidence |
|---|---|---|---|
| B1 | Timestamped backup exists outside the repository | **DONE** | `C:\Users\saket\Documents\VEYRA_BACKUP_20261206_0006` |
| B2 | Backup size and completeness | **DONE** | `724 MB`, `1,507` files — count matches the source tree exactly (excluding `.venv` and caches) |
| B3 | Source, data, artifacts, docs, reports, screenshots, config | **DONE** | Spot-checked present: `data/processed/cycle_features_14ch.csv`, `.cache/veyra_dashboard_system.joblib` (21.5 MB), `data/raw/.../PS1.txt`, `src/veyra/ra_egcr/gating.py`, `pyproject.toml`, `01_overview_initial.png` |
| B4 | Backup is byte-faithful | **DONE** | MD5 of `cycle_features_14ch.csv` and `dashboard/app.py` identical in source and backup |
| B5 | Git history included (staged/unstaged state recoverable) | **DONE** | `.git/` copied (52 MB) |
| B6 | Second copy off-machine | **PENDING (user)** | Only one local copy exists; copy to external media or cloud before the deadline |

## C. Documentation completeness

| # | Item | Status | Evidence |
|---|---|---|---|
| C1 | `README.md` — 13 sections, install, run, results, limitations | **DONE** | Reviewed; dataset prerequisite and install corrections added this pass |
| C2 | `docs/ARCHITECTURE.md` — system + workflow diagrams, module inventory | **DONE** | Reviewed; claims map to file paths |
| C3 | `docs/submission/DEMO_RUNBOOK.md` — timed 4–6 min script | **DONE** | Reviewed; troubleshooting section expanded this pass |
| C4 | `docs/submission/AI_AND_TOOL_DISCLOSURE.md` | **DONE** | Updated with the Freebuff/Codebuff sprint disclosure |
| C5 | `docs/submission/SCIENTIFIC_LIMITATIONS.md` — per-channel coverage with `n` and CIs | **DONE** | Reviewed; `VS1` established, four channels point-estimate only |
| C6 | `reports/final_submission/SNH26_SUBMISSION_CONTENT.md` | **DONE** | Created this pass; portal copy for all 16 fields |
| C7 | `reports/final_submission/SNH26_PRE_SUBMISSION_AUDIT.md` | **DONE** | Created this pass |
| C8 | `reports/final_submission/SNH26_FINAL_READINESS_REPORT.md` | **DONE** | Exists from the prior pass |

## D. Public GitHub accessibility

| # | Item | Status | Evidence |
|---|---|---|---|
| D1 | Commit of the current working tree | **PENDING (user)** | 28 staged / 33 unstaged / 104 untracked remain uncommitted — deliberate, no approval was given to commit |
| D2 | Repository public / visibility decision | **PENDING (user)** | Cannot be verified from the local repository |
| D3 | Licence decision | **PENDING (user)** | No `LICENSE` file in the tree; dataset is CC BY 4.0 and must be attributed |
| D4 | Repository runs from a clean clone | **BLOCKED** | Dataset is gitignored; `dashboard/state.py` raises `FileNotFoundError` without four artefacts. Mitigation documented (bundle or rebuild) — see audit §6 |
| D5 | No file exceeds GitHub's 100 MB hard limit | **DONE** | Largest excluded file is `PS1.txt` at 91.4 MB (untracked, gitignored). Largest *tracked* content is well under the limit |

## E. Demo video

| # | Item | Status | Evidence |
|---|---|---|---|
| E1 | Video recorded | **PENDING (user)** | To be recorded by the owner |
| E2 | Video uploaded and link in the form | **PENDING (user)** | Placeholder in `SNH26_SUBMISSION_CONTENT.md` §16 |
| E3 | Script and verified values available for the recording | **DONE** | `DEMO_RUNBOOK.md` §1–§5 |

## F. Audio and screen readability

| # | Item | Status | Evidence |
|---|---|---|---|
| F1 | UI legible at 1920×1080 and 1366×768 | **DONE** | Browser QA: 10/10 checks across 6 viewports, 24 route×viewport layout checks, 0 overflow, 0 overlap |
| F2 | Status conveyed by colour **and** symbol **and** text | **DONE** | Semantic pills (`STATE: READY`, `DEGRADED`, `REJECT`); not colour-only |
| F3 | No external fonts (consistent rendering on a judge's machine) | **DONE** | System sans-serif only; no webfont requests |
| F4 | Recording audio checked for clarity | **PENDING (user)** | Requires the actual recording |

## G. Successful reconstruction scenario

| # | Item | Status | Evidence |
|---|---|---|---|
| G1 | Scenario A reproducible in the app | **DONE** | Preset `Deterministic 3-Min Demo (PS1 Missing → Permitted)`; verified in browser QA (`recovery_studio_completed`) |
| G2 | Supporting sensors available (13 donors) | **DONE** | Verified value |
| G3 | Reconstruction permitted, interval shown | **DONE** | `172.902` vs truth `172.836`, interval `[170.795, 175.009]` |
| G4 | Provenance shown | **DONE** | `INFERRED`, never `OBSERVED` |
| G5 | Correct EvidenceGate status | **DONE** | **`DEGRADED`** — stated in the runbook so it is not misquoted as `ACCEPT` |

## H. Severe outage rejection scenario

| # | Item | Status | Evidence |
|---|---|---|---|
| H1 | Scenario B reproducible | **DONE** | Preset `Severe Multi-Sensor Outage (Trigger EvidenceGate REJECT)`; verified in browser QA (`recovery_studio_evidence_gate_reject`) |
| H2 | PS1 + seven peers unavailable | **DONE** | 9 flagged channels |
| H3 | Only five healthy donors remain | **DONE** | 5 donors |
| H4 | No value fabricated | **DONE** | Value and interval are `None` on `REJECT` |
| H5 | Rejection reason visible | **DONE** | *"Only 5/13 healthy neighbors (<8 required)"* |

## I. Screenshot availability

| # | Item | Status | Evidence |
|---|---|---|---|
| I1 | Overview at 1920×1080 from current source | **DONE** | `reports/ui_transformation/screenshots/01_overview_initial.png` |
| I2 | Recovery Studio — permitted reconstruction | **DONE** | `03_recovery_studio_completed.png` |
| I3 | Recovery Studio — rejection | **DONE** | `04_recovery_studio_rejected.png` |
| I4 | Tablet and mobile | **DONE** | `08_responsive_768x1024_overview.png`, `08_responsive_390x844_overview.png`, `09_responsive_390x844_recovery.png` |
| I5 | Screenshots match the current build | **DONE** | Regenerated 2026-12-05 from the running app on port 8504 |

## J. Third-party disclosures

| # | Item | Status | Evidence |
|---|---|---|---|
| J1 | Dataset, DOI and licence attributed | **DONE** | UCI 447, `10.24432/C5CW21`, CC BY 4.0 — README §10, content doc §10 |
| J2 | Libraries listed | **DONE** | Content doc §12 |
| J3 | No third-party services used | **DONE** | Content doc §12; no telemetry, no network calls |
| J4 | AI coding assistance disclosed with timeline | **DONE** | Content doc §11 with commit evidence |

## K. Submission form completeness

| # | Item | Status | Evidence |
|---|---|---|---|
| K1 | All 16 required fields drafted | **DONE** | `SNH26_SUBMISSION_CONTENT.md` |
| K2 | Title uses the mandated wording | **DONE** | "VEYRA: Evidence-Guided Multisensor Reliability and Recovery for Industrial Condition Monitoring" |
| K3 | No fabricated metrics in the copy | **DONE** | Every figure traced to `reports/p34_2/` or `reports/final_audit/` |
| K4 | Repository and video URLs inserted | **PENDING (user)** | Placeholders remain by design |

## L. Deadline verification

| # | Item | Status | Evidence |
|---|---|---|---|
| L1 | Deadline known and recorded | **DONE** | 6 December 2026 |
| L2 | Submission submitted before the deadline | **PENDING (user)** | Not yet submitted |
| L3 | Confirmation received | **PENDING (user)** | — |

## M. Final submission confirmation

| # | Item | Status |
|---|---|---|
| M1 | Code frozen and backed up | **DONE** |
| M2 | Documents consistent | **DONE** |
| M3 | Demonstration rehearsed end-to-end by the owner | **PENDING (user)** |
| M4 | Submission receipt retained | **PENDING (user)** |

---

### The four things that actually block a clean submission

1. **The dataset is not in the repository** (`data/` is gitignored) — a judge cloning it gets a `FileNotFoundError`. Ship the bundle or state where it lives.
2. **Nothing is committed.** The whole sprint lives in the working tree.
3. **No demo video yet.**
4. **Only one backup copy exists**, on the same disk.

Everything else on this board is green.
