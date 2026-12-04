# P20: Defect Remediation Report

**Phase:** `P20` (`EXP-T020`)  
**Date:** 2026-12-01

## 1. Key Code Remediations
- **Recovery State Machine & Conformal Validation (`DEF-001`, `DEF-008` — `src/veyra/reliability/recovery.py`):**
  - `DEGRADED -> HEALTHY` can no longer bypass neighbor/conformal validation (`agrees_with_neighbors`, `recovery_prob_thresh`, `required_clean_cycles`).
  - Added `abstain` and `np.isfinite(conformal_half_width)` guards to `SensorRecoveryMonitor.step()`.
  - Updated `evaluate_recovery_episodes()` to mask co-occurring detector-flagged neighbors, report `recovery_completion_rate`, detect `false_readmissions` when `state == HEALTHY` during `true_fault == 1`, and accept `uncertainty_estimator`.
  - **Empirical Discovery:** Fixing the `true_fault == 1` blind spot exposed that `2.0 * sigma` allowed `100%` false re-admission on `val` (`step 11` of `PS5` and `TS3`), whereas passing `ConformalUncertaintyEstimator` `conformal_half_width` (`0.0287` bar vs `0.8924` residual; `0.2740` °C vs `11.5596` residual) genuinely reduces `false_readmission_rate` to **`0.0`**.
- **Diagnosis, Detection, Fusion & Uncertainty (`DEF-002`, `DEF-003`, `DEF-005`, `DEF-006`, `DEF-007`, `DEF-012`, `DEF-013`):**
  - `ReliabilityConditionDiagnoser` now treats `NaN` `reliability_scores` as abstention (`skipna=False`), aligns indices, and supports `<ch>` or `<ch>_mean`.
  - All 3 ML detectors (`MLSensorFaultDetector`, `AugmentedMissingnessDetector`, `ConsistencyAwareDetector`) handle single-class training targets safely and raise `RuntimeError` when unfitted.
  - `ReliabilityAwareFusion.fuse()` computes width-scaled positive reliability (`0.5 * width_factor`) for accepted reconstructions instead of `min(1 - fault_prob, 0.5)`.
  - `evaluate_uncertainty_and_abstention()` supports `HeteroscedasticConformalEstimator`, guards empty inputs, and reports `selective_interval_coverage` + `acceptance_rate`.
  - `CrossSensorHGBReconstructor` and `CrossSensorRidgeReconstructor` filter `np.isfinite(y)` natively, removing duplicate fitting code from `consistency_features.py`.
- **Unified Pipeline & Dashboard (`DEF-004`, `DEF-009`):**
  - `UnifiedVeyraPipeline` validates non-empty/unique-index inputs, gates unflagged `NaN` `<ch>_mean` as `INSUFFICIENT_EVIDENCE` (`reliability = 0.0`), syncs `provenance_records` in `run_sequence()`, and vectorizes `run_sequence()` per channel (`14` calls instead of `14 * N`).
  - `dashboard/app.py` removes early `return` in Tab 2 so Tabs 3–5 always render; `tests/test_t021_dashboard_smoke.py` asserts `not at.error` and tests Tab 2 selectbox interaction.
- **Documentation & Traceability (`DEF-014`):**
  - Updated `P11`, `P14`, `P18`, and `P19` reports for exact metric traceability (`0.0469` sample std), `[M4]` qualification, and `p14_p10_per_sensor_coverage.csv` disclosure.
