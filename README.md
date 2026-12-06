# VEYRA — Evidence-Gated Multisensor Intelligence Workstation

**Competition:** SpectoV National Hackathon 2026 — AI Track, `SNH-AI-04: SenseFusion` (*AI for Missing-Sensor Intelligence*)
**Status:** Offline research prototype. **Not** safety-certified for closed-loop industrial actuation (`D009`).
**Verdict:** Ready for submission and independent evaluation, with the limitations in §12 disclosed in-app as well as here.

---

## 1. Project introduction

VEYRA is a local, offline workstation for industrial condition monitoring. It detects unreliable sensor channels, reconstructs them from independent physical modalities, quantifies the uncertainty of each inferred value, and — critically — **refuses to publish a reconstruction when the evidence does not support it**.

The system implements **RA-EGCR** (Regime-Aware Evidence-Gated Conformal Reconstruction): consistency-aware detection, an explicit evidence model, cross-modal reconstruction, split-conformal uncertainty, an `EvidenceGate` admission policy, and sequential sensor recovery.

Everything runs on one machine with no external services, no paid APIs, and no network calls at runtime.

---

## 2. Problem statement

Condition-monitoring pipelines ingest heterogeneous sensors — pressure, power, flow, temperature, vibration. Sensors drop out, freeze, drift, clip, bias, and suffer noise bursts.

Two failures follow, and the second is worse than the first:

1. **The pipeline does not notice.** A frozen channel looks like a stable one.
2. **The pipeline guesses.** A median, a forward fill, or an interpolation silently substitutes a number. Downstream diagnosis, dashboards, and exports then carry fabricated data that is indistinguishable from measurement.

Most systems optimise for "always return a value". VEYRA optimises for **returning a value that deserves to exist**, and for making refusal explicit, reasoned, and auditable.

---

## 3. Target users

| User | What they need from VEYRA |
|---|---|
| Reliability / condition-monitoring engineer | Know which channels are trustworthy this cycle, and why |
| Controls or automation engineer | Understand what entered the loop and whether it was measured or inferred |
| Data / ML engineer maintaining the model | Reproduce every metric, see the honest failure modes |
| Auditor, safety reviewer, or judge | Trace any conclusion to raw input, gate decision, and provenance |

VEYRA is a **decision-support and audit** tool. It does not drive actuators.

---

## 4. Proposed solution

Six mechanisms, each with a corresponding guard:

1. **Detect** — `182` cross-sensor consistency, cycle-summary, and missingness features score every channel against a per-sensor calibrated threshold `τ_c`, with physical zero-variance guards.
2. **Separate** — sensor health and equipment health are distinct problems (`D005`): a broken sensor is not a broken machine.
3. **Classify** — every channel lands in exactly one of seven mutually exclusive evidence states (`PRESENT_AND_HEALTHY`, `PRESENT_AND_SUSPECT`, `PRESENT_AND_DEGRADED`, `PRESENT_AND_QUARANTINED`, `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`).
4. **Reconstruct** — a multi-pathway model (primary HGBR + strict cross-modal pathway) estimates the channel from peers, never from itself.
5. **Quantify** — a regime-aware split-conformal estimator produces a `90%` interval calibrated on validation data only.
6. **Gate** — `EvidenceGate` publishes the value, labels it `DEGRADED`, or rejects it outright. On `REJECT` the value and interval are `None`; the median fallback is tracked separately and blocks a `SUPPORTED` decision.

A seventh mechanism closes the loop: **sequential recovery** quarantines returning sensors until they agree with healthy peers for a dwell period.

---

## 5. Key features

- **Seven workspace UI**, dark industrial design system with semantic colour (green healthy / amber degraded / red rejected / neutral unavailable) and status pills that pair colour with a symbol and text label.
- **Evidence-gated abstention** — the headline capability; on a 9-of-14-sensor outage VEYRA returns no value at all with a stated donor shortfall.
- **Complete provenance** — `OBSERVED` / `INFERRED` / `RECONSTRUCTED` / `UNAVAILABLE` / `REJECTED` on every record and export.
- **Guarded exports** — JSON/CSV exports are blocked when inputs changed after an analysis (signature-keyed freshness).
- **Universal ingestion** — CSV, TSV, TXT, DAT, JSON, JSONL, XXE-safe XML, Parquet, Feather, NPY/NPZ, MAT, ZIP/TAR/GZ, and explicit-schema headerless `.32` UCI files.
- **Live demonstration studio** — raw-waveform fault injection, pipeline execution, gate decision, and recovery traces on held-out cycles.
- **Reproducible science** — fixed seeds, leakage-safe regime-group splits, separated evaluation populations, cluster-bootstrap confidence intervals.

---

## 6. Technical architecture

Full detail, module inventory, and diagrams: **[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)**.

