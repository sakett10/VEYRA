# VEYRA — Phase 1 Forensic Audit, SenseFusion Compliance & Prioritized Remediation Plan

**Report Path:** `reports/final_submission/PHASE_1_REMEDIATION_AUDIT.md`  
**Audit Mode:** Strictly Read-Only Forensic Audit & Planning (zero source files, model parameters, thresholds, calibration artifacts, raw datasets, tests, or historical reports modified; nothing staged or committed)  
**Target Competition & Track:** SpectoV National Hackathon 2026 — `AI-04: SenseFusion` (Deadline: December 6, 2026)  
**Git Baseline:** Branch `main`, `HEAD = d8f71ad6cc27f5a478aebdbdf9a88b49` (`d8f71ad`, `2026-12-04 20:11:15 +0530`, `"feat: finalize VEYRA evidence-gated multisensor intelligence system"`), uncommitted working tree (`STAGED_COUNT=0`, `16` tracked modified files `-724/+683` lines plus untracked competition views, docs, audit reports, verification scripts, and tests)  
**Test Baseline Observed:** `146` pytest tests collected across `23` test files (`146 passed` prior to Phase 1 read-only audit; `.venv\Scripts\python.exe`, `pytest 9.2.0`, `ruff 0.17.6`)

---

## Executive Summary

VEYRA's core scientific pipeline (`RAEGCRPipeline`) has strong empirical fundamentals on its held-out `154`-feature (`182`-feature consistency-augmented) synthetic benchmark (`test_df`, `828` rows, `348` unique parent cycles, `8` regime groups): sensor fault detection reaches **Precision `0.9366`**, **Recall `0.8834`**, **F1 `0.9092`**, **non-faulty channel FAR `0.00356`** (`39/10,940`), and conditional reconstruction achieves **Normalized MAE `0.0246`** on all `576` detected true faults (`0.0229` on `556` `EvidenceGate`-accepted/degraded cells vs `0.0807` for `CrossSensorRidge` and `0.6279` for `MedianImputer`). Cross-split leakage checks pass (`0` train/val/test group or parent-cycle overlap; train-only scale variance matches `channel_scales_train.json` to `1.11e-16`), and no virtual/target channels (`CE`, `CP`, `SE`, `profile.txt`) leak into models (`max_target_perturbation_prediction_diff == 0.0`).

However, forensic end-to-end inspection reveals **four high-impact remediation blockers** between the offline/benchmark scientific core and the actual product ingestion/inference/UI runtime, plus **two secondary engineering gaps**:

1. **CRITICAL (`DEFECT-A1`) — Raw UCI `"nan"` Textual Routing Bug:** `_parse_single_file()` (`src/veyra/product/ingestion/registry.py:101-106`) checks `has_alpha = any(c.isalpha() for c in first_line)` on the first 512 bytes. A native headerless `<ch>.txt` file with `"nan"`/`"NaN"` tokens in row 0 triggers `has_alpha=True`, bypasses `UciHydraulicAdapter`, falls back to the scalar text parser, collapses an entire channel to its sample-0 scalar (`std=0.0`), and produces false alarm spikes up to **FAR `0.78571`** (`143` FPs on `missing_random`).
2. **CRITICAL (`DEFECT-A2`) — Systematic `154f`/`182f` vs `98f` Product Feature Drop:** Model training uses `154f` (`98` cycle stats + `28` sample-level `MISSINGNESS_FEATURE_NAMES` + `28` imputation indicators) expanded dynamically to `182` features (`ConsistencyAwareDetector`). Every product ingestion entrypoint (`registry.py:418-455`, `631-634`; `uci_adapter.py:105-114`, `192`; `real_data.py:65-91`; `sensor_mapping.py:26-51`) reduces uploads to **`98` columns**, explicitly dropping `missing_fraction` and `longest_missing_run_fraction` even when uploaded in a `154`-feature CSV. `RAEGCRPipeline._prepare_detector_df()` (`src/veyra/ra_egcr/pipeline.py:124-130`) then falls back to `np.isnan(<ch>_mean)`, turning any partial dropout (`0 < miss_frac < 1`) into `0.0` missingness and collapsing `missing_interval` recall from **`1.0000` (`111/111`) -> `0.1171` (`13/111`)** and `missing_random` recall from **`0.9905` (`104/105`) -> `0.0000` (`0/105`)**.
3. **HIGH (`DEFECT-B1`) — Sequential Quarantine & Recovery Isolated from Product Inference:** `dashboard/state.py:465` (`run_analysis_into_state`) calls stateless `RAEGCRPipeline.run()` and `build_sensor_explanations(..., row_pos=0)`, whereas `SequentialRecoveryMonitor` and `RAEGCRPipeline.run_sequence()` run **only** in `dashboard/views/recovery_studio.py` (`lines 481, 508-509`) and offline benchmark scripts. Moreover, `RAEGCRPipeline.run_sequence()` (`src/veyra/ra_egcr/pipeline.py:746-864`) updates `sensor_decision_states` / `provenance_records`, **without updating `fused_means` or `gated_reconstructed_means` during `QUARANTINED`/`RECOVERING` holdover cycles** when detector score drops below `tau_c` prior to readmission.
4. **HIGH (`DEFECT-E1`) — Silent Training-Median Substitution in `fused_means` on `REJECT`:** `RAEGCRPipeline._fuse_and_gate()` (`src/veyra/ra_egcr/pipeline.py:342`) sets `fused_faulty = np.where(rej_mask, self.train_medians_[ch], y_p)`, silently injecting fixed `train_medians_[ch]` into `fused_means` on `EvidenceGate == REJECT` (leaving `0` NaNs in `fused_means`) and feeding `ReliabilityConditionDiagnoser` (`src/veyra/models/reliability_diagnosis.py:24-43, 109-130`), which only abstains if `mean_rel < 0.70` or `max_p < 0.60` (so single- to 4-sensor `REJECT` outages can still produce non-abstained diagnoses backed by fixed training medians). `gated_reconstructed_means` (`NaN`) and `SensorExplanationRecord` (`reconstructed_value=None`) correctly withhold rejected values.

Two further architectural/edge-case defects are documented under **Should Fix If Time Permits** (`EvidenceGate` correlated donor blind spot + single-cycle `Overview` summary bias, and singleton-modality explanation transparency for `EPS1`/`VS1`), while **frozen conformal quantiles (`5` undercovered test sensors), detector thresholds, model weights, splits, and historical P34 reports are classified as Do Not Touch Before Submission**.

---

## 1. Current Verified System Architecture

