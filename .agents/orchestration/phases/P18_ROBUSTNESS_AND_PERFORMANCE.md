# P18: Robustness, Performance and Generalisation

**Phase:** `P18` (`EXP-T018`)  
**Date:** 2026-12-01  
**Verdict:** **`PASS`** (`scripts/run_p18_profiling_and_robustness.py` executed cleanly)

## 1. Stage-by-Stage Performance Profile (`p18_profiling.csv`)
Profiled `UnifiedVeyraPipeline(cv_splits=4)` on `P08` (`3,672` train rows, `1,134` test rows):

| Stage | Runtime (s) | Latency (ms/cycle) | Peak Memory (MB) |
| :--- | :---: | :---: | :---: |
| `fit_full_pipeline` (`3,672` rows) | `297.25` | `80.95` | `120.65` |
| `infer_consistency_28f` | `0.098` | `0.087` | `14.55` |
| `infer_detection_182f` | `0.219` | `0.193` | `14.55` |
| `infer_reconstruction` | `0.088` | `0.077` | `14.55` |
| `infer_uncertainty` | `0.068` | `0.060` | `14.55` |
| `infer_fusion` | `0.018` | `0.016` | `14.55` |
| `infer_diagnosis` | `0.127` | `0.112` | `14.55` |
| **`infer_full_unified_no_prov`** | **`0.713`** | **`0.629`** | **`14.55`** |

- **Finding:** Full end-to-end inference runs in **`0.629 ms/cycle`** (`14.55 MB` peak), whereas training (`297.25 s`) is dominated by three separate `4`-fold OOF loops (`consistency`, `heteroscedastic difficulty`, `diagnoser`). Using `cv_splits=2` for interactive dashboard cold start (`P17`) cuts cold-start latency substantially without altering inference architecture.

## 2. Group-Level Robustness (`p18_group_robustness.csv`, `G = 8` Test Groups)
- `sensor_fault_f1`: `0.7914` (`group_id=9`) to `0.9489` (`group_id=25`), group mean `0.8718 ± 0.0469` (`ddof=1` sample std across `G = 8` groups).
- `diag_mean_macro_f1`: `0.5048` (`group_id=5`) to `0.8722` (`group_id=36`) — per-group diagnosis macro-F1 varies widely across small regime groups (`n_rows = 113..195`), reinforcing the need to report group-level dispersion rather than pooled estimates alone.
