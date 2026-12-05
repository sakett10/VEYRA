# VEYRA — Phase 1 (`DEFECT-A2`) Remediation Report

**Task:** Reconcile `98f` / `154f` / `182f` feature schemas and repair sample-level missingness propagation end-to-end across product ingestion and inference (plus Pandas 3.1.2 timestamp resolution fix).  
**Status Verdict:** **PASS (`51/51` Phase 1 targeted tests pass; exact `154f` benchmark parity reproduced through `ingest_uploaded_files()`)**

---

## 1. Exact Feature-Schema Reconciliation (`98` vs `154` vs `182`)

Inspection of `missingness_features.py`, `augmented_detector.py`, `consistency_features.py`, `consistency_detector.py`, `uci_adapter.py`, `real_data.py`, and `registry.py` resolved all prior numeric discrepancies:

| Representation | Exact Column Groups | Dimension | Producer | Consumer |
| :--- | :--- |---:| :--- | :--- |
| **Summary Statistics (`EXPECTED_98_FEATURE_COLS`)** | `14` physical channels × `7` `CYCLE_FEATURE_SUFFIXES` (`mean`, `std`, `min`, `max`, `diff1_std`, `half_delta`, `iqr`) | `98` | `compute_cycle_features_for_channel`, `summarize_uci_matrix_to_features`, `_summarize_series_to_cycle_row` | `RegimeEstimator`, `MultiPathwayReconstructor`, `RegimeAwareConformalEstimator`, `ReliabilityConditionDiagnoser` (`98+14=112`), detector prefix |
| **Sample-Level Missingness (`EXPECTED_56_MISSINGNESS_COLS`)** | `14` physical channels × `4` `MISSINGNESS_FEATURE_NAMES` (`missing_fraction`, `longest_missing_run_fraction`, `first_half_missing_fraction`, `second_half_missing_fraction`) | `56` | `extract_missingness_features`, now emitted by `uci_adapter.py`, `real_data.py`, and `registry.py` | Missingness block of `AugmentedMissingnessDetector` (`154f`) and `ConsistencyAwareDetector` (`182f`); `Sensor Intelligence` UI |
| **Augmented Ingestion Schema (`EXPECTED_154_FEATURE_COLS`)** | `EXPECTED_98_FEATURE_COLS` + `EXPECTED_56_MISSINGNESS_COLS` (`get_augmented_feature_columns()`) | `154` | **`ingest_uploaded_files()`**, **`validate_and_ingest_csv()`**, `missingness_aware_benchmark_154f.csv` | Input `df` passed directly into `RAEGCRPipeline.run()` & UI views |
| **Cross-Modal Consistency (`CONSISTENCY_SUFFIXES`)** | `14` physical channels × `2` (`consistency_signed_z`, `consistency_abs_z`) | `28` | `CrossSensorConsistencyExtractor.transform()` dynamically inside `RAEGCRPipeline.run()` | Final `28` columns of `ConsistencyAwareDetector` |
| **Full Detector (`get_consistency_augmented_feature_columns`)** | `98` stats + `56` missingness + `28` consistency | `182` | `RAEGCRPipeline._prepare_detector_df()` | `ConsistencyAwareDetector` (`SimpleImputer` + `HistGradientBoostingClassifier`) |

**Root Cause Resolved:** Prior audit prose mistakenly referred to "`28` missingness features" when summarizing `MISSINGNESS_FEATURE_NAMES`, whereas code defines `4` features per channel (`14 × 4 = 56`). Meanwhile, product ingestion (`uci_adapter.py`, `real_data.py`, `registry.py`) omitted all `56` missingness columns completely (leaving `98f`), forcing `RAEGCRPipeline._prepare_detector_df()` (`pipeline.py:124-130`) into binary `np.isnan(<ch>_mean)` proxy imputation and zeroing out partial (`0 < miss < 1`) missingness.

---

## 2. Smallest Safe Architectural Fixes Implemented

