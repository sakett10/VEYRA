# Phase 6: EvidenceGate, Donor Independence & Singleton Pathway Audit (`DEFECT-C1`)

**Date:** 2026-12-04  
**Scope:** Empirical adversarial audit of `EvidenceGate` under multi-peer bias, correlated unflagged 7-peer regime swaps, and singleton-modality reconstruction pathways (`EPS1`, `VS1`), plus explanation/provenance disclosure and regression tests.

---

## 1. Reproducible Experimental Audit Results

All experiments below were run directly against the fitted `RAEGCRPipeline` (`src/veyra/ra_egcr/`) on held-out UCI splits (`val_df` and `test_df`). No model weights, conformal quantiles, or gate thresholds were tuned on `test_df`.

### 1.1 Peer Bias & Coalition Corruption Sweep (`test_df` healthy cycles, `n=40`, `PS1` masked)

| Corrupted Peers | Bias ($\sigma$) | Mean Peer Flag Rate | `ACCEPT` | `DEGRADED` | `REJECT` | Non-Rejected MAE (bar) | Conformal Cov. |
|---|---:|---:|---:|---:|---:|---:|---:|
| None (baseline) | 0.00 | 0.00 | 0 | 40 | 0 | 0.268 | 1.00 |
| 2 peers (`PS2, PS3`) | +0.25 | 0.50 | 0 | 40 | 0 | 0.405 | 1.00 |
| 2 peers (`PS2, PS3`) | +1.00 | 1.00 | 0 | 38 | 2 | 0.447 | 1.00 |
| 2 peers (`PS2, PS3`) | +4.00 | 1.00 | 0 | 40 | 0 | 0.501 | 1.00 |
| 5 peers (`PS2..PS6`) | +0.50 | 0.25 | 0 | 40 | 0 | 0.616 | 1.00 |
| 5 peers (`PS2..PS6`) | +2.00 | 0.58 | 0 | 29 | 11 | 0.561 | 1.00 |
| 5 peers (`PS2..PS6`) | +4.00 | 0.61 | 0 | 27 | 13 | 0.563 | 1.00 |
| 7 peers (`PS2..PS6, EPS1, FS1`) | +0.25 | 0.29 | 0 | 40 | 0 | 1.616 | 0.90 |
| 7 peers (`PS2..PS6, EPS1, FS1`) | +0.50 | 0.38 | 0 | 39 | 1 | 6.189 | 0.36 |
| 7 peers (`PS2..PS6, EPS1, FS1`) | +1.00 | 0.58 | 0 | 10 | 30 | 10.612 | 0.00 |
| 7 peers (`PS2..PS6, EPS1, FS1`) | +2.00 | 0.65 | 0 | 1 | 39 | 2.108 | 0.00 |
| 7 peers (`PS2..PS6, EPS1, FS1`) | +4.00 | 0.74 | 0 | 0 | 40 | N/A | N/A |

### 1.2 Coordinated Unflagged 7-Peer Regime Swap (Explicit Bounded Limitation)

- Swapping 7 peers (`PS2..PS6, EPS1, FS1`) coherently from healthy low-load cycle `i_lo` (`PS1=155.62 bar`) into healthy high-load cycle `i_hi` (`PS1=180.87 bar`) while masking `PS1` leaves **`flagged_peers == []`** (`0/7` flagged by per-channel detectors).
- Both pathways agree near the swapped coalition (`y_primary=158.76`, `y_cross_modal=158.28`, `path_disc=0.23`, `width_ratio=0.251`), causing `EvidenceGate` to emit `DEGRADED` (`rec=158.76` vs ground truth `180.87 bar`).
- Cross-modal donor residuals on `val_df` single-sensor faults (`max_z` up to `1.927`, `p95=1.552`) overlap the correlated swap signature (`val 7-peer swap max_z=0.936`), proving that adding an uncalibrated post-hoc residual cutoff would reject valid single-fault cycles without stopping coherent majority swaps. This **independent-healthy-donor boundary** is explicitly disclosed rather than hidden behind brittle heuristics.

### 1.3 Singleton Modality Pathways (`EPS1`, `VS1` across `n=40` healthy cycles)

| Target | Same-Modality Peers | Gate Decisions | Non-Rejected MAE | Conformal Coverage |
|---|---:|---|---:|---:|
| `EPS1` | 0 (singleton power) | `ACCEPT: 33`, `DEGRADED: 7` | 6.6923 W | 1.000 |
| `VS1` | 0 (singleton vibration) | `REJECT: 32`, `DEGRADED: 8` | 0.0150 mm/s | 0.875 |

---

## 2. Implemented Changes

- **`src/veyra/product/explanations.py` (`L517-570`):**
  - Added explicit singleton-modality disclosure (`Singleton modality (0 same-modality peers; cross-modal inference without same-modality redundancy)`) in `conflicting_evidence` and `justification` whenever `EPS1` or `VS1` is reconstructed or rejected, without altering frozen calibrated conformal/gate counts (`455 ACCEPT / 101 DEGRADED / 20 REJECT` preserved).
- **`tests/test_defect_c1_evidence_audit.py`:**
  - Added 3 reproducible adversarial & structural verification tests covering small- vs. large-coalition peer bias (`+2.0σ` 2-peer protection vs. `+4.0σ` 7-peer `REJECT`), documented correlated 7-peer regime swap behavior, and explicit singleton-modality provenance/explanation disclosure for `EPS1` and `VS1`.

---

## 3. Verification Results

- **`ruff check src/veyra/product/explanations.py tests/test_defect_c1_evidence_audit.py --ignore E501`:** `All checks passed!`
- **`pytest tests/test_defect_c1_evidence_audit.py tests/test_p22_ra_egcr.py tests/test_p34_2_evidence_states.py -v` (`task-2016`):** **28 passed, 0 failed in 53.15s.**
