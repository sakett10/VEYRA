# P07: Final Independent Research Audit Report

**Phase:** `P07` (`EXP-T007`)  
**Date:** 2026-12-01  
**Git `HEAD`:** `a723b28`  
**Overall Verdict:** **`CONDITIONAL PASS`**

---

## 1. Executive Summary & Overall Verdict

The P02–P06 missingness-aware experimental pipeline (`src/veyra/experimental/missingness_features.py`, `scripts/generate_missingness_experimental_dataset.py`, `src/veyra/experimental/augmented_detector.py`, `scripts/run_missingness_experiment.py`) is **reproducible, leakage-free, and grounded in verified artifacts**. All `EXP-001` baseline artifacts remain bit-for-bit untouched, all `35` unit/integration tests pass, `ruff check` and `git diff --check` pass, and all `P05`/`P06` metrics match their recorded CSV/JSON outputs.

However, the audit assigns **`CONDITIONAL PASS`** (0 Critical, 4 Major methodological/interpretation caveats, 6 Minor documentation/engineering observations) rather than an unconditional `PASS` because:
1. Headline gains (`test` `Fault-F1`: `0.6891 -> 0.8846`; `missing_interval` recall: `0.2342 -> 1.0000`; `missing_random` recall: `0.0762 -> 0.9905`) are driven almost entirely (`+181` of `+185` net `test` TPs) by explicit `np.isnan` features on a synthetic benchmark where **only** `missing_*` faults inject `NaN`s (`0` benign-`NaN` healthy controls).
2. Non-missing `drift` recall regressed consistently across `val` (`-4.72` pp), `test` (`-2.73` pp), and `test_interior` (`-2.88` pp), alongside a `val` `frozen` regression (`-1.82` pp), without root-cause mitigation.
3. Statistical power is constrained by `8` test regime groups (effective independent units nearer `3` due to cooler-block clustering), and pooled flattened metrics lack paired group-level tests and `A2`/`A3` split-sensitivity bounds.

---

## 2. Scope, Repository State, & Artifact Integrity

All baseline (`EXP-001`) and experimental (`P02`–`P07`) artifact SHA-256 digests were verified at `HEAD` `a723b28`:

| Artifact | Role | SHA-256 | Status |
| :--- | :--- | :--- | :--- |
| `data/synthetic/synthetic_benchmark_14ch.csv` | Baseline `EXP-001` dataset | `6279a89c86ad425e0d6789ca5a1a41353bcab1305b03eacc75b82fcd9de2f543` | Untouched |
| `experiments/results/detection_metrics.csv` | Baseline `EXP-001` metrics | `fe3f5f077bd8f2ffe3c82f794349950b55513382d13ca062c8fd2b095bae12e5` | Untouched |
| `experiments/results/benchmark_summary.json` | Baseline `EXP-001` summary | `caf97c0201d46689aaec646ce6778c9e22ee60728775386a792728bb2c54bcbb` | Untouched |
| `data/experimental/missingness_aware_benchmark_154f.csv` | P02 `154f` dataset (`4,224 x 185`) | `7436aed91902198deffaa98e09313a2102a42eaf68d1862af79c49d3db59b6df` | Verified |
| `experiments/experimental_missingness/p05_augmented_config.json` | P05/P06 manifest (`5` artifact hashes) | Verified (`5/5` hashes matched in Stage 1) | Verified |

---

## 3. Independent Agent Audit Summaries

