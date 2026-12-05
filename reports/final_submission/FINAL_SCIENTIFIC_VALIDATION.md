# Final Scientific Validation Report — VEYRA

**Date:** 2026-12-04  
**Dataset:** UCI Condition Monitoring of Hydraulic Systems (ID `447`, DOI `10.24432/C5CW21`)  
**Scope:** Independent, reproducible verification of raw data integrity, leakage-free splits, feature-schema parity, held-out `test_df` sensor fault detection, `EvidenceGate` & conformal intervals, equipment diagnosis, sequential recovery episodes, adversarial donor boundaries, and runtime latency/memory (`test_df` untouched for parameter tuning).

---

## 1. Raw Dataset Integrity & Leakage-Free Splits

- **Raw Archive SHA-256 (`condition+monitoring+of+hydraulic+systems.zip`):**  
  `24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2` (`manifest_metadata.json` match: **True**).
- **Raw Labels SHA-256 (`data/raw/uci_hydraulic_447/extracted/profile.txt`):**  
  `867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a` (`manifest_metadata.json` match: **True**).
- **Group-Level Leakage Audit (Primary Split + Purge Margin $m=3$):**
  - Primary split parent cycles: `train = 1500`, `val = 357` (`val_df = 837` variant rows), `test = 348` (`test_df = 828` variant rows).
  - Parent-cycle overlaps: `train ∩ val = 0`, `train ∩ test = 0`, `val ∩ test = 0`.
  - Virtual channels (`CE`, `CP`, `SE`) are strictly excluded (`14` physical channels `PS1..PS6, EPS1, FS1..FS2, TS1..TS4, VS1` retained).
- **Feature-Schema Parity:**
  - Product & split summary features: `98` statistical features (`14 × 7`) + `56` missingness features (`14 × 4`) = `154` (`get_augmented_feature_columns()`), expanded cleanly to `182` detector features (`ConsistencyAwareDetector`) via `RAEGCRPipeline._prepare_detector_df()`. All `154` columns are verified present across splits and native UCI / summary CSV ingestion (`Phase 3 A2`).

---

## 2. Held-Out `test_df` Fault Detection (`n = 828` Cycles, `11,592` Sensor Cells)

All fault types below (except `healthy`, 348 original UCI cycles) are **controlled synthetic sensor failures** applied to held-out `test_df` parent cycles and are explicitly distinguished from native equipment-condition labels.

### 2.1 Overall & Pure-Healthy False Alarm Rate
- **Overall (`828 × 14 = 11,592` cells, including multi-fault cycles `{0: 348, 1: 360, 2: 68, 3: 52}`):**
  - `TP = 576`, `FP = 39`, `TN = 10,901`, `FN = 76`
  - **Precision = `0.9366`**, **Recall = `0.8834`**, **F1 = `0.9092`**, **Cell FAR = `0.00356`**
- **Pure Healthy Held-Out Cycles (`n = 348`):**
  - Cell-level FAR = `0.001026` (`5 / 4,872` healthy cells)
  - Cycle-level any-sensor alert rate = `0.014368` (`5 / 348` cycles)

### 2.2 Breakdown by Fault Family (`test_df`)

| Fault Family | Cycles (`n`) | TP | FP | FN | Precision | Recall | F1 | FAR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `missing_interval` | 80 | 111 | 3 | 0 | 0.9737 | 1.0000 | 0.9867 | 0.00297 |
| `missing_random` | 80 | 104 | 0 | 1 | 1.0000 | 0.9905 | 0.9952 | 0.00000 |
| `noise` | 80 | 108 | 4 | 2 | 0.9643 | 0.9818 | 0.9730 | 0.00396 |
| `drift` | 80 | 99 | 8 | 11 | 0.9252 | 0.9000 | 0.9124 | 0.00792 |
| `bias` | 80 | 93 | 16 | 14 | 0.8532 | 0.8692 | 0.8611 | 0.01579 |
| `frozen` | 80 | 61 | 3 | 48 | 0.9531 | 0.5596 | 0.7052 | 0.00297 |
| `healthy` | 348 | 0 | 5 | 0 | 0.0000 | 0.0000 | 0.0000 | 0.00103 |

