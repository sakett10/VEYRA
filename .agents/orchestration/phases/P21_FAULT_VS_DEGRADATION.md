# P21.4: Sensor Fault vs. Genuine Equipment Degradation Validation

**Phase:** `P21.4`  
**Script & Artifact:** `scripts/run_p21_4_fault_vs_degradation.py`, `p21_4_fault_vs_degradation.csv`

| Condition Slice | `n_rows` | Sensor Fault FAR | Sensor Fault Recall | Sensor Fault-F1 | Diag Mean Macro-F1 | Mean Reliability |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `normal_operating_healthy` | `11` | `0.0000` | `—` | `—` | `0.7639` | `0.9998` |
| `equipment_degradation_only` | `337` | **`0.00085`** | `—` | `—` | `0.7937` | `0.9984` |
| `sensor_fault_optimal_equip` | `10` | `0.0000` | `1.0000` | `1.0000` | `0.7885` | `0.9169` |
| `combined_fault_and_degradation` | `470` | `0.00572` | `0.8766` | `0.9085` | `0.7713` | `0.9094` |

## Conclusions & Limitations
- **Clean Separation of Equipment Degradation from Sensor Faults:** Under `337` held-out `test` cycles with genuine UCI equipment degradation (`cooler`, `valve`, `pump`, or `accumulator` off-optimal) and healthy sensors, `UnifiedVeyraPipeline` exhibits only **`0.085%` (`0.00085`)** sensor-fault FAR (`mean_reliability = 0.9984`).
- **Combined Faults + Degradation:** `sensor_fault_f1 = 0.9085` (`recall = 0.8766`) and equipment diagnosis `mean_macro_f1 = 0.7713` (vs `0.7937` clean degraded).
- **Limitation:** Sensor faults are synthetically injected onto UCI equipment profiles; `normal_operating_healthy` and `sensor_fault_optimal_equip` have small sample sizes (`n = 11` and `n = 10`) in `test` because most UCI cycles sweep off-optimal equipment states.
