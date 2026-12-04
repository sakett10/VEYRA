# P17: Dashboard and Application Engineering

**Phase:** `P17` (`EXP-T017`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** (`test_t021_dashboard_smoke.py` `AppTest` passed `1/1`, `ruff` clean; live Chrome DevTools unavailable due to `DevToolsActivePort` ENOENT)

## Implemented Improvements (`dashboard/app.py`)
- Wired `load_veyra_system()` to `UnifiedVeyraPipeline(cv_splits=2)` instead of `EXP-001` baseline-only components.
- Built 5 functional tabs covering all P17 sections A–G:
  1. `System Overview & Evaluation`: `EXP-001` metrics + `P09/P14`, `P10/P14`, `P11/P14` ablation charts/tables with safe missing-file fallbacks.
  2. `Sensor Intelligence & Detection`: Live `UnifiedVeyraPipeline` per-sensor `decision_state`, `fault_prob`, `reliability_score`, `consistency_abs_z`, fixed `corrupted_sensors` `NaN` display, and `len(subset) <= 1` slider guard.
  3. `Reconstruction Lab & Provenance`: Observed vs. fused means, `lower`/`upper`/`half_width` conformal error-bar plot, `contributing_sensors`, `reconstruction_method`, and `validation_status`.
  4. `Equipment Diagnosis`: Live `cooler`, `valve`, `pump`, `accumulator` predictions, confidences, abstentions, and `DecisionState`s.
  5. `Recovery Monitoring`: Live `UnifiedVeyraPipeline.run_sequence()` recovery state and `conformal_half_width` trace.
- Upgraded `tests/test_t021_dashboard_smoke.py` to `streamlit.testing.v1.AppTest`, verifying all 5 tabs render without exceptions (`1 passed in 81.51s`).
