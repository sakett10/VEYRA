# Remote-First External Dataset Discovery & VEYRA Compatibility Analysis

**Date:** 2026-12-04  
**Scope:** Remote-first discovery, provenance audit, HTTP byte-range streaming inspection, VEYRA schema/pipeline compatibility testing, and ranking of publicly available GitHub-hosted datasets for future independent validation of **VEYRA** (*Evidence-Gated Multisensor Intelligence and Recovery*).  
**Strict Research Boundaries Enforced:** Zero complete datasets downloaded to disk; zero VEYRA source, model, threshold, or calibration files modified; zero claims of achieved external validation or model performance from exploratory `<= 16 KB` slices.

---

## Executive Summary & Top Recommendations

| Rank | Dataset & GitHub Source | License | Channels & Modalities | Label Type (Explicit Distinction) | Remote `Range` | VEYRA `154`-Feat / Coverage Fit | Recommended Role |
|---:|---|---|---|---|---|---|---|
| **1** | **NASA C-MAPSS Turbofan** (`aun151214/predictive-maintenance-cmapss` mirror of NASA PCoE) | `MIT` wrapper + NASA PCoE public data (`NOTICE.md`) | **21** sensors (pressure, temp, speed, fuel/ratio) + 3 settings | **Equipment degradation** (HPC/Fan RUL); zero native sensor faults | `HTTP 206` (`bytes`) | `valid=True`, `154`-col match (`PARTIAL` on 10 mapped; fits `>= 8` donor rule) | **#1 Generalization Benchmark** (multi-regime, 100–260 independent engines) |
| **2** | **HAI 23.05 Security Dataset** (`icsdataset/hai`) | `CC BY-SA 4.0` | **86** points (`hai-23.05`) / **225** (`haiend-23.05`) across 4 ICS processes (analog P/T/F/L/Vib + coils) | **Process & spoofing attacks** (cyber-physical setpoint/actuator/sensor manipulations) | `HTTP 206` via Git LFS `media.githubusercontent.com` | `valid=True`, `154`-col match (`PARTIAL` on 10 mapped analog sensors) | **#1 Cross-Modal Redundancy Benchmark** (`>> 8` analog donors under multi-channel dropout) |
| **3** | **SKAB v0.9 Water-Loop** (`waico/SKAB`) | `GPL-3.0` | **8** physical sensors (2× vibration, current, voltage, pressure, 2× temp, flow) | **Equipment / process faults** (valve closure, imbalance, leaks, cavitation); zero native sensor faults | `HTTP 206` (`bytes`) | `valid=True`, `154`-col match (`PARTIAL` `8/14`, **boundary: any fault leaves `7 < 8`**) | **#1 Physically Analogous Hardware Rig** (requires recalibrated `min_healthy < 8` adapter) |
| **4** | **Microsoft Azure PdM Telemetry** (`microsoft/sqlworkshops`) | `MIT` | **4** sensors (`volt`, `rotate`, `pressure`, `vibration`) across **100** machines | **Equipment component failures** (`comp1..4`) + error logs | `HTTP 206` (`bytes`) | `valid=True`, `INSUFFICIENT_COVERAGE` (`4 < 8` channels — honest abstention) | **Multi-Machine Drift / Abstention Stress Test** (`100` independent machines, `1 yr` hourly) |
| **5** | **CAV Sensor Anomaly Dataset** (`next-generation-mobility-systems-lab/CAV-Sensor-Anomaly-Detection-Dataset`) | `None` declared on repo (IEEE T-ITS 2019 paper) | **3** kinematic sensors (`InVehicle_Speed`, `GPS_Speed`, `InVehicle_Accel`) | **Injected sensor faults** (bias, constant/frozen, drift, instant) on real trip logs | `HTTP 206` (`bytes`) | `valid=True`, `INSUFFICIENT_COVERAGE` (`3 < 8` channels, integer `Epoch`) | **Low-Channel Sensor-Fault Detection Unit Benchmark** |
| **6** | **Gas Sensor Array Drift (UCI GSAD)** (`HakanKARASU/Gas-Sensor-Array-Drift-Dataset`) | `None` on repo (UCI ID 224/270) | **16** MOX chemical gas sensors (`128` features over 10 batches / 36 months) | Gas analyte classification (**genuine 36-month physical sensor drift**, no sensor fault flags) | `HTTP 206` (`bytes`) | `valid=True`, `154`-col match (`COMPLETE` when mapped to 14 slots) | **Genuine Long-Horizon Sensor Drift Benchmark** (unimodal chemistry only) |
| **7** | **FEMTO-ST PRONOSTIA Bearing (PHM 2012)** (`wkzs111/phm-ieee-2012-data-challenge-dataset`) | `None` on repo | **2** orthogonal accelerometers (`25.6 kHz`; `temp_*.csv` absent in `Bearing1_1` mirror) | **Bearing run-to-failure RUL** (`17` bearings, 3 loads); zero sensor faults | `HTTP 206` (`bytes`) | Requires header adapter; `INSUFFICIENT_COVERAGE` (`2 < 8`, single modality) | **High-Rate Bearing Diagnostics Only** (weak fit for multimodal `RA-EGCR`) |

