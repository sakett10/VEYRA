# P26: Evidence Provenance & Forensic Decision Traces

**Phase:** `P26`  
**Date:** 2026-12-01  
**Implementation:** `src/veyra/intelligence/provenance.py` (`ForensicDecisionRecord`, `build_forensic_decision_traces`)

---

## 1. Structured Schema & Reproducibility
`ForensicDecisionRecord` captures all 25 required fields from `RAEGCRResult` (and optional `AdaptiveReconstructionSystem` + `DynamicSensorTrustManager` outputs):
- Identity & context: `decision_id`, `timestamp_or_cycle`, `target_sensor`, `operating_regime`, `model_version`, `calibration_version`.
- Observation & fault attribution: `original_value` (`None` when missing), `detected_fault_type` (`NONE`, `MISSING`, `MISSING_UNFLAGGED`, `CORRUPTED_FAULT`), `fault_severity`.
- Reliability & evidence: `sensor_reliability_before`, `sensor_reliability_after`, `supporting_sensors`, `supporting_modalities`, `rejected_evidence`.
- Experts & uncertainty: `selected_reconstruction_expert`, `expert_predictions`, `expert_disagreement`, `reconstructed_value` (`None` when `REJECT`), `uncertainty_lower`, `uncertainty_upper`, `uncertainty_width`.
- Governance: `evidence_gate_state`, `decision_reason`, `recovery_state`.

Verified in `tests/test_p26_intelligence.py` and `scripts/run_p26_evaluation.py` (`70` records generated for `5` cycles $\times$ `14` sensors).
