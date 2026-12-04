# UCI Condition Monitoring of Hydraulic Systems — Dataset Validation Report

**Task IDs:** `T004`, `T005`  
**Dataset:** Condition Monitoring of Hydraulic Systems (UCI Machine Learning Repository, ID: `447`)  
**Status:** Acquired and validated (`data/raw/uci_hydraulic_447/`); raw data preserved untouched. No processed datasets, splits, or synthetic fault datasets have been created, and no model performance has been established.

---

## 1. Dataset Identity, Source, and Licence

| Property | Verified Value |
|---|---|
| Official Title | Condition monitoring of hydraulic systems |
| Repository & ID | UCI Machine Learning Repository, ID `447` |
| DOI | `10.24432/C5CW21` |
| Licence | Creative Commons Attribution 4.0 International (`CC BY 4.0`) |
| Creators | Nikolai Helwig, Eliseo Pignanelli, Andreas Schütze (ZeMA gGmbH / Saarland University) |
| Donors | M. Bastuck, T. Schneider (April 2018) |
| Primary Citation | Helwig, N., Pignanelli, E., & Schütze, A. (2015). *Condition Monitoring of a Complex Hydraulic System Using Multivariate Statistics*. Proc. IEEE I2MTC 2015, Pisa, Italy, pp. 210–215. DOI: `10.1109/I2MTC.2015.7151267` |
| Related Publications | Helwig & Schütze (2015), *SENSOR 2015*, DOI: `10.5162/sensor2015/D8.1`; Schneider, Helwig, & Schütze (2017), *tm - Technisches Messen*, 84(3), 198–206, DOI: `10.1515/teme-2016-0072` |

---

## 2. Raw File Inventory and Integrity Checksums

All raw artifacts reside under `data/raw/uci_hydraulic_447/` and remain unmodified. The extracted directory (`20` files) matches the contents of the downloaded zip archive (`20` files, exact filenames and byte sizes).

### 2.1 Archive and Metadata Files

| File Path | Size (bytes) | SHA-256 |
|---|---:|---|
| `data/raw/uci_hydraulic_447/archive/condition+monitoring+of+hydraulic+systems.zip` | 76,601,704 | `24128aad2ee45eea7e6b63ebbd9992cdf25d0483a2cebefbfc13bc69079af1f2` |
| `data/raw/uci_hydraulic_447/extracted/profile.txt` | 31,196 | `867987ca884b2f0fd607ad3918329eba887d095af2befa21122cea518eaa584a` |
| `data/raw/uci_hydraulic_447/extracted/description.txt` | 4,044 | `a115e362976a4532bc7d28c471caa257514584bb3f4f6f06f760ca1236761a63` |
| `data/raw/uci_hydraulic_447/extracted/documentation.txt` | 4,719 | `9fe5ce23d5b850df9bf38335588aa98601475b42b7551d10e84b1d075f7b62b4` |

### 2.2 Sensor Channel Files (17 Channels)

