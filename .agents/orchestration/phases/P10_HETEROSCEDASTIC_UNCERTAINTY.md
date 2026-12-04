# P10: Heteroscedastic Split-Conformal Uncertainty & Evidence-Gated Provenance

**Phase:** `P10` (`EXP-T010`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** (`reliability-engineer` design `APPROVE`, implementation `PASS`, `2 passed` tests, `ruff` clean)

## 1. Implementation Summary
- Created `HeteroscedasticConformalEstimator` (`src/veyra/reliability/heteroscedastic_uncertainty.py`): fits a `train`-only 4-fold group-aware OOF residual-scale model $\hat{s}_c(x)$ (`HistGradientBoostingRegressor`) and calibrates finite-sample normalized conformity quantiles on `val` only.
- Updated `VeyraPipeline` (`src/veyra/pipeline.py`) with optional `uncertainty_estimator` to emit `prediction_uncertainty` and `validation_status` (`DIRECT_OBSERVATION`, `RECONSTRUCTED_ACCEPTED`, `ABSTAINED_INSUFFICIENT_EVIDENCE`, `UNVALIDATED_RECONSTRUCTION`) in `provenance_records` (`AGENTS.md` §5).
- Updated `SensorRecoveryMonitor.step()` (`src/veyra/reliability/recovery.py`) with optional `conformal_half_width` validation.

## 2. Results on `EXP-001` `test` Corrupted Cycles (`n_predictions = 652`, `alpha = 0.10`)
- **Marginal Coverage:** `0.9156` (both `HomoscedasticConformal` and `HeteroscedasticConformal`, `>= 0.90` target).
- **Group Coverage Mean (`G = 8`):** `0.9236` (`Homoscedastic`) -> **`0.9256`** (`Heteroscedastic`).
- **Mean Interval Width:** `3.7093` -> **`3.1725`** (`-14.5%`); **Normalized Width:** `0.3705` -> **`0.2428`** (`-34.5%`).
- **Abstention Rate:** `5.52%` -> **`0.15%`**; **Risk-Coverage AURC:** `0.01631` -> **`0.01585`**.

## 3. Artifacts
- `experiments/experimental_missingness/p10_uncertainty_comparison.csv`
- `experiments/experimental_missingness/p10_group_coverage.csv`
- `experiments/experimental_missingness/p10_config.json`
