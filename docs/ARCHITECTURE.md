# VEYRA Architecture

**Status:** Research prototype, offline and single-host. Not safety-certified (`D009`).
**Companion documents:** `README.md` (overview + results), `docs/submission/SCIENTIFIC_LIMITATIONS.md` (disclosures), `docs/design/VEYRA_DESIGN_SYSTEM.md` (UI system), `DECISIONS.md` (decision log).

Every claim below maps to a file path in this repository. Where a number is quoted it is sourced from `reports/p34_2/` or `reports/final_audit/`, not from memory.

---

## 1. What VEYRA is, architecturally

VEYRA is a **decision layer around reconstruction**, not a reconstruction model. The distinguishing component is `EvidenceGate`: reconstruction is only published when peer evidence supports it, and the system is allowed to return nothing.

Three invariants hold across every layer:

| Invariant | Mechanism | Where enforced |
|---|---|---|
| No fabricated data | Inference output is withheld (`None`) on `REJECT`; the median fallback is tracked separately and blocks `SUPPORTED` | `src/veyra/ra_egcr/pipeline.py` (`gated_fused_means`, `median_fallback_mask`) |
| Provenance is explicit | Every record carries `OBSERVED` / `INFERRED` / `RECONSTRUCTED` / `UNAVAILABLE` / `REJECTED` | `src/veyra/product/explanations.py`, `dashboard/theme.py` (`provenance_badge`) |
| Abstention is a first-class output | Coverage floor (`>= 8` sensors, `>= 3` modalities) and gate rejection both produce explicit reasons | `src/veyra/product/eligibility.py`, `src/veyra/ra_egcr/gating.py` |

---

## 2. System architecture

```mermaid
flowchart TB
    subgraph Input["1 · Ingestion — src/veyra/product/ingestion/"]
        A1["Multi-format adapters<br/>CSV · TSV · TXT · JSON · JSONL · XML · Parquet · Feather · NPY/NPZ · MAT · ZIP/TAR/GZ · .32"]
        A2["Schema detection & sensor mapping<br/>duplicate mapping rejected as validation error"]
        A3["Missingness preserved<br/>null/nan/na never silently filled"]
        A1 --> A2 --> A3
    end

    subgraph Features["2 · Feature extraction — src/veyra/data/"]
        B1["98 physical summary statistics<br/>7 stats × 14 channels"]
        B2["56 explicit missingness features<br/>14 channels × 4 counts"]
        B3["182 detector feature matrix"]
        B1 --> B3
        B2 --> B3
    end

    subgraph Detect["3 · Detection — src/veyra/models/detection.py"]
        C1["ConsistencyAwareDetector<br/>HistGradientBoostingClassifier"]
        C2["Per-sensor calibrated threshold τ_c<br/>+ zero-variance physical guards"]
        C1 --> C2
    end

    subgraph Evidence["4 · Evidence model — src/veyra/product/explanations.py"]
        D1["7-state mutually exclusive classification"]
        D2["ReliabilityConditionDiagnoser<br/>equipment health, separate from sensor health (D005)"]
        D1 --> D2
    end

    subgraph Reconstruct["5 · Reconstruction — src/veyra/models/reconstruction.py"]
        E1["MultiPathwayReconstructor<br/>primary HGBR + strict cross-modal HGBR"]
        E2["Target-exclusion verified<br/>failed channel never used as its own donor"]
        E1 --> E2
    end

    subgraph Uncert["6 · Uncertainty — src/veyra/ra_egcr/conformal.py"]
        F1["RegimeAwareConformalEstimator<br/>α = 0.10, calibrated on val_df only"]
        F2["90% split-conformal interval<br/>per regime × sensor cell"]
        F1 --> F2
    end

    subgraph Gate["7 · EvidenceGate — src/veyra/ra_egcr/gating.py"]
        G1{"≥ 8 healthy donors<br/>≥ 3 modalities?"}
        G2{"Agreement, bounds,<br/>width ratio OK?"}
        G3["ACCEPT"]
        G4["DEGRADED<br/>reduced trust"]
        G5["REJECT<br/>no value, no interval"]
        G1 -- no --> G5
        G1 -- yes --> G2
        G2 -- strong --> G3
        G2 -- weak --> G4
        G2 -- fail --> G5
    end

    subgraph Recover["8 · Sequential recovery — src/veyra/reliability/recovery.py"]
        H1["SequentialRecoveryMonitor<br/>7-state lifecycle, 3 clean dwell cycles"]
        H2["EWMA residual vs conformal half-width<br/>causal holdover isolation"]
        H1 --> H2
    end

    subgraph Product["9 · Product surface — dashboard/"]
        I1["app.py — navigation & execution state"]
        I2["7 workspaces"]
        I3["state.py — signature-keyed cache & freshness guards"]
        I1 --> I2
        I3 --> I2
    end

    Input --> Features --> Detect --> Evidence --> Reconstruct --> Uncert --> Gate --> Recover --> Product
    Gate -. "REJECT withholds values" .-> Product
```