| Channel | File | Size (bytes) | SHA-256 |
|---|---|---:|---|
| `PS1` | `extracted/PS1.txt` | 91,391,892 | `168e2e663bb511043a15a9c978b93a6e0280b27b113133d0a26f738170af39c0` |
| `PS2` | `extracted/PS2.txt` | 82,373,611 | `2c283dac9a874828ac98badd172a136d52b1de580afb05311c47dc02e5e420c5` |
| `PS3` | `extracted/PS3.txt` | 69,916,801 | `e671e83d99f37bcfe001fed22cb429002a9da8cad026f8abe4c1b7b284c8637f` |
| `PS4` | `extracted/PS4.txt` | 46,698,180 | `fb58417e4a2c4f11d5614b31813b6942eb97f50690688d045090e3e4db2b252f` |
| `PS5` | `extracted/PS5.txt` | 77,776,429 | `42b08cddc1fda06ae0b1c665e208680deb7ad1fff9b9cd9b9879a5820fdf4eca` |
| `PS6` | `extracted/PS6.txt` | 77,875,407 | `9588d363210ab250cf179d930b6b8831643b55bfd8460e54374df18f37456573` |
| `EPS1` | `extracted/EPS1.txt` | 87,411,594 | `2a8d13ca793bb36c0ec4afd27b0103b97b3c1b5a176677be5e7a2ae98c277ab9` |
| `FS1` | `extracted/FS1.txt` | 7,581,926 | `7ff09b17047f776befc136b7902bc7bd4419f96dc107a7ae94d8c412effe0375` |
| `FS2` | `extracted/FS2.txt` | 8,271,923 | `5ee983f88e15ee054846b183224ebcab568b07e3bbe70a4f7f838e603cf1177f` |
| `TS1` | `extracted/TS1.txt` | 904,586 | `49cae5e9013d8e230698d95f53a98bb77fedfe3c86985b812cf701dcc9ef06d8` |
| `TS2` | `extracted/TS2.txt` | 910,594 | `34115a5b86886d83c0592c1ed259605634a8c83d3a051e97bf3e5790f1db58fa` |
| `TS3` | `extracted/TS3.txt` | 908,805 | `cc271852b4caad39a3b8f5c36d948b57f6cab761dad8b4c7bdd7cb7e99c0b980` |
| `TS4` | `extracted/TS4.txt` | 910,127 | `548b903f7cd4ea7f2497c0063bdda4bdf8793d55ff43a7d694b8cb835eaf2f55` |
| `VS1` | `extracted/VS1.txt` | 778,499 | `a6227d9bcb807ee9835c32e73834d3eb9262f0f5cad1b176ca10c473ced25e99` |
| `CE` | `extracted/CE.txt` | 911,516 | `2adc6e258be8e3b7a303b7962f485a7984099cea21248c3bf9f18c7d87283c09` |
| `CP` | `extracted/CP.txt` | 779,343 | `63f60132cb5a30879c6f5c73640a39c69e416013195fe62dafe5133b0747baf4` |
| `SE` | `extracted/SE.txt` | 824,838 | `4c04994cb28b82c001b4931acecf8099e9fe5c864f361c0a7435fbf8745361a1` |

---

## 3. Structural Validation

- **Total channels:** `17` (`14` physical sensor channels + `3` virtual/derived channels `CE`, `CP`, `SE`).
- **Cycle count:** `2,205` fixed-duration `60 s` constant load cycles per channel.
- **Sampling rates and per-cycle dimensionality:**
  - `7 × 100 Hz` (`6,000` samples/cycle): `PS1`, `PS2`, `PS3`, `PS4`, `PS5`, `PS6`, `EPS1` (`42,000` attributes/cycle)
  - `2 × 10 Hz` (`600` samples/cycle): `FS1`, `FS2` (`1,200` attributes/cycle)
  - `8 × 1 Hz` (`60` samples/cycle): `TS1`, `TS2`, `TS3`, `TS4`, `VS1`, `CE`, `CP`, `SE` (`480` attributes/cycle)
  - **Total attributes per cycle:** `43,680` (`42,000 + 1,200 + 480`).
- **Format uniformity:** Every sensor `.txt` file is tab-delimited with exactly `2,205` rows and a constant column count per row matching its sampling rate (`6000`, `600`, or `60`).
- **Target matrix (`profile.txt`):** Tab-delimited, shape `(2205, 5)`, `11,025` finite integer values.
- **Duplicate check:** Hashing the full 17-channel record per row yields `2,205 / 2,205` unique cycles (zero exact duplicate cycles).

---

## 4. Exhaustive Numeric Validation

Every element across all 17 sensor matrices (`2,205 × 43,680 = 96,314,400` `float64` values) and `profile.txt` (`11,025` integers) was parsed and verified:
- **NaN count:** `0`
- **Inf count:** `0`
- **Missing / blank tokens:** `0`

### 4.1 Per-Channel Numeric Summary

