# VEYRA Task Queue

Task statuses: BLOCKED, READY, IN_PROGRESS, REVIEW, DONE.

## P0 - Project Foundation

- [ ] T001 - Verify current Antigravity agent, skills and automation configuration requirements.
- [ ] T002 - Establish Python environment and dependency configuration.
- [ ] T003 - Verify Git repository protections and initial project documentation.

## P0 - Dataset and Experimental Design

- [x] T004 - Obtain and verify the candidate hydraulic dataset. (DONE: `data/raw/uci_hydraulic_447/` verified against UCI ID `447`, DOI `10.24432/C5CW21`, CC BY 4.0; see `reports/data/uci_hydraulic_validation_report.md`.)
- [x] T005 - Inspect schema, sensor channels, sampling frequencies and cycle structure. (DONE: `17` channels / `2,205` cycles / `96,314,400` finite values validated; chronological `profile.txt` structure and virtual-sensor dependencies audited; see `docs/data/uci_hydraulic_schema.md` and `docs/data/virtual_sensor_dependency_audit.md`.)
- [x] T006 - Define leakage-safe group-based dataset splits. (DONE: design documented in `docs/data/leakage_safe_split_strategy.md`, verified by `scripts/t006_split_design_analysis.py` / `reports/data/t006_split_design_analysis_output.txt`, reviewed by `evaluation-agent` and `qa-auditor` [PASS]; manifest generation deferred to `T008`.)
- [x] T007 - Design reproducible synthetic sensor-failure scenarios. (DONE: specification documented in `docs/data/synthetic_fault_scenarios.md`, reviewed by `qa-auditor` [PASS]; implementation deferred to `T009`.)

## P0 - Minimum Working Prototype

- [x] T008 - Implement dataset ingestion and validation. (DONE: `src/veyra/data/`, `scripts/build_data_foundation.py`, `data/splits/uci_hydraulic_split_manifest.csv`, `data/processed/cycle_features_14ch.csv`; 6/6 pytest + ruff pass; QA CONDITIONAL PASS condition satisfied.)
- [x] T009 - Implement missing, frozen, noisy and drifting sensor simulations. (DONE: `src/veyra/synthetic/`, `scripts/generate_synthetic_datasets.py`, `data/synthetic/`; 11/11 pytest + ruff pass; QA CONDITIONAL PASS condition satisfied.)
- [x] T010 - Implement basic sensor integrity detection. (DONE: `src/veyra/models/detection.py`, `tests/test_t010_detection.py`; QA PASS.)
- [x] T011 - Implement simple reconstruction baselines. (DONE: `src/veyra/models/reconstruction.py`, `tests/test_t011_t012_pipeline.py`; QA PASS.)
- [x] T012 - Connect detection and reconstruction into one working pipeline. (DONE: `src/veyra/pipeline.py`, `tests/test_t011_t012_pipeline.py`; QA PASS.)

## P1 - Reliability Intelligence

- [x] T013 - Investigate sensor-fault versus equipment-fault separation. (DONE: `src/veyra/models/diagnosis.py`, `tests/test_t013_t016_reliability.py`; QA PASS.)
- [x] T014 - Implement reliability-aware sensor fusion. (DONE: `src/veyra/reliability/fusion.py`, `tests/test_t013_t016_reliability.py`; QA PASS.)
- [x] T015 - Implement uncertainty estimation and abstention. (DONE: `src/veyra/reliability/uncertainty.py`, `tests/test_t013_t016_reliability.py`; QA PASS.)
- [x] T016 - Implement sensor quarantine and recovery validation. (DONE: `src/veyra/reliability/recovery.py`, `tests/test_t013_t016_reliability.py`; QA PASS.)

## P1 - Demonstration and Evaluation

- [x] T017 - Implement reproducible benchmark runner. (DONE: `scripts/run_veyra_benchmark.py`, `experiments/results/benchmark_summary.json`.)
- [x] T018 - Evaluate detection and reconstruction performance. (DONE: `experiments/results/{detection,reconstruction}_metrics.csv`, `reports/benchmark_report.md`.)
- [x] T019 - Evaluate uncertainty calibration and recovery performance. (DONE: `experiments/results/{uncertainty_abstention,recovery_evaluation}.csv`, `reports/benchmark_report.md`.)
- [x] T020 - Perform ablation studies. (DONE: `experiments/results/ablation_studies.csv`, `reports/benchmark_report.md`.)
- [x] T021 - Build interactive dashboard. (DONE: `dashboard/app.py`, `tests/test_t021_dashboard_smoke.py`; pytest + ruff pass.)
- [x] T022 - Conduct independent QA and final demonstration testing. (DONE: `17/17` pytest + `ruff` pass, `qa-auditor` final verdict `PASS`, raw SHA-256 unchanged.)

## Task Management Rules

