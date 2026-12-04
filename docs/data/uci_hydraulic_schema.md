# UCI Condition Monitoring of Hydraulic Systems — Schema Reference

**Dataset:** Condition Monitoring of Hydraulic Systems (UCI ID `447`, DOI `10.24432/C5CW21`, Licence `CC BY 4.0`)  
**Raw Location:** `data/raw/uci_hydraulic_447/extracted/` (preserved read-only)  
**Cycles:** `2,205` chronological `60 s` constant load cycles (`row 0..2204`)

---

## 1. Primary 14 Physical Benchmark Channels

These `14` channels form VEYRA's primary sensor-integrity and reconstruction benchmark (`DECISIONS.md` D012):

| Channel | File | Physical Quantity | Unit | Sampling Rate | Samples / Cycle | Matrix Shape |
|---|---|---|---|---:|---:|---|
| `PS1` | `PS1.txt` | Pressure | bar | 100 Hz | 6,000 | `(2205, 6000)` |
| `PS2` | `PS2.txt` | Pressure | bar | 100 Hz | 6,000 | `(2205, 6000)` |
| `PS3` | `PS3.txt` | Pressure | bar | 100 Hz | 6,000 | `(2205, 6000)` |
| `PS4` | `PS4.txt` | Pressure | bar | 100 Hz | 6,000 | `(2205, 6000)` |
| `PS5` | `PS5.txt` | Pressure | bar | 100 Hz | 6,000 | `(2205, 6000)` |
| `PS6` | `PS6.txt` | Pressure | bar | 100 Hz | 6,000 | `(2205, 6000)` |
| `EPS1` | `EPS1.txt` | Motor power | W | 100 Hz | 6,000 | `(2205, 6000)` |
| `FS1` | `FS1.txt` | Volume flow | l/min | 10 Hz | 600 | `(2205, 600)` |
| `FS2` | `FS2.txt` | Volume flow | l/min | 10 Hz | 600 | `(2205, 600)` |
| `TS1` | `TS1.txt` | Temperature | °C | 1 Hz | 60 | `(2205, 60)` |
| `TS2` | `TS2.txt` | Temperature | °C | 1 Hz | 60 | `(2205, 60)` |
| `TS3` | `TS3.txt` | Temperature | °C | 1 Hz | 60 | `(2205, 60)` |
| `TS4` | `TS4.txt` | Temperature | °C | 1 Hz | 60 | `(2205, 60)` |
| `VS1` | `VS1.txt` | Vibration | mm/s | 1 Hz | 60 | `(2205, 60)` |

- **Benchmark dimensionality:** `14` channels = `7 × 6,000 + 2 × 600 + 5 × 60 = 43,500` raw samples/cycle.
- **Note on `PS4`:** `1,238` cycles in indices `0..1463` are natively `0.0000` across all `6,000` samples; `967` cycles are non-zero.

---

## 2. Excluded Virtual / Derived Channels (`CE`, `CP`, `SE`)

Excluded from the primary 14-physical-channel sensor-integrity benchmark (`DECISIONS.md` D012; `docs/data/virtual_sensor_dependency_audit.md`):

| Channel | File | Description | Unit | Rate | Samples / Cycle | Upstream Dependencies | Exclusion Reason |
|---|---|---|---|---:|---:|---|---|
| `CE` | `CE.txt` | Cooling efficiency (virtual) | % | 1 Hz | 60 | `TS3`, `TS4`, `Tamb` (unobserved) | Derived channel; `Tamb` absent; exact formula & resampling unresolved |
| `CP` | `CP.txt` | Cooling power (virtual) | kW | 1 Hz | 60 | `TS3`, `TS4`, `FS2` | Derived channel; exact formula & resampling unresolved |
| `SE` | `SE.txt` | Efficiency factor | % | 1 Hz | 60 | `EPS1`, `FS1`, `PS2` | Derived channel; exact formula, zero-gating (`t=1..8`), & resampling unresolved |

- **Full raw dataset total:** `17` channels = `43,680` attributes/cycle × `2,205` cycles = `96,314,400` finite `float64` values (`0` NaN, `0` Inf).

---

## 3. Equipment-Condition & Stability Labels (`profile.txt`)

`profile.txt` is a `(2205, 5)` tab-delimited integer matrix aligned row-for-row with the `2,205` cycles:

| Col | Target | Unit | Valid Values & Native Meaning (Counts) |
|---:|---|---|---|
| 0 | Cooler condition | % | `3`: close to total failure (`732`); `20`: reduced efficiency (`732`); `100`: full efficiency (`741`) |
| 1 | Valve condition | % | `100`: optimal switching (`1,125`); `90`: small lag (`360`); `80`: severe lag (`360`); `73`: close to total failure (`360`) |
| 2 | Internal pump leakage | class | `0`: no leakage (`1,221`); `1`: weak leakage (`492`); `2`: severe leakage (`492`) |
| 3 | Hydraulic accumulator | bar | `130`: optimal pressure (`599`); `115`: slightly reduced (`399`); `100`: severely reduced (`399`); `90`: close to total failure (`808`) |
| 4 | `stable` flag | binary | `0`: conditions were stable (`1,449`); `1`: static conditions might not have been reached yet (`756`) |

### Chronological Regime Layout

- **Cooler:** `3` contiguous blocks (`0..731` at `3%`, `732..1463` at `20%`, `1464..2204` at `100%`).
- **Accumulator:** `12` contiguous runs (`130, 115, 100, 90` bar per cooler block; `90` bar bridges cooler transitions).
- **Pump:** `37` contiguous runs (`0, 2, 1`).
- **Valve:** `145` contiguous runs (`73, 80, 90, 100%`).
- **4-Condition Blocks:** `194` contiguous blocks covering all `144` factorial `(cooler, valve, pump, accumulator)` combinations.
- **Transient (`stable=1`):** `36` contiguous runs (`756` cycles, all with `valve=100%`), always occurring as block prefixes when inside a 4-condition block.

---

## 4. Provenance Rules

1. **Native vs. Synthetic Labels:** `profile.txt` provides native equipment-condition labels and a stability flag only. **Synthetic sensor-fault labels are not native dataset labels** and must be stored separately with explicit synthetic-provenance tags (`AGENTS.md`, `DECISIONS.md` D004, D005).
2. **Observed vs. Reconstructed Values:** Any downstream reconstruction must preserve sensor identity, timestamp, health state, observed/inferred status, contributing sensors, reconstruction method, prediction uncertainty, and validation status (`DECISIONS.md` D006).
3. **Raw Data Immutability:** `data/raw/uci_hydraulic_447/` must never be modified.
