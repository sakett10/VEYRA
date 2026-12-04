# P13: Independent Scientific and Technical Audit Report

**Phase:** `P13` (`EXP-T013`)  
**Date:** 2026-12-01  
**Overall Audit Verdict:** **`FAIL` / Remediation Required Before Downstream Integration (`P14`)**  
*(All train/val/test splits are leak-free, but 2 Critical and multiple Major methodological, integration, and dashboard defects were uncovered and must be fixed in P14.)*

---

## 1. Consolidated Findings by Severity

### Critical (`2`)
1. **[C1 — `P13.3`] `ReliabilityAwareFusion.fuse()` Silently Breaks `HeteroscedasticConformalEstimator` (`src/veyra/reliability/fusion.py:45-49`):**
   - `fuse()` calls `self.uncertainty.predict_intervals(...)` **without** `feature_df`. When `HeteroscedasticConformalEstimator` is passed, `predict_intervals()` falls back to global `channel_scales_[ch]` while multiplying by normalized `q_c`, triggering `excessive_width` abstentions and overwriting `fused_means` with `train_medians`.
2. **[C2 — `P13.3`] Confounded P11 Diagnosis Comparison (`0.5790 -> 0.7852`) (`scripts/run_p11_diagnosis_experiment.py`):**
   - Comparing `Naive_14mean_RF` (`0.5790`) to `ReliabilityWeighted_112f_HGB` (`0.7852`) simultaneously changed model family (`RF` vs `HGB`), features (`14` means vs `98` stats), training set (`train_healthy` vs `train_df`), `14` reliability scores, and `SimpleImputer(add_indicator=True)`.
   - **Action:** The claim that `+20.6` pp Macro-F1 is attributable specifically to reliability weighting is **withdrawn** pending clean ablations (`14mean_HGB`, `98f_HGB` without reliability, `112f_HGB` with OOF detector features) in P14.

### Major (`10`)
- **[M1 — `P13.1`] Confounded P09 `ValCal` Comparison:** `ValCal` was applied to `Consistency_182f` but not `Augmented_154f`; uncalibrated `Consistency_182f` vs `Augmented_154f` showed no significant `fault_f1` gain (`+0.0010` Regime A, `-0.0006` Regime B).
- **[M2 — `P13.1`] Unmasked Neighbor Corruption & Regime B Mean Bias:** `_compute_residuals` feeds unmasked corrupted neighbor channels into `CrossSensorHGBReconstructor`, and Regime B healthy training includes partial-sample `benign_missing_*` means.
- **[M3 — `P13.1`] Regime A Generalisation Failure:** `Consistency_182f` does not fix `benign_missing_sensor_far` (`0.628` vs `0.632`) and lowers `micro_pr_auc` (`0.7341 -> 0.7112`).
- **[M4 — `P13.2`] Group-Level Under-Coverage Unresolved:** `group_id = 9` achieves only `0.8110` coverage (`-8.9` pp below `0.90` target) for both conformal estimators.
- **[M5 — `P13.2`] Missing Sensor-Specific & Fault-Specific Coverage:** `p10_*` artifacts omit per-sensor and per-fault coverage, width, and abstention metrics.
- **[M6 — `P13.2`] Dead Abstention Gate in `HeteroscedasticConformal`:** `abstain_width_ratio = 2.0` (`> 8x` mean normalized width `0.2428`) abstains on only `1/652` (`0.15%`), failing to improve `selective_mae` (`0.6195` vs `0.6186`).
- **[M7 — `P13.3`] In-Sample Detector Circularity in P11 Training:** `fusion.fuse(train_df)` evaluates `MLSensorFaultDetector` in-sample on `train_df`, creating train/test reliability distribution mismatch.
- **[M8 — `P13.3`] Missing P11 Ablations & Rejected-Subset Evaluation:** No `98f_HGB` vs `112f_HGB` ablation, no clean-test evaluation, and no rejected-subset metrics (`accumulator` dropped `0.5626 -> 0.5539` under abstention).
- **[M9 — `P13.4`] Dashboard Still Wired to `EXP-001` Baselines + Missing `AppTest`/Browser Verification:** `dashboard/app.py` does not wire P09–P11 models, and `test_t021_dashboard_smoke.py` only runs `exec_module` without `AppTest`.
- **[M10 — `P13.4`] Missing Live Uncertainty & Provenance in Dashboard Tab 2:** Tab 2 omits conformal intervals (`lower`, `upper`, `half_width`), raw vs. fused comparison, `contributing_sensors`, `reconstruction_method`, and `validation_status`.

### Moderate (`14`)
- `P13.1`: Mean-only consistency residuals hurt `frozen` recall (`0.4676 -> 0.4245` significant in Regime B); unconstrained `ValCal` hits grid boundaries (`0.10`/`0.90`) and doubles FAR (`0.032 -> 0.064`); missing per-sensor & `noise`/`bias` breakdown in `p09_*`.
- `P13.2`: Exchangeability violated by shared `parent_cycle_index` & regime groups; `fit_difficulty` neighbor-masking/log-scale bias; uncalibrated `neighbor_factor` in `ConformalUncertaintyEstimator`; oracle `fault_mask` in calibration/eval & misnamed `selective_coverage` in `uncertainty.py`.
- `P13.3`: `SimpleImputer(add_indicator=True)` overrides HGB native NaN handling; missing confusion matrices & class-imbalance metrics.
- `P13.4`: `nan` displayed for `corrupted_sensors` on healthy rows; `st.slider` crash risk when `len(subset) <= 1`; `EquipmentConditionDiagnoser` unused in `main()`; missing file/empty-state error handling; Tab 3 omits `conformal_half_width`; smoke test checks unused CSVs.

### Minor & Informational
- Split isolation (`train`/`val`/`test` by `group_id` and `parent_cycle_index`) and `channel_scales_train.json` provenance passed across all 4 audits with **zero cross-split leakage**.

---

## 2. Remediation Plan (`P14`)
Proceed immediately to `P14` to resolve `[C1]`, `[C2]`, `[M1]`, `[M4]`–`[M8]`, and dashboard/fusion bugs before integrating the unified `P15` pipeline.
