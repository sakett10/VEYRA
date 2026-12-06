# FREEBUFF Independent Final Audit — VEYRA

**Audit date:** 2026-12-05
**Auditor role:** Senior ML systems engineer / Python architect / software quality auditor / independent research reviewer
**Repository:** `C:\Users\saket\Documents\VEYRA`
**HEAD:** `fdcf60b` — *Release VEYRA research prototype for SNH 2026* (branch `main`, tracking `origin/main`)
**Working tree:** dirty — `28` staged modifications/additions, plus untracked agent scaffold directories (`.agent/`, `.agents/`, `.gemini/`, `.gsd/`). `git diff --check` exit `0`.
**Runtime:** `.venv\Scripts\python.exe` = Python `3.13.14`; numpy `2.5.5`, pandas `3.1.2`, scikit-learn `1.9.1`, scipy `1.18.1`, streamlit `1.67.0`
**Method:** read source first, then executed the project's own verification paths, then attempted to falsify each headline claim independently. Every number in this report was produced by a command I ran in this session, or is explicitly marked as **documented-only, not re-verified**.

---

## 0. Executive Summary

VEYRA is a genuine research prototype, not a dashboard mock. The scientific core is real and, unusually for a hackathon submission, the claims in the documentation mostly survive independent re-derivation:

- **175/175 `pytest` pass** (667.27 s, exit `0`, 0 failures, 0 skips) — I ran the suite myself.
- **10/10 live headless-Chrome CDP checks across 5 viewports**, 0 console/page/network errors — **but only after I started a fresh server**, because the instance the user currently has running is serving code from ~7 hours before the latest edits (Defect **D-1**, the single highest-risk item for the live demonstration).
- **Detection metrics reproduce exactly on a cold refit** (no cache): TP/FP/FN/TN = `576/39/76/10901`, precision `0.9366`, recall `0.8834`, F1 `0.9092`, non-faulty FAR `0.00356`. Every calibrated detector threshold, accept/reject width ratio, and conformal quantile is **bit-identical** between a fresh 184 s fit and the cached fitted system.
- **Leakage claim verified independently:** all 10 split assignment variants have **zero** group overlap between train/val/test. Primary split = 23/8/8 regime groups over 1,500/357/348 cycles.
- **Both experimental scenarios verified through the real UI code path**, including correct abstention semantics under a severe outage.
- **The deterministic demo report is byte-identical to the committed artifact** when re-run (`git status` clean for `reports/final_audit/deterministic_3min_demo.json`).

The material weakness is not the science but the **honesty granularity of two numerical claims** and the **documentation/serving staleness** around them:

1. **"5/14 conformal undercovered" is a point-estimate statement, not a statistically supported one.** Only **VS1** is demonstrably below nominal (z = −4.67, Wilson 95% CI `[0.503, 0.798]`, exact binomial `p = 0.0001`). The other four flagged sensors (`PS2` z=−0.34, `TS2` z=−0.93, `FS2` z=−0.81, `EPS1` z=−1.31) have per-sensor n = 32–61 and are **not distinguishable from 90% at 95% confidence**. The project under-claims rather than over-claims, but the headline wording overstates certainty in the *opposite* direction and should be restated with intervals.
2. The live demo server is **stale**. If the user demonstrates on the already-running Streamlit process, judges will see an Overview that no longer exists in the source tree.

**Verdict: CONDITIONAL PASS.** See §9 for the four binding conditions.

---

## 1. Independent Architecture Audit

### 1.1 Verified structure

| Layer | Location | Size | Assessment |
|---|---|---|---|
| Scientific core | `src/veyra/ra_egcr/` (8 modules) | ~2.4k LOC | Coherent, single-responsibility, genuinely the product |
| Product/explanations | `src/veyra/product/` (+`ingestion/`, 17 modules) | ~3.4k LOC | Wide but well-factored adapter registry |
| Dashboard | `dashboard/` (18 modules) | 6.7k LOC | View/state/theme separation is clean |
| Tests | `tests/` (43 files) | 6.3k LOC | 175 tests, real assertions on real data |

The RA-EGCR pipeline is a legitimate 6-stage composition and each stage is independently testable:

`ConsistencyAwareDetector` (182 features) → `MultiPathwayReconstructor` (HGBR primary + strict cross-modal) → `RegimeAwareConformalEstimator` (locally adaptive split conformal, α=0.10) → `EvidenceGate` (5 checks) → `SequentialRecoveryMonitor` (dwell + EWMA) → provenance ledger.

**Verified:** the 182-feature claim is exact — 98 physical summaries + 56 explicit missingness features (14 × 4) + 28 consistency features (14 × 2) = 182. `MISSINGNESS_FEATURE_NAMES` has 4 entries; the detector KeyError text in my legacy probe listed exactly 56 missingness and 28 consistency column names.

**Verified:** modality-aware eligibility `6,419 / 16,384` reproduced by exhaustive enumeration of all subsets of the 14 channels (I ran all 16,384).

### 1.2 EvidenceGate logic — read and confirmed

Five independent rejection/abstention channels exist, which is why the severe-outage case fails safe:

1. donor sufficiency `n_healthy_neighbors >= 8` **and** `n_cross_modal >= 1`;
2. physical plausibility inside `train_bounds ± 1σ`;
3. conformal width ratio vs sensor-specific accept/reject calibration;
4. independent-pathway disagreement (`|y_primary − y_xm| / half_width > 25` rejects, `> 2` degrades);
5. sparse calibration cell / uncertain regime / lost same-modality peer → DEGRADED.

Rejection is computed **before** any value is exposed: `gated_reconstructed_means` is set to `NaN` on REJECT, `gated_fused_means` stays `NaN`, and `median_fallback_mask` is flagged separately so the abstention propagates to diagnosis (`_compute_diagnosis_outputs` treats any fallback as insufficient evidence). This is the correct fail-closed design and I confirmed it behaviourally, not just by reading.

### 1.3 Architectural weaknesses and technical debt (verified)

