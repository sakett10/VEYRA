---
name: sensor-fault-injection
description: Generates reproducible synthetic missing, frozen, noisy, drifting and biased sensor failures for VEYRA experiments.
---

# Sensor Fault Injection Protocol

## Supported Failure Types

1. Missing intervals.
2. Random missing observations.
3. Frozen signals.
4. Excessive measurement noise.
5. Gradual drift.
6. Constant bias.

## Procedure

1. Confirm that the original dataset has been validated.
2. Confirm that group-based splits already exist.
3. Generate variants separately within each assigned split.
4. Record the original group and sensor identity.
5. Record failure type, severity, duration and random seed.
6. Preserve original measurements.
7. Store synthetic variants separately under data/synthetic/.
8. Generate explicit synthetic fault labels.
9. Verify that no derived variant crosses data splits.
10. Test fault injection on known input examples.

## Scientific Restrictions

- Never modify raw measurements.
- Never present injected faults as naturally occurring failures.
- Avoid unrealistic failure patterns without documenting assumptions.
- Test multiple severities and durations.
- Avoid using test-set outcomes to choose injection parameters.
- Preserve a mapping between every synthetic observation and its original source.

## Output

Provide injection configuration, seeds, metadata, tests and validation results.
