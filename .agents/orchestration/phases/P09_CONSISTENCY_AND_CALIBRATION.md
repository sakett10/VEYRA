# P09: Cross-Sensor Physical Consistency & Threshold Calibration

**Phase:** `P09` (`EXP-T009`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** (`research-agent` design `APPROVE`, `evaluation-agent` `PASS`)

## 1. Objective & Implementation
- Added `28` leakage-safe cross-sensor physical consistency residual features (`<ch>_consistency_signed_z`, `<ch>_consistency_abs_z`) via `CrossSensorConsistencyExtractor` (`src/veyra/experimental/consistency_features.py`), using `4`-fold group-aware OOF cross-fitting (`GroupKFold` on `group_id`) on `train` healthy rows and a full-`train` `CrossSensorHGBReconstructor` for `val`/`test`.
- Added `ConsistencyAwareDetector` (`src/veyra/experimental/consistency_detector.py`, `182` features) with `val`-only per-sensor threshold calibration (`0.10..0.90` step `0.05`, tie-breaking closest to `0.5`).
- Added unit tests in `tests/test_p09_consistency.py` (`2 passed`).

## 2. Key Results (`P08` `test` Split, `1,134` Rows, `G = 8` Groups)
- **Regime A (Unseen Benign Missingness):**
  - `Consistency_182f_ValCal` improved `fault_f1` (`0.7841` vs `0.7632` `Augmented_154f`, `0.6986` `Baseline_98f`), `non_missing_recall` (`0.7952` vs `0.7532`), `frozen_recall` (`0.5108` vs `0.4892`), and `drift_recall` (`0.9030` vs `0.8657`), but did not cure zero-shot `benign_missing_sensor_far` (`0.628` vs `0.632`).
- **Regime B (Benign-Aware Training):**
  - `Consistency_182f` improved `micro_pr_auc` (`0.9194` vs `0.9005`), `macro_pr_auc` (`0.9070` vs `0.8921`), and reduced `benign_missing_sensor_far` from `4.4%` (`0.044`) to `3.2%` (`0.032`).
  - `Consistency_182f_ValCal` achieved the highest `fault_f1` (`0.8649` vs `0.8502`), `missing_recall` (`0.8056` vs `0.7361`), `non_missing_recall` (`0.8117` vs `0.7623`), and `frozen_recall` (`0.5468` vs `0.4676`), with group-level `fault_f1` diff `+0.0162` (`95%` boot CI `[+0.0007, +0.0319]`) over `Augmented_154f`.

## 3. Artifacts
- `experiments/experimental_missingness/p09_overall_comparison.csv`
- `experiments/experimental_missingness/p09_group_level_metrics.csv`
- `experiments/experimental_missingness/p09_group_level_summary.csv`
- `experiments/experimental_missingness/p09_config.json`
