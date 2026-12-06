# VEYRA Results & Explanation Consistency Refinement Report

**Date:** 2026-12-05
**Scope:** Narrowly scoped refinement of `Results & Explanation` (`dashboard/views/results_explanation.py`) and per-sensor explanation formatting (`src/veyra/product/explanations.py`)
**Scientific Core Confirmation:** No model weights, training pipelines, anomaly thresholds, conformal calibration, `EvidenceGate`, `SequentialRecoveryMonitor`, benchmark splits, or raw datasets were modified. Only `src/veyra/product/explanations.py` (presentation/justification formatting) was modified under `src/veyra/`.

---

## 1. Issues Discovered & Root Causes

### Issue 1: Sensor Status Contradictions (`Flagged Fault (Quarantined)` vs `ACCEPT (Verified)` vs `Recovery state: HEALTHY`)
- **Root Cause:**
  - `dashboard/views/results_explanation.py` previously combined single-cycle fault detection with quarantine (`"Flagged Fault (Quarantined)"`) and labeled `EvidenceGate` `ACCEPT` as `"ACCEPT (Verified)"`, making it appear as though the physical sensor itself was verified or recovered when a cross-sensor reconstruction was accepted.
  - Meanwhile, `SequentialRecoveryMonitor` (`src/veyra/ra_egcr/pipeline.py`) updates `recovery_states` using `detector_probs` (`anomaly_score`), whereas `_apply_std_plausibility_guard` can set `detector_masks[ch] = 1` without raising `detector_probs` above the quarantine threshold, or single-cycle runs can report `recovery_state = "HEALTHY"` alongside a flagged mask.
- **Resolution:**
  - Separated **Detection Status** (`Flagged Fault`, `Degraded Fault`, `Suspect Warning`, `Normal (Consistent)`), **Operational Trust** (`Restricted (Quarantined)`, `Restricted (Degraded)`, `Caution (Suspect)`, `Untrusted (Withheld)`, `Trusted (Observed)`, `Unavailable`), **EvidenceGate Decision** (`ACCEPT (Cross-Sensor Estimate Permitted)`, `DEGRADED (Cross-Sensor Estimate — Reduced Trust)`, `REJECT (Cross-Sensor Estimate Withheld)`, `OBSERVED (Direct — No Recon Needed)`, `UNAVAILABLE (Skipped)`), and **Recovery State** (raw `e.recovery_state`, unmodified).
  - Decision cards explicitly state when an accepted reconstruction is used downstream without proving physical sensor recovery, and explicitly note when `recovery_state == "HEALTHY"` co-occurs with `PRESENT_AND_QUARANTINED` due to single-cycle detector/plausibility flagging.

### Issue 2: Reliability Score (`1.00`) Displayed as `High Trust (1.00)` on Quarantined Sensors
- **Root Cause:**
  - In `src/veyra/ra_egcr/pipeline.py`, `reliability_scores` is computed via `score_observed(...)` for unflagged sensors and `score_reconstructed(...)` for flagged sensors. For a flagged sensor whose cross-sensor reconstruction passes `EvidenceGate`, `reliability_score = 1.00` represents the **post-reconstruction downstream diagnosis weight**, not operational trust in the physical sensor.
  - `_reliability_label` in `results_explanation.py` previously formatted any `rel >= 0.75` as `"High Trust (1.00)"`, contradicting `Quarantined`.
- **Resolution:**
  - Preserved the exact numeric `reliability_estimate` without modifying the score.
  - Split the display into `Operational Trust` (`Restricted (Quarantined)` for quarantined sensors, never `High Trust`) and `Raw Reliability Weight` (`1.000 (Post-recon weight)` vs `1.000 (Observed weight)` vs `1.000 (Withheld / fallback)`), with a plain-English explanation in the `Metric Guide`.

