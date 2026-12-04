# P16: Advanced Uncertainty, Recovery and Sensor Reliability

**Phase:** `P16` (`EXP-T016`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** (`test_p15_p16_unified_pipeline.py` passed, `ruff` clean)

## Implemented Capabilities
- **Workstream A (Dynamic Sensor Reliability & Recovery):** `UnifiedVeyraPipeline._compute_dynamic_reliability_and_fusion()` computes continuous uncertainty-aware reliability scores (penalizing consistency anomalies `abs_z > 2` on observed sensors and weighting accepted reconstructions by `1 - norm_width / abstain_width_ratio`), and `run_sequence()` tracks `SensorRecoveryMonitor` transitions using `conformal_half_width`.
- **Workstream B & C (Heteroscedastic Reconstruction Uncertainty & Active Abstention):** Integrated `HeteroscedasticConformalEstimator` (`alpha=0.10`, active `abstain_width_ratio=0.45` validated in P14 with `-36.7%` `selective_norm_mae` reduction).
- **Workstream D (Explicit Decision States):** Defined `DecisionState` (`SUPPORTED`, `SUPPORTED_WITH_UNCERTAINTY`, `INSUFFICIENT_EVIDENCE`, `SENSOR_UNRELIABLE`, `RECONSTRUCTION_REJECTED`, `SENSOR_RECOVERY_PENDING`) across both sensor and equipment diagnosis outputs.
