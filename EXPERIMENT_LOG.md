# VEYRA Experiment Log

Record every meaningful experiment, including unsuccessful experiments.

## Experiment Record Template

### Experiment ID
- Date:
- Owner:
- Objective:
- Hypothesis:
- Dataset version:
- Dataset split:
- Synthetic failure configuration:
- Features:
- Model and parameters:
- Random seed:
- Baseline:
- Metrics:
- Results:
- Limitations:
- Reproducibility command:
- Decision:

## Experiments

### EXP-001 (T017–T020 Full Benchmark & Ablations)
- Date: 2026-12-01
- Owner: evaluation-agent / orchestrator
- Objective: Evaluate sensor fault detection, cross-sensor reconstruction, conformal uncertainty/abstention, reliability-aware fusion, recovery, and ablations on held-out regime-group splits.
- Hypothesis: ML detection + neighbor-masked cross-sensor reconstruction + conformal abstention + quarantine recovery will outperform statistical/median/naive baselines without test leakage.
- Dataset version: UCI Hydraulic Systems ID 447 (`14` physical channels, `D012`).
- Dataset split: Primary regime-group split (`D013`, `data/splits/uci_hydraulic_split_manifest.csv`).
- Synthetic failure configuration: `data/synthetic/synthetic_benchmark_14ch.csv` (`4,224` rows) and `data/synthetic/recovery_episodes.csv` (`128` rows), seed `20261201`.
- Features: `98` cycle-level features (`14` channels × `7` statistics).
- Model and parameters: `MLSensorFaultDetector` (HGB), `CrossSensorHGBReconstructor` (`mask_prob=0.15`), `ConformalUncertaintyEstimator` (`alpha=0.10`, calibrated on `val`), `EquipmentConditionDiagnoser` (`RF`), `SensorRecoveryMonitor` (`required_clean_cycles=3`).
- Random seed: `20261201`
- Baseline: `StatisticalFaultDetector` (`z=3.5`), `MedianImputerReconstructor`, `CrossSensorRidge`, `naive_unmitigated_corrupted`.
- Metrics: Macro-F1, Fault-F1, MAE, RMSE, conformal coverage/width, selective MAE, recovery delay, false re-admission rate, CPU latency.
- Results: Test `ML_HGB` Macro-F1 `0.837` (vs `0.695`), `CrossSensorHGB` MAE `0.630` (vs `8.291` median, `1.026` Ridge), conformal coverage `91.6%` (target `90%`), recovery false re-admission `0.0%` (`2.5` cycle delay), neighbor-masking ablation `0.651` vs `1.041` MAE, latency `0.177 ms/cycle`. See `reports/benchmark_report.md` and `experiments/results/`.
- Limitations: Cycle-level summary features under-resolve `missing_random` detection (`7.6%` recall) and `valve`/`accumulator` intra-cycle dynamics; `8` test groups limit statistical power.
- Reproducibility command: `python scripts/run_veyra_benchmark.py`
- Decision: Accepted as P0/P1 prototype baseline.

