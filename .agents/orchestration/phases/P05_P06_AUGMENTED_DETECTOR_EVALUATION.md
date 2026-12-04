# P05 & P06: Augmented 154-Feature Detector & Comparative Evaluation

**Status:** `P05` (`EXP-T005`) and `P06` (`EXP-T006`) `COMPLETE` (`P07` not started).  
**Seed:** `20261201` | **Threshold:** `0.5` | **Dataset:** `data/experimental/missingness_aware_benchmark_154f.csv` (`4,224` × `185`, SHA-256 `7436aed91902198deffaa98e09313a2102a42eaf68d1862af79c49d3db59b6df`).

---

## 1. P05 Implementation Summary
- **Model:** `AugmentedMissingnessDetector` (`src/veyra/experimental/augmented_detector.py`), using `SimpleImputer(strategy="median", add_indicator=True)` + `HistGradientBoostingClassifier(max_iter=120, max_depth=6, learning_rate=0.08, random_state=20261201 + idx)` per physical sensor.
- **Features (`154`):** Explicit whitelist of `98` statistical features + `56` sample-derived missingness features (`CE`/`CP`/`SE` and all metadata/`fault_mask_*` columns excluded).
- **Runtime:** `Baseline_98f` train `4.3723 s` vs `Augmented_154f` train `4.7294 s`; `test` inference `0.0574 s` vs `0.0530 s`.
- **Saved separately under `experiments/experimental_missingness/`:** `p05_augmented_config.json`, `p06_overall_comparison.csv`, `p06_per_fault_comparison.csv`, `p06_per_sensor_comparison.csv`, `p06_val_threshold_sweep.csv`, `p06_error_analysis.json`.

---

## 2. P06 Overall Comparative Results (`Baseline_98f` vs `Augmented_154f`)

*`binary_macro_f1` is explicitly defined as unweighted 2-class macro-F1 `0.5 * (F1_healthy + F1_faulty)` over the flattened `(N * 14)` binary predictions.*

| Split | Model | Precision | Recall | Fault-F1 | Binary Macro-F1 | Healthy FAR | Missing Recall | Non-Missing Recall | TN / FP / FN / TP |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `val` | `Baseline_98f` | 0.9736 | 0.5574 | 0.7089 | 0.8477 | 0.00060 | 0.2063 | 0.7358 | 11046 / 10 / 293 / 369 |
| `val` | `Augmented_154f` | 0.9784 | 0.8202 | 0.8924 | 0.9432 | 0.00120 | 0.9955 | 0.7312 | 11044 / 12 / 119 / 543 |
| `test` | `Baseline_98f` | 0.9205 | 0.5506 | 0.6891 | 0.8372 | 0.00267 | 0.1574 | 0.7454 | 10909 / 31 / 293 / 359 |
| `test` | `Augmented_154f` | **0.9412** | **0.8344** | **0.8846** | **0.9390** | **0.00246** | **0.9954** | **0.7546** | 10906 / 34 / 108 / 544 |
| `test_interior` | `Baseline_98f` | 0.9249 | 0.5424 | 0.6838 | 0.8344 | 0.00233 | 0.1474 | 0.7300 | 9716 / 26 / 270 / 320 |
| `test_interior` | `Augmented_154f` | **0.9455** | **0.8237** | **0.8804** | **0.9368** | **0.00210** | **0.9947** | **0.7425** | 9714 / 28 / 104 / 486 |

---

## 3. Per-Fault-Type Comparison (`test`)

| Fault Type | Support | `Baseline_98f` Recall (or FAR) | `Augmented_154f` Recall (or FAR) | Delta |
|---|---:|---:|---:|---:|
| `missing_interval` | 111 | 0.2342 | **1.0000** | +0.7658 |
| `missing_random` | 105 | 0.0762 | **0.9905** | +0.9143 |
| `bias` | 107 | 0.6355 | **0.6916** | +0.0561 |
| `frozen` | 109 | 0.4771 | **0.4862** | +0.0092 |
| `noise` | 110 | 0.9818 | 0.9818 | 0.0000 |
| `drift` | 110 | **0.8818** | 0.8545 | -0.0273 (regression) |
| `healthy` (FAR) | 0 (`4,872` neg) | 0.00267 (`13` FP) | **0.00246** (`12` FP) | -0.00021 |

---

## 4. Per-Sensor Findings & Error Analysis (`test`)
- **All `14` physical sensors improved in F1** on `test` (e.g., `PS4`: `0.531 -> 0.925`, `VS1`: `0.393 -> 0.784`, `FS2`: `0.600 -> 0.855`, `TS2`: `0.414 -> 0.673`).
- **False-positive concentration:** All `34` FPs of `Augmented_154f` on `test` occur on `TS2` (`23` FP, `precision = 0.596`) and `EPS1` (`11` FP, `precision = 0.792`); the other `12` sensors have `0` FP.
- **Error reduction by severity (`test` FN):** `mild` `116 -> 57`, `moderate` `104 -> 41`, `severe` `73 -> 10`.

---

## 5. Answers to Critical Research Questions
1. **Improve missing-fault recall?** Yes: `0.1574 -> 0.9954` on `test` (`missing_interval` `0.2342 -> 1.0000`, `missing_random` `0.0762 -> 0.9905`).
2. **Improve or damage non-missing fault detection?** Mixed: `+0.9` pp overall on `test` (`0.7454 -> 0.7546`, helped `bias` `+5.6` pp and `frozen` `+0.9` pp), but **`drift` regressed `-2.7` pp on `test` (`0.8818 -> 0.8545`) and `-4.7` pp on `val` (`0.9528 -> 0.9057`)**.
3. **Increase healthy false alarms?** No on `test` (`0.00267 -> 0.00246`) or `test_interior` (`0.00233 -> 0.00210`), though `val` rose slightly (`0.00060 -> 0.00120`, `3 -> 6` FP).
4. **Consistent across sensors?** Yes: all `14` sensors improved in F1 on `test` and `test_interior`.
5. **Improve on interior test set?** Yes: `test_interior` Fault-F1 `0.6838 -> 0.8804`.
6. **Gains driven almost entirely by explicit NaN-derived features?** **Yes.** On this synthetic benchmark, only `missing_*` injects `NaN`s, so `missing_fraction > 0` directly exposes missingness; general industrial sensor-fault detection cannot be claimed from synthetic `NaN` injection alone.
