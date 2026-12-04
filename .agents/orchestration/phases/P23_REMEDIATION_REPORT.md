# P23.7: Remediation Report

**Phase:** `P23.7`  
**Date:** 2026-12-01  
**Scope:** Targeted remediation of verified Critical and High defects in `src/veyra/ra_egcr/`.

---

## 1. Fixes Implemented & Verified

| Defect ID | Severity | File(s) Modified | Fix Summary | Regression Test |
| :--- | :---: | :--- | :--- | :--- |
| **C2-a / H-cal** | `Critical/High` | `src/veyra/ra_egcr/conformal.py` (`line 179`) | Changed `RegimeAwareConformalEstimator.fit_calibration` default from `include_healthy_masked=True` to `False`, preventing accidental pooling of single-masked healthy rows that caused optimistic under-coverage (`0.8756` mean, `0.7460` `FS2`). | `test_conformal_default_excludes_healthy_masked` |
| **H1-n0** | `High` | `src/veyra/ra_egcr/conformal.py` (`lines 216-222`) | Changed `n == 0` calibration fallback from hardcoded `q = 1.0` to `float("inf")` so uncalibrated channels produce infinite width and are rejected by `EvidenceGate`. | `test_conformal_zero_calibration_rows_returns_inf_and_rejects` |
| **H-gate-1 / L2** | `High` | `src/veyra/ra_egcr/gating.py` (`lines 27-39, 72-76, 93-95`) | Fixed `~xm_finite` (`NaN` `y_cross_modal`) to set `path_discrepancy = np.inf` and `pathway_disagree = True` (never silent `0.0` agreement); added `reject_pathway_thresh = 25.0` so extreme cross-modal disagreement triggers `REJECT`. | `test_evidence_gate_nan_cross_modal_and_extreme_disagreement` |
| **H-rec-1 / M-rec-1** | `High` | `src/veyra/ra_egcr/recovery.py` (`lines 97-107`) | Fixed `prev_state == HEALTHY` to transition to `QUARANTINED` on `gate_rejected=True`, transition to `DEGRADED` on sustained residual exceedance (`new_ewma > ewma_thresh` and `|obs - rec| > hw`), removed artificial `min(new_ewma, 0.5)` clamp, and reset `recovery_attempts = 0` after `required_clean_cycles` consecutive clean `HEALTHY` cycles. | `test_recovery_healthy_residual_guard_and_attempt_reset` |

---

## 2. Open / Documented Limitations (Deferred to Future Work)
1. **C1 (Proof Conditioning & Predicted-Regime Calibration):** `P22_MATHEMATICAL_FOUNDATIONS.md` Theorem 1 / Proposition 2 proof text should be updated to state the $1 - \alpha - \delta_{\text{reg}}$ union bound (removing the unproved $(1-\alpha)(1-\delta_{\text{reg}})$ step) and clarify that `RAEGCRPipeline` calibrates on $\hat{g}_i$.
2. **C2-b (`parent_cycle_index` duplication `1.056x`):** `val_df` fault rows have a `1.0564` mean duplication factor across `parent_cycle_index`.
3. **H-gate-width / H-rec-width:** Global `accept_width_ratio = 0.45` / `reject_width_ratio = 0.65` still cause `38.2%` width-based rejection on `FS1` (`AllOther13Sensors`) and can block recovery on wide-interval sensors; per-sensor width calibration is recommended for `P24`.
4. **Adversarial Multi-Fault Detector Recall (`0.680`):** `ConsistencyAwareDetector` misses `95.98%` of `FS1` noise faults in `missing_plus_drift_plus_noise`.
