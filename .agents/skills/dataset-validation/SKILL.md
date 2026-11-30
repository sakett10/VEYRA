---
name: dataset-validation
description: Acquires, inspects, validates and documents VEYRA datasets, sensor channels, sampling structure, labels and leakage-safe splits.
---

# Dataset Validation Protocol

## Procedure

1. Verify dataset identity and official source.
2. Verify licence and usage restrictions.
3. Preserve downloaded originals in data/raw/.
4. Record file names, sizes, hashes and formats.
5. Inspect schemas, columns, units and data types.
6. Identify sensor channels and sampling frequencies.
7. Inspect missing values, duplicates and invalid measurements.
8. Identify independent cycles, sessions or experimental groups.
9. Inspect equipment-condition labels.
10. Investigate derived variables and target leakage.
11. Design group-aware train, validation and test splits.
12. Save split manifests and random seeds.
13. Generate a validation report.

## Leakage Prevention

- Split original independent groups before generating derived variants.
- Keep all variants of an original group in the same split.
- Fit preprocessing only on training data.
- Do not use test data for feature selection or tuning.
- Do not assume rows are independent observations.

## Reporting

Document dataset identity, licence, schema, sensor definitions, group structure, quality issues, split strategy and unresolved uncertainties.

Never describe synthetic annotations as original dataset labels.