| Agent | Scope | Verdict | Findings Summary |
| :--- | :--- | :--- | :--- |
| `data-engineer` | Dataset provenance, split integrity, waveform reconstruction, feature leakage | **PASS** | 0 Critical, 0 Major, 3 Minor (`channel_scales_train.json` hash not in metadata JSON; Windows backslashes in `*_path`; `P02_FORENSIC_DESIGN.md` "float-for-float" vs `4.547e-13` CSV round-trip tolerance). |
| `ml-engineer` | Model architecture, `98f` vs `154f` parity, hyperparameters, seed, reproducibility | **PASS** | 0 Critical, 0 Major, 2 Minor (Windows backslashes in `p05_augmented_config.json`; no `.joblib` checkpoints persisted). |
| `evaluation-agent` | Comparative metrics, threshold discipline, error analysis, statistical power | **CONDITIONAL PASS** | 0 Critical, 4 Major (synthetic `NaN` exposure, `drift`/`frozen` regressions, `8` test regime groups / power limit, `binary_macro_f1` prevalence inflation), 2 Minor (`22/34` `test` FPs cross-sensor spillover & `34/34` on `TS2`/`EPS1`; coarse `0.1`-step `val` sweep). |
| `research-agent` | Research methodology, scientific validity, claims, and limitations | **CONDITIONAL PASS** | 0 Critical, 3 Major (synthetic `NaN` rule exposure, incomplete `drift`/`frozen` regression analysis, missing cluster-level & `A2`/`A3` sensitivity reporting), 1 Minor (missingness-specific vs general industrial framing + `0` benign-`NaN` controls). |
| `qa-auditor` | Read-only static & documentation consistency audit (no shell execution) | **PASS** (Static) | 0 Critical, 0 Major, 2 Minor (`EXP-T006` / `EXECUTION_LOG.md` omitted static-audit qualifier; root vs orchestration `PROJECT_STATE.md` Python environment note divergence). |

---

## 4. Ten Critical Research Checks

1. **Train/Validation/Test Split Leakage:** **PASS.** Identical group-aware `train`/`val`/`test` assignments (`2,040`/`780`/`1,404` rows) are preserved from `EXP-001`; no original cycle or regime group spans splits.
2. **Preprocessing & Normalization Leakage:** **PASS.** `channel_scales_train.json` and `SimpleImputer(strategy="median", add_indicator=True)` are fit on `train` only.
3. **Target / Metadata / Virtual-Sensor Leakage:** **PASS.** `AugmentedMissingnessDetector` uses an explicit `154`-feature whitelist excluding `CE`, `CP`, `SE`, `fault_mask_*`, labels, and identifiers.
4. **Baseline Reproduction Fidelity:** **PASS.** P04 reproduced `MLSensorFaultDetector` (`Baseline_98f`) within `max_abs_diff = 1.110e-16` of `EXP-001`.
5. **Model Family & Hyperparameter Parity:** **PASS.** Both `Baseline_98f` and `Augmented_154f` use `HistGradientBoostingClassifier(max_iter=120, max_depth=6, learning_rate=0.08)` with `seed=20261201` and `threshold=0.5`.
6. **Threshold Selection Discipline:** **PASS.** Default `0.5` is evaluated consistently; `p06_val_threshold_sweep.csv` (`0.3`–`0.7`) was run on `val` only without tuning on `test`.
7. **Observed vs. Synthetic Provenance:** **PASS.** Synthetic faults are explicitly distinguished from UCI physical measurements; raw `data/raw/` is untouched.
8. **Statistical Independence & Cluster Power:** **CAVEAT (Major).** `test` has `8` regime groups (effective independent units nearer `3` across cooler blocks); pooled `(N * 14)` metrics lack cluster-level paired differences and `A2`/`A3` sensitivity bounds.
9. **Negative & Regression Transparency:** **CAVEAT (Major).** `test` and `val` `drift` regressions were disclosed, but `test_interior` `drift` (`-2.88` pp) and `val` `frozen` (`-1.82` pp) regressions were omitted from `P05_P06_AUGMENTED_DETECTOR_EVALUATION.md`.
10. **External Validity & Claim Calibration:** **CAVEAT (Major).** `0` benign-`NaN` healthy cycles exist in the benchmark, so `missing_fraction > 0` acts as a synthetic `NaN` rule indicator rather than a validated general industrial fault detector.

---

## 5. Multi-Seed Sensitivity Analysis (Stage 4)

Executed in Stage 4 across `4` predeclared seeds (`20261201`, `20261202`, `20261203`, `20261204`) on `data/experimental/missingness_aware_benchmark_154f.csv` (`threshold=0.5`), saved to `experiments/experimental_missingness/p07_multiseed_sensitivity.csv`:

| Model | Seeds | `test_precision` | `test_recall` | `test_fault_f1` (mean ± std) | `test_binary_macro_f1` | `test_missing_recall` | `test_drift_recall` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Baseline_98f` | `20261201`–`20261204` | `0.920513` | `0.550613` | `0.6891 ± 0.0000` (`0.689060`) | `0.837213` | `0.157407` | `0.881818` |
| `Augmented_154f` | `20261201`–`20261204` | `0.941176` | `0.834356` | `0.8846 ± 0.0000` (`0.884553`) | `0.939042` | `0.995370` | `0.854545` |

**Interpretation:** `HistGradientBoostingClassifier` with default `max_bins=255` and `subsample=1.0` on `2,040` training rows is deterministic across `random_state`, yielding `0.0000` seed variance. Zero seed variance confirms exact algorithmic determinism on this split, **not** statistical stability across regime groups (where `test` has only `8` regime groups).

---

## 6. Per-Fault, Per-Sensor, & Error Analysis Findings

- **Missingness Gains (`p06_per_fault_comparison.csv`):** `test` `missing_interval` recall rose `0.2342 -> 1.0000` (`+76.58` pp) and `missing_random` recall rose `0.0762 -> 0.9905` (`+91.43` pp), accounting for `+181` of `+185` net `test` TP gains.
- **Non-Missing Regressions (`p06_per_fault_comparison.csv`):**
  - `drift` recall regressed on `val` (`0.9528 -> 0.9057`, `-4.72` pp), `test` (`0.8818 -> 0.8545`, `-2.73` pp), and `test_interior` (`0.8750 -> 0.8462`, `-2.88` pp).
  - `frozen` recall remained below `0.50` (`val`: `0.4909 -> 0.4727`, `-1.82` pp; `test`: `0.4766 -> 0.4860`, `+0.93` pp).
- **Error Structure (`p06_error_analysis.json`, `p06_per_sensor_comparison.csv`):** `22/34` `test` false positives in `Augmented_154f` occur on healthy sensors inside faulted cycles (cross-sensor spillover), and all `34/34` `test` FPs occur on `TS2` (`23`) and `EPS1` (`11`).

---

## 7. Consolidated Findings Classification

- **Critical (`0`):** None.
- **Major (`4`):**
  1. **Synthetic `NaN` Rule Exposure (`evaluation-agent`, `research-agent`):** Missingness features detect synthetic `NaN` injection in a zero-benign-`NaN` benchmark; false-alarm behavior under benign telemetry dropouts is untested.
  2. **Unmitigated `drift` & `frozen` Regressions (`evaluation-agent`, `research-agent`):** Consistent `drift` drops (`-4.72` pp `val`, `-2.73` pp `test`, `-2.88` pp `test_interior`) and `val` `frozen` drop (`-1.82` pp), likely from `56`-feature dilution on non-missing rows.
  3. **Limited Cluster Power & Missing Group-Level Tests (`evaluation-agent`, `research-agent`):** Only `8` `test` regime groups (~`3` effective cooler-block clusters); pooled metrics lack paired group-level comparisons and `A2`/`A3` sensitivity bounds.
  4. **Prevalence-Inflated `binary_macro_f1` (`evaluation-agent`):** `94.4%` negative-class prevalence compresses non-missingness differences in `binary_macro_f1`.
- **Minor (`6`):**
  1. `channel_scales_train.json` hash omitted from `missingness_aware_metadata.json`.
  2. Windows backslashes in `*_path` metadata/config fields.
  3. `P02_FORENSIC_DESIGN.md` "float-for-float" phrasing vs `4.547e-13` CSV round-trip tolerance.
  4. No `.joblib` model checkpoints persisted for P05.
  5. `22/34` `test` FPs from cross-sensor spillover (`TS2`: `23`, `EPS1`: `11`) and coarse `0.1`-step `val` sweep.
  6. `EXP-T006`/`EXECUTION_LOG.md` omitted static-audit qualifier; root vs orchestration `PROJECT_STATE.md` Python environment divergence.

---

## 8. Runtime Verification vs. Static QA Distinction

To prevent any conflation of static review with runtime execution:
- **Static Read-Only QA (`qa-auditor`, no shell tool):** Verified documentation consistency, config/CSV/JSON numerical parity, feature whitelists, and leakage controls across P02–P07 artifacts.
- **Orchestrator Runtime Verification (executed on Windows `C:\Python314\python.exe`, Python `3.14.7`, `pytest 9.1.1`):**
  - `python -m pytest -q`: **`35 passed in 31.42s`** (exit `0`).
  - `python -m ruff check src tests dashboard scripts/build_data_foundation.py scripts/generate_synthetic_datasets.py scripts/run_veyra_benchmark.py scripts/generate_missingness_experimental_dataset.py scripts/run_missingness_experiment.py`: **`All checks passed!`** (exit `0`).
  - `git diff --check`: **exit `0`** (no whitespace/conflict markers).
  - Multi-seed sensitivity (`20261201`–`20261204`) and SHA-256 verification: **exit `0`**, all baseline (`EXP-001`) and `P05`/`P06` hashes verified.

---

## 9. Justified Scientific Claims

1. Adding the `4` per-channel (`56` total) waveform missingness features to the `98`-feature `HistGradientBoostingClassifier` pipeline raises `test` `missing_interval` recall from `0.2342` to `1.0000` and `missing_random` recall from `0.0762` to `0.9905` under the synthetic UCI Hydraulic fault-injection protocol.
2. The `P02`–`P06` experimental pipeline is leakage-free with respect to cycle/regime splits, `train`-only scaling/imputation, `CE`/`CP`/`SE` exclusion, and `val`-only threshold checking.
3. The baseline `EXP-001` (`98f`) metrics are exactly reproducible (`max_abs_diff = 1.110e-16`) and remain bit-for-bit preserved.

---

## 10. Prohibited / Overstated Claims

1. **Do NOT claim** general industrial sensor-fault detection improvement or real-world dropout resilience (benign `NaN` dropouts are absent from the benchmark).
2. **Do NOT claim** improved detection of non-missing faults (`non_missing_faults_recall` is flat: `0.7358 -> 0.7312` `val`, `0.7454 -> 0.7546` `test`; `drift` regressed across all three splits).
3. **Do NOT claim** statistical significance on small non-missingness deltas without paired group-level tests across the `8` test regime groups and `A2`/`A3` sensitivity bounds.
4. **Do NOT claim** zero seed variance (`std = 0.0000`) implies generalization stability across operating regimes.

---

## 11. Limitations & Threats to Validity

- Synthetic `NaN` injection is the sole source of `NaN`s in the dataset (`0` benign-`NaN` controls).
- Cross-channel missingness exposure (`56` features passed to every sensor's classifier) and `22/34` cross-sensor FP spillover on `TS2`/`EPS1`.
- Small effective sample size of independent regime clusters (`8` test groups, ~`3` cooler-block clusters).
- Unmitigated `drift` regression (`-2.73` pp `test`, `-4.72` pp `val`, `-2.88` pp `test_interior`).

---

## 12. Recommendations & Next Steps

1. **Decouple Missingness Gating from Non-Missing Classification (Future P08 if authorized):** Route `missing_fraction > 0` to an explicit provenance-tagged missingness gate while routing `missing_fraction == 0` samples to the unmodified `98f` baseline to eliminate `56`-feature dilution on `drift` and `frozen`.
2. **Add Benign-`NaN` Stress Controls & Group-Level Inference:** Evaluate false-alarm behavior under benign telemetry packet drops and report paired group-level differences + `A2`/`A3` split sensitivity.
3. **Close Minor Documentation Items:** Note `qa-auditor` static-only scope in `EXP-T006`/`EXECUTION_LOG.md` and reconcile Windows vs WSL2 environment notes if desired.

*End of P07 Final Research Audit. No further phase started automatically.*
