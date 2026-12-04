# P24: Baseline Verification and Statistical Hardening

**Phase:** `P24`  
**Date:** 2026-12-01  
**Baseline Reference:** `HEAD a723b28`  
**Status:** `COMPLETE` (`PASS` — baseline verified, statistical hardening confirmed)

---

## 1. Repository & Baseline Verification
- **Git `HEAD`:** `a723b28` (no commits/pushes, historical artifacts preserved).
- **Preserved Dataset & Baseline SHA-256 Hashes (`5/5` Match):**
  - `data/synthetic/synthetic_benchmark_14ch.csv`: `6279a89c86ad425e0d6789ca5a1a41353bcab1305b03eacc75b82fcd9de2f543`
  - `experiments/results/detection_metrics.csv`: `fe3f5f077bd8f2ffe3c82f794349950b55513382d13ca062c8fd2b095bae12e5`
  - `experiments/results/benchmark_summary.json`: `caf97c0201d46689aaec646ce6778c9e22ee60728775386a792728bb2c54bcbb`
  - `data/experimental/missingness_aware_benchmark_154f.csv`: `7436aed91902198deffaa98e09313a2102a42eaf68d1862af79c49d3db59b6df`
  - `data/experimental/benign_missingness_benchmark_154f.csv`: `08ddf8ee3fb77a3ed5e8a6dd3f2b9d3bb53526772b067f2c2cc968b0e42dc4a8`
- **Baseline Test Suite:** `python -m pytest -q` -> **`68 passed in 243.69s`**.
- **Statistical Hardening Confirmed (from P23.8):**
  - Frozen-detector `selection_masks` + `deduplicate_by_parent=True` in `RegimeAwareConformalEstimator.fit_calibration()`.
  - `train`-derived `_apply_std_plausibility_guard` (`missing_plus_drift_plus_noise` `FS1` recall `1.0000`, `Fault-F1 = 0.8996`, `0.0000` healthy `FS1` FAR).
  - `val`-calibrated sensor-specific `EvidenceGate` width thresholds (`overall_coverage = 0.9291`, `group_9 = 0.9134`), with remaining per-sensor under-coverage (`EPS1 = 0.8043`, `FS2 = 0.8730`) targeted in `P25` via competing reconstruction experts.
