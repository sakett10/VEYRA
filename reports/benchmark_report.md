# VEYRA Benchmark & Evaluation Report (T017–T020)

**Experiment ID:** `EXP-001`  
**Seed:** `20261201`  
**Benchmark Scope:** `14` physical channels (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`), excluding virtual channels `CE`, `CP`, `SE` (`D012`). Leakage-safe regime-group holdout (`D013`). Synthetic sensor-fault labels are explicitly separate from native `profile.txt` equipment-condition labels (`D004`, `D005`).

---

## 1. Execution & Runtime Summary

- **Reproducibility command:** `python scripts/run_veyra_benchmark.py`
- **Training wall time (CPU):** `12.55 s`
- **Test inference latency (`480` corrupted cycles):** `0.085 s` (`0.177 ms / cycle`)

---

## 2. Sensor Integrity Detection (`T018`)

| Split | Model | Precision | Recall | Macro-F1 | Fault-F1 | Healthy FAR |
|---|---|---:|---:|---:|---:|---:|
| `val` | `StatisticalZScore` | 0.370 | 0.509 | 0.694 | 0.429 | 0.0512 |
| `val` | `ML_HGB` | **0.974** | **0.557** | **0.848** | **0.709** | **0.0006** |
| `test` | `StatisticalZScore` | 0.375 | 0.506 | 0.695 | 0.431 | 0.0484 |
| `test` | `ML_HGB` | **0.921** | **0.551** | **0.837** | **0.689** | **0.0027** |
| `test_interior` | `ML_HGB` | 0.925 | 0.542 | 0.834 | 0.684 | 0.0023 |

Per-fault recall for `ML_HGB` on `test`: `noise` (`0.982`), `drift` (`0.882`), `bias` (`0.636`), `frozen` (`0.477`), `missing_interval` (`0.234`), `missing_random` (`0.076`). Note that `missing_random` at `10–50%` leaves cycle-level summary statistics (`mean`, `std`, `min`, `max`) nearly unchanged on smooth signals, limiting detection from cycle-level summaries alone.

---

## 3. Cross-Sensor Reconstruction (`T018`)

| Split | Model | Oracle-Mask MAE | Oracle-Mask RMSE | Pipeline-Mask MAE | Pipeline-Mask RMSE |
|---|---|---:|---:|---:|---:|
| `val` | `MedianBaseline` | 6.160 | 7.686 | 6.160 | 7.686 |
| `val` | `CrossSensorRidge` | 0.897 | 1.357 | 0.881 | 1.597 |
| `val` | `CrossSensorHGB` | **0.693** | **1.073** | **0.706** | **1.121** |
| `test` | `MedianBaseline` | 8.291 | 10.286 | 8.291 | 10.286 |
| `test` | `CrossSensorRidge` | 1.026 | 1.562 | 0.789 | 1.207 |
| `test` | `CrossSensorHGB` | **0.630** | **0.858** | **0.651** | **0.883** |
| `test_interior` | `CrossSensorHGB` | 0.646 | 0.877 | 0.670 | 0.905 |

`CrossSensorHGB` reduces reconstruction MAE by **13.2×** (`8.291` → `0.630`) over the median baseline and **38.6%** over linear Ridge on `test` (oracle mask).

---

## 4. Conformal Uncertainty, Abstention & Recovery (`T019`)

- **Split Conformal Prediction (`alpha = 0.10`, target `90.0%`, calibrated strictly on `val`):**
  - `val`: Empirical coverage = `95.3%`, mean width = `3.779`, abstention rate = `6.5%`, selective MAE = `0.623` (vs `0.659` unselective).
  - `test`: Empirical coverage = **`91.6%`**, mean width = `3.709`, abstention rate = `5.5%`, selective MAE = `0.643` (vs `0.619` unselective).
- **Sensor Quarantine & Recovery (`test` episodes, `4` episodes = `2` genuine + `2` false/intermittent):**
  - **False re-admission rate:** **`0.0%`** (`0 / 2` false-recovery episodes re-admitted).
  - **Mean recovery delay:** **`2.5` cycles** (with `required_clean_cycles = 3`).

---

## 5. Equipment-Condition Diagnosis Separation (`T013` / `T014`)

Evaluated on `test` using `14`-channel cycle means (`EquipmentConditionDiagnoser`):

| Mode | Cooler Macro-F1 | Valve Macro-F1 | Pump Macro-F1 | Accumulator Macro-F1 | Mean Macro-F1 |
|---|---:|---:|---:|---:|---:|
| `oracle_clean_test` | 1.000 | 0.474 | 0.664 | 0.214 | 0.588 |
| `naive_unmitigated_corrupted` | 0.996 | 0.466 | 0.615 | 0.239 | 0.579 |
| `reliability_aware_fused` | **1.000** | **0.473** | **0.629** | 0.227 | **0.582** |

**Limitation:** Cycle-level mean features achieve `1.000` Cooler Macro-F1 and recover Pump Macro-F1 (`0.615` → `0.629`) under sensor corruption, but `valve` and `accumulator` dynamics occur primarily within `100 Hz` intra-cycle transients and are under-resolved by cycle means alone.

---

## 6. Ablation Studies (`T020`)

| Ablation | Variant | Metric | Value |
|---|---|---|---:|
| `reconstruction_neighbor_masking` | `with_masking_p0.15` | `pipeline_mask_mae` | **0.651** |
| `reconstruction_neighbor_masking` | `no_masking_p0.00` | `pipeline_mask_mae` | 1.041 |
| `uncertainty_abstention_in_fusion` | `with_conformal_abstention` | `diagnosis_mean_macro_f1` | 0.582 |
| `uncertainty_abstention_in_fusion` | `no_abstention` | `diagnosis_mean_macro_f1` | 0.582 |

Neighbor-masking training augmentation (`mask_prob = 0.15`) reduces end-to-end pipeline reconstruction MAE on `test` by **37.4%** (`1.041` → `0.651`).
