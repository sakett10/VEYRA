# P22.4: Multi-Fault, Benign Missingness & Degradation Robustness

**Phase:** `P22.4`  
**Artifacts:** `experiments/results/p22/p22_multi_fault_evaluation.csv`, `p22_fault_vs_degradation.csv`, `p22_recovery_evaluation.csv`

---

## 1. Simultaneous Multi-Fault Scenarios (`test_clean`, `n = 348`)

| Scenario | Faulty Chs | `P21` Fault-F1 | `RA_EGCR` Fault-F1 | `P21` Norm MAE | `RA_EGCR` Norm MAE | `P21` Rej. Rate | `RA_EGCR` Rej. Rate | Fused NaNs |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `clean_control` | `0` | `0.000` | `0.000` | `—` | `—` | `—` | `—` | `0` |
| `two_pressure_missing` (`PS1,PS2`) | `2` | `0.980` | `0.980` | `0.0197` | **`0.0118`** | `0.000` | `0.000` | `0` |
| `pressure_temp_missing` (`PS1,TS1`) | `2` | `0.994` | `0.994` | `0.0187` | **`0.0140`** | `0.000` | `0.000` | `0` |
| `flow_vibration_missing` (`FS1,VS1`) | `2` | `0.999` | `0.999` | `0.0874` | **`0.0835`** | `0.239` | `0.320` | `0` |
| `four_modality_missing` | `4` | `0.998` | `0.998` | **`0.0522`** | `0.0546` | `0.152` | `0.157` | `0` |
| `insufficient_evidence_8_missing` | `8` | `0.990` | `0.990` | `0.1253` | **`0.1127`** | **`1.000`** | **`1.000`** | `0` |
| `missing_plus_drift_plus_noise` | `3` | `0.715` | `0.715` | **`0.3790`** | `0.4358` | `0.000` | `0.004` | `0` |

## 2. Benign Missingness & Fault vs. Equipment Degradation (`RA_EGCR`)

| Slice | `n_rows` | Sensor FAR | Sensor Recall | Diag Macro-F1 | Mean Reliability |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `benign_missingness_test` | `1,134` | `0.0171` | `0.8689` | `—` | `0.9627` |
| `normal_operating_healthy` | `11` | `0.0000` | `—` | `0.7756` | `0.9998` |
| `equipment_degradation_only` | `337` | **`0.00085`** | `—` | `0.7907` | `0.9985` |
| `sensor_fault_optimal_equip` | `10` | `0.0000` | `1.0000` | `0.7885` | `0.9498` |
| `combined_fault_and_degradation` | `470` | `0.00572` | `0.8766` | `0.7688` | `0.9421` |

## 3. Sequential Recovery Validation (`recovery_episodes.csv`)

| Split | Validator | `n_episodes` | Completion Rate | Mean Delay (Cycles) | False Re-admission Rate |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `val` | `RA_EGCR_Sequential` | `4` | **`1.0`** | `4.0` | **`0.0`** |
| `test` | `RA_EGCR_Sequential` | `4` | **`1.0`** | `4.5` | **`0.0`** |

## 4. Limitations
- Under the unseen `missing_plus_drift_plus_noise` stress test (`PS1` missing + `TS2` `2.5*sigma` drift + `FS1` `3*sigma` noise), detector recall drops to `0.680` (`Fault-F1 = 0.715`), demonstrating that non-missing drift/noise combinations remain harder to detect than missingness.
- Native `profile.txt` labels represent discrete experimental rig states, not continuous industrial wear trajectories, and `normal_operating_healthy` (`n=11`) / `sensor_fault_optimal_equip` (`n=10`) have small test counts.
