# P23.5: Cross-Modal Reconstruction, Virtual-Channel & Leakage Audit

**Phase:** `P23.5`  
**Date:** 2026-12-01  
**Auditor:** Independent `data-engineer` + Orchestrator Verification  
**Scope:** `src/veyra/ra_egcr/{regime,reconstruction,pipeline}.py`, `scripts/run_p22_evaluation.py`, `experiments/results/p22/p22_cross_modal_evaluation.csv`.

---

## 1. Leakage & Virtual-Channel Verification

| Audit Check | Status | Evidence |
| :--- | :---: | :--- |
| **`OperatingRegimeEstimator` zero `profile.txt` leakage** | `PASS` | `regime.py:38-39, 61, 113` restricts features strictly to the 98 physical sensor summary columns (`PHYSICAL_CHANNELS` $\times$ `CYCLE_FEATURE_SUFFIXES`); fits only on `train_df`. |
| **Strict cross-modal & virtual channel exclusion** | `PASS` | `reconstruction.py:15-23` excludes `CE`, `CP`, `SE` and all same-modality channels (`SENSOR_MODALITY[ch] != target_mod`). |
| **Train/Val/Test split isolation** | `PASS` | `RAEGCRPipeline.fit()` (`pipeline.py:292-403`) fits detector, regime, reconstructor, difficulty, and diagnoser on `train_df`, calibrates thresholds/quantiles on `val_df`, and never touches `test_df`. |
| **Faulty-channel masking at inference** | `PASS` | `pipeline.py:424-426, 447` masks all 7 features of detected-faulty channels via `mask_faulty_channels()` before `predict_regime()` and `_fuse_and_gate()`. |
| **Low finding — OOF `diagnoser_` coupling** | `LOW` | `pipeline.py:342, 385-386` calls `self.regime_estimator_` (fit on full `train_df`) and `self.uncertainty_` (calibrated on `val_df`) inside the `train_df` `GroupKFold` OOF loop for `diagnoser_`. Zero `test` leakage. |

---

## 2. Root-Cause Diagnosis of `EPS1` & `FS2` Results

### Why `CrossSensorRidge` (`4.984`) Outperformed `RA_EGCR_Primary` (`6.396`) on `EPS1`
- `EPS1` (motor electrical power, `sigma ≈ 226.7 W`) is the sole sensor in `"power"` and has a smooth, near-linear physical relationship with hydraulic power (`PS1`/`PS2` $\times$ `FS1`). `CrossSensorRidgeReconstructor` (`StandardScaler + Ridge(alpha=10.0)`) smoothly interpolates this linear trend, whereas `MultiPathwayReconstructor` (`HistGradientBoostingRegressor`, piecewise-constant leaves) trains on `3x` stacked clean + random-masked + modality-masked rows, trading off clean linear precision for missingness robustness.

### Why `FS2` `CrossModalOnly` Coverage Remained Below `0.90`
- **Documentation Discrepancy Caught:** `P22_CROSS_MODAL_EVALUATION.md:20` and `P22_INDEPENDENT_AUDIT.md:24` state `FS2` `CrossModalOnly` coverage is `0.733`, whereas the actual artifact `experiments/results/p22/p22_cross_modal_evaluation.csv:57` records **`0.8218`** (`P21` is `0.6523`).
- **Root Cause:** With `include_healthy_val_calibration=False`, `FS2` is calibrated only on `val_df` rows where `fault_mask_FS2 == 1` (mostly with `FS1` intact), creating a conditioning shift when `FS1` is also masked in `CrossModalOnly`, compounded by regime-dependent heteroscedasticity (`test_df` `FS2` coverage is `0.8413`).
