# P26: Adversarial Benchmark Report

**Phase:** `P26`  
**Date:** 2026-12-01  
**Script & Artifact:** `scripts/run_p26_evaluation.py`, `experiments/results/p26/p26_adversarial_benchmark.csv`

---

## 1. Adversarial Scenarios (`test_clean`, `n = 348`, `seed = 20261201`)

| Scenario | `Fault-F1` | Recall | Healthy FAR | Gate `REJECT` Rate | Fused NaNs |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `sensor_missing_PS1` | `0.9886` | `1.0000` | `0.0018` | `0.0000` | `0` |
| `sensor_drift_TS2` (`+2.5*sigma`) | `0.7674` | `1.0000` | `0.0466` | `0.0000` | `0` |
| `sensor_bias_PS2` (`+2.0*sigma`) | `0.9929` | `1.0000` | `0.0011` | `0.0000` | `0` |
| `sensor_freeze_TS1` | `0.0442` | **`0.0230`** | `0.0013` | `0.0000` | `0` |
| `sensor_noise_FS1` (`+3.0*sigma` std) | `0.9872` | `1.0000` | `0.0020` | `0.2443` | `0` |
| `sensor_spikes_PS1` (`+8*sigma` max, `+3*sigma` std) | `0.9915` | `1.0000` | `0.0013` | `0.0000` | `0` |
| `sensor_clipping_PS1` (`0.10x` std, clipped) | `0.0000` | **`0.0000`** | `0.0261` | `0.0000` | `0` |
| `combined_missing_drift_noise` | `0.8996` | `1.0000` | `0.0609` | `0.0690` | `0` |
| `correlated_all_pressure_lost` (`PS1`–`PS6`) | `0.9787` | `1.0000` | `0.0327` | `0.1782` | `0` |
| `insufficient_evidence_8_missing` | `0.9904` | `1.0000` | `0.0259` | **`1.0000`** | `0` |

## 2. Honest Findings & Blind Spots
- **Strong Performance:** Missingness, drift, bias, noise, spikes, combined multi-faults, correlated whole-modality pressure loss, and 8-sensor insufficient-evidence abstention all achieve **`1.0000` recall** and **`0` fused NaNs**, with `1.0000` gate rejection on 8-sensor outages.
- **Unresolved Adversarial Blind Spots:** Frozen `TS1` (`recall = 0.0230`) and clipped `PS1` (`recall = 0.0000`) where `mean` remains plausible are largely missed by the current cycle-summary detector because `train_df` healthy `TS1`/`PS1` can naturally have low variance under steady-state conditions.
