# VEYRA Experimental Orchestration — Decisions

## EXP-D001 — Real-Numeric Dtype Restriction in Missingness Feature Extractor (`P01`)
- **Decision:** Restrict `extract_missingness_features` inputs strictly to `np.integer` and `np.floating` NumPy dtypes, rejecting complex, boolean, string, and object arrays with `ValueError`.
- **Rationale:** Prevents silent imaginary-part truncation (`ComplexWarning`) and rejects non-numeric/boolean inputs cleanly while preserving `NaN` missingness and `±inf` rejection.

## EXP-D002 — Symmetrical Single-Sample Half-Window Convention (`P01`)
- **Decision:** Use `mid = n // 2` (`[:mid]` and `[mid:]`) for `n >= 2`, and evaluate both half-window fractions over the single sample for `n == 1`.
- **Rationale:** Matches `src/veyra/data/ingestion.py` half-window boundaries for `n >= 2` while avoiding `0/0` division when `n == 1`.

## EXP-D003 — Fault-Matched Calibration with Explicit Sparse-Cell Fallback in RA-EGCR (`P22`)
- **Decision:** Default `RAEGCRPipeline.fit()` to `include_healthy_val_calibration=False` with explicit `sparse_fallback=True` when $n(g, j) < \lceil (1-\alpha)/\alpha \rceil$, forcing `DEGRADED` gating rather than silently claiming group-specific guarantees.
- **Rationale:** Empirical ablation showed single-sensor-masked healthy validation cycles under-cover multi-fault test residuals (`0.8755`), whereas fault-matched calibration with conservative fallback achieves `0.9296` overall and `0.9213` on `group_id = 9`.

## EXP-D004 — P23 Audit Fixes for Conformal Fallback, Evidence Gate & Recovery Guards (`P23.7`)
- **Decision:** Default `RegimeAwareConformalEstimator.fit_calibration(include_healthy_masked=False)` and return `float("inf")` when `n == 0`; treat non-finite `y_cross_modal` as `np.inf` discrepancy and reject extreme disagreement (`> 25.0` half-widths) in `EvidenceGate`; enforce `gate_rejected` and sustained EWMA residual exceedance guards in `SequentialRecoveryMonitor` `HEALTHY` state and reset `recovery_attempts` after `required_clean_cycles` clean `HEALTHY` cycles.
- **Rationale:** Prevents silent optimistic under-coverage (`0.8756` mean), uncalibrated `q=1.0` intervals, silent `NaN` cross-modal agreement, and undetected `HEALTHY`-state residual drift while preserving `65/65` tests.

## EXP-D005 — Detector-Matched Deduplicated Calibration, Variance Plausibility Guard & Sensor Width Gates (`P23.8`)
- **Decision:** Freeze `detector_` before calibration and pass `selection_masks` + `deduplicate_by_parent=True` to `RegimeAwareConformalEstimator.fit_calibration()`; add `train_healthy`-bounded `_apply_std_plausibility_guard` (`std > train_std_max + 1.0 * sigma`); and calibrate per-sensor `EvidenceGate` width ratios strictly on `val_df`.
- **Rationale:** Aligns calibration with inference masking, prevents duplicate `parent_cycle_index` inflation, closes the high-variance `FS1` noise blind spot without `test` tuning (`0.0` healthy FAR on `val`/`test_clean`/`equip_deg_only`), and reduces `FS1`/`VS1` false rejection while preserving `100%` 8-sensor outage rejection.

## EXP-D006 — Modular `src/veyra/intelligence/` Package & Preserved `RA-EGCR` Core (`P25`–`P28`)
- **Decision:** Implement P25–P26 capabilities (`JointEquipmentSensorReasoner`, `AdaptiveReconstructionSystem`, `DynamicSensorTrustManager`, `ActiveEvidenceAcquisitionEngine`, `ForensicDecisionRecord`) in `src/veyra/intelligence/` while preserving `src/veyra/ra_egcr/` and `P21` as intact architectural references, and require `> 5%` validation MAE gain before overriding `RA_EGCR` in `AdaptiveReconstructionSystem`.
- **Rationale:** Preserves backward compatibility, avoids destabilizing verified `RA-EGCR` calibration, and raises `Adaptive_Selector` test coverage to `0.9299` (`0.0314` norm MAE).

## EXP-D007 — Conditional Low-Variance Freeze/Clipping Guard & Product Ingestion Package (`P29`)
- **Decision:** Add a `train_healthy`-bounded conditional low-variance freeze/clipping guard in `RAEGCRPipeline._apply_std_plausibility_guard` (requiring `train_std_min > 1e-4` so `PS4` is excluded, plus active cross-modal dynamics) and implement `src/veyra/product/{external_adapter,real_data,explanations}.py` with explicit schema/unit validation and no silent guessing.
- **Rationale:** Resolves `TS1` freeze (`0.0230 -> 1.0000`) and `PS1` clipping (`0.0000 -> 1.0000`) with `0.0000` `val` healthy FAR while providing honest real-data ingestion, external validation, and evidence-grounded explanations.
