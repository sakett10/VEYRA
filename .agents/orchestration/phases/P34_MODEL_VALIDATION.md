# VEYRA P34: Scientific Model Validation Report

**Phase:** `P34` (Phase 3 Model Validation)  
**Date:** 2026-12-03  
**Artifacts:**
- `reports/p34/p34_model_validation_summary.json`
- `reports/p34/p34_per_sensor_metrics.csv`
- `reports/p34/p34_fault_family_metrics.csv`
- `reports/p34/p34_baseline_comparison.csv`
- `reports/p34/p34_uncertainty_coverage.csv`
- `reports/p34/p34_coverage_16384_summary.json`
- `reports/p34/p34_full_dataset_inference_summary.json`
- `reports/p34/p34_runtime_memory.json`

---

## 1. Model Architecture & Inference Flow

```mermaid
flowchart TD
    IN["Uploaded Files -> Universal Ingestion -> 98-Feature Matrix"] --> ELIG{"Coverage & Modality Gate<br/>(>=8 sensors & >=3 modalities)"}
    ELIG -->|Ineligible| ABST["INSUFFICIENT_SENSOR_COVERAGE<br/>(Abstain, never impute 0)"]
    ELIG -->|Eligible| CONS["CrossSensorConsistencyExtractor<br/>(28 residuals from train-OOF/full HGBR)"]
    CONS --> DET["ConsistencyAwareDetector (182 features)<br/>+ Physical Std Plausibility Guard"]
    DET --> MASK["Mask Faulty Channels (NaN)"]
    MASK --> REG["OperatingRegimeEstimator<br/>(cooler 3 / 20 / 100%)"]
    MASK --> REC["MultiPathwayReconstructor<br/>(Primary + Strict Cross-Modal HGBR)"]
    REG --> CONF["RegimeAwareConformalEstimator<br/>(alpha=0.10, val-calibrated)"]
    REC --> CONF
    REC --> GATE["EvidenceGate<br/>(Donors, Bounds, Width, Pathway Agreement, Sparse/Regime)"]
    CONF --> GATE
    GATE --> REL["DynamicReliabilityEstimator<br/>(Observed vs ACCEPT<=0.50 / DEGRADED<=0.25 / REJECT=0.0)"]
    REL --> DIAG["ReliabilityConditionDiagnoser<br/>(cooler, valve, pump, accumulator + abstention)"]
    DIAG --> JR["JointEquipmentSensorReasoner<br/>+ 7-State SensorEvidenceState + Explanations"]
```

### Fitted Model Configuration (`dashboard/app.py::load_veyra_system`)
- `RAEGCRPipeline`: `alpha=0.10` (nominal 90% prediction interval), `min_healthy_sensors=8`, `accept_width_ratio=0.45`, `reject_width_ratio=0.65`, `pathway_agree_thresh=2.0`, `diag_abstain_prob=0.60`, `diag_min_reliability=0.70`, `use_consistency_detector=True`, `cv_splits=2`, `sensor_specific_width_gate=True`, `std_plausibility_margin_sigma=1.0`.
- `JointEquipmentSensorReasoner`: `min_healthy_sensors=8`, `min_healthy_modalities=3`, `min_mean_reliability=0.70`, `degradation_conf_thresh=0.55`.

---

## 2. Data Leakage Audit

| Check | Result |
|---|---|
| `uci_hydraulic_split_manifest.csv` `group_id` overlap (`train`/`val`/`test`) | **0 / 0 / 0** (PASS) |
| `missingness_aware_benchmark_154f.csv` `parent_cycle_index` overlap (`train`/`val`/`test`) | **0 / 0 / 0** (PASS) |
| Boundary purge (`±3` cycles) | `81` train cycles flagged `purged_from_training`, `81` holdout cycles flagged `edge` (PASS) |
| Test-set isolation | `test_df` is never touched during `fit()`, threshold calibration, conformal calibration, or width-gate tuning (PASS) |
| Documented `fit()` coupling note | `RAEGCRPipeline.fit()` lines 525–526 reuse full-train `regime_estimator_` and `val`-calibrated `uncertainty_`/`gate_` inside the train OOF diagnoser loop. Zero test-set leakage, documented for transparency. |

---

## 3. Full 2,205-Cycle Application Inference (Actual 14-Channel UCI Dataset)

Executed via the exact application path (`ingest_uploaded_files` on `PS1.txt`–`VS1.txt` → `RAEGCRPipeline.run(..., include_provenance=True)` → `JointEquipmentSensorReasoner.reason(...)` → `build_sensor_explanations` → CSV/JSON export):

