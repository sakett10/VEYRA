# P29: Scientific Validation Report

**Phase:** `P29`  
**Date:** 2026-12-01  
**Artifacts:** `experiments/results/p29/phase1_train_val_low_var_bounds.csv`, `p29_benchmark_summary.json`, `experiments/results/p26/p26_adversarial_benchmark.csv`, `experiments/results/p25/p25_experts_summary.csv`, `experiments/results/p23_8/p23_8_sensor_coverage_comparison.csv`

---

## 1. Phase 1 Defect Remediation Results
- **TS1 Freeze Detection (`sensor_freeze_TS1`):** Recall improved **`0.0230 -> 1.0000`** (`Fault-F1`: `0.0442 -> 0.9915`, `healthy_far = 0.0013`) while keeping `0.0000` false positives on `val_h` (`4,641` channel-cycles) and `benign_val_h` (`7,657` channel-cycles), and excluding `PS4` (`59.3%` legitimate `0.0` std in `train_h`).
- **PS1 Clipping Detection (`sensor_clipping_PS1`):** Recall improved **`0.0000 -> 1.0000`** (`Fault-F1`: `0.0000 -> 0.8550`, `healthy_far = 0.0261`).
- **Adaptive Expert Selector vs `RA-EGCR` (`p25_experts_summary.csv`):** `Adaptive_Selector` achieves `0.03143` norm MAE and `0.9299` coverage (vs `RA_EGCR` `0.02899` / `0.9291`, `CrossModal_Expert` `0.03416` / `0.9084`, `Temporal_Expert` `0.09035` / `0.8913`, `Statistical_Expert` `0.09118` / `0.7136`, `Median_Baseline` `0.62315` / `0.2698`). `RA_EGCR` remains the primary default reconstructor.
- **Full Held-Out `test_df` Performance (`p29_benchmark_summary.json`):** `Precision = 0.9366`, `Recall = 0.8834`, `Fault-F1 = 0.9092`, `Healthy FAR = 0.00356`, `Latency = 1.419 ms/cycle`, `Peak Inference Memory = 7.61 MB`.

## 2. Documented Remaining Limitations
- **Per-Sensor Under-Coverage (`p23_8_sensor_coverage_comparison.csv`):** `EPS1` (`0.8043`), `FS2` (`0.8730`), `PS2` (`0.8684`), and `VS1` (`0.8667`) remain below `0.90` even though overall mean coverage is `0.9291`.
- **Equipment/Sensor Confounding (`p25_joint_reasoning.csv`):** On `ts2_drift_no_equip_temp_deg` (`n = 11`), `TS2` `+2.5*sigma` drift causes `0.0769` neighboring FAR / `0.8182` equipment accuracy (`0.0000` exact joint-state match).
- **Synthetic Faults Only:** All sensor failures are software-injected; real-world industrial deployment is not validated.
