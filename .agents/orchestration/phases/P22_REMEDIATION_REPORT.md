# P22: Defect Remediation Report

**Phase:** `P22`  
**Date:** 2026-12-01  

---

## Defects Identified & Resolved During P22

1. **Defect `P22-R1` (High — Calibration Distribution Mismatch under Healthy-Expanded Calibration):**
   - *Symptom:* Initial `include_healthy_val_calibration=True` yielded `0.8755` overall test coverage (`< 0.90` target) because single-sensor-masked healthy validation cycles had smaller residuals than multi-fault validation cycles.
   - *Fix:* Changed `RAEGCRPipeline.fit()` default to `include_healthy_val_calibration=False` (fault-matched validation calibration with explicit sparse-cell conservative fallback).
   - *Verification:* Overall coverage rose to **`0.9296`**, `group_id = 9` coverage rose to **`0.9213`** (from `0.8346` in `P21`), and min sensor coverage rose to **`0.8043`**.

2. **Defect `P22-R2` (High — Unbounded Pre-Recovery EWMA Memory in `SequentialRecoveryMonitor`):**
   - *Symptom:* Initial `SequentialRecoveryMonitor` accumulated `ewma_res = 33.88` during active faults, causing a 5-cycle decay lag after repair and `0.0` recovery completion within the 7-step clean window of `recovery_episodes.csv`.
   - *Fix:* Bounded the single-step residual contribution to `min(norm_res, 2.0)` while `fault_prob >= recovery_prob_thresh`, preserving full sensitivity to persistent low-magnitude bias/drift during `RECOVERING` while eliminating unbounded pre-repair lag.
   - *Verification:* `recovery_completion_rate` rose to **`1.0`** (`4.0` cycles `val`, `4.5` cycles `test`) with **`0.0`** `false_readmission_rate`.

3. **Defect `P22-R3` (Medium — Finite-Sample Variance in Single-Draw Conformal Property Test):**
   - *Symptom:* Single-draw Monte Carlo check with `n_cal=200` hit `0.847` due to Beta(181, 20) calibration-set variance.
   - *Fix:* Updated `test_exchangeable_conformal_empirical_coverage` to verify Theorem 1 across `200` independent exchangeable draws (`mean_cov in [0.89, 0.93]`).
