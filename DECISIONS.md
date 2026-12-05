# VEYRA Engineering Decisions

This file records decisions and their rationale. New evidence may justify revisiting a decision.

## D001 - Project Name

Decision: Use VEYRA as the working project name.

Status: Provisional. Trademark, domain and repository-name availability have not been checked.

## D002 - Initial Application Domain

Decision: Industrial condition monitoring using hydraulic-system measurements.

Rationale: Provides multiple physical sensor channels and equipment-condition information.

## D003 - Candidate Dataset

Decision: Investigate the UCI Condition Monitoring of Hydraulic Systems dataset.

Status: Candidate only. Final selection depends on schema, licence, data quality and experimental suitability.

## D004 - Synthetic Sensor Failures

Decision: Inject controlled sensor failures for evaluation if the selected dataset does not contain suitable natural sensor-failure labels.

Rationale: Allows reproducible testing of missing, frozen, noisy, drifting and corrupted measurements.

Constraint: Synthetic failures must always be identified as synthetic.

## D005 - Separate Sensor Health from Equipment Health

Decision: Model sensor integrity and equipment condition as distinct prediction problems.

Rationale: A malfunctioning sensor does not necessarily indicate equipment degradation, and equipment degradation can occur while sensors remain healthy.

## D006 - Provenance

Decision: Every reconstructed value must be explicitly identified as inferred rather than directly observed.

## D007 - Uncertainty

Decision: Reconstruction must include uncertainty evaluation and an abstention mechanism for insufficient evidence.

## D008 - Recovery

Decision: Returning sensors must pass a validation or quarantine stage before being trusted again.

## D009 - Deployment Scope

Decision: Build a local hackathon prototype, not a production-certified safety system.

## D010 - Agent Governance

Decision: Use specialised agents with bounded responsibilities, shared instructions, persistent task state, independent QA and controlled integration.

## D011 - Validated Primary Dataset (UCI Hydraulic Systems, ID 447)

Decision: Adopt the UCI Condition Monitoring of Hydraulic Systems dataset (UCI ID `447`, DOI `10.24432/C5CW21`, Licence `CC BY 4.0`) as VEYRA's validated primary benchmark dataset (`reports/data/uci_hydraulic_validation_report.md`, `docs/data/uci_hydraulic_schema.md`).

Rationale: Exhaustive structural and numeric validation confirmed `2,205` unique `60 s` cycles across `17` raw channels (`43,680` attributes/cycle; `96,314,400` finite `float64` values with `0` NaN, `0` Inf, and `0` missing tokens) and a nested chronological `profile.txt` structure (`2,205 × 5` integers).

Constraint: `profile.txt` provides native equipment-condition labels and a stability flag only. Consistent with `D004` and `D005`, synthetic sensor-fault labels are not native dataset labels and must always be explicitly identified as synthetic.

## D012 - Exclude Virtual Channels (CE, CP, SE) from Primary Sensor-Integrity Benchmark

Decision: Exclude the three derived/virtual channels `CE` (`<- TS3, TS4, Tamb`), `CP` (`<- TS3, TS4, FS2`), and `SE` (`<- EPS1, FS1, PS2`) from VEYRA's primary `14`-physical-channel sensor-integrity benchmark (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`), as documented in `docs/data/virtual_sensor_dependency_audit.md`.

Rationale: Retaining virtual channels alongside physical channels during synthetic sensor-fault injection or reconstruction introduces circularity and feature/target leakage. Exact closed-form formulas, fluid constants, `Tamb` (absent from the published dataset), and multi-rate resampling/gating rules remain unresolved, preventing faithful recomputation under synthetic faults.

Constraint: Any future auxiliary or downstream use of `CE`, `CP`, or `SE` must explicitly preserve derived-channel provenance (`D006`).

## D013 - Leakage-Safe Regime-Group Split Strategy (T006)

Decision: Adopt a grouped holdout over `39` contiguous operating-regime groups (`36` sweep groups `SW` + `3` cooler-settling episodes `CS`, `1,500` train / `357` val / `348` test cycles) with a `±3`-cycle train-side boundary purge (`81` cycles flagged, not deleted), holdout `edge` flag (`81` cycles), an inner `4`-fold grouped CV over the `20` train sweep groups, two independent sensitivity assignments (`A2`, `A3`), and a descriptive leave-one-cooler-block-out stress test, as documented in `docs/data/leakage_safe_split_strategy.md`.

Rationale: Random cycle-level splitting exposes `99.1%` of holdout cycles within `±3` cycles of training due to adjacent-cycle thermal and hydraulic dependence; pure chronological splitting confounds cooler level with time and drops entire factor levels from splits. Regime-group holdout preserves all `3` cooler, `4` accumulator, `3` pump, and `4` valve levels in every split while keeping all `194` 4-condition runs and `39` regime groups undivided and retaining all `756` `stable=1` cycles.

Constraint: No processed data or split manifest is generated under `T006` (deferred to `T008`). Native equipment-condition labels and synthetic sensor-fault labels remain strictly separated (`D004`, `D005`).

