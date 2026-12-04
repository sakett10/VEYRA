# VEYRA — Evidence-Gated Multisensor Intelligence and Recovery

- **Competition:** SpectoV National Hackathon 2026 — AI Track (*SenseFusion: AI for Missing-Sensor Intelligence*)
- **Primary Benchmark Dataset:** UCI Condition Monitoring of Hydraulic Systems (Dataset ID `447`, DOI `10.24432/C5CW21`, Licence `CC BY 4.0`)
- **Current Release Status:** `P34.2 / P35` — **`CONDITIONAL RELEASE`** *(Research Prototype & Interactive Demonstration; not safety-certified for closed-loop industrial control)*

---

## 1. What Problem VEYRA Solves

Industrial condition-monitoring systems rely on heterogeneous physical sensors (pressure, flow, temperature, electrical power, vibration). When one or more sensors drop out, freeze, drift, clip, or become noisy, naive pipelines either silently impute corrupted readings or mistake sensor failures for equipment degradation.

**VEYRA** implements **RA-EGCR (Regime-Aware Evidence-Gated Conformal Reconstruction)** to:
1. **Detect suspicious or degraded sensor channels** using cross-sensor consistency features and physical variance plausibility guards (`182`-feature `ConsistencyAwareDetector`).
2. **Distinguish sensor corruption from equipment degradation** (`JointEquipmentSensorReasoner`).
3. **Classify every channel into a mutually exclusive 7-state evidence model** (`PRESENT_AND_HEALTHY`, `PRESENT_AND_SUSPECT`, `PRESENT_AND_DEGRADED`, `PRESENT_AND_QUARANTINED`, `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`), never counting un-uploaded channels as hardware faults.
4. **Reconstruct eligible unavailable measurements across physical modalities** (`MultiPathwayReconstructor`: primary + strict cross-modal HistGradientBoosting pathways) when `>= 8` valid physical sensors span `>= 3` distinct modalities (`6,419 / 16,384` combinations eligible).
5. **Quantify reconstruction uncertainty with split-conformal intervals** (`RegimeAwareConformalEstimator`, `alpha = 0.10`, calibrated strictly on `val_df`) and enforce **evidence gating** (`ACCEPT` / `DEGRADED` / `REJECT` abstention).
6. **Validate returning sensors before restoring trust** (`SequentialRecoveryMonitor` with quarantine dwell cycles and EWMA residual checks) and attach explicit observed-vs-inferred **provenance** to every output.

---

## 2. Verified Benchmark Results (`reports/p34_2/`)

All primary benchmarks use the `14` physical UCI channels (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`; virtual channels `CE`, `CP`, `SE` excluded per `D012`) under the leakage-safe regime-group split (`D013`: `0` group overlap, `0` parent-cycle overlap, train-only scale audit `max_diff = 1.11e-16` / raw `0.0`). Labelled sensor-fault benchmarks use **software-injected synthetic sensor failures** on held-out `test_df` (`n = 828` rows, `348` parent cycles; `D004`/`D005`).

| Evaluation Dimension | Metric / Population | Verified Result | Source |
| :--- | :--- | :--- | :--- |
| **Synthetic Fault Detection** | Held-out `test_df` (`652` true faults, `10,940` uncorrupted) | Precision `0.9366` (`576/615`), Recall `0.8834` (`576/652`), F1 `0.9092`, Non-Faulty FAR `0.00356` (`39/10,940`) | `reports/p34_2/p34_2_model_validation_summary.json` |
| **Reconstruction (Detected TP)** | Shared mask `y_true=1 & y_pred=1` (`n = 576`, `0` FN) | **RA-EGCR `0.0246`** vs Ridge `0.0820` (parent-cycle 95% CI `[-0.0718, -0.0434]`) vs Median `0.6238` | `reports/p34_2/metric_audit.json` |
| **Reconstruction (Oracle-Masked)** | Shared mask `y_true=1` (`n = 652`) | **RA-EGCR `0.0287`** vs Ridge `0.0824` (parent-cycle 95% CI `[-0.0683, -0.0408]`) vs Median `0.6400` | `reports/p34_2/metric_audit.json` |
| **Split-Conformal Coverage (`90%` nominal)** | Detected test faults (`n = 615`, TP-only `n = 576`) | Macro `0.9158`, Micro pooled `0.9187` (`565/615`), TP-only `0.9375` (`540/576`); **5/14 sensors below `90%` disclosed** (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`) | `reports/p34_2/p34_2_uncertainty_coverage.csv` |
| **Observed Unlabelled UCI Alerts** | Held-out `test` (`348` cycles) / Full (`2,205` cycles) | `5 / 4,872` (`0.00103`) out-of-sample; `13 / 30,870` (`0.00042`) full dataset (no native sensor-fault ground truth) | `reports/p34_2/p34_2_full_dataset_inference_summary.json` |
| **Full-Dataset Inference Speed** | `2,205` cycles (`30,870` provenance records, CPU) | `0.998 s` (`0.453 ms/cycle`, `2,209 cycles/sec`; `6.68×` provenance speedup in P35) | `docs/submission/PERFORMANCE_COMPARISON.md` |

---

