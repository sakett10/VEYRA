# Phase 0: Repository, Application Architecture & Competition Alignment Audit

**Audit Timestamp:** 2026-12-04  
**Repository:** `C:\Users\saket\Documents\VEYRA` (branch `main`, base commit `d8f71ad` + dark-workstation working tree)  
**Verified Interpreter:** `C:\Python314\python.exe` (`Python 3.14.7`)

---

## 1. Current Baseline Inspected

- **Governance & Audit Docs Read:** `README.md`, `PROJECT_STATE.md`, `TASK_QUEUE.md`, `DECISIONS.md` (`D001`–`D018`), `EXPERIMENT_LOG.md`, `docs/submission/*.md`, `reports/final_audit/*.md`.
- **UI & Code Modules Inspected:** `.streamlit/config.toml`, `dashboard/app.py`, `dashboard/theme.py`, `dashboard/state.py`, `dashboard/charts.py`, `dashboard/views/{overview,sensor_intelligence,recovery_studio,model_validation,evidence_audit,demonstration_lab}.py`, `src/veyra/ra_egcr/pipeline.py`, `src/veyra/product/{explanations,real_data}.py`, `src/veyra/product/ingestion/registry.py`.
- **Browser & Screenshot Baseline Inspected:** `scripts/run_final_competition_browser_verification.mjs`, `reports/final_audit/browser_verification_report.json` (`21/21 PASS`), and fresh dark-navy screenshots in `reports/final_audit/screenshots/`.
- **Automated Test Baseline:** `144 passed, 0 failed, 0 skipped` (`C:\Python314\python.exe -m pytest -v`, `553.15 s`); `ruff check` `0` errors; `run_p34_2c_terminology_audit.py` `PASS` (`0` violations across `48` files, `28/28` historical `reports/p34/` files intact).

---

## 2. Competition Alignment Gate (`SNH-AI-04: SenseFusion` vs `SNH-AI-01: CausalTwin`)

| Assessment Axis | Observed Evidence | Decision |
|---|---|---|
| **Target Challenge Code** | Documented in repo specs (`README.md`, `FINAL_COMPETITION_AUDIT.md`, `P29_SENSEFUSION_COMPLIANCE_MATRIX.md`) as **`SNH-AI-04: SenseFusion`** (*AI for Missing-Sensor Intelligence*). External registration portal receipt is **not stored inside this repository** (flagged transparently for external portal confirmation if needed). | **Aligned (`SNH-AI-04`)** |
| **`CausalTwin` (`SNH-AI-01`) Boundary** | VEYRA does **not** perform structural causal discovery, `do()`-intervention simulation, or counterfactual effect validation. | **Never claimed / explicitly excluded** |
| **Scientific Direction** | Core `RA-EGCR` missing/degraded sensor detection, reliability weighting, cross-modal HGBR reconstruction, split-conformal intervals, and quarantine readmission remain strictly frozen. | **Preserved untouched** |

---

## 3. Existing Application Architecture

- **Presentation Layer (`dashboard/`):** `dashboard/app.py` routes sidebar radio navigation across 5 sections (`Overview`, `Sensor Intelligence`, `Recovery Studio`, `Model Validation`, `Evidence & Audit`) over a dark-navy Streamlit/Plotly workstation (`#0B111E`/`#131C2E`).
- **State & Caching Layer (`dashboard/state.py`):** Signature-keyed `veyra_staged` / `veyra_analysis` session management, bounded `OrderedDict` LRU caches (`MAX_SESSION_CACHE_ENTRIES = 8`), `StaleAnalysisError` export guards, progress callbacks.
- **Ingestion & Explanations (`src/veyra/product/`):** 17-module universal ingestion adapter registry + 7-state `SensorEvidenceState` classifier + observed-vs-inferred explanation/export builders.
- **Frozen Core ML Pipeline (`src/veyra/ra_egcr/`, `intelligence/`, `models/`):** Trained on UCI ID `447` (`14` physical channels, `D012`/`D013`, `random_state = 20261201`).

---

## 4. Audit Findings: Strengths vs. Actionable UI/UX Gaps