- **Cycle Accounting:** `2,205 available / 2,205 scanned / 2,205 successfully analysed / 0 rejected / 0 failed` (sums to `2,205`).
- **Provenance Records:** `30,870` (`2,205 × 14`, exact match).
- **Numerical Integrity:** `0` NaNs in `detector_probs`, `0` NaNs in `reliability_scores`, `0` NaNs or `±Inf` in `fused_means`.
- **Deterministic Repeatability:** Two independent runs produced bit-identical masks and probabilities (`True`).
- **Clean Healthy UCI False Alarm Rate (FAR):** `0.00042` overall (`train: 0.00038`, `val: 0.00000`, `test: 0.00103`).
- **Joint System States Across 2,205 Cycles:** `DEGRADING_EQUIP_HEALTHY_SENSORS: 2,168`, `HEALTHY_EQUIP_HEALTHY_SENSORS: 27`, `DEGRADING_EQUIP_FAULTY_SENSOR: 8`, `MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS: 2`.

---

## 4. Fault Detection, Reconstruction & Uncertainty Calibration (`test_df`, `n = 828` cycles)

### Overall Held-Out `test_df` Fault Detection
- **Precision:** `0.9366` | **Recall:** `0.8834` | **F1:** `0.9092` | **Healthy FAR:** `0.00356`
- **Confusion Matrix (`[TN, FP, FN, TP]`):** `[10901, 39, 76, 576]`

### Per-Fault-Family Performance (Synthetic Faults Labelled Explicitly)

| Source | Fault Family | Cycles | True Faulty Chs | Pred Faulty Chs | Precision | Recall | F1 | FAR |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `test_df` | `healthy` (clean) | 348 | 0 | 5 | — | — | — | 0.00103 |
| `test_df` | `missing_interval` (synthetic) | 80 | 111 | 114 | 0.9737 | 1.0000 | 0.9867 | 0.00297 |
| `test_df` | `missing_random` (synthetic) | 80 | 105 | 104 | 1.0000 | 0.9905 | 0.9952 | 0.00000 |
| `test_df` | `noise` (synthetic) | 80 | 110 | 112 | 0.9643 | 0.9818 | 0.9730 | 0.00396 |
| `test_df` | `drift` (synthetic) | 80 | 110 | 107 | 0.9252 | 0.9000 | 0.9124 | 0.00792 |
| `test_df` | `bias` (synthetic) | 80 | 107 | 109 | 0.8532 | 0.8692 | 0.8611 | 0.01579 |
| `test_df` | `frozen` (synthetic) | 80 | 109 | 64 | 0.9531 | 0.5596 | 0.7052 | 0.00297 |
| `synthetic_extra` | `synthetic_spikes` (seed `20261201`) | 348 | 348 | 288 | 0.9826 | 0.8132 | 0.8899 | 0.00111 |
| `synthetic_extra` | `synthetic_intermittent` (seed `20261201`) | 348 | 348 | 307 | 0.8436 | 0.7443 | 0.7908 | 0.01061 |
| `synthetic_extra` | `synthetic_clipping` (seed `20261201`) | 348 | 348 | 200 | 0.9700 | 0.5575 | 0.7080 | 0.00133 |

### Per-Sensor Performance & Conformal Coverage (Nominal Target = `0.90`)

