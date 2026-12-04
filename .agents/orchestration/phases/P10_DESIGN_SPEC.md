# P10 Design Specification: Heteroscedastic Split-Conformal Uncertainty & Provenance

## 1. Problem Definition
In `EXP-001`, `ConformalUncertaintyEstimator` uses a homoscedastic `val` quantile scaled by `sqrt(13 / n_healthy_neighbors)`, yielding `test_selective_mae = 0.6426` vs `test_unselective_mae = 0.6186` (abstention fails to reduce error). Additionally, `VeyraPipeline.run()` omits `prediction_uncertainty` and `validation_status` from `provenance_records` (`AGENTS.md` §5).

## 2. Locally Adaptive (Residual-Normalized) Split-Conformal Uncertainty
Implemented in `src/veyra/reliability/heteroscedastic_uncertainty.py` (`HeteroscedasticConformalEstimator`, preserving `ConformalUncertaintyEstimator` untouched):
1. **Train-only Difficulty / Scale Model $\hat{s}_c(x)$:**
   - Using `4`-fold group-aware OOF `CrossSensorHGBReconstructor` on `train` healthy cycles (with neighbor masking `mask_prob=0.15`), compute OOF absolute residuals $|y_c - \hat{y}_c^{\text{OOF}}|$ across clean and neighbor-masked `train` healthy rows.
   - Fit a `HistGradientBoostingRegressor(max_iter=100, max_depth=4, learning_rate=0.08)` per channel `ch` on the `91` other-channel features (including `NaN`s for masked neighbors) to predict $\log(\epsilon + |y_c - \hat{y}_c^{\text{OOF}}|)$, where $\epsilon = 10^{-4} \cdot \sigma_c$.
   - $\hat{s}_c(x) = \max(\exp(\hat{g}_c(x)) - \epsilon, 0.05 \cdot \sigma_c)$.
2. **Validation-Only Conformal Calibration:**
   - On `val` corrupted cycles (`mask_faulty_channels(val_df, mask_df)`), compute normalized conformity scores $r_i = |y_i - \hat{y}_i| / \hat{s}_c(x_i)$.
   - Compute finite-sample conformal quantile $q_c = \text{Quantile}_{\lceil (n+1)(1-\alpha) \rceil / n}(r_1, \dots, r_n)$.
3. **Inference & Evidence-Gated Abstention:**
   - $\text{half\_width}_c(x) = q_c \cdot \hat{s}_c(x)$, $\text{width}_c(x) = 2 \cdot \text{half\_width}_c(x)$.
   - Abstain if `n_healthy_neighbors < min_healthy_sensors` OR `width_c(x) > abstain_width_ratio * sigma_c`.

## 3. Provenance & Recovery Integration
- Update `VeyraPipeline` (`src/veyra/pipeline.py`) with optional `uncertainty_estimator` (default `None` for 100% backward compatibility) to emit `prediction_uncertainty` and `validation_status` in `provenance_records` (`AGENTS.md` §5).
- Update `SensorRecoveryMonitor.step()` (`src/veyra/reliability/recovery.py`) with optional `conformal_half_width: float | None = None` so returning sensors can be validated against `[rec_mean - half_width, rec_mean + half_width]` when provided (default `None` preserves existing behavior).

## 4. Controlled Experiment (`scripts/run_p10_uncertainty_experiment.py`)
Compare `HomoscedasticConformal` (`ConformalUncertaintyEstimator`) vs `HeteroscedasticConformal` (`HeteroscedasticConformalEstimator`) on `EXP-001` `test` split (`alpha=0.10`, `min_healthy_sensors=8`, `abstain_width_ratio=2.0`):
- Empirical coverage (overall & per-group `G=8` mean/std)
- Mean interval width (raw & normalized by `sigma_c`)
- Selective MAE vs. Unselective MAE and Risk-Coverage AURC.
