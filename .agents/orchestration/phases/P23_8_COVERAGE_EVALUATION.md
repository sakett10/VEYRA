# P23.8: Coverage, Evidence-Gating & Selective Risk Evaluation

**Phase:** `P23.8`  
**Date:** 2026-12-01  
**Artifacts:** `experiments/results/p23_8/p23_8_sensor_coverage_comparison.csv`, `p23_8_group_coverage_comparison.csv`, `p23_8_sensor_regime_coverage.csv`, `p23_8_allother13_gating.csv`, `p23_8_selective_risk.csv`

---

## 1. Sensor-Specific Width Gate Calibration (`val`-Only)

On `val_df` (detector-masked), normalized interval widths vary strongly by sensor (`val_norm_widths_by_sensor.csv`): `FS1` has `q90 = 1.061` (`34.9% > 0.65`), `VS1` has `q90 = 1.082` (`17.5% > 0.65`), and `PS4` has `q90 = 6.935`, whereas `PS1`–`PS3`, `PS5`–`PS6`, `FS2`, `TS1`–`TS4` have `q90 <= 0.441`. Using `val_df` only (`pipeline.py:398-428`), `RAEGCRPipeline` calibrates `(accept_ratio, reject_ratio)` per sensor, modifying 3 sensors from `(0.45, 0.65)`: `FS1` (`1.000, 1.167`), `VS1` (`0.725, 0.989`), and `PS4` (`0.450, 1.500`).

---

## 2. Key Coverage, Rejection & Selective Risk Results (`test_df` & `test_clean`)

### Target Sensors (`test_df`, `P23_8_Detector_Dedup_SensorGate`)
| Sensor | `n` | Coverage (`P22_Oracle` -> `P23.8_Dedup_SensorGate`) | Mean Norm Width | `ACCEPT` Rate | `DEGRADED` Rate | `REJECT` Rate (`Global` -> `Sensor`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`EPS1`** | `46` | `0.8043` -> **`0.8043`** | `0.234` | `0.870` | `0.065` | `0.065` -> `0.065` |
| **`FS2`** | `63` | `0.8413` -> **`0.8730`** | `0.079` | `0.937` | `0.063` | `0.000` -> `0.000` |
| **`PS2`** | `38` | `0.8684` -> **`0.8684`** | `0.142` | `1.000` | `0.000` | `0.000` -> `0.000` |
| **`VS1`** | `45` | `0.8667` -> **`0.8667`** | `0.842` | `0.422` | `0.333` | `0.644` -> **`0.244`** |
| **`FS1`** | `42` | `1.0000` -> **`1.0000`** | `2.022` | `0.548` | `0.214` | `0.405` -> **`0.238`** |

- **Overall & Group Coverage (`test_df`):** Overall mean sensor coverage = **`0.9291`**; `group_id = 9` = **`0.9134`**; `min_group_coverage` = **`0.8615`** (`group_id = 25`).
- **`AllOther13Sensors` (`test_clean`):** `FS1` rejection drops `0.3822 -> 0.2443` (`coverage = 0.9914`, `norm_mae = 0.0121`), `VS1` rejection drops `0.5115 -> 0.1695` (`coverage = 0.9195`), while `insufficient_evidence_8_missing` remains **`1.0000` rejected**.
- **Selective Risk (`test_df`, `SensorGate`):** Monotonic error separation holds: `ACCEPT` (`n = 504`, `mean_norm_err = 0.0175`, `cov = 0.9325`) < `DEGRADED` (`n = 124`, `mean_norm_err = 0.0644`, `cov = 0.9032`) < `REJECT` (`n = 24`, `mean_norm_err = 0.0765`, `mean_norm_width = 3.7857`).
- **Unresolved Under-Coverage:** `EPS1` (`0.8043`, `0.7931` in `AllOther13Sensors`) remains ~10 pp below `0.90` despite `87.0%` `ACCEPT` rate; `FS2` (`0.8730`), `PS2` (`0.8684`), `VS1` (`0.8667`), and `group_25` (`0.8615`) also remain below `0.90`.
