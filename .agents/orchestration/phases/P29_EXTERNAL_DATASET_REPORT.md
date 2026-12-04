# P29: External Dataset Investigation Report

**Phase:** `P29`  
**Date:** 2026-12-01  
**Adapter:** `src/veyra/product/external_adapter.py`  
**Artifact:** `experiments/results/p29/p29_benchmark_summary.json`

---

## 1. Candidate Dataset Assessment

| Dataset | Licence | Approx. Size | Sampling Rate | Modalities / Channels | VEYRA Fit Assessment |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **UCI Hydraulic (ID 447)** | `CC BY 4.0` | `76.6 MB` | `100/10/1 Hz` | **5 modalities**, `14` physical channels | **Primary benchmark** |
| **Paderborn Bearing** | `CC BY-NC 4.0` | Multi-GB `.rar`/`.zip` | `64 kHz` | Motor currents, vibration, torque, speed, temp | Non-commercial licence + 64 kHz `.mat` mismatch; schema adapter built (`PADERBORN_CHANNELS`) |
| **NASA IMS Bearings** | Public Domain | `350–600 MB` zip (multi-GB raw) | `20 kHz` | **1 modality** (vibration accelerometers only) | Fails SenseFusion $\ge 3$ modality requirement |
| **CWRU Bearing** | Open academic | `100+ .mat` files | `12 / 48 kHz` | Vibration + RPM only | Fails SenseFusion $\ge 3$ modality requirement |

## 2. External Cross-Domain Validation (`PADERBORN_CHANNELS` Schema)
- Evaluated `evaluate_external_multisignal_domain()` on `60` windows (`6` channels, `5` modalities, separate `train`/`val`/`test` split, software-injected faults):
  - `injected_fault_recall = 1.0000`, `conformal_coverage = 1.0000`.
  - Cross-modal MAE: `MOTOR_CURR_1 = 0.0705`, `MOTOR_CURR_2 = 0.0784`, `VIBRATION_1 = 0.0965`, `TORQUE = 0.2455`, `SPEED = 0.7808`, `TEMP_BEARING = 0.0488`.
- **Domain-Shift Boundary:** Models trained on UCI Hydraulic do **not** transfer directly to a 64 kHz bearing rig; the VEYRA pipeline architecture generalizes when fit on target-domain healthy baselines.
