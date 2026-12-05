# Remaining Issues Register — VEYRA Final Submission

**Date:** 2026-12-04  
**Classification:** Strictly grounded in reproducible execution & code inspection after Phase 0–9 remediation.

---

## CRITICAL / HIGH
- **None.** All P0–P1 engineering blockers and identified scientific/pipeline defects (`DEFECT-A1`, `DEFECT-A2`, `DEFECT-E1`, `DEFECT-B1`, `DEFECT-B2`, plus `pandas 3.1.2` datetime normalization and `registry.py` fragmentation warning) have been resolved and verified.

## MEDIUM
1. **Finite-Sample Conformal Undercoverage on `5 / 14` Channels:**
   - On held-out `test_df`, empirical conformal coverage is below `90%` on `PS2 (0.882)`, `EPS1 (0.841)`, `FS2 (0.869)`, `TS2 (0.857)`, and `VS1 (0.667)`. Preserved intentionally without tuning on `test_df`; disclosed in `Model Validation`, `FINAL_SCIENTIFIC_VALIDATION.md`, and `SCIENTIFIC_LIMITATIONS.md`.
2. **Coordinated Unflagged Multi-Peer Regime Swaps (`DEFECT-C1` Boundary):**
   - Swapping 7 unflagged peers (`PS2..PS6, EPS1, FS1`) coherently between valid operating cycles shifts both `y_primary` (`158.76`) and `y_cross_modal` (`158.28`) together against `180.87 bar` ground truth while `flagged_peers == []`. Explicitly bounded and documented rather than masked by brittle heuristics.
3. **Accumulator Diagnosis Accuracy & Freeze/Low-Contrast Recall:**
   - Downstream `accumulator` accuracy on `test_df` is `0.4638` (`0.4742` non-abstained, `abstain_rate = 0.1570`); frozen-fault recall is `0.5596`, and `VS1` detection F1 is `0.6914` (`0` same-modality peers).

## LOW
1. **Legacy Pre-UI-Transformation Browser Script Selectors:**
   - `scripts/run_final_competition_browser_verification.mjs` passes `18/21` checks (`0` console errors, `all_5_viewports_clean: true`), failing 3 checks only because its assertions still reference pre-UI-transformation canvas color (`#0B111E` vs updated `#0B101B` `rgb(11, 16, 27)`) and legacy DOM headings. All active workstation UI & responsive checks pass `10/10` in `scripts/run_ui_transformation_browser_qa.mjs`.
2. **Benign Runtime/NumPy Warnings During All-NaN & Summary Imputation Tests:**
   - Tests intentionally injecting 100%-NaN rows trigger expected NumPy `Mean of empty slice` / `All-NaN slice` warnings and scikit-learn `SimpleImputer` constant-feature warnings without affecting outputs.
3. **Working Tree Uncommitted State (`STAGED_COUNT=0`):**
   - Changes across Phases P34–P35 and Final Master Remediation remain unstaged/uncommitted awaiting explicit human review and Git commit authorization.

## DEFERRED (Out of Competition Prototype Scope)
1. **Production Safety Certification (`D009`):** Formal IEC 61508 / ISO 13849 certification for closed-loop industrial actuation.
2. **Natural Factory Fault Validation:** Evaluation on an independent hydraulic test rig or logged natural sensor fault ground truth (zero fabrication on UCI ID `447`, `D004`).
3. **Dynamic Online Conformal Recalibration:** Adaptive conformal quantile updates under non-stationary plant regimes (`deferred` beyond frozen competition model).