| Sensor | True Faults | Det Faults | Precision | Recall | F1 | RA Norm MAE | Ridge Norm MAE | Median Norm MAE | Coverage | Undercovered (<0.90)? | Norm Width | Gate (Acc / Deg / Rej) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| `PS1` | 50 | 46 | 1.0000 | 0.9200 | 0.9583 | 0.0300 | 0.0130 | 0.2852 | 1.0000 | No | 0.1562 | 28 / 18 / 0 |
| `PS2` | 38 | 34 | 1.0000 | 0.8947 | 0.9444 | 0.0085 | 0.0065 | 0.0591 | **0.8824** | **Yes** | 0.1440 | 34 / 0 / 0 |
| `PS3` | 45 | 44 | 0.9773 | 0.9556 | 0.9663 | 0.0332 | 0.0363 | 0.1689 | 1.0000 | No | 0.0937 | 33 / 11 / 0 |
| `PS4` | 36 | 32 | 1.0000 | 0.8889 | 0.9412 | 0.0877 | 0.4437 | 0.6946 | 0.9375 | No | 0.2522 | 10 / 22 / 0 |
| `PS5` | 56 | 57 | 0.9825 | 1.0000 | 0.9912 | 0.0111 | 0.0699 | 0.8782 | 0.9649 | No | 0.0853 | 57 / 0 / 0 |
| `PS6` | 48 | 50 | 0.9000 | 0.9375 | 0.9184 | 0.0776 | 0.0758 | 0.7986 | 0.9600 | No | 0.0766 | 49 / 1 / 0 |
| `EPS1` | 46 | 44 | 0.9773 | 0.9348 | 0.9556 | 0.0363 | 0.0387 | 0.3271 | **0.8409** | **Yes** | 0.2516 | 37 / 3 / 4 |
| `FS1` | 42 | 39 | 1.0000 | 0.9286 | 0.9630 | 0.0225 | 0.0266 | 0.2869 | 1.0000 | No | 2.1690 | 20 / 9 / 10 |
| `FS2` | 63 | 61 | 0.9508 | 0.9206 | 0.9355 | 0.0699 | 0.0737 | 0.8843 | **0.8689** | **Yes** | 0.0791 | 57 / 4 / 0 |
| `TS1` | 44 | 46 | 0.8913 | 0.9318 | 0.9111 | 0.0179 | 0.0379 | 0.8219 | 0.9348 | No | 0.1388 | 30 / 16 / 0 |
| `TS2` | 44 | 42 | 0.8810 | 0.8409 | 0.8605 | 0.0284 | 0.0753 | 1.0264 | **0.8571** | **Yes** | 0.1030 | 42 / 0 / 0 |
| `TS3` | 48 | 46 | 0.8043 | 0.7708 | 0.7872 | 0.1169 | 0.0738 | 0.8941 | 0.9348 | No | 0.1250 | 41 / 5 / 0 |
| `TS4` | 47 | 38 | 0.9737 | 0.7872 | 0.8706 | 0.0956 | 0.0750 | 0.8285 | 0.9737 | No | 0.0959 | 37 / 1 / 0 |
| `VS1` | 45 | 36 | 0.7778 | 0.6222 | 0.6914 | 0.1814 | 0.2321 | 0.7703 | **0.6667** | **Yes** | 0.8775 | 10 / 16 / 10 |

- **Overall Mean Sensor Coverage:** `0.9158` (vs `0.90` target), but **5 sensors are undercovered** on `test_df`: `VS1 (0.6667)`, `EPS1 (0.8409)`, `TS2 (0.8571)`, `FS2 (0.8689)`, `PS2 (0.8824)`.
- **Regime Coverage:** `cooler=3`: `0.8939` (`n=198`), `cooler=20`: `0.9045` (`n=199`), `cooler=100`: `0.9541` (`n=218`).

---

## 5. Baseline Comparison (Cycle-Group Bootstrap 95% CI, `B = 500`, `n = 480` faulty cycles)

| Metric | Primary model (`RA-EGCR`) | Baseline | Difference | Sample count | Confidence interval (95% group bootstrap) | Assessment |
|---|---:|---:|---:|---:|---|---|
| Normalized MAE (faulty channels) | 0.0603 | 0.0679 (`CrossSensorRidge`) | -0.0076 | 480 | `[-0.0274, 0.0233]` | No significant difference |
| Normalized MAE (faulty channels) | 0.0603 | 0.6420 (`MedianImputer`) | -0.5817 | 480 | `[-0.7809, -0.3092]` | `RA-EGCR` significantly lower error |

---

## 6. Exhaustive 16,384 Sensor-Coverage Eligibility Audit

- **Total binary presence masks (`2^14`):** `16,384`
- **Eligible (`>= 8` valid sensors AND `>= 3` modalities):** `6,419` (`39.18%`)
- **Ineligible:** `9,965` (`60.82%`)
- **Critical modality-gate catches:** `46` of `3,003` 8-sensor combinations, `10` of `2,002` 9-sensor combinations, and `1` of `1,001` 10-sensor combinations (`PS1–PS6 + TS1–TS4`, only 2 modalities) fail `< 3` modalities and are now properly gated as `INSUFFICIENT_COVERAGE`.
- **All 7 `SensorEvidenceState` values verified:** `PRESENT_AND_HEALTHY`, `PRESENT_AND_SUSPECT`, `PRESENT_AND_DEGRADED`, `PRESENT_AND_QUARANTINED`, `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`.

---

## 7. Runtime & Memory Profile (Measured)

| Stage | Measured Time | Memory |
|---|---:|---|
| Warm disk-cache load (`load_veyra_system`) | `1.024 s` | — |
| Full 14-file UCI ingestion + profiling (`95.92M` raw samples) | `20.085 s` | — |
| Full 2,205-cycle inference (`include_provenance=False`) | `2.120 s` (`0.961 ms/cycle`, `1,040.31 cyc/s`) | `16.56 MB` peak traced |
| Full 2,205-cycle inference (`include_provenance=True`, `30,870` records) | `7.522 s` (`3.411 ms/cycle`) | `29.40 MB` peak traced |
| Single-cycle explanation + CSV/JSON export | `0.0094 s` | — |
