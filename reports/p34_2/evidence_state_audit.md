# P34.2-B Sensor Evidence-State & Calibration Boundary Audit

## 1. Root Cause of Unreachable `PRESENT_AND_SUSPECT` Defect

In P34, `src/veyra/product/explanations.py` assigned `PRESENT_AND_SUSPECT` when `not is_faulty` (`detector_score < tau_c`) AND `p_fault >= 0.30`. However, `ConsistencyAwareDetector.calibrate_thresholds(val_df)` selects sensor-specific F1-optimal decision thresholds `tau_c` on `[0.10, 0.90]`. For **9 of the 14 physical sensors** (`PS1=0.20`, `PS3=0.20`, `PS5=0.15`, `EPS1=0.25`, `FS1=0.20`, `FS2=0.15`, `TS1=0.15`, `TS3=0.10`, `TS4=0.15`), `tau_c < 0.30`, making the interval `[0.30, tau_c)` empty and `PRESENT_AND_SUSPECT` mathematically unreachable.
Additionally, when `recovery_states` carried sequential states (`QUARANTINED`, `DEGRADED`, `RECOVERING`) on a cycle with `is_faulty == False`, the prior code could emit contradictory `evidence_state = PRESENT_AND_HEALTHY` alongside `recovery_state = QUARANTINED`, and single-cycle `DEGRADED` gate decisions defaulted `recovery_state` to `QUARANTINED` instead of `DEGRADED`.

---

## 2. Score Semantics & Sensor-Calibrated Evidence Taxonomy

- **Detector score (`detector_probs[c]`):** Uncalibrated composite anomaly score in `[0, 1]` produced by `ConsistencyAwareDetector` (`HistGradientBoostingClassifier` on 182 features) combined with `RAEGCRPipeline._apply_std_plausibility_guard()`.
- **Calibrated fault decision threshold (`tau_c`):** Validation-calibrated threshold on `val_df` maximizing per-sensor F1 (`0.10 <= tau_c <= 0.55`), now propagated explicitly on `RAEGCRResult.detector_thresholds`.
- **Sensor-specific suspect boundary (`tau_suspect,c`):** Defined proportionally as `0.50 * tau_c`, strictly guaranteeing `0 < tau_suspect,c < tau_c < 1` for every physical sensor without any arbitrary global score cutoff.

### Mutually Exclusive, Exhaustive 7-State Partition (`classify_sensor_evidence_state`)

| Priority | `SensorEvidenceState` | Exact Condition | Physical Claim Boundary |
|---:|---|---|---|
| 1 | `PRESENT_BUT_INVALID` | `ch in invalid_sensors` | Malformed upload token; not a physical sensor fault. |
| 2 | `MISSING_FROM_UPLOAD` | `ch not in uploaded_sensors` | Channel omitted from upload; reliability `None`. |
| 3 | `INSUFFICIENT_EVIDENCE` | System `<8` valid sensors or `<3` modalities; OR unflagged `NaN`; OR `is_faulty` with `REJECT` and `<8` peers | Cross-modal evidence insufficient to establish health or reconstruct. |
| 4 | `PRESENT_AND_DEGRADED` | (`is_faulty` and `gate == DEGRADED` and not sequentially `QUARANTINED`) OR sequential `DEGRADED` holdover | Reduced-trust cross-modal divergence; reconstruction accepted with warning. |
| 5 | `PRESENT_AND_QUARANTINED` | (`is_faulty` and `gate in {ACCEPT, REJECT}` with `>=8` peers) OR sequential `QUARANTINED`/`MISSING` holdover | Sensor observation quarantined from fusion due to anomaly threshold/guard or failed recovery. |
| 6 | `PRESENT_AND_SUSPECT` | Finite observation, `not is_faulty`, and (`0.50 * tau_c <= score < tau_c` OR sequential `RECOVERING`/`SUSPECT` probation) | Elevated anomaly score below fault threshold or recovery dwell pending; observed value retained under monitoring. |
| 7 | `PRESENT_AND_HEALTHY` | Finite observation, `not is_faulty`, `recovery_state == HEALTHY`, and `0 <= score < 0.50 * tau_c` | Statistically consistent with cross-modal expectations (does not claim certified hardware perfection). |

