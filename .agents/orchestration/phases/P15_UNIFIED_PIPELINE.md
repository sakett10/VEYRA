# P15: Unified Intelligence Pipeline Integration

**Phase:** `P15` (`EXP-T015`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** (`test_p15_p16_unified_pipeline.py` passed, `ruff` clean)

## Architecture (`src/veyra/unified_pipeline.py`)
`UnifiedVeyraPipeline` integrates all validated VEYRA stages into one auditable execution flow without duplicate feature computation:
1. **Input Validation (`_validate_inputs`):** Enforces 98 physical channel features (`CE`/`CP`/`SE` and labels excluded).
2. **Missingness & Cross-Sensor Consistency (`CrossSensorConsistencyExtractor`):** Computes 28 OOF-calibrated consistency residuals once.
3. **Fault Detection (`ConsistencyAwareDetector` or `MLSensorFaultDetector`):** Per-sensor fault probabilities and binary masks (`val`-calibrated thresholds).
4. **Faulty-Channel Masking & Reconstruction (`CrossSensorHGBReconstructor`):** Corrupted channels are masked (`mask_faulty_channels`) before reconstruction and diagnosis.
5. **Heteroscedastic Conformal Uncertainty (`HeteroscedasticConformalEstimator`):** Evaluates `feature_df`-conditioned intervals (`lower`, `upper`, `half_width`, `abstain`).
6. **Dynamic Reliability Scoring & Multisensor Fusion:** Scales observed reliability by consistency residual `abs_z` and reconstructed reliability by normalized interval width; abstained reconstructions fall back to `train_medians_` and are tagged `RECONSTRUCTION_REJECTED`.
7. **Reliability-Aware Equipment Diagnosis (`ReliabilityConditionDiagnoser`):** Uses `4`-fold OOF detector/fusion features during `fit()` and emits predictions, confidences, abstentions, and `DecisionState`s.
8. **Auditable Provenance (`provenance_records`) & Sequential Recovery (`run_sequence`):** Emits full sensor-cycle provenance (`AGENTS.md` §5) and conformal-interval recovery tracking.