| Stage | Verified Implementation | Inputs / Feature Space | Exact Behavior & Verified Constraints |
| :--- | :--- | :--- | :--- |
| **1. Sensor Schema & Modalities** | `src/veyra/data/constants.py`, `src/veyra/ra_egcr/regime.py` (`SENSOR_MODALITY`, `MODALITY_SENSORS`) | `14` physical sensors across `5` modalities | Pressure (`PS1..PS6`), Power (`EPS1` singleton), Flow (`FS1..FS2`), Temperature (`TS1..TS4`), Vibration (`VS1` singleton). Virtual channels (`CE`, `CP`, `SE`, `profile`) excluded via `EXCLUDED_VIRTUAL_CHANNELS`. |
| **2. Product Ingestion Layer** | `src/veyra/product/ingestion/{registry.py, uci_adapter.py, sensor_mapping.py}`, `src/veyra/product/real_data.py` | Multi-format upload (`.txt`, `.csv`, `.parquet`, `.xlsx`, `.mat`, `.npy`, `.h5`, `.zip`) | Emits **only `98` statistical features** (`7` per channel: `mean`, `std`, `min`, `max`, `diff1_std`, `half_delta`, `iqr`). Drops existing missingness columns in `registry.py:418-455`; raw UCI parser suffers `has_alpha` bug (`registry.py:104`). |
| **3. Feature Augmentation & Missingness Fallback** | `src/veyra/experimental/consistency_features.py`, `missingness_features.py`, `src/veyra/ra_egcr/pipeline.py:120-134` | `98` stats + `28` missingness + `28` indicators + `28` cross-modal residuals = **`182` features** | When `missing_*` columns are missing (`_has_missingness_cols(df) == False`), `_prepare_detector_df()` sets both `<ch>_missing_fraction` and `<ch>_longest_missing_run_fraction` to binary `np.isnan(<ch>_mean)`. Zeroes out partial within-cycle dropout (`0 < miss_frac < 1`). |
| **4. Anomaly Detection & Variance Guard** | `ConsistencyAwareDetector` (`src/veyra/experimental/consistency_detector.py:30-115`), `_apply_std_plausibility_guard` (`pipeline.py:136+`) | `182` features per channel -> `p_fault in [0, 1]`, `mask in {0, 1}` | Val-F1 calibrated per-sensor thresholds `thresholds_` (tie-break closest to `0.5`). Variance guard flags excessive high variance and conditional low-variance freeze/clipping (excluding `PS4`, which is natively zero-variance in healthy cycles). |
| **5. Regime Estimation** | `RegimeEstimator` (`src/veyra/ra_egcr/regime.py`) on `mask_faulty_channels(df, masks)` | Masked statistical inputs (faulty channels -> `NaN`) | Predicts discrete operating regime (`cooler`: `3`, `20`, `100`), class probabilities, regime entropy `H_reg`, and `regime_uncertain` (`max_prob < 0.70`). |
| **6. Dual-Pathway Reconstruction** | `MultiPathwayReconstructor` (`src/veyra/ra_egcr/reconstruction.py:15-84`) | `primary_models_` (`91` peer features) vs `cross_modal_models_` (non-same-modality peer features) | Uses `HistGradientBoostingRegressor` with native `NaN` donor handling. **Critical structural property:** for singleton modalities `EPS1` (`power`) and `VS1` (`vibration`), `cross_modal_feature_cols()` produces the **exact same `91` features** as `primary_models_` (`reconstruction.py:15-23`). |
| **7. Split-Conformal Uncertainty** | `RegimeAwareConformalEstimator` (`src/veyra/ra_egcr/conformal.py:17-351`) | OOF difficulty `scale_models_[ch]` (`train`) + `(regime, sensor)` quantiles (`val`, `alpha=0.10`, `min_cell_samples=9`) | Computes `s_hat` and `q_eff * s_hat` half-width. Uses conservative max across plausible regimes (`prob >= 0.10`) when `regime_uncertain`, and conservative `max(q_g, q_sensor)` when `sparse_cells_[(g, ch)]` is True. |
| **8. EvidenceGate** | `EvidenceGate.evaluate()` (`src/veyra/ra_egcr/gating.py:18-119`) | Primary vs cross-modal predictions, conformal width, donor counts, `train_bounds` | `REJECT` if `!finite_ok`, donors `< 8` healthy peers or `< 1` cross-modal peer, out of `train_bounds ± 1.0*sigma`, `norm_width > rej_ratio`, or `path_discrepancy > 25.0`. `DEGRADED` if `norm_width > acc_ratio`, `path_discrepancy > 2.0`, `sparse_fallback`, `regime_uncertain`, or `same_mod_lost`. Otherwise `ACCEPT`. |
| **9. Reliability, Fusion & Provenance** | `DynamicReliabilityEstimator` (`reliability.py:11-84`), `_fuse_and_gate()` (`pipeline.py:324-356`), `explanations.py` | `[0, 1]` internal reliability weights; `gated_reconstructed_means`, `fused_means`, `SensorExplanationRecord` | `gated_reconstructed_means` sets `REJECT -> NaN`; `explanations.py` sets `reconstructed_value=None` on `REJECT`. **However, `fused_means` substitutes `self.train_medians_[ch]` on `REJECT` (`pipeline.py:342`)**, and feeds `ReliabilityConditionDiagnoser` (`reliability_diagnosis.py`). |
| **10. Sequential Recovery & Dashboard** | `SequentialRecoveryMonitor` (`recovery.py:10-106`), `RAEGCRPipeline.run_sequence()` (`pipeline.py:746-864`), `dashboard/` | Sequential `df` rows with `required_clean_cycles=3`, `ewma_beta=0.50`, `ewma_thresh=0.85`, `max_escalation=3` | Wired **only** into `dashboard/views/recovery_studio.py` (`lines 481, 508-509`) and offline scripts. Product uploads via `dashboard/state.py:465` (`run_analysis_into_state`) call stateless `run()` only and cache `exps` at `row_pos=0`. |

---

## 2. Current SenseFusion Requirement Compliance Matrix

Cross-checked against `.agents/orchestration/phases/P29_SENSEFUSION_COMPLIANCE_MATRIX.md` (`11/11` claimed) vs verified runtime behavior in this session:

