# VEYRA — Evidence-Gated Multisensor Intelligence Workstation

- **Competition:** SpectoV National Hackathon 2026 — AI Track (**`SNH-AI-04: SenseFusion`** — *AI for Missing-Sensor Intelligence*)
- **Primary Benchmark Dataset:** UCI Condition Monitoring of Hydraulic Systems (Dataset ID `447`, DOI `10.24432/C5CW21`, Licence `CC BY 4.0`)
- **Current Readiness Verdict:** **`READY FOR SUBMISSION (CONDITIONALLY READY RESEARCH PROTOTYPE)`** *(Verified across `168/168` automated `pytest` checks, `10/10` live headless Chrome CDP UI checks across `5` responsive viewports with `0` console/page/network errors, and deterministic 3-minute live demo; not safety-certified for closed-loop industrial actuation)*

---

## 1. What Problem VEYRA Solves

Industrial condition-monitoring systems combine heterogeneous physical sensors (`pressure`, `power`, `flow`, `temperature`, `vibration`). When channels drop out, freeze, drift, clip, bias, or suffer noise bursts, naive pipelines silently substitute corrupted or median guesses and confuse sensor failures with equipment degradation.

**VEYRA** implements **RA-EGCR (Regime-Aware Evidence-Gated Conformal Reconstruction)** inside an offline, dark-navy industrial workstation to:
1. **Detect suspicious or degraded sensor channels** using `182` cross-sensor consistency, cycle summary, and missingness features plus physical variance plausibility guards (`ConsistencyAwareDetector`).
2. **Distinguish sensor corruption from physical equipment degradation** (`JointEquipmentSensorReasoner`).
3. **Partition every channel into a mutually exclusive 7-state evidence model** (`PRESENT_AND_HEALTHY`, `PRESENT_AND_SUSPECT` on `[0.50·τ_c, τ_c)`, `PRESENT_AND_DEGRADED`, `PRESENT_AND_QUARANTINED`, `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`).
4. **Reconstruct eligible unavailable measurements across physical modalities** (`MultiPathwayReconstructor`: HGBR primary + strict cross-modal pathways) only when `>= 8` valid sensors span `>= 3` distinct modalities (`6,419 / 16,384` combinations eligible).
5. **Quantify reconstruction uncertainty via split-conformal intervals** (`RegimeAwareConformalEstimator`, `alpha = 0.10` calibrated strictly on `val_df`) and enforce **abstention** when `EvidenceGate` returns `REJECT`.
6. **Quarantine & validate returning sensors sequentially** (`SequentialRecoveryMonitor`: clean dwell cycles + EWMA residual checks) and attach full observed-vs-inferred provenance to every record and export.

---

## 2. Five-Section Industrial Workstation (`dashboard/app.py`)

Re-engineered for immediate judge comprehension on a high-contrast dark navy/charcoal canvas (`#0B111E` / `#131C2E`, zero external network fonts or remote API dependencies):

1. **Overview (`dashboard/views/overview.py`):** Executive system health strip answering system health, available/degraded/quarantined/recovering sensors, active anomalies, permitted reconstructions, and evidence sufficiency from live state; 7-state distribution chart; universal upload (`CSV`, `TSV`, `TXT`, `DAT`, `JSON`, `JSONL`, XXE-safe `XML`, `Parquet`, `Feather`, `NPY`, `NPZ`, `MAT`, `ZIP`/`TAR`/`GZ`, explicit-schema `.32`), manual entry, verified UCI loaders, duplicate mapping rejection, live progress bars, and raw-sample scan inspector.
2. **Sensor Intelligence (`dashboard/views/sensor_intelligence.py`):** Complete 14-sensor cycle matrix (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`) with interactive per-sensor drill-down revealing time-series history, uncalibrated detector score vs. `tau_c` threshold trajectory, anomaly cycle indices, observed vs. inferred estimates, 90% conformal interval, and provenance.
3. **Recovery Studio (`dashboard/views/recovery_studio.py`):** Transparent 9-step live fault-to-recovery workbench (select sensor -> fault family -> raw UCI waveform perturbation & comparison plot -> feature recomputation -> live `RAEGCRPipeline` inference -> evidence assessment -> `EvidenceGate` permission / abstention -> conformal reconstruction & provenance -> Guided 10-step recovery walkthrough & 4 held-out recovery episode traces) plus a 1-click **Deterministic 3-Minute Demo Mode**.
4. **Model Validation (`dashboard/views/model_validation.py`):** Split integrity (`0/0/0` overlap, train-scale max diff `1.11e-16`), synthetic fault detection metrics with exact denominators, strictly separated observed unlabelled UCI alert rates (never mislabelled as FPR), separated reconstruction comparisons vs. baselines, empirical conformal coverage (dynamically highlighting the 5 undercovered sensors), exhaustive `16,384`-mask eligibility, CPU runtime/memory benchmarks, and honest limitations.
5. **Evidence & Audit (`dashboard/views/evidence_audit.py`):** End-to-end 6-stage decision timeline tracing raw input through coverage, detection, reliability, gating, and provenance; separated equipment diagnosis; execution trace logs; freshness-guarded JSON/CSV exports; and system reference/safety disclosures.

---

## 3. Verified Benchmark Summary (`reports/p34_2/` & `reports/final_audit/`)

All primary benchmarks use the `14` physical UCI channels (`CE`, `CP`, `SE` excluded per `D012`) under the leakage-safe regime-group split (`D013`, `random_state = 20261201`). Sensor-fault labels evaluate **software-injected synthetic faults** (`D004`, `D005`).

| Evaluation Dimension | Population / Denominator | Verified Result | Source |
| :--- | :--- | :--- | :--- |
| **Synthetic Fault Detection** | Held-out `test_df` (`652` injected faults, `10,940` uncorrupted ch.) | Precision `0.9366` (`576/615`), Recall `0.8834` (`576/652`), F1 `0.9092`, Non-Faulty Ch. FAR `0.00356` (`39/10,940`) | `reports/p34_2/p34_2_model_validation_summary.json` |
| **Reconstruction (Detected TP)** | Shared mask `y_true=1 & y_pred=1` (`n = 576`, `0` FN) | **RA-EGCR `0.0246`** vs Ridge `0.0820` (`95%` parent CI `[-0.0718, -0.0434]`) vs Median `0.6238` | `reports/p34_2/metric_audit.json` |
| **Reconstruction (Oracle-Masked)** | Shared mask `y_true=1` (`n = 652`) | **RA-EGCR `0.0287`** vs Ridge `0.0824` (`95%` parent CI `[-0.0683, -0.0408]`) vs Median `0.6400` | `reports/p34_2/metric_audit.json` |
| **Split-Conformal Coverage (`90%`)** | Detected test faults (`n = 615`, TP-only `n = 576`) | Macro `0.9158`, Micro `0.9187` (`565/615`), TP-only `0.9375`; **5/14 undercovered disclosed** (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`) | `reports/p34_2/p34_2_uncertainty_coverage.csv` |
| **Observed Unlabelled UCI Alerts** | Out-of-sample `test` (`348` cyc) / Full (`2,205` cyc) | `5 / 4,872` (`0.00103`) test; `13 / 30,870` (`0.00042`, `84.2%` in-sample) full — not a verified FPR | `reports/p34_2/p34_2_full_dataset_inference_summary.json` |
| **12-Scenario & Deterministic Demo** | Held-out test cycle `384` + `4` held-out recovery episodes | `12 / 12` core scenarios PASS; `Clipping 13/14`, `Drift 13/14`, `Noise 14/14` (misses at `±2.5σ` honestly disclosed) | `reports/final_audit/DEMONSTRATION_MATRIX.md` |
| **CPU Runtime & Memory** | `2,205` cycles (`30,870` provenance records), standard CPU | `0.9984 s` (`0.453 ms/cycle`, `2,209 cyc/s`; `6.68×` provenance speedup); warm startup `1.03 s`; RSS `886.31 MB` / traced `29.99 MB` | `docs/submission/PERFORMANCE_COMPARISON.md` |

