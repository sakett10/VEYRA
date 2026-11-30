# VEYRA Task Queue

Task statuses: BLOCKED, READY, IN_PROGRESS, REVIEW, DONE.

## P0 - Project Foundation

- [ ] T001 - Verify current Antigravity agent, skills and automation configuration requirements.
- [ ] T002 - Establish Python environment and dependency configuration.
- [ ] T003 - Verify Git repository protections and initial project documentation.

## P0 - Dataset and Experimental Design

- [ ] T004 - Obtain and verify the candidate hydraulic dataset.
- [ ] T005 - Inspect schema, sensor channels, sampling frequencies and cycle structure.
- [ ] T006 - Define leakage-safe group-based dataset splits.
- [ ] T007 - Design reproducible synthetic sensor-failure scenarios.

## P0 - Minimum Working Prototype

- [ ] T008 - Implement dataset ingestion and validation.
- [ ] T009 - Implement missing, frozen, noisy and drifting sensor simulations.
- [ ] T010 - Implement basic sensor integrity detection.
- [ ] T011 - Implement simple reconstruction baselines.
- [ ] T012 - Connect detection and reconstruction into one working pipeline.

## P1 - Reliability Intelligence

- [ ] T013 - Investigate sensor-fault versus equipment-fault separation.
- [ ] T014 - Implement reliability-aware sensor fusion.
- [ ] T015 - Implement uncertainty estimation and abstention.
- [ ] T016 - Implement sensor quarantine and recovery validation.

## P1 - Demonstration and Evaluation

- [ ] T017 - Implement reproducible benchmark runner.
- [ ] T018 - Evaluate detection and reconstruction performance.
- [ ] T019 - Evaluate uncertainty calibration and recovery performance.
- [ ] T020 - Perform ablation studies.
- [ ] T021 - Build interactive dashboard.
- [ ] T022 - Conduct independent QA and final demonstration testing.

## Task Management Rules

- Do not mark tasks DONE without evidence.
- Record blockers and dependencies.
- Prioritise a working end-to-end pipeline over optional features.
- Update PROJECT_STATE.md when major milestones change.
