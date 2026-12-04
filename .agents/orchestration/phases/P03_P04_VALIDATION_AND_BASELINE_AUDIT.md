# P03 Validation & P04 Baseline Reproduction Audit

## 1. P03 Experimental Dataset Validation (`EXP-T003` — `PASS`)

- **Programmatic 10-check validation:** `P03_ALL_10_CHECKS_PASS` on `data/experimental/missingness_aware_benchmark_154f.csv` (`4,224` rows × `185` cols; SHA-256 `7436aed91902198deffaa98e09313a2102a42eaf68d1862af79c49d3db59b6df`).
  1. Schema: `31` metadata/label/mask cols + `98` statistical features + `56` missingness features = `154` model features (`CE`/`CP`/`SE` absent).
  2. `variant_id` uniqueness (`4,224/4,224`) and exact alignment with `synthetic_benchmark_14ch.csv` and `synthetic_metadata.csv`.
  3. Zero cross-split leakage (`group_id` and `split` match `uci_hydraulic_split_manifest.csv`; `train` excludes `purged_from_training`).
  4. All `98` statistical features match `synthetic_benchmark_14ch.csv` (`np.isnan` identical; `max_stat_diff = 4.547e-13` due to CSV decimal round-trip).
  5. All `56` missingness features are finite and in `[0.0, 1.0]`.
  6. Clean controls (`2,124` rows) and non-NaN faults (`frozen`, `noise`, `drift`, `bias`) have `0.0` missingness features.
  7. Uncorrupted channels have `0.0` missingness; corrupted `missing_interval`/`missing_random` channels have `missing_fraction > 0.0` and `longest_missing_run_fraction <= missing_fraction`.
  8. Provenance hashes in `missingness_aware_metadata.json` match source files.
- **Independent Specialist Audits:**
  - `data-engineer`: `PASS` (schema, types, virtual-channel exclusion, waveform-only derivation, overwrite guard).
  - `research-agent`: `PASS` (split integrity, zero label leakage, actionable P06 caveat: report per-fault-type metrics separating `missing_*` from non-missing faults because only `missing_*` injects NaNs).
  - `qa-auditor`: `PASS` (static read-only audit; shell limitation disclosed).

---

## 2. P04 Baseline Reproduction & Audit (`EXP-T004` — `PASS`)

- **Exact Reproduction (`98` features, `MLSensorFaultDetector` seed `20261201`, threshold `0.5`, `StatisticalFaultDetector` `z=3.5`):**
  - Reproduced `experiments/results/detection_metrics.csv` across `val`, `test`, and `test_interior` with **`max_abs_diff = 1.110e-16`** (machine precision).
  - `ML_HGB` training time: `2.942 s`; `test` inference time: `0.0294 s`.
  - `ML_HGB` on `test`: `precision = 0.9205`, `recall = 0.5506`, `macro_f1 = 0.8372`, `fault_f1 = 0.6891`, `healthy_false_alarm_rate = 0.00267`, `recall_missing_random = 0.07619`, `recall_missing_interval = 0.23423`.
- **Metric & Methodology Audit (`ml-engineer` & `evaluation-agent`):**
  1. **`overall_macro_f1` definition:** Unweighted 2-class macro-F1 (`0.5 * (F1_healthy + F1_faulty)`) over flattened `(N * 14)` predictions. Healthy class dominance inflates `macro_f1` (`0.8372`) relative to positive-class `fault_f1` (`0.6891`). `per_sensor` metrics are computed by `evaluate_detection_predictions` but omitted from `detection_metrics.csv` and `reports/benchmark_report.md`.
  2. **Diagnosis population mismatch (`diagnosis_separation.csv`):** `oracle_clean_test` is evaluated on `test_healthy` (`348` rows, `348` unique `parent_cycle_index`), whereas `naive_unmitigated_corrupted` and `reliability_aware_fused` are evaluated on `test_corrupted` (`480` rows, `251` unique `parent_cycle_index`). Thus `oracle_clean_test` is not paired on the same cycles.
  3. **Recovery evaluation limitations (`recovery_evaluation.csv`):** Only `4` `test` episodes (`2` genuine, `2` false_intermittent) across `4` sensors (`TS2`, `PS5`, `FS1`, `TS3`) and `2` fault types (`bias`, `noise`), using oracle single-sensor neighbor masking and hardcoded `step_t >= 9`.
