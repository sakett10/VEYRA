---
trigger: always_on
---

# VEYRA Engineering Rules

## Project Context
VEYRA is an evidence-gated multisensor intelligence and recovery research prototype.

## Mandatory Practices
1. Read AGENTS.md and PROJECT_STATE.md before substantial tasks.
2. Check TASK_QUEUE.md before selecting work.
3. Inspect existing implementations before modifying files.
4. Use bounded tasks with explicit acceptance criteria.
5. Preserve existing working functionality.
6. Run relevant tests after modifications.
7. Record significant decisions and failures.

## Scientific Integrity
1. Never fabricate results, metrics, citations or evidence.
2. Distinguish synthetic sensor failures from real measurements.
3. Split original data groups before generating synthetic variants.
4. Prevent train/test leakage.
5. Fit preprocessing only on training data.
6. Never tune against test data.
7. Preserve observed-versus-reconstructed provenance.
8. Evaluate uncertainty and abstention empirically.
9. Never claim production safety certification.

## Coordination
- Maximum two concurrent implementation agents.
- Never allow concurrent agents to edit the same files.
- QA must independently verify important implementation claims.
- Keep project state and task queue accurate.

## Safety
- Never expose secrets.
- Never delete raw data.
- Never rewrite Git history.
- Never disable tests to force success.
- Never merge unreviewed changes.
- Require approval for destructive operations.

## Reporting
Every completed task must report:
- Task ID.
- Files inspected and modified.
- Implementation summary.
- Tests executed and actual results.
- Limitations.
- Recommended next action.
