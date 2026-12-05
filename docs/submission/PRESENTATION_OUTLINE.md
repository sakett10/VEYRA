# VEYRA Competition Presentation Outline (SpectoV AI Track — `SNH-AI-04: SenseFusion`)

---

## Slide 1 — Basic Information
- **Project Name:** **VEYRA** — *Evidence-Gated Multisensor Intelligence and Recovery*
- **Competition Track:** SpectoV National Hackathon 2026 — **AI Track**
- **Challenge Alignment:** **`SNH-AI-04: SenseFusion`** (*AI for Missing-Sensor Intelligence*)
- **Repository & Runtime:** Offline Python `3.13.14` (`.venv`) / `3.14.7` CPU workstation (`Streamlit + Plotly + scikit-learn`), verified zero-API-dependency local execution.

## Slide 2 — Problem & Industrial Context
- Industrial monitoring platforms combine heterogeneous high-rate sensors (`pressure`, `power`, `flow`, `temperature`, `vibration`).
- Real-world sensor failures (dropouts, freezes, bias, drift, clipping, Gaussian noise bursts) break downstream monitoring in two dangerous ways:
  1. Naive median/blind imputation silently injects plausible-looking but wrong numbers with zero uncertainty.
  2. Single-sensor drift or flatlines get confused with physical equipment degradation (`valve`, `pump`, `cooler`, `accumulator`).
- **Design Principle:** *Never silently replace a broken sensor; infer only when cross-modal evidence suffices, attach split-conformal intervals, quarantine returning sensors until verified, and disclose every limitation.*

## Slide 3 — Solution Overview (5-Section Industrial Workstation)
- **Universal Ingestion + Coverage Gate:** `12` format families (`CSV/TSV/Parquet/MAT/NPY/UCI/.32/archives`), modality-aware eligibility (`>= 8` physical channels across `>= 3` of `5` modalities), rejecting ambiguous binary `.32` schemas and duplicate mappings.
- **7-State Evidence Taxonomy:** `PRESENT_AND_HEALTHY`, `PRESENT_AND_SUSPECT` (`[0.50*tau_c, tau_c)`), `PRESENT_AND_DEGRADED`, `PRESENT_AND_QUARANTINED`, `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`.
- **VEYRA Workstation UI (`Overview`, `Sensor Intelligence`, `Recovery Studio`, `Model Validation`, `Evidence & Audit`):** Lets judges inspect every sensor waveform, calibrated decision threshold `tau_c`, EvidenceGate decision (`ACCEPT` / `DEGRADED` / `REJECT`), provenance, recovery dwell state, and freshness-guarded exports.

## Slide 4 — Track-Specific AI/ML Technical Explanation (`SNH-AI-04`)

