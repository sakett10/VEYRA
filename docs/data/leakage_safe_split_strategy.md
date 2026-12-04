# VEYRA Leakage-Safe Split Strategy (T006)

**Status:** DESIGN DOCUMENTED. No split manifest, processed dataset, synthetic data or model has been produced.

**Provenance of the numbers.** Group structure, assignment, leakage checks L1–L9, the strategy comparison, split composition, the autocorrelation table, boundary-adjacency table and SMD/PS4-by-split figures come from the read-only script [`scripts/t006_split_design_analysis.py`](../../scripts/t006_split_design_analysis.py); its captured output is [`reports/data/t006_split_design_analysis_output.txt`](../../reports/data/t006_split_design_analysis_output.txt) (run completed 2026-12-01 05:27 +05:30). Some descriptive figures were produced by exploratory scratch scripts in the same session and are **not** in the captured log: the structural counts in §2.1 (run lengths, 143 × 10 + 19, 3 × 210 + 9 × 10 + 36), the per-cooler PS4 zero counts (also reported in `reports/data/uci_hydraulic_validation_report.md`), the implied ambient-temperature means, and the TS1 settling trajectories. Those are labelled *exploratory* below and should be folded into the script when execution is restored. A re-run of the script at 12:23 +05:30 failed because an OS Application Control policy blocked `numpy.random`; it was not bypassed, so the script has not been re-executed since 05:27.

**Scope:** equipment-condition labels and chronological structure of the UCI Hydraulic Systems dataset (`data/raw/uci_hydraulic_447/`, UCI ID 447). This document defines *which original cycles belong to train, validation and test*. Synthetic sensor faults (T007/T009) do not exist yet and will inherit these assignments.

**Inputs inspected:** `PROJECT_STATE.md`, `TASK_QUEUE.md`, `DECISIONS.md` (D001–D012), `docs/data/uci_hydraulic_schema.md`, `reports/data/uci_hydraulic_validation_report.md`, `docs/data/virtual_sensor_dependency_audit.md`, `.agents/skills/{dataset-validation,model-evaluation}/SKILL.md`, and the raw `profile.txt` plus the 14 physical-channel files.

---

## 1. Summary of the decision

| Item | Decision |
|---|---|
| Default strategy | **Grouped holdout over contiguous operating-regime groups** (39 groups, §4). Random cycle-level splitting is rejected. |
| Pure temporal holdout | Rejected as the primary protocol (cooler level is perfectly confounded with time; whole levels vanish from train/val/test, §3). |
| Combination | Grouped holdout (primary, one frozen headline split) + inner grouped K-fold over train groups for tuning/calibration (§6.6) + leave-one-cooler-block-out (stress test, §6.4) + two independent sensitivity assignments (§6.5). |
| Group integrity | No regime group, and no contiguous (cooler, valve, pump, accumulator) run, is divided across splits (checks L3, L4). |
| Boundary dependence | Train-side purge of **3 cycles** at every train/holdout boundary (flag, not deletion), holdout-side "edge" flag for interior-only sensitivity metrics. |
| Long cooler blocks | Every split contains all three cooler levels; the three 210-cycle **cooler-settling episodes** are assigned to train and flagged. |
| `stable=1` cycles | **None discarded.** 756 cycles retained: 700 train / 28 val / 28 test. |
| Label separation | Native equipment-condition labels and future synthetic sensor-fault labels live in separate tables; synthetic variants inherit the parent cycle's split and group (§6.7). |
| Selection of the primary assignment | One seeded random search over structure-feasible assignments (336 feasible of 200,000 draws); the best-scoring one is **frozen**. "Random" here is only the search mechanism; no cycle is split at random. |

---

## 2. Evidence on structure

### 2.1 Nested chronological sweep (from `profile.txt`)

*Exploratory counts (corroborated by `reports/data/uci_hydraulic_validation_report.md` §5.2; not re-emitted in `reports/data/t006_split_design_analysis_output.txt`):*

| Level | Structure |
|---|---|
| Cooler (3 → 20 → 100 %) | 3 contiguous blocks `0–731`, `732–1463`, `1464–2204`; never revisited. |
| Accumulator (130 → 115 → 100 → 90 bar) | Cycled once inside each cooler block (133 cycles per level, 4 × 133 = 532, plus pump sweeps and settling). The cooler changes occur while accumulator = 90. |
| Pump leakage (2 → 1 → 0) | Per (cooler, accumulator) cell: 10 cycles of settling at pump 0, then three **41-cycle sweeps** (1 flagged cycle + 40 stable). |
| Valve (73 → 80 → 90 → 100 %) | 10 stable cycles per level inside each sweep. Valve changes carry **no** `stable=1` flag. |
| Exceptions | Three **210-cycle cooler-settling episodes** (`0–209`, `732–941`, `1464–1673`; all `stable=1`, valve 100, pump 0) and a final 50-cycle sweep whose last valve-100 block has 19 `stable=0` cycles. |