---

## 4. Reproducible Verification & Launch Commands

> **Windows Runtime Note:** Verified active interpreter in this repository is `.venv\Scripts\python.exe` (`Python 3.13.14`; system fallback `C:\Python314\python.exe`, `Python 3.14.7`, also verified previously). All verification suites below run cleanly on `.venv\Scripts\python.exe`.

```powershell
# 1. Launch the offline 5-section industrial workstation
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py

# 2. Run complete automated test suite (168/168 tests pass)
.\.venv\Scripts\python.exe -m pytest -q

# 3. Verify deterministic 3-minute live demo script & 12-scenario matrix
.\.venv\Scripts\python.exe scripts/run_deterministic_3min_demo.py
.\.venv\Scripts\python.exe scripts/run_final_audit_demo_matrix.py

# 4. Run code-quality & terminology/historical integrity audits
.\.venv\Scripts\python.exe -m ruff check --ignore E501 src dashboard tests/test_defect_*.py tests/test_phase3_reliability_matrix.py tests/test_phase4_deterministic_demo.py tests/test_final_audit_demo_lab.py tests/test_t021_dashboard_smoke.py tests/test_p34_2_app_state_and_progress.py scripts/run_deterministic_3min_demo.py
.\.venv\Scripts\python.exe scripts/run_p34_2c_terminology_audit.py

# 5. Run live headless Chrome CDP E2E & 5-viewport UI QA (Streamlit on 127.0.0.1:8501)
node scripts/run_ui_transformation_browser_qa.mjs
```

---

## 5. Honest Scope Limitations & Key Competition Documentation

- **Prototype Scope (`D009`) & Synthetic Faults (`D004`):** Not safety-certified for closed-loop industrial control; all labelled sensor-fault evaluations use synthetic perturbations on UCI ID 447.
- **Competition Submission Package (`docs/submission/`):**
  - `docs/submission/PHASE0_REPOSITORY_AND_ALIGNMENT_AUDIT.md` — Repo baseline, `SNH-AI-04: SenseFusion` alignment & architecture diagram
  - `docs/submission/PRESENTATION_OUTLINE.md` — Official 5-section SpectoV AI-track presentation outline & specs
  - `docs/submission/DEMO_SCRIPT.md` — Verified 3-minute live walkthrough synced to `scripts/run_deterministic_3min_demo.py`
  - `docs/submission/SCIENTIFIC_LIMITATIONS.md` & `docs/submission/DATASET_ATTRIBUTION.md`
  - `docs/submission/AI_AND_TOOL_DISCLOSURE.md` — Explicit pre-deadline vs. final-phase attribution & zero-API disclosure
  - `docs/submission/ENGINEERING_AUDIT.md`, `PROBLEM_REGISTER.md`, `ALGORITHM_DESIGN_LOG.md`, `IMPLEMENTATION_LOG.md`, `VERIFICATION_REPORT.md`, `PERFORMANCE_COMPARISON.md`, `RISK_REGISTER.md`, `SUBMISSION_READINESS.md`
- **Audit & Governance Trail:** `DECISIONS.md` (`D001`–`D018`), `PROJECT_STATE.md`, `TASK_QUEUE.md`, `EXPERIMENT_LOG.md`, `reports/final_audit/`.
