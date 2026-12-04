# Virtual-Sensor Dependency Audit: `CE`, `CP`, and `SE` in UCI Hydraulic Systems (ID 447)

## 1. Research Question & Scope

**Research Question:** Do the three derived/virtual channels (`CE`, `CP`, `SE`) in the UCI *Condition Monitoring of Hydraulic Systems* dataset (UCI ID 447, DOI `10.24432/C5CW21`, CC BY 4.0) introduce circularity, target/feature leakage, or provenance risks for VEYRA's sensor-integrity benchmark, and should they be excluded from the primary physical-sensor benchmark?

**Scope:**
- Audit the three non-physical/derived channels (`CE`, `CP`, `SE`) against the 14 physical sensor channels (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`).
- Evaluate primary-source documentation (`description.txt`, `documentation.txt`), peer-reviewed literature, parent-channel dependencies, and empirical consistency on the raw dataset (`data/raw/uci_hydraulic_447/extracted/`).
- Define the benchmark design decision and provenance/label-boundary rules per `AGENTS.md` and `DECISIONS.md`.

---

## 2. Primary-Source & UCI Metadata Evidence

### 2.1 Local Raw Metadata Files
Verified in `data/raw/uci_hydraulic_447/extracted/description.txt` and `data/raw/uci_hydraulic_447/extracted/documentation.txt`:
- **Dataset structure:** `2,205` cycles (instances), `43,680` attributes per cycle (`8 × 60` at `1 Hz` + `2 × 600` at `10 Hz` + `7 × 6000` at `100 Hz`), `17` sensor files total, no missing values reported.
- **`description.txt` labels:**
  - `CE`: `Cooling efficiency (virtual)` (`%`, `1 Hz`)
  - `CP`: `Cooling power (virtual)` (`kW`, `1 Hz`)
  - `SE`: `Efficiency factor` (`%`, `1 Hz`)
- **`documentation.txt` labels (dated April 2018):**
  - `CE`: `Virtual cooling efficiency sensor (CE)` (`1 Hz`, `60` attributes per cycle)
  - `CP`: `Virtual cooling power sensor (CP)` (`1 Hz`, `60` attributes per cycle)
  - `SE`: `Efficiency factor (SE)` (`1 Hz`, `60` attributes per cycle)
- **Absent ambient channel:** Neither `description.txt` nor `documentation.txt` lists an ambient temperature (`Tamb`) channel among the 17 dataset channels.

### 2.2 Peer-Reviewed & Repository Sources
- Helwig, N., Pignanelli, E., & Schütze, A. (2015). *Condition Monitoring of a Complex Hydraulic System Using Multivariate Statistics*. Proc. IEEE I2MTC 2015, Pisa, Italy, pp. 210–215. DOI: `10.1109/I2MTC.2015.7151267`.
- Helwig, N., & Schütze, A. (2015). *Detecting and compensating sensor faults in a hydraulic condition monitoring system*. Proc. SENSOR 2015, Nuremberg, Germany, oral presentation D8.1. DOI: `10.5162/sensor2015/D8.1`.
- Schneider, T., Helwig, N., & Schütze, A. (2017). *Automatic feature extraction and selection for classification of cyclical time series data*. *tm - Technisches Messen*, 84(3), 198–206. DOI: `10.1515/teme-2016-0072`.
- UCI Machine Learning Repository: *Condition Monitoring of Hydraulic Systems* (Dataset ID 447). DOI: `10.24432/C5CW21`, Licence: CC BY 4.0.

---

## 3. Documented Virtual-Sensor Dependencies

The three derived channels depend on physical sensor channels (and, for `CE`, an unreleased external variable):

| Virtual Channel | Unit | Rate | Documented Parent Inputs | Unreleased / External Input |
|---|---|---|---|---|
| `CE` (Cooling efficiency) | `%` | `1 Hz` | `TS3`, `TS4` | `Tamb` (ambient temperature — **not** in published UCI dataset) |
| `CP` (Cooling power) | `kW` | `1 Hz` | `TS3`, `TS4`, `FS2` | Fluid properties (`rho`, `c_p` not published) |
| `SE` (Efficiency factor) | `%` | `1 Hz` | `EPS1`, `FS1`, `PS2` | Exact multi-rate aggregation & gating rules not published |

Summary of dependency mappings:
- `CE <- TS3, TS4, Tamb`
- `CP <- TS3, TS4, FS2`
- `SE <- EPS1, FS1, PS2`

---

## 4. Empirical Audit on Raw Dataset

Metrics below were measured directly on `data/raw/uci_hydraulic_447/extracted/` (`2,205 cycles × 60 1-Hz samples = 132,300 samples/channel`):

### 4.1 `CP` (Virtual Cooling Power)
- **`CP` vs `FS2_1Hz_mean * (TS3 - TS4)`:** Pearson `r = 0.999598`.
- **Empirical scaling ratio `CP / (FS2_1Hz_mean * (TS3 - TS4))`:**
  - Median: `0.026946 kW / ((l/min)·K)`
  - Mean: `0.026946 kW / ((l/min)·K)`
  - Std: `0.000121 kW / ((l/min)·K)`
  - Physically consistent with `rho * c_p / 60000` for hydraulic oil.
- **Specificity to `TS3 - TS4`:** Alternative temperature-difference pairs show substantially lower correlation (`TS2 - TS4`: `r = 0.953149`; `TS1 - TS4`: `r = 0.856048`).

### 4.2 `CE` (Virtual Cooling Efficiency)
- **`CE` vs `(TS3 - TS4)`:** Pearson `r = 0.926230`.
- **Implied ambient temperature `Tamb`:** Solving `CE ≈ 100 * (TS3 - TS4) / (TS3 - Tamb)` yields `Tamb = TS3 - 100 * (TS3 - TS4) / CE`:
  - Range: `[20.992, 27.001] °C`
  - Median: `22.651 °C`, Mean: `23.361 °C`, Std: `1.511 °C`
  - Within-cycle std: median `0.0891 °C`, max `0.2158 °C`
- **Finding:** Confirms `Tamb` is a real, slowly varying unmeasured/unreleased external variable absent from the published UCI files.

### 4.3 `SE` (Efficiency Factor)
- **Physical relationship:** Hydraulic-to-electrical power ratio `100 * (5/3) * PS2 * FS1 / EPS1` (using `1 bar · 1 l/min = 5/3 W`).
- **Comparison against 10 Hz averaged product (then 1 Hz mean):**
  - Pearson `r = 0.940989`
  - Overall MAE: `2.0019` percentage points (pp)
  - MAE (`SE > 0`): `2.3099 pp`
  - Max absolute difference: `65.1078 pp`
- **Comparison against 1 Hz mean inputs:**
  - Pearson `r = 0.926884`
  - Overall MAE: `2.5170 pp`
  - MAE (`SE > 0`): `2.9042 pp`
  - Max absolute difference: `69.7397 pp`
- **Active-second analysis (52 active seconds, excluding seconds 1..8):**
  - Median absolute difference: `0.0328 pp`
  - MAE: `2.9042 pp`, Pearson `r = 0.785102` (degraded by cycle-boundary phase offsets, e.g. `t=0`, `t=9..10`, and repeated sample-and-hold values).
- **Zero-gating and boundary artifacts:**
  - `SE == 0` identically at seconds `1..8` across all `2,205` cycles (`17,640` of `132,300` samples).
  - `8` samples exceed `100%` (max `100.6000%`).

---

## 5. Unresolved Details (Explicit)

**Exact formulas and resampling rules remain unresolved** from the published UCI documentation (`description.txt`, `documentation.txt`) and raw data files:
1. **Closed-form equations and fluid constants:** Exact equations and hydraulic-oil property constants (density `rho`, specific heat `c_p`, and any temperature-dependent terms) are not published in `description.txt` or `documentation.txt`.
2. **Missing `Tamb` provenance:** How `Tamb` was sensed, logged, or filtered for `CE` is absent from the published dataset.
3. **Multi-rate resampling and gating for `SE`:** The `100 Hz` (`PS2`, `EPS1`) and `10 Hz` (`FS1`) to `1 Hz` resampling/aggregation rules, cycle-boundary phase alignment, zero-gating thresholds (seconds `1..8`), and sample-and-hold behavior are not documented.

---

## 6. Circularity, Leakage, and Provenance Implications

Retaining `CE`, `CP`, or `SE` alongside physical channels during synthetic sensor-fault injection or sensor reconstruction introduces severe methodological risks:
1. **Target / Feature Leakage:** If a physical parent channel (`TS3`, `TS4`, `FS2`, `EPS1`, `FS1`, or `PS2`) is synthetically faulted (missing, frozen, noisy, drifting, or biased), an unfaulted virtual channel (`CE`, `CP`, or `SE`) leaks information about the true underlying physical state—artificially inflating fault-detection and reconstruction scores.
2. **Circularity & Unreproducible Recomputation:** Recomputing `CE`, `CP`, or `SE` consistently after fault injection or reconstruction is impossible to do faithfully because the exact formulas, fluid constants, `Tamb`, and multi-rate resampling/gating rules remain unresolved.
3. **Provenance Ambiguity:** Mixing derived virtual channels with raw physical measurements blurs the boundary between directly observed physical quantities and computed/inferred quantities (`AGENTS.md` Section 5; `DECISIONS.md` `D006`).

---

## 7. Benchmark Design Decision

- **Primary Benchmark Exclusion:** Exclude `CE`, `CP`, and `SE` from VEYRA's primary **14-physical-channel sensor-integrity benchmark** (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`), as formalized in `DECISIONS.md` (`D012`).
- **Auxiliary / Downstream Provenance Rule:** Any future auxiliary or downstream equipment-condition analysis that uses `CE`, `CP`, or `SE` must explicitly preserve derived-channel provenance (recording contributing parent sensors, computation/inference status, and uncertainty/validation state) in accordance with `AGENTS.md` Section 5 and `DECISIONS.md` (`D006`, `D012`).

