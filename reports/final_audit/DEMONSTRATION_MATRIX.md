# VEYRA Demonstration Validation Matrix

**Generated:** 2026-12-04 · **Regenerated:** 2026-12-05 against the current working tree (`12 / 12 PASS`, exit `0`)<br>
**Script:** `scripts/run_final_audit_demo_matrix.py`  
**Raw Data Output:** `reports/final_audit/demo_matrix_results.json`  
**Model Under Test:** `RAEGCRPipeline` obtained via `dashboard.state.load_veyra_system()` — the same loader the dashboard uses. It fits from the frozen raw UCI data under the frozen configuration and caches to `.cache/veyra_dashboard_system.joblib`; this script performs **no** retraining, recalibration or threshold change. *(Corrected 2026-12-05: an earlier revision cited `data/experimental/ra_egcr_p29/ra_egcr_pipeline_v1.joblib`, which **does not exist anywhere in this repository**.)*<br>
**Held-Out Baseline Cycle:** UCI Hydraulic `test` split cycle index `384` (uncorrupted raw waveforms from `data/raw/uci_hydraulic_447/extracted/*.txt`, summarized via `summarize_uci_matrix_to_features` + `extract_missingness_features`).  
**Disclosure:** All faults in Scenarios 2–12 are **synthetically injected** perturbations applied to held-out UCI test cycles; none are presented as native sensor-failure annotations.

---

## 1. 12-Scenario Core Validation Matrix

**Summary:** `12 / 12 PASS`, `0 FAIL`, `0 INCONCLUSIVE` — reproduced on 2026-12-05 against the current working tree; the run is deterministic (two consecutive runs produced identical output).

