# P25: Competing Adaptive Reconstruction Experts Report

**Phase:** `P25`  
**Date:** 2026-12-01  
**Implementation:** `src/veyra/intelligence/adaptive_experts.py` (`TemporalExpertReconstructor`, `AdaptiveReconstructionSystem`, `ReconstructionExpert`)  
**Evaluation Script & Artifacts:** `scripts/run_p25_evaluation.py`, `experiments/results/p25/p25_experts_summary.csv`, `p25_experts_by_sensor.csv`

---

## 1. Competing Experts & Selection Design

1. **Temporal Expert (`TEMPORAL`):** Strictly causal AR(1) + regime `Ridge` model fit on `train_healthy` ordered by `(group_id, cycle_index)`. Outputs `NaN` (ineligible) when causal `t-1` (`prev_means`) is unavailable.
2. **Cross-Modal Expert (`CROSS_MODAL`):** Strict cross-modal `MultiPathwayReconstructor.cross_modal_models_` excluding all same-modality and virtual (`CE, CP, SE`) channels.
3. **Regime-Conditioned Expert (`REGIME_CONDITIONED`):** `MultiPathwayReconstructor.primary_models_`, gated by conformal calibration adequacy (`sparse_fallback == False` and `regime_uncertain == False`).
4. **Statistical Expert (`STATISTICAL`):** `CrossSensorRidgeReconstructor` (`StandardScaler + Ridge(alpha=10.0)`), plus `MedianImputerReconstructor` non-ML baseline.
5. **Disagreement Handling:** Normalized spread across finite eligible experts `spread / max(half_width, 0.05 * sigma)` flags `disagree_degraded` (`> 2.0`) and `disagree_reject` (`> 15.0`).

---

## 2. Empirical Comparison on Identical `test_df` Fault Rows (`p25_experts_summary.csv`)

| Expert | Mean Norm MAE | Mean MAE | Mean RMSE | Mean Coverage | `EPS1` MAE |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`RA_EGCR`** (`MultiPathway` Primary) | **`0.02899`** | **`0.5523`** | **`0.7228`** | **`0.9291`** | **`6.4225`** |
| `CrossModal_Expert` | `0.03416` | `0.6132` | `0.8350` | `0.9084` | `6.9988` |
| `Adaptive_Selector` | `0.05899` | `0.7235` | `0.9873` | `0.8879` | `6.9988` |
| `Temporal_Expert` (causal `t-1` + median fallback) | `0.09035` | `3.8074` | `8.3909` | `0.8913` | `44.8163` |
| `Statistical_Expert` (`CrossSensorRidge`) | `0.09118` | `0.9736` | `1.4910` | `0.7136` | `8.7660` |
| `Median_Baseline` | `0.62315` | `8.2910` | `10.2856` | `0.2698` | `74.1520` |

## 3. Honest Conclusion
- **`RA_EGCR` outperforms `Adaptive_Selector` on `test_df`** (`0.02899` vs `0.05899` norm MAE, `0.9291` vs `0.8879` coverage), because `MultiPathwayReconstructor` is trained with random + whole-modality masking whereas excluding `REGIME_CONDITIONED` on `sparse_fallback`/`regime_uncertain` rows forces `Adaptive_Selector` onto higher-error fallbacks.
- Accordingly, `RA_EGCR` is preserved as the primary default reconstructor, while `AdaptiveReconstructionSystem` provides competing expert predictions and explicit disagreement diagnostics.
