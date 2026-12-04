# P20 Persistent Defect Register (Final)

**Phase:** `P20` (`EXP-T020`)  
**Updated:** 2026-12-01

| Defect ID | Severity | Component | Description | Status | Verification |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `DEF-001` | **HIGH** | `src/veyra/reliability/recovery.py` | `DEGRADED -> HEALTHY` bypassed validation/clean-streak; missing `abstain` & `conformal_half_width` finiteness guard. | **RESOLVED** | `test_def001_*` (`51 passed`) |
| `DEF-002` | **HIGH** | `src/veyra/models/reliability_diagnosis.py` | `NaN` `reliability_scores` bypassed abstention; `build_reliability_diagnosis_features` skipped `<ch>_mean` & misaligned indices. | **RESOLVED** | `test_def002_*` (`51 passed`) |
| `DEF-003` | **HIGH** | `detection.py`, `augmented_detector.py`, `consistency_detector.py` | Single-class `predict_proba` `IndexError`; unfitted `KeyError`. | **RESOLVED** | `test_def003_*` (`51 passed`) |
| `DEF-004` | **HIGH** | `dashboard/app.py`, `tests/test_t021_dashboard_smoke.py` | Early `return` in Tab 2 blanked Tabs 3–5; `AppTest` omitted `not at.error` & interactions. | **RESOLVED** | `AppTest` (`51 passed`) |
| `DEF-005` | **HIGH** | `src/veyra/reliability/uncertainty.py`, `__init__.py` | `selective_coverage` misnamed; `evaluate_uncertainty_and_abstention` lacked `HeteroscedasticConformalEstimator` & empty-set support. | **RESOLVED** | `test_def005_*` (`51 passed`) |
| `DEF-006` | **HIGH** | `src/veyra/reliability/fusion.py` | Inverted reconstruction reliability `min(1 - fault_prob, 0.5)`; hardcoded `14`. | **RESOLVED** | `test_p14_remediations.py` (`51 passed`) |
| `DEF-007` | **HIGH** | `src/veyra/models/reconstruction.py`, `consistency_features.py` | Missing `np.isfinite(y)` filter in `fit()`; duplicated HGB fit; `evaluate_reconstruction` empty-set warning. | **RESOLVED** *(scope `<ch>_mean`-only & bounds documented)* | `test_def007_*` (`51 passed`) |
| `DEF-008` | **HIGH** | `src/veyra/reliability/recovery.py`, `tests/test_t013_t016_reliability.py` | `evaluate_recovery_episodes` omitted `uncertainty_estimator`, co-occurring neighbor masking, and `true_fault == 1` false re-admissions (`false_readmission_rate` was `1.0` under `2*sigma`, drops to `0.0` with `conformal_half_width`). | **RESOLVED** | `test_t013_t016_reliability.py` (`51 passed`) |
| `DEF-009` | **MEDIUM** | `src/veyra/unified_pipeline.py` | `run_sequence` provenance staleness & O(N×14) loop; empty/duplicate-index validation; `NaN` `<ch>_mean` residual coerced to `0.0`; `assert` guards. | **RESOLVED** | `test_def009_*` (`51 passed`) |
| `DEF-010` | **MEDIUM** | `src/veyra/data/ingestion.py`, `src/veyra/synthetic/fault_injection.py` | Missing shape/empty/1-sample/`inf` guards. | **RESOLVED** | `test_def010_*` (`51 passed`) |
| `DEF-011` | **MEDIUM** | `src/veyra/experimental/consistency_features.py` | Missing `channel_scales`, empty `tr_healthy`, and unique-index checks. | **RESOLVED** *(unmasked neighbor leakage documented)* | `test_p09_consistency.py` (`51 passed`) |
| `DEF-012` | **MEDIUM** | `src/veyra/reliability/heteroscedastic_uncertainty.py` | `fit_calibration` before `fit_difficulty` silently fell back to `sigma`; missing `alpha` check. | **RESOLVED** *(`group_id=9` `0.8110` & `r=0.45` `PS3/PS4` 100%-abstention documented)* | `test_def012_*` (`51 passed`) |
| `DEF-013` | **MEDIUM** | `src/veyra/models/detection.py`, `src/veyra/experimental/hybrid_detector.py` | `StatisticalFaultDetector` `nan` stats & `half_delta` missingness; `HybridMissingnessDetector.route_mask` `nansum` on `NaN`s. | **RESOLVED** | `test_def013_*` (`51 passed`) |
| `DEF-014` | **MEDIUM** | `P11`, `P14`, `P18`, `P19` phase reports | `P14` `[M4]` overclaim & missing per-sensor coverage disclosure; `P11` supersession note; `P18` std `0.0472 -> 0.0469`; `P19` dispersion. | **RESOLVED** | Static inspection |
| `DEF-015` | **LOW** | `src/veyra/synthetic/fault_injection.py`, `src/veyra/data/splits.py` | `clean_control` `is_synthetic=True`; `validate_split_manifest` `primary`/`A2`/`A3` scope. | **DOCUMENTED** *(preserved to keep frozen CSVs unchanged)* | Static inspection |
