# P21.1: Group-Level & Per-Sensor Conformal Uncertainty Investigation

**Phase:** `P21.1`  
**Script & Artifacts:** `scripts/run_p21_1_uncertainty_investigation.py`, `p21_1_group_coverage.csv`, `p21_1_sensor_diagnostics.csv`, `p21_1_fault_coverage.csv`

---

## 1. Root Cause of `group_id = 9` (`0.8110`), `TS2` (`0.75`), and `PS1` (`0.76`) Under-Coverage

1. **Val-to-Test Residual Tail Shift (Distribution Shift Across Disjoint Regime Groups):**
   - On `val` (`n = 40..58` samples/sensor across `8` val groups):
     - `TS2` `q90_norm_res = 0.4933` (`n = 52`) -> on `test` (`n = 44`), `q90_norm_res = 1.1595` (**`2.35x` larger**).
     - `PS1` `q90_norm_res = 0.3693` (`n = 41`) -> on `test` (`n = 50`), `q90_norm_res = 0.7988` (**`2.16x` larger**).
     - `VS1` `q90_norm_res = 2.8049` (`n = 58`) -> on `test` (`n = 45`), `q90_norm_res = 6.8903` (**`2.46x` larger**).
     - `FS2` `q90_norm_res = 0.5450` (`n = 45`) -> on `test` (`n = 63`), `q90_norm_res = 0.8074` (**`1.48x` larger**).
   - Conversely, `PS3` (`val q90 = 10.953` vs `test q90 = 0.857`) and `PS4` (`val q90 = 4.954` vs `test q90 = 1.088`) had heavier tails on `val` than `test`, causing `test` over-coverage (`0.978`, `0.972`) and `100%` abstention at `abstain_width_ratio = 0.45`.
2. **Why `group_id = 9` (`cooler = 3`, `n = 127`) Under-Covers (`0.8110`):**
   - `group_id = 9` is an unseen `cooler = 3` regime combination in `test` with `mean_abs_err = 1.1131` and `mean_norm_res = 0.8786` (vs `0.315`–`0.510` in all other `7` test groups). Both `HomoscedasticConformal` and `HeteroscedasticConformal` achieve identical `0.8110` coverage on `group_id = 9` because global per-channel conformal quantiles $q_c$ cannot adapt to unseen regime-level tail shifts.

## 2. Appropriateness of Conformal Assumptions & Calibration Justification
- **Exchangeability Violation:** `val` and `test` have disjoint `group_id`s, lag-1..3 temporal autocorrelation, and multiple synthetic fault variants per `parent_cycle_index`. Therefore, finite-sample marginal split-conformal coverage (`0.9156` vs `0.90` target) is **empirically observed on average**, not a distribution-free conditional guarantee.
- **Is Group-Conditional / Sensor-Cooler Mondrian Calibration Justified?** With only `n = 40..58` `val` samples per sensor across `3` cooler blocks (`~13–19` samples per `(sensor, cooler)` cell, spanning only `2–3` `val` groups per cooler), per-cell Mondrian quantiles at $\alpha = 0.10$ have high variance and collapse to `max(val)` (`q_level >= 1.0`). Thus, we document this regime-shift limitation honestly rather than overclaiming conditional guarantees.