| # | SenseFusion Requirement | Prior P29 Claim | Verified Real Status | Evidence & Exact Condition / Gap |
| :---: | :--- | :--- | :--- | :--- |
| 1 | $\ge 3$ modalities | Verified (`5` modalities) | **MET** | `14` physical channels across `5` modalities (`pressure`, `power`, `flow`, `temperature`, `vibration`) in `SENSOR_MODALITY`. Caveat: `power` (`EPS1`) and `vibration` (`VS1`) are singletons. |
| 2 | Intentional sensor failure | Verified (Recovery Studio + benchmarks) | **MET (Synthetic)** | `apply_controlled_demo_fault` (`recovery_studio.py`) + `fault_injection.py` inject deterministic faults cleanly. Honest limitation: UCI Hydraulic 447 has equipment labels only, zero native sensor-fault ground truth. |
| 3 | Missing modality detection | `1.0` recall verified | **DEFECTIVE IN PRODUCT PATH** | On `154f` `test_df`: `missing_interval 111/111 (1.0000)`, `missing_random 104/105 (0.9905)`. Through **product ingestion (`98f`)**: `missing_interval` collapses to **`13/111 (0.1171)`**, `missing_random` to **`0/105 (0.0000)`**, and textual `"nan"` in raw `.txt` triggers **`FAR 0.32967–0.78571` (`DEFECT-A1`, `DEFECT-A2`)**. |
| 4 | Degraded modality detection | `1.0` recall verified | **MET (WITH FN DISCLOSED)** | Overall `test_df`: `P=0.9366, R=0.8834, F1=0.9092, FAR=0.00356` (`TP=576, FP=39, TN=10901, FN=76`). `76` FNs documented in `p34_2_model_validation_summary.json:497-521` (`48` frozen, `14` bias, `11` drift, `2` noise, `1` missing_random). |
| 5 | Dynamic reliability of remaining sensors | Verified | **MET (HEURISTIC)** | `DynamicReliabilityEstimator` (`reliability.py:11-84`) avoids consistency double-counting; observed `(1 - p_fault) * (1 - 0.15*H_reg)`; reconstructed capped at `0.50` (`ACCEPT`) / `0.25` (`DEGRADED`) / `0.0` (`REJECT`). Disclosed as internal weight, not calibrated probability. |
| 6 | Adaptive reconstruction | Verified (`RA-EGCR` beats baselines) | **MET** | Verified on `test_df`: conditional TP NMAE `0.0246` (`n=576`, vs Ridge `0.0820`, Median `0.6238`); selective gated NMAE `0.0229` (`n=556`, CI `[-0.0738, -0.0442]`); symmetric end-to-end NMAE `0.0585` (`n=652`). Singleton modalities `EPS1`/`VS1` lack distinct cross-modal pathway. |
| 7 | Temporary missing / abstention representation | Verified (`NaN` in `gated_reconstructed_means`) | **PARTIAL / GAP (`fused_means`)** | `gated_reconstructed_means` (`pipeline.py:339`) and `SensorExplanationRecord` (`explanations.py:451-453`) cleanly emit `NaN` / `None` on `REJECT`. **Gap:** `fused_means` (`pipeline.py:342`) replaces `REJECT` with `train_medians_[ch]`, feeding `ReliabilityConditionDiagnoser`; `run_sequence` does not update `gated_reconstructed_means`/`fused_means` on `QUARANTINED` holdover cycles (`DEFECT-E1`, `DEFECT-B1`). |
| 8 | Uncertainty quantification | Verified (`0.9291` in P29; `0.9187` in P34.2) | **PARTIAL / DISCLOSED** | Val-calibrated `alpha=0.10` achieves **`0.9187` micro pooled (`565/615`)** and **`0.9375` TP-only (`540/576`)**, but **`5/14` individual sensors under-cover on `test_df`** (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`). UI discloses this via `_load_known_undercovered_sensors()` (`explanations.py:848-851`). |
| 9 | Observed vs inferred provenance distinction | Verified | **MET** | `SensorExplanationRecord` (`OBSERVED`, `INFERRED`, `RECONSTRUCTED`, `REJECTED`, `MISSING_FROM_UPLOAD`, `PRESENT_BUT_INVALID`, `INSUFFICIENT_EVIDENCE`), `Evidence & Audit` exports (CSV/JSON), and `Sensor Intelligence` preserve explicit provenance. |
| 10 | Continued operation with missing sensors & abstention | Verified (`8`-sensor threshold) | **MET ON OUTAGES / GAP ON CORRELATED SHIFT** | `< 8` healthy sensors or `< 3` modalities yields `100%` `INSUFFICIENT_EVIDENCE` abstention (`coverage_eligibility`, `EvidenceGate`). **Gap:** correlated donor shift (e.g. `7` peers swapped to mismatched cycle -> `path_disc=0.2845 < 2.0`) receives `gate=ACCEPT` (`10.877 bar` error, uncovered) (`DEFECT-C1`). |
| 11 | Recalibration after restoration | Verified in Recovery Studio | **PARTIAL / UI-ISOLATED GAP** | `SequentialRecoveryMonitor` (EWMA residual + `required_clean_cycles` dwell + retry escalation) works inside `Recovery Studio` (`recovery_studio.py:481, 508-509`), **but is absent from `run_analysis_into_state` (`Overview`, `Sensor Intelligence`, `Evidence & Audit`)** (`DEFECT-B1`). Performs state readmission, not online conformal/baseline statistical recalibration (`DEFERRED-R1`). |

---

## 3. Critical Defects (Prioritized & Categorized)

### Category A — Must Fix Before Submission

#### `DEFECT-A1` [CRITICAL] — Raw UCI Text Routing Corrupted by `"nan"` / Non-Numeric Alphabetic Tokens
- **Exact Location:** `src/veyra/product/ingestion/registry.py`, `_parse_single_file()` (`lines 101-106`)
- **Verified Evidence:**
  ```python
  if uci_channel is not None and det.format_name in ("txt", "dat", "tsv", "text"):
      first_line = raw_bytes[:512].decode("utf-8", errors="ignore").splitlines()[0] if raw_bytes else ""
      has_alpha = any(c.isalpha() for c in first_line)
      if not has_alpha or uci_channel in ("CE", "CP", "SE", "profile"):
          return ADAPTER_REGISTRY["uci_txt"].parse(raw_bytes, filename)
  ```
  Reproduced in Phase 2A verification: when `PS1.txt` has missing samples serialized as `"nan"` / `"NaN"` in its opening 512 bytes, `has_alpha` becomes `True`, skipping `UciHydraulicAdapter`. The file falls through to `ADAPTER_REGISTRY["txt"]`, receives `detected_formats: ["txt", "uci_txt"]`, collapses `PS1` to sample-0 scalar values (`mean=145.48, std=0.0`), and triggers massive false alarms (**`FP=60`, `FAR=0.32967`** on `missing_interval`; **`FP=143`, `FAR=0.78571`** on `missing_random`).
- **SenseFusion Impact:** Completely breaks native UCI `.txt` ingestion under missing-data injections (Requirements #3 and #10), corrupting healthy channels and downstream reconstruction.
- **Smallest Safe Correction:** Instead of checking `any(c.isalpha() for c in first_line)`, inspect tab/whitespace-delimited tokens on the first non-empty line(s): route to `uci_txt` whenever tokens parse cleanly as floats (where Python `float("nan")`, `float("inf")`, `float("-inf")` are valid numeric tokens!) and are **not** genuine header column names (e.g., reject as header only if non-numeric string tokens fail `float(tok)` or explicitly contain physical channel header strings). Preserve headerless UCI validation for `CE`, `CP`, `SE`, `profile`.
- **Tests Needed:** Add regression test in `tests/test_universal_ingestion.py` (or new `tests/test_p35_missingness_ingestion.py`) testing multi-file raw UCI `.txt` upload containing `"nan"` at sample index `0` and partial NaN intervals (`30%` dropout), asserting `detected_formats == ["uci_txt"]`, exact `PS1_std > 0`, and missingness recovery without peer FPs.
- **Effort:** Low (`~15` LOC).
- **Regression Risks:** Must still reject genuine CSV/TSV files with alphabetic headers named e.g. `PS1.txt` (where row 0 is `timestamp, PS1` — `float("timestamp")` raises `ValueError`, cleanly avoiding false routing).

---

#### `DEFECT-A2` [CRITICAL] — Product Ingestion Collapses `154f`/`182f` Feature Contract to `98` Columns (Missingness Blindness)
- **Exact Locations:**
  - `src/veyra/product/ingestion/registry.py`, `ingest_uploaded_files()` (`lines 418-455` pre-summarized path and `lines 631-634` tabular time-series path)
  - `src/veyra/product/ingestion/uci_adapter.py`, `summarize_uci_matrix_to_features()` (`lines 105-114`, called at `line 192`)
  - `src/veyra/product/real_data.py`, `_summarize_series_to_cycle_row()` (`lines 65-91`)
  - `src/veyra/product/ingestion/sensor_mapping.py`, `EXPECTED_98_FEATURE_COLS` / `is_preprocessed_98_feature_df()` (`lines 26-51`)
  - Consumer fallback: `src/veyra/ra_egcr/pipeline.py`, `RAEGCRPipeline._prepare_detector_df()` (`lines 124-130`)
- **Verified Evidence:**
  - `ConsistencyAwareDetector` expects **`182` features** (`98` stats + `28` `MISSINGNESS_FEATURE_NAMES` [`missing_fraction`, `longest_missing_run_fraction`] + `28` imputation indicators + `28` cross-modal consistency features).
  - `summarize_uci_matrix_to_features()` (`uci_adapter.py:105-114`) and `_summarize_series_to_cycle_row()` (`real_data.py:65-91`) compute **only** the `7` finite statistics (`mean`, `std`, `min`, `max`, `diff1_std`, `half_delta`, `iqr`) per sensor (`98` total) and discard raw NaN masks.
  - Worse, `ingest_uploaded_files()` (`registry.py:418-455`) constructs a fresh `feature_df` copying **only** `7 * 14 = 98` columns even when the uploaded file (e.g. `data/experimental/missingness_aware_benchmark_154f.csv`) already contains all `28` `MISSINGNESS_FEATURE_NAMES` columns!
  - Downstream in `RAEGCRPipeline._prepare_detector_df()` (`pipeline.py:124-130`), `_has_missingness_cols(df)` returns `False` and fills both `missing_fraction` and `longest_missing_run_fraction` with binary `np.isnan(<ch>_mean)`.
  - **Reproduced Impact:**
    - On `test_df` (`828` rows): overall recall drops **`0.8834 -> 0.5736`**, F1 drops **`0.9092 -> 0.7023`**; `missing_interval` drops **`111/111 (1.0000) -> 13/111 (0.1171, 98 FN)`**; `missing_random` collapses **`104/105 (0.9905) -> 0/105 (0.0000, 105 FN)`**.
    - On Cycle `384` `30%` dropout (`14` interval + `14` random cycles): `154f` path achieves **`14/14` (`P=1.0, R=1.0, FAR=0.0`)**, while `98f` achieves **`0/14` (`R=0.0`)**; multi-channel CSV with `30%` `TS1` dropout produces `(1, 98)`, misses `TS1`, and flags **`5` healthy peer channels (`PS2, PS3, EPS1, FS1, TS3`)**.
- **SenseFusion Impact:** Directly breaks Requirement #3 (Missing Modality Detection) for any partial, intermittent, or burst sensor dropout uploaded via raw time series, UCI `.txt`, or even `154f` benchmark CSVs through the product UI (`Sensor Intelligence` also renders `"0.0%"` missingness for partial dropouts because `feature_df` lacks `<ch>_missing_fraction` — `sensor_intelligence.py:167-175`).
- **Smallest Safe Correction (Zero Model Retraining):**
  1. In `uci_adapter.py::summarize_uci_matrix_to_features()`, compute `extract_missingness_features(row_vec)` (`missing_fraction` and `longest_missing_run_fraction`) per cycle for each channel (`pipeline_126f` = `98` stats + `28` missingness features; note `SimpleImputer` adds the `28` binary indicators and `ConsistencyAwareDetector` computes the `28` consistency columns at runtime — `train_df`/`test_df` model weights remain 100% unchanged).
  2. In `real_data.py::_summarize_series_to_cycle_row()`, call `extract_missingness_features(vals)` on the raw (unfiltered) channel series `vals = df[ch].to_numpy(dtype=np.float64)` and populate `row[f"{ch}_missing_fraction"]` and `row[f"{ch}_longest_missing_run_fraction"]`.
  3. In `registry.py:418-455` (pre-summarized matrix path), preserve `<ch>_missing_fraction` and `<ch>_longest_missing_run_fraction` whenever present in `combined_df` (using `pd.to_numeric(..., errors="coerce")`), and fill `1.0` for missing channels / `0.0` (or `np.nan` when invalid) cleanly without dropping uploaded `126f`/`154f` missingness columns. Also preserve backward compatibility with `98f`-only external CSVs (where `registry.py` keeps the 98 stats and populates binary NaN missingness or leaves `pipeline.py` fallback intact).
  4. Reconcile partial `0 < missing_fraction < 1` + unflagged `p_fault` display edge-case or verify `ConsistencyAwareDetector` detects 30% interval/random dropouts (`14/14` verified once missingness columns are supplied!).
- **Tests Needed:** Reproduce via pytest:
  - Raw UCI `.txt` (`30%` interval & random dropout on Cycle 384) through `ingest_uploaded_files()` -> `RAEGCRPipeline.run()` -> assert `126`/`154` missingness cols populated and partial dropout recall matches `154f` (`14/14`, zero peer FPs).
  - Multi-channel CSV (`TS1` `30%` dropout) -> assert `TS1_missing_fraction == 0.30` and `TS1` flagged (`mask == 1`) with `0` peer false positives.
  - Pre-summarized `missingness_aware_benchmark_154f.csv` subset upload -> assert missingness columns preserved and partial-dropout metrics match direct DataFrame `ra_egcr.run()` (`111/111` interval, `104/105` random).
  - Verify `tests/test_universal_ingestion.py` backward compatibility on `98f`-only CSVs.
- **Effort:** Low-Medium (`~60` LOC across 3 files).
- **Regression Risks:** Existing UI tests checking `feature_df.shape == (N, 98)` (`if any`) must be audited first; grep `tests/` for `98` or `EXPECTED_98_FEATURE_COLS` before changing column output of `_summarize_series_to_cycle_row` / `registry.py`. (Option: update strict `== 98` test assertions only if verifying backward compatibility, or check whether existing tests expect `set(EXPECTED_98_FEATURE_COLS).issubset(feature_df.columns)`).

---

#### `DEFECT-B1` [HIGH] — Sequential Quarantine Holdover & Recovery State Disconnected from Product Pipeline (`run_analysis_into_state`)
- **Exact Locations:**
  - `dashboard/state.py`, `run_analysis_into_state()` (`lines 465-486`)
  - `src/veyra/ra_egcr/pipeline.py`, `RAEGCRPipeline.run_sequence()` (`lines 746-864`)
  - Consumers: `dashboard/views/overview.py`, `dashboard/views/sensor_intelligence.py`, `dashboard/views/evidence_audit.py` vs isolated `dashboard/views/recovery_studio.py:481, 508-509`
- **Verified Evidence:**
  - `Select-String` across all `dashboard/**/*.py` confirms `SequentialRecoveryMonitor` and `run_sequence` are referenced **only** in `dashboard/views/recovery_studio.py` (`lines 36, 481, 508-509`).
  - `run_analysis_into_state` (`dashboard/state.py:465`) always calls `res = system["ra_egcr"].run(feature_df, include_provenance=True)`. Multi-cycle uploads (`len(feature_df) > 1`, such as a uploaded `16`-cycle recovery episode or sequential UCI run) therefore have **zero** quarantine holdover, dwell validation (`required_clean_cycles`), EWMA residual tracking, or `SENSOR_RECOVERY_PENDING` state transitions in `Overview`, `Sensor Intelligence`, or `Evidence & Audit`.
  - Furthermore, inside `RAEGCRPipeline.run_sequence()` (`src/veyra/ra_egcr/pipeline.py:834-848`): when `mon.step()` assigns `SensorState.QUARANTINED` or `SensorState.RECOVERING` on a holdover cycle where single-cycle `fault_prob < det_thresh` (e.g., immediately after physical repair while dwell validation `required_clean_cycles=3` is in progress), `run_sequence` updates `sensor_decision_states` and `provenance_records[*]["decision_state"]`, **but does not record explicit per-cycle `recovery_states` cleanly or prevent `fused_means` from trusting the still-quarantined raw sensor mean during probation**. Also in `build_sensor_explanations()` (`explanations.py:325, 353-391`), support for `recovery_states: dict[str, str]` **already exists**, yet `dashboard/state.py:468` never passes `recovery_states`!
- **SenseFusion Impact:** Directly impacts Requirement #11 (Recalibration / Recovery after restoration) and Requirement #7 (quarantined holdover protection): a user uploading a multi-cycle sequence with a restoring sensor gets Cycle-by-Cycle stateless decisions in the main analytical workstation (`Overview`, `Sensor Intelligence`, `Evidence & Audit`), making the sequential recovery monitor appear confined to the demo lab (`Recovery Studio`).
- **Smallest Safe Correction:**
  1. Extend `RAEGCRPipeline.run_sequence()` to preserve per-cycle `recovery_states` (`seq_trace` already emits `step`, `sensor`, `sensor_state`, `ewma_res`, `clean_streak`, `recovery_attempts`) and optionally store/return sequential state cleanly; crucially, for cycles marked `QUARANTINED`, `MISSING`, or `RECOVERING` during active sequential holdover (where `new_st in {QUARANTINED, MISSING, RECOVERING}` and single-cycle `detector_masks == 0`), either populate a clean `recovery_trace` + pass cycle `recovery_states` into `build_sensor_explanations(..., recovery_states=...)`, AND ensure `res.gated_reconstructed_means` / `fused_means` reflect quarantined substitution/abstention consistently without breaking single-cycle `run()` determinism or existing P34.2 benchmarks (`run()` stays untouched for independent single-cycle IID evaluation!).
  2. In `dashboard/state.py::run_analysis_into_state()`: when `len(feature_df) > 1` (and upload is ordered time-series/sequential cycles), call `run_sequence()` (overhead measured cleanly in Section 1 / validation: `SequentialRecoveryMonitor` loop is linear $O(N \cdot 14)$ scalar steps, milliseconds on typical uploads), store `seq_trace` in payload, and extract cycle `row_pos` `recovery_states` so `Overview`, `Sensor Intelligence`, `Evidence & Audit` all display authentic `QUARANTINED`/`RECOVERING`/`HEALTHY` dwell states and EWMA traces! (Preserve `run()` fast path or toggle for huge unordered batch evaluations if needed, e.g., when `len(feature_df) > 500` or allow explicit sequential mode / auto for uploaded time-series/episodes).
- **Tests Needed:**
  - Multi-cycle test uploading a `16`-cycle `episodes_df` subset through `run_analysis_into_state` / dashboard state -> assert `seq_trace` present, holdover cycles emit `PRESENT_AND_QUARANTINED` / `PRESENT_AND_SUSPECT` (`SENSOR_RECOVERY_PENDING`) in `build_sensor_explanations(..., row_pos=k, recovery_states=...)` for `Overview`, `Sensor Intelligence`, and `Evidence & Audit`.
  - Assert `RAEGCRPipeline.run()` on `test_df` (`828` rows) gives byte-for-byte identical detection/NMAE/coverage outputs (zero regression to frozen P34.2 metrics).
- **Effort:** Medium (`~80–120` LOC).
- **Regression Risks:** On shuffled IID benchmark datasets (like `test_df`), consecutive rows are NOT temporal neighbors; `run_sequence` MUST only activate sequentially when rows represent an ordered sequence (or explicitly in UI/state for sequential uploads/episodes, keeping `ra.run()` stateless!).

---

#### `DEFECT-E1` [HIGH] — Silent Training-Median Substitution in `fused_means` on `EvidenceGate == REJECT`
- **Exact Locations:**
  - `src/veyra/ra_egcr/pipeline.py`, `RAEGCRPipeline._fuse_and_gate()` (`line 342`)
  - Downstream consumer: `src/veyra/ra_egcr/pipeline.py` (`line 585`) -> `ReliabilityConditionDiagnoser.predict_with_confidence()` (`src/veyra/models/reliability_diagnosis.py:24-43, 109-131`)
- **Verified Evidence:**
  - At `pipeline.py:339-343`:
    ```python
    gated_vals = np.where(rej_mask, np.nan, y_p)
    gated_rec.loc[f_idx, ch] = gated_vals

    fused_faulty = np.where(rej_mask, self.train_medians_[ch], y_p)
    fused_col[is_faulty] = fused_faulty
    ```
  - Verified directly on `test_df`: all `20/20` `TP REJECT` cells have `gated_reconstructed_means == NaN`, **while `max |fused_means - train_medians_| == 0.000000000000`**.
  - Notice `reports/p34_2/p34_2_model_validation_summary.json:584` explicitly tracks `"nan_in_fused_means": 0` (meaning existing tests/contracts check that `fused_means` has no NaNs for downstream dense callers!).
  - However, `ReliabilityConditionDiagnoser.predict_with_confidence()` (`reliability_diagnosis.py:109-130`) uses `fused_means` (which silently substitutes `train_medians_[ch]` on `REJECT`!) and only forces `diagnosis_abstain = True` when `mean_rel < 0.70` (`min_mean_reliability`) or `max_p < 0.60`. When `1–4` channels hit `REJECT` (`rel=0.0`) while remaining `10–13` healthy channels have `rel ~ 0.98`, `mean_rel` is `>= 0.70` (e.g., `11 * 0.98 / 14 = 0.77`), so diagnosis proceeds over fabricated fixed training medians without flagging `"rejected_channels_in_fusion"`!
- **SenseFusion Impact:** Violates Requirement #7 (temporary missing/abstained representation — `train_medians_` is a silent constant imputation!) and VEYRA Rule §5 ("Never silently replace a faulty observation with an inferred value" / fixed constant).
- **Smallest Safe Correction:**
  - Do **NOT** blindly break legacy tests checking `fused_means.isna().sum() == 0` without checking those tests first (`grep` `fused_means` across `tests/`). Instead:
    1. Audit `tests/` for all assertions on `res.fused_means`. Notice `build_reliability_diagnosis_features()` feeds `HistGradientBoostingClassifier`, which **natively handles `np.nan` directly** (and already receives `NaN` for the other `6` feature suffixes `{std, min, max, diff1_std, half_delta, iqr}` via `mask_faulty_channels()` at `reliability_diagnosis.py:23`!).
    2. Preferred scientific fix (verify existing test contracts first!): keep `res.fused_means` either `NaN`-preserving on `REJECT` **OR** keep `fused_means` explicit + pass `gated_reconstructed_means` (`NaN` on `REJECT`) into `ReliabilityConditionDiagnoser.predict_with_confidence()` (recomputing only if frozen `diagnoser_` expects `train_medians_` vs `NaN` — wait: note rule **do NOT retrain models**! Check whether passing `NaN` on `<ch>_mean` changes `diagnoser_` behavior or if abstaining / setting `diagnosis_decision_states` to `SUPPORTED_WITH_UNCERTAINTY` / gating diagnosis when any channel is `REJECT` is safer without retraining!).
    3. Even cleaner zero-retrain fix: add an explicit **`fusion_fallback_mask`** / provenance flag on `RAEGCRResult` (or keep `gated_reconstructed_means` as canonical downstream missingness-preserving matrix), never report `train_medians_` without explicit disclosure, AND in `pipeline.py:591-600`, whenever any channel has `gate == REJECT` on a cycle, prevent `DecisionState.SUPPORTED` (`SUPPORTED_WITH_UNCERTAINTY` or `INSUFFICIENT_EVIDENCE` if `<8` peers / target-critical channels rejected) and mark `"train_median_fallback_used"` explicitly in diagnosis provenance / audit JSON! Check if tests allow changing `fused_means` directly to `NaN` on `REJECT` -> only change `fused_means` itself if zero existing regression/validation contracts break, otherwise expose `gated_reconstructed_means` cleanly and block silent median confidence.
- **Tests Needed:** Verify `test_p22_ra_egcr.py`, `test_p23_audit_regressions.py`, and `p34_2` validation assertions against `fused_means` vs `gated_reconstructed_means`; add test asserting that a cycle with `EvidenceGate == REJECT` never marks downstream diagnosis as unconditional `DecisionState.SUPPORTED` or silently reports a constant median as a valid sensor reading.
- **Effort:** Low (`~25–40` LOC after checking `tests/`).
- **Regression Risks:** High care needed around `p34_2_model_validation_summary.json:584` (`nan_in_fused_means == 0`) and existing tests checking `fused_means` has no `NaN`. Inspect all callers in `tests/` and `scripts/` before choosing between `NaN` in `fused_means` vs explicit disclosure + abstention guard in `diagnoser_` / `pipeline.py`.

---

### Category B — Should Fix If Time Permits

#### `DEFECT-C1` [MEDIUM-HIGH] — `EvidenceGate` Correlated / OOD Donor Shift Blind Spot
- **Exact Location:** `src/veyra/ra_egcr/gating.py`, `EvidenceGate.evaluate()` (`lines 47-119`)
- **Verified Evidence:** Reproduced directly in Phase 2C: when `PS1` is missing and `7` peer sensors are swapped with a mismatched held-out test cycle (`9 >= 8` sensors still marked healthy), `EvidenceGate` checks agreement between `y_primary` and `y_cross_modal` (`line 80`). Because **both** regressors condition on the same mismatched donor vector, they agree closely (`path_discrepancy = 0.2845 <= 2.0`), causing **`gate = ACCEPT`** with `pred = 161.960 bar` vs ground truth `172.836 bar` (`error = 10.877 bar = 0.6466 sigma`, **outside** conformal interval `[158.570, 165.349]`).
- **SenseFusion Impact:** Reduces trustworthiness under adversarial / multi-sensor unflagged correlated shifts (Requirement #10).
- **Smallest Safe Correction (No Model Retraining):** Add a non-retrained **donor-cohort consistency guard** inside `RAEGCRPipeline._fuse_and_gate()` / `EvidenceGate.evaluate()` using the already-computed `ConsistencyAwareDetector` inputs (`cons_df` / cross-modal residual z-scores of the remaining `>= 8` supposedly healthy donors, or healthy-donor anomaly probability tail `max(p_fault)` / mean cross-modal z-score): if unflagged donor channels exhibit elevated latent cross-modal disagreement (e.g., max donor anomaly probability or mean donor consistency residual exceeds a `val`-only p99 bound while below threshold `tau_c`), downgrade `ACCEPT -> DEGRADED` (or `REJECT` if severe). **Must be calibrated on `val_df` only and verified not to degrade `test_df` selective NMAE or coverage.**
- **Tests Needed:** Unit test on the correlated `7`-donor swap adversarial case verifying `EvidenceGate` downgrades `ACCEPT -> DEGRADED` or `REJECT`; verify `test_p23_audit_regressions.py` and `test_df` gate distribution stay within documented bounds.
- **Effort:** Medium (`~50` LOC + `val_df` verification).
- **Regression Risks:** Could over-downgrade clean/degraded operating regimes on `test_df` into `DEGRADED`/`REJECT` if threshold is too tight -> verify strict `val_df`-only quantile check and check `test_df` `455/101/20` breakdown before accepting.

---

#### `DEFECT-B2` [MEDIUM] — `Overview` View & Default Analysis Payload Locked to Cycle `0` on Multi-Cycle Uploads
- **Exact Locations:**
  - `dashboard/state.py`, `run_analysis_into_state()` (`line 468`: `build_sensor_explanations(..., row_pos=0)`)
  - `dashboard/views/overview.py` (`lines 257-340`: computes `state_counts`, `"Sensor Distribution (14)"`, `"Joint (cyc 0)"`, and `"Latest Evidence & Recovery Decisions"` purely from `exps` at Cycle `0`)
- **Verified Evidence:** While `Sensor Intelligence` (`sensor_intelligence.py:128-134`) and `Evidence & Audit` (`evidence_audit.py:139-145`) dynamically call `build_sensor_explanations(..., row_pos=sel_cycle)` when `sel_cycle > 0`, `Overview` displays only Cycle `0`'s `14` sensor records. On any multi-cycle dataset where Cycle `0` is healthy and Cycle `k > 0` contains a fault or `REJECT`, `Overview` displays `"Healthy (Consistent)"` / `"14 Healthy / 0 Faulty"` alongside subtext showing flagged cycles (`e.g. 5/16 cyc`), creating a confusing UX contradiction during live demo walkthroughs. (Note also minor session-key mismatch in `evidence_audit.py:135-137` initializing `"ar_cycle_idx"` while reading `key="ea_cycle_idx"`).
- **SenseFusion Impact:** Live judging clarity and observability across multi-cycle sequences (`Overview` KPIs).
- **Smallest Safe Correction:** In `dashboard/views/overview.py`, either add a clean cycle selector / auto-focus the latest or worst-flagged cycle summary (clearly labelled e.g. `"Worst / Selected Cycle k"` alongside dataset-wide flagged-cycle totals), and align `"ea_cycle_idx"` initialization in `evidence_audit.py:135-137`.
- **Tests Needed:** Update/add smoke check in `tests/test_phase4_ui_transformation.py` / `tests/test_t021_dashboard_smoke.py` verifying `Overview` surfaces flagged cycle status when Cycle `0` is clean and Cycle `k > 0` is faulty.
- **Effort:** Low (`~25` LOC).
- **Regression Risks:** Low; purely UI presentation logic.

---

#### `DEFECT-C2` [MEDIUM] — Singleton Modalities (`EPS1`, `VS1`) Collapse Dual Pathways to Identical Input Features
- **Exact Location:** `src/veyra/ra_egcr/reconstruction.py`, `cross_modal_feature_cols()` (`lines 15-23`) and `MultiPathwayReconstructor` (`lines 26-52`)
- **Verified Evidence:** Because `SENSOR_MODALITY["EPS1"] == "power"` (only `EPS1`) and `SENSOR_MODALITY["VS1"] == "vibration"` (only `VS1`), filtering `SENSOR_MODALITY[ch] != target_mod` returns the **exact same `13` channels (`91` features)** as `primary_models_`. Consequently `y_primary` and `y_cross_modal` lack independent modality diversity (`same_mod_lost` never triggers, `gating.py:96-97`), and all **`5/5` `DEGRADED, y_true=0` FPs on `test_df`** occurred on `VS1` with **`0%` coverage** (`VS1` overall coverage `0.6667`, worst in benchmark).
- **SenseFusion Impact:** Modality-loss / pathway-independence limitation on `EPS1` and `VS1`.
- **Smallest Safe Correction (No Model Retraining):** Surface an explicit, machine-readable caveat flag in `SensorExplanationRecord.conflicting_evidence` / `Evidence & Audit` / `Sensor Intelligence` whenever reconstructing a singleton modality (`EPS1` or `VS1`) stating `"Singleton modality — primary and cross-modal pathways share the same 13 peer sensors (no intra-modal redundancy)"`, rather than falsely implying two disjoint predictor feature sets. Do **not** alter frozen `MultiPathwayReconstructor` models before Dec 6.
- **Tests Needed:** Assert `SensorExplanationRecord.conflicting_evidence` includes singleton-modality disclosure when `VS1` or `EPS1` is reconstructed.
- **Effort:** Low (`~10` LOC).
- **Regression Risks:** Negligible; check string-matching tests on `conflicting_evidence` if any.

---

### Category C — Do Not Touch Before Submission

| Item ID | Component / Metric | Verified Finding | Why Freeze Until After Dec 6 Submission |
| :--- | :--- | :--- | :--- |
| **`FROZEN-D1`** | Conformal per-sensor under-coverage (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`; micro pooled `0.9187`, TP-only `0.9375`) | Finite-sample split-conformal (`alpha=0.10`, `min_cell=9`) gives marginal/TP coverage > `0.90`, with conditional regime-cell variance on small test cells (e.g. `VS1 c3 8/20=0.400`, `EPS1 c100 7/14=0.500`). | Adjusting quantiles or conformal multipliers using `test_df` outcomes violates statistical validity (data leakage!). `build_dataset_analysis_summary()` already surfaces this warning explicitly in UI & JSON (`explanations.py:848-851`). |
| **`FROZEN-M1`** | Frozen `ConsistencyAwareDetector` thresholds (`76` FNs: `48` frozen, `14` bias, `11` drift), `MultiPathwayReconstructor` (`max_iter=150`), `ReliabilityConditionDiagnoser` OOF fit coupling (`pipeline.py:497-537`), UCI splits & raw data, historical reports (`reports/p34*`, `reports/final_audit/*`, `reports/scientific_audit/*`) | Verified reproducible, zero train/val/test leakage, `1.58s` / `7.12s` inference on `2,205` cycles, `29.41 MB` traced peak memory. | Retraining or tuning detector thresholds/models right before Dec 6 risks invalidating all `146` tests, cached serialized artifacts, bootstrap CIs, and competition disclosure tables. |
| **`DEFERRED-R1`** | True post-restoration statistical recalibration (re-estimating conformal scale/quantile shift or post-maintenance bias offset after hardware sensor swap) | `SequentialRecoveryMonitor` validates dwell & EWMA residuals for trust readmission, rather than updating statistical calibration parameters online. | Proper online conformal adaptive inference (e.g. ACI / post-repair baseline fitting) requires new longitudinal calibration protocols beyond the Dec 6 freeze; document honestly as recovery trust-validation + planned adaptive recalibration. |

