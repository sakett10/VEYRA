# P20: Final Verification & Mission Gate Report

**Phase:** `P20` (`EXP-T020`)  
**Date:** 2026-12-01  
**Git `HEAD`:** `a723b28`  
**P20 Mission Gate Verdict:** **`CONDITIONAL PASS`** *(0 Critical, all 8 High and 6 Medium code/doc defects resolved and verified; `group_id = 9` conformal under-coverage `0.8110`, per-sensor `TS2`/`PS1` under-coverage, synthetic-only data, and unavailable live Chrome `DevToolsActivePort` remain explicitly documented limitations)*

---

## 1. Software & Regression Verification
- `python -m pytest -q`: **`51 passed in 184.08s (0:03:04)`** (includes `tests/test_p20_comprehensive_regressions.py` + `tests/test_t021_dashboard_smoke.py` `Streamlit AppTest`).
- `python -m ruff check src tests dashboard scripts/...`: **`All checks passed!`** (`RUFF_EXIT=0`).
- `git diff --check`: exit `0`.

## 2. Preserved Dataset & Baseline Hashes (`5/5` Verified)
- `data/synthetic/synthetic_benchmark_14ch.csv`: `6279a89c86ad425e0d6789ca5a1a41353bcab1305b03eacc75b82fcd9de2f543`
- `experiments/results/detection_metrics.csv`: `fe3f5f077bd8f2ffe3c82f794349950b55513382d13ca062c8fd2b095bae12e5`
- `experiments/results/benchmark_summary.json`: `caf97c0201d46689aaec646ce6778c9e22ee60728775386a792728bb2c54bcbb`
- `data/experimental/missingness_aware_benchmark_154f.csv`: `7436aed91902198deffaa98e09313a2102a42eaf68d1862af79c49d3db59b6df`
- `data/experimental/benign_missingness_benchmark_154f.csv`: `08ddf8ee3fb77a3ed5e8a6dd3f2b9d3bb53526772b067f2c2cc968b0e42dc4a8`

## 3. Known Remaining Limitations (Why `CONDITIONAL PASS`)
1. `group_id = 9` conformal under-coverage (`0.8110` vs `0.90`) and per-sensor under-coverage (`TS2=0.75`, `PS1=0.76`) remain open conformal calibration limitations.
2. Live Chrome DevTools browser verification could not connect (`DevToolsActivePort` ENOENT); UI runtime verified via `Streamlit AppTest`.
3. All sensor faults and benign missingness are synthetic injections on UCI Hydraulic Systems (`ID 447`); not production-certified.