| Channel | Physical Quantity | Unit | Rate | Shape | Type | Min | Max | Mean | Std | Zero-Var Rows |
|---|---|---|---:|---|---|---:|---:|---:|---:|---:|
| `PS1` | Pressure | bar | 100 Hz | `(2205, 6000)` | Physical | 133.1300 | 191.9200 | 160.4853 | 16.1333 | 0 |
| `PS2` | Pressure | bar | 100 Hz | `(2205, 6000)` | Physical | 0.0000 | 167.7700 | 109.3799 | 48.1032 | 0 |
| `PS3` | Pressure | bar | 100 Hz | `(2205, 6000)` | Physical | 0.0000 | 18.8280 | 1.7532 | 0.9347 | 0 |
| `PS4` | Pressure | bar | 100 Hz | `(2205, 6000)` | Physical | 0.0000 | 10.2660 | 2.6003 | 4.2976 | 1,238 |
| `PS5` | Pressure | bar | 100 Hz | `(2205, 6000)` | Physical | 8.3180 | 10.0410 | 9.1633 | 0.5766 | 0 |
| `PS6` | Pressure | bar | 100 Hz | `(2205, 6000)` | Physical | 8.2680 | 9.9100 | 9.0794 | 0.5499 | 0 |
| `EPS1` | Motor power | W | 100 Hz | `(2205, 6000)` | Physical | 2097.8000 | 2995.2000 | 2495.5092 | 218.2222 | 0 |
| `FS1` | Volume flow | l/min | 10 Hz | `(2205, 600)` | Physical | 0.0000 | 20.4790 | 6.1985 | 3.2138 | 0 |
| `FS2` | Volume flow | l/min | 10 Hz | `(2205, 600)` | Physical | 8.7640 | 10.4530 | 9.6495 | 0.4495 | 0 |
| `TS1` | Temperature | °C | 1 Hz | `(2205, 60)` | Physical | 34.9840 | 58.2070 | 45.4246 | 7.9925 | 0 |
| `TS2` | Temperature | °C | 1 Hz | `(2205, 60)` | Physical | 40.7070 | 62.1760 | 50.3660 | 7.3956 | 0 |
| `TS3` | Temperature | °C | 1 Hz | `(2205, 60)` | Physical | 38.1450 | 59.5390 | 47.6621 | 7.4506 | 0 |
| `TS4` | Temperature | °C | 1 Hz | `(2205, 60)` | Physical | 30.3550 | 53.1450 | 40.7357 | 8.1063 | 0 |
| `VS1` | Vibration | mm/s | 1 Hz | `(2205, 60)` | Physical | 0.4830 | 2.5460 | 0.6133 | 0.0805 | 0 |
| `CE` | Cooling efficiency (virtual) | % | 1 Hz | `(2205, 60)` | **Virtual (Excluded)** | 17.0420 | 48.7770 | 31.2991 | 11.5779 | 0 |
| `CP` | Cooling power (virtual) | kW | 1 Hz | `(2205, 60)` | **Virtual (Excluded)** | 1.0160 | 2.9090 | 1.8084 | 0.2793 | 0 |
| `SE` | Efficiency factor | % | 1 Hz | `(2205, 60)` | **Virtual (Excluded)** | 0.0000 | 100.6000 | 55.2879 | 25.6422 | 0 |

### 4.2 Notable Empirical Channel Observations

- **`PS4` zero-variance cycles:** `1,238` cycles are identically `0.0000` across all `6,000` samples (`578` cycles in `cooler=3%`, `660` cycles in `cooler=20%`, `0` cycles in `cooler=100%`; spanning cycle indices `0..1463`), while `967` cycles are non-zero (spanning indices `16..2204`). This is a native dataset characteristic (important to account for so flat-signal / frozen-sensor detectors do not misclassify native zero-pressure cycles as synthetic frozen faults without baseline context).
- **`SE` cycle-start zeros and >100% values:** `SE` is identically `0.000` at seconds `1..8` across all `2,205` cycles (`17,640` samples out of `132,300`), and `8` samples exceed `100%` (maximum `100.6000%`).

---

## 5. Chronological `profile.txt` Structure

### 5.1 Equipment-Condition and Stability Label Distributions

All observed counts match `documentation.txt` exactly:

- **Cooler condition (`%`):** `{3: 732, 20: 732, 100: 741}`
- **Valve condition (`%`):** `{73: 360, 80: 360, 90: 360, 100: 1125}`
- **Internal pump leakage:** `{0: 1221, 1: 492, 2: 492}`
- **Hydraulic accumulator (`bar`):** `{90: 808, 100: 399, 115: 399, 130: 599}`
- **Stable flag:** `{0: 1449, 1: 756}` (`0` = conditions were stable; `1` = static conditions might not have been reached yet)