```mermaid
flowchart LR
    A["Ingestion<br/>14 channels"] --> B["Features<br/>98 summary + 56 missingness = 182"]
    B --> C["Detection<br/>ConsistencyAwareDetector + τ_c"]
    C --> D["Evidence model<br/>7 states"]
    D --> E["Reconstruction<br/>primary + cross-modal"]
    E --> F["Conformal<br/>90% interval, α=0.10"]
    F --> G{"EvidenceGate"}
    G -->|ACCEPT| H["Value published<br/>provenance INFERRED"]
    G -->|DEGRADED| H
    G -->|REJECT| I["No value, no interval<br/>explicit reason"]
    H --> J["Recovery monitor<br/>dwell + EWMA"]
    I --> J
    J --> K["Dashboard / exports<br/>freshness-guarded"]
```

Coverage is checked **before** reconstruction: `>= 8` healthy sensors spanning `>= 3` physical modalities (`6,419 / 16,384` mask combinations eligible).

---

## 7. Technology stack

| Component | Version (verified in `.venv`) |
|---|---|
| Python | `3.13.14` |
| Streamlit | `1.67.0` |
| NumPy | `2.5.5` |
| pandas | `3.1.2` |
| scikit-learn | `1.9.1` |
| SciPy | `1.18.1` |
| Plotly | `7.2.0` |
| joblib | `1.6.0` |
| PyArrow | `26.0.1` |

**No** cloud services, hosted inference, paid APIs, external fonts, or telemetry (Streamlit usage stats disabled in `.streamlit/config.toml`). Optional format extras (`openpyxl`/`xlrd` for `.xlsx`, `h5py` for HDF5) degrade gracefully with an actionable notice when absent.

---

## 8. Installation

```powershell
# Windows, from the repository root
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

All published results were produced in a local `.venv` on **`Python 3.13.14`**. The virtual environment is **not** committed — `.venv/` is gitignored — so it must be recreated with the commands above. `pyproject.toml` accepts `>=3.13,<3.15`; the suite was executed on `3.13.14`.

### Dataset: included, no manual restoration required

Nine derived artefacts (22.2 MB total) are **shipped in this repository**, so a fresh clone launches in the same configuration that produced the published metrics, with no extra steps:

| Artifact | Size | Role |
|---|---:|---|
| `data/processed/cycle_features_14ch.csv` | 3.2 MB | 98 cycle-summary features × 2,205 cycles |
| `data/processed/cycle_features_metadata.json` | 2.6 KB | Feature-column inventory |
| `data/synthetic/synthetic_benchmark_14ch.csv` | 6.5 MB | Frozen synthetic fault benchmark |
| `data/synthetic/synthetic_metadata.csv` | 746 KB | Per-row fault-injection provenance |
| `data/synthetic/channel_scales_train.json` | 420 B | Train-only channel scales for normalised error |
| `data/synthetic/recovery_episodes.csv` | 189 KB | Sequential recovery episodes |
| `data/experimental/missingness_aware_benchmark_154f.csv` | 7.4 MB | 154-feature benchmark — the configuration the published figures describe |
| `data/splits/uci_hydraulic_split_manifest.csv` | 4.1 MB | Split assignment — the artefact the leakage audit verifies |
| `data/splits/manifest_metadata.json` | 821 B | Split seed, purge margin, upstream hashes |

These paths are force-included by narrow negation rules in `.gitignore`. Everything else under `data/` remains ignored — the ~600 MB raw UCI archive, the benign-missingness variant and the fitted-model `.cache`.

**Tests that need the raw archive.** Ten tests verify raw-file integrity, regenerate splits, or re-run fault injection from the original waveforms. They require `data/raw/uci_hydraulic_447/` (public, ~600 MB, not redistributed here) and are designed to skip or fail loudly without it. The dashboard, the scientific artefacts and the remaining 165 tests run from the shipped files alone.

**Attribution and licence (CC BY 4.0).** All nine files are derived from UCI ID `447` (*Condition Monitoring of Hydraulic Systems*, Helwig, Pignanelli & Schütze 2015, DOI `10.24432/C5CW21`, CC BY 4.0). The full attribution, the required "indicate changes" notice, and what is and is not included are documented in **[`data/README.md`](data/README.md)**.

The fitted pipeline is rebuilt automatically on first launch and cached at `.cache/veyra_dashboard_system.joblib`; no pre-trained binary is required. If any of these files is ever missing, the app stops with an explicit `FileNotFoundError` naming it.

**Optional: rebuild every artefact from upstream.** Requires the raw UCI archive (not distributed here):

```powershell
# 1. Download UCI ID 447 (CC BY 4.0) and extract the 17 channel files + profile.txt to
#    data/raw/uci_hydraulic_447/extracted/  (raw integrity is checksum-verified)
# 2. Build the split manifest and the processed feature matrix
.\.venv\Scripts\python.exe scripts/build_data_foundation.py
# 3. Build the synthetic benchmark, channel scales and recovery episodes
.\.venv\Scripts\python.exe scripts/generate_synthetic_datasets.py
```

Both scripts are deterministic (`SPLIT_SEED`, `BASE_FAULT_SEED`) and must run in that order; step 3 consumes the split manifest produced by step 2.

---

## 9. Execution

```powershell
# Launch the workstation (offline, single host)
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
# then open http://127.0.0.1:8501
```

**If the app is already running, restart it after pulling code changes.** Streamlit caches imported view modules, so an old tab can keep serving pre-edit UI.

Reproduce every published number:

```powershell
# Full test suite
.\.venv\Scripts\python.exe -m pytest -q