---

## 4. Exact Implementation Locations

| Defect ID | Severity | File Path | Function / Class / Lines | What Must Change |
| :--- | :---: | :--- | :--- | :--- |
| `DEFECT-A1` | **CRITICAL** | `src/veyra/product/ingestion/registry.py` | `_parse_single_file()` (`L101-106`) | Replace `any(c.isalpha() ...)` heuristic with numeric-token check (`float(tok)` allowing `nan`/`inf`) so textual `NaN` in UCI `.txt` still routes to `uci_txt`. |
| `DEFECT-A2` | **CRITICAL** | `src/veyra/product/ingestion/uci_adapter.py` | `summarize_uci_matrix_to_features()` (`L105-114`, `L192`) | Add `extract_missingness_features()` (`missing_fraction`, `longest_missing_run_fraction`) per cycle/channel (`+2` cols/channel). |
| `DEFECT-A2` | **CRITICAL** | `src/veyra/product/real_data.py` | `_summarize_series_to_cycle_row()` (`L65-91`) | Extract `extract_missingness_features(vals)` on unfiltered raw column array `vals` before filtering `finite`. |
| `DEFECT-A2` | **CRITICAL** | `src/veyra/product/ingestion/registry.py` | `ingest_uploaded_files()` (`L418-455`) | Preserve `<ch>_missing_fraction` and `<ch>_longest_missing_run_fraction` when uploaded (`154f`/`126f` files) instead of stripping to `98` cols. |
| `DEFECT-B1` | **HIGH** | `src/veyra/ra_egcr/pipeline.py` | `RAEGCRPipeline.run_sequence()` (`L746-864`) | Return/attach explicit sequential `recovery_states` map & ensure quarantined/recovering holdover cycles respect non-observed gating cleanly. |
| `DEFECT-B1` | **HIGH** | `dashboard/state.py` | `run_analysis_into_state()` (`L465-486`) | Invoke `run_sequence()` when `len(feature_df) > 1` on sequential uploads/episodes, store `seq_trace`, and pass cycle `recovery_states` to `build_sensor_explanations()`. |
| `DEFECT-E1` | **HIGH** | `src/veyra/ra_egcr/pipeline.py` & `src/veyra/models/reliability_diagnosis.py` | `_fuse_and_gate()` (`L339-351`), `run()` (`L585-600`) | Eliminate silent unqualified median acceptance: prevent unconditional `DecisionState.SUPPORTED` when any channel hits `REJECT`, disclose fallback explicitly, and verify whether `fused_means` callers permit `NaN` or require strict explicit fallback mask. |
| `DEFECT-C1` | **MED-HIGH** | `src/veyra/ra_egcr/gating.py` | `EvidenceGate.evaluate()` (`L47-119`) | Optional `val`-calibrated donor-cohort plausibility check downgrading `ACCEPT -> DEGRADED` under correlated donor shift. |
| `DEFECT-B2` | **MEDIUM** | `dashboard/views/overview.py`, `evidence_audit.py` | `render_overview()` (`L257-340`), `render_evidence_audit()` (`L135-137`) | Surface worst/flagged cycle summary alongside Cycle `0` in `Overview`; align `ea_cycle_idx` key init. |
| `DEFECT-C2` | **MEDIUM** | `src/veyra/product/explanations.py` | `build_sensor_explanations()` (`L463-470`) | Append explicit `"Singleton modality"` note to `conflicting_evidence` for `EPS1`/`VS1` reconstructions. |

