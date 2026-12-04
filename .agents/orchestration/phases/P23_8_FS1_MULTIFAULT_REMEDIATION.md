# P23.8: FS1 Adversarial Multi-Fault Investigation & Remediation

**Phase:** `P23.8`  
**Date:** 2026-12-01  
**Scripts & Artifacts:** `scripts/run_p23_8_diagnostics.py`, `scripts/run_p23_8_evaluation.py`, `experiments/results/p23_8/fs1_fault_decomposition.csv`, `train_val_std_bounds.csv`, `p23_8_summary.json`

---

## 1. Root-Cause Decomposition (`fs1_fault_decomposition.csv`)

On `test_clean` (`n = 348`) and `val_clean` (`n = 357`), isolating each component of `missing_plus_drift_plus_noise` (`PS1` missing + `TS2` `2.5*sigma` drift + `FS1` `3.0*sigma` std noise + `1.5*sigma` mean noise) proved that **the failure is NOT a multi-fault interaction**:

| Condition | `val_clean` `FS1` Pos. Rate | `test_clean` `FS1` Pos. Rate | `FS1_std` Mean | `FS1` `consistency_abs_z` Mean |
| :--- | :---: | :---: | :---: | :---: |
| `healthy_control` | `0.0000` | `0.0000` | `3.033` / `3.049` | `0.013` / `0.011` |
| `fs1_std_only_3sigma` (`FS1_std += 3*sigma`) | **`0.0000`** | **`0.0000`** | `12.961` / `12.977` | `0.013` / `0.011` |
| `fs1_noise_only` (`std + 3*sigma`, `mean + N(0,1.5*sigma)`) | `0.0504` | `0.0316` | `12.961` / `12.977` | `1.160` / `1.151` |
| `fs1_noise_plus_ps1_missing` | `0.0700` | `0.0402` | `12.961` / `12.977` | `1.161` / `1.152` |
| `fs1_noise_plus_ts2_drift` | `0.0252` | `0.0287` | `12.961` / `12.977` | `1.160` / `1.151` |
| `full_mix_ps1_ts2_fs1` | `0.0644` | **`0.0402`** | `12.961` / `12.977` | `1.161` / `1.152` |

**Why:** In `train_df`, synthetic `noise` faults on `FS1` had `FS1_std` mean `4.184` (vs healthy `3.036`), and `ConsistencyAwareDetector` (`threshold["FS1"] = 0.20`) relies on `FS1_mean` / `consistency_abs_z` / `half_delta` splits. When `FS1_std` jumps to `12.98` (`4.2x` normal) while `min/max/q25/q75/half_delta` remain untouched, `ConsistencyAwareDetector` outputs `p_FS1 = 0.000028` (`0.0000` recall).

---

## 2. `train`/`val`-Only Remediation & Independent Evaluation

- **Hypothesis & Implementation (`pipeline.py:135-162, 336-340`):** Every physical channel's within-cycle `std` on `train_healthy` is strictly bounded (`FS1` `train_std_max = 3.704`, `sigma = 3.309`). On `val_df` and `benign_missingness_benchmark_154f.csv` (`val`), `frac_val_h_gt_max_plus_1sigma = 0.0` across **all 14 sensors** (`train_val_std_bounds.csv`).
- Added `_apply_std_plausibility_guard` in `RAEGCRPipeline` flagging `{ch}_std > train_std_max_[ch] + 1.0 * sigma[ch]` (applied identically during `fit()` calibration and `run()` inference).
- **Independent `test` Results (`p23_8_summary.json`):**
  - `missing_plus_drift_plus_noise`: `Fault-F1` **`0.7150 -> 0.8996`**, `Recall` **`0.6801 -> 1.0000`** (`PS1 = 1.0`, `TS2 = 1.0`, `FS1 = 1.0`).
  - `test_clean` `FS1` FAR: **`0.0000`**; `equipment_degradation_only` `FS1` FAR: **`0.0000`**.
  - `benign_test` overall FAR: **`0.0171`** (unchanged from `P22`), recall: **`0.8689`**.
- **Limitation:** `p_std` is a heuristic plausibility floor (`0.50`–`0.999`), not a calibrated posterior probability, and only targets variance-inflating faults exceeding `train_std_max + 1.0 * sigma`.
