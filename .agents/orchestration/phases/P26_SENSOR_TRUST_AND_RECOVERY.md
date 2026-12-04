# P26: Dynamic Sensor Trust Management & Recovery Validation

**Phase:** `P26`  
**Date:** 2026-12-01  
**Implementation:** `src/veyra/intelligence/trust_lifecycle.py` (`DynamicSensorTrustManager`, `TrustLifecycleState`, `TrustStepRecord`)  
**Evaluation Script & Artifact:** `scripts/run_p26_evaluation.py`, `experiments/results/p26/p26_trust_lifecycle.csv`

---

## 1. 7-State Trust Lifecycle & Transition Rules

`HEALTHY -> SUSPECT -> DEGRADED -> QUARANTINED -> RECOVERING -> VALIDATED -> HEALTHY`
- Every transition produces an explicit `TrustStepRecord` (`prev_state`, `new_state`, `trust_score`, `clean_streak`, `ewma_res`, `recovery_attempts`, `reason`).
- **Missingness or `n_healthy_cross_modal < 1`:** Forces `QUARANTINED`, `trust_score = 0.0`, `clean_streak = 0`.
- **Recovery Hysteresis:** `QUARANTINED -> RECOVERING` requires `looks_clean` (`not gate_rejected`, `fault_prob < 0.30`, `|obs - rec| <= hw`, `ewma_res <= 0.85`). Reaching `VALIDATED` requires `3 + min(attempts, 3)` consecutive clean cycles; `VALIDATED -> HEALTHY` requires an additional confirmation cycle. Any failure during `RECOVERING` or `VALIDATED` returns to `QUARANTINED` and increments `recovery_attempts`.

## 2. Empirical Validation (`recovery_episodes.csv`)

| Split | `n_episodes` | Completion Rate | Mean Delay (Cycles) | False Re-admission Rate |
| :--- | :---: | :---: | :---: | :---: |
| `val` | `4` | **`1.0`** | `5.0` | **`0.0`** |
| `test` | `4` | **`1.0`** | `5.5` | **`0.0`** |

- Unit tests (`tests/test_p26_intelligence.py`) verify all 7-state transitions, `VALIDATED` failure demotion with escalation, and `n_healthy_cross_modal == 0` quarantine enforcement.