> **Recommended Future External Validation Strategy:** No single public GitHub dataset provides both >=8 heterogeneous physical industrial modalities *and* naturally labelled hardware sensor failures. Combining **(1) HAI 23.05** (`CC BY-SA 4.0`, `86` points, multi-modal analog redundancy + cyber-physical spoofing) and **(2) NASA C-MAPSS `FD002`/`FD004`** (`21` sensors, `6` operating conditions, `248–260` independent engines) with leakage-safe unit-grouped VEYRA retraining provides the strongest independent benchmark, while **SKAB (`waico/SKAB`)** offers the closest small-scale hydraulic loop if an explicit SKAB profile adjusts `min_healthy_sensors` below `8`.

---

## 1. Discovery & Remote Triage Summary

Initial GitHub and web discovery across industrial multisensor, predictive maintenance, bearing, chemical drift, ICS, and sensor-fault repositories identified 12 candidate repositories. During Phase 2 GitHub REST API and HTTP inspection, **five repositories were excluded from detailed ranking** for concrete provenance/remote-access defects:
- **`castacks/alfa-dataset`** (`220 KB` repo): Hosts `README.md` and `alfa.jpg` only; raw `.bag`/`.csv` flight logs live on external links rather than GitHub.
- **`WangBiaoXJTU/xjtu-sy-bearing-datasets`** (`37 KB` repo): Hosts `README.md` pointers to external downloads rather than directly streamable CSVs.
- **`HarshRastogi-git/nasa-cmapss-hpc-feature-eng`**: `data/` contains only `.gitkeep`.
- **`tmoulahi/Dataset-for-WSN-fault-detection`**: Hosts monolithic `.rar` archives (`Gain.rar`, `Offset.rar`, etc.) unsuitable for HTTP byte-range streaming inspection.
- **`nayronmorais/DAMADICS-Benchmark`**: Hosts monolithic `89.9 MB` `all_data.zip` without unzipped inspectable CSVs or declared open-source license.

All **7 remaining candidates** host inspectable CSV/TXT data directly on GitHub (or GitHub LFS `media.githubusercontent.com`) and were remotely probed via GitHub API, `HTTP HEAD`, and `Range: bytes=0-16383` requests (`HTTP 206 Partial Content`).

---

## 2. Detailed Candidate Compatibility Profiles

