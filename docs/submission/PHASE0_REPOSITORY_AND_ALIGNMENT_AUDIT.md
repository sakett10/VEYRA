# Phase 0: Repository and Competition Alignment Audit

**Audit Timestamp:** 2026-12-04  
**Repository:** `C:\Users\saket\Documents\VEYRA` (branch `main`, commit `d8f71ad`)  
**Verified Python Runtime:** `C:\Python314\python.exe` (`Python 3.14.7`, matching `pyproject.toml` `requires-python = ">=3.14,<3.15"`)

---

## 1. Repository Audit (Exact Current Baseline)

All baseline governance, decision, experimental, and verification files were inspected prior to editing:
- `README.md`, `PROJECT_STATE.md`, `TASK_QUEUE.md`, `DECISIONS.md`, `EXPERIMENT_LOG.md`
- `reports/final_audit/FINAL_RELEASE_VERDICT.md`, `reports/final_audit/SYSTEM_AUDIT.md`
- `.agents/orchestration/phases/FINAL_KNOWN_LIMITATIONS.md`, `FINAL_COMPETITION_AUDIT.md`, `P29_SENSEFUSION_COMPLIANCE_MATRIX.md`
- `pyproject.toml`, `.streamlit/config.toml`, `dashboard/app.py`, `dashboard/theme.py`, `dashboard/state.py`, `dashboard/charts.py`, all 6 views under `dashboard/views/`
- Core pipeline `src/veyra/ra_egcr/pipeline.py`, `src/veyra/product/` (`explanations.py`, `real_data.py`, `ingestion/*`, `eligibility.py`), and `33` test modules (`141` passing tests at commit `d8f71ad`).

### Current Verified System State
- **Git Status:** Clean working tree on branch `main` at commit `d8f71ad` (`feat: finalize VEYRA evidence-gated multisensor intelligence system`).
- **Frozen Scientific Core:** `RAEGCRPipeline` (`ConsistencyAwareDetector` 182-feature + variance plausibility guard, `OperatingRegimeEstimator`, `MultiPathwayReconstructor` cross-modal HGBR, `RegimeAwareConformalEstimator` `alpha = 0.10`, `EvidenceGate`, `DynamicReliabilityEstimator`, `JointEquipmentSensorReasoner`, `SequentialRecoveryMonitor`, and 7-state `SensorEvidenceState`).
- **Dataset Integrity:** UCI Hydraulic Systems (ID `447`, DOI `10.24432/C5CW21`, CC BY 4.0) preserved raw under `data/raw/uci_hydraulic_447/`; virtual channels `CE`, `CP`, `SE`, and `profile.txt` excluded (`D012`); leakage-safe regime-group split verified (`0/0/0` group and parent-cycle overlap; train-only scale diff `1.11e-16` / raw `0.0`).
- **Current Dashboard UX Gap:** Existing UI (`dashboard/app.py`) uses a 6-page layout (`Workspace`, `Dataset inspection`, `Analysis results`, `Model validation`, `Demonstration lab`, `Documentation`) styled in a light palette (`#F4F6F9`), mixing operational workflow steps across separate tabs so first-time technical judges must hunt across pages to connect what failed, what evidence supports the verdict, whether reconstruction is permitted, and how recovery unfolds.
- **Ingestion Edge-Case Gap Found During Inspection:** In `src/veyra/product/ingestion/registry.py` + `sensor_mapping.py`, mapping an alias column onto a sensor whose canonical name already exists in the table (or duplicate columns in non-CSV inputs) can produce duplicate column names in `renamed_df`, raising an unhandled `TypeError` in `pd.to_numeric`; negative `expected_hz` or unrecognized `missing_policy` strings are not explicitly rejected with clean validation errors.

---

## 2. Competition Alignment Assessment (`SNH-AI-04: SenseFusion` vs `SNH-AI-01: CausalTwin`)

| Challenge Code & Title | Domain Scope | VEYRA Technical Alignment | Repository Evidence & Honest Boundary |
| :--- | :--- | :--- | :--- |
| **`SNH-AI-04: SenseFusion`** (*AI for Missing-Sensor Intelligence*) | Missing/degraded multisensor detection, dynamic reliability estimation, cross-modal reconstruction, uncertainty quantification, abstention, and recovery readmission. | **DIRECT 100% ALIGNMENT** | Explicitly recorded as VEYRA's target competition track across `README.md`, `FINAL_COMPETITION_AUDIT.md`, `P21_SENSEFUSION_COMPLIANCE.md`, `P29_SENSEFUSION_COMPLIANCE_MATRIX.md`, `docs/submission/ENGINEERING_AUDIT.md`, and `SUBMISSION_READINESS.md` (`11/11` SenseFusion criteria mapped to implemented code and tests). |
| **`SNH-AI-01: CausalTwin`** (*Causal Discovery & Intervention Simulation*) | Structural causal discovery, `do()`-intervention simulation, and counterfactual downstream effect validation. | **NOT ALIGNED / NOT CLAIMED** | VEYRA does **not** perform causal discovery, structural causal graph learning, or intervention validation. It makes **zero** CausalTwin claims anywhere in code or documentation. |

**Registration Transparency Statement:** No external competition portal registration receipt exists inside this repository. Based strictly on verified repository documentation, VEYRA is engineered for **`SNH-AI-04: SenseFusion`** and intentionally avoids unsubstantiated causal-intervention claims.

