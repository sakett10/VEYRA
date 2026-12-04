# VEYRA Performance & Baseline Comparison Report

**Date:** 2026-12-04  
**Scope:** Verified predictive benchmarks (synthetic fault detection, separated reconstruction vs baselines, conformal uncertainty) and measured CPU runtime & memory benchmarks before vs after P35 algorithmic optimizations (`PROB-003`, `PROB-004`).

---

## 1. Predictive Performance vs Baselines (Held-Out `test_df`, `n = 828` rows, `348` Parent Cycles)

> **Disclosure:** All labelled sensor-fault metrics below evaluate **software-injected synthetic sensor failures** on held-out UCI Hydraulic Systems cycles (`D004`, `D012`, `D013`). Source: `reports/p34_2/metric_audit.json` & `reports/p34_2/metric_comparison.md`.

### A. Detection Performance (`ConsistencyAwareDetector` + Physical Std Plausibility Guard)

| Metric | Denominator | Result |
| :--- | :--- | :---: |
| **Precision** | `576 TP / 615 predicted faults` | **`0.9366`** |
| **Recall** | `576 TP / 652 true injected faults` (`76 FN`) | **`0.8834`** |
| **Fault F1-Score** | Held-out `test_df` (`828` rows) | **`0.9092`** |
| **Non-Faulty Channel FAR** | `39 FP / 10,940 uncorrupted channel observations` | **`0.00356`** |
| **Observed Unlabelled UCI Alert Rate (Held-Out Test)** | `5 alerts / 4,872 test channel-cycles` (`348` cycles) | **`0.00103`** |
| **Observed Unlabelled UCI Alert Rate (Full 2,205 Cycles)** | `13 alerts / 30,870 channel-cycles` (`84.2%` train/val in-sample; no native labels) | **`0.00042`** |

### B. Reconstruction Normalized MAE (`mean(|y_clean - y_hat| / sigma_train)`) — Separated Populations

| Population & Shared Mask | `n` Cells (`C` Parent Cycles) | **RA-EGCR** | `CrossSensorRidge` | `MedianImputer` | Paired Diff (`RA − Ridge`) & 95% Parent-Cycle Cluster CI |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Detected TP** (`y_true=1 & y_pred=1`, `0` FN) | `576` (`238` cycles) | **`0.0246`** | `0.0820` | `0.6238` | **`-0.0574`**, 95% CI **`[-0.0718, -0.0434]`** (`group_id` CI `[-0.0859, -0.0292]`) |
| **Oracle-Masked** (`y_true=1`, known target masked) | `652` (`251` cycles) | **`0.0287`** | `0.0824` | `0.6400` | **`-0.0537`**, 95% CI **`[-0.0683, -0.0408]`** |
| **Selective Gated TP** (`ACCEPT` + `DEGRADED`, `20` rejected) | `556` | **`0.0229`** | — | — | `-6.9%` lower error via EvidenceGate abstention |
| **Symmetric End-to-End** (`y_true=1`, detector mask applied to both models) | `652` | **`0.0585`** | `0.1092` | — | Fair end-to-end comparison including `76` missed FNs symmetrically |
| *Historical P34 Contaminated (Invalidated Reference)* | *`480` rows* | *`0.0603`* | *`0.0679`* | — | *Contaminated by `76` FNs in RA-EGCR only (`CI [-0.0274, 0.0233]`)* |

### C. Split-Conformal Uncertainty Coverage (`alpha = 0.10`, Nominal `90%`)

- **Macro Sensor Mean (`14` channels):** `0.9158`
- **Micro Pooled (`n = 615` detected faults):** `565 / 615 = 0.9187`
- **TP-Only Pooled (`n = 576`):** `540 / 576 = 0.9375`
- **Disclosed Undercovered Sensors (`< 0.90`):** `VS1 (0.6667, n=36)`, `EPS1 (0.8409, n=44)`, `TS2 (0.8571, n=42)`, `FS2 (0.8689, n=61)`, `PS2 (0.8824, n=34)`.

---

## 2. Runtime & Memory Benchmark Comparison (P35 Algorithmic Optimizations)

Measured under identical warm single-host CPU conditions (`Python 3.14.7`, `3`-trial medians + `tracemalloc` peak traced memory, exact checksum equality verified):

| Workload | Before P35 (Median) | After P35 (Median) | Speedup / Delta | Output Parity |
| :--- | :---: | :---: | :---: | :---: |
| **`2,205`-cycle provenance assembly overhead (`30,870` dicts)** | `1.1966 s` | **`0.1792 s`** | **`6.68×` faster (`-85.0%`)** | **100% Exact** (`30,870` dicts) |
| **Full `2,205`-cycle inference (`include_provenance=True`)** | `1.6444 s` (`0.746 ms/cyc`) | **`0.9984 s` (`0.453 ms/cyc`)** | **`1.65×` faster (`2,209 cyc/s`)** | **100% Exact** |
| **Peak traced memory (`2,205` cycles with provenance)** | `29.39 MB` | `29.99 MB` | `+0.60 MB` (`+2.0%`, negligible) | Same `30,870` records |
| **Raw `PS1.txt` (`2,205 × 6,000` = `13.23M` samples) feature summarization** | `0.8529 s` | **`0.5508 s`** | **`1.55×` faster (`-35.4%`)** | **Exact Checksum** (`1150102.11405515`) |
| **Single-cycle explanation + JSON/CSV export (`reports/p34_2/p34_2_runtime_memory.json`)** | `4.4 ms` | `4.4 ms` | Preserved | Unchanged |
| **Warm system load (`.cache/veyra_dashboard_system.joblib`)** | `1.03 s` | `1.03 s` | Preserved | Unchanged |
| **Process RSS (Windows `K32GetProcessMemoryInfo`)** | `886.31 MB` | `886.31 MB` | Preserved | Unchanged |
