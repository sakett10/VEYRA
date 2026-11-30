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

## Pending Decisions

- Final dataset selection.
- Exact sensor channels and sampling alignment.
- Model families and reconstruction approach.
- Uncertainty calibration method.
- Dashboard framework.
- Final Antigravity automation mechanism.