---

## 8. Native vs. Synthetic Label Boundary

- **Synthetic sensor-fault labels are NOT native dataset labels.** The UCI Hydraulic Systems dataset contains no native sensor-fault annotations (`description.txt`, `documentation.txt`).
- `profile.txt` contains **cycle-wise equipment-condition labels only** (cooler condition, valve condition, internal pump leakage, hydraulic accumulator pressure, and a steady-state `stable flag`), per `description.txt` lines 45–71 and `documentation.txt` lines 44–71.
- Per `DECISIONS.md` (`D004`, `D005`) and `AGENTS.md` Section 3, synthetic sensor-failure labels must always be explicitly identified as synthetic and kept distinct from native `profile.txt` equipment-condition labels.

---

## 9. Limitations & Unresolved Questions

### Limitations
- Empirical checks on `CP`, `CE`, and `SE` rely on reverse-engineering from raw matrix values because ZeMA's original online virtual-sensor scripts are not included in the UCI release.
- Exact fluid-property parameterization and multi-rate synchronization tolerances cannot be verified without the original test-rig acquisition code.

### Unresolved Questions
1. What exact `100 Hz` / `10 Hz` -> `1 Hz` windowing and phase-alignment rules produced `SE`, and why do `8` samples exceed `100%`?
2. Were `CE` and `CP` computed from raw or filtered `TS3`/`TS4`/`FS2` signals, and how was `Tamb` measured?
3. At the processed-dataset ingestion boundary (`T008`), `CE`, `CP`, and `SE` should remain in `data/raw/` untouched and be excluded from the primary 14-channel sensor-integrity benchmark inputs.

