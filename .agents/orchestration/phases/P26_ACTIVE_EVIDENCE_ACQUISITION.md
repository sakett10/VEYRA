# P26: Active Evidence Acquisition (Advisory)

**Phase:** `P26`  
**Date:** 2026-12-01  
**Implementation:** `src/veyra/intelligence/evidence_acquisition.py` (`ActiveEvidenceAcquisitionEngine`)  
**Evaluation Script & Artifact:** `scripts/run_p26_evaluation.py`, `experiments/results/p26/p26_evidence_acquisition.csv`

---

## 1. Advisory Counterfactual Engine
- Evaluates counterfactual restoration of each missing/faulty candidate sensor `c` on the frozen `MultiPathwayReconstructor` + `RegimeAwareConformalEstimator` + `OperatingRegimeEstimator`.
- Ranks candidates by expected conformal interval width reduction, breaking ties by same-modality physical relevance, and outputs a human-readable explanation.
- **Boundary:** Strictly advisory; never claims physical sensor actuation or causal identification.

## 2. Strategy Comparison (`PS1` target, `6` sensors masked, `n = 40` `test_clean` cycles)

| Restored Sensors | Strategy | `PS1` MAE | Mean Width |
| :---: | :--- | :---: | :---: |
| `0` | Baseline (no restoration) | `1.2251` | `4.2142` |
| `1` | `Random` | `0.9131` | `4.2142` |
| `1` | `FixedPriority` (starts with `PS2`) | `0.5904` | `4.2191` |
| `1` | **`ActiveAcquisition`** | **`0.5908`** | `4.2142` |
| `2` | `Random` | `0.6600` | `4.2142` |
| `2` | `FixedPriority` | `0.6038` | `4.2142` |
| `2` | **`ActiveAcquisition`** | **`0.6038`** | `4.2142` |

- With `1` sensor restored, `ActiveAcquisition` reduces `PS1` MAE by **`51.8%`** vs `0`-restored (`1.2251 -> 0.5908`) and **`35.3%`** vs `Random` (`0.9131 -> 0.5908`).
