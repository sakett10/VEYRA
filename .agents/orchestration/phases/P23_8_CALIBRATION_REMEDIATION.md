# P23.8: Calibration Consistency & Deduplication Remediation

**Phase:** `P23.8`  
**Date:** 2026-12-01  
**Code Changes:** `src/veyra/ra_egcr/conformal.py`, `src/veyra/ra_egcr/pipeline.py`  
**Artifacts:** `experiments/results/p23_8/p23_8_calibration_counts_and_gates.csv`, `p23_8_sensor_coverage_comparison.csv`, `p23_8_group_coverage_comparison.csv`

---

## 1. Calibration Population Construction (Original vs. Corrected)

| Property | Original (`P22`) | Corrected (`P23.8`) | Status |
| :--- | :--- | :--- | :---: |
| **Detector State** | Used for `va_regime`, but ignored for calibration row selection | Frozen before calibration (`RAEGCRPipeline.fit()`); `va_masks` + `_apply_std_plausibility_guard` frozen and reused | **Resolved** |
| **Masking & Row Selection** | Ground-truth `val_df[f"fault_mask_{ch}"]` | Frozen detector `selection_masks` (`mask_df[ch] == 1`) for both channel masking and row selection | **Resolved** |
| **Parent-Cycle Identity** | Repeated fault variants sharing `parent_cycle_index` counted separately (`1.0564x`) | `deduplicate_by_parent=True` (`keep="first"` on `parent_cycle_index`) before computing quantiles and `regime_counts_` | **Resolved** |
| **Ground-Truth `y_true` Lookup** | `clean_features_df` indexed by `parent_cycle_index` | `clean_features_df` indexed by deduplicated `parent_cycle_index` (only for calibration scoring) | **Resolved** |

## 2. Empirical Comparison (`val_df` Counts & `test_df` Coverage)

- **Calibration Sample Counts (`p23_8_calibration_counts_and_gates.csv`):**
  - `oracle_raw_n`: `40`–`58` per sensor.
  - `detector_raw_n`: `34`–`55` per sensor.
  - `detector_dedup_n` (unique `parent_cycle_index`): `32`–`52` per sensor (e.g., `PS1: 39 -> 36`, `PS2: 48 -> 43`, `PS4: 34 -> 32`, `VS1: 40 -> 36`).
- **Sparse Cells (`n < 9`):** Increased honestly from `2` (`P22_Oracle_NonDedup`) to `7` (`P23_8_Detector_Dedup`), triggering explicit `sparse_fallback=True` (`DEGRADED` gate) rather than overstating sample size.
- **Coverage Impact (`test_df`):**
  - Overall mean sensor coverage: `0.9287` (Oracle Non-Dedup) -> **`0.9291`** (Detector Dedup).
  - `group_id = 9` coverage: `0.9291` (Oracle Non-Dedup) -> **`0.9134`** (Detector Dedup).
  - `FS2` coverage: `0.8413` -> **`0.8730`**.
  - `min_sensor_coverage`: `0.8043` (`EPS1`), `min_group_coverage`: `0.8615` (`group_id = 25`).
- **Minor Caveat:** `keep="first"` deduplication is deterministic in `val_df` row order when multiple fault variants share a `parent_cycle_index`.
