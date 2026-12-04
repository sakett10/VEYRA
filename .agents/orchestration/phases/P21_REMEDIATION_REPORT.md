# P21.6: Targeted Remediation Report

**Phase:** `P21.6`  
**Date:** 2026-12-01

## 1. Consolidated Findings & Remediations from P21.1–P21.5
1. **[HIGH — `P21.3`/`P21.4`] `98f`-Only Training Blindness to Partial Missingness (`0.30`):**
   - *Root Cause:* Fitting `UnifiedVeyraPipeline(use_consistency_detector=True)` on `98f`-only `synthetic_benchmark_14ch.csv` synthesized `missing_fraction` as `{0.0, 1.0}` only, causing `0.3524` recall on `30%` `8`-sensor missingness.
   - *Remediation:* Updated `run_p21_3_multi_fault_validation.py`, `run_p21_4_fault_vs_degradation.py`, and `dashboard/app.py` (`load_veyra_system`) to fit `UnifiedVeyraPipeline` on `missingness_aware_benchmark_154f.csv` (`train`/`val` splits, zero `test` leakage).
   - *Result:* `8`-sensor missingness recall rose `0.3524 -> 1.0000`, `RECONSTRUCTION_REJECTED` rate rose `0.1042 -> 1.0000`, and `equipment_degradation_only` FAR dropped `0.00403 -> 0.00085`.
2. **[MEDIUM — `P21.1`/`P21.2`] Conformal Under-Coverage Under Regime Shift (`group_id = 9`: `0.8110`, `TS2`: `0.75`, `PS1`: `0.76`) & Extreme `CrossModalOnly` Masking (`PS2`: `0.351`, `TS2`: `0.552`):**
   - *Root Cause:* `2.1x–2.5x` `test`-vs-`val` residual tail shift on `group_id = 9` (`cooler = 3`) + `n_val = 40..58` per sensor; `fit_difficulty` (`mask_prob=0.15`) rarely saw all same-modality channels masked simultaneously.
   - *Action:* Documented honestly in `P21_UNCERTAINTY_INVESTIGATION.md` and `P21_CROSS_MODAL_RECONSTRUCTION.md` without fabricating guarantees or tuning thresholds on `test`.
