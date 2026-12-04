# P22.3: Cross-Modal Reconstruction Evaluation

**Phase:** `P22.3`  
**Script & Artifact:** `scripts/run_p22_evaluation.py`, `experiments/results/p22/p22_cross_modal_evaluation.csv`  
**Protocol:** Controlled masking of `test_clean` (`n = 348` held-out cycles), zero synthetic corruption, virtual channels (`CE`, `CP`, `SE`) strictly excluded (`D012`).

---

## 1. Cross-Modal Only (`CrossModalOnly`) Comparison

When **all** same-modality channels are masked (`PS1`–`PS6` for Pressure, `TS1`–`TS4` for Temperature, `FS1`–`FS2` for Flow, `13` others for `VS1`/`EPS1`):

| Target | Modality | `CrossSensorRidge` MAE | `P21_CrossSensorHGB` MAE | `RA_EGCR_Primary` MAE | `P21` Coverage | `RA_EGCR` Coverage | `RA_EGCR` `DEGRADED` Rate | `RA_EGCR` `REJECT` Rate |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `PS1` | Pressure | `2.316` | `0.584` | **`0.194`** | `0.601` | **`0.874`** | `1.000` | `0.000` |
| `PS2` | Pressure | `1.955` | `0.748` | **`0.293`** | `0.503` | **`0.879`** | `1.000` | `0.000` |
| `TS1` | Temp | `4.476` | `0.337` | **`0.112`** | `0.776` | **`0.957`** | `1.000` | `0.000` |
| `TS2` | Temp | `4.353` | `0.303` | **`0.175`** | `0.603` | **`0.845`** | `1.000` | `0.000` |
| `FS1` | Flow | `0.113` | **`0.039`** | `0.040` | `0.994` | `0.966` | `0.618` | `0.382` |
| `FS2` | Flow | `0.021` | `0.012` | **`0.011`** | `0.652` | **`0.733`** | `1.000` | `0.000` |
| `VS1` | Vibration | `0.013` | `0.013` | **`0.013`** | `0.833` | **`0.876`** | `0.181` | `0.316` |
| `EPS1` | Power | **`4.984`** | `8.757` | `6.396` | **`0.928`** | `0.828` | `0.017` | `0.000` |

## 2. Key Findings & Honest Negative Results
1. **Substantial Cross-Modal Reconstruction Improvement:** Adding whole-modality masking augmentation to `MultiPathwayReconstructor` reduces `CrossModalOnly` MAE by **`3.0x` on `PS1`**, **`2.55x` on `PS2`**, **`3.0x` on `TS1`**, and **`1.73x` on `TS2`**, while raising conformal coverage from `0.503–0.603` (`P21`) to `0.845–0.957` (`RA-EGCR`).
2. **Explicit `DEGRADED` Gating:** Under `CrossModalOnly`, `EvidenceGate` explicitly flags `PS1, PS2, TS1, TS2, FS2` as `DEGRADED` (`100%`) because all same-modality donors are unavailable, rather than presenting them as full-confidence `ACCEPT` predictions.
3. **Honest Negative Result (`EPS1` & `FS2`):** On `EPS1`, linear `CrossSensorRidge` (`MAE = 4.984`) outperforms both `P21_CrossSensorHGB` (`8.757`) and `RA_EGCR_Primary` (`6.396`). On `FS2`, `CrossModalOnly` coverage improves (`0.652 -> 0.733`) but remains below `0.90`.
4. **Leakage Audit:** `cross_modal_feature_cols(ch)` is unit-tested (`test_cross_modal_feature_cols_strict_separation`) to contain zero same-modality channels and zero excluded virtual channels (`CE, CP, SE`).
