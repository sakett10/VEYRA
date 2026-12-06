# SNH'26 Submission Content — Portal Copy

**Paste-ready drafts for every field the competition form asks for.**
Every number below is reproducible from this repository (`README.md` §9, §11). Nothing here claims a deployment, a customer, or native sensor-fault ground truth.

---

## 1. Project title

**VEYRA: Evidence-Guided Multisensor Reliability and Recovery for Industrial Condition Monitoring**

## 2. Short tagline

> When industrial sensors fail, VEYRA decides whether a replacement value has earned the right to exist — and returns nothing when it hasn't.

*Shorter variant (≤ 90 chars):*
> Evidence-gated sensor reconstruction that knows when to refuse.

## 3. Problem statement

Industrial condition-monitoring pipelines ingest heterogeneous sensors — pressure, power, flow, temperature, vibration. Sensors drop out, freeze, drift, clip, bias, and suffer noise bursts.

Two failures follow, and the second is the dangerous one:

1. **The pipeline does not notice.** A frozen channel reads like a stable one.
2. **The pipeline guesses.** A median, a forward fill, or an interpolation substitutes a plausible number with no marker on it. Downstream diagnosis, dashboards and exports then carry fabricated data that is indistinguishable from measurement.

An engineer cannot audit a number that has no record of being invented. Most systems optimise for "always return a value"; almost none represent "I do not know".

## 4. Proposed solution

VEYRA is a local, offline workstation that treats reconstruction as an **evidentiary decision** rather than a regression output.

When a channel is unreliable, VEYRA:

1. **Evaluates the available evidence** — how many healthy peer sensors remain, and whether they span at least three independent physical modalities.
2. **Reconstructs the measurement only when justified** — from peers, never from the failed channel itself.
3. **Quantifies uncertainty** — a regime-aware split-conformal 90% interval, calibrated on validation data only.
4. **Refuses reconstruction when evidence is insufficient** — no value, no interval, and an explicit reason naming the donor shortfall.

The distinguishing artefact is `EvidenceGate`, which returns `ACCEPT`, `DEGRADED` or `REJECT`. On `REJECT` the output is `None` — the system's most important capability is a **first-class refusal**.

## 5. Key features

- **Evidence-gated abstention.** On a 9-of-14-sensor outage, VEYRA publishes no value at all and states *"Only 5/13 healthy neighbors (<8 required)"*. An imputer cannot express this.
- **Complete provenance.** Every record and export carries `OBSERVED` / `INFERRED` / `RECONSTRUCTED` / `UNAVAILABLE` / `REJECTED`.
- **Calibrated uncertainty.** Conformal 90% intervals, with per-channel coverage and sample sizes disclosed in the product rather than buried.
- **Sensor health separated from equipment health.** A broken sensor is not a broken machine.
- **Sequential recovery.** Returning sensors stay quarantined until they agree with healthy peers across a dwell period.
- **Universal ingestion.** CSV, TSV, TXT, DAT, JSON, JSONL, XXE-safe XML, Parquet, Feather, NPY/NPZ, MAT, ZIP/TAR/GZ, and headerless `.32` UCI files.
- **Guarded exports.** JSON/CSV exports are blocked when inputs changed after an analysis.
- **Live demonstration studio.** Raw-waveform fault injection, live pipeline execution, gate decision, and recovery traces on held-out cycles.

## 6. Technical implementation

**Feature layer.** 182 features per cycle: 98 physical summary statistics (7 statistics × 14 channels) plus 56 explicit missingness features (14 channels × 4 counts). Missingness is preserved end-to-end — `null`/`nan`/`na` is never silently filled at ingestion.

**Detection.** `ConsistencyAwareDetector` — a `HistGradientBoostingClassifier` scoring every channel against cross-sensor consistency, cycle summaries and missingness, with a per-sensor calibrated threshold `τ_c` and a physical zero-variance guard.

**Reconstruction.** `MultiPathwayReconstructor` — a primary `HistGradientBoostingRegressor` plus a strict cross-modal pathway, with training-time neighbour masking. Target exclusion is asserted in code and tested: the failed channel is never its own donor.

**Uncertainty.** `RegimeAwareConformalEstimator` — split conformal, `α = 0.10`, calibrated strictly on deduplicated validation residuals. Test data is never used to fit or to tune quantiles.

**Gating.** `EvidenceGate` combines donor coverage (`≥ 8` healthy sensors across `≥ 3` modalities), detector evidence and conformal width into `ACCEPT` / `DEGRADED` / `REJECT`. The median fallback is computed but tracked separately, and blocks a `SUPPORTED` decision.

**Recovery.** `SequentialRecoveryMonitor` — dwell + EWMA agreement check before a returning sensor is trusted again.

