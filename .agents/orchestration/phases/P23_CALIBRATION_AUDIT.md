# P23.3: Conformal Calibration, Gating & Recovery Audit

**Phase:** `P23.3`  
**Date:** 2026-12-01  
**Auditor:** Independent `reliability-engineer` + Orchestrator Verification  
**Scope:** `src/veyra/ra_egcr/{conformal,gating,reliability,recovery,pipeline}.py`, `scripts/run_p22_evaluation.py`, and `experiments/results/p22/`.

---

## 1. Calibration & Coverage Findings

| Metric / Slice | `P10_Homoscedastic` | `P21_Heteroscedastic` | `P22_RA_EGCR` | `Ablation_NoRegime` | `Ablation_HealthyExpandedCal` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Overall Mean Sensor Coverage** | `0.9199` | `0.9082` | **`0.9296`** | — | `0.8756` |
| **Min Sensor Coverage** | `0.7500` | `0.7143` | **`0.8043`** (`EPS1`) | — | `0.7460` (`FS2`) |
| **Group 9 Coverage (`cooler=3`, n=127)** | `0.8110` | `0.8346` | **`0.9213`** | `0.8189` | `0.8110` |
| **Min Group Coverage** | `0.8110` | `0.8346` | **`0.8462`** (`group=25`) | — | `0.8000` |
| **Sparse Cells (`n < 9`)** | — | — | `2` (`(3,PS3)` n=7, `(3,TS4)` n=8) | — | `0` |

### Key Conclusions
1. **Verified Group 9 Recovery:** `Ablation_NoRegime` achieves only `0.8189` on `group_id = 9` (`mean_width = 4.04`), whereas `P22_RA_EGCR` reaches `0.9213` (`mean_width = 11.31`), confirming that regime stratification drives the Group 9 recovery.
2. **High — `include_healthy_masked=True` Optimism:** Pooling single-masked healthy `val` rows drops mean coverage to `0.8756` (`FS2 = 0.7460`, `Group 9 = 0.8110`). Fixed in P23.7 by changing `conformal.py:179` default to `False`.
3. **Medium — Macro-Averaged Coverage & Per-Sensor Under-Coverage:** `overall_coverage` (`0.9296`) is an unweighted 14-sensor mean (`run_p22_evaluation.py:715`), masking 4 sensors below `0.90`: `EPS1` (`0.8043`), `FS2` (`0.8413`), `PS2` (`0.8421`), and `VS1` (`0.8667`).
4. **Medium — Hardcoded `abstain_rate = 0.0` in `p22_conformal_sensor_comparison.csv`:** `_eval_conformal_on_df` (`run_p22_evaluation.py:92-102`) sets `abstain = False` for `P22_RA_EGCR` instead of evaluating `EvidenceGate`.

---

## 2. Evidence Gate, Reliability & Sequential Recovery Findings

1. **High (`gating.py:70-73, 90-93`, fixed in P23.7):**
   - `y_cross_modal = NaN` previously yielded `path_discrepancy = 0.0` (passing agreement). Fixed to `np.inf` and `pathway_disagree = True`.
   - Extreme cross-modal disagreement never triggered `REJECT`. Fixed by adding `reject_pathway_thresh = 25.0`.
2. **High (`gating.py:66-68`, open):** Global width thresholds (`accept_width_ratio=0.45`, `reject_width_ratio=0.65`) cause `38.2%` rejection on `FS1` under `AllOther13Sensors` despite `norm_mae = 0.0120`, while rejecting only `3.16%` on under-covered `EPS1`.
3. **High (`recovery.py:97-102`, fixed in P23.7):** `prev_state == HEALTHY` previously ignored `gate_rejected`, `new_ewma`, and `|obs - rec| > hw`, and clamped `ewma` to `0.5`. Fixed to transition to `QUARANTINED` on `gate_rejected`, `DEGRADED` on sustained residual exceedance (`new_ewma > ewma_thresh` and `|obs - rec| > hw`), and reset `recovery_attempts = 0` after `required_clean_cycles` clean `HEALTHY` cycles.
4. **High (`recovery.py:75, 84-88`, open):** `gate_rejected=True` due to wide conformal intervals (`norm_width > 0.65` on `FS1`/`VS1`) still blocks recovery when `EvidenceGate` rejects on width.
5. **Verified (`reliability.py:34-43`):** `DynamicReliabilityEstimator.score_observed` cleanly removes the redundant `exp(-0.1 * max(0, |z| - 2))` multiplier.
