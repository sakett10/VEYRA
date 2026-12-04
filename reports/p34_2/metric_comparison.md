# P34.2-A Reconstruction Metric Audit & Estimand Comparison

## 1. Root Cause of Historical P34 Contamination (`INVALIDATED`)

In `scripts/run_p34_model_validation.py` (P34), reconstruction metrics were computed over `gt_f = (y_true == 1)` (`652` true synthetic faults across `480` variant rows) using:
- `RA-EGCR`: `res_test.reconstructed_means[ch]` — which in `RAEGCRPipeline._fuse_and_gate()` invokes `MultiPathwayReconstructor` **only** where `detector_masks[ch] == 1` (`576` True Positives) and passes through raw corrupted observed values `df[f'{ch}_mean']` on all **`76` False Negatives (`y_true == 1, y_pred == 0`)**.
- `CrossSensorRidge` and `MedianImputer`: `predict_channel(test_masked, ch)` — which actively reconstructed all `652` faulty observations (including the `76` False Negatives where `RA-EGCR` was penalized with raw corrupted input!).
- Furthermore, P34 averaged per-row `nanmean` over `480` rows (weighting 1-fault and 3-fault rows equally) rather than pooling channel-observations with parent-cycle cluster bootstrap.

This asymmetric contamination inflated `RA-EGCR` Normalized MAE from **`0.0246`** (detected TP) / **`0.0287`** (oracle-masked) to **`0.0603`** (`n=480` rows), producing the invalid claim of *'No significant difference'* against `CrossSensorRidge` (`0.0679`, historical 95% CI `[-0.0274, 0.0233]`).

---

## 2. Complete Cell Accounting on Held-Out `test_df`

- **Rows:** `828` (`348` clean controls + `360` single-sensor faults + `120` multi-sensor faults)
- **Unique Independent Parent Cycles:** `348` across `8` regime groups (`0` overlap with `train`/`val`)
- **Total Channel-Cycle Observations (`828 x 14`):** `11,592`
  - `TN` (`y_true=0, y_pred=0`): **`10,901`** — 10901 cells excluded from faulty-channel reconstruction metrics: channel is uncorrupted (y_true=0) and unflagged (y_pred=0; direct observation).
  - `FP` (`y_true=0, y_pred=1`): **`39`** (`ACCEPT=30, DEGRADED=5, REJECT=4`) — 39 cells excluded from corrupted-target reconstruction metrics because y_true=0 (no synthetic fault injected); audited separately under false_positive_perturbation_audit.
  - `FN` (`y_true=1, y_pred=0`): **`76`** (`{'bias': 14, 'drift': 11, 'frozen': 48, 'missing_random': 1, 'noise': 2}`) — 76 cells excluded from conditional detected-and-reconstructed (TP) metrics because y_pred=0 (detector missed the fault, so RAEGCRPipeline did not invoke MultiPathwayReconstructor and passed through raw observed input). Included in oracle_masked_faults (with oracle masking) and end_to_end_symmetric_restoration.
  - `TP` (`y_true=1, y_pred=1`): **`576`** (`ACCEPT=455, DEGRADED=101, REJECT=20`)

### Separated Fault-Detection Metrics (Confirmed Unchanged)
- **Precision:** `0.9366` (`576 / 615`)
- **Recall:** `0.8834` (`576 / 652`)
- **Fault F1:** `0.9092` (`1152 / 1267`)
- **Non-Faulty Channel FAR:** `0.00356` (`39 / 10940`)
- **Pure-Healthy Cycle Alert Rate:** `0.00103` (`5 / 4872`)

---

## 3. Corrected Reconstruction Comparison Across Well-Defined Estimands

All valid model comparisons below enforce **identical `(row, channel)` observations, identical input feature masks, identical train-only `channel_scales_train.json` normalization, and zero target-channel input leakage** (`max_target_perturbation_prediction_diff = 0.0`). Confidence intervals use paired **parent-cycle cluster bootstrap** (`B = 2,000`, `seed = 20261201`) resampling independent `parent_cycle_index` clusters (with regime-group `group_id` block bootstrap also verified in `metric_audit.json`).