---

## 5. Minimal Remediation Plan (Ordered, Isolated, Zero Retraining)

Follow the strict single-change-and-verify discipline:

1. **Step 1 — Fix `DEFECT-A1` (`has_alpha` raw UCI `.txt` `"nan"` bug):**
   - Edit only `_parse_single_file()` in `src/veyra/product/ingestion/registry.py`.
   - Add targeted unit test (raw `PS1.txt` with `"nan"` in row 0 + partial NaN intervals).
   - Run `pytest tests/test_universal_ingestion.py` + new test; confirm `detected_formats == ["uci_txt"]` and false alarms vanish.
2. **Step 2 — Fix `DEFECT-A2` (Propagate `missing_fraction` + `longest_missing_run_fraction` end-to-end):**
   - First search `tests/` for strict `98`-column assertions (`Select-String -Path "tests\*.py" -Pattern "EXPECTED_98|shape\[1\] == 98|len\(.*columns\) == 98"`).
   - Update `uci_adapter.py::summarize_uci_matrix_to_features()`, `real_data.py::_summarize_series_to_cycle_row()`, and `registry.py:418-455` so both raw multi-row uploads, UCI `.txt` archives, and `154f` CSVs preserve the `28` missingness features (`feature_df` contains `98 + 28 = 126` model columns cleanly, while `pipeline.py` dynamically computes the `28` consistency cols and `SimpleImputer` emits the `28` indicators = `182` total).
   - Verify reproduction on Cycle `384` `30%` dropout (`14/14` interval + random, `0` peer FPs) AND full `test_df`-style partial-dropout ingestion (`111/111` interval, `104/105` random) -> run all ingestion + `RA-EGCR` tests.