## Pending Decisions

- Exact multi-rate sampling alignment and feature representation for the `14` physical benchmark channels.
- Split manifest generation (`T008`) implementing `D013`.
- Synthetic sensor-failure specification (`T007`).
- Model families and reconstruction approach.
- Uncertainty calibration method.
- Dashboard framework.
- Final Antigravity automation mechanism.
- **P32 Sensor Evidence & Incomplete Upload Policy:** Un-uploaded physical channels are classified as `MISSING_FROM_UPLOAD` (reliability unavailable, never counted as active sensor faults), malformed uploaded channels as `PRESENT_BUT_INVALID`, and uploads with `< 8` physical channels (`min_healthy_sensors = 8`) trigger `INSUFFICIENT_SENSOR_COVERAGE` abstention (`build_insufficient_coverage_assessment`) instead of running `RAEGCRPipeline` on NaN-padded columns. `n_non_finite_values` is computed strictly over uploaded channels.
- **P34 Modality-Aware Coverage & Explicit Light Theme Policy:** Multisensor coverage eligibility (`src/veyra/product/eligibility.py`) requires BOTH `>= 8` valid physical sensors AND `>= 3` distinct physical modalities (`6,419 / 16,384` combinations eligible). Duplicate user sensor mappings are rejected as validation errors. Dashboard enforces `.streamlit/config.toml` `[theme] base="light"` to prevent dark-mode contrast regressions.

## D014 - Separated Detection and Reconstruction Evaluation Protocol (P34.2-A)

Decision: Evaluate reconstruction accuracy strictly on clean, explicitly defined target populations—**Detected TP** (`y_true = 1 & y_pred = 1`, `0` false negatives) and **Oracle-Masked** (`y_true = 1` with known target masked)—using paired `parent_cycle_index` cluster bootstrap 95% CIs (with `group_id` sensitivity) over shared masks, while reporting Selective Gated TP, Symmetric End-to-End, and FP Perturbation separately (`src/veyra/ra_egcr/evaluation.py`).

Rationale: Including un-reconstructed false negatives (`n = 76`) in `RA-EGCR` reconstruction error while comparing against `CrossSensorRidge` on its own mask contaminated the P34 headline (`0.0603` vs `0.0679`). Separating populations preserves historical `reports/p34/` unchanged while publishing verified clean metrics in `reports/p34_2/`.

## D015 - Threshold-Relative `PRESENT_AND_SUSPECT` Evidence Band (P34.2-B)

Decision: Define `PRESENT_AND_SUSPECT` on the per-sensor threshold-relative interval `[0.50 * tau_c, tau_c)` using calibrated `RAEGCRResult.detector_thresholds` (plus sequential `RECOVERING`/`SUSPECT` probation), replacing the hardcoded `0.30` lower bound (`src/veyra/product/explanations.py`).

Rationale: Nine of fourteen sensors have calibrated F1 decision thresholds `< 0.30` (`0.10`–`0.25`), making `not is_faulty and score >= 0.30` mathematically unreachable. Scaling the suspect band to `0.50 * tau_c` ensures `0 < 0.50 * tau_c < tau_c < 1` for every sensor and guarantees mutually exclusive, exhaustive 7-state classification.

## D016 - Score Calibration Terminology & Signature-Keyed Stale Export Guards (P34.2-C / P34.2-D)

Decision: Label `ConsistencyAwareDetector` outputs strictly as uncalibrated `"detector anomaly scores"` (`[0, 1]`), reliability outputs as `"heuristic reliability scores"` (`[0, 1]`), unlabelled raw UCI alerts as `"observed alert rates"` (explicitly separating held-out `test` from full `2,205`-cycle counts), and require exact `source_signature` equality (`is_analysis_current` / `guard_export_freshness`) before rendering or exporting analysis results in the dashboard (`dashboard/state.py`).

Rationale: Prevents conflating uncalibrated tree outputs or in-sample unlabelled alerts with calibrated probabilities or verified false-alarm rates, and prevents exporting stale analysis artifacts after Step 1/Step 2 dataset, mapping, or policy changes.

## D017 - P35 Pre-Submission Freeze & Zero-Behavior-Change Vectorization Policy

Decision: Preserve the frozen, audited P34.2 `RA-EGCR` model and split-conformal calibration untouched prior to the December 6, 2026 hackathon deadline (disclosing `5/14` undercovered sensors and `38/42` small `val` cells rather than tuning on `test_df`), and restrict P35 code changes strictly to verified zero-behavior-change algorithmic optimizations (`PROB-003` provenance NumPy vectorization + monotonic cursors, `PROB-004` single-pass UCI quantile summarization) and documentation alignment (`README.md`, `EXPERIMENT_LOG.md`, `docs/submission/*.md`).

Rationale: Late-stage model recalibration carries high test-leakage and regression risk with low judging upside, whereas eliminating the `72.8%` `.loc` provenance bottleneck (`6.68×` speedup) and resolving stale submission documentation directly maximize technical quality, reproducibility, and judge comprehension with zero scientific compromise.