| # | Scenario | Channel(s) | Original Value (`std`) | Injected Value (`std`) | Perturbation Type & Magnitude | Detector Score / `tau_c` | Detection Outcome | Evidence State | Gate Decision | Recon Triggered | Reconstructed Estimate (Abs Err) | 90% Conformal Interval (Covered?) | Abstained | Verdict |
|---:|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Healthy sensor (baseline control) | `PS1` | `172.836` (`21.161`) | `172.836` (`21.161`) | `healthy` (`0.0σ`) | `0.0000` / `0.20` | `NOT_FLAGGED` | `PRESENT_AND_HEALTHY` | `OBSERVED` | No | — | — | No | **PASS** |
| 2 | Missing sensor (100% NaN dropout) | `PS1` | `172.836` (`21.161`) | `NaN` (`NaN`) | `missing` (100% NaN samples) | `0.9999` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.902` (`0.066`) | `[170.795, 175.009]` (**Yes**) | No | **PASS** |
| 3 | Positive bias (`+2.5σ`) | `PS1` | `172.836` (`21.161`) | `214.888` (`21.161`) | `positive_bias` (`+2.50σ`, `+42.052`) | `0.9950` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.843` (`0.006`) | `[170.736, 174.950]` (**Yes**) | No | **PASS** |
| 4 | Negative bias (`-2.5σ`) | `PS1` | `172.836` (`21.161`) | `130.784` (`21.161`) | `negative_bias` (`-2.50σ`, `-42.052`) | `0.9864` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.902` (`0.066`) | `[170.795, 175.009]` (**Yes**) | No | **PASS** |
| 5 | Drift (`+2.5σ` linear ramp) | `PS1` | `172.836` (`21.161`) | `193.862` (`22.595`) | `drift` (`0 -> +2.50σ` ramp) | `0.9846` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.902` (`0.066`) | `[170.795, 175.009]` (**Yes**) | No | **PASS** |
| 6 | Freeze (100% constant) | `PS1` | `172.836` (`21.161`) | `145.480` (`0.000`) | `freeze` (constant `145.480`) | `0.9633` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.843` (`0.006`) | `[170.736, 174.950]` (**Yes**) | No | **PASS** |
| 7 | Clipping (hard compressed `±2%` std) | `PS1` | `172.836` (`21.161`) | `188.407` (`0.306`) | `clipping` (`[188.057, 188.903]`) | `0.9324` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.843` (`0.006`) | `[170.736, 174.950]` (**Yes**) | No | **PASS** |
| 8 | Increased noise (`+2.5σ` Gaussian) | `PS1` | `172.836` (`21.161`) | `172.638` (`47.214`) | `noise` (additive `std=42.052`) | `0.9985` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.902` (`0.066`) | `[170.795, 175.009]` (**Yes**) | No | **PASS** |
| 9 | Intermittent failure (50% bursts) | `PS1` | `172.836` (`21.161`) | `173.860` (`20.552`) | `intermittent` (5 bursts, 50% NaN) | `0.9776` / `0.20` | `FAULT_DETECTED` | `PRESENT_AND_DEGRADED` | `DEGRADED` | Yes | `172.902` (`0.066`) | `[170.795, 175.009]` (**Yes**) | No | **PASS** |
| 10 | Multiple simultaneous faults | `PS1`, `TS2`, `FS1` | `PS1: 172.836`<br>`TS2: 60.294`<br>`FS1: 3.363` | `PS1: NaN`<br>`TS2: 79.426`<br>`FS1: 3.873` | `PS1` missing + `TS2` `+2.5σ` bias + `FS1` `+2.5σ` noise | `PS1: 0.9999/0.20`<br>`TS2: 0.9557/0.40`<br>`FS1: 0.9986/0.20` | `ALL_3_DETECTED`<br>(`0` FP on 11 peers) | `PS1: PRESENT_AND_DEGRADED`<br>`TS2: PRESENT_AND_QUARANTINED`<br>`FS1: PRESENT_AND_QUARANTINED` | `PS1: DEGRADED`<br>`TS2: ACCEPT`<br>`FS1: ACCEPT` | Yes (`3/3`) | `PS1: 172.325`<br>`TS2: 60.690`<br>`FS1: 3.358` | `PS1: [170.218, 174.433]` (Yes)<br>`TS2: [60.066, 61.314]` (Yes)<br>`FS1: [2.662, 4.054]` (Yes) | No | **PASS** |
| 11 | Insufficient sensor coverage | `PS1, PS2, PS3` (`11` missing) | `3/14` sensors (`1/5` modalities) | `11` channels absent | `insufficient_coverage` (`<8` sensors, `<3` modalities) | — (gated) | `INSUFFICIENT_COVERAGE`<br>(`0` false faults) | `INSUFFICIENT_EVIDENCE` (uploaded) / `MISSING_FROM_UPLOAD` | `n/a` (eligibility gate) | No | Withheld | Withheld | **Yes** | **PASS** |
| 12 | Sensor recovery & readmission | `TS2`, `PS5`, `FS1`, `TS3` | `4` held-out 16-cycle episodes | `2` genuine + `2` false-intermittent | Held-out sequential recovery episodes | Dwell-gated (`3` clean cycles) | `2/2` genuine readmitted; `2/2` false-intermittent blocked | Per-episode: `HEALTHY -> QUARANTINED -> RECOVERING -> HEALTHY` (genuine)<br>`HEALTHY -> QUARANTINED` (`PS5`, false-intermittent)<br>`HEALTHY -> QUARANTINED -> RECOVERING -> QUARANTINED` (`TS3`, false-intermittent) | `n/a` (per-cycle episode trace) | Active during quarantine | Verified per cycle | Active during quarantine | No | **PASS** |

**Reading the `Gate Decision` column.** `OBSERVED` means the channel passed the detector and its reported value is a direct measurement. `DEGRADED` and `ACCEPT` both permit reconstruction, but `DEGRADED` means the peer/reliability evidence supporting the estimate is weak, so the value is accepted **with reduced trust** — it must not be described as a clean `ACCEPT`. `n/a` marks scenarios where `EvidenceGate` is not evaluated (system-level eligibility abstention, or per-cycle episode tracing). Every `PS1` recovery in scenarios 2–9 is `DEGRADED`, not `ACCEPT`.

---

## 2. Scenario 12 — Detailed Held-Out Recovery Episode Traces

Each episode is a held-out `16`-cycle sequence (indices `0–15`). Transitions below are read directly from the `state_sequence` arrays recorded in `demo_matrix_results.json`:

| Episode ID | Target Sensor | Recovery Mode | Entered `QUARANTINED` | Entered `RECOVERING` | Final State | Verdict |
|---|---|---|---|---|---|---|
| `test_ep_05_TS2_genuine` | `TS2` | `genuine` | Yes (cycle `3`) | Yes (cycles `11–12`) | `HEALTHY` (readmitted at cycle `13`) | **PASS** |
| `test_ep_09_PS5_false_intermittent` | `PS5` | `false_intermittent` | Yes (cycle `3`) | **No — never entered `RECOVERING`** | `QUARANTINED` (held for all remaining `13` cycles) | **PASS** |
| `test_ep_14_FS1_genuine` | `FS1` | `genuine` | Yes (cycle `3`) | Yes (cycles `11–12`) | `HEALTHY` (readmitted at cycle `13`) | **PASS** |
| `test_ep_21_TS3_false_intermittent` | `TS3` | `false_intermittent` | Yes (cycle `3`) | Yes (cycles `9–10`) | `QUARANTINED` (reverted at cycle `11`) | **PASS** |

**Result:** `2 / 2` genuine faults readmitted after the `3`-clean-cycle dwell gate; `2 / 2` false-intermittent faults blocked from readmission.

Two distinct blocking mechanisms produce the same correct outcome, and the difference is worth stating precisely:

- **`PS5` never reaches `RECOVERING`.** Its false-intermittent perturbation never yields `3` consecutive clean cycles, so the dwell gate is never satisfied and the channel stays `QUARANTINED` from cycle `3` onward. There is no `RECOVERING` segment to revert from — the strictest possible handling.
- **`TS3` does reach `RECOVERING` (cycles `9–10`)** because three clean cycles do occur, and the next fault recurrence then reverts it to `QUARANTINED` at cycle `11`. This is the dwell gate working as designed: readmission is provisional until the dwell completes.

> **Correction (2026-12-05).** An earlier revision reported `PS5` entering `RECOVERING` at cycles `9–10` and reverting at cycle `11`, and `TS2` at cycles `10–11` with readmission at cycle `12`. Both were stale: against the current recovery logic `PS5` never enters `RECOVERING`, and `TS2`/`FS1` transition one cycle later than previously documented. The table above matches the current code and the committed `state_sequence` arrays.

---

## 3. Full `8 × 14` Raw-Waveform Sweep at Severity `2.5σ` (Honest Per-Sensor Disclosure)

To prevent cherry-picking `PS1`, all 8 fault families were swept across all 14 physical sensors on held-out cycle `384` using physically accurate raw waveform injection. **Every missed channel is disclosed below without omission:**

| Fault Family (`2.5σ`) | Old Mode 2 (Feature Hack) | Remediated Mode 2 (Raw Waveform) | Missed Sensors (Exact Score / Calibrated `tau_c` / Reason) |
|---|---:|---:|---|
| `missing` | `14 / 14` | **`14 / 14`** | None |
| `noise` | `13 / 14` | **`14 / 14`** | None (previously missed `VS1`) |
| `intermittent` | *Not in old UI* | **`14 / 14`** | None |
| `drift` | `9 / 14` | **`13 / 14`** | `VS1` (`score=0.181`, `tau=0.50`, `gate=OBSERVED`) |
| `freeze` | `13 / 14` | **`13 / 14`** | `PS4` (`score=0.000`, `tau=0.55`, **natively all-zero cycle `384`** — intentional zero-variance protection) |
| `clipping` | **`3 / 14`** | **`13 / 14`** | `PS4` (`score=0.000`, `tau=0.55`, **natively all-zero cycle `384`** — intentional zero-variance protection) |
| `positive_bias` | *Not in old UI* | **`11 / 14`** | `PS5` (`0.007 / 0.15`), `PS6` (`0.002 / 0.50`), `VS1` (`0.403 / 0.50` — enters `PRESENT_AND_SUSPECT` band) |
| `negative_bias` | *Not in old UI* | **`10 / 14`** | `TS1` (`0.065 / 0.15`), `TS2` (`0.315 / 0.40` — `PRESENT_AND_SUSPECT`), `TS3` (`0.024 / 0.10`), `TS4` (`0.123 / 0.15` — `PRESENT_AND_SUSPECT`) |

### Key Analytical Takeaways
1. **Waveform-level fault injection eliminated the Demo Lab's artificial detection failures (`DEF-001`):** `Clipping` rose from `3/14` to `13/14`, `Drift` rose from `9/14` to `13/14`, and `Noise` rose from `13/14` to `14/14` without altering a single model weight or threshold.
2. **Genuine model sensitivity boundaries remain visible and honest:** At `±2.5σ` on cycle `384`, low-contrast single-cycle shifts on `PS5`/`PS6`/`VS1` (positive bias), `TS1–TS4` (negative bias), and `VS1` (drift) fall below the frozen detector's high-precision thresholds (though `VS1` `+bias`, `TS2` `-bias`, and `TS4` `-bias` do cross the `[0.50 * tau_c, tau_c)` `PRESENT_AND_SUSPECT` threshold). On `PS4` zero-pressure cycles (`1,238 / 2,205`), `freeze` and `clipping` are physically indistinguishable from the native zero waveform and are explicitly explained in the UI.