---

## 10. Source References

1. `data/raw/uci_hydraulic_447/extracted/description.txt` (local raw metadata, UCI Dataset ID 447).
2. `data/raw/uci_hydraulic_447/extracted/documentation.txt` (local raw metadata, dated April 2018, UCI Dataset ID 447).
3. UCI Machine Learning Repository: *Condition Monitoring of Hydraulic Systems* (Dataset ID 447), DOI: `10.24432/C5CW21`, Licence: CC BY 4.0.
4. Helwig, N., Pignanelli, E., & Schütze, A. (2015). *Condition Monitoring of a Complex Hydraulic System Using Multivariate Statistics*. Proc. IEEE I2MTC 2015, Pisa, Italy, pp. 210–215. DOI: `10.1109/I2MTC.2015.7151267`.
5. Helwig, N., & Schütze, A. (2015). *Detecting and compensating sensor faults in a hydraulic condition monitoring system*. Proc. SENSOR 2015, Nuremberg, Germany, oral presentation D8.1. DOI: `10.5162/sensor2015/D8.1`.
6. Schneider, T., Helwig, N., & Schütze, A. (2017). *Automatic feature extraction and selection for classification of cyclical time series data*. *tm - Technisches Messen*, 84(3), 198–206. DOI: `10.1515/teme-2016-0072`.
7. VEYRA governance files: `AGENTS.md`, `DECISIONS.md` (`D004`, `D005`, `D006`, `D012`).