### 2.3 Breakdown by Multi-Sensor Corruption Count (`n_corrupted`)

| `n_corrupted` | Cycles (`n`) | TP | FP | FN | Precision | Recall | F1 | FAR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 (healthy) | 348 | 0 | 5 | 0 | 0.0000 | 0.0000 | 0.0000 | 0.00103 |
| 1 | 360 | 315 | 26 | 45 | 0.9238 | 0.8750 | 0.8987 | 0.00556 |
| 2 | 68 | 127 | 3 | 9 | 0.9769 | 0.9338 | 0.9549 | 0.00368 |
| 3 | 52 | 134 | 5 | 22 | 0.9640 | 0.8590 | 0.9085 | 0.00874 |

### 2.4 Breakdown by Physical Channel (`test_df`, all `828` rows)

| Channel | TP | FP | FN | Precision | Recall | F1 | FAR |
|---|---:|---:|---:|---:|---:|---:|---:|
| `PS1` | 46 | 0 | 4 | 1.0000 | 0.9200 | 0.9583 | 0.00000 |
| `PS2` | 34 | 0 | 4 | 1.0000 | 0.8947 | 0.9444 | 0.00000 |
| `PS3` | 43 | 1 | 2 | 0.9773 | 0.9556 | 0.9663 | 0.00128 |
| `PS4` | 32 | 0 | 4 | 1.0000 | 0.8889 | 0.9412 | 0.00000 |
| `PS5` | 56 | 1 | 0 | 0.9825 | 1.0000 | 0.9912 | 0.00130 |
| `PS6` | 45 | 5 | 3 | 0.9000 | 0.9375 | 0.9184 | 0.00641 |
| `EPS1` | 43 | 1 | 3 | 0.9773 | 0.9348 | 0.9556 | 0.00128 |
| `FS1` | 39 | 0 | 3 | 1.0000 | 0.9286 | 0.9630 | 0.00000 |
| `FS2` | 58 | 3 | 5 | 0.9508 | 0.9206 | 0.9355 | 0.00392 |
| `TS1` | 41 | 5 | 3 | 0.8913 | 0.9318 | 0.9111 | 0.00638 |
| `TS2` | 37 | 5 | 7 | 0.8810 | 0.8409 | 0.8605 | 0.00638 |
| `TS3` | 37 | 9 | 11 | 0.8043 | 0.7708 | 0.7872 | 0.01154 |
| `TS4` | 37 | 1 | 10 | 0.9737 | 0.7872 | 0.8706 | 0.00128 |
| `VS1` | 28 | 8 | 17 | 0.7778 | 0.6222 | 0.6914 | 0.01022 |

---

## 3. `EvidenceGate`, Reconstruction Accuracy & Empirical Conformal Coverage

Across all `615` masked sensor slots (`576 TP + 39 FP`):
- **Gate decisions:** `ACCEPT = 485`, `DEGRADED = 106`, `REJECT = 24`.

| Channel | Masked | Non-Rejected | MAE (non-rej) | Mean Width | Empirical Cov (All) | Empirical Cov (Non-Rej) |
|---|---:|---:|---:|---:|---:|---:|
| `PS1` | 46 | 46 | 0.2235 | 2.6274 | **1.000** | 1.000 |
| `PS2` | 34 | 34 | 0.2830 | 7.0340 | **0.882** (undercovered) | 0.882 |
| `PS3` | 44 | 44 | 0.0106 | 0.0887 | **1.000** | 1.000 |
| `PS4` | 32 | 32 | 0.1258 | 1.1212 | **0.938** | 0.938 |
| `PS5` | 57 | 57 | 0.0065 | 0.0503 | **0.965** | 0.965 |
| `PS6` | 50 | 50 | 0.0060 | 0.0431 | **0.960** | 0.960 |
| `EPS1` | 44 | 40 | 5.7844 | 57.0389 | **0.841** (undercovered) | 0.825 |
| `FS1` | 39 | 29 | 0.0627 | 7.1779 | **1.000** | 1.000 |
| `FS2` | 61 | 61 | 0.0112 | 0.0374 | **0.869** (undercovered) | 0.869 |
| `TS1` | 46 | 46 | 0.1485 | 1.1538 | **0.935** | 0.935 |
| `TS2` | 42 | 42 | 0.2042 | 0.7882 | **0.857** (undercovered) | 0.857 |
| `TS3` | 46 | 46 | 0.1190 | 0.9704 | **0.935** | 0.935 |
| `TS4` | 38 | 38 | 0.1171 | 0.8053 | **0.974** | 0.974 |
| `VS1` | 36 | 26 | 0.0407 | 0.0725 | **0.667** (undercovered) | 0.654 |