### Strengths Already Present
1. Frozen scientific guarantees intact (`0/0/0` split leakage, separated `0.0246` TP / `0.0287` Oracle MAE, `5/14` undercovered conformal sensors dynamically disclosed).
2. True raw-waveform fault perturbation in `Recovery Studio` (`Clipping 13/14`, `Drift 13/14`, `Noise 14/14`).
3. Robust ingestion guards (`20` tested failure cases including duplicate mapping collisions and negative config checks).
4. Zero console/uncaught JS errors and zero horizontal overflow across `1600×1000`–`390×844`.

### Concrete Weaknesses Requiring UI Transformation (Target Work Items)
1. **Color-Only Status Pills & Visual Hierarchy (`Phase 1`):** Current `status_pill()` relies solely on background/border color tints without explicit text-prefix symbols/icons (`✓`, `⚠`, `✕`, `◆`, `○`) and lacks restrained indigo (`#6366F1`) semantic encoding for inferred/analytical evidence vs green observed vs grey unavailable.
2. **Overview Missing Cross-Workspace Drill-Down Links & Provenance/Recovery Widgets (`§2.1`):** Overview answers system health statically and shows critical findings, but lacks clickable navigation buttons jumping directly into `Sensor Intelligence`, `Recovery Studio`, or `Evidence & Audit`, lacks a dedicated Recent Recovery & Gate Decisions block, and lacks an explicit Dataset Provenance card.
3. **Sensor Intelligence Table Clipping & Missing Modality Grouping (`§2.2`):** In baseline screenshot `05_sensor_intelligence_top.png`, the verbose `Coverage` cell (`Present (12 consistent peers across ['flow', ...])`) clipped horizontally on desktop (`st.dataframe` scrolled), sensors lacked a modality filter (`Pressure`, `Electrical`, `Flow`, `Temperature`, `Vibration`) + clean missingness % + degradation status columns, and historical events were not cleanly grouped alongside the 10-point per-sensor drill-down.
4. **Recovery Studio Lacks Explicit STEP A–E Framing, Execution-State Bar & Live `REJECT` Scenario (`§2.3` & `§4`):** Currently uses 1–9 headings and defaults only to single-sensor `PS1 Missing` (an `ACCEPT`/`DEGRADED` outcome); a judge cannot trigger a **real `EvidenceGate = REJECT`** outage inside Recovery Studio with one click, nor see an explicit **`Ready | Running | Completed | Rejected | Failed`** execution state indicator.
5. **Model Validation Lacks Explicit 4-Class Label Distinction Table (`§2.4`):** While synthetic vs. unlabelled UCI is explained in prose, a judge benefits from a crisp 4-row matrix contrasting (1) Synthetic Fault Injection, (2) Native Equipment Condition (`profile.txt`), (3) Independent Field Sensor Ground Truth (*Unavailable*), and (4) External Dataset Validation (*Schema/synthetic Paderborn-window test only*).
6. **Evidence & Audit Lacks Clear `OBSERVED / INFERRED / RECONSTRUCTED / UNAVAILABLE / REJECTED` Ledger Badges (`§2.5`):** Needs a clean human-readable per-sensor classification ledger with explicit color+icon badges so raw JSON expanders are secondary details, not the first wall of text.

---

## 5. Components Touched vs. Strictly Untouched

| Strictly Untouched (Scientific Freeze) | Improved in UI Transformation |
|---|---|
| `src/veyra/ra_egcr/*`, `src/veyra/models/*`, `src/veyra/experimental/*`, `src/veyra/synthetic/*`, `src/veyra/intelligence/*` | `dashboard/theme.py`, `.streamlit/config.toml` |
| `src/veyra/product/{eligibility,explanations,real_data}.py`, `src/veyra/product/ingestion/*` | `dashboard/charts.py`, `dashboard/state.py` (execution-state field only) |
| `data/raw/*`, `data/processed/*`, `data/splits/*`, `data/synthetic/*`, `reports/p34/*`, `reports/p34_2/*` | `dashboard/views/{overview,sensor_intelligence,recovery_studio,model_validation,evidence_audit}.py`, `dashboard/app.py` |
