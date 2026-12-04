# P23.4: Adversarial Multi-Fault & Reproduction Audit

**Phase:** `P23.4`  
**Date:** 2026-12-01  
**Script & Artifacts:** `scripts/run_p23_adversarial_audit.py`, `experiments/results/p23/p23_adversarial_multifault.csv`, `experiments/results/p23/p23_audit_summary.json`

---

## 1. Exact Reproduction of P22 `missing_plus_drift_plus_noise`

Running `scripts/run_p23_adversarial_audit.py` on `test_clean` (`n = 348`) **reproduced the exact P22 metrics**:
- **`Fault-F1`:** `0.7150` (`P22` reported `0.715`)
- **`Recall`:** `0.6801` (`P22` reported `0.680`)
- **Per-Channel Recall Breakdown (new P23 diagnostic):**
  - `PS1` (missing): **`1.0000`**
  - `TS2` (`2.5*sigma` drift): **`1.0000`**
  - `FS1` (`3.0*sigma` std noise + `1.5*sigma` mean noise): **`0.0402`** (`4.02%`)

**Root Cause:** When `PS1` is missing and `TS2` drifts simultaneously, `ConsistencyAwareDetector` misses `95.98%` of `FS1` high-variance noise faults, leaving `FS1` unmasked in `reconstructor` and `fused_means`.

---

## 2. Extended Adversarial Multi-Fault Stress Tests (`test_clean`, `n = 348`)

| Scenario | Faulty Chs | `P21` Fault-F1 | `RA_EGCR` Fault-F1 | `RA_EGCR` Recall | `RA_EGCR` Norm MAE | `RA_EGCR` Gated Norm MAE | `RA_EGCR` Rej. Rate | `RA_EGCR` Deg. Rate | Fused NaNs |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `missing_plus_drift_plus_noise_p22` | `3` | `0.7150` | `0.7150` | `0.6801` | `0.4358` | `0.4374` | `0.0038` | `0.0144` | `0` |
| `subtle_missing_plus_1sigma_drift` | `2` | `0.9155` | `0.9155` | `0.8793` | `0.1343` | `0.1343` | `0.0000` | `0.0158` | `0` |
| `moderate_missing_2sigma_drift_noise` | `3` | `0.9053` | `0.9053` | `0.9387` | `0.0487` | `0.0449` | `0.1274` | `0.0766` | `0` |
| `severe_missing_4sigma_drift_noise` | `3` | `0.7208` | `0.7208` | `0.6849` | `0.6012` | `0.6051` | `0.0067` | `0.0096` | `0` |
| `frozen_plus_missing_plus_drift` | `3` | `0.7123` | `0.7123` | `0.6676` | `0.0115` | `0.0115` | `0.0000` | `0.0086` | `0` |
| `two_flow_within_modality_lost` | `2` | `0.9957` | `0.9957` | `1.0000` | `0.0180` | `0.0210` | `0.1911` | `0.8089` | `0` |
| `insufficient_evidence_8_missing` | `8` | `0.9904` | `0.9904` | `1.0000` | `0.1127` | `—` | **`1.0000`** | `0.0000` | `0` |

## 3. Key Takeaways
1. **Noise & Frozen Blind Spots Under Multi-Faults:** Both `P21` and `RA_EGCR` share `ConsistencyAwareDetector`, whose recall drops to `0.685` under `4*sigma` `FS1` noise and `0.668` when `TS1` is frozen alongside `PS1` missing + `TS2` drift.
2. **Evidence Gating Under Outages:** `two_flow_within_modality_lost` (`FS1, FS2`) triggers `100%` non-`ACCEPT` (`19.1%` `REJECT` + `80.9%` `DEGRADED`), and `insufficient_evidence_8_missing` triggers `100%` `REJECT` with `0` `fused_means` NaNs.
