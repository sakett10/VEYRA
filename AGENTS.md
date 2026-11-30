# VEYRA Agent Instructions

These instructions apply to every human and AI agent working on VEYRA.

## 1. Read Before Working

Before starting a task, read:
- README.md
- PROJECT_STATE.md
- TASK_QUEUE.md
- DECISIONS.md
- Relevant skills under .agents/skills/

Do not assume previous task completion without checking the repository.

## 2. Task Discipline

- Work only on an assigned task.
- Inspect existing code before modifying it.
- Avoid modifying files owned by another active agent.
- Never silently discard another agent's changes.
- Record important decisions and update task status.
- Report blockers instead of hiding them.

## 3. Scientific Integrity

- Never fabricate measurements, experimental results or benchmarks.
- Clearly identify synthetic sensor failures.
- Never describe artificially injected failures as naturally occurring dataset events.
- Distinguish original equipment-condition labels from synthetic sensor-failure labels.
- Document assumptions, limitations and data transformations.
- Never claim an algorithm or capability is novel without supporting prior-art research.

## 4. Data Integrity and Leakage Prevention

- Preserve downloaded raw datasets unchanged.
- Record dataset source, version, licence and checksums where practical.
- Split original cycles or independent groups before generating synthetic failure variants.
- Keep all derived variants of an original observation within its assigned split.
- Fit preprocessing and normalization parameters using training data only.
- Do not tune models or thresholds on the final test set.
- Investigate derived variables for circularity before using them as independent evidence.

## 5. Sensor Provenance

Every reconstructed measurement must be distinguishable from a directly observed measurement.

Where applicable, retain:
- Sensor identity.
- Observation timestamp.
- Sensor health state.
- Observed or inferred status.
- Contributing sensors.
- Reconstruction method.
- Prediction uncertainty.
- Validation status.

Never silently replace a faulty observation with an inferred value.

## 6. Uncertainty and Abstention

- Do not equate model confidence with calibrated uncertainty.
- Evaluate uncertainty on held-out data.
- Report prediction-interval coverage and interval width where applicable.
- Abstain when available evidence does not support a reliable reconstruction.
- Do not claim statistical guarantees beyond validated assumptions.

## 7. Engineering Quality

- Prefer simple, testable implementations.
- Add tests for meaningful functionality.
- Preserve reproducibility through fixed configurations and recorded random seeds.
- Do not disable tests to make a build pass.
- Do not hide failed experiments.
- Record dependency and environment changes.

## 8. Automation Safety

- Use bounded task execution and explicit stopping conditions.
- No unbounded agent loops.
- No uncontrolled concurrent writes.
- Maximum two concurrent implementation agents unless explicitly approved.
- Use isolated branches or worktrees for parallel implementation.
- Never rewrite Git history, delete raw data, expose secrets or merge changes without approval.
- Stop when a task requires destructive operations or an unapproved dependency change.

## 9. Required Task Report

Every completed task must report:
1. Task identifier.
2. Objective.
3. Files created or modified.
4. Implementation summary.
5. Commands and tests executed.
6. Test results.
7. Known limitations.
8. Recommended next task.

## 10. Final Rule

Correctness, reproducibility and honest reporting take priority over implementation speed or impressive-looking demonstrations.