| Technical Dimension | Exact Verified Specification |
|---|---|
| **Models Used** | `ConsistencyAwareDetector` (`HistGradientBoostingClassifier` + std plausibility guard); `OperatingRegimeEstimator` (`KMeans`/regime estimator without `profile.txt` leakage); `MultiPathwayReconstructor` (`HistGradientBoostingRegressor` primary + strict cross-modal pathways with `0.15` training neighbor masking); `RegimeAwareConformalEstimator` (`alpha = 0.10` split-conformal); `EvidenceGate`; `DynamicReliabilityEstimator`; `ReliabilityConditionDiagnoser` (`RandomForestClassifier`); `JointEquipmentSensorReasoner`; `SequentialRecoveryMonitor`. |
| **Model / Provider** | Local, open-weight CPU `scikit-learn >= 1.6` estimators (`ra_egcr_pipeline_v1`, zero external LLM/cloud API providers). |
| **Datasets** | UCI Condition Monitoring of Hydraulic Systems (`ID 447`, DOI `10.24432/C5CW21`, `CC BY 4.0`): `2,205` 60-s cycles, `14` physical sensors (`7×100 Hz`, `2×10 Hz`, `5×1 Hz`, `95,917,500` samples; virtual `CE`/`CP`/`SE` excluded per `D012`), leakage-safe `39`-episode regime-group split (`D013`). All labelled sensor faults are software-injected synthetic perturbations (`D004`). |
| **Multimodal Pipeline** | `182` consistency & missingness features -> regime clustering -> neighbor-masked cross-modal HGBR reconstruction -> validation-calibrated split-conformal interval -> `EvidenceGate` (`ACCEPT`/`DEGRADED`/`REJECT`) -> reliability weighting -> dwell + EWMA sequential recovery (`required_clean_cycles = 3`). |
| **Training Time** | ~`106.7 s` full `RAEGCRPipeline.fit()` across `train_df` (`1,500` train cycles / expanded training rows) + `val_df` (`357` cycles) calibration (`FINAL_KNOWN_LIMITATIONS.md` / P29 fit audit); cached warm dashboard startup = `1.03 s`. |
| **Inference Latency** | **Single cycle:** `~0.45–4.4 ms` explanation/export; **Full `2,205` cycles (`30,870` provenance records):** `0.9984 s` (`0.453 ms/cycle`, `2,209 cycles/sec` after `6.68×` P35 NumPy provenance vectorization). Raw 100 Hz `PS1.txt` (`13.23M` samples) summarized in `0.5508 s`. |
| **Hardware & Memory** | Standard Windows CPU (`Python 3.14.7`, no GPU required). Process RSS working set: `886.31 MB`; peak traced 2,205-cycle inference memory: `29.99 MB`. |

```mermaid
flowchart LR
    Raw["14 Physical Sensors\n5 Modalities (100/10/1 Hz)"] --> GateCov{"Coverage Gate\n>=8 ch & >=3 mod"}
    GateCov -- "No" --> AbstCov["INSUFFICIENT_COVERAGE\nHonest Abstention"]
    GateCov -- "Yes" --> Det["182-Feat Consistency Detector\n+ Std Plausibility Guard"]
    Det --> Reg["Operating Regime Estimator"]
    Det --> Rel["Dynamic Reliability [0, 1]"]
    Reg & Rel --> Rec["Cross-Modal HGBR Reconstruction\n+ Val Conformal Intervals (alpha=0.10)"]
    Rec --> EvGate{"EvidenceGate\nACCEPT / DEGRADED / REJECT"}
    EvGate -- "REJECT" --> Withheld["Inferred Value Withheld"]
    EvGate -- "ACCEPT / DEGRADED" --> Prov["Observed-vs-Inferred Fusion\n+ Provenance + Recovery Dwell FSM"]
```

## Slide 5 — Impact, Verified Benchmarks & Honest Scientific Limitations
- **Detection (`test_df`, synthetic faults, `n = 828`):** `Precision = 0.9366` (`576/615`), `Recall = 0.8834` (`576/652`), `F1 = 0.9092`, `Non-Faulty Ch. FAR = 0.00356` (`39/10,940`).
- **Reconstruction vs Baselines (`test_df`, shared masks):**
  - `Detected TP (n = 576, 0 FN)`: **RA-EGCR `0.0246`** vs Ridge `0.0820` (`95%` parent-cycle CI `[-0.0718, -0.0434]`) vs Median `0.6238`.
  - `Oracle-Masked (n = 652)`: **RA-EGCR `0.0287`** vs Ridge `0.0824` (`95%` CI `[-0.0683, -0.0408]`).
- **Unlabelled Raw UCI Alert Rate (Strict Non-FPR Separation):** `5 / 4,872 = 0.00103` (`test` split), `13 / 30,870 = 0.00042` (`2,205` cycles, `84.2%` in-sample).
- **Conformal Coverage & Recovery:** `91.87%` pooled (`93.75%` TP-only), `2/2` genuine episodes readmitted safely and `2/2` false-intermittent recoveries blocked; **5/14 undercovered sensors disclosed honestly** (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`).
- **Verification Quality:** `168/168` automated `pytest` tests (`DEFECT-A1/A2/E1/B1/C1/B2` regressions + 20 failure scenarios), `10/10` live headless Chrome CDP UI QA + 5-viewport checks (`0` console/page/network errors).
