# P21.5: Sequential Sensor Recovery Validation

**Phase:** `P21.5`  
**Script & Artifact:** `scripts/run_p21_5_recovery_validation.py`, `p21_5_recovery_validation.csv`

---

## 1. Recovery Lifecycle Verification (`recovery_episodes.csv` + Stress Tests)

| Split | Validator | `n_episodes` | `recovery_completion_rate` | `mean_recovery_delay_cycles` | `false_readmission_rate` |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `val` | `Static_2sigma` | `4` | `1.0` | `2.0` | **`1.0`** *(P20 false-readmission reproduced)* |
| `val` | `HomoscedasticConformal` | `4` | `1.0` | `3.0` | **`0.0`** |
| `val` | `HeteroscedasticConformal_r0.45` | `4` | `1.0` | `3.0` | **`0.0`** |
| `test` | `Static_2sigma` | `4` | `1.0` | `2.5` | **`1.0`** *(P20 false-readmission reproduced)* |
| `test` | `HomoscedasticConformal` | `4` | `1.0` | `3.5` | **`0.0`** |
| `test` | `HeteroscedasticConformal_r0.45` | `4` | `1.0` | `3.5` | **`0.0`** |

## 2. Stress Tests Verified (`SensorRecoveryMonitor.step`)
- **P20 False-Readmission Reproduction:** Under `Static_2sigma`, `false_intermittent` episodes on both `val` and `test` falsely re-admit to `HEALTHY` at `step 11` (`true_fault_active == 1`, `false_readmission_rate = 1.0`). Passing conformal uncertainty (`HomoscedasticConformal` or `HeteroscedasticConformal_r0.45`) rejects `step 11` (`0.8924 > 0.0287` on `PS5`; `11.5596 > 0.2740` on `TS3`), reducing `false_readmission_rate` to **`0.0`** with `100%` genuine recovery completion.
- **Residual Bias & Drift:** Returning sensor with `0.5` residual bias (`> conformal_half_width = 0.2`) is rejected back to `QUARANTINED`.
- **Insufficient Neighbors / Conformal Abstention (`abstain=True`):** Returning sensor in `RECOVERING (streak=2)` is blocked and reset to `QUARANTINED`.
- **Validated 3-Cycle Recovery:** Sensor passing `3` consecutive clean + conformal-validated cycles transitions `QUARANTINED -> RECOVERING (1, 2) -> HEALTHY (3)`.
