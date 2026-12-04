# P23.8: Final Verification & Verdict

**Phase:** `P23.8` (Targeted Statistical Remediation)  
**Date:** 2026-12-01  
**Baseline Reference:** `HEAD a723b28`  
**Final Verdict:** **`CONDITIONAL PASS`** *(Core statistical procedures corrected and verified; specific per-sensor under-coverage and non-i.i.d. limitations remain honestly documented)*

---

## 1. Independent Verification Summary

| Check | Command / Scope | Result | Notes |
| :--- | :--- | :---: | :--- |
| **Full `pytest` suite** | `python -m pytest -q` | **`68 passed in 280.25s`** | Ran after functional code changes; includes `test_t021_dashboard_smoke.py` (`AppTest`), P01–P21 (`51`), P22 (`10`), P23 (`4`), and P23.8 (`3`). |
| **P22/P23/P23.8 tests (post-format)** | `python -m pytest -q tests/test_p22_ra_egcr.py tests/test_p23_audit_regressions.py tests/test_p23_8_remediation.py` | **`17 passed in 85.76s`** | Ran after final line-wrapping edit; includes calibration reproducibility and parent-cycle deduplication tests. |
| **`ruff` lint check** | `python -m ruff check src/veyra/ra_egcr scripts/run_p23_8_*.py tests/test_p22_ra_egcr.py tests/test_p23_audit_regressions.py tests/test_p23_8_remediation.py` | **`All checks passed!`** | Ran after final edit. |
| **Type checks (`mypy`)** | `mypy` | **Not installed** | Verified via `ruff` and runtime tests. |
| **Patch hygiene** | `git diff --check` | **`PASS` (exit `0`)** | Ran after final edit. |
| **Preserved SHA-256 hashes (`5/5`)** | `Get-FileHash -Algorithm SHA256 ...` | **`5/5 MATCH`** | `synthetic_benchmark_14ch.csv`, `detection_metrics.csv`, `benchmark_summary.json`, `missingness_aware_benchmark_154f.csv`, `benign_missingness_benchmark_154f.csv`. |
| **Independent Reviews** | `research-agent` (math proofs), `reliability-engineer` (calibration/gating/FS1) | **Complete** | Read-only reviews; all findings incorporated below. |

---

## 2. Explicit Classification of Claims & Status

1. **Resolved:**
   - **Calibration Consistency & Deduplication:** `RAEGCRPipeline.fit()` freezes `detector_`, applies `_apply_std_plausibility_guard`, and passes detector `selection_masks` + `deduplicate_by_parent=True` into `RegimeAwareConformalEstimator.fit_calibration()`, eliminating oracle-mask mismatch and `1.0564x` parent-cycle duplication (`sparse_cells` updated honestly from `2` to `7`).
   - **Mathematical Proof Clarification:** Resolved the exact distinction between the disproved `P22` Theorem 1 / product bound $(1-\alpha)(1-\delta_{\text{reg}})$, the true-$G$ union bound $1-\alpha-\delta_{\text{reg}}$, and the actual $\hat{G}$-conditional Mondrian calibration implemented in `RAEGCRPipeline`.
   - **`FS1` Multi-Fault Detection (`missing_plus_drift_plus_noise`):** `train`-derived physical variance plausibility guard (`std > train_std_max_ + 1.0 * sigma`) raises `FS1` recall from `0.0402` to **`1.0000`** (`Fault-F1`: `0.7150 -> 0.8996`) with **`0.0000`** `FS1` FAR on `test_clean` and `equipment_degradation_only`, and unchanged `benign_test` FAR (`0.0171`).
   - **Sensor-Specific Width Gates (`val`-only):** Reduced `FS1` `AllOther13Sensors` rejection (`0.3822 -> 0.2443`) and `VS1` rejection (`0.5115 -> 0.1695`) while preserving `1.0000` rejection on `insufficient_evidence_8_missing`.
2. **Improved but Unresolved:**
   - `FS2` coverage improved (`0.8413 -> 0.8730`) but remains below `0.90`.
   - `EPS1` (`0.8043`, `87.0%` `ACCEPT` rate), `PS2` (`0.8684`), `VS1` (`0.8667`), `TS2` (`0.8864`), and `group_25` (`0.8615`) remain below `0.90` on `test_df`.
3. **Empirically Supported:**
   - Overall mean sensor coverage (`0.9291`), `group_id = 9` coverage (`0.9134`), monotonic selective risk (`ACCEPT` `0.0175` < `DEGRADED` `0.0644` < `REJECT` `0.0765` norm error), `FS1` multi-fault recall (`1.0000`), and `1.0000` 8-sensor outage rejection.
4. **Mathematically Proved (under explicit assumptions):**
   - Finite-sample quantile $k = \lceil (n+1)(1-\alpha) \rceil$ ($n \ge 9$), true-$G$ union bound $1 - \alpha - \delta_{\text{reg}}$ under $G$-conditional exchangeability, and $\hat{G}$-conditional / marginal $1-\alpha$ coverage under joint `val`/`test` exchangeability with frozen `train` models.
5. **Unsupported:**
   - `P22` Theorem 1 ($\{G_{\text{test}}=g, \hat{g}=g\}$) and product bound $(1-\alpha)(1-\delta_{\text{reg}})$ (disproved by `Uniform(0,1)` counterexample).
   - Literal finite-sample `90%` guarantees on VEYRA `test` (violated by disjoint `group_id`s, lag-1..3 autocorrelation, `group_id=9` shift, and `val`-calibrated detector thresholds), sparse-cell ($n < 9$) group guarantees, and uniform `90%` per-sensor/per-group conditional coverage.

---

## 3. Governance
- `P24` is **not** started. Preserved `P21`, `P22`, and `P23` reports/results remain untouched.