1. **Canonical `154`-Column Product Schema (`src/veyra/product/ingestion/sensor_mapping.py`, `__init__.py`):**
   - Added `EXPECTED_56_MISSINGNESS_COLS`, `EXPECTED_154_FEATURE_COLS`, and `is_preprocessed_154_feature_df()` while preserving `EXPECTED_98_FEATURE_COLS` as columns `0..97`.
2. **UCI Waveform Adapter (`src/veyra/product/ingestion/uci_adapter.py`):**
   - Extended `summarize_uci_matrix_to_features(channel, matrix, *, include_missingness=False)` to extract all `4` `MISSINGNESS_FEATURE_NAMES` (O(1) zero fast-path on finite arrays; masks `+/-Inf` to `NaN` consistently with stats) when `include_missingness=True` inside `UciHydraulicAdapter.parse()`, while keeping default `include_missingness=False` compatible with `test_p35_algorithmic_optimizations.py`.
3. **Tabular & CSV Ingestion (`src/veyra/product/real_data.py`, `src/veyra/product/ingestion/registry.py`):**
   - `_summarize_series_to_cycle_row()` computes exact `extract_missingness_features()` on unfiltered raw arrays before filtering `finite`, preserving legitimate `0.0` signals (`PS4_mean=0.0`, `PS4_missing_fraction=0.0`), marking absent/all-NaN channels `1.0`, and emitting deterministic `154`-column DataFrames.
   - `ingest_uploaded_files()` and `validate_and_ingest_csv()` preserve uploaded `154f` missingness columns verbatim; for incomplete external `98f`-only CSVs lacking missingness columns, they emit an explicit warning and record `np.nan` for finite channel means (`1.0` for `NaN` means) rather than fabricating `0.0`s (`dashboard/views/sensor_intelligence.py` now displays `"Unknown (summary)"` on `NaN` missingness).
   - Eliminated single-column `DataFrame` insertion loop in `registry.py` (`PerformanceWarning` resolved via dict construction).
4. **Pandas 3.1.2 Timestamp Unit Fix (`src/veyra/product/real_data.py:159`, `src/veyra/product/ingestion/schema_detection.py:54`):**
   - Replaced unit-dependent `astype("int64") / 1e9` with `.dt.total_seconds()`, fixing the `1000.0 != 1.0 Hz` failure in `test_final_csv_e2e.py`.
5. **Detector Pipeline Non-Fabrication Guard (`src/veyra/ra_egcr/pipeline.py:124-130`):**
   - When `_has_missingness_cols(df)` is `False` on direct in-memory `98f` calls, fills `np.where(is_nan_mask, 1.0, np.nan)` so `SimpleImputer` applies train medians internally without stuffing synthetic `0.0`s.

---

## 3. Files Modified & Created

- **Source:** `src/veyra/product/ingestion/sensor_mapping.py`, `src/veyra/product/ingestion/__init__.py`, `src/veyra/product/ingestion/uci_adapter.py`, `src/veyra/product/ingestion/schema_detection.py`, `src/veyra/product/ingestion/registry.py`, `src/veyra/product/real_data.py`, `src/veyra/ra_egcr/pipeline.py`, `dashboard/views/sensor_intelligence.py`
- **Tests Updated (`(N, 98)` -> `(N, 154)` canonical ingestion schema):** `tests/test_universal_ingestion.py`, `tests/test_p29_product.py`, `tests/test_p32_recovery_and_evidence.py`, `tests/test_p33_e2e_and_adversarial.py`, `tests/test_final_csv_e2e.py`, `tests/test_defect_a1_uci_nan_routing.py` (`(2, 7)` payload -> `(2, 11)`)
- **Tests Created:** `tests/test_defect_a2_missingness_propagation.py` (`7` comprehensive regression tests)

---

## 4. Test & Lint Verification

- **Targeted Ingestion & E2E Suite (`51` tests):** `51 passed` in `199s` across `test_defect_a1_uci_nan_routing.py`, `test_defect_a2_missingness_propagation.py`, `test_universal_ingestion.py`, `test_final_csv_e2e.py` (fixed `1.0 Hz`!), `test_p29_product.py`, `test_p32_recovery_and_evidence.py`, `test_p33_e2e_and_adversarial.py`, `test_p35_algorithmic_optimizations.py`.
- **`ruff check`:** Clean on `test_defect_a2_missingness_propagation.py` and all newly modified lines (only pre-existing `E501` line-length items in legacy files).

