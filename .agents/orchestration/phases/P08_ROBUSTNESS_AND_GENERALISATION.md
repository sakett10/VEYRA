# P08: Robustness and Generalisation Report

**Phase:** `P08` (`EXP-T008`)  
**Date:** 2026-12-01  
**Git `HEAD`:** `a723b28`  
**Overall Independent QA Verdict:** **`CONDITIONAL PASS`** *(all 5 static/methodology audits complete + orchestrator runtime verification `37 passed`, `ruff` clean, `git diff --check` clean, all 6 preserved hashes verified)*

---

## 1. Experimental Design

To test whether VEYRA's `154`-feature missingness-aware improvement survives realistic **benign missingness** (telemetry packet drops, transient dropouts) without inflating false positives, we evaluated three detectors (`Baseline_98f`, `Augmented_154f`, `Hybrid`) with identical model family (`HistGradientBoostingClassifier(max_iter=120, max_depth=6, learning_rate=0.08)`), imputer (`SimpleImputer(strategy="median", add_indicator=True)`), `seed=20261201`, and `threshold=0.5`:

- **`HybridMissingnessDetector`** (`src/veyra/experimental/hybrid_detector.py`):
  - **Input-only routing rule** (`sum(56 missingness features) > 0.0`, never using ground-truth labels or `has_benign_missingness`):
    - Zero missingness -> `Baseline_98f` (`MLSensorFaultDetector`, `98` statistical features).
    - Any missingness -> `Augmented_154f` (`AugmentedMissingnessDetector`, `154` features).
- **Two Evaluation Regimes** on `data/experimental/benign_missingness_benchmark_154f.csv` `test` split (`1,134` rows across `8` independent regime groups):
  1. **Regime A (`regime_a_unseen_benign`):** Train on original `P02` `train` split (`~has_benign_missingness`, zero benign missingness seen in training) -> test on `P08` `test`. Directly tests whether `154f` and `Hybrid` routing create false positives on unseen benign missingness.
  2. **Regime B (`regime_b_benign_aware`):** Train on `P08` `train` split (includes controlled benign missingness with `fault_mask_* = 0`) -> test on `P08` `test`. Tests in-distribution separability between benign dropouts (`1`–`3` samples, `3%`–`12%`) and synthetic missingness faults (`10%`, `30%`, `50%`–`60%`).

---

## 2. Dataset Provenance (`data/experimental/benign_missingness_benchmark_154f.csv`)

- **Dimensions & Hash:** `5,955` rows × `189` columns (`sha256: 08ddf8ee3fb77a3ed5e8a6dd3f2b9d3bb53526772b067f2c2cc968b0e42dc4a8`), generated deterministically by `scripts/generate_benign_missingness_dataset.py` (`BASE_BENIGN_SEED = 20261208`, `BASE_FAULT_SEED = 20261201`) and documented in `data/experimental/benign_missingness_metadata.json`.
- **Preserved Base Rows (`4,224`):** All `P02` rows (`clean_control`, `single_sensor_eval`, `multi_sensor_stress`) preserved unchanged.
- **Controlled Benign Missingness Rows Added (`1,731` across `train`/`val`/`test`):**
  1. `benign_missing_samples` (`213`/`54`/`52` = `319`): `1`–`2` healthy channels with `1`–`3` isolated `NaN` samples; `fault_mask_* = 0`, `fault_type = "healthy"`.
  2. `benign_missing_interval` (`355`/`89`/`87` = `531`): `1` healthy channel with contiguous `4%`–`12%` `NaN` block; `fault_mask_* = 0`, `fault_type = "healthy"`.
  3. `benign_missing_random` (`355`/`89`/`87` = `531`): `1` healthy channel with `3%`–`10%` random `NaN`s; `fault_mask_* = 0`, `fault_type = "healthy"`.
  4. `fault_with_benign_missing` (`190`/`80`/`80` = `350`): non-missing faults (`frozen`, `noise`, `drift`, `bias`) with additional `3%`–`8%` random `NaN`s on `1` healthy (`fault_mask == 0`) channel; `fault_mask_*` and `fault_type` unchanged.