---

## 3. Per-Sensor Calibrated Thresholds & Empirical Suspect Counts

| Sensor | Calibrated `tau_c` | Old `0.30` Reachable? | New `tau_suspect,c` (`0.50 * tau_c`) | Suspect Band `[tau_suspect,c, tau_c)` | `test_df` Suspect Cycles (`n=828`) | Raw UCI Suspect Cycles (`n=2,205`) |
|---|---:|---|---:|---|---:|---:|
| `PS1` | `0.2000` | **No (Unreachable)** | `0.1000` | `[0.1000, 0.2000)` | 2 | 0 |
| `PS2` | `0.5500` | Yes | `0.2750` | `[0.2750, 0.5500)` | 6 | 2 |
| `PS3` | `0.2000` | **No (Unreachable)** | `0.1000` | `[0.1000, 0.2000)` | 9 | 1 |
| `PS4` | `0.5500` | Yes | `0.2750` | `[0.2750, 0.5500)` | 0 | 1 |
| `PS5` | `0.1500` | **No (Unreachable)** | `0.0750` | `[0.0750, 0.1500)` | 0 | 0 |
| `PS6` | `0.5000` | Yes | `0.2500` | `[0.2500, 0.5000)` | 3 | 0 |
| `EPS1` | `0.2500` | **No (Unreachable)** | `0.1250` | `[0.1250, 0.2500)` | 0 | 0 |
| `FS1` | `0.2000` | **No (Unreachable)** | `0.1000` | `[0.1000, 0.2000)` | 0 | 0 |
| `FS2` | `0.1500` | **No (Unreachable)** | `0.0750` | `[0.0750, 0.1500)` | 2 | 3 |
| `TS1` | `0.1500` | **No (Unreachable)** | `0.0750` | `[0.0750, 0.1500)` | 0 | 1 |
| `TS2` | `0.4000` | Yes | `0.2000` | `[0.2000, 0.4000)` | 0 | 0 |
| `TS3` | `0.1000` | **No (Unreachable)** | `0.0500` | `[0.0500, 0.1000)` | 7 | 5 |
| `TS4` | `0.1500` | **No (Unreachable)** | `0.0750` | `[0.0750, 0.1500)` | 1 | 1 |
| `VS1` | `0.5000` | Yes | `0.2500` | `[0.2500, 0.5000)` | 4 | 2 |

---

## 4. Empirical Evidence-State Distribution & Reachability Verification

- **Held-out `test_df` (`828 x 14 = 11,592` cells):** `{"PRESENT_AND_HEALTHY": 10943, "PRESENT_AND_SUSPECT": 34, "PRESENT_AND_DEGRADED": 106, "PRESENT_AND_QUARANTINED": 509, "MISSING_FROM_UPLOAD": 0, "PRESENT_BUT_INVALID": 0, "INSUFFICIENT_EVIDENCE": 0}`
- **Observed 14-ch UCI (`2,205 x 14 = 30,870` cells):** `{"PRESENT_AND_HEALTHY": 30839, "PRESENT_AND_SUSPECT": 16, "PRESENT_AND_DEGRADED": 2, "PRESENT_AND_QUARANTINED": 13, "MISSING_FROM_UPLOAD": 0, "PRESENT_BUT_INVALID": 0, "INSUFFICIENT_EVIDENCE": 0}`
- **Partial/Invalid Upload (`PS1, TS1` valid + `FS1` invalid):** `['INSUFFICIENT_EVIDENCE', 'MISSING_FROM_UPLOAD', 'PRESENT_BUT_INVALID']`
- **Parameterised Boundary Verification (`tests/test_p34_2_evidence_states.py`):** Verified across all 14 physical sensors (`14 + 1 = 15` test cases) at `0.0`, `tau_suspect - 1e-6`, `tau_suspect`, `tau_suspect + 1e-6`, `tau - 1e-6`, `tau`, `tau + 1e-6`, missing upload, unflagged `NaN`, flagged `NaN`, invalid upload, donor starvation, modality starvation, and sequential `QUARANTINED -> RECOVERING -> HEALTHY` transitions with zero contradictory state assignments.