3. **Step 3 — Fix `DEFECT-E1` (Explicit provenance & diagnosis safety on `EvidenceGate == REJECT`):**
   - Check all `fused_means` assertions across `tests/` and `scripts/`.
   - Ensure `pipeline.py` exposes an explicit rejection/fallback mask (`median_fallback_used` or `NaN` in `fused_means` only if downstream dense contracts pass—otherwise keep `gated_reconstructed_means` `NaN` authoritative, never allow `DecisionState.SUPPORTED` on diagnosis when any sensor hit `REJECT`, and export explicit fallback disclosure in `explanations.py` / `Evidence & Audit`).
   - Add targeted regression tests verifying `1..4`-sensor `REJECT` does not silently return `SUPPORTED` diagnosis.
4. **Step 4 — Fix `DEFECT-B1` (Wire `SequentialRecoveryMonitor` / `run_sequence` into Product Inference):**
   - Update `RAEGCRPipeline.run_sequence()` to expose per-cycle sequential states cleanly and avoid treating holdover `QUARANTINED`/`RECOVERING` steps as observed normal data in `fused_means`/`gated_reconstructed_means` (while keeping `run()` untouched!).
   - Update `dashboard/state.py::run_analysis_into_state()` + `Sensor Intelligence` / `Evidence & Audit` to invoke `run_sequence()` when `len(feature_df) > 1` sequential uploads/episodes are analysed, and pass row `recovery_states` to `build_sensor_explanations()`.
   - Verify both single-cycle uploads (`run()`) and `16`-cycle sequential recovery episode uploads show `QUARANTINED -> RECOVERING -> HEALTHY` across `Overview` / `Sensor Intelligence` / `Evidence & Audit`.