---

## 3. Decision workflow (what happens when one sensor fails)

```mermaid
sequenceDiagram
    autonumber
    participant In as Raw sensor data
    participant Det as Detector
    participant Ev as Evidence model
    participant Cov as Coverage check
    participant Rec as Reconstructor
    participant Gate as EvidenceGate
    participant Out as Product / export

    In->>Det: cycle features (182)
    Det->>Ev: per-sensor score vs τ_c
    Ev->>Cov: 7-state classification
    alt fewer than 8 sensors or fewer than 3 modalities
        Cov->>Out: INSUFFICIENT_EVIDENCE + abstention reason
        Note over Out: no reconstruction attempted
    else coverage sufficient
        Cov->>Rec: flagged channels + healthy donor set
        Rec->>Gate: estimate + conformal interval
        alt peer evidence supports estimate
            Gate->>Out: value, 90% interval, provenance INFERRED, gate ACCEPT
        else support is weak but admissible
            Gate->>Out: value, 90% interval, gate DEGRADED (reduced trust)
        else donor or agreement requirement fails
            Gate->>Out: no value, no interval, gate REJECT + explicit reason
        end
    end
```

The last branch is the product's central differentiator: a conventional imputer has no equivalent state.

---

## 4. Module inventory

| Layer | Path | Responsibility |
|---|---|---|
| Ingestion | `src/veyra/product/ingestion/` | Format detection and adapters; preserves missing values; rejects duplicate sensor mappings |
| Feature extraction | `src/veyra/data/` | Cycle summarisation, missingness features, split manifest, leakage-safe grouping (`D013`) |
| Detection | `src/veyra/models/detection.py` | `ConsistencyAwareDetector`; uncalibrated anomaly scores in `[0, 1]` (`D016`) |
| Evidence model | `src/veyra/product/explanations.py` | 7-state classification, `PRESENT_AND_SUSPECT` on `[0.50·τ_c, τ_c)` (`D015`), plain-English explanations |
| Reconstruction | `src/veyra/models/reconstruction.py` | `MultiPathwayReconstructor`, `CrossSensorRidgeReconstructor`, `MedianImputerReconstructor` baselines |
| Uncertainty | `src/veyra/ra_egcr/conformal.py` | Regime-aware split-conformal intervals, `α = 0.10` |
| Gating | `src/veyra/ra_egcr/gating.py` | `EvidenceGate` — the accept / degraded / reject policy |
| Recovery | `src/veyra/reliability/recovery.py` | `SequentialRecoveryMonitor`, dwell gating, EWMA residual checks |
| Orchestration | `src/veyra/ra_egcr/pipeline.py` | `RAEGCRPipeline.run` / `run_sequence`, `gated_fused_means`, `median_fallback_mask` |
| Eligibility | `src/veyra/product/eligibility.py` | Modality-aware coverage: `6,419 / 16,384` mask combinations eligible |
| Dashboard | `dashboard/app.py`, `dashboard/state.py`, `dashboard/theme.py`, `dashboard/charts.py`, `dashboard/views/*.py` | Navigation, execution-state lifecycle, design system, 7 workspaces |
| Evaluation | `src/veyra/ra_egcr/evaluation.py` | Separated detection/reconstruction populations (`D014`), cluster bootstrap CIs |
| Scripts | `scripts/` | Deterministic demo, 12-scenario matrix, browser QA, terminology audit, benchmark runners |

