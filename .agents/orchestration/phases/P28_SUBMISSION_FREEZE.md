# P28: Independent Audit & Submission Freeze Report

**Phase:** `P28`  
**Date:** 2026-12-01  
**Baseline Reference:** `HEAD a723b28` (no commits or pushes)  
**Final Verdict:** **`CONDITIONAL PASS`**

---

## 1. Verification Summary (Post-Final Edit)

| Check | Command | Result |
| :--- | :--- | :---: |
| **Full `pytest` suite** | `python -m pytest -q` | **`72 passed in 304.47s`** |
| **`ruff` lint check** | `python -m ruff check src/veyra/ra_egcr src/veyra/intelligence scripts/run_p25_evaluation.py scripts/run_p26_evaluation.py scripts/run_p27_demo_scenario.py tests/test_p25_intelligence.py tests/test_p26_intelligence.py dashboard/app.py` | **`All checks passed!`** |
| **Patch hygiene** | `git diff --check` | **`PASS` (exit `0`)** |
| **Preserved SHA-256 hashes (`5/5`)** | `Get-FileHash -Algorithm SHA256 ...` | **`5/5 MATCH`** |
| **Independent QA Audit** | `qa-auditor` static & artifact audit of P24–P27 | **Complete** |

---

## 2. QA Remediation & Post-Audit Improvements
Following the independent `qa-auditor` review of P24–P27:
1. **Forensic Provenance Alignment:** Fixed `build_forensic_decision_traces()` (`src/veyra/intelligence/provenance.py`) and Stage 4/8 (`scripts/run_p27_demo_scenario.py`) so `reconstructed_value` matches `selected_reconstruction_expert`.
2. **Adaptive Expert Selector Calibration:** Fixed `AdaptiveReconstructionSystem` (`src/veyra/intelligence/adaptive_experts.py`) and calibrated it in `dashboard/app.py`; `Adaptive_Selector` improved on `test_df` from `0.05899` -> **`0.03143` norm MAE** and `0.8879` -> **`0.9299` coverage** (matching `RA_EGCR` `0.02899` / `0.9291` and beating `CrossModal_Expert` `0.03416`, `Statistical_Expert` `0.09118`, `Temporal_Expert` `0.09035`, `Median_Baseline` `0.62315`).
3. **Evidence Acquisition Integrity:** Removed ground-truth `candidate_values_df=orig_r` from `acq.recommend()` in `scripts/run_p26_evaluation.py` (`ActiveAcquisition` still reduces `PS1` MAE by `35.3%` vs `Random` at `k = 1`).
4. **Joint Reasoning Scenario Filter:** Fixed `ts2_drift_no_equip_temp_deg` in `scripts/run_p25_evaluation.py` to filter all 4 optimal equipment targets (`opt_h`, `n = 11`).

---

## 3. Honest Unresolved Issues & Limitations (Why `CONDITIONAL PASS`)
1. **Adversarial Freeze & Clipping Blind Spots (`p26_adversarial_benchmark.csv`):** `sensor_freeze_TS1` (`recall = 0.0230`) and `sensor_clipping_PS1` (`recall = 0.0000`) remain missed when cycle `mean` is plausible because healthy cycles can exhibit low variance under steady-state rig operation.
2. **Per-Sensor Under-Coverage (`p23_8_sensor_coverage_comparison.csv`):** While overall mean sensor coverage is `0.9291` (`Adaptive_Selector = 0.9299`), `EPS1` (`0.8043`), `FS2` (`0.8730`), `PS2` (`0.8684`), and `VS1` (`0.8667`) remain below `0.90`.
3. **`TS2` Drift Confounding on Optimal Equipment (`p25_joint_reasoning.csv`):** On `ts2_drift_no_equip_temp_deg` (`n = 11`), `TS2` `+2.5*sigma` drift causes `0.0769` neighboring `FAR` / `equip_target_acc = 0.8182`, yielding `0.0000` exact match for `HEALTHY_EQUIP_FAULTY_SENSOR`.
4. **Conformal Width Floor in Evidence Acquisition:** When `s_hat` hits the `0.05 * sigma` floor, `ActiveEvidenceAcquisitionEngine` reports `0.0%` width reduction and falls back to physical modality tie-breaking.
5. **Synthetic & Non-Industrial Scope:** All sensor faults are synthetically generated; real-world industrial deployment and live Chrome DevTools rendering (`DevToolsActivePort` unavailable) have not been executed.

---

## 4. Reproducible Execution & Submission Readiness
- **Install & Test:** `python -m pytest -q` (`72 passed`).
- **Launch Dashboard:** `streamlit run dashboard/app.py`.
- **Reproduce End-to-End Demo:** `python scripts/run_p27_demo_scenario.py`.
- **Governance:** No commits or pushes performed; `P28` concludes the authorised architecture programme.
