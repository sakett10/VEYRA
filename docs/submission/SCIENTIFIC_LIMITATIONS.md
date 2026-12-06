# VEYRA Scientific Limitations & Honesty Disclosure

**Date:** 2026-12-04  
**Challenge:** SpectoV National Hackathon 2026 — AI Track (`SNH-AI-04: SenseFusion`)  
**Dataset:** UCI Condition Monitoring of Hydraulic Systems (Dataset ID `447`, DOI `10.24432/C5CW21`, Licence `CC BY 4.0`)

---

## 1. Non-Certified Research Prototype Scope (`D009`)
VEYRA is an evidence-gated research prototype built for competition evaluation on the UCI Hydraulic Systems benchmark. It is **not** safety-certified (`IEC 61508` / `ISO 13849`) for closed-loop actuation or autonomous industrial control.

## 2. Synthetic Sensor-Fault Evaluation Scope (`D004`, `D005`)
- `profile.txt` in UCI ID `447` provides native **equipment-condition labels** (cooler, valve, pump leakage, accumulator pressure) and stability flags only; it contains **zero naturally occurring, independently labelled sensor faults**.
- All labelled fault-detection Precision (`0.9366`), Recall (`0.8834`), F1 (`0.9092`), Non-Faulty Channel FAR (`0.00356`), separated reconstruction MAE (`0.0246` TP / `0.0287` Oracle), and Recovery Studio scenarios evaluate **software-injected synthetic faults** on held-out UCI test cycles.
- Raw UCI dataset alerts (`5 / 4,872 = 0.00103` on the held-out `test` split across `348` cycles; `13 / 30,870 = 0.00042` across all `2,205` cycles containing `84.2%` in-sample train/val cycles) are reported strictly as **observed unlabelled alert rates**, never as verified false-positive rates.

## 3. Empirical Per-Sensor Conformal Coverage (`5 / 14` Below Nominal on Point Estimate, `1` Statistically Established)
While overall split-conformal coverage (`alpha = 0.10`, calibrated strictly on `val_df`) exceeds the `90%` nominal target (`Macro = 0.9158`, `Micro pooled = 0.9187` [`565/615`], `TP-only = 0.9375` [`540/576`]), on held-out `test_df` **`5` of `14` channels sit below `90%` on point estimate**. Per-channel `n` is small (`28–61` detections), so those point estimates carry wide sampling error. Wilson `95%` intervals and an exact one-sided binomial test against `p = 0.90` separate an **observed** shortfall from an **established** one:

| Sensor | `n` | Observed coverage | Wilson `95%` CI | Exact `p` (`H1: p < 0.90`) | Statistically below nominal? |
|---|---:|---:|---|---:|---|
| `VS1` | `36` | **`0.6667`** | `[0.503, 0.798]` | `0.0001` | **Yes** |
| `EPS1` | `44` | `0.8409` | `[0.706, 0.921]` | `0.1456` | No |
| `TS2` | `42` | `0.8571` | `[0.722, 0.933]` | `0.2396` | No |
| `FS2` | `61` | `0.8689` | `[0.762, 0.932]` | `0.2630` | No |
| `PS2` | `34` | `0.8824` | `[0.734, 0.953]` | `0.4462` | No |

The remaining `9` channels are at or above nominal and are listed here rather than omitted: `PS1 1.0000` (`n = 46`), `PS3 1.0000` (`n = 44`), `FS1 1.0000` (`n = 39`), `TS4 0.9737` (`n = 38`), `PS5 0.9649` (`n = 57`), `PS6 0.9600` (`n = 50`), `PS4 0.9375` (`n = 32`), `TS1 0.9348` (`n = 46`), `TS3 0.9348` (`n = 46`). The three channels at `1.0000` are **conservative** rather than exactly calibrated.

**Correct reading.** Only `VS1` is demonstrably undercovered: `0.6667` (`24/36`) against a `0.90` target is a `0.233` shortfall whose interval excludes `0.90` by a wide margin. `EPS1`, `TS2`, `FS2` and `PS2` are **observed** shortfalls that cannot be distinguished from nominal at these sample sizes — each interval contains `0.90` and none reaches `p < 0.05`. "5/14 undercovered" is therefore a disclosure of point estimates, not a statistical finding, and the evidence does not establish that the calibration procedure is broken for those four channels.

**Root Cause (`VS1`):** Finite-sample validation partitioning after parent-cycle deduplication leaves `38 / 42` `(regime, sensor)` calibration cells with `n_g < 20` (`6/42` sparse `< 9`), plus a genuine cross-group vibration shift on `VS1`. `VS1` also carries the **widest** normalised interval of all `14` channels (`norm_width = 0.8775`) on the **smallest** channel scale (`0.083`), so its shortfall is a **scale-model underestimate**, not an under-sized quantile. Conformal quantiles were **not** retuned on `test_df` to preserve strict zero-leakage validity; all five point-estimate shortfalls are disclosed dynamically in the UI alongside their `n`.

## 4. Fault-Family & Low-Contrast Sensitivity Boundaries
- **Test-set fault families (`p34_2_fault_family_metrics.csv`):** Frozen (`0.5596` recall) and clipping (`0.5575` recall) show lower detection recall on channels with narrow native cycle variance, while `PS4` is natively zero-variance (`std == 0.0`) on `1,238 / 2,205` cycles and intentionally guarded against false freeze alarms.
- **Exhaustive `8 × 14` Raw-Waveform Sweep at `±2.5σ` (`DEMONSTRATION_MATRIX.md`):** On held-out cycle `384`, the frozen detector misses subtle single-cycle `positive_bias` on `PS5`, `PS6`, `VS1` (`11/14`), `negative_bias` on `TS1–TS4` (`10/14`), and `drift` on `VS1` (`13/14`), although `VS1` `+bias`, `TS2` `-bias`, and `TS4` `-bias` cross into the `PRESENT_AND_SUSPECT` `[0.50*tau_c, tau_c)` warning band.

## 5. Additional Honest Disclosures
- **Uncalibrated Detector & Heuristic Reliability Scores:** Tree anomaly scores and `[0, 1]` reliability weights are uncalibrated heuristic scores, not posterior probabilities.
- **Virtual Channel Exclusion (`D012`):** Derived UCI channels `CE`, `CP`, and `SE` are excluded from the 14-channel sensor-integrity benchmark to prevent circular leakage because their underlying fluid constants and ambient temperature (`Tamb`) are unresolved.
- **Coordinated Unflagged Multi-Peer Corruption & Singleton Modalities (`DEFECT-C1` Audit):** `EvidenceGate` assumes an independent non-colluding majority of peer sensors; a coordinated unflagged 7-peer regime swap between two valid operating cycles evades per-channel detectors (`rec=158.76` vs ground truth `180.87 bar`). Singleton modalities (`EPS1`, `VS1`) have `0` same-modality peers and disclose cross-modal-only inference in explanations/provenance.
- **Internal OOF Diagnoser Reuse (`RISK-003`):** `RAEGCRPipeline.fit()` reuses train-fit `regime_estimator_` and val-calibrated `uncertainty_`/`gate_` during train-side OOF diagnoser training (`test_df` is never touched).
- **Optional Format Extras & Python Runtime:** `.xlsx`/`.xls` (`openpyxl`/`xlrd`) and `.h5`/`.hdf5` (`h5py`) are optional and return actionable notices when absent; verified active runtime in `.venv` is Python `3.13.14` (and `3.14.7` on `C:\Python314\python.exe`).
