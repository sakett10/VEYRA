# P22.7: Ablation Report

**Phase:** `P22.7`  
**Artifacts:** `experiments/results/p22/p22_conformal_sensor_comparison.csv`, `p22_conformal_group_comparison.csv`, `p22_ablation_sensor.csv`, `p22_ablation_group.csv`, `p22_summary.json`

---

## 1. Conformal & Regime-Awareness Ablations (`test`, `n = 471` faulty rows)

| Variant | Overall Coverage | `group_id = 9` Coverage (`n=127`) | Min Sensor Coverage | Min Group Coverage | Mean Width | Mean MAE |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `P10_Homoscedastic` | `0.9199` | `0.8110` | `0.7500` | `0.8110` | `3.995` | `0.630` |
| `P21_Heteroscedastic` | `0.9082` | `0.8346` | `0.7143` | `0.8346` | `3.302` | `0.630` |
| `Ablation_NoRegime` (pooled sensor quantile) | `0.9182` | `0.8031` | `—` | `—` | `3.538` | **`0.587`** |
| `Ablation_HealthyExpandedCal` (single-mask healthy cal) | `0.8755` | `0.8110` | `—` | `—` | `3.288` | **`0.587`** |
| **`P22_RA_EGCR` (Full)** | **`0.9296`** | **`0.9213`** | **`0.8043`** | **`0.8462`** | `5.274` | **`0.587`** |

## 2. Component Contributions
1. **Regime Awareness (`P22_RA_EGCR` vs `Ablation_NoRegime`):** Removing regime-specific calibration drops `group_id = 9` (`cooler = 3`) coverage from **`0.9213`** to **`0.8031`**, proving that regime-aware calibration is directly responsible for resolving the `P21` `group_id = 9` under-coverage defect.
2. **Whole-Modality Masking Augmentation (`RA-EGCR` vs `P21`):** Reduces overall reconstruction MAE from `0.630` to **`0.587`** (`-6.7%`) and `CrossModalOnly` MAE by `1.73x–3.0x` on `PS1, PS2, TS1, TS2`.
3. **Calibration Distribution Fidelity (`P22_RA_EGCR` vs `Ablation_HealthyExpandedCal`):** Expanding calibration with single-sensor-masked healthy validation cycles shifts the calibration residual distribution downward and causes overall under-coverage (`0.8755 < 0.90`). Retaining fault-matched validation calibration with explicit sparse-cell fallback (`2` sparse cells: `(3, PS3)` $n=7$ and `(3, TS4)` $n=8$) achieves `0.9296` overall coverage and `0.9213` on `group_id = 9`.
4. **Width Trade-off (Honest Reporting):** `P22_RA_EGCR`'s improved coverage on `group_id = 9` comes with wider intervals (`5.274` vs `3.302`), reflecting genuine regime-level residual uncertainty in sparse/heavy-tailed `cooler = 3` regimes.
