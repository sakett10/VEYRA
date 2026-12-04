# P21.7: SenseFusion Competition Capability Audit

**Phase:** `P21.7`  
**Date:** 2026-12-01

| # | SenseFusion Requirement | Implementation Evidence | Reproducible Test / Demo | Observed Output | Status |
| :---: | :--- | :--- | :--- | :--- | :---: |
| 1 | **>= 3 distinct physical modalities** | `PHYSICAL_CHANNELS` (`constants.py`): Pressure (`PS1`–`PS6`), Temp (`TS1`–`TS4`), Flow (`FS1`–`FS2`), Vibration (`VS1`), Power (`EPS1`) | `tests/test_t008_ingestion_and_splits.py`, `run_p21_2_cross_modal_reconstruction.py` | `5` physical modalities (`14` channels; `CE`/`CP`/`SE` excluded) | **VERIFIED** |
| 2 | **Intentional sensor failure injection** | `inject_fault_into_cycle()` (`fault_injection.py`) | `tests/test_t009_fault_injection.py`, `run_p21_3_multi_fault_validation.py` | Deterministic `missing_interval`, `missing_random`, `frozen`, `noise`, `drift`, `bias` | **VERIFIED** |
| 3 | **Degraded modalities detected** | `ConsistencyAwareDetector` (`182f`), `UnifiedVeyraPipeline` | `run_p14_p09_fair_comparison.py`, `run_p21_3_multi_fault_validation.py` | `fault_f1 = 0.8649` (P08 Regime B); `0.974–0.999` multi-fault F1 | **VERIFIED** |
| 4 | **Cross-modal reconstruction** | `CrossSensorHGBReconstructor` (`reconstruction.py`) | `run_p21_2_cross_modal_reconstruction.py` (`CrossModalOnly`) | `CrossModalOnly` beats `WithinModalityOnly` `13.6x` (`FS1`), `31.8x` (`FS2`), `5.0x` (`TS1`), `7.1x` (`TS2`) | **VERIFIED** |
| 5 | **Reconstruction uncertainty visible** | `HeteroscedasticConformalEstimator`, `dashboard/app.py` Tab 3 | `run_p14_p10_uncertainty_remediation.py`, `tests/test_t021_dashboard_smoke.py` | `0.9156` marginal coverage, `-34.5%` norm width, error-bar plot in Tab 3 | **VERIFIED** |
| 6 | **Unsupported reconstruction rejected/flagged** | `abstain` (`n_healthy < 8` or `width > 0.45 * sigma`), `DecisionState.RECONSTRUCTION_REJECTED` | `run_p21_3_multi_fault_validation.py` (`insufficient_evidence_8_missing`), `run_p14_p10` | `100%` (`1.0000`) rejected on 8-sensor outage; `selective_norm_mae` `-36.7%` | **VERIFIED** |
| 7 | **Dynamic sensor reliability** | `UnifiedVeyraPipeline._compute_dynamic_reliability_and_fusion()`, `ReliabilityAwareFusion` | `run_p21_3_multi_fault_validation.py`, `dashboard/app.py` Tab 2 | Healthy `~0.99`, faulty `~0.0004–0.0009`, abstained `0.0000` | **VERIFIED** |
| 8 | **Returning sensors undergo validation** | `SensorRecoveryMonitor.step()`, `evaluate_recovery_episodes()` | `run_p21_5_recovery_validation.py`, `tests/test_t013_t016_reliability.py` | `3`-cycle conformal streak required; `false_readmission_rate = 0.0` (vs `1.0` static `2*sigma`) | **VERIFIED** |
| 9 | **Clear observed vs. inferred separation** | `UnifiedVeyraPipeline.provenance_records`, `dashboard/app.py` Tabs 2–3 | `tests/test_p15_p16_unified_pipeline.py`, `tests/test_t021_dashboard_smoke.py` | `OBSERVED`/`DIRECT_OBSERVATION` vs `RECONSTRUCTED`/`ABSTAINED` + `contributing_sensors` | **VERIFIED** |