---

## 5. Before / After Benchmark Reproduction (Held-Out Data Through `ingest_uploaded_files()`)

| Benchmark Subset | Metric Stage | Shape | TP | FP | TN | FN | Precision | Recall | F1 | FAR |
| :--- | :--- | :---: |---:|---:|---:|---:|---:|---:|---:|---:|
| **`CYC384_interval`** (`30%` dropout, `14` rows) | **BEFORE A2** (`98f` after A1) | `(14, 98)` | `1` | `0` | `182` | `13` | `1.0000` | `0.0714` | `0.1333` | `0.00000` |
| **`CYC384_interval`** | **AFTER A2** (`154f`) | `(14, 154)` | **`14`** | `0` | `182` | **`0`** | **`1.0000`** | **`1.0000`** | **`1.0000`** | `0.00000` |
| **`CYC384_random`** (`30%` dropout, `14` rows) | **BEFORE A2** (`98f` after A1) | `(14, 98)` | `0` | `0` | `182` | `14` | `0.0000` | `0.0000` | `0.0000` | `0.00000` |
| **`CYC384_random`** | **AFTER A2** (`154f`) | `(14, 154)` | **`14`** | `0` | `182` | **`0`** | **`1.0000`** | **`1.0000`** | **`1.0000`** | `0.00000` |
| **`test_df` `missing_interval`** (`80` rows, all) | **BEFORE A2** (`98f` after A1) | `(80, 98)` | `13` | `3` | `1006` | `98` | `0.8125` | `0.1171` | `0.2047` | `0.00297` |
| **`test_df` `missing_interval`** (overall) | **AFTER A2** (`154f`) | `(80, 154)` | **`111`** | `3` | `1006` | **`0`** | **`0.9737`** | **`1.0000`** | **`0.9867`** | `0.00297` |
| `missing_interval` (`single_ch`, `60` rows) | **AFTER A2** (`154f`) | `(60, 154)` | `60` | `3` | `777` | `0` | `0.9524` | `1.0000` | `0.9756` | `0.00385` |
| `missing_interval` (`multi_ch`, `20` rows) | **AFTER A2** (`154f`) | `(20, 154)` | `51` | `0` | `229` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.00000` |
| **`test_df` `missing_random`** (`80` rows, all) | **BEFORE A2** (`98f` after A1) | `(80, 98)` | `0` | `0` | `1015` | `105` | `0.0000` | `0.0000` | `0.0000` | `0.00000` |
| **`test_df` `missing_random`** (overall) | **AFTER A2** (`154f`) | `(80, 154)` | **`104`** | `0` | `1015` | **`1`** | **`1.0000`** | **`0.9905`** | **`0.9952`** | `0.00000` |
| `missing_random` (`single_ch`, `60` rows) | **AFTER A2** (`154f`) | `(60, 154)` | `60` | `0` | `780` | `0` | `1.0000` | `1.0000` | `1.0000` | `0.00000` |
| `missing_random` (`multi_ch`, `20` rows) | **AFTER A2** (`154f`) | `(20, 154)` | `44` | `0` | `235` | `1` | `1.0000` | `0.9778` | `0.9888` | `0.00000` |

*Exact parity between live `ingest_uploaded_files()` and the historical `154f` benchmark is confirmed (`111/111` interval, `104/105` random, zero `FN` increase, zero model retraining). Note on downsampled multi-channel CSVs: if a user downsamples native `100 Hz` channels to `1 Hz` before upload (`60` samples/cycle), intra-cycle `diff1_std` shrinks relative to native `100 Hz` training distributions (`FAR = 0.25` observed in a `60`-row block-mean CSV probe on `PS5/PS6/FS2`), so CSV uploads should preserve native sampling rates or precomputed `154f` features.*