* Each of the 144 stable (`stable=0`) four-condition states occupies **exactly one** contiguous block (143 × 10 cycles, 1 × 19). A stable state can therefore never appear in more than one split.
* The 756 `stable=1` cycles decompose exactly as 3 × 210 (settling episodes) + 9 × 10 (accumulator-settling) + 36 (first cycle of each sweep). **Every `stable=1` cycle has valve = 100.**
* Atomic groupings at different granularities: 3 cooler blocks; 14 (cooler, accumulator) runs; 50 (cooler, accumulator, pump) runs; 194 (cooler, valve, pump, accumulator) runs.

### 2.2 Temporal dependence between adjacent cycles (descriptive; no model)

Cycle means of the 14 physical channels, residuals within each of the 144 settled blocks, pooled lag-*k* autocorrelation against a within-block permutation null (300 permutations, seed 20261201):

| Channels | Lags exceeding the null 97.5th percentile |
|---|---|
| PS5, PS6, TS1, TS3, TS4 | 1, 2, 3 (lag-1 r = +0.52 … +0.66, lag-3 r ≤ +0.12) |
| PS4, FS2, TS2 | 1, 2 |
| VS1 | 1 |
| PS1, PS2, PS3, EPS1, FS1 | no positive lag-1–3 dependence (observed ≤ null at lags 1–5; lag 6 slightly above null at +0.04 … +0.05, likely a demeaning artefact). These five channels show **nearly identical** autocorrelation values (−0.17/−0.18, −0.16, −0.01, −0.05 …), which suggests a shared common-mode component in their cycle means. This was **not investigated**; their independence is unverified and m = 3 is not demonstrated for them (risk R11, §8). |

Adjacent cycles are therefore **not independent** for at least 9 of 14 channels; dependence is measurable for up to 3 cycles. Demeaning inside 10-cycle blocks makes the negative lags 4–6 an artefact and biases long-range dependence downwards, so 3 is a *minimum* memory estimate.

### 2.3 What happens at group boundaries

Median distance (13 channels, PS4 excluded, standardised on settled cycles) from the post-boundary cycle at offset *o* to the nearest of the previous 5 cycles, as a multiple of the median consecutive within-block distance (0.071):

