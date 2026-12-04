# VEYRA Algorithm & Data Structures Design Log

**Date:** 2026-12-04  
**Scope:** Formal DSA specification (problem definition, data structures, algorithm selection, Big-O time & auxiliary space complexity, alternatives, and verification) for VEYRA's core algorithmic components and P35 optimizations.

Let:
- `n` = number of cycles (`n = 2,205` for full UCI Hydraulic Systems dataset; `n = 828` for held-out `test_df`)
- `C` = number of physical sensor channels (`C = 14`, fixed domain constant)
- `m` = raw samples per cycle per channel (`m ∈ {6000, 600, 60}` for 100 Hz / 10 Hz / 1 Hz UCI sensors; `N_raw = Σ n · m = 95,917,500`)
- `M` = number of physical modalities (`M = 5`: pressure, power, flow, temperature, vibration)
- `G` = number of discrete operating regimes (`G = 3`: cooler `3%`, `20%`, `100%`)
- `B` = number of cluster bootstrap replicates (`B = 2,000`)

---

## 1. Provenance Record Assembly & Sequential Recovery Loop (`PROB-003` — `src/veyra/ra_egcr/pipeline.py`)

### A. Problem Definition
- **Input:** Fitted `RAEGCRPipeline` inference outputs across `n` cycles and `C` channels (`masks`, `probs`, `rel_scores`, `fused_means`, `gate_df`, `sensor_states`, `reg_info`, `iv_by_ch`) plus input `df` with arbitrary unique index `df.index`.
- **Output:** Ordered `list[dict[str, Any]]` of `n · C` provenance records (for `run()`) and synchronized `(RAEGCRResult, trace_df)` (for `run_sequence()`).
- **Constraints:** Exact backward compatibility of all 18 dict keys, value types, NaN semantics, and ordering (`pos = 0..n-1`, `ch_i = 0..C-1`); must handle arbitrary non-contiguous `df.index` labels.

### B. Data Structure Selection
- **Contiguous 2D `C`-order NumPy arrays (`shape = (n, C)`):** Extracted ONCE via `.loc[:, chs].to_numpy(...)` for `masks_arr` (`int8`), `obs_arr` (`float64`), `obs_ok_arr` (`bool`), `probs_arr`, `rel_arr`, `fused_arr`, `gate_arr`, `state_arr`. Eliminates `~8 · n · C` (`246,960`) pandas `.loc` scalar index lookups.
- **Monotonic Per-Channel Integer Cursor (`faulty_cursor: list[int]` of length `C`):** Replaces 14 per-channel hash maps `{row_idx: k_pos}` (`faulty_pos`). Because `iv_by_ch[ch]` was computed on `masked_inputs.loc[is_faulty]` in ascending row order and provenance iterates `pos = 0..n-1`, the `k`-th `1` in `masks_arr[:, ch_i]` aligns 1-to-1 with `iv_by_ch[ch][*][faulty_cursor[ch_i]]`.
- **Packed Tuple of Interval Arrays (`iv_packed: list[tuple[np.ndarray, ...] | None]`):** Avoids repeated string dictionary hashing per faulty observation.

### C. Algorithm Selection
- Single linear scan `for pos in range(n)` × `for ch_i in range(C)` with vectorized pre-computation of `np.isfinite(obs_arr)` and `O(1)` array indexing + cursor increment.
- In `run_sequence()`, accumulate updated decision states in a mutable `(n, C)` object array and construct the updated `pd.DataFrame` ONCE after the loop.

### D. Complexity Analysis
- **Time Complexity:** `O(n · C)` (exact linear scaling in total sensor-cycle observations; constant factor reduced by **`6.68×`** on `n = 2,205, C = 14`: `1.1966 s → 0.1792 s`).
- **Auxiliary Space Complexity:** `O(n · C)` (`~1.7 MB` for temporary `(n, C)` arrays; total peak traced memory `29.99 MB` including the `30,870` output dicts vs `29.39 MB` before).
- **Worst-Case Behaviour:** All `n · C` cells faulty triggers `n · C` cursor advances and `n · C` uncertainty sub-dicts — still strictly `O(n · C)`.

### E. Alternatives Compared
1. *Original pandas `.loc[row_idx, col]` + 14 `faulty_pos` dicts:* `O(n · C)` asymptotically, but `~5 µs` per scalar `.loc` lookup consumed `72.8%` of full-dataset inference time.
2. *Returning a columnar DataFrame instead of `list[dict]`:* Faster memory footprint, **rejected** because it breaks the public `RAEGCRResult.provenance_records` contract and downstream JSON/audit consumers.
3. *Pre-extracted 2D NumPy arrays + monotonic cursors (**SELECTED**):* Zero API breakage, exact bit-level parity, `6.68×` measured provenance speedup.

### F. Verification
Verified in `tests/test_p35_algorithmic_optimizations.py::test_prob003_provenance_and_sequence_invariants_with_noncontiguous_indices` (custom non-contiguous indices, healthy + single-fault + multi-fault rows, interval cursor exhaustion, and `run_sequence` provenance sync).

---

## 2. Raw UCI Multi-Rate Cycle Feature Summarization (`PROB-004` — `src/veyra/product/ingestion/uci_adapter.py`)

### A. Problem Definition
- **Input:** 2D float64 matrix `arr` of shape `(n, m)` (`2,205 × 6,000` = `13.23M` values for each 100 Hz channel; up to `95.92M` values across 14 channels).
- **Output:** DataFrame of `7` cycle summary statistics (`mean`, `std`, `min`, `max`, `diff1_std`, `half_delta`, `iqr`) matching `veyra.data.ingestion.compute_cycle_features_for_channel` to `< 1e-12` (exact IEEE-754 parity on finite data and NaN-masked data).