# Deterministic 3-minute demo + 12-scenario validation matrix
.\.venv\Scripts\python.exe scripts/run_deterministic_3min_demo.py
.\.venv\Scripts\python.exe scripts/run_final_audit_demo_matrix.py

# Lint (documented command)
.\.venv\Scripts\python.exe -m ruff check --ignore E501 src dashboard tests/test_defect_*.py tests/test_phase3_reliability_matrix.py tests/test_phase4_deterministic_demo.py tests/test_final_audit_demo_lab.py tests/test_t021_dashboard_smoke.py tests/test_p34_2_app_state_and_progress.py scripts/run_deterministic_3min_demo.py

# Live headless-Chrome browser QA (needs Streamlit running + Chrome on CDP 9222)
$env:VEYRA_APP_URL="http://127.0.0.1:8501"; node scripts/run_ui_transformation_browser_qa.mjs
```

---

## 10. Dataset and model information

**Dataset.** UCI *Condition Monitoring of Hydraulic Systems* (ID `447`, DOI `10.24432/C5CW21`, CC BY 4.0): `2,205` sixty-second cycles, `17` raw channels, `96,314,400` finite values.

- The primary benchmark uses the **`14` physical channels** (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`). Derived channels `CE`, `CP`, `SE` are excluded to prevent circular leakage (`D012`).
- `profile.txt` provides **equipment-condition labels only** — there are **no native sensor-fault labels**. All labelled sensor-fault metrics therefore use controlled synthetic injections (`D004`), disclosed in-app and in every report.
- Splits are leakage-safe regime-group holdouts (`39` contiguous groups; `1,500 / 357 / 348` cycles) with zero cycle overlap between assignments (`D013`).

**Models.** `ConsistencyAwareDetector` (HistGradientBoostingClassifier), `MultiPathwayReconstructor` (HistGradientBoostingRegressor primary + cross-modal pathway), `RegimeAwareConformalEstimator` (split conformal, `α = 0.10`, validation-calibrated), `ReliabilityConditionDiagnoser` (HistGradientBoostingClassifier), and `SequentialRecoveryMonitor` (dwell + EWMA). Baselines: `CrossSensorRidgeReconstructor`, `MedianImputerReconstructor`.

No standalone frozen joblib ships in this repository; the pipeline is reconstructed from the frozen raw data by `dashboard.state.load_veyra_system()` and cached at `.cache/veyra_dashboard_system.joblib`.

---

## 11. Experimental results

All figures below are produced by the scripts in §9 and stored under `reports/p34_2/` and `reports/final_audit/`. Reconstruction error is normalised (`|truth − prediction| / channel_scale`).

| Dimension | Population | Result | Source |
|---|---|---|---|
| Synthetic fault detection | Held-out `test_df` (`652` faults, `10,940` uncorrupted cells) | Precision `0.9366` (`576/615`), Recall `0.8834` (`576/652`), F1 `0.9092`, non-faulty-channel FAR `0.00356` (`39/10,940`) | `p34_2_model_validation_summary.json` |
| Reconstruction, detected TP | `y_true=1 & y_pred=1`, `n = 576` | **RA-EGCR `0.0246`** vs Ridge `0.0820` (parent CI `[-0.0718, -0.0434]`) vs Median `0.6238` | `metric_audit.json` |
| Reconstruction, oracle-masked | `y_true=1`, `n = 652` | **RA-EGCR `0.0287`** vs Ridge `0.0824` (CI `[-0.0683, -0.0408]`) vs Median `0.6400` | `metric_audit.json` |
| Conformal coverage (`90%`) | Detected faults `n = 615` | Macro `0.9158`, micro `0.9187` (`565/615`), TP-only `0.9375`; **5/14 below nominal on point estimate** | `p34_2_uncertainty_coverage.csv` |
| Observed UCI alerts | Held-out `test`, `348` cycles | `5 / 4,872` (`0.00103`) — an **observed alert rate**, never called a false-positive rate | `p34_2_full_dataset_inference_summary.json` |
| Scenario validation | Held-out cycle `384` + 4 recovery episodes | `12 / 12` PASS; `Clipping 13/14`, `Drift 13/14`, `Noise 14/14` (misses disclosed) | `DEMONSTRATION_MATRIX.md` |
| Eligibility | All `16,384` channel masks | `6,419` eligible (`>= 8` sensors and `>= 3` modalities) | `p34_2` eligibility audit |