- **Preserved Artifacts (Bit-for-Bit Unchanged):**
  - `data/synthetic/synthetic_benchmark_14ch.csv`: `6279a89c86ad425e0d6789ca5a1a41353bcab1305b03eacc75b82fcd9de2f543`
  - `experiments/results/detection_metrics.csv`: `fe3f5f077bd8f2ffe3c82f794349950b55513382d13ca062c8fd2b095bae12e5`
  - `experiments/results/benchmark_summary.json`: `caf97c0201d46689aaec646ce6778c9e22ee60728775386a792728bb2c54bcbb`
  - `data/experimental/missingness_aware_benchmark_154f.csv`: `7436aed91902198deffaa98e09313a2102a42eaf68d1862af79c49d3db59b6df`
  - `experiments/experimental_missingness/p06_overall_comparison.csv`: `4a80c009d96240bb1c34247454d9cd43f831d996040517d28f0cdba2c9d51824`
  - `experiments/experimental_missingness/p07_multiseed_sensitivity.csv`: `b368f24e187e77633e9e3957a6059dcff3defe376f5666a462e6d09032f9baeb`

---

## 3. Model Comparisons (`test` Split, `1,134` Rows)

From `experiments/experimental_missingness/p08_overall_comparison.csv`:

| Regime | Model | Precision | Recall | Fault-F1 | Missing Recall | Non-Missing Recall | Drift Recall | Healthy FAR | Benign-Missing FAR | Fault-Benign-Ch FAR |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Regime A (Unseen) | `Baseline_98f` | `0.8921` | `0.5741` | `0.6986` | `0.1574` | `0.7386` | `0.8731` | `0.0035` | `0.0051` | `0.0125` |
| Regime A (Unseen) | `Augmented_154f` | `0.7125` | `0.8218` | `0.7632` | `0.9954` | `0.7532` | `0.8657` | `0.0167` | `0.0521` | `0.6125` |
| Regime A (Unseen) | `Hybrid` | `0.7112` | `0.8165` | `0.7602` | `0.9954` | `0.7459` | `0.8881` | `0.0167` | `0.0521` | `0.6125` |
| Regime B (Aware) | `Baseline_98f` | `0.9661` | `0.5609` | `0.7098` | `0.0972` | `0.7441` | `0.8507` | `0.0010` | `0.0016` | `0.0000` |
| Regime B (Aware) | `Augmented_154f` | `0.9730` | `0.7549` | `0.8502` | `0.7361` | `0.7623` | `0.8806` | `0.0011` | `0.0035` | `0.0125` |
| Regime B (Aware) | `Hybrid` | `0.9693` | `0.7444` | `0.8421` | `0.7361` | `0.7477` | `0.8582` | `0.0012` | `0.0035` | `0.0125` |

---

## 4. Group-Level Results (`G = 8` Test Regime Groups, `n_boot = 2000`)

From `experiments/experimental_missingness/p08_group_level_summary.csv` (individual sensor-cycles are **not** treated as independent):

| Regime | Comparison | `fault_f1` Mean ± Std [95% Boot CI] | `missing_recall` Mean ± Std [95% Boot CI] | `non_missing_recall` Mean ± Std [95% Boot CI] | `benign_missing_far` Mean ± Std [95% Boot CI] |
| :--- | :--- | :---: | :---: | :---: | :---: |
| Regime A | `Hybrid - Baseline_98f` | `+0.0528 ± 0.0496` `[+0.0200, +0.0840]` | `+0.8570 ± 0.0783` `[+0.8067, +0.9047]` | `+0.0076 ± 0.0129` `[+0.0012, +0.0174]` | `+0.0474 ± 0.0049` `[+0.0443, +0.0506]` |
| Regime A | `Hybrid - Augmented_154f` | `-0.0044 ± 0.0149` `[-0.0136, +0.0058]` | `0.0000 ± 0.0000` `[0.0, 0.0]` | `-0.0075 ± 0.0346` `[-0.0283, +0.0165]` | `0.0000 ± 0.0000` `[0.0, 0.0]` |
| Regime B | `Hybrid - Baseline_98f` | `+0.1325 ± 0.0212` `[+0.1164, +0.1441]` | `+0.6892 ± 0.1806` `[+0.5780, +0.8125]` | `+0.0058 ± 0.0255` `[-0.0088, +0.0230]` | `+0.0018 ± 0.0034` `[-0.0003, +0.0042]` |
| Regime B | `Hybrid - Augmented_154f` | `-0.0087 ± 0.0204` `[-0.0225, +0.0035]` | `0.0000 ± 0.0000` `[0.0, 0.0]` | `-0.0173 ± 0.0440` `[-0.0462, +0.0106]` | `0.0000 ± 0.0000` `[0.0, 0.0]` |