## D018 - Final Competition UX Consolidation & Dark Navy Industrial Workstation Theme

Decision: Freeze all scientific model artifacts and thresholds (`D017`), transition `.streamlit/config.toml` (`base = "dark"`), `dashboard/theme.py`, and `dashboard/charts.py` to a high-contrast dark navy/charcoal industrial workstation palette (`#0B111E` canvas, `#131C2E` surface, `#EBF1F8` foreground, `#4C8DFF` primary accent, `#2ECC8F` / `#F5A623` / `#F45B69` status tones), and consolidate the dashboard into 5 purpose-driven sections: `Overview`, `Sensor Intelligence`, `Recovery Studio`, `Model Validation`, and `Evidence & Audit`, while hardening ingestion against duplicate-column collisions and invalid config parameters.

Rationale: Supersedes the P34 temporary light-theme workaround now that explicit dark CSS + dark Plotly styling are applied uniformly; makes VEYRA's evidence flow (status -> 14-sensor deep dive -> 9-step Recovery Studio -> scientific benchmarks -> forensic decision timeline & guarded exports) immediately legible to technical judges with zero alteration to underlying scientific guarantees.

## D019 - Industrial Graphite-Navy Design System, Execution-State Lifecycle & Wrapped Evidence Grids

Decision: Refine the dark workstation system (`VEYRA_DESIGN_SYSTEM.md`) into a graphite-navy industrial surface (`#0B101B` canvas, `#121926` surface, `#6366F1` restrained indigo accent, icon-prefixed semantic pills `✓`/`!`/`✕`/`◆`/`○`), introduce explicit session execution-state tracking (`Ready` / `Running` / `Completed` / `Rejected` / `Failed` via `get_execution_state` in `dashboard/state.py`), add direct `EvidenceGate = REJECT` multi-sensor outage simulation inside `Recovery Studio` (`STEP A`–`STEP E`), and render critical justification and ground-truth distinction disclosures as wrapped responsive HTML grids (`.veyra-audit-row`, `.veyra-gt-row`) rather than fixed-width Glide dataframe cells.

Rationale: Prevents single-line table truncation of safety caveats (`UNAVAILABLE` field ground truth and per-step causal justification), ensures semantic state badges remain accessible without relying solely on color, and makes pipeline execution states (`Ready`, `Completed`, `Rejected`, `Failed`) unambiguous across all 5 workspaces without changing any `RA-EGCR` scientific parameter.

## D020 - Final Engineering Remediation & Integrity Hardening (`DEFECT-A1/A2/E1/B1/C1/B2`)

Decision: Without retraining models or retuning conformal quantiles/thresholds on `test_df`, remediate five verified engineering & pipeline-isolation gaps and reconcile `EvidenceGate` donor assumptions:
1. `DEFECT-A1` (`src/veyra/product/ingestion/registry.py`): Recognize textual missing tokens (`nan`, `na`, `null`, `none`, `inf`, etc.) inside headerless UCI channel `.txt` uploads instead of misrouting them via `isalpha()` into the scalar TXT adapter.
2. `DEFECT-A2` (`src/veyra/product/ingestion/*`, `src/veyra/ra_egcr/pipeline.py`): Propagate explicit `14×4 = 56` sample-level missingness features alongside the `98` physical summary statistics (`154` features -> expanded cleanly to `182` via `_prepare_detector_df`), fix `pandas 3.1.2` datetime `.dt.total_seconds()` compatibility, and restore held-out `missing_interval` / `missing_random` product ingestion recall to `1.0000` / `0.9905`.
3. `DEFECT-E1` (`src/veyra/ra_egcr/pipeline.py`, `src/veyra/product/explanations.py`): Separate `gated_fused_means` & `median_fallback_mask` from dense `fused_means`, withhold `uncertainty_*` bounds whenever `EvidenceGate` returns `REJECT` (`NONE_REJECTED`), block `DecisionState.SUPPORTED` when `median_fallback_mask.any()` (or `< 8` usable channels / `< 3` modalities), and fix UI `"REJECT"` label mismatches.
4. `DEFECT-B1` (`src/veyra/ra_egcr/pipeline.py`, `recovery.py`, `dashboard/state.py`): Execute `RAEGCRPipeline.run_sequence()` across multi-cycle inputs, isolate holdover `QUARANTINED`/`MISSING`/`RECOVERING` rows causally so returning/unflagged sensors cannot poison healthy peers (`ep_05` verified), clamp EWMA during quarantined holdover & exclude `gate_rejected` cycles from EWMA lag, and break mutual cold-start deadlocks strictly after outage clearance while keeping holdover masking active for diagnosis.
5. `DEFECT-C1` & `DEFECT-B2` (`explanations.py`, `dashboard/views/overview.py`, `evidence_audit.py`): Disclose singleton-modality (`EPS1`, `VS1`) lack of same-modality peers and coordinated 7-peer swap assumptions without uncalibrated heuristic thresholds; add multi-cycle Overview Focus Cycle auto-focusing flagged cycles (`ov_cycle_idx`) and fix `"ea_cycle_idx"` slider clamping.