### Issue 3: Dimensionally Misleading Threshold Explanations
- **Root Cause:**
  - `src/veyra/product/explanations.py` previously formatted sequential quarantine holdover justifications as:
    `"{ch} ({mod}) observed at {orig_val:.3f} {unit} is below single-cycle fault threshold ({det_thresh:.3f})..."`
    which juxtaposed the physical measurement (e.g., `10.203 bar`) against the unitless `[0, 1]` ML detector probability threshold (`0.550`).
  - Additionally, plausibility-guard triggers (`is_faulty=True` with `p_fault < det_thresh`) were previously formatted with `detector score={p_fault:.3f} >= threshold={det_thresh:.3f}`.
- **Resolution:**
  - Updated `src/veyra/product/explanations.py` so physical observations (`{orig_val:.3f} {unit}`) are never compared against `det_thresh`; instead, the justification explicitly compares `detector anomaly score {p_fault:.3f}` against `single-cycle fault threshold {det_thresh:.3f}` and distinguishes plausibility-guard triggers when `p_fault < det_thresh`.

### Issue 4: Provenance Clarity (`OBSERVED`, `RECONSTRUCTED`, `INFERRED`, `REJECTED`, `UNAVAILABLE`, `MEDIAN FALLBACK`)
- **Resolution:**
  - Preserved strict provenance separation across the table, decision cards, KPI summary, and JSON/CSV exports (`explanations_to_json`, `explanations_to_csv`, `multi_cycle_summary_to_json`, `multi_cycle_summary_to_csv`).
  - `MEDIAN FALLBACK` is never presented as a reconstruction; `REJECTED` estimates are withheld and distinguished from `UNAVAILABLE (not in input)` / `UNAVAILABLE (insufficient evidence)`; holdover estimates during `RECOVERING` are labeled `INFERRED (Holdover: ...)`.

---

## 2. Files Modified

- `src/veyra/product/explanations.py` — Corrected threshold comparison phrasing and plausibility-guard / post-reconstruction justification wording.
- `dashboard/views/results_explanation.py` — Separated `Detection Status`, `Operational Trust`, `Raw Reliability Weight`, `Recovery State`, `Reconstruction Status`, `Uncertainty`, and `EvidenceGate Decision` in the table, decision cards, and `Metric Guide`.
- `tests/test_ux_simplification.py` — Updated column assertions and added `test_results_consistency_formatting_all_six_scenarios` covering all 6 required regression cases.
- `reports/final_submission/RESULTS_CONSISTENCY_REFINEMENT.md` — This report.

---

## 3. Exact Tests Executed & Results

| Check | Command | Result |
|---|---|---|
| Ruff Lint (modified files) | `.\.venv\Scripts\ruff.exe check --ignore E501 dashboard\views\results_explanation.py src\veyra\product\explanations.py tests\test_ux_simplification.py` | **Passed** (`All checks passed!`) |
| Targeted UX & Regression Suite | `.\.venv\Scripts\python.exe -m pytest -q tests/test_ux_simplification.py` | **Passed** (`3 passed` in `7.52s`) |
| Deterministic 3-Min Demo | `.\.venv\Scripts\python.exe scripts/run_deterministic_3min_demo.py` | **Passed** (exit code `0`) |
| Live Browser QA (5 viewports) | `node scripts/run_ui_transformation_browser_qa.mjs` (`1600x1000`, `1366x768`, `1024x768`, `768x1024`, `390x844`) | **Passed** (`10/10 checks across 5 viewports`, `0` console/page/network errors) |
| Full Pytest Suite | `.\.venv\Scripts\python.exe -m pytest -q` | **Passed** (`171 passed` in `431.38s`, `0` failures, `0` skipped) |
| Git Hygiene | `git diff --cached --name-only` & `git diff --check` | **Passed** (`STAGED_COUNT=0`, `git diff --check` exit code `0`) |

---

## 4. Unresolved Contradictions / Notes

- None introduced by the UI/explanation layer. The underlying co-occurrence of `detector_masks[ch] == 1` (e.g., from `_apply_std_plausibility_guard`) with `recovery_state == "HEALTHY"` (when `detector_probs[ch]` stays below the sequential quarantine threshold) is an intentional property of the frozen pipeline's separate single-cycle plausibility guard and probability-driven `SequentialRecoveryMonitor`; the UI now surfaces both fields transparently with an explicit explanatory note rather than hiding or altering either state.