| ID | Issue | Evidence | Severity |
|---|---|---|---|
| T-1 | **Legacy parallel pipeline imported for one enum.** `dashboard → veyra.product.explanations → veyra.unified_pipeline` (505 LOC legacy pipeline) **→** `vepra.reliability.fusion` **→** `vepra.pipeline.VeyraPipeline`. The dashboard needs only `DecisionState`. | import statements at `unified_pipeline.py:21-23`, `fusion.py:10` | Medium (maintainability / import weight) |
| T-2 | **Two competing recovery state machines.** `sequential.py`-based `SequentialRecoveryMonitor` (live path) coexists with legacy `SensorRecoveryMonitor`, with different thresholds and semantics. | `ra_egcr/recovery.py` vs `reliability/recovery.py` | Medium |
| T-3 | **Broken exported API.** `veyra.reliability.evaluate_recovery_episodes` raises `KeyError` against the current detector for **both** call variants — the episode frame lacks the 182 detector features. Behind that, it also calls `predict_intervals(rec_vals, sensor, n_healthy, feature_df=...)`, a signature the RA-EGCR estimator does not accept. It is exported in `reliability/__init__.py` and **not covered by any test**. | reproduced: `KeyError: [... 182 columns ...] not in index` | Medium (dead-but-public) |
| T-4 | **Duplicated source of truth.** `results_explanation.py` hardcodes `_UNDERCOVERED_HELD_OUT = {PS2: "0.8824", ...}` while `explanations.py::_load_known_undercovered_sensors` reads the JSON dynamically. Regenerating reports silently desynchronises the UI. | two definitions | Low |
| T-5 | **No persisted model artifacts.** `models/checkpoints/` and `models/configs/` are empty; the app either refits (184 s) or loads `.cache/veyra_dashboard_system.joblib`. The cache signature explicitly accepts a **legacy** (`p34_v1_...`) key, so a pre-remediation cache is silently reusable. **Empirically the behaviour is identical** (see §2.5), but the mechanism is unsound as a guarantee. | cache accepts `legacy_sig` | Low (verified benign today) |
| T-6 | **Report provenance is false in one place.** `reports/final_audit/DEMONSTRATION_MATRIX.md` states the model under test is `data/experimental/ra_egcr_p29/ra_egcr_pipeline_v1.joblib`. **That file does not exist anywhere in the repository.** The script actually calls `load_veyra_system()`. | `find` returned nothing; script line 227 | Low–Medium (documentation integrity) |

No hidden network dependencies, no API keys, no telemetry: the app is genuinely offline, as claimed (`D009`, `D018`).

---

## 2. Scientific Validity Assessment

### 2.1 Dataset integrity

- Raw archive and `profile.txt` SHA-256 are pinned in `src/veyra/data/constants.py` and enforced by `verify_raw_integrity()` at load time — a real integrity gate, not a comment.
- `data/raw/` = 604 MB, preserved; 14 physical channels only; `CE/CP/SE` are programmatically rejected (`load_physical_channels` raises on virtual channels), so `D012` is enforced in code.
- Cycle features are computed per cycle from raw waveforms (`compute_cycle_features_for_channel`), including an explicit NaN-tolerant path used by fault injection. Infinities are rejected; NaN is preserved deliberately (missingness is signal, not an error).

### 2.2 Train/test separation — **independently re-derived, clean**

I re-read `data/splits/uci_hydraulic_split_manifest.csv` (22,050 rows = 10 assignment variants × 2,205 cycles) and recomputed pairwise group overlap **per assignment**:

| Assignment | train / val / test cycles | train / val / test groups | max pairwise overlap |
|---|---|---|---|
| `primary` | 1,500 / 357 / 348 | 23 / 8 / 8 | **0** |
| `A2` | 1,489 / 358 / 358 | 23 / 8 / 8 | **0** |
| `A3` | 1,499 / 348 / 358 | 23 / 8 / 8 | **0** |
| `loco_c3`, `loco_c20`, `loco_c100` | — | 20–21 / — / 13 | **0** |
| `inner_F1..F4` | — | 18 / 5 | **0** |

