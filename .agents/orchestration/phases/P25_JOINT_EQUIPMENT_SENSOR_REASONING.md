# P25: Joint Equipment and Sensor Reasoning

**Phase:** `P25`  
**Date:** 2026-12-01  
**Implementation:** `src/veyra/intelligence/joint_reasoning.py` (`JointEquipmentSensorReasoner`, `JointSystemState`)  
**Evaluation Script & Artifact:** `scripts/run_p25_evaluation.py`, `experiments/results/p25/p25_joint_reasoning.csv`

---

## 1. Architecture & Explicit Hypotheses

`JointEquipmentSensorReasoner` separates equipment degradation from sensor malfunction using:
- Detector masks & calibrated fault probabilities,
- Cross-modal consistency residuals (`consistency_abs_z`),
- Operating regime certainty (`regime_id`, `regime_uncertain`),
- Per-modality healthy donor fractions (Pressure, Power, Flow, Temperature, Vibration),
- `ReliabilityConditionDiagnoser` predictions/confidences/abstentions (`cooler`, `valve`, `pump`, `accumulator`).

Explicit hypotheses (`JointSystemState`):
`HEALTHY_EQUIP_HEALTHY_SENSORS`, `HEALTHY_EQUIP_FAULTY_SENSOR`, `DEGRADING_EQUIP_HEALTHY_SENSORS`, `DEGRADING_EQUIP_FAULTY_SENSOR`, `MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS`, and `INSUFFICIENT_EVIDENCE`.

---

## 2. Scenario Evaluation (`test_df`, `p25_joint_reasoning.csv`)

| Scenario | `n` | Expected Joint State | Match Rate | Sensor Recall | Sensor FAR | Equip. Target Acc | Mean Confounding Risk |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| `temp_degradation_no_sensor_fault` | `215` | `DEGRADING_EQUIP_HEALTHY_SENSORS` | **`0.9860`** | `—` | `0.0010` | `0.7570` | `0.0099` |
| `ts2_drift_no_equip_temp_deg` | `133` | `HEALTHY_EQUIP_FAULTY_SENSOR` | `0.0000` | `1.0000` | `0.0816` | `0.8665` | `0.3586` |
| `ps2_bias_optimal_equip` | `11` | `HEALTHY_EQUIP_FAULTY_SENSOR` | `0.5455` | `1.0000` | `0.0000` | `0.8409` | `0.1602` |
| `equip_deg_plus_fs1_noise` | `337` | `DEGRADING_EQUIP_FAULTY_SENSOR` | **`0.9763`** | **`1.0000`** | `0.0011` | `0.7975` | `0.3520` |
| `equip_deg_plus_multi_fault` | `337` | `MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS` | **`1.0000`** | **`1.0000`** | `0.0553` | `0.7270` | `0.3659` |
| `insufficient_evidence_8_missing` | `348` | `INSUFFICIENT_EVIDENCE` | **`1.0000`** | `1.0000` | `0.0259` | `0.5675` | `0.0059` |

## 3. Documented Limitations
- In `ts2_drift_no_equip_temp_deg`, `cooler == 100` rows in `test_h` still contain non-optimal `valve`/`pump`/`accumulator` states on `122/133` rows (and `0.0816` neighboring FAR), so the joint reasoner classifies them as `DEGRADING_EQUIP_FAULTY_SENSOR` or `MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS` rather than `HEALTHY_EQUIP_FAULTY_SENSOR`. Only `11` rows in `test_h` have all 4 equipment targets optimal simultaneously.
- Native `profile.txt` labels represent discrete hydraulic rig states, not continuous industrial wear trajectories.
