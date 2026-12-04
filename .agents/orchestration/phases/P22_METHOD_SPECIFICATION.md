# P22.2: RA-EGCR Method Specification

**Phase:** `P22.2`  
**Method:** Regime-Aware Evidence-Gated Conformal Reconstruction (`RA-EGCR`)  
**Implementation:** `src/veyra/ra_egcr/`

---

## 1. Overview

`RA-EGCR` replaces global per-sensor conformal calibration, single-pathway reconstruction, double-counted reliability scoring, and single-step recovery checks with six modular components:

1. **Operating-Regime Estimator** (`src/veyra/ra_egcr/regime.py` — `OperatingRegimeEstimator`)
2. **Dual-Pathway Reconstructor** (`src/veyra/ra_egcr/reconstruction.py` — `MultiPathwayReconstructor`)
3. **Regime-Aware Conformal Calibrator** (`src/veyra/ra_egcr/conformal.py` — `RegimeAwareConformalEstimator`)
4. **Evidence Gate** (`src/veyra/ra_egcr/gating.py` — `EvidenceGate`, `GateDecision`)
5. **Non-Double-Counting Dynamic Reliability Estimator** (`src/veyra/ra_egcr/reliability.py` — `DynamicReliabilityEstimator`)
6. **Sequential Recovery State Machine** (`src/veyra/ra_egcr/recovery.py` — `SequentialRecoveryMonitor`)

---

## 2. Component Specifications

### 2.1 `OperatingRegimeEstimator`
- **Inputs:** $98$ physical channel summary features (`14` channels $\times$ `7` stats), with faulty channels masked to `NaN`. Never reads `profile.txt` at inference.
- **Training:** Fit on `train` healthy cycles augmented with (a) random channel masking (`mask_prob=0.20`) and (b) whole-modality masking (`pressure`, `power`, `flow`, `temperature`, `vibration`).
- **Outputs:** `regime_id` ($\hat{g}_i \in \{3, 20, 100\}$), `probs` ($\hat{p}(X_i)$), `max_prob`, normalized `entropy` $H_{\text{reg}} \in [0, 1]$, and `uncertain` (`max_prob < 0.70`).

### 2.2 `MultiPathwayReconstructor`
- **Pathway A (Primary):** `HistGradientBoostingRegressor` trained on `train_healthy` with mixed random (`mask_prob=0.20`) + whole-modality masking (specifically masking all same-modality peers on 50% of modality-masked rows).
- **Pathway B (Strict Cross-Modal):** `HistGradientBoostingRegressor` trained strictly on `cross_modal_feature_cols(ch)` (all physical channels outside `SENSOR_MODALITY[ch]`).
- **Physical Bounds:** Records `(min, max)` of `<ch>_mean` on `train_healthy` for downstream plausibility gating.

### 2.3 `RegimeAwareConformalEstimator`
- **OOF Difficulty Model:** 4-fold `GroupKFold` on `train_healthy` with both random and whole-modality masking, predicting $\log(\epsilon + |y - \hat{y}_{\text{oof}}|)$. Scale floored at $0.05 \sigma_j^{\text{train}}$.
- **Calibration:** Computes $S(i, j) = |y_{i,j} - \hat{y}_{i,j}| / \hat{\sigma}_{i,j}$ on `val` (both `fault_mask_j == 1` rows and, when `include_healthy_masked=True`, healthy validation cycles with target $j$ masked).
- **Sparse-Cell Handling:** If $n(g, j) < \lceil (1-\alpha)/\alpha \rceil$ ($= 9$ for $\alpha = 0.10$), sets `sparse_fallback = True` and uses conservative $\max(q_{\text{cell}}, q_{\text{sensor}})$ rather than silently claiming a group-specific guarantee.
- **Regime-Uncertain Handling:** If `uncertain == True`, uses $\max_{g: \hat{p}_g \ge 0.10} q_{\text{eff}}(g, j)$ and flags `regime_uncertain = True`.

### 2.4 `EvidenceGate` (`ACCEPT` / `DEGRADED` / `REJECT`)
- **`REJECT`:** Fails donor sufficiency (`n_healthy_neighbors < 8` or `n_healthy_cross_modal < 1`), fails physical plausibility (`y_primary` outside `[train_min - sigma, train_max + sigma]`), or `norm_width > reject_width_ratio (0.65)`. Fused output is NOT imputed from the regressor (`gated_reconstructed_means` = `NaN`, `reliability = 0.0`).
- **`DEGRADED`:** Passes `REJECT` checks, but triggers any of: `norm_width > accept_width_ratio (0.45)`, `path_discrepancy > 2.0`, `sparse_fallback`, `regime_uncertain`, or `same_modality_lost` (when target modality has $>1$ sensor and $0$ healthy same-modality peers remain).
- **`ACCEPT`:** All gates pass strictly.

### 2.5 `DynamicReliabilityEstimator`
- **Observed Healthy:** $(1 - \hat{p}_{i,j}^{\text{fault}}) \cdot (1 - 0.15 H_{\text{reg}})$ — does not double-count `consistency_abs_z`.
- **Reconstructed:** `0.0` for `REJECT`; $[0.05, 0.25]$ for `DEGRADED`; $[0.05, 0.50]$ for `ACCEPT`, scaled by conformal width ratio, same-modality donor retention, and $(1 - 0.15 H_{\text{reg}})$.

### 2.6 `SequentialRecoveryMonitor`
- Tracks `(state, clean_streak, ewma_res, recovery_attempts)` per sensor.
- Requires `required_clean_cycles + min(recovery_attempts, 3)` consecutive cycles passing `not is_missing`, `not gate_rejected`, `fault_prob < 0.30`, `|obs - rec| <= conformal_half_width`, and `ewma_res <= 0.85` before transitioning `QUARANTINED -> RECOVERING -> HEALTHY`.