> **Label Provenance Boundary:** `profile.txt` contains **only** equipment-condition grades and the system stability flag. **Synthetic sensor-fault labels are not native dataset labels** and will only exist when explicitly generated and tagged as synthetic in downstream experiments.

### 5.2 Nested Chronological Sweep

Cycle rows `0..2204` are ordered chronologically across a nested experimental sweep:

1. **Cooler (`3` contiguous blocks):** `[0..731]` (`732` cycles at `3%`), `[732..1463]` (`732` cycles at `20%`), `[1464..2204]` (`741` cycles at `100%`).
2. **Accumulator (`12` contiguous runs):** Sweeps `130 -> 115 -> 100 -> 90` bar within each cooler regime. Notably, `90` bar runs bridge the cooler transitions (`[599..931]` and `[1331..1663]`).
3. **Pump leakage (`37` contiguous runs):** Cycles through `0, 2, 1`.
4. **Valve (`145` contiguous runs):** Cycles through `73, 80, 90, 100%` (`10` cycles per steady level; final block `[2186..2204]` has `19` cycles).
5. **Joint 4-condition `(cooler, valve, pump, accumulator)` blocks:** All `144` factorial combinations (`3 × 4 × 3 × 4`) appear across `194` contiguous blocks (block lengths: `154 × 10`, `36 × 1`, `2 × 200`, `1 × 210`, `1 × 19`).
6. **Stability flag (`stable`):**
   - `36` contiguous `stable=1` runs (`3 × 211 + 9 × 11 + 24 × 1 = 756` cycles). Every `stable=1` cycle occurs with `valve=100%`, and whenever `stable=1` appears inside a 4-condition block (`14 / 14` blocks), it is strictly a prefix of that block.
   - `36` contiguous `stable=0` runs (`35 × 40 + 49 = 1,449` cycles). Within `stable=0`, `143 / 144` 4-condition combinations have exactly `10` cycles each, and `(100, 100, 0, 90)` has `19` cycles.

**Implication for `T006` (Leakage-Safe Splitting):** Cycles are not i.i.d. observations. Adjacent cycles share thermal state and belong to contiguous 10-cycle steady-state or transient blocks. Random row-level splitting would leak temporally adjacent cycles across train/validation/test sets; `T006` must define group-aware splits over contiguous regime blocks and account for the `stable` flag.

---

## 6. Virtual-Sensor Dependency Summary and Benchmark Decision

Three of the 17 channels (`CE`, `CP`, `SE`) are derived/virtual channels rather than independent physical transducers:

- **`CE <- TS3, TS4, Tamb`** (ambient temperature `Tamb` is not included in the published dataset)
- **`CP <- TS3, TS4, FS2`**
- **`SE <- EPS1, FS1, PS2`**

Exact closed-form equations, fluid property constants, `Tamb` measurement/filtering, zero-gating rules, and multi-rate (`100 Hz` / `10 Hz` to `1 Hz`) resampling/aggregation rules are **not published in the official UCI metadata and remain unresolved**.

To prevent circularity and feature/target leakage during synthetic sensor-fault injection and reconstruction, **VEYRA excludes `CE`, `CP`, and `SE` from the primary 14-physical-channel sensor-integrity benchmark** (`PS1–PS6`, `EPS1`, `FS1–FS2`, `TS1–TS4`, `VS1`). See `docs/data/virtual_sensor_dependency_audit.md` and `DECISIONS.md` (`D012`) for the full audit and rationale.

---

## 7. Known Limitations and Next Steps

- **No splits yet:** Leakage-safe group-based train/validation/test splits (`T006`) have not been generated.
- **No processed or synthetic data:** `data/processed/`, `data/splits/`, and `data/synthetic/` remain empty (only `.gitkeep`).
- **Unresolved virtual-sensor formulas:** `CE`, `CP`, and `SE` cannot be faithfully recomputed under synthetic faults without external assumptions.
- **No model performance established:** No detection, reconstruction, or diagnosis models have been trained or evaluated.
- **Recommended next task:** `T006` — Define leakage-safe group-based dataset splits respecting contiguous chronological blocks and `stable` flag.