**Evaluation integrity.** Leakage-safe regime-group splits (39 contiguous groups; 1,500 / 357 / 348 cycles, zero cycle overlap), separated evaluation populations (detected true positives evaluated separately from oracle-masked), cluster-bootstrap confidence intervals, and an independent recomputation of every reconstruction metric from raw data (delta `0.0`).

## 7. Architecture overview

```
Ingestion (14 channels)
   → Features (182: 98 summary + 56 missingness)
   → Detection (ConsistencyAwareDetector + τ_c)
   → Evidence model (7 mutually exclusive states)
   → Reconstruction (primary + strict cross-modal)
   → Conformal (90% interval, α = 0.10)
   → EvidenceGate ── ACCEPT / DEGRADED → value published, provenance INFERRED
                  └─ REJECT            → no value, no interval, explicit reason
   → Recovery monitor (dwell + EWMA)
   → Dashboard / exports (freshness-guarded)
```

Full diagrams and a module inventory: `docs/ARCHITECTURE.md`.

## 8. Innovation and originality

The novelty is **not** a better regressor. It is the decision layer around one:

1. **Abstention as a product output.** `REJECT` returns no number at all; the refusal is a rendered, reasoned, auditable result rather than an exception. Most imputation literature optimises error on cells it always fills.
2. **Evidence before inference.** Coverage is checked before any model runs (`≥ 8` sensors, `≥ 3` modalities; `6,419 / 16,384` mask combinations eligible). Insufficient evidence means no inference attempt.
3. **Separated evaluation populations.** Detected-fault reconstruction is reported on `n = 576` and oracle-masked on `n = 652`, because averaging them flatters the method. Detected-TP error is `0.0246`; oracle-masked is `0.0287`.
4. **Honest uncertainty reporting.** Per-channel conformal coverage is published with `n`, Wilson intervals and exact binomial tests — including the finding that one channel is statistically undercovered.
5. **Auditability end-to-end.** Any conclusion traces to raw input, coverage decision, detector evidence, gate decision and provenance label.

## 9. Technology stack

| Layer | Choice | Version |
|---|---|---|
| Language | Python | `3.13.14` (verified) |
| UI | Streamlit | `1.67.0` |
| Numerics | NumPy / pandas / SciPy | `2.5.5` / `3.1.2` / `1.18.1` |
| ML | scikit-learn | `1.9.1` |
| Serialisation / IO | joblib / PyArrow | `1.6.0` / `26.0.1` |
| Visualisation | Plotly | `7.2.0` |
| Quality | pytest / Ruff | in `pyproject.toml` `[dev]` |

Everything runs on one machine, CPU-only, with **no cloud services, no hosted inference, no paid APIs, no external fonts and no telemetry** (Streamlit usage stats disabled in `.streamlit/config.toml`).

## 10. Dataset disclosure

**UCI Machine Learning Repository — Condition Monitoring of Hydraulic Systems, ID 447.**
DOI `10.24432/C5CW21`, licence **CC BY 4.0**.

- `2,205` sixty-second cycles, `17` raw channels.
- The benchmark uses the **14 physical channels**: `PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`. Derived channels `CE`, `CP`, `SE` are excluded to prevent circular leakage (`D012`).
- `profile.txt` provides **equipment-condition labels only** (cooler, valve, pump, accumulator). It contains **no native sensor-fault labels**.
- Therefore **all labelled sensor-fault metrics evaluate controlled synthetic injections** (`D004`), disclosed in-app and in every report.
- Splits are leakage-safe regime-group holdouts with zero cycle overlap (`D013`).

The raw dataset is not redistributed in this repository; `README.md` §8 documents both restore and rebuild paths.

## 11. AI models and AI coding tools disclosure

**Inference-time ML models (all local, CPU, scikit-learn):** `ConsistencyAwareDetector` (`HistGradientBoostingClassifier`), `OperatingRegimeEstimator` (unsupervised regime clustering), `MultiPathwayReconstructor` (`HistGradientBoostingRegressor` primary + cross-modal), `RegimeAwareConformalEstimator` (split conformal), `ReliabilityConditionDiagnoser` (`RandomForestClassifier` / tree models), plus the deterministic `EvidenceGate` and `SequentialRecoveryMonitor` policy layers. Baselines: `CrossSensorRidgeReconstructor`, `MedianImputerReconstructor`.

**No LLM or generative model is used at inference or in the product at runtime.** The system makes no network calls.

**AI coding assistance — disclosed, not hidden:**

| Phase | Repository evidence | Assistance |
|---|---|---|
| Foundation and data structure | `e54e7a4`, `aba95be`, `a723b28` (2026-11-30) | AI-assisted engineering (Antigravity / Gemini models) under human governance |
| Core RA-EGCR pipeline and validation | `d8f71ad` (2026-12-04) | AI-assisted engineering (Antigravity / Gemini models) |
| Release commit | `fdcf60b` (2026-12-05) | — |
| Final submission sprint (uncommitted) | UI redesign, documentation, audit | **Freebuff / Codebuff coding agent** |