## 3. Six-Page Interactive Dashboard (`dashboard/app.py`)

1. **Workspace:** Universal multi-format upload (`CSV`, `TSV`, `TXT`, `DAT`, `JSON`, `JSONL`, XXE-safe `XML`, `Parquet`, `Feather`, `NPY`, `NPZ`, `MAT`, `ZIP`/`TAR`/`GZ`, explicit-schema `.32`), manual input, UCI sample loader, Step 2 column mapping with duplicate rejection, live ingestion & analysis progress bars, and signature-keyed stale-analysis invalidation.
2. **Dataset inspection:** Full raw-sample scan statistics, per-channel profiles, representative waveforms, and severity-ordered data-quality findings.
3. **Analysis results:** Result validity & evidence sufficiency cards, 7-state per-sensor overview, reliability & uncertainty visuals, per-sensor explanations/provenance, and freshness-guarded JSON/CSV exports.
4. **Model validation:** Leakage & train-scale audits, confusion matrix, fault-family breakdown, separated TP/Oracle reconstruction benchmarks, and honest per-sensor conformal coverage disclosure.
5. **Demonstration lab:** Strictly isolated synthetic fault demonstrations (10-step walkthrough, controlled single-sensor fault injection, and sequential recovery lifecycle).
6. **Documentation:** Workflow, binary `.32` policy, 7-state evidence model, metric definitions & denominators, and safety scope notice.

---

## 4. Reproducible Setup, Verification & Launch

> **Windows Runtime Note:** Verified interpreter is `C:\Python314\python.exe` (`Python 3.14.7`, matching `pyproject.toml` `requires-python = ">=3.14,<3.15"`). On Windows hosts with Application Control blocking older `.venv` binaries, invoke `C:\Python314\python.exe` directly.

```powershell
# 1. Launch the interactive 6-page dashboard
C:\Python314\python.exe -m streamlit run dashboard/app.py

# 2. Run the full automated test suite (141 tests)
C:\Python314\python.exe -m pytest -v

# 3. Run code-quality linter
C:\Python314\python.exe -m ruff check --ignore E501 src dashboard tests/test_p34_2_*.py tests/test_p35_algorithmic_optimizations.py tests/test_final_audit_demo_lab.py

# 4. Run P34.2 clean model validation & terminology audit scripts
C:\Python314\python.exe scripts/run_p34_2a_metric_audit.py
C:\Python314\python.exe scripts/run_p34_2c_terminology_audit.py

# 5. Re-run live headless Chrome CDP end-to-end verification (with Streamlit running on 127.0.0.1:8501)
node scripts/run_p34_2_browser_verification.mjs
```

---

## 5. Honest Scope Limitations & Safety Notice

- **Research Prototype Only:** VEYRA is a hackathon research prototype developed on the UCI Hydraulic Systems dataset (ID `447`). It is **not** safety-certified for closed-loop or production industrial control (`D009`).
- **Synthetic Sensor-Fault Evaluation:** All labelled sensor-fault detection, reconstruction, and coverage metrics evaluate controlled software-injected faults (`D004`), not naturally occurring labelled field sensor failures.
- **Individual Sensor Undercoverage:** `5 / 14` channels (`VS1`, `EPS1`, `TS2`, `FS2`, `PS2`) fall below the `90%` nominal split-conformal coverage target on held-out `test_df` due to small per-regime calibration cells (`38/42` cells with `n_g < 20`) and cross-group shift on `VS1`; all 5 are dynamically disclosed in UI warnings and reports.
- **Optional Formats:** Excel (`.xlsx`/`.xls`) requires `openpyxl`/`xlrd` and HDF5 (`.h5`/`.hdf5`) requires `h5py` (not installed by default; clean dependency messages are returned when absent).

---

## 6. Key Project & Submission Documentation

- **Submission Package (`docs/submission/`):**
  - `docs/submission/ENGINEERING_AUDIT.md` — Multidisciplinary architecture, scientific, algorithmic & UX audit
  - `docs/submission/PROBLEM_REGISTER.md` — Prioritised P0/P1/P2 problem register with Priority Scores
  - `docs/submission/ALGORITHM_DESIGN_LOG.md` — Formal DSA problem definitions, data structures, Big-O complexity & alternatives
  - `docs/submission/IMPLEMENTATION_LOG.md` — Traceable implementation record
  - `docs/submission/VERIFICATION_REPORT.md` — Full automated test, lint, browser, and hostile review results
  - `docs/submission/PERFORMANCE_COMPARISON.md` — Measured before/after runtime, memory & baseline comparisons
  - `docs/submission/RISK_REGISTER.md` — Scientific, operational, and competition-compliance risks
  - `docs/submission/SUBMISSION_READINESS.md` — Final acceptance criteria matrix & 3-minute live demo runbook
- **Governance & Audit Trail:** `AGENTS.md`, `PROJECT_STATE.md`, `TASK_QUEUE.md`, `DECISIONS.md`, `EXPERIMENT_LOG.md`, `.agents/orchestration/phases/P34_2_REMEDIATION_REPORT.md`, `.agents/orchestration/phases/P34_2_RELEASE_VERDICT.md`, `reports/p34_2/`.