- **Disclosed Finite-Sample Conformal Undercoverage (< 0.90 target):** Explicitly observed on **5 channels**: `PS2 (0.882)`, `EPS1 (0.841)`, `FS2 (0.869)`, `TS2 (0.857)`, and `VS1 (0.667)` (split/regime shift & singleton vibration variance). Calibrated quantiles were **preserved without post-hoc tuning on `test_df`**.

---

## 4. Downstream Equipment Condition Diagnosis (`test_df`, `n = 828`)

`ReliabilityConditionDiagnoser` consumes `gated_fused_means` (with `REJECT` values cleanly masked as missing instead of raw train medians) and enforces explicit abstention (`abstain=True`, blocking `SUPPORTED`) whenever fallback contamination or `< 8` usable channels / `< 3` modalities occur.

| Target | Accuracy (All) | Accuracy (Non-Abstained) | Abstention Rate |
|---|---:|---:|---:|
| `cooler` | 1.0000 | 1.0000 | 0.0000 |
| `valve` | 0.9408 | 0.9507 | 0.0193 |
| `pump` | 0.7548 | 0.7588 | 0.0085 |
| `accumulator` | 0.4638 | 0.4742 | 0.1570 |

*(Note: Low `accumulator` accuracy reflects pre-existing UCI physical observability limits under steady-state hydraulic cycles and faulty channels, with higher abstention `0.1570`.)*

---

## 5. Held-Out Sequential Recovery Episodes (`episodes_df[split == 'test']`)

| Episode ID | Target | Cycles | `QUARANTINED` | `MISSING` | `RECOVERING` | Terminal State | Recovery Validated |
|---|---|---:|---:|---:|---:|---|---|
| `test_ep_05_TS2_genuine` | `TS2` | 16 | 8 | 0 | 2 | `HEALTHY` | **True** |
| `test_ep_09_PS5_false_intermittent` | `PS5` | 16 | 13 | 0 | 0 | `QUARANTINED` | **False** (blocked) |
| `test_ep_14_FS1_genuine` | `FS1` | 16 | 8 | 0 | 2 | `HEALTHY` | **True** |
| `test_ep_21_TS3_false_intermittent` | `TS3` | 16 | 11 | 0 | 2 | `QUARANTINED` | **False** (relapse caught) |

---

## 6. Runtime Latency & Peak Memory Benchmark

- **Batch (`test_df`, 828 cycles, `include_provenance=False`):** `0.973 s` (`1.18 ms / cycle`), peak `tracemalloc` allocation **`9.63 MB`**.
- **Single-cycle live path (`include_provenance=True`, 14 sensor provenance records):** `133.70 ms` total cold-ish execution (`0.134 s`).

---

## 7. Known Scientific Boundaries

1. **Synthetic fault evaluation:** Detection and reconstruction ground-truth failures on UCI `test_df` are controlled synthetic injections (`Missing`, `Frozen`, `Noise`, `Drift`, `Bias`), not naturally logged factory sensor breakdowns.
2. **Coordinated unflagged multi-peer swaps:** As verified in `PHASE_6_C1_EVIDENCE_AUDIT.md`, a coherent 7-peer swap between two healthy cycles can bypass per-channel detection; `EvidenceGate` reliability assumes an independent non-colluding majority of peers.
3. **Singleton modalities (`EPS1`, `VS1`):** Have `0` same-modality peers; `VS1` recall (`0.6222`) and conformal coverage (`0.667`) remain constrained.
4. **Conformal undercoverage:** Empirical coverage is below `0.90` on 5 channels (`PS2, EPS1, FS2, TS2, VS1`).
5. **Research prototype boundary:** Not safety-certified for safety-critical or closed-loop industrial actuation (`D009`).