---

## 5. Runtime topology

```mermaid
flowchart LR
    U["Judge / engineer<br/>local browser"] -->|HTTP + WebSocket| S["Streamlit server<br/>127.0.0.1:8501"]
    S --> M["In-process model objects<br/>loaded by load_veyra_system()"]
    M --> C["Cache<br/>.cache/veyra_dashboard_system.joblib"]
    M --> R["Read-only artifacts<br/>reports/p34_2/*, data/processed/*"]
    S --> X["Exports<br/>freshness-guarded JSON / CSV"]
    S -.->|none| N(("External<br/>services"))
```

- **No outbound calls at runtime.** No paid APIs, no hosted inference, no remote fonts. Streamlit's own usage telemetry is disabled in `.streamlit/config.toml` (`browser.gatherUsageStats = false`).
- **Single process, no database.** State lives in `st.session_state` plus the joblib cache.
- **Cache safety:** `load_veyra_system()` keys the cache on a source signature and accepts a legacy signature; a mismatch triggers a refit rather than serving stale objects (`dashboard/state.py`).

---

## 6. Dashboard structure

| Workspace | File | Principal question it answers |
|---|---|---|
| Overview | `dashboard/views/overview.py` | What is VEYRA, what is being monitored, what happens on failure |
| Analyze | `dashboard/views/analyze.py` | Load data, verify coverage, run the pipeline |
| Results & Explanation | `dashboard/views/results_explanation.py` | What did the system conclude, per sensor, and why |
| Sensor Intelligence | `dashboard/views/sensor_intelligence.py` | Which sensors are trustworthy this cycle |
| Recovery Studio | `dashboard/views/recovery_studio.py` | Fault → reconstruction → gate → recovery, live |
| Evidence Audit | `dashboard/views/evidence_audit.py` | Trace every decision and export its provenance |
| Model Validation | `dashboard/views/model_validation.py` | Benchmarks, coverage, and honest limits |

`Overview`, `Analyze` and `Results & Explanation` form the guided primary workflow; the remaining four are the specialist workspaces used for demonstration and forensics.

---

## 7. Evaluation architecture

Detection and reconstruction are evaluated on **separate, explicitly defined populations** (`D014`):

| Population | Definition | Purpose |
|---|---|---|
| Detected TP | `y_true = 1 & y_pred = 1` (`n = 576`) | Reconstruction quality on faults the detector actually caught |
| Oracle-masked | `y_true = 1` (`n = 652`) | Reconstruction quality with a perfect mask |
| Selective gated TP | TP excluding `REJECT` | Effect of gating on the published set |
| End-to-end symmetric | Detector-driven, paired baseline | Fair comparison against baselines on identical inputs |

Reconstruction accuracy is reported as normalised error `|truth − prediction| / channel_scale`, with paired parent-cycle cluster bootstrap confidence intervals.

---

## 8. Known architectural constraints

- **Coordinated unflagged multi-peer corruption** cannot be detected by per-channel consistency checks; a colluding majority is assumed not to exist (`DEFECT-C1` disclosure).
- **Singleton modalities** (`EPS1`, `VS1`) have no same-modality peer, so their reconstruction is cross-modal only.
- **`fit()` reuses** the full-train regime estimator and val-calibrated uncertainty/gate inside the train-side out-of-fold diagnoser loop (`RISK-003`); `test_df` is never touched.
- **No real sensor-fault ground truth exists** in UCI ID 447; all labelled sensor-fault metrics use synthetic injections (`D004`).