| Boundary | n | offsets 0 … 9 | offsets 10 … 15 |
|---|---:|---|---|
| Accumulator change | 11 | 1.0 – 1.4 (**near-duplicates of the preceding group's final cycles**) | 7.6 – 8.6 (after the next pump change) |
| Pump change | 36 | 3.5 – 4.7 | 4.1 – 5.0 |
| Cooler change | 2 | 4.6 → 28.9 (monotone drift away) | 30.5 → 36.1 |

Values are medians over boundaries; per-boundary maxima were not computed, and only the forward direction (post-boundary vs. preceding cycles) was examined. The accumulator row rests on n = 11 boundaries (two of them inside cooler-settling episodes).

Consequences:

1. The 10 accumulator-settling cycles are signal-wise a continuation of the previous state although they carry the *next* accumulator label. They are therefore bound to the **preceding** group (not the following one), otherwise near-duplicates would straddle a split boundary.
2. The first cycle of a new pump sweep differs clearly from its predecessor (3.5×–8×), so sweeps are separable at pump boundaries.
3. Cooler settling is a slow thermal relaxation (*exploratory figures, not in the captured log*): TS1 cycle means (°C) at offsets 0 / 5 / 20 / 50 / 100 / last of the episodes are `35.6 / 40.7 / 48.0 / 51.5 / 53.3 / 54.3` (start-up from cold, `0–209`), `55.6 / 52.4 / 48.7 / 47.3 / 46.8 / 46.3` (`732–941`) and `44.7 / 39.5 / 36.0 / 35.4 / 35.5 / 35.6` (`1464–1673`). The start-up episode is a **cold start**, whereas the other two are **relaxations after a cooler change**; they are different kinds of transient and are flagged separately (`cs_kind`). In the two relaxations the first ≈ 20 cycles carry the new cooler label with signals still near the previous cooler's equilibrium (cooler label/signal mismatch); after ≈ 50 cycles the remaining ≈ 150 cycles are almost constant.

### 2.4 Distribution shifts and unrepresentable conditions

* **Cooler level dominates the thermal channels.** Standardised mean difference, SMD = (mean of group A − mean of group B) / pooled SD of all cycles, here A = cooler 3, B = cooler 100: TS1–TS4 +2.37 … +2.39, PS5/PS6 −2.39, FS2 −2.32, VS1 +2.17, PS3 −1.77, PS4 −1.78. (In the split-shift statements in §8, A = val or test and B = train.)
* **Cooler is confounded with time and ambient conditions** (*exploratory*). The audit-only implied ambient temperature (from CE/TS3/TS4, not a benchmark input) averages 25.61 °C (cooler 3), 22.72 °C (cooler 20), 22.17 °C (cooler 100) and drifts inside cooler 3 (23.75 → 26.27 → 25.47 °C by group). No split can separate cooler effect from experiment time, rig ageing or ambient drift.
* **PS4 native exact-zero cycle means:** 578/732 (cooler 3), 660/732 (cooler 20), 0/741 (cooler 100). This native flat-line behaviour is confounded with cooler level and must never be confused with synthetic frozen-sensor faults.
* **Cannot be represented in every split** (by construction of the data): any single stable four-condition state; most (cooler, accumulator, pump) cells in val/test (val covers 8/12 cooler–accumulator pairs, test 9/12; cooler–pump 6/9 and 7/9; accumulator–pump 9/12 for both); long cooler-settling behaviour outside train; `stable=1` cycles with valve ≠ 100 (none exist); a cooler-100 PS4 flat-line cycle (none exist); unseen cooler levels or later experiment times together with all three cooler levels.

---

## 3. Candidate strategies compared (labels/index structure only; seeded; no performance results)

`m = 3` cycles. "Exposed" = share of val+test cycles that have a train cycle within ±3 cycles.

| Strategy | Regime groups divided | Exposed holdout cycles | Missing label levels | Other |
|---|---:|---:|---|---|
| R. Random cycle-level 60/20/20 | 39 / 39 | **99.1 %** | none | 187 val/test adjacent pairs; 100 % of test states also in train |
| T. Chronological 60/20/20 | 2 / 39 | 0.3 % | train: cooler 100; val: cooler 3, accumulator 115; test: cooler 3 and 20 | Test never sees its states in train; confounds cooler with time |
| B. Random contiguous 4-condition runs | 32 / 39 | 31.0 % | val: accumulator 90, valve 73 | 11 val/test adjacent pairs |
| Coarse (cooler, accumulator) runs (14) | 0 / 39 | n/a | cannot cover all 4 accumulator levels below 532 cycles (24.1 %) | Too coarse for a ≈ 16 % holdout |
| LOCO (3 folds) | n/a | n/a | held-out cooler absent from training in 3/3 folds | Extreme covariate shift (§2.4) |
| **G. Regime-group holdout (chosen)** | **0 / 39** | **11.5 %** (then purged/flagged) | **none** | 0 val/test adjacent pairs |

Why not the alternatives:

* **R** maximises leakage (adjacent cycles share state and thermal history, §2.2).
* **T** has almost no boundary leakage but its evaluation is confounded and incomplete: the test split contains only cooler 20/100 cycles (cooler 3 absent), train lacks cooler 100, and shift cannot be separated from time.
* **B** keeps stable-state blocks whole but cuts regime groups, so settling/near-duplicate cycles cross splits.
* **Coarse cells** cannot give every split every accumulator level.
* **LOCO** is a valid *stress test* of covariate shift but cannot be the primary protocol (no cooler diagnosis possible, thermal channels shift by ≈ 2.4 SD).

---

## 4. Group definition (exact, algorithmic)

Implemented in `build_groups()` of the script, using only `profile.txt`:

1. Compute maximal contiguous runs of constant (cooler, accumulator, pump) – 50 runs.
2. A run whose cycles are **all** `stable=1` and that is either the first run or has a different cooler from the previous run begins a **cooler-settling episode (CS)**; consecutive all-`stable=1` runs that follow are appended to it.
3. Any other all-`stable=1` run (accumulator settling after an accumulator change inside a cooler block) is **appended to the immediately preceding group**.
4. Every remaining run is a **sweep group SW(cooler, accumulator, pump)**; its name uses the labels of its first cycle. Cycle-level native labels are never altered (nine pump-0 groups contain 10 cycles that carry the *next* accumulator label).

Result: **39 groups = 36 SW + 3 CS**; lengths 26 × 41, 9 × 51, 1 × 50, 3 × 210 (total 2,205). Group ids below are chronological. Group-level names (`acc`, `pump`) are labels of the group's *sweep run*; **cycle-level native labels are never altered** and group-level factor-balance statistics always use cycle-level labels. Two groups contain non-constant native labels by construction: the CS episode `732–941` has accumulator 90 (200 cycles) then 130 (10 cycles), and each of nine pump-0 groups has a 10-cycle tail labelled with the next accumulator level. Group 38 (end of data) has no accumulator-settling tail. `cs_kind` = `cold_start` for gid 0 and `cooler_relaxation` for gids 13 and 26.

---

## 5. Exact split assignment (authoritative)

Constrained, seeded selection (hard constraints: val and test each cover all 3 cooler, 4 accumulator and 3 pump levels; each contains ≥ 2 pump-0 groups with the accumulator-settling tail; no val group adjacent to a test group; CS episodes never in val/test; soft objective: val/test ≈ 16.5 % of cycles each, balanced factor counts, few boundaries). Only `profile.txt` structure was used. 200,000 seeded draws (seed 20261201) gave 336 feasible assignments; the best-scoring one is below. The table is authoritative; the search is only documentation of how it was found and is re-runnable with `--reproduce-search`.

| gid | cycles | len | type | cooler | acc | pump | split |
|---:|---|---:|---|---:|---:|---:|---|
| 0 | 0–209 | 210 | CS | 3 | – | – | train |
| 1 | 210–250 | 41 | SW | 3 | 130 | 2 | **val** |
| 2 | 251–291 | 41 | SW | 3 | 130 | 1 | train |
| 3 | 292–342 | 51 | SW | 3 | 130 | 0 | train |
| 4 | 343–383 | 41 | SW | 3 | 115 | 2 | train |
| 5 | 384–424 | 41 | SW | 3 | 115 | 1 | **test** |
| 6 | 425–475 | 51 | SW | 3 | 115 | 0 | train |
| 7 | 476–516 | 41 | SW | 3 | 100 | 2 | train |
| 8 | 517–557 | 41 | SW | 3 | 100 | 1 | train |
| 9 | 558–608 | 51 | SW | 3 | 100 | 0 | **test** |
| 10 | 609–649 | 41 | SW | 3 | 90 | 2 | train |
| 11 | 650–690 | 41 | SW | 3 | 90 | 1 | **val** |
| 12 | 691–731 | 41 | SW | 3 | 90 | 0 | train |
| 13 | 732–941 | 210 | CS | 20 | – | – | train |
| 14 | 942–982 | 41 | SW | 20 | 130 | 2 | **test** |
| 15 | 983–1023 | 41 | SW | 20 | 130 | 1 | train |
| 16 | 1024–1074 | 51 | SW | 20 | 130 | 0 | **val** |
| 17 | 1075–1115 | 41 | SW | 20 | 115 | 2 | **val** |
| 18 | 1116–1156 | 41 | SW | 20 | 115 | 1 | train |
| 19 | 1157–1207 | 51 | SW | 20 | 115 | 0 | train |
| 20 | 1208–1248 | 41 | SW | 20 | 100 | 2 | train |
| 21 | 1249–1289 | 41 | SW | 20 | 100 | 1 | **test** |
| 22 | 1290–1340 | 51 | SW | 20 | 100 | 0 | train |
| 23 | 1341–1381 | 41 | SW | 20 | 90 | 2 | **val** |
| 24 | 1382–1422 | 41 | SW | 20 | 90 | 1 | train |
| 25 | 1423–1463 | 41 | SW | 20 | 90 | 0 | **test** |
| 26 | 1464–1673 | 210 | CS | 100 | – | – | train |
| 27 | 1674–1714 | 41 | SW | 100 | 130 | 2 | train |
| 28 | 1715–1755 | 41 | SW | 100 | 130 | 1 | train |
| 29 | 1756–1806 | 51 | SW | 100 | 130 | 0 | **test** |
| 30 | 1807–1847 | 41 | SW | 100 | 115 | 2 | **test** |
| 31 | 1848–1888 | 41 | SW | 100 | 115 | 1 | train |
| 32 | 1889–1939 | 51 | SW | 100 | 115 | 0 | **val** |
| 33 | 1940–1980 | 41 | SW | 100 | 100 | 2 | train |
| 34 | 1981–2021 | 41 | SW | 100 | 100 | 1 | **val** |
| 35 | 2022–2072 | 51 | SW | 100 | 100 | 0 | train |
| 36 | 2073–2113 | 41 | SW | 100 | 90 | 2 | **test** |
| 37 | 2114–2154 | 41 | SW | 100 | 90 | 1 | train |
| 38 | 2155–2204 | 50 | SW | 100 | 90 | 0 | **val** |

Validation groups: `[1, 11, 16, 17, 23, 32, 34, 38]`. Test groups: `[5, 9, 14, 21, 25, 29, 30, 36]`. Every other group, including all three CS episodes, is train.

### 5.1 Resulting composition

| Split | Cycles | Groups | Cooler 3 / 20 / 100 | Accumulator 130 / 115 / 100 / 90 | Pump 0 / 1 / 2 | Valve 73 / 80 / 90 / 100 | `stable=1` | Distinct 4-cond. states |
|---|---:|---:|---|---|---|---|---:|---:|
| train | 1,500 (68.0 %) | 23 | 558 / 476 / 466 | 435 / 215 / 266 / 584 | 926 / 328 / 246 | 200 / 200 / 200 / 900 | 700 | 85 |
| val | 357 (16.2 %) | 8 | 82 / 133 / 142 | 82 / 92 / 51 / 132 | 152 / 82 / 123 | 80 / 80 / 80 / 117 | 28 | 34 |
| test | 348 (15.8 %) | 8 | 92 / 123 / 133 | 82 / 92 / 82 / 92 | 143 / 82 / 123 | 80 / 80 / 80 / 108 | 28 | 34 |

---

## 6. Policies

### 6.1 Boundary purge and edge flags (m = 3)

* 27 group boundaries cross a split boundary (train↔val 13, train↔test 14, val↔test 0).
* **Exact definition.** For a given assignment, a cycle is *near a boundary* if |Δcycle_index| ≤ m = 3 to any cycle of a *different* split (both directions, i.e. 3 cycles on each side of every cross-split boundary). Flags are computed **per assignment** (primary, A2, A3, each LOCO fold, each inner fold) and are never shared between assignments.
* **Train-side purge:** train cycles near a val/test cycle are flagged `purged_from_training` (81 cycles; 27 of them `stable=1`, 9 inside CS episodes). They stay in the manifest and in their group; they are excluded from fitting, normalisation, calibration and training only, and they do **not** count towards group-balanced weights. Selection is by *proximity to a boundary*, never by the `stable` flag.
* **Holdout edge flag:** val/test cycles near a train cycle are flagged `edge` (81: val 39, test 42). They are **kept** in primary evaluation; every headline metric must be accompanied by an interior-only sensitivity value (edge cycles removed).
* `m = 3` is the measured lower bound of cycle-mean dependence for 9 of 14 channels (§2.2); it is *not demonstrated* for PS1–PS3, EPS1, FS1. Any later evidence of longer memory (e.g. in within-cycle waveform features) must increase `m` and be recorded as a new decision.
* Refitting the final model on train+val (if ever done) requires the same purge relative to test and a fresh, pre-registered configuration; it never reuses test information.

### 6.2 Handling the three long cooler blocks

* Cooler blocks are **not** split chronologically. Every split contains all three cooler levels (val 82/133/142, test 92/123/133 cycles).
* Within each cooler block, held-out groups are interleaved with training groups, so evaluation measures **interpolation in time over unseen (cooler, accumulator, pump) combinations**, not extrapolation to later times or unseen cooler levels. This limitation is explicit (§8).
* Extrapolation across cooler levels is evaluated only by the separate stress test (§6.4).

### 6.3 Handling `stable=1` cycles and cooler-settling episodes

* All 756 `stable=1` cycles are kept. Short settling cycles (first cycle of each sweep and the 10-cycle accumulator-settling tails) are distributed over all splits (train 700 including CS, val 28, test 28).
* The three CS episodes (630 cycles) are assigned to **train**: putting one into val or test would let a single homogeneous, strongly autocorrelated regime make up more than half of that split (an unrepresentative evaluation). The costs are that (a) long settling behaviour has **no held-out evaluation** in the primary protocol, so the false-alarm behaviour of detectors on real thermal transients is unmeasured, and (b) CS episodes make up 42.0 % of train cycles, all valve 100 / pump 0, and are heavily near-duplicated after ≈ 50 cycles. Training code must therefore apply group-balanced weighting or an explicit cap, recorded as a decision with its seed and justified on inner-fold data only (a modelling decision for T010/T011). *Considered and deferred:* reserving one relaxation episode (`1464–1673`) as a descriptive transient stress set outside the primary protocol; this would remove 210 cycles from fitting and is left to T010/T017 if transient false-alarm evaluation becomes a requirement.
* The start-up episode (`0–209`, `cs_kind = cold_start`) and the two relaxations (`732–941`, `1464–1673`, `cs_kind = cooler_relaxation`) are different transients and must be reported separately.
* For equipment-condition **diagnosis**, `stable=1` cycles are label-noisy (accumulator-settling cycles look like the previous accumulator state; the first ≈ 20 cycles of a relaxation carry the new cooler label with the old cooler's signals). Diagnosis results must be reported for all cycles, `stable=0` only and `stable=1` only, and accumulator-diagnosis metrics with and without the accumulator-settling tails (`is_acc_settling_tail`). They must not be silently dropped or silently merged.

### 6.4 Secondary protocol: leave-one-cooler-block-out (stress test only)

Three folds, one per cooler level. Evaluation set = every cycle with the held-out cooler (its groups of every primary split); training data = primary-train and primary-val groups of the other two coolers, with the same m = 3 purge at cooler-boundary neighbours. **Hyperparameters, thresholds and the CS weighting rule are frozen from the primary run**; the stress test only retrains with them. Cooler-level diagnosis is not defined for the held-out fold. Because cooler order equals chronological order, fold cooler 100 doubles as a forward-extrapolation case and fold cooler 3 as a backward one. Results are **descriptive only**, run after the primary models are frozen, and must never be used for model selection or threshold choice (its evaluation sets contain primary test groups).

### 6.5 Sensitivity assignments

Rank 2 and rank 3 of the same constrained search satisfy all hard checks (L1–L9; see script output) and exist to measure how much conclusions depend on *which* groups were held out. They are reported only as a spread, never to pick a favourite.

* **A2:** val `[3, 8, 9, 19, 23, 24, 28, 30]`, test `[1, 6, 11, 12, 16, 21, 32, 33]` (train 67.5 %, val 16.2 %, test 16.2 %).
* **A3:** val `[8, 9, 15, 16, 17, 30, 34, 36]`, test `[1, 3, 11, 19, 20, 24, 28, 32]` (train 68.0 %, val 15.8 %, test 16.2 %).

**Independence rule.** A2/A3 overlap with the primary val/test groups (e.g. A2 test contains primary-val groups 1, 11, 16, 32; A3 val contains primary-test groups 9, 30, 36). Every assignment is therefore a **fully independent pipeline run**: preprocessing, hyperparameters, thresholds and calibration are refit from scratch using only that assignment's train (and inner folds). No artefact, tuned value, threshold or calibration from the primary assignment may be reused under A2/A3, and vice-versa. A2/A3 results are a spread descriptor only; they are never used to choose between configurations.

### 6.6 Evaluation rules that follow from the split

1. **Roles.** Inner grouped K-fold (below) is the *only* data for hyperparameter tuning and threshold selection; validation groups are used for choosing between **pre-registered** configurations/model families and for a final calibration check; the test split is touched once per pre-registered configuration (one per model family). Every test evaluation is logged in `EXPERIMENT_LOG.md`, including unsuccessful ones; no re-tuning after viewing test results.
2. **Inner grouped K-fold (K = 4) over the 20 train sweep groups** (hand-constructed, balanced by cooler and pump; the three CS episodes always stay in the fitting portion and are never held out):
   * F1: groups `[2, 6, 18, 20, 28]`
   * F2: groups `[3, 7, 15, 27, 35]`
   * F3: groups `[4, 8, 19, 24, 31]`
   * F4: groups `[10, 12, 22, 33, 37]`

   Each fold's fit set is the remaining train groups (plus CS), purged with m = 3 relative to the fold's held-out groups **and** to all val/test groups; folds never touch val/test groups. These folds are used for tuning, thresholds and cross-fitted (group-wise) calibration; calibration data is always disjoint from fitting data and consists of whole groups. Per-group interval coverage must be reported, because exchangeability across groups is not guaranteed.
3. **Independent units and uncertainty.** The independent unit is at most the group, and groups inside one cooler block share thermal drift and ambient conditions, so the effective number of independent units is nearer 3 than 8. Do **not** rely on percentile bootstrap intervals with 8 clusters (they under-cover). Report all per-group and per-cooler-block values, **paired group-level differences** between methods, and a sign-flip/permutation test or t-style interval on those differences, with the caveat above. Do not treat 348 cycles as independent and do not claim small differences.
4. Report per factor level (cooler, accumulator, pump, valve), by `stable` flag, per sensor, interior-only (edge-excluded) and for the A2/A3 spread alongside headline values. PS4 results must additionally be stratified by native-zero state and by cooler; synthetic frozen-fault detection on already-flat PS4 cycles is ill-defined and must be excluded or reported separately, and native zero state must not be allowed to act as an implicit cooler cue in per-sensor reporting.
5. Fit all preprocessing (scalers, imputers, PCA, thresholds, fault-parameter calibration) on non-purged train cycles only.
6. Equipment-condition classifiers are evaluated on held-out *combinations* of (cooler, accumulator, pump); all marginal levels are present in train, but a given combination is not.
7. A recommended baseline measurement (not yet run): random k-fold vs. this grouped/purged split with fixed seeds, to quantify the leakage gap empirically for this dataset.

### 6.7 Separation of native and synthetic labels (D004, D005, D006)

* Native labels (`cooler`, `valve`, `pump`, `accumulator`, `stable`) come only from `profile.txt` and are copied unchanged into the future manifest.
* Synthetic sensor-fault labels are **not native dataset labels**. They will live in a separate table keyed by (`cycle_index`, `variant_id`) with `is_synthetic = true`, `parent_cycle_index`, fault type, sensor, parameters and seed. They are never written into native label columns.
* A synthetic variant inherits `group_id` and `split` of its parent cycle (tested for equality). Faults are generated **after** the split; every fault parameter is calibrated on non-purged train cycles only, with group-balanced weighting so that the CS episodes (42 % of train) do not dominate calibration.
* Virtual channels CE, CP, SE remain excluded from the primary benchmark (D012).

### 6.8 Sequence, window and episode rules

* Any model that uses neighbouring cycles, rolling statistics or episode history must clip its window **within a group**; context must never come from a different group, and train-side context must not leak into val/test windows.
* Multi-cycle synthetic fault episodes (drift, frozen, recovery/re-admission sequences) must lie inside one group and must not include purged or edge cycles. Episode length is bounded by the group length: ≤ 51 cycles in sweep groups, ≤ 210 in cooler-settling episodes (whether and how to inject faults inside a CS episode is a T007 decision).
* Recovery-delay and false-re-admission measurements are computed per group and must not span a group boundary.

---

## 7. Leakage and integrity checks

Executed by the script on the primary assignment and on A2/A3 (all PASS):

| ID | Check |
|---|---|
| L1 | Every cycle `0..2204` assigned exactly one split |
| L2 | Groups contiguous, disjoint and covering all cycles |
| L3 | No regime group divided across splits |
| L4 | None of the 194 contiguous (cooler, valve, pump, accumulator) runs divided |
| L5 | No val/test adjacent cycle pair |
| L6 | Every split contains every cooler, accumulator, pump and valve level |
| L7 | All 756 `stable=1` cycles retained, ≥ 20 in every split |
| L8 | All CS episodes in train |
| L9 | Val and test each hold 14–19 % of cycles |
| – | SHA-256 of the raw archive and `profile.txt` unchanged |

Informational: 6 of the 36 contiguous `stable=1` runs straddle a group (and split) boundary (`0–210`, `599–609`, `732–942`, `1331–1341`, `1930–1940`, `2063–2073`); each consists of a settling run plus the single first cycle of the next pump sweep, which §2.3 shows is not a near-duplicate.

To be implemented with the future manifest (T008) and unit-tested:

* **Manifest fields (long format, one row per cycle per assignment):** `assignment_id` (`primary`, `A2`, `A3`, `loco_c3/c20/c100`, `inner_F1..F4`), `cycle_index`, `group_id`, `group_name`, `group_type` (SW/CS), `cs_kind`, `cycle_in_group`, `split`, `purge_margin_m`, `purged_from_training`, `edge`, `dist_to_nearest_other_split`, native labels (`cooler`, `valve`, `pump`, `accumulator`, `stable` copied unchanged), `is_first_cycle_of_sweep`, `is_acc_settling_tail`, `cs_offset`, `ps4_native_zero`; provenance: SHA-256 of `profile.txt`, manifest version, seed 20261201, script hash.
* **Tests:** recomputation of groups from `profile.txt` equals §5; split/purge/edge flags reproduce the counts in this document (81/81, 27 boundaries); synthetic-variant inheritance (`parent_cycle_index`, `group_id`, `split` equal); scaler/imputer fit sets exclude purged cycles and all val/test cycles; windows and fault episodes never cross a group boundary or include purged/edge cycles; no `split` column or fault label inside raw data; raw-checksum guard; an **empirical content check** (nearest-neighbour feature distance from holdout to train compared with within-group distance, using train-fitted scaling) to complement the structural checks L1–L9.

---

## 8. Limitations and residual risks

1. **Small number of effectively independent units.** Val and test each have 8 groups, but groups in one cooler block share thermal drift and ambient conditions, so the effective number of independent units is nearer 3. Confidence intervals will be wide, percentile bootstrap would under-cover, and the result depends on which groups were held out (hence A2/A3).
2. **Interpolation, not extrapolation.** Held-out groups are interleaved in time with training groups of the same cooler block; the primary protocol does not test unseen cooler levels, future times, other rigs or other ambient conditions. Cooler, time, rig ageing and ambient drift are inseparable in this single experimental run.
3. **Residual boundary dependence.** m = 3 comes from cycle-mean statistics only; within-cycle waveform features were not analysed and may have longer memory. 11.5 % of holdout cycles are edge cycles.
4. **Label/signal mismatch in `stable=1` cycles** (accumulator-settling tails, first ≈ 20 cycles of CS episodes). 9.4 % of test `stable=0` cycles and 46.4 % of test `stable=1` cycles share their full four-condition label state with some train cycle, mostly through such settling cycles; label-state separation is therefore not perfect.
5. **Train dominated by near-duplicate transients:** 630 of 1,500 train cycles (42.0 %) are CS cycles, all valve 100 / pump 0; valve 100 forms 60 % of train cycles.
6. **Weak `stable=1` evaluation:** 28 cycles each in val and test, all valve 100, short transients only; long settling behaviour cannot be evaluated under the primary protocol.
7. **Residual covariate shift between splits** (descriptive |SMD| ≤ 0.43 between train and val/test over the 14 channels; train is shifted by the CS episodes, e.g. TS1/TS3/TS4 −0.26 val, −0.15 test; TS2 −0.27 val, −0.16 test relative to train). Shift is reduced, not eliminated.
8. **PS4 native flat-lines** (1,238 cycles, only cooler 3/20) are unevenly distributed: 58.8 % of train, 53.8 % of val, 47.1 % of test cycles. Synthetic frozen-sensor results on PS4 must be interpreted against this native behaviour.
9. **Design diagnostics used all 2,205 cycles.** The feature-based diagnostics (§2.2–§2.4) were computed on the full dataset to choose the group definition and m; they involve no model or performance metric. The val/test *assignment* itself used only `profile.txt` structure and a seeded search; it is **frozen**, and the SMD and other diagnostics did not influence its selection (they were computed on it afterwards).
10. **Single experimental run, single rig.** Generalisation to independent test rigs is not testable.
11. **Five channels with unexplained identical autocorrelation** (PS1, PS2, PS3, EPS1, FS1) show a shared pattern in their cycle means that was not investigated; their dependence structure, and hence the adequacy of m = 3 for them, is unverified.
12. **No transient false-alarm evaluation.** No thermal transient exists in val or test, so false-alarm rates of drift/fault detectors on real settling transients cannot be measured in the primary protocol.
13. **Validation set is too small to serve as tuning, threshold and calibration data simultaneously** (8 groups); hence the inner grouped K-fold (§6.6). Test `stable=0` has only 320 cycles (80 per valve level, 8 blocks each).
14. **Leakage gap not yet measured empirically.** The random-vs-grouped comparison in §3 is structural (exposure counts), not an observed performance gap; no performance was measured.
15. **Unverified by code at final state.** The script last executed successfully at 05:27; the later re-run was blocked by an OS Application Control policy. The inner K-fold assignment (§6.6) was constructed by hand; a stand-alone set check (no NumPy) confirmed that the four folds are disjoint and their union equals the 20 train sweep groups, but it is not yet part of the script, and several exploratory figures (§2.1 counts, ambient, TS1 trajectories) are not in the captured log.

---

## 9. Reproducibility

```
.\.venv\Scripts\python.exe scripts\t006_split_design_analysis.py --features --reproduce-search
```

Seed `20261201`; NumPy `default_rng`; reads only `data/raw/uci_hydraulic_447/extracted/`; writes nothing. The explicit group/assignment tables above (and `PRIMARY_*`/`SENSITIVITY` in the script) are authoritative if a future NumPy changes the random stream. Result log: `reports/data/t006_split_design_analysis_output.txt`.

---

## 10. References (verified status recorded below)

Verification was done by the research-agent through summarising web search only (no full texts read); DOIs should be spot-checked before reuse in `docs/research/`. None of these sources endorses the exact combination used here; they support individual components. No prior-art search specific to this dataset and design was completed, and **no novelty is claimed**.

| Ref | Status | Used here to support |
|---|---|---|
| Roberts, D.R. et al. (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography* 40(8):913–929. doi:10.1111/ecog.02881 | Verified (bibliographic) | Random CV can underestimate error on dependent data; blocked CV keeping dependent observations together |
| Racine, J. (2000). Consistent cross-validatory model-selection for dependent data: hv-block cross-validation. *J. Econometrics* 99(1):39–61. doi:10.1016/S0304-4076(00)00030-0 | Verified (bibliographic) | Exclusion zone around held-out blocks (basis of the purge idea; the width 3 here comes from our own measurement) |
| Kaufman, S., Rosset, S., Perlich, C., Stitelman, O. (2012). Leakage in data mining: formulation, detection, and avoidance. *ACM TKDD* 6(4), Art. 15. doi:10.1145/2382577.2382579 | Verified (bibliographic) | Definition of leakage including dependent/clustered structure |
| Bergmeir, C. & Benítez, J.M. (2012). On the use of cross-validation for time series predictor evaluation. *Information Sciences* 191:192–213. doi:10.1016/j.ins.2011.12.028 | Verified (bibliographic) | Blocked evaluation for time series. **Conflicting evidence:** the paper reportedly found no practical penalty of ordinary CV for stationary purely autoregressive models, so it is *not* cited as proof that random splits inflate scores; the leakage risk here rests on our own measured dependence (§2.2–§2.3) |
| Arlot, S. & Celisse, A. (2010). A survey of cross-validation procedures for model selection. *Statistics Surveys* 4:40–79. doi:10.1214/09-SS054 | Verified (bibliographic) | General background only |
| López de Prado, M. (2018). *Advances in Financial Machine Learning*. Wiley (purged K-fold, embargo). | Partially verified (ISBN not confirmed) | Practitioner precedent for purging/embargo; built around overlapping financial labels, not peer-reviewed |
| Field, C.A. & Welsh, A.H. (2007). Bootstrapping clustered data. *J. R. Stat. Soc. B* 69(3):369–390. | Partially verified (scope not confirmed) | Background on resampling clustered data only; with 8 clusters percentile bootstrap intervals are **not** relied upon (§6.6) |
| Helwig, N., Pignanelli, E., Schütze, A. (2015). I2MTC. doi:10.1109/I2MTC.2015.7151267 | Partially verified | Dataset source only. The split/CV scheme used by the authors was **not verified** and is not relied upon |

Not cited because unverified: an arXiv paper reportedly stating that random splits of this dataset leak thermal state, and any dataset-specific figure for accuracy inflation under random k-fold. Dataset-specific inflation must be measured in our own experiment (a recommended future check: random k-fold vs. this grouped/purged split with fixed seeds, reporting the gap).

---

## 11. Review and status

| Review | Outcome |
|---|---|
| research-agent (citations) | Completed 2026-12-01: 5 references verified (bibliographic), 3 partially verified; conflicting evidence (Bergmeir & Benítez) and unverified claims disclosed in §10. Verification used summarising web search only. |
| data-engineer (group definitions vs `profile.txt`) | PASS on all checks it ran (~330 of 2,205 rows read; groups 0, 1, 3, 12, 13, 14, 26, 27, 29, 38; cooler changes at 732/1464; accumulator change at 333; every `stable=1` row read has valve 100). Not covered: CS interiors, most other sweeps, global counts. Its edits (manifest fields, purge definition, CS accumulator note, synthetic episode rules, wording) are incorporated. |
| evaluation-agent (independent strategy review) | APPROVE WITH CHANGES (0 CRITICAL, 3 HIGH, several MEDIUM/LOW). Incorporated: inner grouped K-fold and pre-registration (H1), independent-pipeline rule for A2/A3 (H2), window/episode clipping (H3), paired/permutation uncertainty guidance, extra manifest flags, added limitations, provenance wording and number fixes. Deferred (recorded): separate transient stress set. Reviewed from files only; it did not open profile.txt or context files. |
| qa-auditor (final recommendation) | PASS (0 CRITICAL, 0 HIGH, 0 MEDIUM, 2 LOW — both fixed above). Verified number parity against `reports/data/t006_split_design_analysis_output.txt`, inner K-fold disjointness, `profile.txt` spot-checks, integrity/novelty/re-run disclosures, and all 10 user requirements. |