- Do not mark tasks DONE without evidence.
- Record blockers and dependencies.
- Prioritise a working end-to-end pipeline over optional features.
- Update PROJECT_STATE.md when major milestones change.
- [x] P30: Universal multi-format dataset ingestion upgrade (`src/veyra/product/ingestion/`, `dashboard/app.py` Workspace UI, `tests/test_universal_ingestion.py`).
- [x] P32: Complete engineering recovery (PS5 non-finite accounting fix, 7-state sensor evidence model, insufficient-coverage gating, 14-channel UCI & PS4 zero-variance verification, `tests/test_p32_recovery_and_evidence.py`).
- [x] P33: Full-system 14-channel E2E verification, coverage sweep (`1..14`), partial-coverage overview metric fix, 5-section Analysis & 4-section Demo UI (`tests/test_p33_e2e_and_adversarial.py`).
- [x] P34: Full scientific model audit, 95.92M-sample dataset scan & profiling (`eligibility.py`, `profiling.py`), 2,205-cycle inference, 6-page UI/UX rebuild (`dashboard/views/*.py`, `.streamlit/config.toml`), 56/56 `pytest`, and headless Chrome CDP browser verification (`.agents/orchestration/phases/P34_FINAL_REPORT.md`).
- [x] P34.2: Remediation and continuous verification of all 5 P34.1 release blockers — separated reconstruction/detection evaluation (`P34.2-A`), threshold-relative `PRESENT_AND_SUSPECT` across all 14 sensors (`P34.2-B`), terminology/scale/RSS/inventory/KPI remediation (`P34.2-C`), signature-keyed stale-state & export guards + progress + persistence (`P34.2-D`), container-query responsive CSS Grid layout (`P34.2-E`), and fail-closed `24/24` live Chrome CDP E2E verification (`P34.2-F`); `136/136` full `pytest` pass; verdict `CONDITIONAL RELEASE` (`.agents/orchestration/phases/P34_2_REMEDIATION_REPORT.md`, `.agents/orchestration/phases/P34_2_RELEASE_VERDICT.md`).
- [x] P35: Hackathon engineering excellence & submission packaging — `PROB-003` provenance vectorization (`6.68×` speedup), `PROB-004` single-pass UCI quantile optimization (`1.55×` speedup, exact parity), `PROB-001` `README.md` sync, `PROB-002` `EXPERIMENT_LOG.md` + 8 deliverables under `docs/submission/`, `PROB-005` 3-minute live demo runbook (`tests/test_p35_algorithmic_optimizations.py`, `138` total passing tests).
- [x] FINAL-AUDIT: Full-system 6-area audit, 12-scenario demonstration validation matrix (`12/12 PASS` + honest `8×14` waveform sweep), targeted remediation of `DEF-001`–`DEF-004` in `dashboard/views/demonstration_lab.py` (raw UCI waveform injection `Clipping 3/14 -> 13/14`, `Drift 9/14 -> 13/14`, `Noise 13/14 -> 14/14`, `REJECT` abstention withholding & telemetry, Mode 1 walkthrough milestone alignment), `tests/test_final_audit_demo_lab.py`, `141/141` full `pytest`, `24/24` live Chrome CDP E2E, `13/13` responsive checks, and 5 deliverables under `reports/final_audit/` (`CONDITIONALLY READY`).
- [x] COMPETITION-READINESS: Phase 0 `SNH-AI-04: SenseFusion` alignment audit, Phase 1 scientific core freeze, Phase 2 dark-navy 5-section industrial workstation UI (`Overview`, `Sensor Intelligence`, `Recovery Studio`, `Model Validation`, `Evidence & Audit`), Phase 3 ingestion collision/config hardening & 20-scenario reliability matrix (`tests/test_phase3_reliability_matrix.py`), Phase 4 deterministic 3-minute demo (`scripts/run_deterministic_3min_demo.py`, `tests/test_phase4_deterministic_demo.py`), Phase 5 live Chrome CDP `21/21 PASS` (`scripts/run_final_competition_browser_verification.mjs`), and Phase 6 competition submission package under `docs/submission/`.
- [x] INDUSTRIAL-UI-TRANSFORMATION (`UI-00`–`UI-09`): Baseline audit (`reports/ui_transformation/PHASE_0_AUDIT.md`), Siemens/Grafana design system (`docs/design/VEYRA_DESIGN_SYSTEM.md`), graphite-navy + restrained indigo theme (`dashboard/theme.py`, `.streamlit/config.toml`), execution-state lifecycle (`dashboard/state.py`), cross-workspace jump navigation, modality-grouped 14-sensor inspection, `STEP A–E` Recovery Studio with live `EvidenceGate = REJECT` outage scenario & wrapped `.veyra-audit-row` panel, wrapped 4-class Model Validation ground-truth matrix (`.veyra-gt-row`), `Evidence & Audit` provenance ledger & taxonomy pills, `tests/test_phase4_ui_transformation.py` (12 negative scenarios), `scripts/run_ui_transformation_browser_qa.mjs` (`10/10` checks + `10/10` checks across `5` viewports, `0` console/page/network errors), full `146/146` `pytest -v` (`391.22 s`), deterministic 3-min demo, terminology audit (`0` hits across `48` files, `28` `reports/p34/` files intact), Ruff, `git diff --check`, and final reports under `reports/ui_transformation/`. Pending explicit human Git commit approval before final push.
- [x] MASTER-REMEDIATION (`DEFECT-A1/A2/E1/B1/C1/B2`): Remediated headerless UCI `"nan"` routing (`registry.py`), `154`-feature missingness propagation & `pandas 3.1.2` datetime compatibility (`1.0000` / `0.9905` recall on `missing_interval`/`missing_random`), `gated_fused_means` `REJECT` withholding & `SUPPORTED` blocking on median fallbacks, causal sequential recovery (`run_sequence`) holdover isolation & post-outage consensus recovery, singleton-modality provenance disclosures & multi-peer adversarial tests, Overview flagged-cycle auto-focus (`ov_cycle_idx`) & `ea_cycle_idx` bounds clamp; verified across `168/168` `pytest -q`, `10/10` live Chrome CDP UI QA across `5` viewports, `run_deterministic_3min_demo.py`, `run_p34_2c_terminology_audit.py`, and `ruff`. See `reports/final_submission/MASTER_EXECUTION_REPORT.md`.
