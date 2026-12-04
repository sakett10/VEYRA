# FINAL COMPETITION AUDIT (SNH'26 SenseFusion)

**Date:** 2026-12-01  
**Baseline `HEAD`:** `a723b28` (no commits or pushes)  
**Overall Verdict:** **`CONDITIONAL PASS`**

---

## 1. Independent Verification of P29 Claims & Discrepancy Audit

| Area | Reported Claim | Independent Audit Finding & Required Qualification | Status |
| :--- | :--- | :--- | :---: |
| **Freeze & Clipping Detection** | `TS1` freeze recall `1.0000` (`F1=0.9915`), `PS1` clipping recall `1.0000` (`F1=0.8550`), `0.0000` FP on `val_h`/`benign_val_h` | Verified in `p26_adversarial_benchmark.csv` (`n=348`). **Qualification:** `0.0000` FP on `val_h` (`4,641` channel-cycles = `357 * 13` non-PS4) and `benign_val_h` (`7,657` = `589 * 13`) is for the **standalone** low-variance guard (`run_p29_phase1_val_check.py`); full-pipeline `healthy_far` is `0.0013` (`sensor_freeze_TS1`) and `0.0261` (`sensor_clipping_PS1`). | **`PASS`** |
| **Held-Out Benchmark** | `Precision = 0.9366`, `Recall = 0.8834`, `F1 = 0.9092`, `FAR = 0.00356` (`test_df`, `n=828`) | Verified in `p29_benchmark_summary.json` (`cv_splits=2`). | **`PASS`** |
| **Latency & Memory Scope** | `1.419 ms/cycle`, `7.61 MB` | **Discrepancy Fixed in Documentation:** Measured during **batched** `pipe.run(test_df, include_provenance=False)` (`n=828`), **excluding** `fit()` (`106.69s`), `provenance_records`, `build_sensor_explanations()`, `JointEquipmentSensorReasoner`, and base model/native NumPy allocations. | **`CONDITIONAL PASS`** |
| **External Dataset Integrity** | `60` Paderborn-schema windows, `1.0000` recall & coverage | **Verified Classification:** **Schema compatibility and synthetic-fault testing on synthetic Paderborn-schema data**, NOT real `.mat` Paderborn recordings. Standalone HGBR + split-conformal (`k = ceil(16*0.9) = 15`), not `RAEGCRPipeline`. | **`CONDITIONAL PASS`** |
| **End-to-End Actual UCI CSV Test** | 10-step CSV workflow on real UCI cycle `384` | **Verified (`tests/test_final_csv_e2e.py`, `1 passed in 103.27s`):** Real `extracted/*.txt` cycle `384` -> CSV -> validate -> map columns -> detect `PS1` missing -> reliability -> reconstruct within `10` bar -> uncertainty -> explanations -> JSON/CSV export, plus invalid CSV & `< 8` sensor `REJECT`. **UX Caveat:** Multi-row pre-summarized CSVs display `row_pos=0` in UI; raw multi-row CSVs aggregate to 1 cycle summary. | **`PASS`** |
| **Live Browser Verification** | Desktop rendering of all 9 pages | **`NOT VERIFIED`:** Live Streamlit server launched on `:8501`, but Chrome DevTools MCP failed (`DevToolsActivePort` ENOENT). Covered via Streamlit `AppTest` across all 9 pages (`1 passed in 113.01s`), which is NOT substituted as browser verification. | **`NOT VERIFIED`** |
| **Demo Rehearsal** | Deterministic 10-step rehearsal (`final_demo_rehearsal.json`) | Verified on `test_ep_05_TS2_genuine`: clean Steps 1–3 (`HEALTHY`), fault Steps 4–9 (`QUARANTINED`, `ACCEPT` at `60.64 ± 0.52 degC` vs `71.88 degC`), Step 10 restoration (`QUARANTINED` awaiting dwell). | **`PASS`** |

---

## 2. Final SenseFusion Compliance Summary (`11/11` Criteria)
1. **$\ge 3$ modalities:** `PASS` (`5` physical modalities, `14` channels; `regime.py`).
2. **Intentional sensor failure:** `PASS` (labelled simulated; `run_p26_evaluation.py`, `dashboard/app.py`).
3. **Missing modality detection:** `PASS` (`1.0000` recall on `sensor_missing_PS1`, `test_final_csv_e2e.py`).
4. **Degraded modality detection:** `PASS` (`1.0000` recall on freeze/clipping/noise/drift/spikes).
5. **Reliability of remaining sensors:** `PASS` (`DynamicReliabilityEstimator`, `test_p22_ra_egcr.py`).
6. **Adaptive reconstruction:** `CONDITIONAL PASS` (`RA_EGCR` `0.02899` norm MAE, `Adaptive_Selector` `0.03143` / `0.9299` coverage; `EPS1` `0.8043`).
7. **Temporary missing representation:** `PASS` (`mask_faulty_channels()`, `NaN` `gated_reconstructed_means`).
8. **Uncertainty quantification:** `CONDITIONAL PASS` (`0.9291` overall, `0.9134` Group 9; `EPS1`/`FS2`/`PS2`/`VS1` `< 0.90`).
9. **Observed vs inferred distinction:** `PASS` (`SensorDisplayStatus`, `explanations.py`, Plotly plots).
10. **Continued operation with missing sensors:** `PASS` (`1.0000` `REJECT` on 8-sensor outage, `0` fused NaNs).
11. **Recalibration after restoration:** `PASS` (`1.0` completion, `0.0` false re-admission on `recovery_episodes.csv`).