Every model choice, threshold and reported number was verified by executing the repository's own scripts; no result was accepted on an AI assertion. Full disclosure: `docs/submission/AI_AND_TOOL_DISCLOSURE.md`.

## 12. Third-party libraries and services

**Libraries:** Streamlit, Plotly, pandas, NumPy, SciPy, scikit-learn, joblib, PyArrow, PyYAML (runtime); pytest, pytest-cov, Ruff (development).

**Services:** none. No cloud host, no database, no auth provider, no external API, no analytics, no CDN, no telemetry.

**Optional format extras** (`openpyxl`/`xlrd` for `.xlsx`, `h5py` for HDF5) are not required and degrade gracefully with an actionable notice when absent.

## 13. Known limitations

1. **Synthetic sensor-fault labels.** UCI 447 has no native sensor-fault ground truth; every labelled sensor-fault metric evaluates software-injected faults.
2. **Conformal coverage is not universally 90%.** `VS1` is statistically undercovered: `0.6667` (`n = 36`, Wilson 95% CI `[0.503, 0.798]`, exact binomial `p = 0.0001`). `EPS1` (`0.8409`, `n = 44`), `TS2` (`0.8571`, `n = 42`), `FS2` (`0.8689`, `n = 61`) and `PS2` (`0.8824`, `n = 34`) fall below nominal on point estimate, but their intervals contain `0.90` — they are not statistically distinguishable from nominal at these sample sizes. Macro coverage `0.9158`, micro `0.9187`.
3. **Uncalibrated scores.** Detector anomaly scores and reliability weights lie in `[0, 1]` but are not probabilities.
4. **Coordinated corruption.** `EvidenceGate` assumes a non-colluding majority of peers; a coordinated unflagged multi-peer swap can evade per-channel detectors.
5. **Singleton modalities.** `EPS1` and `VS1` have no same-modality peer, so their inference is cross-modal only.
6. **Known detector misses.** Frozen and clipping faults show lower recall on channels with narrow native cycle variance (`0.5596` / `0.5575`).
7. **Not safety-certified.** No `IEC 61508` / `ISO 13849` claim; not validated for closed-loop actuation.
8. **No industrial deployment.** All results are benchmark-derived and offline — no production plant, customer or live PLC integration.

## 14. Future scope

- **Field validation.** The single largest gap: no dataset with native sensor-fault ground truth has been evaluated. Any deployment claim requires one.
- **Coverage repair on sparse cells.** `VS1`'s shortfall is a scale-model underestimate driven by `38/42` calibration cells with `n_g < 20`; hierarchical pooling is the obvious next step, but must not be tuned on test data.
- **Detector sensitivity at the ±2.5σ boundary**, where single-cycle bias on `PS5`/`PS6`/`VS1` is missed.
- **Cross-equipment transfer** — whether `τ_c` calibration survives a different hydraulic rig.
- **Operator workflow integration** — alarm-system semantics for declared gaps, which is where abstention becomes operationally valuable.
- **Correlated-failure modelling** to relax the non-colluding-majority assumption.

## 15. GitHub repository

`<GITHUB_REPOSITORY_URL>` — *to be filled by the owner after the commit and the visibility decision.*

> **Note for the owner:** the repository does not contain the dataset (`.gitignore` excludes `data/raw`, `data/processed`, `data/synthetic`, `data/experimental`, `data/splits`), and `dashboard/state.py` raises `FileNotFoundError` without four required artefacts. Either attach the data bundle to the submission or state plainly in the README where it is provided. See `reports/final_submission/SNH26_PRE_SUBMISSION_AUDIT.md` §6.

## 16. Demo video

`<DEMO_VIDEO_URL>` — *to be recorded and linked by the owner.*

Suggested 5-minute structure (full script and verified values in `docs/submission/DEMO_RUNBOOK.md`):

| Time | Content |
|---|---|
| 0:00–0:40 | The quiet failure mode; VEYRA's claim |
| 0:40–1:40 | Analyze a real UCI sample; coverage floor explained |
| 1:40–3:10 | Scenario A — PS1 missing: reconstructed `172.902` vs truth `172.836`, interval `[170.795, 175.009]`, gate **`DEGRADED`**, provenance `INFERRED` |
| 3:10–4:20 | Scenario B — severe outage: 9 flagged, 5 donors, gate **`REJECT`**, no value, reason shown |
| 4:20–5:20 | Evidence Audit: provenance ledger, freshness-guarded exports, honest limitations |

---

**Accuracy statement.** Every figure in this document is produced by the scripts in `README.md` §9 and stored under `reports/p34_2/` and `reports/final_audit/`. No metric is estimated, rounded up, or extrapolated. No deployment, customer or native ground-truth claim is made anywhere.
