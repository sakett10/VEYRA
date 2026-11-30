---
name: autonomous-development
description: Executes bounded VEYRA engineering tasks using controlled planning, implementation, testing, verification and project-state updates.
---

# Autonomous Development Protocol

## Procedure

1. Read AGENTS.md, PROJECT_STATE.md and TASK_QUEUE.md.
2. Identify one bounded task.
3. Define acceptance criteria before implementation.
4. Inspect relevant source files and tests.
5. Identify files that may conflict with other agents.
6. Implement the smallest valid change.
7. Run relevant tests and validation.
8. Inspect the actual Git diff.
9. Update project documentation when necessary.
10. Report results.

## Autonomy Limits

- Never run an unbounded self-improvement loop.
- Maximum three retries for a failing task.
- Stop when acceptance criteria cannot be met.
- Never invent successful test results.
- Never silently expand task scope.
- Never overwrite another agent's work.
- Request approval for destructive operations.

## Completion

A task is complete only when its acceptance criteria have been checked against actual evidence.