5. **Step 5 (If Time Permits) — Address `DEFECT-C1`, `DEFECT-B2`, `DEFECT-C2`:**
   - Implement `DEFECT-C2` singleton disclosure (`~10` LOC) and `DEFECT-B2` `Overview` multi-cycle UX alignment (`~25` LOC).
   - Prototype & test `DEFECT-C1` donor-cohort plausibility guard strictly against `val_df` before checking `test_df` regression; skip if it introduces instability on `test_df` healthy/degraded cells.
6. **Step 6 — Final Competition Freeze Verification:**
   - Re-run full `pytest` suite (`146+` tests), `ruff check`, `scripts/run_deterministic_3min_demo.py`, headless Streamlit browser QA (`scripts/run_final_competition_browser_verification.mjs`), verify raw UCI hashes unchanged, and update `PROJECT_STATE.md`, `TASK_QUEUE.md`, `DECISIONS.md` accurately.

---

## 6. Verification & Test Plan

| Check Suite | Command (`.venv\Scripts\python.exe`) | Pass / Acceptance Criteria |
| :--- | :--- | :--- |
| **Targeted Unit & Ingestion Tests** | `.\.venv\Scripts\python.exe -m pytest tests\test_universal_ingestion.py tests\test_p20_comprehensive_regressions.py -v` | Raw UCI `.txt` with `"nan"` routes to `uci_txt` (`0` scalar collapses); partial-dropout (`30%`) UCI `.txt`, multi-ch CSV, and `154f` CSV retain all `28` missingness cols and detect target faults without peer FPs. |
| **RA-EGCR, Gating & Recovery Matrix** | `.\.venv\Scripts\python.exe -m pytest tests\test_p22_ra_egcr.py tests\test_p23_audit_regressions.py tests\test_phase3_reliability_matrix.py -v` | `test_df` frozen metrics preserved; `REJECT` holds `gated_reconstructed_means == NaN` and diagnosis never claims unconditional `SUPPORTED` on `REJECT`; `run_sequence` completes recovery episodes accurately. |
| **Dashboard & Product Integration** | `.\.venv\Scripts\python.exe -m pytest tests\test_t021_dashboard_smoke.py tests\test_p34_2_app_state_and_progress.py tests\test_phase4_deterministic_demo.py tests\test_phase4_ui_transformation.py -v` | Multi-cycle episode uploaded via `run_analysis_into_state()` exposes `QUARANTINED`/`RECOVERING` in `exps` + exports; `Overview` reflects multi-cycle status consistently. |
| **Full Regression Suite** | `.\.venv\Scripts\python.exe -m pytest -q` | `100%` pass (`>= 146` existing tests + new remediation tests, `0` skipped, `0` weakened assertions). |
| **Lint & Static Cleanliness** | `.\.venv\Scripts\python.exe -m ruff check src dashboard scripts tests` | Exit code `0`, zero lint errors. |
| **Live Browser E2E Check** | Start headless Streamlit on `8501`, run `node scripts/run_final_competition_browser_verification.mjs` | Zero console/page errors; partial-dropout CSV/UCI upload + `Recovery Studio` walkthrough both succeed end-to-end. |

