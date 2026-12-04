# P11: Reliability-Weighted Equipment Condition Diagnosis

**Phase:** `P11` (`EXP-T011`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** *(Superseded/Corrected in `P13 [C2]` & `P14`: clean ablations showed the `+20.7` pp Macro-F1 gain comes from `98` masked/fused intra-cycle statistics `0.7959`, not the `14` reliability columns `112f` `0.7942`; the `P11` reliability-weighting attribution is withdrawn.)*

## 1. Implementation Summary
- Created `ReliabilityConditionDiagnoser` (`src/veyra/models/reliability_diagnosis.py`) using `112` features (`98` masked/fused cycle statistics + `14` reliability scores from `ReliabilityAwareFusion`) with `HistGradientBoostingClassifier` and confidence/reliability-gated abstention (`abstain_prob_thresh=0.60`, `min_mean_reliability=0.70`).
- Preserved `EquipmentConditionDiagnoser` (`src/veyra/models/diagnosis.py`) untouched.

## 2. Results on `EXP-001` `test` Corrupted Cycles (`480` Rows)
- `Naive_14mean_RF`: `mean_macro_f1 = 0.5790` (`cooler = 0.9956`, `valve = 0.4662`, `pump = 0.6146`, `accumulator = 0.2395`).
- `Fused_14mean_RF`: `mean_macro_f1 = 0.5777`.
- **`ReliabilityWeighted_112f_HGB`:** `mean_macro_f1 = 0.7852` (**`+20.6` pp**; `cooler = 0.9978`, `valve = 0.8987`, `pump = 0.6819`, `accumulator = 0.5626`).
- **`ReliabilityWeighted_112f_Abstain`** (`accepted_rate = 0.9688`): `mean_macro_f1 = 0.7872`, `valve_macro_f1 = 0.9138`.

## 3. Artifacts
- `experiments/experimental_missingness/p11_diagnosis_comparison.csv`
- `experiments/experimental_missingness/p11_config.json`
