# VEYRA Dataset Attribution & Integrity Record

**Primary Benchmark Dataset:** Condition Monitoring of Hydraulic Systems  
**Source Repository:** UC Irvine Machine Learning Repository (`UCI Dataset ID 447`)  
**DOI:** `10.24432/C5CW21`  
**Licence:** Creative Commons Attribution 4.0 International (`CC BY 4.0`)  
**Creators / Original Citation:** Nikolai Helwig, Eliseo Pignanelli, Andreas Schütze (Saarland University, ZeMA gGmbH) — *"Condition Monitoring of a Complex Hydraulic System Using Multivariate Statistics"*, Proc. IEEE I2MTC 2015, pp. 210–215.

---

## Verified Local Acquisition & Schema Summary

- **Archive Location:** `data/raw/uci_hydraulic_447/archive/condition+monitoring+of+hydraulic+systems.zip` (`76,601,704` bytes, SHA-256 `24128AAD2EE45EEA7E6B63EBBD9992CDF25D0483A2CEBEFBFC13BC69079AF1F2`)
- **Ground-Truth Condition Profile:** `data/raw/uci_hydraulic_447/extracted/profile.txt` (`31,196` bytes, SHA-256 `867987CA884B2F0FD607AD3918329EBA887D095AF2BEFA21122CEA518EAA584A`; `2,205` cycles × `5` integer columns: cooler condition, valve condition, internal pump leakage, hydraulic accumulator, stable flag).
- **Raw Sensor Inventory Used (`14` Physical Channels, `D012`):**
  - **Pressure (`bar`, `100 Hz`, `6,000` samples/cycle):** `PS1`–`PS6` (`6` channels)
  - **Electrical Motor Power (`W`, `100 Hz`, `6,000` samples/cycle):** `EPS1` (`1` channel)
  - **Volume Flow (`l/min`, `10 Hz`, `600` samples/cycle):** `FS1`, `FS2` (`2` channels)
  - **Temperature (`degC`, `1 Hz`, `60` samples/cycle):** `TS1`–`TS4` (`4` channels)
  - **Vibration (`mm/s`, `1 Hz`, `60` samples/cycle):** `VS1` (`1` channel)
  - **Total Raw Physical Samples Inspected:** `95,917,500` finite `float64` samples (`0` NaN, `0` Inf; `1,238` native `PS4` zero-variance idle cycles preserved).
- **Excluded Virtual / Derived Channels (`D012`):** `CE.txt`, `CP.txt`, and `SE.txt` (`60` samples/cycle each) are excluded at ingestion and modeling boundaries to eliminate cross-channel formula circularity and target leakage.
- **Label Provenance Separation (`D004`, `D005`):** All equipment-health target labels come strictly from UCI `profile.txt`; all labelled sensor-fault masks, fault families, and recovery episodes are synthetically generated under `src/veyra/synthetic/` with explicit identification.