---

## 3. Existing Architecture Diagram

```mermaid
flowchart LR
    A["Raw Inputs: UCI .txt / CSV / TSV / JSON / Parquet / NPY / MAT / ZIP / Explicit .32 / Manual"] --> B["Universal Ingestion & Scan (src/veyra/product/ingestion/)"]
    B --> C{"Coverage & Modality Gate\n>= 8 sensors AND >= 3 modalities"}
    C -- "Ineligible (<8 or <3)" --> D["INSUFFICIENT_COVERAGE\nHonest Abstention (0 false faults)"]
    C -- "Eligible" --> E["ConsistencyAwareDetector (182 features)\n+ Std Plausibility Guard"]
    E --> F["Mask & Reliability Weighting\n(DynamicReliabilityEstimator)"]
    E --> G["OperatingRegimeEstimator (Cooler 3/20/100%)"]
    F & G --> H["MultiPathwayReconstructor\n(Primary + Strict Cross-Modal HGBR)"]
    H --> I["RegimeAwareConformalEstimator\n(alpha = 0.10, val-calibrated)"]
    I --> J{"EvidenceGate\nACCEPT / DEGRADED / REJECT"}
    J -- "REJECT" --> K["Abstained / Inferred Value Withheld"]
    J -- "ACCEPT / DEGRADED" --> L["Observed-vs-Inferred Fusion\n+ Full Provenance Record"]
    E & F & L --> M["JointEquipmentSensorReasoner &\nSequentialRecoveryMonitor (Dwell + EWMA)"]
    M --> N["Streamlit Workstation UI + Freshness-Guarded JSON/CSV Exports"]
```

---

## 4. Critical Risks

1. **UX / Judge Comprehension Risk (High):** A 6-page light-mode layout fragments the story across `Workspace`, `Dataset inspection`, `Analysis results`, and `Demonstration lab`, requiring judges to click repeatedly to see per-sensor time series + detection score vs. threshold + EvidenceGate + provenance + recovery lifecycle together.
2. **Duplicate-Column & Config Ingestion Edge Cases (Medium):** Mapping collisions (`extra_col -> TS2` when `TS2` already exists) or duplicate non-CSV headers can trigger `TypeError` inside `pd.to_numeric` instead of returning a clean validation error; malformed CLI/API configurations (`expected_hz < 0`, invalid `missing_policy`) need explicit validation errors.
3. **Scientific Integrity Risks (Known, Already Frozen & Disclosed):**
   - Synthetic sensor-fault labels on UCI ID 447 (no native sensor-fault ground truth).
   - `5/14` sensors below `90%` individual split-conformal coverage (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`) due to small validation regime cells (`38/42` with `n_g < 20`).
   - Low recall on `frozen` (`0.5596`) / `clipping` (`0.5575`) across low-variance cycles (`PS4` native-zero exemption) and missed low-contrast `±2.5σ` biases on `PS5`/`PS6`/`TS1–TS4`/`VS1`.
4. **Windows Python Interpreter Constraint (Operational):** Local `.venv` (`Python 3.13.14`) is blocked by Windows Application Control on `pandas._libs.tslibs`; all runs must use `C:\Python314\python.exe` (`3.14.7`).

---

## 5. Prioritised Implementation Plan

1. **Phase 1 — Freeze Scientific Core:** Keep `src/veyra/ra_egcr/*`, `models/*`, `synthetic/*`, `eligibility.py`, `explanations.py`, thresholds, calibration, and `data/raw/` strictly untouched.
2. **Phase 2 — Complete Dashboard UX Redesign (Dark Navy/Charcoal Workstation):** Switch `.streamlit/config.toml` and `dashboard/theme.py` + `charts.py` to high-contrast dark navy/charcoal (`#0B111E` / `#131C2E`), reorganize into the exact **5 primary sections** (`Overview`, `Sensor Intelligence`, `Recovery Studio`, `Model Validation`, `Evidence & Audit`), build interactive per-sensor drill-down (`Sensor Intelligence`), explicit 9-step raw-waveform -> EvidenceGate -> conformal reconstruction -> recovery studio (`Recovery Studio`), and end-to-end decision timeline + guarded exports (`Evidence & Audit`).
3. **Phase 3 — Reliability & Failure Engineering:** Harden duplicate-column collision & config validation in ingestion, and create an automated 20-scenario failure test suite (`tests/test_phase3_reliability_matrix.py`).
4. **Phase 4 — Deterministic 3-Minute Demonstration Engineering:** Build & verify a repeatable 12-step live demonstration pipeline (`scripts/run_deterministic_3min_demo.py` + `tests/test_phase4_deterministic_demo.py` + 1-click walkthrough controller).
5. **Phase 5 — Full Regression & Live Chrome CDP Browser Verification:** Run full `pytest`, ingestion, demo matrix, terminology audit, `ruff`, `git diff --check`, and live Chrome CDP E2E + responsive checks across `1600×1000`..`390×844` with visual screenshot inspection.
6. **Phase 6 — Competition Submission Package:** Synchronize `README.md`, `PROJECT_STATE.md`, `TASK_QUEUE.md`, `DECISIONS.md`, and complete all `docs/submission/` submission artifacts including AI-track metrics, architecture diagram, pre- vs. official-phase provenance timeline, and presentation outline.