---

## 5. False-Positive Analysis (`p08_false_positive_analysis.json`)

- **Regime A (Zero-shot shortcutting failure):** `Hybrid` routes all `226` benign-healthy test rows (`466` total test rows) to the `154f` branch. On the specific sensor(s) with benign missingness, `benign_missing_sensor_far` jumps from `3.2%` (`8/250`, `Baseline_98f`) to **`63.2%`** (`158/250`, both `Augmented_154f` and `Hybrid`), including `12` FPs across `11/52` rows (`21.2%` row-level FP rate) even on `1`–`3` sample `benign_missing_samples`. On `fault_with_benign_missing`, the benign-missing channel suffers **`61.25%`** FAR vs `1.25%` for `Baseline_98f`.
- **Regime B (Identifiability trade-off):** Including benign missingness in `train` reduces `benign_missing_sensor_far` from `63.2%` to **`4.4%`** (`11/250`: `9` in `benign_missing_interval`, `2` in `benign_missing_random`, `0` in `benign_missing_samples`) and `fault_benign_channel_far` from `61.25%` to **`1.25%`**. However, because `benign_missing_interval` (`4%`–`12%`) and `benign_missing_random` (`3%`–`10%`) overlap with `mild` missing faults (`10%`), `missing_recall` drops from `0.9954` to **`0.7361`**.

---

## 6. Limitations

1. **Regime B is in-distribution, not OOD:** Train and test benign missingness share the same synthetic generator (`1`–`3` samples, `3%`–`12%` dropout); generalisation to unseen dropout rates or multi-sensor correlated packet loss is untested.
2. **Fixed `threshold = 0.5`:** `val` split was not used to calibrate operating thresholds in Regime B, conflating posterior probability shift in the `3%`–`12%` overlap band with intrinsic separability.
3. **No severity-stratified `missing_recall` table:** The `0.9954 -> 0.7361` drop is consistent with `mild` (`10%`) overlap, though not broken down by `mild`/`moderate`/`severe` in the summary CSV.
4. **Small cluster count (`G = 8`):** Nonparametric percentile bootstrap with `8` groups has coarse discrete support.

---

## 7. Independent Review & QA Verdict

- `data-engineer`: **PASS** (0 Critical, 0 Major, 2 Minor)
- `ml-engineer`: **PASS** (0 Critical, 0 Major, 2 Minor)
- `evaluation-agent`: **PASS** (0 Critical, 0 Major, 3 Minor)
- `research-agent`: **CONDITIONAL PASS** (Regime B in-distribution caveat, fixed `threshold=0.5`, and `Hybrid` dominance by `Augmented_154f`)
- `qa-auditor` *(static read-only; no shell tool)*: **CONDITIONAL PASS** (all stop conditions verified statically; conditioned on orchestrator runtime verification)
- **Orchestrator Runtime Verification:** `python -m pytest -q` (`37 passed`), `ruff check` (`All checks passed!`), `git diff --check` (exit `0`), all 6 preserved hashes verified.
- **Overall P08 Verdict:** **`CONDITIONAL PASS`**

---

## 8. Recommendation on Whether the Hybrid Model Merits Further Research

**Do NOT pursue further research on the current `Hybrid` (`sum(missingness) > 0` routing) architecture.** It inherits `100%` of `Augmented_154f`'s benign-missingness false-positive failure in Regime A (`63.2%` benign-missing-sensor FAR) and underperforms `Augmented_154f` on `fault_f1` (`-0.0087`) and `non_missing_recall` (`-0.0173`) in Regime B.

Instead, future work (if authorized) should focus on the **identifiability gap** itself:
1. Incorporating cross-sensor physical consistency (e.g., reconstruction residuals) or telemetry packet-loss provenance to separate benign dropouts from sensor faults in the `3%`–`12%` overlap band.
2. Evaluating `val`-calibrated thresholds and severity-stratified PR-AUC rather than hardcoded `0.5`.