---

## 7. Risks and Limitations (Honest Technical Disclosure)

1. **`fused_means` Dense Contract Risk (`DEFECT-E1`):** `reports/p34_2/p34_2_model_validation_summary.json:584` explicitly verifies `"nan_in_fused_means": 0`, and some tests/callers expect dense numeric vectors in `fused_means` while relying on `gated_reconstructed_means` (`NaN` on `REJECT`) for strict provenance. Changing `fused_means` itself to contain `NaN` could break downstream dense callers unless verified across every test and script first; flagging & propagating explicit `median_fallback_used` + diagnosis abstention safety minimizes regression risk.
2. **No Native Real-World Sensor-Fault Ground Truth:** UCI Hydraulic Systems (`2,205` cycles) provides equipment condition labels only; all sensor fault detection/reconstruction ground truth is synthetic (`fault_injection.py`), and `1,857/2,205` (`84.22%`) cycles belong to `train`/`val` splits (`348` cycles are strictly out-of-sample `test`).
3. **Conformal Under-Coverage on `5/14` Channels (`FROZEN-D1`):** While marginal/TP coverage exceeds nominal `0.90` (`0.9187` micro / `0.9375` TP-only), `VS1` (`0.6667`), `EPS1` (`0.8409`), `TS2` (`0.8571`), `FS2` (`0.8689`), and `PS2` (`0.8824`) under-cover empirically on `test_df`, partly driven by sparse `(regime, sensor)` calibration cells and singleton modality geometry (`EPS1`, `VS1`). Because tuning against `test_df` is prohibited, this must remain explicitly disclosed in UI and submission notes.
4. **Statistical Recalibration vs Dwell-State Readmission (`DEFERRED-R1`):** `SequentialRecoveryMonitor` validates safe readmission (`QUARANTINED -> RECOVERING -> HEALTHY`) using conformal tolerance & EWMA normalized residuals, rather than re-fitting sensor offsets or re-calibrating conformal quantiles after maintenance.
5. **Clean Git Working Tree Hygiene:** `16` tracked files are modified and several phase/report directories are untracked; before final submission freeze, a careful staging/commit plan is needed (without rewriting history). Also verify external hackathon portal track selection (`SNH-AI-04: SenseFusion`) outside the repo, as no registration receipt is stored locally.

---

## 8. Recommended Final Demonstration Sequence (3–4 Minutes, Live Judge Flow)

After completing Steps 1–4 above:

1. **System Overview (`Overview` view, ~30s):** Show the `5`-modality / `14`-physical-sensor hydraulic architecture (`348` held-out test cycles untouched during fit), noting honest dataset scope and zero virtual-channel leakage (`CE`/`CP`/`SE`/`profile` excluded).
2. **Real Uploaded Partial-Dropout & Missingness Proof (`Sensor Intelligence` / Upload flow, ~60s):** Upload a real partial-dropout dataset (e.g., held-out `30%` dropout UCI `.txt` or multi-channel CSV — newly fixed via `DEFECT-A1` + `DEFECT-A2`), showing `Missingness` fraction accurately populated (`30.0%`), faulty channel quarantined/reconstructed with `90%` conformal band, and `0` healthy-peer false alarms.
3. **Evidence-Gated Safety & Honest Abstention (`Evidence & Audit`, ~45s):** Contrast an **`ACCEPT`** / **`DEGRADED`** cross-modal reconstruction with an **`8`-missing-sensor outage (`REJECT` / `INSUFFICIENT_EVIDENCE`)**, showing `reconstructed_value = null` (`NaN`), explicit `conflicting_evidence` + fallback/abstention provenance, and downloadable JSON/CSV audit ledger.
4. **Sequential Fault-to-Recovery Lifecycle (`Recovery Studio` Step E + uploaded multi-cycle sequence, ~45s):** Run the deterministic `PS1`/`TS2` 10-step trajectory (`HEALTHY -> MISSING/QUARANTINED -> RECOVERING (3 clean cycles + EWMA check) -> HEALTHY`), plus confirm multi-cycle `run_sequence` telemetry reflects cleanly in the main workstation views (`DEFECT-B1`).
5. **Scientific Integrity & Limitations Close (~20s):** Briefly show `Model Validation` (`P=0.9366, R=0.8834, F1=0.9092`, NMAE `0.0229` vs Ridge `0.0807`, `146+` tests passing), openly stating synthetic fault injection and the `5` undercovered conformal channels.

---

READY FOR REMEDIATION