### B. Data Structure & Algorithm Selection
- **2D contiguous `np.ndarray` (`float64`):** Avoids row-wise Python lists/Series.
- **Finite Fast Path (`all_finite = bool(np.isfinite(arr).all())`):**
  - When all elements are finite (`100%` of clean UCI raw channels), dispatches directly to C-vectorized `np.mean`, `np.std`, `np.min`, `np.max`, and a **single combined `np.percentile(arr, [25, 75], axis=1)`** call (which uses C-level `np.partition` / introselect along `axis=1` in expected `O(n · m)` time!).
  - When any `NaN` or `±Inf` is present, masks `±Inf → NaN` and executes a **single combined `np.nanpercentile(arr_clean, [25, 75], axis=1)`** pass instead of two separate `nanpercentile` calls (`75` and `25`), halving sorting work.

### C. Complexity Analysis
- **Time Complexity:**
  - Finite fast path: `O(n · m)` expected time (linear-time introselect partitioning for `[25, 75]` quantiles in C) vs prior `2 × O(n · m log m)` Python-loop `nanpercentile`. Measured on `PS1.txt` (`2,205 × 6,000`): **`0.8529 s → 0.5508 s`** (**`1.55×` speedup**, exact checksum match `1150102.11405515`).
  - Non-finite path: `O(n · m log m)` single pass (down from `2 × O(n · m log m)`).
- **Auxiliary Space Complexity:** `O(n · m)` (avoids allocating the `105 MB` `arr_clean` copy on finite matrices; temporary `diffs` array is `O(n · (m - 1))`).

### D. Alternatives Compared
1. *Original dual `np.nanpercentile(arr_clean, 75)` + `np.nanpercentile(arr_clean, 25)`:* Unnecessarily allocates `arr_clean` and invokes two Python-level row loops on finite inputs.
2. *Approximate streaming quantiles (`t-digest` / histograms):* Faster in `O(n · m)`, **rejected** because it introduces approximation drift against `cycle_features_14ch.csv` (breaking P34's `4.55e-13` feature parity invariant).
3. *Exact finite C fast-path + single-pass non-finite `nanpercentile` (**SELECTED**):* Preserves `0.0` numerical drift while giving a clean `1.55×` speedup.

### E. Verification
Verified in `tests/test_p35_algorithmic_optimizations.py::test_prob004_uci_feature_summarizer_exact_parity_and_edge_cases` across `m ∈ {0, 1, 2, 5, 60, 600}`, constant zero-variance cycles (`PS4`), partial NaN, all-NaN rows, `+Inf`/`-Inf`, and 1D vectors.

---

## 3. Core VEYRA Pipeline Algorithms (Audited & Preserved)

| Component | Key Data Structures | Core Algorithm | Time Complexity | Aux Space | Audit Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **Paired Cluster Bootstrap** (`ra_egcr/evaluation.py`) | Dictionary grouping `cluster_id → error_arrays`, `np.ndarray` (`C_clusters`) | Pre-aggregate `(sum_diff, count)` per independent `parent_cycle_index` cluster; vectorize `B = 2,000` multinomial resamples in NumPy (`O(B · K)` instead of row-level slicing!) | `O(N_cells + B · K)` where `K <= 348` | `O(K + B)` | **VERIFIED OPTIMAL** |
| **7-State Evidence Classifier** (`product/explanations.py`) | `StrEnum`, hash-map `detector_thresholds`, `set` memberships | Deterministic priority decision tree (`MISSING_FROM_UPLOAD` → `PRESENT_BUT_INVALID` → `INSUFFICIENT_EVIDENCE` → active/sequential `QUARANTINED`/`DEGRADED`/`SUSPECT` on `[0.50·τ_c, τ_c)` → `HEALTHY`) | `O(1)` per sensor-cycle (`O(C)` per cycle) | `O(1)` | **VERIFIED OPTIMAL** |
| **Modality-Aware Coverage Eligibility** (`product/eligibility.py`) | `set[str]` of valid sensors & modalities (`SENSOR_MODALITY` hash map) | Single-pass set filtering checking `|valid| >= 8` and `|modalities| >= 3` (exhaustively audited across all `2^14 = 16,384` bitmasks) | `O(C)` | `O(C)` | **VERIFIED OPTIMAL** |
| **Split-Conformal Regime Quantiles** (`ra_egcr/conformal.py`) | Dict `(regime_id, ch) → quantile`, sorted `np.ndarray` of residuals | Parent-cycle deduplication via boolean hash mask + `np.sort` order statistic `k = ceil((n+1)(1-α))` with sparse fallback | `O(C · (n_cal log n_cal))` fit; `O(n · G)` predict | `O(n_cal + G · C)` | **VERIFIED** (small `n_g` disclosed in `PROB-006`) |
| **Bounded Session LRU Caches** (`dashboard/state.py`) | `collections.OrderedDict` keyed by SHA-256 `source_signature` (`maxsize = 6`) | `O(1)` hash lookup + `move_to_end` + FIFO-LRU eviction (`popitem(last=False)`) | `O(1)` cache hit/evict | Bounded (`<= 6` entries) | **VERIFIED OPTIMAL** |
| **Sequential Recovery Monitor** (`ra_egcr/recovery.py`) | Per-sensor scalar state tuples `(state, clean_streak, ewma_res, attempts)` | Deterministic finite-state machine with `O(1)` EWMA update & dwell-cycle counter | `O(1)` per `(step, sensor)` | `O(C)` | **VERIFIED OPTIMAL** |
