# VEYRA — Phase 2 (`DEFECT-E1`) Remediation Report

**Task:** Resolve rejected-value & training-median substitution contamination across `RAEGCRPipeline`, `SensorExplanationRecord`, `ForensicDecisionRecord`, and Dashboard views.  
**Status Verdict:** **PASS (`37/37` targeted regression & invariance tests pass; `ruff check` clean)**

---

## 1. Root Cause & Verified Defect

1. In `src/veyra/ra_egcr/pipeline.py` (`_fuse_and_gate`), when `EvidenceGate` issued `REJECT` or a channel was `MISSING_UNFLAGGED`, `gated_reconstructed_means` properly contained `NaN`, **but `fused_means` silently substituted `self.train_medians_[ch]` (`0` NaNs)** and was fed directly into `ReliabilityConditionDiagnoser.predict_with_confidence()`.
2. Consequently, on cycles with `1–4` `REJECT` channels where `mean_rel >= 0.90`, `diagnosis_decision_states` could still emit unconditional `DecisionState.SUPPORTED` while operating over fixed training medians.
3. In `src/veyra/product/explanations.py` (`build_sensor_explanations`) and `src/veyra/intelligence/provenance.py`, rejected entries (`gate_decision == "REJECT"`) set `reconstructed_value = None` **but still populated `uncertainty_lower`, `uncertainty_upper`, `uncertainty_width`, and `reconstruction_method = "RA_EGCR_MultiPathway"`** (`UNAVAILABLE` unflagged missing channels also emitted `"DIRECT_OBSERVATION"`).
4. **Dashboard Misclassification Discovered During Test Verification:** `overview.py:267`, `sensor_intelligence.py:180/236/245`, and `evidence_audit.py:29-31` checked `e.decision_state == "REJECT"`, whereas `build_sensor_explanations()` assigns `e.decision_state = "RECONSTRUCTION_REJECTED"`. Rejected estimates therefore fell through to `"UNAVAILABLE"` / `"OBSERVED"` labels in the UI and audit table.

---

## 2. Exact Value Lifecycle & Smallest Safe Corrections

Enforced explicit `OBSERVED` / `RECONSTRUCTED` / `INFERRED` / `UNAVAILABLE` / `REJECTED` lifecycle across all layers while preserving backward compatibility for callers expecting dense `fused_means`:

1. **`src/veyra/ra_egcr/pipeline.py`:**
   - Added `gated_fused_means` (exact observed finite values + accepted/degraded reconstructions, **`NaN` on `REJECT` and `MISSING_UNFLAGGED`**) and `median_fallback_mask` (explicit `bool` matrix marking every training-median fallback cell) on `RAEGCRResult` (defaults `None` for mock backward compatibility).
   - Preserved dense `fused_means` (verifying `test_p22_ra_egcr.py:177` & `p34_2` contract compatibility) while feeding **median-free `gated_fused_means`** into `ReliabilityConditionDiagnoser` (`train_df` OOF loop + `run()`). Empirical probe across `test_df` (`828` rows) confirmed `0` prediction flips (`Predictions identical: True`) because `HistGradientBoostingClassifier` handles `NaN` natively.
   - Blocked unconditional `DecisionState.SUPPORTED` on diagnosis whenever `fallback_mask.any(axis=1)` (`REJECT`/`MISSING_UNFLAGGED` forces `SUPPORTED_WITH_UNCERTAINTY`), and forced `diagnosis_abstain=True` / `INSUFFICIENT_EVIDENCE` whenever remaining non-fallback channels drop below `min_healthy_sensors` (`8`) or `< 3` modalities.
   - Enriched `provenance_records` with `value_lifecycle` (`"OBSERVED"`, `"RECONSTRUCTED"`, `"UNAVAILABLE"`, `"REJECTED"`), `median_fallback_used`, and `accepted_value` (`None` on `REJECT`/`UNAVAILABLE`, keeping `fused_mean` for `test_p35` parity).
2. **`src/veyra/product/explanations.py` & `src/veyra/intelligence/provenance.py`:**
   - Added `gate_decision` and `value_lifecycle` fields on `SensorExplanationRecord`.
   - Withheld `uncertainty_lower = None`, `uncertainty_upper = None`, `uncertainty_width = None` whenever `reconstructed_value is None` (`REJECT`), set `reconstruction_method = "NONE_REJECTED"` (and `"NONE_UNAVAILABLE"` on unflagged missing `orig_val is None`), and masked `uncertainty_*` & `selected_reconstruction_expert = "NONE_REJECTED"` in `build_forensic_decision_traces()`.
3. **Dashboard Views (`overview.py`, `sensor_intelligence.py`, `evidence_audit.py`, `recovery_studio.py`):**
   - Updated `_classify_provenance_kind`, KPI counters, and card displays to match `value_lifecycle == "REJECTED"` / `gate_decision == "REJECT"` / `decision_state in ("REJECT", "RECONSTRUCTION_REJECTED")`.
   - Updated `Recovery Studio` trace plotting (`lines 485-522`) to use `gated_reconstructed_means` masked by `gate_decisions != "REJECT"` so rejected intervals are never plotted.

---

## 3. Verification Results

- **Lint:** `ruff check tests/test_defect_e1_rejected_contamination.py` & `--ignore E501` across all `7` modified files -> **`All checks passed!`**.
- **Targeted Tests (`37` total across `7` test modules):** **`37 passed`** in `83.38s` (`test_defect_e1_rejected_contamination.py`, `test_p10_uncertainty_provenance.py`, `test_p22_ra_egcr.py`, `test_p23_audit_regressions.py`, `test_p34_2_evidence_states.py`, `test_p35_algorithmic_optimizations.py`, `test_phase3_reliability_matrix.py`).
