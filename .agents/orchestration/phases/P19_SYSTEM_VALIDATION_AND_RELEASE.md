# P19: System-Wide Validation and Research Release Preparation

**Phase:** `P19` (`EXP-T019`)  
**Date:** 2026-12-01  
**Git `HEAD`:** `a723b28`  
**Honest Maturity Classification:** **Validated Research Prototype** *(not a production-ready or safety-certified industrial system)*

---

## 1. System Architecture
VEYRA integrates 14-physical-channel hydraulic monitoring (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`; virtual channels `CE`, `CP`, `SE` excluded per `D012`) into `UnifiedVeyraPipeline` (`src/veyra/unified_pipeline.py`):
1. Input validation (`_validate_inputs`).
2. Cross-sensor physical consistency (`CrossSensorConsistencyExtractor`, 28 OOF-calibrated features) + waveform missingness (`56` features).
3. Fault detection (`ConsistencyAwareDetector` 182f with `val`-calibrated thresholds or `MLSensorFaultDetector` 98f).
4. Faulty-channel masking (`mask_faulty_channels`) + cross-sensor reconstruction (`CrossSensorHGBReconstructor`).
5. Heteroscedastic split-conformal uncertainty (`HeteroscedasticConformalEstimator`, `feature_df`-conditioned).
6. Dynamic uncertainty-aware reliability scoring & multisensor fusion.
7. Reliability-aware equipment condition diagnosis (`ReliabilityConditionDiagnoser`, OOF-trained, confidence/reliability-gated abstention).
8. Auditable per-sensor provenance (`AGENTS.md` §5) & conformal-interval recovery tracking (`SensorRecoveryMonitor`).

## 2. Implemented Capabilities
- `src/veyra/experimental/missingness_features.py` (P01)
- `src/veyra/experimental/augmented_detector.py` (P05)
- `src/veyra/experimental/hybrid_detector.py` (P08 — deprecated per P08 recommendation)
- `src/veyra/experimental/consistency_features.py` & `consistency_detector.py` (P09/P14)
- `src/veyra/reliability/heteroscedastic_uncertainty.py` & `fusion.py` (P10/P14)
- `src/veyra/models/reliability_diagnosis.py` (P11/P14)
- `src/veyra/unified_pipeline.py` (`UnifiedVeyraPipeline`, `DecisionState`, P15–P16)
- `dashboard/app.py` (5-tab Streamlit dashboard backed by `UnifiedVeyraPipeline`, P17)

## 3. Experimental Results Summary
- **P09/P14 Fair Consistency Comparison (`test`, `1,134` rows):** `Consistency_182f_ValCal` achieves `fault_f1 = 0.8649` vs `Augmented_154f_ValCal` `0.8415` in Regime B (`bias_recall`: `0.8671` vs `0.7343`) and `0.7841` vs `0.7693` in Regime A.
- **P10/P14 Conformal Uncertainty (`EXP-001` `test`, `n = 652`):** `HeteroscedasticConformal` maintains `0.9156` marginal coverage with `-34.5%` narrower normalized intervals (`0.3705 -> 0.2428`); at `abstain_width_ratio = 0.45` (`15.95%` abstention), `selective_norm_mae` drops `-36.7%` (`0.03206 -> 0.02029`) while `rejected_norm_mae` is `0.09407`.
- **P11/P14 Clean Diagnosis Ablations (`EXP-001` `test_corrupted`, `n = 480`):** `Naive_14mean_RF` (`0.5790`) -> `Naive_14mean_HGB` (`0.5884`) -> `MaskedFused_98f_HGB` (`0.7959`) -> `ReliabilityWeighted_112f_HGB` (`0.7942`). Confidence/reliability abstention separates `Accepted` (`0.7988` at `96.67%`) from `Rejected` (`0.3314`).
- **P18 Profiling (`UnifiedVeyraPipeline`, `1,134` test cycles):** End-to-end inference runs in `0.629 ms/cycle` (`14.55 MB` peak memory); full 4-fold OOF `fit()` takes `297.25 s` (`120.65 MB` peak). Group-level (`G = 8`) `sensor_fault_f1` spans `0.7914`–`0.9489` (`mean 0.8718 ± 0.0469`) and `diag_mean_macro_f1` spans `0.5048`–`0.8722`.

## 4. Reproducibility, Installation, Execution, Testing, & Dashboard Instructions
```powershell
cd c:\Users\saket\Documents\VEYRA
python -m pytest -q
python -m ruff check src tests dashboard scripts/*.py
python -m streamlit run dashboard/app.py
```

## 5. Known Limitations & Outstanding Defects
- **Synthetic Data Only:** All sensor faults and benign missingness are synthetically injected into UCI Hydraulic Systems (`ID 447`); real-world industrial validation is not established.
- **Zero-Shot Benign Missingness (`Regime A`):** Unseen benign missingness still causes `62.8%` benign-missing-sensor FAR when benign dropouts are absent from training.
- **Group-Level Under-Coverage:** `group_id = 9` achieves `0.8110` conformal coverage (`< 0.90` nominal) due to regime-group shift and small group count (`G = 8`).
- **Live Browser Verification:** `tests/test_t021_dashboard_smoke.py` verifies all 5 dashboard tabs via `Streamlit AppTest`, but live Chrome DevTools inspection could not connect (`DevToolsActivePort` ENOENT).

## 6. Supported vs. Unverified Claims
- **Supported:** Leakage-free `train`/`val`/`test` evaluation, `-34.5%` normalized conformal interval width at `0.9156` coverage, `+20.7` pp diagnosis Macro-F1 from 98 masked/fused intra-cycle statistics, active abstention filtering high-error predictions, sub-millisecond (`0.629 ms/cycle`) unified inference.
- **Withdrawn / Unverified:** The P11 claim that `14` reliability columns alone drove the `+20.6` pp diagnosis gain (withdrawn in P14 after `98f_HGB` ablation showed `0.7959` vs `112f` `0.7942`), production safety certification, and OOD benign-missingness generalisation beyond synthetic distributions.

## 7. Recommended Future Work
1. Share a single OOF reconstructor cache across consistency, heteroscedastic difficulty, and diagnosis to reduce `fit()` time from `297 s` to `< 100 s`.
2. Investigate group-conditional conformal calibration / Mondrian conformal over operating regimes to raise `group_id = 9` coverage above `0.90`.
3. Enable Chrome remote debugging (`chrome://inspect/#remote-debugging`) for live browser visual inspection of `dashboard/app.py`.
