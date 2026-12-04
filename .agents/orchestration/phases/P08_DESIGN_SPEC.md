# P08 Experimental Design Specification: Benign Missingness & Hybrid Detector

## 1. Objective
Test whether VEYRA's `154`-feature missingness-aware improvement survives realistic **benign missingness** (telemetry packet drops, short dropouts) without inflating false positives, and evaluate a **Hybrid Detector** (`98f` branch when `missing_fraction == 0`, `154f` branch when `missing_fraction > 0`) against `Baseline_98f` and `Augmented_154f` at the **regime-group level**.

## 2. Dataset Design (`data/experimental/benign_missingness_benchmark_154f.csv`)
- **Base rows preserved:** All `4,224` rows from `data/experimental/missingness_aware_benchmark_154f.csv` (`clean_control`, non-missing faults `frozen`/`noise`/`drift`/`bias`, and existing missing faults `missing_interval`/`missing_random`) with identical `split` (`train`/`val`/`test`) and `group_id`.
- **New controlled benign-missingness rows** (derived deterministically from `BASE_BENIGN_SEED = 20261208` via `derive_variant_seed`, strictly within each source cycle's `split` and `group_id`):
  1. **`benign_missing_samples`** (healthy cycles, ~`15%` of `clean_control` per split): `1`–`2` sensors receive `1`–`2` isolated `NaN` samples (`~1.7%`–`3.3%` at `60` Hz, or `1`–`3` samples on `100`/`6000` Hz channels, i.e., `1%`–`3%` isolated drops). `fault_mask_<ch> = 0` for all `14` channels; `fault_type = "healthy"`.
  2. **`benign_missing_interval`** (healthy cycles, ~`25%` of `clean_control` per split): `1` sensor receives a contiguous `NaN` block of `4%`–`12%` of cycle samples (overlapping with `mild` `missing_interval` `10%` to stress-test separability). `fault_mask_<ch> = 0` for all `14` channels; `fault_type = "healthy"`.
  3. **`benign_missing_random`** (healthy cycles, ~`25%` of `clean_control` per split): `1` sensor receives random `NaN` samples at `3%`–`10%` probability (overlapping with `mild` `missing_random` `10%`). `fault_mask_<ch> = 0` for all `14` channels; `fault_type = "healthy"`.
  4. **`fault_with_benign_missing`** (non-missing `frozen`/`noise`/`drift`/`bias` variants, ~`25%` per split): inject `benign_missing_random` (`3%`–`8%`) onto `1` **healthy** (`fault_mask == 0`) channel in the already-faulted cycle. `fault_mask_<ch>` stays `1` **only** on the original faulted sensor(s) and `0` on the benign-missing sensor!
- **Provenance columns:** `has_benign_missingness` (`bool`), `benign_missing_type` (`none|samples|interval|random`), `benign_missing_sensors` (JSON list), `benign_missing_fraction` (`float`), while keeping `fault_type`, `fault_mask_<ch>`, `is_fault`, and equipment condition labels (`cooler`, `valve`, `pump`, `accumulator`, `stable`) strictly separate.

## 3. Hybrid Detector & Evaluation Regimes
- **`HybridMissingnessDetector`** (`src/veyra/experimental/hybrid_detector.py`):
  - Input-only routing: `has_miss = (df[miss_cols].sum(axis=1) > 0.0)`.
  - `~has_miss` -> `Baseline_98f` (`MLSensorFaultDetector`, `98` statistical features).
  - `has_miss` -> `Augmented_154f` (`AugmentedMissingnessDetector`, `154` features).
- **Two training regimes evaluated on `benign_missingness_benchmark_154f.csv` `test` split:**
  - **Regime A (Zero-shot / Unseen Benign Missingness):** Train all 3 models on original `P02` `train` split (no benign missingness), evaluate on `P08` `test` split. Tests whether routing/154f creates false positives on unseen benign missingness.
  - **Regime B (Benign-Aware Training):** Train all 3 models on `P08` `train` split (includes benign missingness labeled `fault_mask = 0`), evaluate on `P08` `test` split. Tests whether `Hybrid` preserves non-missing `drift`/`frozen` recall while separating benign vs. faulted missingness.
- **Group-level metrics (Stage 4):** Per-group (`8` test regime groups) `fault_f1`, `missing_recall`, `non_missing_recall`, `healthy_far`, paired differences, group mean/std, and group-level bootstrap 95% CIs (`n_boot=2000`, `seed=20261208`).
