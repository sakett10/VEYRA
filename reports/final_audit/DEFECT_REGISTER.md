# VEYRA Final Audit Defect Register

**Audit Date:** 2026-12-04  
**Audit Scope:** Full-system verification of `VEYRA` (`main` @ `a723b28`) following P34.2 & P35.

---

## 1. Active Defects Discovered & Remediated in This Audit

| Defect ID | Severity | Component / File | Root Cause | User / Scientific Impact | Status | Verification Evidence |
|---|---|---|---|---|---|---|
| **DEF-001** | **Critical** | `dashboard/views/demonstration_lab.py` (Mode 2 Controlled Fault Scenarios) | Mode 2 mutated only 1–2 summary feature columns directly (`{ch}_mean` or `{ch}_std`), creating physically impossible feature combinations (`mean > max` on Drift; unchanged `min`, `diff1_std`, `half_delta` on Clipping; unchanged `diff1_std`, `iqr`, `min`, `max` on Noise; `half_delta != 0` with `min == max` on Freeze). | During live demos, `Clipping` failed on `11/14` sensors (`3/14` detected, `PS1` scored `0.000`), `Drift` failed on `5/14` sensors (`9/14` detected, `PS1` scored `0.000`), and `Noise` failed on `VS1` (`13/14`), falsely making the frozen `RA-EGCR` detector look broken. | **RESOLVED** | `load_single_raw_cycle_waveform()` + `apply_controlled_demo_fault()` perturb the actual held-out raw UCI waveform and re-summarize through `summarize_uci_matrix_to_features()` + `extract_missingness_features()`. Detection improved to `Clipping 13/14`, `Drift 13/14`, `Noise 14/14`, `Missing 14/14`, `Intermittent 14/14` (`tests/test_final_audit_demo_lab.py`, `reports/final_audit/demo_matrix_results.json`, live Chrome CDP `15_demo_lab_mode2_fault_scenario.png`). |
| **DEF-002** | **High** | `dashboard/views/demonstration_lab.py` (Mode 2 Telemetry & Gate Handling) | Mode 2 displayed `reconstructed_means[lab_ch]` unconditionally even when `gate_decisions[lab_ch] == "REJECT"`, and omitted the detector score, calibrated threshold `tau_c`, and 7-state `evidence_state` from the UI. | Violated VEYRA's core evidence-gated abstention contract (`AGENTS.md` §6) and prevented judges from seeing why a fault was flagged, marked suspect, or abstained. | **RESOLVED** | Mode 2 now withholds reconstructed values on `REJECT` (`Abstained (REJECT)`), renders a 4th KPI card `Detector Score / Threshold` with live `evidence_state`, shows exact perturbation metadata (`raw UCI waveform`, original vs. injected `std`), displays `PS4` native-zero context when applicable, and reports `(Covered)` / `(Not Covered)` against the 90% conformal interval (`15_demo_lab_mode2_fault_scenario.png`). |
| **DEF-003** | **High** | `dashboard/views/demonstration_lab.py` (Mode 1 Guided 10-Step Walkthrough) | Mode 1 sliced the 16-cycle recovery episode via `ep_sub.iloc[: max(step_num, 2)]`. Because fault onset is at cycle `3` and readmission is at cycle `12`, Steps 2–3 showed only `HEALTHY` baseline cycles (`0..2`) while narrating fault injection/detection, and Step 10 stopped at cycle `9` (`QUARANTINED`) while narrating `HEALTHY` readmission. | Direct visual contradiction between live chart state and narration during the flagship 3-minute hackathon walkthrough. | **RESOLVED** | Replaced naive slice with `WALKTHROUGH_PREFIX_LEN = {1:3, 2:4, 3:5, 4:6, 5:7, 6:8, 7:9, 8:10, 9:12, 10:16}` and displayed live cycle number, state (`HEALTHY`/`QUARANTINED`/`RECOVERING`), and detector score in each step banner (`tests/test_final_audit_demo_lab.py`, live Chrome CDP `14_demo_lab_mode1_step3.png`). |
| **DEF-004** | **Low** | `dashboard/views/demonstration_lab.py:84` | Dead `orig_val` initialization immediately overwritten by the next assignment in Mode 2. | Minor code-hygiene defect. | **RESOLVED** | Removed redundant initialization; verified `ruff check` returns `0` errors. |

---

## 2. Non-Defect Scientific Limitations (Explicitly Tracked, Not Hidden)

These items are **not implementation bugs** — they are empirical boundaries of the frozen `RA-EGCR` research prototype and must be disclosed honestly during evaluation:

| ID | Category | Empirical Observation | Handling / Disclosure |
|---|---|---|---|
| **LIM-001** | Detector Sensitivity (`±2.5σ`) | On held-out cycle `384`, the frozen detector misses `positive_bias` on `PS5`, `PS6`, `VS1` (`11/14`), `negative_bias` on `TS1–TS4` (`10/14`), and `drift` on `VS1` (`13/14`), although `VS1` `+bias`, `TS2` `-bias`, and `TS4` `-bias` reach `PRESENT_AND_SUSPECT`. | Disclosed in `DEMONSTRATION_MATRIX.md` and `FINAL_RELEASE_VERDICT.md`; frozen model intentionally not tuned on `test_df`. |
| **LIM-002** | Per-Sensor Conformal Coverage | `5/14` channels fall below `90%` individual empirical coverage on `test_df` (`VS1 0.6667`, `EPS1 0.8409`, `TS2 0.8571`, `FS2 0.8689`, `PS2 0.8824`). | Dynamically loaded and displayed on the `Model validation` page (`dashboard/views/model_validation.py`) and disclosed in `README.md` / `docs/submission/`. |
| **LIM-003** | `PS4` Native Zero-Variance Cycles | `1,238 / 2,205` cycles have natively all-zero `PS4` readings (`std == 0.0`). On these cycles, synthetic `freeze` and `clipping` are physically identical to the native zero waveform. | Preserved intentionally to avoid false flatline alarms; explicitly surfaced as a UI note in Demo Lab Mode 2 when `PS4` is natively zero. |
| **LIM-004** | Synthetic Fault Domain Gap | UCI Hydraulic ID 447 provides native equipment-condition labels only; sensor faults are synthetically generated. | Explicitly labeled throughout code, UI (`SYNTHETIC FAULT INJECTION DEMONSTRATION`), and submission documentation. |
| **LIM-005** | Repository Commit State | Working tree has uncommitted changes from P34/P34.2/P35 and this final audit on `main` (`a723b28`). | Intentionally left unstaged/uncommitted pending explicit user approval per `AGENTS.md` §8. |