The `D013` regime-group holdout with `±3`-cycle purge is real and holds under sensitivity assignments. **No leakage found.** (My first pass aggregated across assignment variants and produced spurious overlaps of 37/31/29 — that was my artifact, not the project's; correcting it is why per-assignment stratification matters.)

**Disclosure I independently produced and the project states correctly:** the held-out test set contains only **8 independent regime groups**. Parent-cycle bootstrap uses 238 clusters (adequate), but any *group-level* inference rests on 8 clusters. The project reports both and labels the group bootstrap as such — honest.

### 2.3 Reported metrics — arithmetic verified

Every headline reconstruction/detection number is exactly reproducible from its stated numerator and denominator:

| Metric | Re-derived | Reported | Match |
|---|---|---|---|
| Precision | 576/615 = 0.93659 | 0.9366 | ✅ |
| Recall | 576/652 = 0.88344 | 0.8834 | ✅ |
| Non-faulty FAR | 39/10,940 = 0.003565 | 0.00356 | ✅ |
| RA-EGCR norm-MAE (TP) | 14.189573 / 576 = 0.0246347 | 0.0246 | ✅ |
| Ridge norm-MAE (TP) | 47.245058 / 576 = 0.0820227 | 0.0820 | ✅ |
| Median norm-MAE (TP) | 359.283136 / 576 = 0.623755 | 0.6238 | ✅ |
| Micro conformal coverage | 565/615 = 0.91870 | 0.9187 | ✅ |

`reports/p34_2/metric_audit.json` separates **Detected-TP (n=576)** from **Oracle-Masked (n=652)** and states `fn_cells_included = 0`, so the P34 contamination defect is genuinely fixed rather than renamed.

### 2.4 Conformal coverage — **the main scientific correction in this audit**

The project discloses "5 of 14 sensors undercovered". I recomputed per-sensor binomial uncertainty (n = 32–61 samples per sensor):

| Sensor | n | Coverage | 95% CI | z vs 0.90 | Clearly below? |
|---|---:|---:|---|---:|---|
| **VS1** | 36 | **0.6667** | [0.503, 0.798] | **−4.67** | **YES** |
| EPS1 | 44 | 0.8409 | [0.733, 0.949] | −1.31 | No |
| TS2 | 42 | 0.8571 | [0.751, 0.963] | −0.93 | No |
| FS2 | 61 | 0.8689 | [0.784, 0.954] | −0.81 | No |
| PS2 | 34 | 0.8824 | [0.774, 0.991] | −0.34 | No |
| PS4 | 32 | 0.9375 | [0.854, 1.000] | +0.71 | (over) |
| TS1/TS3 | 46 | 0.9348 | [0.863, 1.000] | +0.79 | (over) |
| PS6 | 50 | 0.9600 | [0.906, 1.000] | +1.41 | (over) |
| PS5 | 57 | 0.9649 | [0.917, 1.000] | +1.63 | (over) |
| TS4 | 38 | 0.9737 | [0.923, 1.000] | +1.51 | (over) |
| **PS1 / PS3 / FS1** | 46/44/39 | **1.0000** | Clopper-Pearson lower 0.92/0.92/0.91 | +2.1…+2.3 | **(over, conservative)** |

**Findings:**

1. The marginal 90% target is met overall (micro 91.87%, macro 91.58%) — but that is partly **over-coverage on 8 sensors masking under-coverage on VS1**. Marginal coverage is therefore *not* evidence of usable conditional calibration; this is the classic split-conformal failure mode and the project is right to foreground it.
2. **Only VS1 is statistically undercovered.** The other four are within sampling noise. The honest statement is: *"VS1 is materially undercovered (0.667, n=36, Wilson 95% CI 0.503–0.798); four further sensors fall below 90% by point estimate but cannot be distinguished from nominal at n=32–61."* Current wording ("5/14 undercovered") is defensible as a *disclosure*, but it should carry these intervals in `SCIENTIFIC_LIMITATIONS.md` and the Model Validation page, because a reviewer computing CIs will otherwise read it as a statistical claim that the data does not support.
3. **Diagnosis of VS1:** its calibrated conformal quantile is the largest of all sensors (`3.7142` vs `0.53–2.04` elsewhere), yet coverage is worst. That localises the failure to the **difficulty/scale model**, not the quantile: `RegimeAwareConformalEstimator`'s heteroscedastic scale model underestimates VS1 residual magnitude out-of-distribution. That is a precise, actionable diagnosis and it is not currently stated in the limitations.
4. Six sensors have 90% intervals 2–4× wider than typical (`FS1` norm-width 2.169, `VS1` 0.878, `EPS1` 0.252) — i.e. the system is *conservative where it is not undercovered*. This is an honest trade and should be presented as such.

### 2.5 Reproducibility — verified cold, not assumed

I refit the full pipeline from scratch (184.22 s) and compared to the cached fitted system:

- detector thresholds (14): **identical**
- accept width ratios (14): **identical**
- reject width ratios (14): **identical**
- conformal sensor quantiles (14): **identical**
- deduplicated calibration counts (14, range 32–52): **identical**
- held-out detection confusion matrix: **identical** (`576/39/76/10901`)

Re-running `scripts/run_deterministic_3min_demo.py` produced output **byte-identical** to the committed `reports/final_audit/deterministic_3min_demo.json` (git reports the file unmodified).

**Conclusion: the reported metrics are reproducible.** The one caveat (disclosed by the project itself in `p34_2_model_validation_summary.json → leakage_audit.known_fit_coupling_note`) is that `fit()` reuses the full-train regime estimator and the val-calibrated uncertainty/gate inside the train OOF diagnoser loop. That is a **fit-coupling** imperfection affecting the *equipment diagnoser* only; `test_df` is never touched during fit or calibration. It is accurately disclosed and does not invalidate detection/reconstruction/coverage results.

### 2.6 Limitations — all confirmed present, none hidden

| Documented limitation | Independently confirmed? |
|---|---|
| Conformal undercoverage on some sensors | **Yes**, with the statistical refinement in §2.4 |
| VS1 weak (single-modality vibration, no same-modality peers) | **Yes** — `MODALITY_SENSORS["vibration"] = ("VS1",)`; coverage 0.667 |
| Coordinated multi-peer swap limitation | **Yes** — `REMAINING_ISSUES.md` documents a 7-peer unflagged swap shifting both pathways coherently; the design has no detector for it (by construction, both independent pathways use those peers) |
| No real sensor-fault ground truth | **Yes** — labels are `fault_mask_*` injected by `src/veyra/synthetic/`; `profile.txt` has equipment labels only |
| Synthetic faults on UCI ID 447 | **Yes** — verified in the injection path and in every report header |
| Equipment-diagnosis weakness (accumulator 0.4638) | **Yes**, disclosed |

No fabricated results were found. The abstention path genuinely withholds values (§5).

**One honest addition the project should make:** on `test_df`, evidence-state `PRESENT_AND_DEGRADED` is the *modal* outcome for the flagship demo cycle, and `Reconstruction_uncertainty` is flagged `Undercovered warning` for any sensor in the known list. Presenters must not describe this as an unqualified success — see §8.

---

## 3. Software Quality Assessment

| Dimension | Result |
|---|---|
| Test suite | **175 passed, 0 failed, 0 skipped**, 667.27 s, exit `0`, 566 warnings |
| Ruff (README-documented path) | **`All checks passed!`** exit `0` |
| Ruff (whole `tests/` tree) | **4 errors**, exit `1`: `F401`×3 (`numpy`, `json`, `pytest` unused), `UP012`×1 (`test_universal_ingestion.py:75`) — all autofixable |
| `git diff --check` | exit `0` (no whitespace errors) |
| Errors handled explicitly | Yes — `run_analysis_into_state` catches `KeyboardInterrupt` and `Exception`, preserves the staged dataset, clears partial analysis, records `veyra_analysis_error`; exports gated by `guard_export_freshness` / `StaleAnalysisError` |
| Determinism | Every estimator takes `random_state`; seeds threaded consistently (`20261201`, `+100*idx` for folds) |
| Persistence | No model checkpoint committed; behaviour-equivalent cold refit verified (§2.5) |
| Warnings | 566 test warnings — dominated by expected all-NaN `RuntimeWarning`s (deliberate missing-data tests) and sklearn constant-feature warnings; not masking failures |

**Quality judgement:** this is well above typical hackathon code. The failure modes are handled, not swallowed. The weaknesses are *hygiene* (4 lint errors, stale counts in docs) and *legacy surface* (T-1…T-3), not correctness of the delivered system.

**Documentation drift found (must fix before submission):**

| Document | Claim | Actual |
|---|---|---|
| `README.md` §4 | "`168/168` tests pass" | **175** collected and passing |
| `README.md` §4 | "`878.36 s`" (for a different, 141-test run) | 667.27 s for 175 tests |
| `PROJECT_STATE.md` | "168/168 `pytest`" | 175 |
| `DEMONSTRATION_MATRIX.md` | model = `ra_egcr_p29/ra_egcr_pipeline_v1.joblib` | file absent; `load_veyra_system()` is used |
| `DEMONSTRATION_MATRIX.md` §2 (Scenario 12) | `PS5` entered `RECOVERING` at cycles 9–10 | current code reports `entered_recovering = false` (see D-11, §6.1) |
| `README.md` | "`0` Ruff errors" | true only for the documented file subset |

---

## 4. Dashboard Verification Report

Verified against a **freshly started** server from the current working tree, driven by the project's own CDP harness (`scripts/run_ui_transformation_browser_qa.mjs`, output redirected outside the repo so no staged report was overwritten).

> **Precision note on which server answered.** The harness ran against `127.0.0.1:8502`, and the session logs written into my instance's log file at `22:37:19–22:37:21` prove **my** process served those pages. A second, pre-existing VEYRA instance (pid `556`, started `19:34`) was also bound to `8502`; it is the user's and I did not stop it. Neither pre-existing instance is current — see **D-1**. This correction matters because "a server answered on 8502" and "a current-code server answered" are not the same claim.

**Result: `10/10 checks PASS` across 5 viewports (1600×1000, 1366×768, 1024×768, 768×1024, 390×844); exit `0`; `consoleErrors=[]`, `pageErrors=[]`, `failedRequests=[]`.**

| Check | Outcome | Detail from harness |
|---|---|---|
| `overview_dark_theme` | PASS | `bgColor=rgb(11, 16, 27)` (= `#0B101B`, matches `D019`) |
| `analyze_and_results_completed_run` | PASS | 4-step Analyze executes RA-EGCR; Results & Explanation renders sensor table + provenance |
| `sensor_intelligence_modality_and_inspection` | PASS | Overview jump → grouped 14-sensor matrix, Pressure filter, 10-point drill-down |
| `recovery_studio_completed` | PASS | Deterministic preset reaches STEP A–E |
| `recovery_studio_evidence_gate_reject` | PASS | Severe Outage preset renders `EVIDENCE GATE: REJECT` and `STATE: REJECTED` |
| `model_validation_ground_truth_distinction` | PASS | 4-row ground-truth matrix + `UNAVAILABLE` + held-out MAE 0.0246 |
| `evidence_audit_ledger_and_exports` | PASS | 4 download buttons present |
| runtime console / page / network | PASS ×3 | all empty |

Responsive: 20 viewport-route combinations, `docOverflow=False`, `headerOverlap=False` in every one.

**Component-by-component (source + live):**

| Component | Verified behaviour | Notes |
|---|---|---|
| **Overview** | KPIs derived from live state; auto-focuses first flagged cycle (`ov_cycle_idx`); no-dataset state shows "Ready" with no fabricated metrics | Minor: "Active Anomalies" counts only QUARANTINED/DEGRADED/SUSPECT evidence states, so a REJECT-only channel is not counted there (it appears under "Reconstruction Activity: Protected"). Consistent, but worth one sentence in the demo. |
| **Analyze** | 4-step guided flow, deterministic auto-selection with stated reasons, explicit `CE/CP/SE` exclusion rationale | Auto-selects first flagged cycle |
| **Results & Explanation** | Plain-English per-sensor table; `OBSERVED` / `INFERRED` / `RECONSTRUCTED` / `UNAVAILABLE` / `REJECTED` separated; median fallback explicitly described as "used downstream only and withheld from measurement displays" | T-4 duplication |
| **Sensor Intelligence** | 14-sensor matrix grouped by 5 modalities, score vs `tau_c` trajectory, intervals, provenance | `EPS1`/`VS1` singleton-modality caveat surfaced |
| **Recovery Studio** | STEP A–E; raw-waveform perturbation + re-summarisation; live gate; both `DEGRADED` and `REJECT` render distinct, correct panels | See §5 |
| **Evidence Audit** | 5-class provenance ledger, 6-stage timeline, guarded exports, per-sensor JSON | `ea_cycle_idx` clamped |
| **Model Validation** | 4-category ground-truth matrix, split integrity, separated reconstruction populations, dynamic undercovered loading from CSV | Label discipline is correct: "observed alert rate", never "FPR" |

**Labels vs backend:** consistent. Reliability is described as a *heuristic weight*, not a calibrated probability, and reconstructed sensors are capped (`ACCEPT ≤ 0.50`, `DEGRADED ≤ 0.25`) — verified in `DynamicReliabilityEstimator` and visible in Scenario A (PS1 = 0.1536 while healthy peers = 0.9999).

**Metric/backend agreement:** the Model Validation page reads the same `reports/p34_2/*` artifacts I re-derived in §2.3; displayed MAE 0.0246, F1 0.9092, coverage list all match.

---

## 5. Experimental Scenario Verification

Both scenarios were executed **independently by me** through the exact functions the UI calls (`dashboard.views.recovery_studio.apply_controlled_demo_fault` → `RAEGCRPipeline.run` → `build_sensor_explanations`), on three held-out cycles each, not via a guided walkthrough.

### Scenario A — successful reconstruction (PS1 unavailable, PS1 Missing, 2.5σ)

Cycle `384` (and `385`, `386`, identical structure):

| Field | Observed |
|---|---|
| Detector score / `tau_c` | `0.9999` / `0.20` → **detected** (1/14 flagged; 13 healthy remain) |
| EvidenceGate | **`DEGRADED`** (reconstruction permitted, reduced trust) |
| Evidence state | `PRESENT_AND_DEGRADED` → `SUPPORTED_WITH_UNCERTAINTY` |
| Donors | `13` total (`5` same-modality + `8` cross-modal) |
| Reconstructed value | `172.902 bar` |
| Withheld ground truth | `172.836 bar` — **|error| = 0.066 bar** |
| 90% conformal interval | `[170.795, 175.009]` — **covers** truth |
| Provenance | `is_inferred = True`, `value_lifecycle = RECONSTRUCTED`, method `RA-EGCR-MultiPathway` |
| Median fallback | **not used** (`median_fallback_used = False`) |
| Reliability | `0.1536` reconstructed vs `0.9999` on healthy peers |

**PASS.** Value and interval displayed, provenance preserved, clearly distinguished from a direct observation (`INFERRED`/`RECONSTRUCTED` badges), and no fallback creeped into the displayed value.

**Important nuance for the demonstration:** this cycle is `regime 3`, whose calibration cell for PS1 is **sparse** (`iv_sparse_fallback = True`), which is why the gate returns `DEGRADED` rather than `ACCEPT`. This is correct conservative behaviour, not a bug. Across the full held-out set the gate distribution on 615 flagged cells is **ACCEPT 485 / DEGRADED 106 / REJECT 24** — so `ACCEPT` is the normal outcome, and it is reachable for PS1-missing on other regimes that I verified:

| Cycle | Regime | Gate | Sparse | |error| | Interval covers truth |
|---|---|---|---|---:|---|
| 970 | 20 | **ACCEPT** | False | 0.250 | ✅ `[157.758, 158.548]` |
| 1276 | 20 | **ACCEPT** | False | 0.073 | ✅ `[158.206, 158.996]` |
| 1449 | 20 | **ACCEPT** | False | 0.092 | ✅ `[158.553, 159.343]` |
| 1781 | 100 | **ACCEPT** | False | 0.211 | ✅ `[161.021, 161.523]` |
| 1821 | 100 | **ACCEPT** | False | 0.110 | ✅ `[157.849, 163.020]` |

The UI's demo is anchored to cycle `384`; presenters must therefore **say "DEGRADED — accepted with reduced trust"**, not "ACCEPT". See §8.

### Scenario B — severe multi-sensor outage (PS1 + 7 peers)

PS1 + `PS2, PS3, PS4, PS5, PS6, EPS1, FS1` all missing (the UI's own preset):

| Field | Observed |
|---|---|
| Channels flagged | **9** — the 8 injected **plus one additional peer** (`TS3` on cycle 384; `VS1` on 385/386) that the detector legitimately flagged |
| Healthy channels remaining | **5** (`FS2, TS1, TS2, TS4, VS1`) |
| Donors | `n_healthy_donors = 5`, cross-modal `5` → **below the 8-donor floor** |
| EvidenceGate | **`REJECT`** |
| Evidence state | `INSUFFICIENT_EVIDENCE`; decision `RECONSTRUCTION_REJECTED` |
| Reconstructed value | **`None`** |
| Uncertainty interval | **`None`** |
| `gated_reconstructed_mean` | **`NaN`** |
| Provenance | `value_lifecycle = REJECTED`, `accepted_value = None`, `is_inferred = True`, `reconstruction_method = rejected_train_median_fallback` |
| Internal median fallback | flagged `True` — **but withheld from every displayed field, export, and diagnosis input** |
| Abstention reason | **`"Only 5/13 healthy neighbors (<8 required)"`** |
| Reliability | `0.0` |

**PASS.** No fabricated value is presented anywhere; the abstention is explicit and quantitatively justified; donor counts are accurate. `flagged_channels = 9` and `healthy = 5` are consistent with the donor arithmetic (`14 − 9 = 5`), and the UI's "8/14 dropped" text refers to *injected* channels while the audit row correctly reports actual donors.

**Conclusion:** the app's fail-closed story is real. The internal median fallback exists by design as a downstream placeholder but is structurally prevented from reaching any measurement display, export, or diagnosis decision.

---

## 6. Test Execution Report

All commands run from `C:\Users\saket\Documents\VEYRA` in Git Bash, using the project venv.

| # | Command | Exit | Result |
|---|---|---:|---|
| 1 | `./.venv/Scripts/python.exe -m pytest -q` | **0** | **175 passed**, 0 failed, 0 skipped, 566 warnings, **667.27 s** |
| 2 | `./.venv/Scripts/python.exe -m pytest --collect-only -q` | 0 | `175 tests collected in 4.35s` |
| 3 | `./.venv/Scripts/python.exe -m ruff check --ignore E501 src dashboard tests/test_defect_*.py tests/test_phase3_reliability_matrix.py tests/test_phase4_deterministic_demo.py tests/test_final_audit_demo_lab.py tests/test_t021_dashboard_smoke.py tests/test_p34_2_app_state_and_progress.py scripts/run_deterministic_3min_demo.py` | **0** | `All checks passed!` (the README's exact command) |
| 4 | `./.venv/Scripts/python.exe -m ruff check --ignore E501 src dashboard tests` | **1** | 4 errors, all in tests outside the documented subset (see §3) |
| 5 | `git diff --check` | **0** | no whitespace errors |
| 6 | `./.venv/Scripts/python.exe scripts/run_deterministic_3min_demo.py` | **0** | 18.4 s (cache hit); demo JSON **byte-identical** to committed artifact |
| 7 | `node scripts/run_ui_transformation_browser_qa.mjs` (against **user's existing 8501 server**) | **1** | **FAILED at the first assertion** — page rendered an Overview absent from source. Root cause: stale server (D-1) |
| 8 | same harness (output redirected to temp) against **fresh 8502 server** | **0** | **`BROWSER QA PASSED: 10/10 checks across 5 viewports`**, 0 console/page/network errors |
| 9 | cold refit + metric re-derivation (custom harness, no cache) | **0** | 184.22 s; detection + all calibration artifacts identical |
| 10 | per-assignment leakage recomputation on `uci_hydraulic_split_manifest.csv` | **0** | all 10 variants: overlap **0** |
| 11 | coverage binomial re-analysis from `p34_2_uncertainty_coverage.csv` | **0** | micro `565/615 = 0.9187` reproduced; only VS1 significant |
| 12 | eligibility enumeration (all 16,384 subsets) | **0** | `6,419` eligible — matches claim |
| 13 | Scenario A/B harness (3 cycles each, UI code path) | **0** | as §5 |
| 14 | `scripts/run_final_audit_demo_matrix.py` | see §6.1 | 12-scenario matrix re-run |

**Skipped tests: none.** **Failed tests: none.** The only non-zero exits are #4 (4 lint errors outside the documented path) and #7 (stale server, environmental).

### 6.1 12-scenario matrix re-run

`scripts/run_final_audit_demo_matrix.py` was executed to test the `12/12 PASS` claim.

**Result: exit `0`; `n_scenarios = 12`, `n_pass = 12`, `n_fail = 0`.** The claim holds on a fresh execution.

The matrix's Scenario 2 (PS1, missing, 100% NaN) reports reconstructed `172.902`, `|err| 0.066`, interval `[170.795, 175.009]`, covered — **exactly** the values my independent harness produced (§5, Scenario A), which cross-validates the report and the harness against each other.

**Determinism + stale-artifact finding.** I ran the matrix **twice**: the two outputs are **byte-identical**, so the matrix is deterministic. However, both differ from the **committed** `reports/final_audit/demo_matrix_results.json` in the recovery-lifecycle details:

| Field | Committed artifact | Current code (2× reproducible) |
|---|---|---|
| `test_ep_05_TS2_genuine` state sequence | 3× `QUARANTINED` → 2× `RECOVERING` → 3× `HEALTHY` | 4× `QUARANTINED` → 2× `RECOVERING` → 2× `HEALTHY` |
| `test_ep_09_PS5_false_intermittent` → `entered_recovering` | `true` | **`false`** |

Consequence: `DEMONSTRATION_MATRIX.md` line 38 states `test_ep_09_PS5_false_intermittent` "Entered `RECOVERING`: Yes (cycles 9–10)". **The current code never moves that sensor to `RECOVERING`.** The episode verdict is unchanged and, if anything, stricter and safer (`2/2` false-intermittent episodes still blocked), so the `12/12 PASS` claim stands — but the committed artifact was generated **before** the `DEFECT-B1` sequential-recovery remediation and was never regenerated. See defect **D-11**.

I restored `demo_matrix_results.json` to its committed state after the original audit so that no release artifact was silently replaced; the mapping above is the evidence that it needed regeneration. **Resolved 2026-12-05:** the artifact was regenerated from the current tree and **retained**, and `DEMONSTRATION_MATRIX.md` was rewritten to match it, including the corrected Scenario 12 transitions.

---

## 7. Prioritised Remaining Defects

| ID | Defect | Severity | Impact on submission | Recommended action |
|---|---|---|---|---|
| **D-1** | **Every running demo server is stale — no live instance serves the current code.** Two VEYRA servers are running: pid `88548` (port `8501`, started `12:23`) and pid `556` (port `8502`, started `19:34`). Source files changed after both: `overview.py`/`analyze.py`/`educational.py` `19:05`, `explanations.py` `19:21`, `results_explanation.py` `20:10`, `demonstration_lab.py` `20:46`, `model_validation.py` `21:41`, `documentation.py` `21:49`. The `8501` instance therefore predates **six** modified modules and renders an Overview that no longer exists in the tree; it fails the project's own QA at the first assertion. | **HIGH (demonstration-blocking)** | If the demo is given on either current process, judges see UI and metrics the code no longer contains, and the shipped QA suite cannot pass. | **Restart Streamlit before the demonstration.** No code change needed. |
| **D-2** | README/PROJECT_STATE claim `168/168` tests; actual is **175**. `878.36 s` refers to an older 141-test run. | **MEDIUM (factual accuracy of the submission)** | A judge running `pytest` sees 175, not 168 — looks like careless documentation. | Update the three counts in `README.md` and `PROJECT_STATE.md` to `175/175` and the measured `667.27 s`. |
| **D-3** | Conformal undercoverage stated as "5/14" without uncertainty; only VS1 is statistically supported (§2.4). VS1's root cause (scale-model underestimate, not quantile) is undocumented. | **MEDIUM (scientific claim precision)** | Overstates certainty in the *pessimistic* direction; a reviewer computing CIs will correct it. | Restate with per-sensor n and 95% CIs; add the VS1 scale-model diagnosis. Keep all point estimates — do not remove disclosure. |
| **D-4** | `DEMONSTRATION_MATRIX.md` cites a frozen joblib (`data/experimental/ra_egcr_p29/ra_egcr_pipeline_v1.joblib`) that **does not exist**; the script uses `load_veyra_system()`. | **MEDIUM (report provenance)** | Reader cannot locate the stated artifact. | Correct the header to the actual loading path, or regenerate from the real one. |
| **D-5** | `veyra.reliability.evaluate_recovery_episodes` is exported, untested, and raises `KeyError` with the current detector (T-3). | **MEDIUM (dead public API)** | Not on any live path; will not affect the demo. | Either delete it and its export (cleanest) or repair it to accept precomputed detector masks/features **with a regression test**. Do not leave as-is. |
| **D-6** | Duplicated undercovered-sensor source of truth (`_UNDERCOVERED_HELD_OUT` hardcoded in `results_explanation.py`). | **LOW** | Drifts silently if reports are regenerated. | Load from `p34_2_model_validation_summary.json` via the existing `_load_known_undercovered_sensors()`. |
| **D-7** | 4 Ruff errors in `tests/` outside the documented lint path. | **LOW** | A reviewer who runs `ruff check tests` sees failures. | Remove 3 unused imports and the `UP012` `.encode("utf-8")`. Zero behavioural risk. |
| **D-8** | Model-cache signature accepts a legacy key, so a pre-remediation cache can be silently reused (T-5). | **LOW** | Verified behaviour-identical today; becomes a real hazard if code changes again. | Drop `legacy_sig` acceptance and bump `CACHE_CODE_VERSION`. |
| **D-9** | Legacy `unified_pipeline` + `pipeline` + `fusion` imported transitively for a single `DecisionState` enum (T-1); two recovery state machines coexist (T-2). | **LOW (architecture)** | No functional impact. | Move `DecisionState` to a leaf module; delete the legacy stack. Post-submission. |
| **D-10** | Overview "Active Anomalies" omits `REJECT`/`INSUFFICIENT_EVIDENCE` channels (they appear under "Reconstruction Activity: Protected"). | **LOW (labelling nuance)** | Could be misread as "9 channels unavailable but 0 anomalies". | One clarifying caption, or count them separately. Only if time permits. |
| **D-11** | **The committed demonstration matrix predates the sequential-recovery remediation.** `demo_matrix_results.json` and the per-episode table in `DEMONSTRATION_MATRIX.md` were generated before `DEFECT-B1`; current code is deterministic (2/2 byte-identical runs) but produces different transitions. `DEMONSTRATION_MATRIX.md:38` claims `PS5` entered `RECOVERING` at cycles 9–10; current code **never** moves it to `RECOVERING`. | **MEDIUM (release-artifact integrity)** | `12/12 PASS` still holds and the behaviour is stricter, but a judge reading the recovery table sees transitions the code no longer performs. | Regenerate `demo_matrix_results.json` and the Scenario-12 table with the current code, or annotate both as pre-remediation. |

**Not defects — do not "fix":** the `DEGRADED` outcome on cycle 384; the 5 disclosed point-estimate undercoverages; the sparse-cell conservative fallback; the internal median fallback (it is deliberately withheld). Changing thresholds or calibration to make the demo look better would destroy the audit trail (`D017`) and is explicitly out of bounds.

---

## 8. Final 4–6 Minute Demonstration Script

**Pre-flight (do this first — Defect D-1):** stop the running Streamlit process and restart it from the current tree:

```powershell
# get the PID listening on 8501, stop it, then:
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Then load the sample dataset once (So the 184 s fit / cache load happens before the clock starts) and confirm Overview shows 14/14 sensors and `STATE: READY`.

**Say "synthetic" once, early, and never imply field validation.**

---

**0:00–0:35 — Problem**
> "Industrial condition monitoring fuses pressure, power, flow, temperature and vibration. When a channel drops, freezes, drifts or clips, most pipelines silently impute a number and nobody can tell a broken sensor from a broken machine. VEYRA's question is: *when a sensor fails, should the system answer — and when must it refuse?*"

**0:35–1:15 — Architecture**
> "Six stages. A 182-feature cross-sensor detector with per-sensor calibrated thresholds. Dual-pathway reconstruction — a primary model over all peers, and a strict cross-modal model that never sees the target's own modality, so the two paths are genuinely independent evidence. Regime-aware split conformal at α = 0.10, calibrated only on validation. Then the EvidenceGate, which can accept, degrade, or reject. Then sequential recovery validation."

**1:15–1:55 — Normal monitoring**
- Overview → *Begin Analysis* → *Load UCI Sample Dataset* → *Run Intelligent Analysis*.
- **Quote:** "14 of 14 channels healthy; zero flagged cycles; no reconstruction. The system's default is observation, not inference."

**1:55–2:35 — Missing-sensor detection**
- Advanced Laboratory → **Sensor Intelligence** → Pressure filter → PS1.
- **Quote:** "Detector score 0.9999 against its calibrated threshold τ_c = 0.200 — not a global 0.5, a per-sensor threshold learned on validation."

**2:35–3:40 — Successful reconstruction with uncertainty (Scenario A)**
- Advanced → **Recovery Studio** → `Deterministic 3-Min Demo` preset.
- Show the waveform panel: real raw UCI waveform, then 100% NaN.
- **Quote:** "13 healthy donors remain — 5 same-modality, 8 cross-modal. The gate returns **DEGRADED: reconstruction permitted with reduced trust**."
- **Quote:** "Reconstructed 172.902 bar. The withheld truth was 172.836 — error 0.066 bar. The 90% interval was [170.795, 175.009] and it covers the truth."
- **Quote:** "Provenance says `RECONSTRUCTED`, not `OBSERVED`. Reliability on that channel dropped to 0.154 while its healthy peers stayed at 0.999. No median fallback was used."
- *If asked "why DEGRADED and not ACCEPT":* "This cycle's regime has a sparse calibration cell, so the gate correctly falls back to a conservative cap. Across all 615 flagged cells in the held-out benchmark the gate is ACCEPT 485, DEGRADED 106, REJECT 24."

**3:40–4:25 — Severe outage → rejection (Scenario B)**
- Same page → `Severe Multi-Sensor Outage (Trigger EvidenceGate REJECT)` preset.
- **Quote:** "PS1 plus seven peers gone. The detector flags nine channels, including one more peer it caught itself — five healthy channels remain."
- **Quote:** "Donors: 5 out of the 13 needed. Minimum is 8. The gate returns **REJECT**."
- Point at the panel: reconstructed value `—`, interval `—`, reason **"Only 5/13 healthy neighbors (<8 required)"**.
- **Quote:** "This is the whole point. There is no number here. Not a median, not a last-known value, not a zero. The system abstains and says exactly why."

**4:25–5:10 — Results and limitations**
- Advanced → **Model Validation**.
- **Quote:** "Held-out detection: precision 0.9366, recall 0.8834, F1 0.9092, false-alarm rate on non-faulty channels 0.00356."
- **Quote:** "Reconstruction on detected true faults: normalised MAE 0.0246, versus 0.0820 for ridge and 0.6238 for median imputation — and that gap is outside the 95% bootstrap interval."
- **Quote:** "Here is what does *not* work, and it is on this screen, not buried. Conformal micro-coverage is 91.9% against a 90% target, but VS1 is at 66.7% with n = 36 — the only sensor that is statistically undercovered; the interval [0.51, 0.82] excludes 0.9. Four other sensors sit below 90% by point estimate but cannot be distinguished from nominal at this sample size. There are no real sensor-fault labels anywhere in this dataset — every fault is synthetic. And a coordinated swap of seven unflagged peers can fool both pathways, because they read the same peers."

**5:10–5:45 — Contribution**
- **Quote:** "The contribution is not another imputer. It is an **evidence gate**: a system that reports reconstruction with calibrated uncertainty and full provenance when the evidence supports it, and refuses with a stated reason when it does not. Detection, reconstruction and abstention are all audited on held-out regime groups with zero leakage — 23 train, 8 validation, 8 test groups, verified overlap of zero."

**If time is short:** cut the Sensor Intelligence drill-down and the gate-distribution aside. Never cut the REJECT scenario or the limitations page — they are the submission.

**Two things not to say:** (1) don't call the 5-sensor figure "undercovered" as a flat statistical fact — say "at or below 90% by point estimate; VS1 is the one that's clearly below". (2) Don't describe `DEGRADED` as a failure; it is a permission with reduced trust.

---

## 9. Final Release Recommendation

# **CONDITIONAL PASS**

VEYRA is genuinely ready for submission **subject to five conditions**, none of which require touching the scientific core. The models, thresholds, conformal quantiles, splits and EvidenceGate policy are sound, reproducible, and honestly documented; I verified them by cold refit, independent arithmetic, per-assignment leakage recomputation, and live scenario execution.

**Binding conditions:**

1. **Restart the demo server (D-1).** Both running instances (`8501` since 12:23, `8502` since 19:34) predate the last six source edits; the `8501` one fails the project's own QA at the first check. This is the only item that can visibly damage the demonstration.
2. **Correct the test-count and timing claims (D-2)** in `README.md` and `PROJECT_STATE.md`: `168/168` → **175/175**, and the measured `667.27 s`.
3. **Restate the conformal limitation with per-sensor n and 95% CIs (D-3)**, and add the VS1 scale-model diagnosis. Do not weaken the disclosure — make it more precise.
4. **Fix the false artifact provenance in `DEMONSTRATION_MATRIX.md` (D-4)** so every cited path exists.
5. **Regenerate the demonstration matrix with current code (D-11)**, or annotate the Scenario-12 transition table as pre-`DEFECT-B1`, so the published recovery lifecycle matches what the code actually does.

**Recommended if time allows:** remove or repair the broken exported `evaluate_recovery_episodes` (D-5, with a regression test), deduplicate the undercovered-sensor list (D-6), and clear the 4 lint errors (D-7).

**Not blocking:** T-1/T-2 legacy module retirement, cache-signature hardening (D-8), and the Overview anomaly-count caption (D-10) are post-submission work.

**Why D-11 does not block:** the demonstration matrix is a *validation artifact*, not part of the running system. Its pass/fail verdict is reproducible and correct; only the narration of one transition detail is stale, and the demo script in §8 never depends on that table.

**Why not an unconditional PASS:** two of the four conditions (D-1, D-4) are cases where the repository, as it stands, would show a reviewer something other than what the source says. That is a release-process defect, not a scientific one — which is why the verdict is conditional rather than failing.

**Why not FAIL:** every substantive scientific claim I could test reproduced. The numbers are not manufactured, the abstention is real, the leakage is genuinely zero, and the limitations are disclosed rather than hidden. The prototype does what it says it does.

---

## Appendix A — Reproducibility Probes (exact figures)

**Cold refit vs cached system** (`RAEGCRPipeline(random_state=20261201, alpha=0.10, min_healthy_sensors=8, cv_splits=2)`, fit on 2,559 train rows / 1,419 parents, calibrated on 837 val rows):

| Artifact | Cold fit | Cached | Equal |
|---|---|---|---|
| `detector.thresholds_` (14) | 0.10–0.55 | same | ✅ |
| `accept_width_ratios_` | 0.45 (FS1 1.00, VS1 0.725) | same | ✅ |
| `reject_width_ratios_` | 0.65 (PS4 1.50, FS1 1.167, VS1 0.9889) | same | ✅ |
| `sensor_quantiles_` | PS1 0.567 … VS1 3.7142 | same | ✅ |
| `deduplicated_calibration_counts_` | 32–52 | same | ✅ |
| Held-out confusion | 576/39/76/10901 | same | ✅ |

**Gate distribution, held-out `test_df`, 615 flagged channel-cells:** `ACCEPT 485`, `DEGRADED 106`, `REJECT 24`; sparse-fallback cells `87/615 (14.1%)`.

**Deterministic demo (cycle 384, PS1 Missing 2.5σ):** score `0.9999` / `τ_c 0.20`; reconstructed `172.90174`; truth `172.83617`; `|err| 0.06557`; interval `[170.79463, 175.00885]`; covered `true`; `is_inferred true`; `abstained false`; runtime `18.4 s` with cache.

**Recovery lifecycle (`test_ep_05_TS2_genuine`):** step 1 → cycle 2 `HEALTHY` (0.0004); step 2 → cycle 3 `QUARANTINED` (0.9918); step 9 → cycle 11 `RECOVERING` (0.0001); step 10 → cycle 15 `HEALTHY` (0.0001).

## Appendix B — What I did NOT verify

Stated plainly so it is not mistaken for a pass:

1. I did **not** regenerate `reports/p34_2/*` with `scripts/run_p34_model_validation.py` end-to-end. Instead I verified the **detection** metrics on a cold refit (exact match), the **arithmetic** of every reconstruction and coverage figure from its stated numerators/denominators (exact match), and the **calibration artifacts** (exact match). **Superseded 2026-12-05:** the reconstruction MAE *was* then recomputed independently from the raw benchmark data — re-implementing the metric (`|truth − prediction| / channel_scale` on identical detector-masked and oracle-masked inputs, TP population `y_true = y_pred = 1`) rather than calling the project's evaluation function. Result: TP `0.024634675312062478` vs published `0.024634675312062478` (**delta `0.0`**), oracle `0.02867311728769` vs `0.02867311728769` (delta `7e-18`), ridge `2.8e-16`, median `0.0`, `TP n = 576` and oracle `n = 652` both exact, and the paired parent-cluster bootstrap on the TP population reproduced the published CI `[-0.0718, -0.0434]` exactly. Per-sensor TP normalized MAE (independently recomputed): `PS1 0.0133`, `PS2 0.0058`, `PS3 0.0114`, `PS4 0.0283`, `PS5 0.0111`, `PS6 0.0102`, `EPS1 0.0274`, `FS1 0.0157`, `FS2 0.0238`, `TS1 0.0187`, `TS2 0.0194`, `TS3 0.0157`, `TS4 0.0131`, `VS1 0.1853` (worst, on a `0.083`-bar channel scale).
2. I did **not** re-measure the runtime/memory claims (`0.9984 s` for 2,205 cycles, `886.31 MB` RSS) or the `6.68×`/`1.55×` speedups. **Documented-only.**
3. I did **not** run `scripts/run_final_competition_browser_verification.mjs`; the project already discloses it passes `18/21` due to stale colour selectors.
4. I did **not** exercise every upload format (Parquet/Feather/NPY/NPZ/MAT/ZIP/TAR/HDF5/XML/`.32`) through the UI; the ingestion adapter suite is covered by `tests/test_universal_ingestion.py` (in the 175 passing).
5. I did **not** click through every page interactively as a human would; navigation and the two Recovery Studio presets were exercised by the CDP harness, and the remaining views were read in source and rendered during the QA run.
6. I did **not** modify any file under `src/`, `dashboard/`, `data/`, or any existing report. The only file I created is this audit. Running the project's own scripts rewrote `reports/final_audit/demo_matrix_results.json` (by design); I compared it against the committed version, recorded the difference above (§6.1), and **restored the file to its committed state** so no release artifact was silently replaced. `deterministic_3min_demo.json` came back byte-identical and required no restoration. **Update 2026-12-05 (remediation pass):** the stale artifact *was* regenerated and retained so that `DEMONSTRATION_MATRIX.md` could be corrected to match it; the documentation changes listed there are the only edits made to this repository in that pass.