| Population / Estimand | Input Masking | Cell Count (`n`) | Parent Cycles (`C`) | `RA-EGCR` Norm MAE | `CrossSensorRidge` Norm MAE | Diff vs Ridge & 95% Parent-Cycle CI | `MedianImputer` Norm MAE | Diff vs Median & 95% Parent-Cycle CI | Status / Verdict |
|---|---|---:|---:|---:|---:|---|---:|---|---|
| **1. Detected-and-Reconstructed (`TP`, `y_true=1 & y_pred=1`)** | `detector_masks` | `576` | `238` | **`0.0246`** | `0.0820` | `-0.0574` `[-0.0718, -0.0434]` | `0.6238` | `-0.5991` `[-0.6629, -0.5355]` | `RA-EGCR significantly lower error` |
| **2. Oracle-Masked (`y_true=1`, all true faults)** | `oracle_masks` | `652` | `251` | **`0.0287`** | `0.0824` | `-0.0537` `[-0.0683, -0.0408]` | `0.6400` | `-0.6113` `[-0.6759, -0.5513]` | `RA-EGCR significantly lower error` |
| **3. Selective Evidence-Gated `TP` (`gate != REJECT`)** | `detector_masks on non-rejected TP subset` | `556` | `235` | **`0.0229`** | `0.0807` | `-0.0578` `[-0.0738, -0.0442]` | `0.6279` | `-0.6050` `[-0.6723, -0.5407]` | `RA-EGCR significantly lower error` |
| **4. End-to-End Symmetric Detector-Triggered (`y_true=1`)** | `symmetric detector trigger` | `652` | `251` | **`0.0585`** | `0.1092` | `-0.0507` `[-0.0639, -0.0385]` | `0.5878` | `-0.5293` `[-0.5885, -0.4740]` | `RA-EGCR significantly lower error` |
| **5. False-Positive Perturbation Audit (`y_true=0 & y_pred=1`)** | `detector_masks on FP cells` | `39` | `26` | **`0.3621`** | `0.5323` | `-0.1702` `[-0.2713, -0.0881]` | `1.2757` | `-0.9136` `[-1.0778, -0.7544]` | `RA-EGCR significantly lower error` |
| *Historical P34 Row-Mean (`76` FN asymmetric)* | *Asymmetric (`RA` raw FN vs `Ridge` rec FN)* | *`480` rows (`652` cells)* | *`8` groups* | *`0.0603`* | *`0.0679`* | *`-0.0076` `[-0.0274, 0.0233]`* | *`0.6420`* | *`-0.5817` `[-0.7809, -0.3092]`* | **`INVALIDATED_HISTORICAL`** |

---

## 4. Per-Sensor Reconstruction Breakdown (`TP-Conditional` vs `Oracle-Masked`)

| Sensor | True Faults | `TP` | `FN` | `RA-EGCR` TP Norm MAE | `Ridge` TP Norm MAE | `Median` TP Norm MAE | `RA-EGCR` Oracle Norm MAE | `Ridge` Oracle Norm MAE | `Median` Oracle Norm MAE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `PS1` | 50 | 46 | 4 | `0.0133` | `0.0136` | `0.2707` | `0.0136` | `0.0114` | `0.2852` |
| `PS2` | 38 | 34 | 4 | `0.0058` | `0.0065` | `0.0624` | `0.0062` | `0.0074` | `0.0591` |
| `PS3` | 45 | 43 | 2 | `0.0114` | `0.0323` | `0.1452` | `0.0115` | `0.0340` | `0.1689` |
| `PS4` | 36 | 32 | 4 | `0.0283` | `0.4256` | `0.6387` | `0.0310` | `0.4355` | `0.6946` |
| `PS5` | 56 | 56 | 0 | `0.0111` | `0.0699` | `0.8782` | `0.0099` | `0.0636` | `0.8782` |
| `PS6` | 48 | 45 | 3 | `0.0102` | `0.0726` | `0.7874` | `0.0102` | `0.0640` | `0.7986` |
| `EPS1` | 46 | 43 | 3 | `0.0273` | `0.0367` | `0.3172` | `0.0305` | `0.0430` | `0.3271` |
| `FS1` | 42 | 39 | 3 | `0.0157` | `0.0272` | `0.2473` | `0.0158` | `0.0252` | `0.2869` |
| `FS2` | 63 | 58 | 5 | `0.0238` | `0.0715` | `0.9094` | `0.0245` | `0.0687` | `0.8843` |
| `TS1` | 44 | 41 | 3 | `0.0187` | `0.0384` | `0.8141` | `0.0179` | `0.0377` | `0.8219` |
| `TS2` | 44 | 37 | 7 | `0.0194` | `0.0853` | `1.0311` | `0.0199` | `0.0789` | `1.0264` |
| `TS3` | 48 | 37 | 11 | `0.0157` | `0.0759` | `0.8792` | `0.0161` | `0.0568` | `0.8941` |
| `TS4` | 47 | 37 | 10 | `0.0131` | `0.0799` | `0.8176` | `0.0139` | `0.0629` | `0.8285` |
| `VS1` | 45 | 28 | 17 | `0.1853` | `0.2473` | `0.8239` | `0.1868` | `0.2406` | `0.7703` |
