# P14: Defect Remediation and Reliability Refinement

**Phase:** `P14` (`EXP-T014`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** *(all P13 Critical & Major defects remediated except `[M4]` `group_id = 9` under-coverage `0.8110`, which is documented as a known limitation in P19/P20 and deferred to Mondrian conformal calibration)*

---

## 1. Remediations Implemented

1. **[C1] Fixed `ReliabilityAwareFusion.fuse()` (`src/veyra/reliability/fusion.py`):**
   - `fuse()` now masks detected-faulty channels (`mask_faulty_channels(df, masks)`) and passes `feature_df=masked_inputs.loc[is_faulty]` when `uncertainty` is `HeteroscedasticConformalEstimator`.
   - `HeteroscedasticConformalEstimator.predict_intervals()` (`src/veyra/reliability/heteroscedastic_uncertainty.py`) now raises `ValueError` if `feature_df is None`, eliminating silent `sigma` fallback.
2. **[M1] Unconfounded P09 Comparison (`scripts/run_p14_p09_fair_comparison.py`):**
   - Added `Augmented_154f_ValCal` (identical `val`-only threshold calibration) and explicit `noise_recall` / `bias_recall` reporting.
   - **Result:** `Consistency_182f_ValCal` outperforms `Augmented_154f_ValCal` on `fault_f1` in both Regime A (`0.7841` vs `0.7693`) and Regime B (`0.8649` vs `0.8415`), driven by `bias_recall` (`0.8671` vs `0.7343` in Regime B, `+13.3` pp).
3. **[M5, M6] Active Abstention Gate & Per-Sensor/Per-Fault Coverage (`scripts/run_p14_p10_uncertainty_remediation.py`):**
   - Added `p14_p10_per_sensor_coverage.csv` and `p14_p10_per_fault_coverage.csv`.
   - Evaluated `abstain_width_ratio = 0.45` (`15.95%` abstention): `selective_norm_mae` drops `-36.7%` (`0.03206 -> 0.02029`), while `rejected_norm_mae` is `0.09407` (`4.64x` higher than accepted).
   - **Per-sensor & per-fault disclosure (`p14_p10_per_sensor_coverage.csv`, `p14_p10_per_fault_coverage.csv`):** Under `Heteroscedastic_r0.45`, per-sensor coverage is below `0.90` on `TS2` (`0.75`), `PS1` (`0.76`), `VS1` (`0.80`), and `FS2` (`0.857`), and `bias` fault coverage is `0.888`. Moreover, `r=0.45` abstentions concentrate on `PS3` (`100%`), `PS4` (`100%`), and `VS1` (`51.1%`), with `0%` abstention on the other 11 channels.
4. **[C2, M7, M8, Moderate #6] Native NaNs, OOF Detector Features, & Clean P11 Ablations (`src/veyra/models/reliability_diagnosis.py`, `scripts/run_p14_p11_diagnosis_ablations.py`):**
   - Removed `SimpleImputer(add_indicator=True)` from `ReliabilityConditionDiagnoser` so `HistGradientBoostingClassifier` handles masked `NaN`s natively.
   - Replaced in-sample `fusion.fuse(train_df)` with `4`-fold `GroupKFold` OOF detector/fusion features.
   - **Clean Ablation Result (`test_corrupted`):**
     - `Naive_14mean_RF`: `0.5790` -> `Fused_14mean_RF`: `0.5822` -> `Naive_14mean_HGB`: `0.5884` -> **`MaskedFused_98f_HGB`: `0.7959`** -> `ReliabilityWeighted_112f_HGB`: `0.7942`.
     - **Scientific Correction:** The `+20.7` pp Macro-F1 gain (`0.5884 -> 0.7959`) comes from **98 masked/fused intra-cycle statistics**, not from appending the 14 reliability scores (`98f` `0.7959` vs `112f` `0.7942`). However, the confidence/reliability abstention gate (`Accepted`: `0.7988` at `96.67%` vs `Rejected`: `0.3314` on `test_corrupted`; `0.8153` vs `0.2403` on `test_clean`) effectively filters low-reliability predictions.

## 2. Regression Tests
- `tests/test_p14_remediations.py`: `2 passed` (verifies `HeteroscedasticConformalEstimator` raises on `feature_df=None`, works end-to-end inside `ReliabilityAwareFusion.fuse()`, and `ReliabilityConditionDiagnoser` handles native `NaN`s).
