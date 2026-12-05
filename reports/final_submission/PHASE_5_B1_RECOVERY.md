# Phase 5: Sequential Recovery & Holdover Enforcement Remediation (`DEFECT-B1`)

**Date:** 2026-12-04  
**Scope:** End-to-end integration of `SequentialRecoveryMonitor` with `RAEGCRPipeline.run_sequence()`, holdover quarantine enforcement, causal peer-residual isolation, outage deadlocks, explanations/UI synchronization, and regression testing.

---

## 1. Root Cause Analysis

Before remediation, sequential runs exhibited three coupled gaps:

1. **Product workflow bypass & unflagged holdover leakage (`DEFECT-B1`):** Multi-cycle analysis via `run_analysis_into_state()` invoked single-cycle `ra.run()` instead of `ra.run_sequence()`. Even within `run_sequence()`, returning `QUARANTINED`, `MISSING`, and `RECOVERING` sensors whose single-cycle `detector_masks == 0` were left unmasked in `eff_masks` and fed raw unverified readings into peer reconstructions, diagnosis models, and provenance records (`PRESENT_AND_HEALTHY` instead of `PRESENT_AND_SUSPECT` / `SENSOR_RECOVERY_PENDING`).
2. **Spurious cascade & post-outage EWMA poisoning in `SequentialRecoveryMonitor` (`recovery.py`):**
   - When `gate_rejected=True` (e.g., an active multi-sensor outage forcing `EvidenceGate` to `REJECT`), `SequentialRecoveryMonitor.step()` still folded `|obs - rec| / hw` from the rejected cross-modal prediction into `ewma_res`, inflating EWMA above `ewma_thresh` (`2.186` -> `1.108` at the next step) and delaying post-outage validation.
   - `bounded_res = min(norm_res, 2.0)` only clamped residual spikes when `fault_prob >= recovery_prob_thresh`, so unflagged fault continuations while `prev_state in (QUARANTINED, MISSING)` (`norm_res > 10`) pushed `ewma_res` above `5.9` and stalled genuine recovery.
   - Passing `gate_rejected=True` for `HEALTHY` unflagged channels (e.g. singleton vibration `VS1` with `mask=0, fault_prob=0.0`) falsely quarantined healthy channels (`VS1`, `TS2..TS4`) during normal runs and outages.
   - Holdover rows previously reused unmasked peer predictions (`rec_mat`), so an unflagged holdover channel (e.g. `TS2` at `s=5,6` of `test_ep_05_TS2_genuine` with `+11.5 °C` error) poisoned healthy peer predictions (`PS5, PS6, TS3, TS4`) and triggered cascading false quarantines.

---

## 2. Implemented Changes

- **`src/veyra/ra_egcr/recovery.py` (`L55-76`):**
  - Ignored rejected gate predictions in EWMA updates (`if valid_vals and not gate_rejected:` else `new_ewma = 1.0`, `agrees = False`).
  - Clamped `min(norm_res, 2.0)` whenever `fault_prob >= self.recovery_prob_thresh` **or** `prev_state in (SensorState.QUARANTINED, SensorState.MISSING)`, eliminating unbounded EWMA lag during unflagged continuations while keeping the clamp monotonic and fault-safe.
- **`src/veyra/ra_egcr/pipeline.py` (`RAEGCRResult`, `_compute_diagnosis_outputs`, `run_sequence`):**
  - Added `recovery_states` and `holdover_uncertainty_intervals` to `RAEGCRResult`.
  - Refactored `run_sequence()` into a **causal per-row holdover loop**:
    - On any cycle with unflagged `QUARANTINED`, `MISSING`, or `RECOVERING` channels (`holdover_row`), re-evaluates `eff_masks` (masking holdover channels) via `_fuse_and_gate()` and refreshes peer residual baselines from `row_masked` so unflagged returning/quarantined channels cannot contaminate healthy peers.
    - Passes `gate_rejected=False` only when `prev_st == SensorState.HEALTHY` and `base_masks == 0` (preserving `test_p23` invariants while preventing false quarantine of healthy singleton/peer sensors during transient cross-modal rejections).
    - Keeps strict `eff_masks` holdover gating whenever `>= min_healthy` verified peers remain (`n_eff_healthy >= 8`) or during active outages (`n_base_healthy < 8`); only breaks mutual post-outage deadlock for `RECOVERING` candidate transitions after active faults clear (`n_base_healthy >= 8`), while keeping holdover masking active for downstream diagnosis (`diagnosis_abstain=True`) until recovery streak completes.
    - Synchronizes `gated_reconstructed_means`, `gated_fused_means`, `fused_means`, `median_fallback_mask`, `reliability_scores`, `gate_decisions`, `diagnosis_*`, `holdover_uncertainty_intervals`, and `provenance_records` without altering raw observations.
- **`src/veyra/product/explanations.py`, `dashboard/state.py`, `dashboard/views/sensor_intelligence.py`, `dashboard/views/evidence_audit.py`:**
  - Wired multi-cycle `run_sequence()` execution in `run_analysis_into_state()` (`len(feature_df) > 1`) and persisted `recovery_states` / `recovery_trace`.
  - Exposed explicit `RECOVERING`, `QUARANTINED`, `MISSING`, `DEGRADED`, and `Holdover` lifecycle states and withheld raw observations cleanly without mutating raw evidence.

---

## 3. Verification Results

- **`ruff check` (`pipeline.py`, `recovery.py`, `explanations.py`, `state.py`, `sensor_intelligence.py`, `evidence_audit.py`, `test_defect_b1_sequential_recovery.py`, `--ignore E501`):** `All checks passed!`
- **`pytest tests/test_defect_b1_sequential_recovery.py tests/test_p22_ra_egcr.py tests/test_p23_audit_regressions.py tests/test_phase4_deterministic_demo.py tests/test_phase4_ui_transformation.py tests/test_t021_dashboard_smoke.py -v` (`task-1966`):** **21 passed, 0 failed in 86.54s.**
  - Verified full 7-state lifecycle + attempt escalation (`test_b1_state_machine_full_lifecycle_failed_recovery_and_escalation`).
  - Verified `run_analysis_into_state` + holdover masking + reintegration (`test_ep_05_TS2_genuine` cleanly enters `QUARANTINED`, holds out `RECOVERING` steps `>=1` with `SENSOR_RECOVERY_PENDING` & `RA_EGCR_MultiPathway_Holdover`, and recovers to `HEALTHY`).
  - Verified 8-peer simultaneous outage blocks unsafe `PS1` reintegration (`QUARANTINED`, `gate=REJECT`, `median_fallback=True`, `diagnosis_abstain=True`) and allows staged `RECOVERING` post-outage clearance without skipping directly to `HEALTHY`.
  - Verified deterministic 3-minute live demo (`test_deterministic_3min_demo_is_reproducible_and_verified`, `step_9 == RECOVERING`) and Streamlit UI smoke tests.
- **`pytest tests/test_p26_intelligence.py tests/test_p35_algorithmic_optimizations.py tests/test_p34_2_evidence_states.py -v` (`task-1971`):** **19 passed, 0 failed in 24.90s.**