Independent verification performed during the audit: a cold refit reproduced every calibration artifact bit-identically; the reconstruction MAE was recomputed from raw data with an independent implementation (delta `0.0` on both populations); the bootstrap CI reproduced exactly.

**Runtime (reported, not re-measured here):** `0.9984 s` for `2,205` cycles on CPU, RSS `886.31 MB` — see `docs/submission/PERFORMANCE_COMPARISON.md`.

---

## 12. Known limitations

Full detail: **[`docs/submission/SCIENTIFIC_LIMITATIONS.md`](docs/submission/SCIENTIFIC_LIMITATIONS.md)**.

1. **Synthetic sensor-fault labels.** UCI ID 447 has no native sensor-fault ground truth. Every labelled sensor-fault metric evaluates software-injected faults (`D004`), and is labelled as such in-app.
2. **Conformal coverage is not universally 90%.** `VS1` is statistically undercovered: `0.6667` (`n = 36`, Wilson `95%` CI `[0.503, 0.798]`, exact binomial `p = 0.0001`). `EPS1` (`0.8409`, `n=44`), `TS2` (`0.8571`, `n=42`), `FS2` (`0.8689`, `n=61`) and `PS2` (`0.8824`, `n=34`) fall below nominal on point estimate, but their intervals contain `0.90` — they are **not** statistically distinguishable from nominal at these sample sizes. Quantiles were not retuned on `test_df`.
3. **Uncalibrated scores.** Detector anomaly scores and reliability weights lie in `[0,1]` but are not probabilities. Reliability is a heuristic weighting, not a posterior.
4. **Coordinated corruption.** `EvidenceGate` assumes a non-colluding majority of peer sensors; a coordinated unflagged multi-peer swap can evade per-channel detectors.
5. **Singleton modalities.** `EPS1` and `VS1` have no same-modality peer, so their inference is cross-modal only.
6. **Not safety-certified.** `D009`: no `IEC 61508` / `ISO 13849` claim; not validated for closed-loop actuation.
7. **No industrial deployment.** All results are benchmark-derived and offline. No production plant, real customer, or live PLC integration is claimed.
8. **Fit-coupling.** `RAEGCRPipeline.fit()` reuses the full-train regime estimator and validation-calibrated uncertainty/gate inside the train-side out-of-fold diagnoser loop (`RISK-003`); `test_df` is never touched.

---

## 13. Demonstration instructions

Runbook with timings, exact values, and a question bank: **[`docs/submission/DEMO_RUNBOOK.md`](docs/submission/DEMO_RUNBOOK.md)**.

Six-minute sequence:

1. **Overview** — the problem, and VEYRA's claim: a replacement value must earn the right to exist.
2. **Analyze** — load the verified UCI sample, confirm `>= 8` sensors across `>= 3` modalities, run.
3. **Recovery Studio → Deterministic 3-Min Demo** — PS1 missing: reconstructed `172.902` vs withheld truth `172.836` (`|err| 0.066`), interval `[170.795, 175.009]`, gate **`DEGRADED`**, provenance `INFERRED`.
4. **Recovery Studio → Severe Multi-Sensor Outage** — 9 flagged, 5 donors left, gate **`REJECT`**, no value, no interval, reason *"Only 5/13 healthy neighbors (<8 required)"*.
5. **Results & Explanation → Evidence Audit** — provenance ledger and freshness-guarded exports.

---

## Appendix — repository map

| Path | Contents |
|---|---|
| `dashboard/` | Streamlit app, theme, charts, state, seven views |
| `src/veyra/` | Ingestion, features, detection, reconstruction, conformal, gating, recovery, evaluation |
| `scripts/` | Deterministic demo, scenario matrix, browser QA, benchmarks, audits |
| `tests/` | `175` tests covering pipeline, ingestion, recovery, dashboard, UI, determinism |
| `reports/p34_2/` | Frozen scientific results and metric audits |
| `reports/final_audit/` | Validation matrix, deterministic demo artifact, audit reports |
| `reports/ui_transformation/` | Browser QA report and screenshots |
| `docs/` | Architecture, design system, submission package, data documentation |
| `DECISIONS.md`, `PROJECT_STATE.md`, `TASK_QUEUE.md` | Governance and decision trail |
