# P09 Experimental Design Specification: Cross-Sensor Physical Consistency Residuals & Threshold Calibration

## 1. Problem Definition
P07 and P08 established three core limitations of single-cycle statistical (`98f`) and missingness (`56f`) detectors:
1. Non-missing `drift` and `frozen` faults remain hard to detect (`frozen` recall `< 0.50`; `drift` regressed under `154f`).
2. Under unseen benign missingness (`Regime A`), `154f` and `Hybrid` suffer `63.2%` benign-missing-sensor FAR (`158/250`) because `missing_fraction > 0` acts as a shortcut.
3. Hardcoded `threshold = 0.5` ignores `val`-split calibration and PR-AUC operating-point trade-offs.

## 2. Technical Basis & Leakage-Safe Design
For each physical channel $c \in \{1..14\}$, a `CrossSensorHGBReconstructor` trained **strictly on healthy `train` rows** (`fault_type == "healthy"`) predicts $\hat{\mu}_c$ from the **other 13 channels** (`91` statistical features, never using channel $c$ itself and never using `val`/`test` data).
- **Important Leakage Guard:** If `CrossSensorHGBReconstructor` is fit on `train` healthy rows and then evaluated on `train` rows to generate training features for the detector, in-sample overfitting of `CrossSensorHGBReconstructor` on `train` would make `train` residuals artificially smaller than `val`/`test` residuals!
  - **Solution (Out-of-Fold Group-Aware Cross-Fitting on `train`):** Fit `4`-fold **group-aware** (`GroupKFold` / `StratifiedGroupKFold` over `train` `group_id`s) `CrossSensorHGBReconstructor` models on `train` healthy rows to generate **out-of-fold** $\hat{\mu}_c^{\text{OOF}}$ for `train` rows, and fit the full-`train` `CrossSensorHGBReconstructor` on all `train` healthy rows for `val` and `test` rows!
  - This guarantees zero `group_id` leakage AND prevents residual-distribution shift between `train` and `val`/`test`.
- **28 New Consistency Features (`14 × 2`):**
  1. `ch_consistency_signed_z`: $(\text{obs\_mean}_c - \hat{\mu}_c) / \sigma_c$ (`NaN` if $\text{obs\_mean}_c$ is `NaN`, handled natively by `SimpleImputer`/`HistGradientBoostingClassifier`).
  2. `ch_consistency_abs_z`: $|\text{obs\_mean}_c - \hat{\mu}_c| / \sigma_c$.
  Where $\sigma_c$ is loaded from `data/synthetic/channel_scales_train.json` (fit on `train` only).
- **Total Features:** `182` (`98` statistical + `56` missingness + `28` cross-sensor physical consistency).

## 3. Threshold Calibration (`val` Only)
- Evaluate both `threshold = 0.5` (fixed parity) AND `val`-calibrated per-sensor thresholds maximizing `fault_f1` on `val` (grid `0.10..0.90` step `0.05`, never touching `test`).
- Also report threshold-free `PR-AUC` (`average_precision_score`) on `test`.

## 4. Controlled Experiments
Compare on `P08` (`benign_missingness_benchmark_154f.csv`, `test` `1,134` rows, `G = 8` groups) across both **Regime A** (unseen benign missingness) and **Regime B** (benign-aware training):
1. `Baseline_98f` (`threshold=0.5`)
2. `Augmented_154f` (`threshold=0.5`)
3. `Consistency_182f` (`threshold=0.5`)
4. `Consistency_182f_ValCal` (`val`-calibrated per-sensor thresholds)

Report pooled metrics, `PR-AUC`, per-fault recall (`frozen`, `drift`, `bias`, `noise`, `missing_*`), benign-missingness FAR, and group-level (`G = 8`) paired differences with bootstrap 95% CIs (`n_boot=2000`).