### Candidate 1: NASA C-MAPSS Turbofan Engine Degradation (`aun151214/predictive-maintenance-cmapss`)
1. **Dataset Name:** Commercial Modular Aero-Propulsion System Simulation (`FD001`–`FD004`)
2. **Official Source / Repo:** Original NASA Ames PCoE; GitHub data mirror [`aun151214/predictive-maintenance-cmapss`](https://github.com/aun151214/predictive-maintenance-cmapss) (`7` stars, `main` branch, `data/raw/`)
3. **License:** `MIT` repository wrapper + explicit `LICENSE-DATA.txt` / `NOTICE.md` attributing underlying NASA Ames PCoE public data.
4. **Physical Sensor Channels:** **21** simulated physical sensor channels (`s_1`–`s_21`) plus 3 operational settings (`altitude`, `Mach`, `TRA`). *(Note: Several channels are constant in `FD001` single-regime runs and active only across `FD002`/`FD004` 6-regime runs.)*
5. **Sensor Types:** Temperatures (`T2, T24, T30, T50`), total/static pressures (`P2, P15, P30, Ps30`), rotational speeds (`Nf, Nc, NRf, NRc`), pressure/fuel ratios (`epr, phi, BPR, farB`), bleed enthalpy, coolant airflows (`W31, W32`).
6. **Sampling Rates:** Cycle-level discrete snapshots (1 sample vector per flight cycle; not sub-cycle 100 Hz waveforms).
7. **Time-Series Structure:** Multi-trajectory run-to-failure multivariate time series indexed by `(unit_nr, cycle)`. Train trajectories: `100` (`FD001`), `260` (`FD002`), `100` (`FD003`), `248` (`FD004`); paired test trajectories (`100`–`259`) truncated prior to failure with `RUL_FD00*.txt`.
8. **Operating Conditions:** `FD001`/`FD003`: 1 condition (sea level); `FD002`/`FD004`: **6 distinct flight regimes** (`altitude`, `Mach`, `TRA` combinations).
9. **Available Fault Labels:** Remaining Useful Life (RUL) countdown and fault modes (**HPC degradation** in `FD001/FD002`; **HPC + Fan degradation** in `FD003/FD004`).
10. **Equipment Faults vs Sensor Faults:** Strictly **equipment degradation** (simulated turbine component wear with baseline Gaussian sensor noise). **Contains zero native sensor-fault labels**; sensor-fault evaluation still requires controlled synthetic fault injection (`Missing`, `Freeze`, `Drift`, `Bias`, `Noise`) after engine-unit splitting.
11. **Missing-Data Characteristics:** Clean dense matrix (0 missing tokens in inspected `train_FD001.txt` sample).
12. **File Formats:** Headerless whitespace-delimited `.txt` files (`train_FD001..004.txt`, `test_FD001..004.txt`, `RUL_FD001..004.txt`).
13. **Estimated Storage Requirements:** Train subsets total **`27.16 MB`** (`FD001 = 3.52 MB`, `FD002 = 9.08 MB`, `FD003 = 4.21 MB`, `FD004 = 10.35 MB`); all 12 `.txt` files total ~`45 MB`.
14. **Remote Access Feasibility:** Excellent. `HEAD` returned `200`, `Accept-Ranges: bytes`; `Range: bytes=0-16383` returned `HTTP 206` (`bytes 0-16383/3515356`, 97 complete rows).
15. **Required VEYRA Adapter:** Thin `CmapssAdapter` assigning standard column names (`unit_nr`, `cycle`, `setting_1..3`, `s_1..s_21`), grouping splits strictly by `unit_nr` (`parent_cycle_index` equivalent) to avoid trajectory leakage, and sliding windows across cycles (or direct 1-row cycle summaries, since raw sub-cycle waveforms do not exist).
16. **Genuine External Validation Potential:** **High for cross-domain multi-regime equipment & multi-sensor reconstruction** (100–260 independent engines, 6 regimes, >20 heterogeneous physical channels), **not** an unassisted natural sensor-fault benchmark (requires synthetic fault overlay).

---

### Candidate 2: HAI 23.05 / HAIEnd 23.05 ICS Dataset (`icsdataset/hai`)
1. **Dataset Name:** HIL-based Augmented ICS (HAI) Security Dataset (`HAI 23.05` & `HAIEnd 23.05`, plus earlier `HAI 20.07`/`21.03`/`22.04`)
2. **Official Source / Repo:** [`icsdataset/hai`](https://github.com/icsdataset/hai) (ETRI, `188` stars, `master` branch)
3. **License:** **`CC BY-SA 4.0`** (verified directly in `README.md`).
4. **Physical Sensor & Control Channels:** **`86` process points** in `hai-23.05` (`225` in `haiend-23.05` including DCS logic points). Crucially, inspecting `hai-train1.csv` confirmed a **mixed set** of real physical transmitters (`P1_PIT01`, `P1_PIT02`, `P1_TIT01..03`, `P1_FT01..03`, `P1_LIT01`, `P2_SIT01`, `P2_VIBTR01..04`, `P2_VT01`, `P3_FIT01`, `P3_LIT01`, `P3_PIT01`, `P4_ST_PT01`, `P4_ST_TT01`) alongside PLC valve commands, binary pump relays, and HIL setpoints (`x1001..`).
5. **Sensor Types:** Pressure (`bar`/process pressure), temperature, liquid level, flow rate, turbine speed, vibration, voltage, plus valve position feedback & HIL power load.
6. **Sampling Rates:** `1 Hz` (`timestamp` formatted `YYYY-MM-DD HH:MM:SS`).
7. **Time-Series Structure:** Continuous long multi-file campaigns (`hai-train1..4.csv`, `hai-test1..2.csv`, paired `label-test1..2.csv`).
8. **Operating Conditions:** Dynamic coupled closed-loop operating schedules across 4 subsystems: Emerson Boiler (`P1`), GE Turbine rotor kit (`P2`), FESTO Water Treatment (`P3`), and HIL Hydropower/Thermal Power Simulator (`P4`).
9. **Available Fault Labels:** Binary `0/1` cyber-physical anomaly labels (`label-test1.csv`, `label-test2.csv`) with attack type specifications in `hai_dataset_technical_details.pdf`.
10. **Equipment Faults vs Sensor Faults:** **Cyber-physical ICS process & spoofing attacks** (e.g., forged transmitter signals, manipulated setpoints, valve overrides) — **NOT natural physical wear-out or unlabelled sensor hardware failures**, though spoofed transmitter channels test sensor-integrity vs controller-consistency divergence.
11. **Missing-Data Characteristics:** Clean `1 Hz` dense numeric CSVs (`0` NaNs observed in inspected slice; discrete flags mixed with continuous transmitters).
12. **File Formats:** `.csv` (`hai-22.04`, `hai-23.05`, `haiend-23.05` via Git LFS) and `.csv.gz` (`hai-20.07`, `hai-21.03` stored directly in Git).
13. **Estimated Storage Requirements:** Full repo `~533 MB`; single `hai-23.05/hai-train1.csv` = **`162.4 MB`** (`162,418,984` bytes); `label-test1.csv` = **`1.24 MB`**.
14. **Remote Access Feasibility:** Verified! GitHub API returns 133-byte LFS pointers on `hai-23.05`, **but resolving `https://media.githubusercontent.com/media/icsdataset/hai/master/hai-23.05/hai-train1.csv` supports full `HTTP 206 Partial Content` streaming** (`Accept-Ranges: bytes`).
15. **Required VEYRA Adapter:** Must filter out discrete binary coils/setpoints (`P2_OnOff`, `AutoGO`, `x1001_*`, `_HH`) so only continuous physical transmitters (`~20–30` analog streams) enter VEYRA feature extraction, and build fixed 60-second windows (`60 × 1 Hz`) with purged block splits (`>= 60 s` margin).
16. **Genuine External Validation Potential:** **Very High for multi-modal cross-process redundancy (`>= 20` physical sensors >> 8)** and `EvidenceGate` spoofing resilience; limited by single testbed identity and attack-centric labels.

---

### Candidate 3: SKAB v0.9 — Skoltech Anomaly Benchmark (`waico/SKAB`)
1. **Dataset Name:** Skoltech Anomaly Benchmark (`SKAB v0.9`)
2. **Official Source / Repo:** [`waico/SKAB`](https://github.com/waico/SKAB) (`413` stars, `DOI: 10.34740/kaggle/dsv/1693952`)
3. **License:** **`GPL-3.0`** (note: copyleft considerations if distributing derived code).
4. **Physical Sensor Channels:** **8** physical sensors. *(Schema discrepancy detected during Phase 2 inspection: `README.md` documents the 8th column as `RateRMS`, whereas actual CSVs use **`Volume Flow RateRMS`**!)*
5. **Sensor Types:** `Accelerometer1RMS` (`g`), `Accelerometer2RMS` (`g`), `Current` (`A`), `Pressure` (`bar`), `Temperature` (`°C` motor body), `Thermocouple` (`°C` loop fluid), `Voltage` (`V`), `Volume Flow RateRMS` (`l/min`) — spanning all **5 VEYRA physical modalities**.
6. **Sampling Rates:** Nominal `~1 Hz` (`YYYY-MM-DD hh:mm:ss`). *(Phase 2 inspection of `anomaly-free.csv` revealed non-uniform timestamp gaps, e.g., `13:30:47 -> 13:30:48 -> 13:30:50` with `13:30:49` skipped.)*
7. **Time-Series Structure:** 35 separate experimental runs: `anomaly-free.csv` (`815 KB`), `valve1/` (`16` CSVs), `valve2/` (`4` CSVs), `other/` (`14` CSVs).
8. **Operating Conditions:** Normal water circulation vs inlet/outlet valve throttling (`valve1`/`valve2`), rotor imbalance, fluid leaks, cavitation, and temperature spikes (`other`).
9. **Available Fault Labels:** Per-timestamp `anomaly` (`0/1`) and `changepoint` (`0/1`).
10. **Equipment Faults vs Sensor Faults:** **Equipment / hydraulic-loop process anomalies** — **NOT sensor hardware failures**.
11. **Missing-Data Characteristics:** Irregular time grid (dropped 1-s rows verified in `anomaly-free.csv`), no literal `NaN`s in inspected `valve1/0.csv` slice.
12. **File Formats:** **Semicolon-delimited (`;`) `.csv`** (`datetime;Accelerometer1RMS;...`).
13. **Estimated Storage Requirements:** **`~34 MB`** full repository (~`4 MB` CSV data alone; `70–125 KB` per experiment CSV).
14. **Remote Access Feasibility:** Excellent. `raw.githubusercontent.com` returned `HTTP 206 Partial Content` (`Accept-Ranges: bytes`).
15. **Required VEYRA Adapter:** Semicolon delimiter handling + timestamp gap/resampling check + **critical redundancy boundary (`n_channels = 8 == min_healthy_sensors`)**: because SKAB has only 8 physical sensors, losing even 1 sensor leaves `7 < 8`, causing `EvidenceGate` to mark all 8 sensors `per_sensor_donor_eligible = False` (`REJECT`) unless a dedicated SKAB calibration reduces `min_healthy_sensors` (e.g., to `6`).
16. **Genuine External Validation Potential:** **Strong physical similarity** to UCI Hydraulic Systems (`water loop + vibration + motor power + flow + pressure + temp`), ideal for **physical-rig transfer studies**, limited by small 8-sensor redundancy budget and equipment-only labels.

---

### Candidate 4: Microsoft Azure Predictive Maintenance Telemetry (`microsoft/sqlworkshops`)
1. **Dataset Name:** Azure Machine Learning Predictive Maintenance Sample (`PdM_telemetry.csv` + relational tables)
2. **Official Source / Repo:** [`microsoft/sqlworkshops`](https://github.com/microsoft/sqlworkshops/tree/master/SQLServerAndAzureMachineLearning/ML%20Services%20for%20SQL%20Server/data) (`779` stars)
3. **License:** **`MIT`** (permissive commercial & academic use).
4. **Physical Sensor Channels:** **4** telemetry sensors (`volt`, `rotate`, `pressure`, `vibration`).
5. **Sensor Types:** Voltage, rotational speed (`RPM`), pressure, vibration.
6. **Sampling Rates:** `1 sample/hour` (`1/3600 Hz`), hourly timestamps over full year `2015-01-01` to `2016-01-01`.
7. **Time-Series Structure:** Multi-machine fleet (`machineID = 1..100`, `876,100` rows in `PdM_telemetry.csv`) linked by `(datetime, machineID)` to `PdM_machines.csv` (`model1..model4`, `age`), `PdM_errors.csv`, `PdM_maint.csv`, and `PdM_failures.csv`.
8. **Operating Conditions:** 4 machine models (`model1`–`model4`) & machine age (`0–20+` yrs).
9. **Available Fault Labels:** Component failure events (`comp1..comp4`), pre-failure error codes (`error1..error5`), and maintenance replacements.
10. **Equipment Faults vs Sensor Faults:** Strictly **machine-component failures** + error logs (**NOT sensor failures**).
11. **Missing-Data Characteristics:** Clean hourly grid in inspected slice.
12. **File Formats:** Standard comma-separated `.csv` (`PdM_telemetry.csv` `80.14 MB`).
13. **Estimated Storage Requirements:** **`~80.4 MB`** across the 5 PdM CSVs (`80.14 MB` telemetry + `< 260 KB` metadata/labels).
14. **Remote Access Feasibility:** Excellent (`HTTP 206`, `Accept-Ranges: bytes`).
15. **Required VEYRA Adapter:** Group splits strictly by `machineID` (zero cross-machine leakage). With only **4 channels**, VEYRA natively returns `INSUFFICIENT_COVERAGE` (`< 8` channels), making Azure PdM useful for **100-machine equipment failure & abstention boundary testing**, not 8+ donor `RA-EGCR` reconstruction.
16. **Genuine External Validation Potential:** Moderate-to-low for `RA-EGCR` sensor reconstruction (only 4 sensors), high for **independent 100-machine fleet split validation**.

---

### Candidate 5: CAV Sensor Anomaly Detection Dataset (`next-generation-mobility-systems-lab/CAV-Sensor-Anomaly-Detection-Dataset`)
1. **Dataset Name:** Connected & Automated Vehicle (CAV) Sensor Anomaly Detection Dataset (Van Wyk et al., IEEE T-ITS 2019)
2. **Official Source / Repo:** [`next-generation-mobility-systems-lab/CAV-Sensor-Anomaly-Detection-Dataset`](https://github.com/next-generation-mobility-systems-lab/CAV-Sensor-Anomaly-Detection-Dataset) (`8` stars)
3. **License:** **`None` declared** in GitHub repository (citation to IEEE T-ITS 2019 required).
4. **Physical Sensor Channels:** **3** sensors (`InVehicle_Longitudinal_Speed`, `GPS_Speed`, `InVehicle_Longitudinal_Accel`).
5. **Sensor Types:** Wheel/CAN odometry speed, GPS speed, longitudinal accelerometer.
6. **Sampling Rates:** Unstamped discrete epoch index (`Epoch = 0, 1, 2, ...`; `0.1 s` / `10 Hz` nominal in cited SPMD trace, not encoded as ISO timestamps in CSV).
7. **Time-Series Structure:** Continuous road trip CSV (`Data without anomalies.csv` = `1.93 MB`, `~59k+` epochs) plus `Single Anomaly Types/` (`Bias attack`, `Constant attack`, `Drift attack`, `Instant attack`) and `Mixed Anomaly Types/`.
8. **Operating Conditions:** Real Safety Pilot Model Deployment (SPMD) urban/highway driving speed/acceleration variations.
9. **Available Fault Labels:** Explicit **sensor-anomaly class, start/duration folders** (`0_1_dur_10`, `0_3_dur_10`, `0_5_dur_3`, etc.).
10. **Equipment Faults vs Sensor Faults:** **Synthetically injected sensor anomalies (bias, constant/frozen, drift, instant) overlaid on real CAV road-trip telemetry** — directly targets **sensor integrity** rather than vehicle mechanical wear.
11. **Missing-Data Characteristics:** Continuous numeric stream (`0` NaNs in `Data without anomalies.csv` slice).
12. **File Formats:** Standard `.csv` (`Epoch`, 3 float columns), `.docx`, `.ipynb`.
13. **Estimated Storage Requirements:** **`~3.5 MB`** whole repo (`1.93 MB` clean CSV + attack variants).
14. **Remote Access Feasibility:** High (`HTTP 206`, `bytes 0-16383/1932257`, 409 rows read cleanly).
15. **Required VEYRA Adapter:** Requires `Epoch` -> synthetic time index conversion and falls well below VEYRA's `8`-sensor / `3`-modality threshold (`INSUFFICIENT_COVERAGE`).
16. **Genuine External Validation Potential:** Useful **solely as a secondary low-channel detector stress test** for bias/frozen/drift/instant sensor faults on non-hydraulic field telemetry; cannot evaluate multi-modal `EvidenceGate` redundancy (`3` channels only).

---

### Candidate 6: Gas Sensor Array Drift Dataset (`HakanKARASU/Gas-Sensor-Array-Drift-Dataset`)
1. **Dataset Name:** UCI Gas Sensor Array Drift Dataset (GSAD, Vergara et al. 2012)
2. **Official Source / Repo:** [`HakanKARASU/Gas-Sensor-Array-Drift-Dataset`](https://github.com/HakanKARASU/Gas-Sensor-Array-Drift-Dataset) (mirrors UCI ID `224`/`270`, `5` stars)
3. **License:** **`None` declared** on GitHub mirror (underlying UCI GSAD is public research data).
4. **Physical Sensor Channels:** **16** MOX gas sensors (`8` steady-state + EMA transient features per sensor = `128` features).
5. **Sensor Types:** Metal-oxide (`MOX`) chemoresistive sensors (**1 single chemical modality**).
6. **Sampling Rates:** Irregular measurement events across `10` chronological batches spanning **`36` months**.
7. **Time-Series Structure:** Batch-grouped tabular events (`13,910` samples total; `Batch ID` `1..10`, `gas_label`, `concentration`, `feature_1..feature_128`).
8. **Operating Conditions:** 6 gases (`Ethanol`, `Ethylene`, `Ammonia`, `Acetaldehyde`, `Acetone`, `Toluene`) at varying concentrations across 3 years of sensor aging.
9. **Available Fault Labels:** Analyte gas identity and ppm concentration (**no per-sensor binary fault mask**, though batches `1 -> 10` measure **genuine long-term physical sensor drift**).
10. **Equipment Faults vs Sensor Faults:** **Genuine physical chemical-sensor aging/drift** across `36` months, **without** per-channel ground-truth binary failure annotations.
11. **Missing-Data Characteristics:** Clean `gas_sensor_data.csv` (`17.50 MB`); original `batch1..10.dat` in LibSVM sparse format.
12. **File Formats:** Standard `.csv` (`17.50 MB`) + `.dat` (`batch1..10.dat`).
13. **Estimated Storage Requirements:** **`~19.9 MB`** repository (`17.50 MB` unified CSV).
14. **Remote Access Feasibility:** Verified (`HTTP 206`, `bytes 0-16383/17497052`).
15. **Required VEYRA Adapter:** Requires mapping pre-computed MOX feature vectors (`feature_1..feature_128`) without raw waveform cycles and fails VEYRA's multi-modality requirement (`>= 3` physical modalities) because all 16 sensors measure the **same** chemical gas-resistance modality.
16. **Genuine External Validation Potential:** Valuable **solely for unidirectional long-term real sensor-drift robustness research**, **not** suited for VEYRA's cross-modal `EvidenceGate`.

---

### Candidate 7: FEMTO-ST PRONOSTIA Bearing Dataset (`wkzs111/phm-ieee-2012-data-challenge-dataset`)
1. **Dataset Name:** IEEE PHM 2012 Data Challenge / PRONOSTIA Bearing Run-to-Failure Dataset
2. **Official Source / Repo:** [`wkzs111/phm-ieee-2012-data-challenge-dataset`](https://github.com/wkzs111/phm-ieee-2012-data-challenge-dataset) (`155` stars)
3. **License:** **`None` declared** in GitHub repo (`README.md` cites IEEE PHM 2012 Challenge).
4. **Physical Sensor Channels:** **2** orthogonal accelerometers (`horiz_acc`, `vert_acc`) verified in `Learning_set/Bearing1_1/`. *(Audit catch: although PRONOSTIA hardware also logged RTD temperature on select runs, `temp_files = 0` in `Learning_set/Bearing1_1` — 1,000 files checked.)*
5. **Sensor Types:** Vibration (`g`), 2 axes (`1` modality only).
6. **Sampling Rates:** `25.6 kHz` (captured in 0.1-s bursts of `2,560` samples every `10 s`).
7. **Time-Series Structure:** `17` independent bearings (`6` `Learning_set`, `11` `Test_set`/`Full_Test_Set`), each consisting of hundreds/thousands of snapshot CSVs (`Bearing1_1` = `1,000` CSVs).
8. **Operating Conditions:** `3` speed/radial-load pairs (`1800 rpm / 4000 N`, `1650 rpm / 4200 N`, `1500 rpm / 5000 N`).
9. **Available Fault Labels:** Run-to-failure Remaining Useful Life (RUL) & natural bearing degradation trajectories.
10. **Equipment Faults vs Sensor Faults:** Strictly **natural mechanical bearing degradation** — zero sensor-fault annotations.
11. **Missing-Data Characteristics:** Clean numeric floats in inspected `acc_00001.csv`.
12. **File Formats:** Headerless 6-column `.csv` (`hour,min,sec,usec,horiz_acc,vert_acc`, `~78 KB` each).
13. **Estimated Storage Requirements:** **`~495 MB`** full repository.
14. **Remote Access Feasibility:** Supported (`HTTP 206`, `bytes 0-8191/78393`), though spread across thousands of small files (`1,000` files in `Bearing1_1` alone).
15. **Required VEYRA Adapter:** Must synthesize headers and parse `(hour, min, sec, usec)` into cycle timestamps; fails `>= 8` sensors & `>= 3` modalities (`2` vibration axes -> `INSUFFICIENT_COVERAGE`).
16. **Genuine External Validation Potential:** Low for multi-modal VEYRA sensor fusion (`1` modality, `2` channels); useful only for standalone bearing degradation feature baselines.

---

## 3. Phase 4: Remote In-Memory Compatibility Results (`<= 16 KB` HTTP `Range` Slices)

All tests below streamed strictly `<= 16 KB` slices in memory into `src/veyra/product/ingest_uploaded_files(..., missing_policy="preserve")` and verified exact output schemas against `get_augmented_feature_columns()` (`154` features = `98` stats + `56` missingness) with zero model runs or modifications:

| Dataset | HTTP `Range` Status | Rows Parsed (`<=16 KB`) | Timestamp Detected (`timestamp_col`) | `ingest_uploaded_files` Valid | Extracted `feature_df` Shape & 154-Col Match | Observed VEYRA `CoverageStatus` & Findings |
|---|---|---:|---|---|---|---|
| **`SKAB` (`valve1/0.csv`)** | `206` (`0-16383/110346`) | 169 | `'datetime'` | `True` | `(1, 154)` — Exact `154`-col match (`True`) | Clean 8-ch mapped -> `PARTIAL` (`8/14` ch, `5/5` mod), **yet any single-sensor dropout leaves `per_sensor_donor_eligible = False` (`7 < 8`)**. With 16 injected NaNs on `Pressure`: `PS1_missing_fraction = 0.0947` preserved cleanly. |
| **`HAI 23.05` (`hai-train1.csv`)** | `206` (`0-16383/162418984`) | 27 | `'timestamp'` | `True` | `(1, 154)` — Exact `154`-col match (`True`) | Mapped `10/86` analog transmitters (`PS1..PS5, FS1..FS2, TS1..TS2, VS1`) -> `PARTIAL`, leaves `>10` additional analog channels usable. |
| **`C-MAPSS` (`train_FD001.txt`)** | `206` (`0-16383/3515356`) | 97 (Unit `1`) | `None` (cycle int adapter needed) | `True` | `(1, 154)` — Exact `154`-col match (`True`) | Mapped `10/21` sensors -> `PARTIAL`, clean 154-col output once headerless spaces are column-named. |
| **`Gas Drift` (`gas_sensor_data.csv`)** | `206` (`0-16383/17497052`) | 11 | `None` (Batch ID `1..10`) | `True` | `(1, 154)` — Exact `154`-col match (`True`) | Mapped `14` MOX features -> `COMPLETE` syntactically, but unimodal chemistry violates physical modality diversity semantically. |
| **`Azure PdM` (`PdM_telemetry.csv`)** | `206` (`0-16383/80142329`) | 180 (`machineID=1`) | `'datetime'` | `True` | `(1, 154)` | **`INSUFFICIENT_COVERAGE`** (`4 < 8` channels): VEYRA abstains honestly rather than hallucinating missing channels. |
| **`CAV Sensor` (`Data without anomalies.csv`)** | `206` (`0-16383/1932257`) | 409 | `None` (`Epoch` int) | `True` | `(1, 154)` | **`INSUFFICIENT_COVERAGE`** (`3 < 8` channels): abstention triggered cleanly. |
| **`PRONOSTIA` (`acc_00001.csv`)** | `206` (`0-8191/78393`) | 306 | `None` (`h,m,s,us` headerless) | `True` *(after synthetic header)* | `(1, 154)` | Raw headerless fails unmapped (`no mappable sensors`); mapped -> **`INSUFFICIENT_COVERAGE`** (`2 < 8` channels, single vibration modality). |

---

## 4. Ranking Rubric & Comparative Matrix

Scoring (`1–5` scale per criterion, higher = better; weighted strictly toward `SNH-AI-04 SenseFusion` fit, provenance quality, and leakage-safe independence from UCI ID `447`):

| Candidate | SenseFusion Fit | Ground-Truth Clarity | Modality Diversity | Independence from UCI 447 | Reproducibility & License | Streamability / No Full DL | Low Integration Effort | **Weighted Assessment** |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| **1. NASA C-MAPSS (`FD001–FD004`)** | 5 | 4 *(equip. RUL only)* | 5 *(T, P, speed, flow/ratio)* | 5 *(turbofan fleet)* | 5 (`MIT` + NASA PCoE) | 5 (`HTTP 206`, `27 MB` train) | 4 | **Top Overall External Generalization Target** |
| **2. HAI 23.05 (`icsdataset/hai`)** | 5 | 4 *(cyber-phys. attack)* | 5 *(4 industrial sub-plants)* | 5 *(power/water HIL)* | 5 (`CC BY-SA 4.0`) | 4 (`HTTP 206` LFS, `162 MB`/file) | 3 *(must strip discrete PLC coils)* | **Top Cross-Modal Donor-Redundancy Target** |
| **3. SKAB v0.9 (`waico/SKAB`)** | 4 *(`8-ch` tight edge)* | 4 *(valve/pump anomalies)* | 5 *(all 5 VEYRA modalities)* | 5 *(Skoltech water loop)* | 4 (`GPL-3.0`, README typo) | 5 (`HTTP 206`, `34 MB` total) | 4 *(`;` sep + `min_healthy<8`)* | **Top Structurally Analogous Fluid Testbed** |
| **4. Microsoft Azure PdM** | 3 *(`4 ch` < 8)* | 4 *(100-machine failures)* | 4 *(volt, rot, press, vib)* | 5 *(fleet telemetry)* | 5 (`MIT`) | 5 (`HTTP 206`, `80 MB`) | 4 *(`machineID` join)* | **Best Multi-Machine Fleet / Abstention Stress Set** |
| **5. Gas Sensor Array Drift** | 3 *(1 modality)* | 3 *(real 36-mo drift, no mask)* | 1 *(MOX chemical only)* | 5 *(chem. chamber)* | 3 (`None` on repo; UCI 224) | 5 (`HTTP 206`, `20 MB`) | 3 *(batch-grouped pre-feats)* | **Specialized Real-Sensor-Drift Study** |
| **6. CAV Sensor Anomaly Dataset** | 3 *(`3 ch` < 8)* | 5 *(explicit sensor fault types)* | 2 *(speed + accel)* | 5 *(automotive GPS/CAN)* | 3 (`None` on repo) | 5 (`HTTP 206`, `3.5 MB`) | 3 *(nested folders, `Epoch`)* | **Specialized Low-Channel Sensor-Fault Unit Suite** |
| **7. FEMTO PRONOSTIA Bearing** | 2 *(`2 ch`, 1 mod)* | 4 *(bearing RUL)* | 1 *(accel only in mirror)* | 5 *(bearing rig)* | 2 (`None` on repo; no temp files) | 3 (`~495 MB`, thousands CSVs) | 2 *(headerless HMSU parse)* | **Out-of-Scope for Multimodal Fusion** |

---

## 5. Honest Limitations & Next Steps Before Any Acquisition

1. **No External Validation Claimed Here:** Only `<= 16 KB` remote byte-range schema probes were executed. No VEYRA model was trained or evaluated on any of these 7 datasets.
2. **Domain Re-Training Required:** VEYRA's frozen `HistGradientBoosting` detectors, cross-modal reconstructors, and regime conformal quantiles were trained exclusively on **UCI Hydraulic Systems (ID `447`)** channel scales and physics; evaluating on NASA C-MAPSS, HAI, or SKAB requires training/calibrating cleanly on that target dataset's **own** leakage-safe `train`/`val` splits (`unit_nr` for C-MAPSS, contiguous purged time blocks for HAI, experiment-file holdout for SKAB).
3. **Recommended Next Experiment (Once Explicit Approval Is Granted):** Acquire **NASA C-MAPSS `FD002`/`FD004` (`23.6 MB`)** and **`HAI 23.05` (`hai-train1`, `hai-test1`, `label-test1`)** into isolated `data/external/`, implement group-aware adapters, and evaluate VEYRA's architecture on independent non-UCI systems without mixing feature distributions or compromising the frozen hackathon submission.
