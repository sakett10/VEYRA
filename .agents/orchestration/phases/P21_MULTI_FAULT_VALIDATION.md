# P21.3: Simultaneous Multi-Sensor Failure Validation

**Phase:** `P21.3`  
**Script & Artifact:** `scripts/run_p21_3_multi_fault_validation.py`, `p21_3_multi_fault_validation.csv`  
**Model:** `UnifiedVeyraPipeline` fit on `missingness_aware_benchmark_154f.csv` (`train`/`val`, `abstain_width_ratio = 0.45`, `min_healthy_sensors = 8`), evaluated on `test_clean` (`348` cycles) with controlled simultaneous fault injection.

| Scenario | Faulty Channels | Fault-F1 | Recall | Healthy FAR | Mean Norm MAE | Rejection Rate | Faulty Mean Rel | Fused NaNs |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `clean_control` | `0` | `0.000` | `—` | `0.0008` | `—` | `—` | `—` | `0` |
| `two_pressure_missing` (`PS1, PS2`) | `2` | `0.9741` | `1.0000` | `0.0089` | `0.0135` | `0.0000` | `0.0007` | `0` |
| `pressure_temp_missing` (`PS1, TS1`) | `2` | `0.9893` | `1.0000` | `0.0036` | `0.0177` | `0.0000` | `0.0006` | `0` |
| `flow_vibration_missing` (`FS1, VS1`) | `2` | `0.9986` | `1.0000` | `0.0005` | `0.0874` | `0.2385` | `0.0004` | `0` |
| `four_modality_missing` (`PS1,TS1,FS1,VS1`) | `4` | `0.9943` | `1.0000` | `0.0046` | `0.0511` | `0.1530` | `0.0005` | `0` |
| `missing_plus_noise_drift` (`PS1,TS2,FS1`) | `3` | `0.9868` | `1.0000` | `0.0073` | `0.0186` | `0.0000` | `0.0009` | `0` |
| `insufficient_evidence_8_missing` | `8` | `0.9955` | `1.0000` | `0.0120` | `0.1338` | **`1.0000`** | **`0.0000`** | `0` |

## Key Findings
- **Zero-NaN Pipeline Stability:** `fused_nan_count == 0` across all `7` scenarios (`2,436` cycles × `14` sensors).
- **Evidence-Gated Abstention Works at `n_healthy < 8`:** When `8` sensors fail simultaneously (`6` healthy remain), `UnifiedVeyraPipeline` detects all `8` (`recall = 1.0000`), sets `rejection_rate = 1.0000` (`100%` `RECONSTRUCTION_REJECTED`), and drops faulty reliability to `0.0000`.
- **P21.6 Diagnosis:** When `UnifiedVeyraPipeline` was initially trained on `98f`-only `EXP-001` (`missing_fraction` was only `0.0` or `1.0`), `8`-sensor `30%` missingness recall was `0.3524` (`10.4%` rejection). Training on `154f` (`missingness_aware_benchmark_154f.csv`) resolved this (`1.0000` recall, `100%` rejection).
