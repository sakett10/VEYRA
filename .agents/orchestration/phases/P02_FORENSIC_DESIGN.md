# P02 Forensic Design: Reproducible Waveform Reconstruction & Missingness Feature Extraction

**Tasks:** `P02.1` (Read-Only Forensic Inspection by `data-engineer`) & `P02.2` (Independent Design Review by `research-agent`, Verdict: `APPROVE WITH CONDITIONS`)  
**Target Artifact:** `data/experimental/missingness_aware_benchmark_154f.csv` (`4,224` rows × `185` columns: `31` metadata/label/mask columns + `98` statistical features + `56` sample-derived missingness features)

---

## 1. Original Variant Selection & Deterministic Seeding
- **Source:** `generate_synthetic_variants` in `src/veyra/synthetic/fault_injection.py` (`BASE_FAULT_SEED = 20261201`).
- **Eligible cycles:** `split == split_name` (and `~purged_from_training` for `train`) across `("train", "val", "test")`.
- **Variant IDs:**
  - `clean_control`: `f"{split_name}_clean_{cyc:04d}"` (`2,124` rows; `seed = 0`, `corrupted_sensors = "[]"`).
  - `single_sensor_eval` (`k = 1`, `1,620` rows) and `multi_sensor_stress` (`k in {2, 3}`, `480` rows): `f"{split_name}_{scenario_name}_{idx:04d}"`.
- **Seed derivation:** `derive_variant_seed(split, scenario_name, parent_cycle_index, variant_id, base_seed=20261201)` (SHA-256 first 8 bytes little-endian).

## 2. Exact Waveform Reproduction & Missingness Extraction
- **Raw waveforms:** Loaded via `load_physical_channels(raw_dir)` (`14` physical channels only; `CE`, `CP`, `SE` excluded per `D012`).
- **Scale parameters:** `data/synthetic/channel_scales_train.json` (computed strictly on non-purged `train` cycles with group-balanced weighting).
- **Exact reconstruction:** For each non-`clean_control` row in `data/synthetic/synthetic_metadata.csv`:
  1. Parse `chosen = json.loads(row["corrupted_sensors"])` preserving exact list order.
  2. Instantiate `v_rng = np.random.default_rng(int(row["seed"]))`.
  3. Call `inject_fault_into_cycle(...)` sequentially for each `ch in chosen`.
  4. Verify returned `meta == json.loads(row["params_json"])[ch]` and recomputed `98` statistical features match `data/synthetic/synthetic_benchmark_14ch.csv` float-for-float (`equal_nan=True`).
  5. Compute `extract_missingness_features(sig)` for each of the `14` physical channels (`0.0` for uncorrupted channels since raw waveforms have `0` NaNs).

## 3. Memory, Storage & Baseline Protection
- **Peak RAM:** `< 1 GB` (`767.34 MB` raw waveforms + `< 15 MB` output DataFrame).
- **Storage:** `~7–9 MB` CSV under `data/experimental/`.
- **Overwrite guard:** Script must fail immediately if `data/experimental/missingness_aware_benchmark_154f.csv` already exists.
- **Design Review Conditions (`research-agent`):**
  1. Downstream models must explicitly whitelist the `154` feature columns (never use metadata/fault labels as features).
  2. Downstream evaluations must report per-fault-type metrics (separating `missing_*` from non-missing faults).
  3. Preserve `chosen` sensor order from `synthetic_metadata.csv`.
