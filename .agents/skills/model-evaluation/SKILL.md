---
name: model-evaluation
description: Designs reproducible VEYRA experiments for sensor fault detection, reconstruction, equipment diagnosis, uncertainty, recovery and ablation studies.
---

# Model Evaluation Protocol

## Baselines

Compare proposed models against appropriate simple baselines:
- Mean or median imputation.
- Forward fill where temporally justified.
- Interpolation where appropriate.
- Basic regression reconstruction.
- Non-adaptive sensor fusion.

## Metrics

### Fault Detection
- Precision.
- Recall.
- Macro-F1.
- Per-sensor performance.

### Reconstruction
- MAE.
- RMSE.
- Performance by failure type and missingness level.

### Equipment Diagnosis
- Macro-F1 under different sensor failure conditions.

### Uncertainty
- Prediction interval coverage.
- Interval width.
- Calibration.
- Selective risk and coverage.

### Recovery
- False re-admission rate.
- Recovery delay.

### Efficiency
- Inference latency.
- Memory usage where relevant.

## Experimental Rules

- Respect group-aware splits.
- Never tune against test data.
- Record seeds and configurations.
- Report all relevant failure scenarios.
- Compare against baselines.
- Include ablations.
- Preserve unsuccessful experiments.
- Never fabricate or selectively conceal results.

## Output

Save reproducible results under experiments/results/ and substantial reports under reports/.
