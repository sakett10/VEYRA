# VEYRA Synthetic Sensor-Failure Scenarios Specification (T007)

**Status:** DESIGN DOCUMENTED. No synthetic datasets have been generated yet (implementation deferred to `T009`, after split manifest generation in `T008`).

**Scope:** Defines reproducible synthetic sensor-failure scenarios for VEYRA's primary `14`-physical-channel sensor-integrity benchmark (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`), strictly adhering to `DECISIONS.md` (`D004`, `D005`, `D006`, `D012`, `D013`), `docs/data/leakage_safe_split_strategy.md`, and `.agents/skills/sensor-fault-injection/SKILL.md`.

---

## 1. Core Integrity & Provenance Rules

1. **Benchmark Channels Only (`D012`):** Synthetic faults are injected **only** into the `14` physical channels (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`). Virtual channels `CE`, `CP`, and `SE` remain excluded.
2. **Native vs. Synthetic Label Separation (`D004`, `D005`):**
   - Native labels (`cooler`, `valve`, `pump`, `accumulator`, `stable`) from `profile.txt` are **never** modified or overloaded.
   - Synthetic sensor-fault annotations are stored in a separate metadata table keyed by `(cycle_index, variant_id)` with `is_synthetic = True` and `parent_cycle_index`.
3. **Post-Split Inheritance & Zero Leakage (`D013`):**
   - Synthetic variants are generated **after** splitting (`T008`), separately within `train`, `val`, and `test`.
   - Every synthetic variant inherits `group_id` and `split` from its parent cycle.
   - All fault-scaling parameters (e.g., per-channel standard deviation $\sigma_c$, dynamic range) are estimated **only on non-purged training cycles** (`split == "train"` and `purged_from_training == False`), using **group-balanced weighting** so the three `210`-cycle `CS` episodes (`42.0%` of train cycles) do not dominate parameter calibration.
   - Test-set outcomes must never be used to tune or select injection parameters.
4. **Raw Data Immutability:** `data/raw/uci_hydraulic_447/` is never modified. Generated synthetic datasets and manifests will be stored under `data/synthetic/` (`T009`).

---

## 2. Supported Fault Types & Parameterization

All `6` fault types from `.agents/skills/sensor-fault-injection/SKILL.md` are supported. Let $x_{i,c}(t)$ denote the raw observed value of channel $c$ in cycle $i$ at sample index $t \in \{0, \dots, N_c - 1\}$ (where $N_c \in \{6000, 600, 60\}$ for $100\text{ Hz}, 10\text{ Hz}, 1\text{ Hz}$), and let $\sigma_c$ denote the group-balanced standard deviation of channel $c$ computed on non-purged `train` cycles.

| Fault Type ID | Mechanism | Mathematical Definition | Severity Tiers (`mild` / `moderate` / `severe`) |
|---|---|---|---|
| `missing_interval` | Contiguous dropout segment within a cycle (or spanning consecutive cycles in an episode) | $x'_{i,c}(t) = \text{NaN}$ for $t \in [t_0, t_0 + L)$ | Fraction of cycle missing: `0.10` / `0.30` / `0.60` (or `1.00` for full-cycle outage) |
| `missing_random` | Pointwise random dropout (MCAR) within a cycle | $x'_{i,c}(t) = \text{NaN}$ with probability $p$ i.i.d. | Missingness rate $p$: `0.10` / `0.30` / `0.50` |
| `frozen` | Stuck-at-constant value (sample-and-hold from $t_0$) | $x'_{i,c}(t) = x_{i,c}(t_0)$ for $t \in [t_0, t_0 + L)$ | Duration fraction: `0.25` / `0.50` / `1.00` of cycle |
| `noise` | Additive zero-mean Gaussian measurement noise | $x'_{i,c}(t) = x_{i,c}(t) + \epsilon_t,\; \epsilon_t \sim \mathcal{N}(0, (\alpha \sigma_c)^2)$ | Noise multiplier $\alpha$: `0.25` / `0.75` / `1.50` |
| `drift` | Gradual linear drift over window $[t_0, t_0 + L)$ | $x'_{i,c}(t) = x_{i,c}(t) + \delta \cdot \sigma_c \cdot \frac{t - t_0}{\max(L - 1, 1)}$ | Terminal drift $\delta$ (in $\sigma_c$): `0.50` / `1.50` / `3.00` (random sign $\pm 1$) |
| `bias` | Constant additive offset over window $[t_0, t_0 + L)$ | $x'_{i,c}(t) = x_{i,c}(t) + \beta \cdot \sigma_c$ | Offset magnitude $\beta$ (in $\sigma_c$): `0.50` / `1.50` / `3.00` (random sign $\pm 1$) |

---

## 3. Channel-Specific & Regime Constraints

1. **`PS4` Native Zero-Variance Guard (`uci_hydraulic_validation_report.md` §4.2, `leakage_safe_split_strategy.md` §8.8):**
   - `1,238` cycles in `cooler=3` (`578/732`) and `cooler=20` (`660/732`) have `PS4 == 0.0` natively across all `6,000` samples.
   - Injecting a `frozen` fault onto a natively all-zero `PS4` cycle produces a signal indistinguishable from healthy native `PS4` operation.
   - **Rule:** `frozen` fault injection on `PS4` is restricted to cycles with `PS4_native_zero == False` (non-zero `PS4` variance), and `PS4` fault-detection evaluation must always report stratified metrics for `PS4_native_zero == True` vs. `False`.
2. **Multi-Cycle Episodes & Recovery Sequences (`leakage_safe_split_strategy.md` §6.8):**
   - Multi-cycle fault episodes (e.g., multi-cycle `drift`, sustained `frozen`/`missing_interval`, and `QUARANTINED -> RECOVERING -> HEALTHY` transitions for `T016`) must lie **strictly inside a single regime group** (`group_id`), must **never cross group boundaries**, and must **exclude `purged_from_training` and `edge` cycles**.
   - Episode length is bounded by the group's interior length (at most `51` cycles in `SW` groups; `≤ 45` interior cycles when excluding `edge` cycles).
   - Recovery scenarios must include both **genuine recovery** (sensor returns to healthy observations after $K_{\text{fault}}$ cycles) and **false/intermittent recovery** (sensor briefly appears normal or remains biased/noisy) to measure false re-admission rate and recovery delay (`T016`, `T019`).
3. **Simultaneous Multi-Sensor Corruption:**
   - Single-sensor faults (`k = 1` corrupted channel per variant) form the primary per-sensor diagnostic benchmark.
   - Multi-sensor simultaneous faults (`k = 2` and `k = 3` corrupted channels, including correlated sensor pairs such as `PS5`+`PS6` or `TS1`+`TS2`+`TS3`) are included to stress-test reliability-aware fusion, reconstruction limits, and confidence-based abstention (`D007`, `T014`, `T015`).

---

## 4. Reproducible Seed & Manifest Schema (`T009`)

1. **Deterministic Seeding:**
   - Base seed: `20261201`.
   - Split-isolated child seeds derived deterministically per `(split, scenario_id, cycle_index, variant_id)` so generating or regenerating `train` variants never alters `val` or `test` random streams.
2. **Required Synthetic Variant Metadata Schema:**
   - `variant_id` (unique string/int)
   - `parent_cycle_index` (int `0..2204`)
   - `group_id` (int `0..38`, inherited from parent)
   - `split` (`"train" | "val" | "test"`, inherited from parent)
   - `is_synthetic` (`True`, constant)
   - `scenario_name` (e.g., `"single_sensor_eval"`, `"multi_sensor_stress"`, `"recovery_episode"`)
   - `corrupted_sensors` (list of channel names from the `14` physical channels)
   - `fault_type` (`missing_interval`, `missing_random`, `frozen`, `noise`, `drift`, `bias`, or `"healthy"` for clean control)
   - `severity` (`"mild" | "moderate" | "severe"`)
   - `start_step` / `end_step` (sample indices within cycle, or cycle range for multi-cycle episodes)
   - `params_json` (exact realized parameters: $\sigma_c$, $\alpha$, $\beta$, $\delta$, $p$, $L$, sign)
   - `seed` (exact integer seed used for this variant)

---

## 5. Verification & Acceptance Criteria for `T009`

When `T009` implements the synthetic fault generator, unit and integration tests must verify:
1. All `6` fault types produce exact expected mathematical signatures on deterministic toy arrays and real `train` cycles.
2. Zero cross-split leakage: `variant.group_id == parent.group_id`, `variant.split == parent.split`, and scaling parameters $\sigma_c$ depend **only** on non-purged `train` cycles (changing `val`/`test` data leaves `train` fault parameters unchanged).
3. `PS4_native_zero == True` cycles never receive `frozen` faults.
4. `CE`, `CP`, `SE` are never touched or included in benchmark outputs.
5. `data/raw/` checksums remain unchanged.