### EXP-002 (P34.2-A Separated Detection & Reconstruction Benchmark on Held-Out `test_df`)
- Date: 2026-12-04
- Owner: evaluation-agent / P34.2 remediation
- Objective: Eliminate the `76`-FN contamination identified in P34.1 (`0.0603` vs `0.0679` Ridge) by separating detection evaluation from reconstruction evaluation on shared masks using paired cluster bootstrap resampling.
- Hypothesis: Evaluating `RA-EGCR` and baselines (`CrossSensorRidge`, `MedianImputer`) strictly on identical target masks (**Detected TP** `y_true=1 & y_pred=1` and **Oracle-Masked** `y_true=1`) with independent `parent_cycle_index` cluster bootstrap 95% CIs will reflect true reconstruction performance without false-negative contamination.
- Dataset version: UCI Hydraulic Systems ID `447` (`14` physical channels, `D012`, raw SHA-256 `24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2`).
- Dataset split: Primary leakage-safe regime-group split (`D013`; `0` group overlap, `0` parent-cycle overlap; train-only scale audit `max_diff = 1.11e-16`).
- Synthetic failure configuration: Held-out `test_df` (`n = 828` rows, `348` unique parent cycles, `652` injected synthetic faults, `10,940` uncorrupted channel observations).
- Features: `182` consistency-detector features + `98` physical cycle features (`14 × 7`).
- Model and parameters: `RAEGCRPipeline` (`ConsistencyAwareDetector` + `OperatingRegimeEstimator` + `MultiPathwayReconstructor` + `RegimeAwareConformalEstimator` `alpha = 0.10` + `EvidenceGate` + `DynamicReliabilityEstimator` + `ReliabilityConditionDiagnoser`).
- Random seed: `20261201`
- Baseline: `CrossSensorRidge`, `MedianImputer`, plus reproduced contaminated P34 baseline (`0.0603` vs `0.0679`).
- Metrics: Precision, Recall, F1, Non-Faulty FAR, normalized MAE on Detected TP (`n=576`, `C=238` parent cycles), Oracle-Masked (`n=652`, `C=251`), Selective Gated TP (`n=556`, `20` rejected), Symmetric End-to-End (`n=652`), split-conformal coverage, target-exclusion leakage check.
- Results:
  - Detection: Precision `0.9366` (`576/615`), Recall `0.8834` (`576/652`), F1 `0.9092`, Non-Faulty FAR `0.00356` (`39/10,940`).
  - Detected TP (`n=576`, `0` FN): `RA-EGCR = 0.0246` vs `CrossSensorRidge = 0.0820` (`diff = -0.0574`, parent-cycle 95% CI `[-0.0718, -0.0434]`, `group_id` 95% CI `[-0.0859, -0.0292]`) vs `MedianImputer = 0.6238`.
  - Oracle-Masked (`n=652`): `RA-EGCR = 0.0287` vs `CrossSensorRidge = 0.0824` (`diff = -0.0537`, parent-cycle 95% CI `[-0.0683, -0.0408]`) vs `MedianImputer = 0.6400`.
  - Selective Gated TP (`n=556`): `0.0229`; Symmetric End-to-End (`n=652`): `RA-EGCR = 0.0585` vs `Ridge = 0.1092`; Target-exclusion perturbation `max_diff = 0.0`.
  - Conformal coverage (`90%` nominal): Macro `0.9158`, Micro pooled `0.9187` (`565/615`), TP-only `0.9375` (`540/576`).
- Limitations: Synthetic sensor faults only (`D004`); `5/14` channels undercovered on `test_df` (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`) driven by small per-regime validation cells (`38/42` with `n_g < 20`) and cross-group shift on `VS1`.
- Reproducibility command: `C:\Python314\python.exe scripts/run_p34_2a_metric_audit.py`
- Decision: Accepted as authoritative P34.2 benchmark (`reports/p34_2/metric_audit.json`, `reports/p34_2/metric_comparison.md`); historical `reports/p34/` preserved unchanged.

### EXP-003 (P35 Algorithmic Vectorization Benchmark — `PROB-003` & `PROB-004`)
- Date: 2026-12-04
- Owner: Performance / DSA Engineering
- Objective: Eliminate scalar pandas `.loc` provenance bottleneck in `RAEGCRPipeline.run()` / `run_sequence()` (`PROB-003`) and dual-pass `np.nanpercentile` sorting in `summarize_uci_matrix_to_features()` (`PROB-004`) with bit-exact output equivalence.
- Hypothesis: Pre-extracting contiguous 2D NumPy arrays with monotonic per-channel `faulty_cursor` pointers (`O(n·C)`) and adding a C-level finite fast-path + single-pass `[25, 75]` quantile call will measurably reduce latency without changing any prediction, interval, provenance field, or feature value.
- Dataset version: Full `2,205`-cycle UCI Hydraulic `clean_df` (`30,870` provenance records) and raw `PS1.txt` (`2,205 × 6,000` = `13,230,000` samples).
- Random seed: Deterministic (`3`-trial medians on identical warm CPU session).
- Metrics: Wall-clock median latency (s), peak traced memory (`tracemalloc`), exact feature checksum (`1150102.11405515`), provenance field parity.
- Results:
  - Provenance overhead (`30,870` records): `1.1966 s` → **`0.1792 s`** (**`6.68×` speedup**, `-85.0%` overhead).
  - Full `2,205`-cycle inference with provenance: `1.6444 s` → **`0.9984 s`** (**`1.65×` total speedup**, `0.453 ms/cycle`, peak traced memory `29.39 MB` → `29.99 MB`).
  - `PS1.txt` (`13.23M` samples) feature summarization: `0.8529 s` → **`0.5508 s`** (**`1.55×` speedup**, exact checksum match `1150102.11405515`).
- Limitations: Warm CPU single-host measurements; multi-cycle `run_sequence` on short `16`-step episodes remains dominated by per-channel HGBR tree inference (`~0.3–0.6 s`).
- Reproducibility command: `C:\Python314\python.exe -m pytest -v tests/test_p35_algorithmic_optimizations.py`
- Decision: Accepted; exact parity verified across all `138` tests (`docs/submission/PERFORMANCE_COMPARISON.md`).
