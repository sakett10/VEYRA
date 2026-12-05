# VEYRA Scientific Comprehension & Independent Audit Report

**Audit Date:** 2026-12-04  
**Auditor Role:** Independent Senior Machine Learning Researcher & Scientific Auditor (Strictly Read-Only Investigation; Frozen Scientific Core Untouched)  
**Target System:** VEYRA — *RA-EGCR (Regime-Aware Evidence-Gated Conformal Reconstruction)* ([`src/veyra/ra_egcr/`](file:///C:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/), [`data/`](file:///C:/Users/saket/Documents/VEYRA/data/), [`reports/p34_2/`](file:///C:/Users/saket/Documents/VEYRA/reports/p34_2/), [`reports/final_audit/`](file:///C:/Users/saket/Documents/VEYRA/reports/final_audit/))

> **Evidence Epistemology Tags Used Throughout This Report:**  
> - **`VERIFIED`**: Directly confirmed by inspecting implementation source code, executed read-only inspection of the cached frozen pipeline (`.cache/veyra_dashboard_system.joblib`) and benchmark artifacts, and/or existing reproducible test suites.  
> - **`PARTIALLY VERIFIED`**: Supported under restricted conditions (e.g., synthetic fault families, single-cycle fixed-magnitude sweeps, small regime cells, or coupled validation loops) that limit generalisation.  
> - **`NOT VERIFIED`**: Not empirically tested on natural real-world failure distributions or independently downloaded external recordings.  
> - **`UNSUPPORTED`**: Claimed conceptually (e.g., dual-pathway independence for singleton modalities `EPS1`/`VS1`, or field FPR equivalence) where source code or empirical probing contradicts strict validity.

---

## 1. Executive Summary

VEYRA is an evidence-gated multisensor fault detection, cycle-mean reconstruction, split-conformal uncertainty, and sequential quarantine research prototype built on the UCI Condition Monitoring of Hydraulic Systems dataset (ID `447`, `2,205` cycles, `14` physical channels excluding virtual channels `CE`/`CP`/`SE`). Against standard baselines (`StatisticalFaultDetector`, `MedianImputerReconstructor`, `CrossSensorRidgeReconstructor`), the frozen `RAEGCRPipeline` demonstrates genuine engineering rigour: **leakage-free regime-group holdouts (`0/0/0` overlap, `±3`-cycle train boundary purge, `max_target_perturbation_prediction_diff = 0.0`)** [**`VERIFIED`**], **clean separation of detection from reconstruction estimands (`0.0246` TP Normalized MAE vs `0.0820` Ridge, `95%` parent-cycle CI `[-0.0718, -0.0434]`)** [**`VERIFIED`**], and **strict separation between synthetic sensor-fault masks and native equipment-condition targets** [**`VERIFIED`**].

However, an independent code-level and read-only artifact audit identifies **five material scientific weaknesses**:
1. **Absence of Real Sensor-Fault Ground Truth (`NOT VERIFIED` on field faults):** Every detection F1, reconstruction MAE, and conformal coverage metric evaluates software-injected synthetic perturbations on UCI ID `447`; natural sensor-fault labels in native UCI data are **`UNAVAILABLE`**.
2. **Validation-Split Reuse & Small-Cell Non-Exchangeable Undercoverage (`PARTIALLY VERIFIED`):** Pooled test coverage reaches `91.87%` (`565/615`), yet **`5 / 14` sensors under-cover nominal `90%`**: `VS1` (`66.67%`), `EPS1` (`84.09%`), `TS2` (`85.71%`), `FS2` (`86.89%`), and `PS2` (`88.24%`). Code and data inspection proves `val_df` is reused thrice (`calibrate_thresholds` → `fit_calibration` → `accept_width_ratios_`), calibration cells of size `6–13` fail under regime-group shift across disjoint `test` groups, and `VS1` False Positives suffer `0%` (`0/8`) interval coverage.
3. **Training-vs-Product Missingness Feature Mismatch (`PARTIALLY VERIFIED` / High Risk):** `ConsistencyAwareDetector` depends on `56` sample-level waveform NaN features supplied in precomputed `data/experimental/missingness_aware_benchmark_154f.csv`. In contrast, product ingestion (`src/veyra/product/ingestion/registry.py`, confirmed by [`scripts/run_p34_model_validation.py#L251`](file:///C:/Users/saket/Documents/VEYRA/scripts/run_p34_model_validation.py#L251)) outputs only **`98` summary features**, causing `RAEGCRPipeline._prepare_detector_df()` (`pipeline.py:124-130`) to fill proxy missingness via `np.isnan(<ch>_mean)` — collapsing `98f` partial-dropout recall from `1.0000 → 0.1171` (`missing_interval`) and `0.9905 → 0.0000` (`missing_random`). Even on `154f`, held-out `frozen` recall is `55.96%`.
4. **Singleton-Modality Pathway Non-Independence & Unflagged-Peer Blindspot (`UNSUPPORTED` redundancy on `EPS1`/`VS1`, `PARTIALLY VERIFIED` overall):** Both `primary_models_` and `cross_modal_models_` consume the identical `91` neighbor columns for `EPS1` and `VS1` (`reconstruction.py:15-23`), causing low pathway discrepancy (`0.042–0.298`) even on `VS1` errors up to `2.385σ` under `DEGRADED`. Moreover, `EvidenceGate` counts `detector_masks == 0` peers blindly; swapping `7` peers to another cycle induces `0.653σ` (`11.0 bar`) error on missing `PS1` with **`gate = ACCEPT`** (`path_disc = 0.006`).
5. **Cycle-Mean-Only Reconstruction & Median Fallback (`PARTIALLY VERIFIED`):** `MultiPathwayReconstructor` predicts scalar `<ch>_mean` only (no raw waveform recovery), `fused_means` fills `train_medians_` on `REJECT` (`pipeline.py:342`) before downstream diagnosis, and intra-cycle `100 Hz` equipment transients remain under-resolved (`valve` Macro-F1 `0.473`, `accumulator` `0.227`).

---

## 2. Architecture Explanation (`RA-EGCR`) [**`VERIFIED`**]

The complete pipeline is implemented in `RAEGCRPipeline` ([`src/veyra/ra_egcr/pipeline.py`](file:///C:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/pipeline.py)):

| Component & Source Ref | What It Does & Method | Inputs | Outputs | Assumptions | Failure Modes |
|---|---|---|---|---|---|
| **1. Input Data** (`data/constants.py`, `product/ingestion/registry.py`, `product/eligibility.py`) | Filters to `14` physical channels (`CE/CP/SE` rejected per `D012`); enforces upload coverage (`>=8` valid ch & `>=3` modalities: `6,419/16,384` masks eligible). | Raw `60 s` waveforms (`2,205` cycles × `6000`/`600`/`60`) or `98f`/`154f` DataFrames. | Validated channel matrix; `COMPLETE` / `PARTIAL` / `INSUFFICIENT_COVERAGE`. | Remaining `>=8` cross-modal sensors constrain missing channel state. | `<8` ch or `<3` modalities halts via `INSUFFICIENT_SENSOR_COVERAGE`; raw ingestion outputs `98f` without `56` missingness features. |
| **2. Preprocessing** (`data/ingestion.py`, `fault_injection.py:50-81`, `models/reconstruction.py:137-148`) | Computes `channel_scales` via group-balanced law of total variance strictly on `1,419` non-purged train cycles; masks flagged channels (`mask_faulty_channels`) with `NaN`; fits `SimpleImputer(median, add_indicator=True)`. | Raw/summarized cycle matrices; split manifest. | Train `channel_scales`, `train_medians_`, `train_bounds_`, `masked_inputs`. | Train bounds span valid operating domain; `NaN` is native to HGB trees. | `channel_scales` mixes within-cycle ramp & between-cycle variance; CSV rounding (`4.55e-13`) flips 2 threshold-border train rows. |
| **3. Feature Extraction** (`ingestion.py:116-160`, `missingness_features.py`, `consistency_features.py`) | **`98` stats** (`mean, std, min, max, diff1_std, half_delta, iqr`) + **`56` sample missingness** (`missing_fraction`, `longest_run`, `first/second_half`) + **`28` residuals** (`signed_z`, `abs_z` from `CrossSensorHGBReconstructor`, 4-fold `GroupKFold` OOF on train). | Waveform arrays or `154f` DataFrame. | `182`-column detector feature matrix (`augmented_detector.py` whitelist checked). | Full waveforms or precomputed `56` missingness cols available at inference. | `_prepare_detector_df()` falls back to `np.isnan(<ch>_mean)` (`pipeline.py:124-130`), collapsing partial `missing_interval`/`missing_random` detection. |
| **4. Anomaly Detection** (`consistency_detector.py:30-115`, `pipeline.py:136-204`) | `14` binary `HistGradientBoostingClassifier(max_iter=120, max_depth=6, lr=0.08)` outputs uncalibrated scores `[0,1]` thresholded by `val`-F1 `tau_c` (`0.10–0.55`); augmented by `_apply_std_plausibility_guard` (hi-var `> train_std_max + 1σ`; lo-var `<0.5*min` if active peers & not `PS4`). | `182`-column DataFrame. | `detector_probs` (scores), `detector_masks`, `thresholds_`. | Synthetic signatures match fault shifts; clean peers stay active. | `frozen` recall is `55.96%` (`48/76` test FNs); `PS4` low-var guard intentionally disabled (`1,238/2,205` all-zero cycles). |
| **5. Sensor Reliability** (`ra_egcr/reliability.py:11-84`) | Heuristic non-double-counted weight `[0,1]`: observed `(1 - score)*(1 - 0.15*H_reg)`; reconstructed capped `<=0.50` (`ACCEPT`) or `<=0.25` (`DEGRADED`) or `0.0` (`REJECT`), scaled by width ratio & same-mod peer share. | `detector_probs`, `obs_finite`, `H_reg`, `gate_decisions`, `norm_width`, `n_same`. | `reliability_scores`. | Scores and intervals monotonically track error risk. | Undetected FNs receive near-`1.0` reliability; explicitly not calibrated probabilities. |
| **6. Cross-Sensor Evidence** (`ra_egcr/regime.py:42-135`, `pipeline.py:206-223`) | `OperatingRegimeEstimator` (`HGBRClassifier`, `max_iter=120, max_depth=5`) predicts discrete `cooler` `{3,20,100}` from masked inputs (clean+random+modality dropout); `uncertain = max_prob < 0.70`; `_donor_counts` on `masks==0`. | `masked_inputs`, `detector_masks`. | `regime_id`, class probs, entropy `H_reg`, `uncertain`, neighbor/modality donor counts. | `cooler` indexes key heteroscedasticity regimes; `masks==0` peers are clean. | Ignores `valve`/`pump`/`accumulator` dynamics; undetected faulty peers count verbatim as "healthy donors". |
| **7. EvidenceGate** (`ra_egcr/gating.py:18-119`, `pipeline.py:451-490`) | **`REJECT`** if non-finite OR `n_neighbors < 8` OR `n_xm < 1` OR outside `train_bounds ± 1σ` OR `norm_width > reject_ratio[ch]` OR `path_discrepancy > 25.0`. **`DEGRADED`** if non-rejected & (`norm_width > accept_ratio[ch]` OR `path_disc > 2.0` OR `sparse_fallback` OR `regime_uncertain` OR `same_mod_lost`). | Dual-pathway preds, interval width, `train_bounds`, donor counts, flags. | `ACCEPT` / `DEGRADED` / `REJECT`; sets `gated_reconstructed_means=NaN` on `REJECT`. | Independent pathways; calibrated intervals; clean unflagged peers. | Singleton `EPS1`/`VS1` lack path independence; `reject_pathway_thresh=25.0` never trips moderate correlated errors; `DEGRADED` still emits bad preds (`2.385σ`). |
| **8. Reconstruction** (`ra_egcr/reconstruction.py:26-162`) | Dual `HistGradientBoostingRegressor(max_iter=150, max_depth=6, lr=0.08)` fit on `train_healthy` predicting `<ch>_mean`. Primary: 13 neighbor ch (`91f`). Cross-modal: cross-modality ch only. | `masked_inputs` (target `NaN`). | `reconstructed_means`, `cross_modal_means`, `gated_reconstructed_means`, `fused_means`. | Cross-modal features predict `<ch>_mean` cleanly without target input. | `EPS1`/`VS1` have `primary_cols_ == cross_modal_cols_`; `fused_means` fills `train_medians_` on `REJECT`; scalar mean only (no waveforms). |
| **9. Uncertainty Estimation** (`ra_egcr/conformal.py:17-351`) | Log-residual difficulty model `scale_models_[ch]` (`HGBR` on 4-fold `train` OOF `log(eps+|r|)`) + split-conformal normalized quantile `q(g,ch)` on `val_df` (`alpha=0.10`, `selection_masks=va_masks`, `deduplicate_by_parent=True`). | `masked_inputs`, `y_p`, `regime_id`, `regime_probs`, `regime_uncertain`. | `[y_p ± q_eff * s_hat]`, `half_width`, `q_eff`, `sparse_fallback`. | Conditional exchangeability between `val` and `test` within `(regime, ch)` cells (`n_g >= 9`). | Violated exchangeability + small `val` cells (`6–13`) across disjoint `test` groups (`5/14` channels `<0.90`); `val_df` reused 3×. |
| **10. Provenance & Sequential Recovery** (`pipeline.py:610-864`, `recovery.py:10-106`, `reliability_diagnosis.py:46-136`) | Emits `OBSERVED`/`RECONSTRUCTED`/`REJECTED`/`MISSING_FALLBACK` provenance + `SequentialRecoveryMonitor` (`>=3` clean dwell cycles escalating +3, `|obs-rec|<=half_width`, `EWMA<=0.85`). Downstream `ReliabilityConditionDiagnoser` (`98 stats + 14 rel`, `abstain_prob<0.60` or `mean_rel<0.70`). | Per-cycle outputs & multi-cycle episodes. | `provenance_records`, recovery trace, equipment diagnosis + abstentions. | Returning faults settle cleanly over `>=3` consecutive cycles. | `pipeline.fit()` (`521-526`) reuses `val`-calibrated `uncertainty_`/`gate_` in train OOF diagnoser loop; `valve`/`accumulator` macro-F1 weak. |

---

## 3. Experimental Data Explanation [**`VERIFIED`**]

- **Dataset Source:** UCI Condition Monitoring of Hydraulic Systems (`ID 447`, DOI `10.24432/C5CW21`, CC BY 4.0). Verified unmodified raw SHA-256 (`archive`: `24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2`; `profile.txt`: `867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a`, [`data/ingestion.py#L95-L96`](file:///C:/Users/saket/Documents/VEYRA/src/veyra/data/constants.py#L95-L96)).
- **Cycles & Channels:** `2,205` contiguous `60 s` cycles (`96,314,400` raw float64 values, `0` non-finite). `14` physical channels retained (`95,917,500` samples): `PS1–PS6` (`bar`), `EPS1` (`W`) at `100 Hz` (`6,000` samples); `FS1–FS2` (`l/min`) at `10 Hz` (`600` samples); `TS1–TS4` (`degC`), `VS1` (`mm/s`) at `1 Hz` (`60` samples). `PS4` naturally exhibits `1,238 / 2,205` all-zero idle cycles. Virtual channels `CE`, `CP`, `SE` are strictly excluded (`D012`, unresolved formulas & missing `Tamb`).
- **Grouping & Leakage-Prevention (`src/veyra/data/splits.py`, `D013`):** Nested factorial hardware sweeps grouped into `39` contiguous operating-regime blocks (`36` sweep groups `SW` + `3` cooler settling groups `CS`).
  - `train`: `1,500` cycles (`23` groups; `1,419` non-purged + `81` boundary-purged cycles within `±3` cycles of any holdout cycle).
  - `val`: `357` cycles (`8` groups: `1, 11, 16, 17, 23, 32, 34, 38`).
  - `test`: `348` cycles (`8` groups: `5, 9, 14, 21, 25, 29, 30, 36`).
  - Zero group/parent overlap across splits (`0/0/0`), train-only scaling (`max_diff = 1.11e-16`), and split-isolated deterministic variant seeding (`derive_variant_seed`, SHA-256 keyed by split name).
- **Synthetic Benchmark Breakdown (`missingness_aware_benchmark_154f.csv` & `synthetic_benchmark_14ch.csv`):**
  - `train` (`2,559` rows): `1,419` `clean_control` + `900` `single_sensor_eval` (`1` fault) + `240` `multi_sensor_stress` (`110` × 2-ch, `130` × 3-ch) = `190` rows/fault-family.
  - `val` (`837` rows): `357` `clean_control` + `360` `single_sensor_eval` + `120` `multi_sensor_stress` (`58` × 2-ch, `62` × 3-ch) = `80` rows/fault-family. **No dedicated calibration split exists — `val_df` doubles as validation/threshold-tuning and conformal calibration split.**
  - `test` (`828` rows, `348` parent cycles): `348` `clean_control` + `360` `single_sensor_eval` + `120` `multi_sensor_stress` (`68` × 2-ch, `52` × 3-ch) = `80` rows/fault-family = `11,592` `(row, channel)` observations (`652` true synthetic faults, `10,940` uncorrupted ch).
- **Label Distinction (`D004`, `D005`):** Native `profile.txt` encodes **equipment degradation targets only** (`cooler`, `valve`, `pump`, `accumulator`, `stable`). Natural sensor-fault labels in UCI ID `447` are **`UNAVAILABLE`**. All sensor-fault masks (`fault_mask_<ch>`) evaluate software-injected failures (`missing_interval`, `missing_random`, `frozen`, `noise`, `drift`, `bias` at `mild`/`moderate`/`severe` tiers).

---

## 4. Evaluation Methodology [**`VERIFIED`**]

Evaluations follow [`src/veyra/ra_egcr/evaluation.py`](file:///C:/Users/saket/Documents/VEYRA/src/veyra/ra_egcr/evaluation.py) (`P34.2-A`, superseding invalidated historical `reports/p34/`):
1. **Separated Estimands (`metric_audit.json`):** Fixes historical P34 contamination (`0.0603` vs `0.0679`) caused by penalizing `RA-EGCR` with raw corrupted inputs on `76` missed FNs while invoking baselines on all `652` faults. Reports five disjoint metrics: **Detected TP Conditional (`n=576`, `0` FN)**, **Oracle-Masked (`n=652`, identical ground-truth masks)**, **Selective Gated TP (`n=556`, excluding `20` `REJECT`s)**, **End-to-End Symmetric (`n=652`, pass-through on `76` FN symmetrically)**, and **False Positive Perturbation (`n=39`, clean cells overwritten)**.
2. **Cluster Bootstrap CIs:** `B = 2,000` paired cluster bootstrap (`seed = 20261201`) over independent `parent_cycle_index` clusters (`C = 238–251`) and conservative `group_id` sensitivity blocks (`C = 8`).
3. **Methodology Limitations:** (a) Evaluating `val_df` sequentially for detector threshold optimization, conformal calibration, and gate ratio selection creates minor calibration-reuse optimism (`PARTIALLY VERIFIED`). (b) `synthetic_extra` (`clipping`, `spikes`, `intermittent` in `p34_2_fault_family_metrics.csv`) targets only 5 channels (`PS1, EPS1, FS1, TS1, VS1`) via cycle-summary feature hacks (`run_p34_model_validation.py:162-186`), unlike raw-waveform perturbations. (c) Unlabelled `2,205`-cycle UCI alerts mix `1,857` in-sample `train`/`val` cycles (`84.22%`) with `348` held-out `test` cycles (`5/4,872 = 0.00103` alert rate, never a verified FPR).

---

## 5. Fault Detection Results [**`VERIFIED`**]

### 5.1 Held-Out Synthetic Fault Detection (`test_df`, `154f`, `828` rows / `11,592` ch-obs)
- **Overall (`metric_audit.json#L12-L34`):** `TP=576`, `FP=39`, `TN=10,901`, `FN=76` | **Precision `0.9366`** (`576/615`) | **Recall `0.8834`** (`576/652`) | **F1 `0.9092`** | **Non-Faulty Ch FAR `0.00356`** (`39/10,940`) | **Healthy Control Alert Rate `0.00103`** (`5/4,872`).

### 5.2 Per-Fault-Family Confusion Matrices (`test_df` `154f` + `synthetic_extra`)

| Fault Family | Tested Samples (`rows / ch-obs`) | TP | FP | TN | FN | Precision | Recall | F1 | Non-Faulty FAR | Data Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `bias` (`test_df`) | 80 / 1,120 | 93 | 16 | 997 | 14 | 0.8532 | 0.8692 | 0.8611 | 0.01579 | **VERIFIED** |
| `drift` (`test_df`) | 80 / 1,120 | 99 | 8 | 1,002 | 11 | 0.9252 | 0.9000 | 0.9124 | 0.00792 | **VERIFIED** |
| `frozen` (`test_df`) | 80 / 1,120 | 61 | 3 | 1,008 | **48** | 0.9531 | **0.5596** | 0.7052 | 0.00297 | **VERIFIED** |
| `missing_interval` (`154f`) | 80 / 1,120 | 111 | 3 | 1,006 | 0 | 0.9737 | **1.0000** | 0.9867 | 0.00297 | **VERIFIED** (`0.1171` on `98f`!) |
| `missing_random` (`154f`) | 80 / 1,120 | 104 | 0 | 1,015 | 1 | 1.0000 | **0.9905** | 0.9952 | 0.00000 | **VERIFIED** (`0.0000` on `98f`!) |
| `noise` (`test_df`) | 80 / 1,120 | 108 | 4 | 1,006 | 2 | 0.9643 | 0.9818 | 0.9730 | 0.00396 | **VERIFIED** |
| `healthy` (`test_df` control) | 348 / 4,872 | 0 | 5 | 4,867 | 0 | — | — | — | 0.00103 | **VERIFIED** |
| `synthetic_clipping` | 348 / 4,872 | *194* | *6* | *4,518* | *154* | 0.9700 | **0.5575** | 0.7080 | 0.00133 | **PARTIALLY VERIFIED** (`5 ch` feature hack) |
| `synthetic_intermittent` | 348 / 4,872 | *259* | *48* | *4,476* | *89* | 0.8436 | 0.7443 | 0.7908 | 0.01061 | **PARTIALLY VERIFIED** (`5 ch` feature hack) |
| `synthetic_spikes` | 348 / 4,872 | *283* | *5* | *4,519* | *65* | 0.9826 | 0.8132 | 0.8899 | 0.00111 | **PARTIALLY VERIFIED** (`5 ch` feature hack) |

*(Unavailable breakdown note: Fine-grained `14 × 6` per-sensor-per-fault-family confusion matrices contain only `5–9` true faults/cell and are therefore statistically too small to tabulate reliably without pooling; full per-sensor totals over all `828` test rows follow.)*

### 5.3 Per-Sensor Confusion Matrices (`test_df`, `n = 828` rows/channel)

| Sensor | `tau_c` | TP | FP | TN | FN | Precision | Recall | F1 | Non-Faulty FAR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `PS1` | 0.20 | 46 | 0 | 778 | 4 | 1.0000 | 0.9200 | 0.9583 | 0.00000 |
| `PS2` | 0.55 | 34 | 0 | 790 | 4 | 1.0000 | 0.8947 | 0.9444 | 0.00000 |
| `PS3` | 0.20 | 43 | 1 | 782 | 2 | 0.9773 | 0.9556 | 0.9663 | 0.00128 |
| `PS4` | 0.55 | 32 | 0 | 792 | 4 | 1.0000 | 0.8889 | 0.9412 | 0.00000 |
| `PS5` | 0.15 | 56 | 1 | 771 | 0 | 0.9825 | 1.0000 | 0.9912 | 0.00130 |
| `PS6` | 0.50 | 45 | 5 | 775 | 3 | 0.9000 | 0.9375 | 0.9184 | 0.00641 |
| `EPS1` | 0.25 | 43 | 1 | 781 | 3 | 0.9773 | 0.9348 | 0.9556 | 0.00128 |
| `FS1` | 0.20 | 39 | 0 | 786 | 3 | 1.0000 | 0.9286 | 0.9630 | 0.00000 |
| `FS2` | 0.15 | 58 | 3 | 762 | 5 | 0.9508 | 0.9206 | 0.9355 | 0.00392 |
| `TS1` | 0.15 | 41 | 5 | 779 | 3 | 0.8913 | 0.9318 | 0.9111 | 0.00638 |
| `TS2` | 0.40 | 37 | 5 | 779 | 7 | 0.8810 | 0.8409 | 0.8605 | 0.00638 |
| `TS3` | 0.10 | 37 | 9 | 771 | 11 | 0.8043 | 0.7708 | 0.7872 | 0.01154 |
| `TS4` | 0.15 | 37 | 1 | 780 | 10 | 0.9737 | 0.7872 | 0.8706 | 0.00128 |
| `VS1` | 0.50 | 28 | 8 | 775 | 17 | **0.7778** | **0.6222** | **0.6914** | 0.01022 |

### 5.4 Audit of `13/14`, `13/14`, `14/14`, `11/14`, `10/14` Results (`DEMONSTRATION_MATRIX.md`)
Those numbers ([`reports/final_audit/DEMONSTRATION_MATRIX.md#L44-L61`](file:///C:/Users/saket/Documents/VEYRA/reports/final_audit/DEMONSTRATION_MATRIX.md#L44-L61)) measure a **single-cycle (`Cycle 384`), fixed single-severity (`±2.5σ`) raw-waveform sweep** evaluating each fault family once per channel (`14` trials): `Clipping = 13/14` (`PS4` native zero skipped), `Drift = 13/14` (`VS1` missed `0.181/0.50`), `Noise = 14/14`, `Positive bias = 11/14` (`PS5, PS6, VS1` missed), `Negative bias = 10/14` (`TS1–TS4` missed). They confirm UI/waveform sensitivity on `Cycle 384` at `2.5σ` [**`PARTIALLY VERIFIED`**] and **are NOT general detector accuracy** (multi-severity held-out recall drops to `0.5596` on `frozen` and `0.6222` on `VS1`).

---

## 6. Reconstruction Results [**`VERIFIED`**]

- **True Signal Isolation & Leakage Check:** Original `<ch>_mean` is strictly withheld via `mask_faulty_channels()` and excluded from model inputs (`max_target_perturbation_prediction_diff = 0.0`, `metric_audit.json:35-45`). Only cycle scalar means `<ch>_mean` are reconstructed (raw sub-cycle waveforms are not restored).
- **Aggregate Metrics (`test_df`, `metric_audit.json`):**
  - **Detected TP (`n=576`, `0` FN):** **RA-EGCR `0.0246` Norm MAE** vs `CrossSensorRidge` `0.0820` (`diff -0.0574`, `95%` CI `[-0.0718, -0.0434]`) vs `MedianImputer` `0.6238`.
  - **Oracle-Masked (`n=652`):** **RA-EGCR `0.0287`** vs Ridge `0.0824` (`95%` CI `[-0.0683, -0.0408]`) vs Median `0.6400`.
  - **Selective Gated TP (`n=556`, `gate != REJECT`):** **`0.0229`** (**`96.53%` TP eligibility / `3.47%` TP rejection rate**; across all `615` detections, `24` rejected = **`3.90%` overall rejection rate**).
  - **End-to-End Symmetric (`n=652`):** `0.0585` vs Ridge `0.1092`. **False Positive Perturbation (`n=39`):** `0.3621` vs Ridge `0.5323`.
- **Per-Sensor (`p34_2_per_sensor_metrics.csv`, Detected TP MAE / RMSE / Norm MAE):** `PS1`: `0.2235 / 0.3637 / 0.0133`; `PS2`: `0.2830 / 0.5989 / 0.0058`; `PS3`: `0.0108 / 0.0150 / 0.0114`; `PS4`: `0.1258 / 0.3680 / 0.0283`; `PS5`: `0.0065 / 0.0100 / 0.0111`; `PS6`: `0.0058 / 0.0077 / 0.0102`; `EPS1`: `6.1994 / 7.5895 / 0.0273`; `FS1`: `0.0520 / 0.0764 / 0.0157`; `FS2`: `0.0112 / 0.0144 / 0.0238`; `TS1`: `0.1554 / 0.2312 / 0.0187`; `TS2`: `0.1483 / 0.2544 / 0.0194`; `TS3`: `0.1218 / 0.1702 / 0.0157`; `TS4`: `0.1102 / 0.1352 / 0.0131`; **`VS1`: `0.0153 / 0.0235 / 0.1853` (`Oracle 0.1868`, ~`8×` worse than pipeline average)**.
- **Per-Fault Normalized MAE / RMSE (`test_df` TP | Oracle):** `bias`: `0.0176 / 0.0268 | 0.0253 / 0.0856`; `drift`: `0.0187 / 0.0327 | 0.0340 / 0.0930`; `frozen`: `0.0272 / 0.0929 | 0.0271 / 0.0802`; `missing_interval`: `0.0283 / 0.0742 | 0.0283 / 0.0742`; `missing_random`: `0.0362 / 0.1077 | 0.0358 / 0.1072`; `noise`: `0.0198 / 0.0489 | 0.0217 / 0.0517`.
- **Multiple Simultaneous Failures (`n_corrupted` on `test_df`, TP MAE / RMSE | Oracle MAE):** `1` ch (`n=315`, rej `3.49%`): `0.0230 / 0.0663 | 0.0288`; `2` ch (`n=127`, rej `4.72%`): `0.0274 / 0.0736 | 0.0295`; `3` ch (`n=134`, rej `2.24%`): `0.0257 / 0.0724 | 0.0277`. Under adversarial multi-fault stress (`p23_adversarial_multifault.csv`), `missing_plus_drift_plus_noise` (3 ch) drops detection recall to `0.6801`, degrading mean MAE to **`0.4358`**, while 8-sensor missingness triggers `100%` `REJECT`.

---

## 7. Uncertainty Results & Root Causes of Undercoverage [**`VERIFIED`**]

- **Setup (`conformal.py`):** Split conformal (`alpha = 0.10`, nominal `90%`), locally adaptive HGBR `scale_models_` fit on 4-fold `train` OOF residuals, quantile calibration on **`val_df`** (`837` rows) filtered by `selection_masks = va_masks` + `deduplicate_by_parent = True` (`32–52` pts/sensor across `3` `cooler` regimes; `6/42` sparse cells with `n_g < 9`).
- **Aggregate & Subpopulation Coverage:** Macro `0.9158`, Micro pooled `0.9187` (`565/615`), TP-only `0.9375` (`540/576`). By `cooler`: `cooler=3` `0.8939` (`width 0.2846σ`), `cooler=20` `0.9045` (`width 0.1344σ`), `cooler=100` `0.9541` (`width 0.4681σ`). By `n_corrupted` (TP): `1`-ch `0.9556`, `2`-ch `0.8976`, `3`-ch `0.9328`.
- **Why Five Sensors Under-Cover Nominal `90%` (`p34_2_uncertainty_coverage.csv` + Regime Probe):**
  1. **`VS1` (`0.6667`, `24/36`, mean width `0.0725 mm/s` / `0.8775σ`):** `TP_cov = 0.8571 (24/28)` vs **`FP_cov = 0.0000 (0/8)`**. Under `cooler=3`, `val` had only `6` deduplicated calibration samples (`sparse=True`, `q=3.838`), yielding **`40.0% (8/20)`** coverage on `test` (`cooler=3`) due to unmodeled natural vibration bursts on `FP`s and sparse-cell shift.
  2. **`EPS1` (`0.8409`, `37/44`, `57.04 W` / `0.2516σ`):** `cooler=3` and `20` reach `100%`, but `cooler=100` (`val_n=13`, `q=0.435`) achieves **`50.0% (7/14)`** across unseen held-out test groups.
  3. **`TS2` (`0.8571`, `36/42`, `0.7882 degC` / `0.103σ`):** Small `val` cells on `cooler=20` (`n=13, q=0.415 -> cov 62.50% [5/8]`) and `cooler=3` (`n=9, q=0.873 -> cov 78.57% [11/14]`) vs `cooler=100` (`100%`), plus `2/5` uncovered FPs.
  4. **`FS2` (`0.8689`, `53/61`, `0.0374 l/min` / `0.0791σ`):** Under `cooler=20` (`val_n=13`, `q=0.775`), test coverage is **`66.67% (14/21)`** (vs `94.4%` at `cooler=3`, `100%` at `cooler=100`).
  5. **`PS2` (`0.8824`, `30/34`, `7.034 bar` / `0.144σ`):** Razor-thin `cooler=20` quantile (`val_n=12`, **`q=0.081`**) yields **`72.73% (8/11)`** coverage on `test`.

*(Statistical diagnosis: Splitting `357` validation cycles across `8` correlated regime groups yields effective independent sample counts far smaller than `n_g = 9–13`, violating exchangeability under cross-group shift alongside `val_df` reuse.)*

---

## 8. EvidenceGate Assessment [**`VERIFIED`**]

- **Genuinely Enforced Protections:** Blocks extreme missingness (`>=8` unflagged donors & `>=1` cross-modal donor; `9`-missing probe → `REJECT`, `gated_reconstructed_means=NaN`), rejects OOD values (`train_bounds ± 1σ`), and flags wide intervals (`20/576` TP `REJECT` had `4.28σ` mean width vs `0.0229` Norm MAE accepted).
- **Can the System Confidently Produce an Incorrect Reconstruction? — YES (`VERIFIED`):**
  1. **Blindness to Unflagged Peers:** `EvidenceGate` trusts all channels with `masks[c] == 0`. In a correlated regime-swap stress check (swapping `7` peers while missing `PS1`), `4` peers tripped leaving `9 >= 8` trusted peers; both pathways saw shifted inputs (`path_disc = 0.006`), issuing **`gate = ACCEPT`** on a **`0.653σ` (`11 bar`) error**.
  2. **False Redundancy on `EPS1` & `VS1`:** Because both are singleton modalities, primary and cross-modal pathways run on identical 91 columns (`reconstruction.py:15-23`). On `test_df`, **all `5/5` `DEGRADED, y_true=0` False Positives occur on `VS1`** (`path_disc = 0.042–0.911`), emitting **`1.30σ–2.385σ` errors with `0%` conformal coverage** because `DEGRADED` still returns numerical estimates rather than abstaining.
  3. **Permissive `reject_pathway_thresh = 25.0`** (`25` half-widths required to reject on discrepancy) and silent **`train_medians_` imputation inside `fused_means`** when `REJECT` triggers (`pipeline.py:342`).

---

## 9. Known Limitations [**`VERIFIED`**]

1. **Zero natural UCI sensor-fault annotations (`UNAVAILABLE`); synthetic faults only (`D004`).**
2. **External Paderborn validation is synthetic/schema-only (no real `.mat` files tested).**
3. **Production upload ingestion (`registry.py`) emits `98` statistical features, dropping `56` missingness features unless raw waveforms run `extract_missingness_features` beforehand.**
4. **`5/14` channels under-cover `90%` empirical target (`VS1 66.67%` worst); `val_df` reused 3×.**
5. **`EPS1` & `VS1` dual pathways share identical `91` features; `VS1` Norm MAE (`0.1853`) is `~8×` worse than mean.**
6. **Reconstruction predicts scalar `<ch>_mean` only (no waveforms); `valve` (`0.473`) and `accumulator` (`0.227`) macro-F1 remain low under cycle summaries.**
7. **Not safety-certified for closed-loop industrial actuation (`D009`).**

---

## 10. Five Most Important Scientific Risks (Ranked)

| Rank | Weakness | Evidence & Reproducibility | Impact | Likely Root Cause | Recommended Investigation (No Edits Made) |
|---:|---|---|---|---|---|
| **1** | **No Real Independently Labelled Sensor-Fault Ground Truth** | `p34_2_full_dataset_inference_summary.json:3`; synthetic Paderborn checks only. | Field F1, MAE, and calibration under real hardware faults remain `NOT VERIFIED`. | UCI ID 447 records actuator `profile.txt` labels only. | Benchmark frozen pipeline unchanged on an external dataset with real labelled sensor failures. |
| **2** | **Non-Exchangeable Conformal Undercoverage & Triple `val_df` Reuse** | `5/14` channels `<0.90` (`VS1 0.6667`, `EPS1 c=100 0.50`); `pipeline.py:412,440,453`. | Uncalibrated bounds in small regime cells (`n_g=6–13`) and `0%` `VS1` FP coverage. | Split-conformal on small clustered `val` cells (`8` groups) + reused `val` selection masks. | Evaluate a strictly disjoint calibration fold + hierarchical/clustered conformal quantiles. |
| **3** | **Product `98f` Missingness Feature Drop & Low `frozen` Recall (`55.96%`)** | `run_p34_model_validation.py:251`; `pipeline.py:124-130`; `98f` check: `missing_interval 0.1171`, `missing_random 0.0000`; `frozen 48/76 FNs`. | Partial `10–60%` NaN dropouts and partial freezes on uploaded CSVs go unflagged and corrupt peer counts. | Ingestion pipeline omits `extract_missingness_features()`, falling back to `np.isnan(mean)`. | Audit end-to-end sample-level missingness & freeze-run feature wiring in product ingestion. |
| **4** | **Singleton Pathway Identity (`EPS1`/`VS1`) & Correlated Peer Blindspot** | `reconstruction.py:15-23`; swap test (`ACCEPT`, `0.653σ`, `path_disc=0.006`); `VS1 DEGRADED` FPs (`2.385σ`, `0%` cov). | Confidently emits (`ACCEPT`/`DEGRADED`) biased estimates during correlated shifts or `VS1` spikes. | `EvidenceGate` counts `masks==0` only without pairwise peer consensus; singletons lack pathway split. | Evaluate leave-one-modality-out donor consensus checks & abstention on high-error singletons. |
| **5** | **Scalar Mean-Only Reconstruction & Median Backfill into Diagnosis** | `pipeline.py:342`; `diagnosis_separation.csv` (`valve 0.473`, `acc 0.227`). | Sub-cycle `100 Hz` valve/accumulator dynamics unrecovered; `REJECT` passes `train_medians_` downstream. | Cycle summary abstraction + imputation of `REJECT` before `ReliabilityConditionDiagnoser`. | Test `NaN`-preserving downstream diagnosis on `REJECT` and sub-cycle temporal features. |

---

## 11. Claims VEYRA Can Legitimately Make [**`VERIFIED`**]

1. **Leakage-Safe Architecture:** Zero group/parent split overlap (`0/0/0`), train-only scaling (`max_diff = 1.11e-16`), and zero target-channel input leakage (`0.0` perturbation diff) under `D012`/`D013`.
2. **Held-Out Synthetic Detection & Reconstruction Relative to Baselines:** On waveform-complete `test_df` (`154f`), achieves Precision `0.9366`, Recall `0.8834`, F1 `0.9092`, and reduces Detected TP reconstruction Norm MAE (`0.0246`) and Oracle-Masked MAE (`0.0287`) substantially vs. `CrossSensorRidge` (`0.0820` / `0.0824`, parent-cycle 95% CIs below `0`) and `MedianImputer` (`0.6238` / `0.6400`).
3. **Explicit Provenance, Severe-Outage Abstention & Recovery State Machine:** Distinguishes `OBSERVED`, `RECONSTRUCTED`, `INFERRED`, `REJECTED`, and `UNAVAILABLE` across `30,870` provenance records (`2,205` cycles), abstains (`REJECT`) cleanly when `<8` healthy sensors or `0` cross-modal donors remain, and yields `0/2` false re-admissions in synthetic held-out recovery episodes.

---

## 12. Claims VEYRA Must **NOT** Make [**`UNSUPPORTED` / `NOT VERIFIED`**]

1. Must **NOT** claim real-world sensor-fault FPR or field detection/reconstruction accuracy on natural failures (real labels are `UNAVAILABLE`).
2. Must **NOT** report the `Cycle 384` `±2.5σ` sweep (`Clipping 13/14`, `Drift 13/14`, `Noise 14/14`, `+Bias 11/14`, `-Bias 10/14`) as general accuracy or recall.
3. Must **NOT** claim finite-sample `90%` coverage holds uniformly across individual sensors or regimes (`VS1 = 66.67%`, `EPS1 cooler=100 = 50.0%`).
4. Must **NOT** claim cross-pathway architectural independence on `EPS1`/`VS1`, full high-rate waveform reconstruction, immunity to correlated undetected donor corruption, or industrial safety certification (`D009`).

---

## 13. Recommended Experiments (Non-Mutating Research Plan)

1. **End-to-End Ingestion Missingness Parity Benchmark:** Run uploaded raw waveforms injected with `10–60%` NaN dropouts directly through `ingest_uploaded_files` + `RAEGCRPipeline` to measure live partial-dropout recall gap under the `98f` vs `154f` path.
2. **Disjoint Calibration & Group-Block Conformal Study:** Partition `val` groups (`4` F1/gate tuning vs `4` conformal calibration) and evaluate empirical coverage on `VS1`, `EPS1`, `TS2`, `FS2`, and `PS2` across held-out `test` groups.
3. **Correlated Unflagged-Donor Sweep:** Systematically sweep undetected multi-sensor bias (`±0.2σ`–`±0.6σ`) across `2..6` simultaneous channels to quantify exact `EvidenceGate` `ACCEPT` failure thresholds.
4. **Independent Real Fault Validation:** Evaluate frozen `RA-EGCR` cross-sensor methodology on an external physical dataset containing documented natural sensor faults (e.g., downloaded Paderborn `.mat` bearings or industrial hydraulic/turbine logs with ground-truth sensor anomaly tags).
