# VEYRA Experimental Orchestration — Task Queue

Allowed states: `BLOCKED`, `READY`, `IN_PROGRESS`, `QA_PENDING`, `QA_FAILED`, `COMPLETE`, `CANCELLED`.

---

## P01: EXTRACTOR QA REMEDIATION

### Task `EXP-T001`
- **Task ID:** `EXP-T001`
- **Phase ID:** `P01`
- **Objective:** Close independent QA findings on the missingness feature extractor (restrict to real numeric `np.integer`/`np.floating` dtypes, reject complex/boolean/string/object inputs, add rejection and integer tests, verify unit/regression/lint/diff-check, and obtain independent QA).
- **Assigned agent:** `orchestrator` (remediation & execution) + `qa-auditor` (independent static audit)
- **Input artifacts:** `src/veyra/experimental/missingness_features.py`, `tests/test_missingness_features.py`
- **Authorized files:** `src/veyra/experimental/missingness_features.py`, `tests/test_missingness_features.py`
- **Expected output:** Hardened real-numeric dtype check + explicit rejection/integer tests + passing unit/regression/lint checks + QA `PASS`.
- **Dependencies:** None
- **Validation commands:**
  - `python -m pytest -q tests/test_missingness_features.py`
  - `python -m pytest -q tests/test_t009_fault_injection.py tests/test_t010_detection.py`
  - `python -m ruff check src/veyra/experimental tests/test_missingness_features.py`
  - `git diff --check`
- **Actual test evidence:**
  - `tests/test_missingness_features.py`: `16 passed in 0.07s`
  - `tests/test_t009_fault_injection.py tests/test_t010_detection.py`: `6 passed in 4.64s`
  - `ruff check`: `All checks passed!`
  - `git diff --check`: exit code `0`
- **QA verdict:** `PASS` (static read-only inspection by `qa-auditor`; runtime execution verified by orchestrator due to subagent shell-tool limitation)
- **Retry count:** `0`
- **Final status:** `COMPLETE`
- **Handover summary:** `extract_missingness_features` accepts real numeric arrays (`np.integer`, `np.floating`), rejects complex/boolean/string/object/empty/non-1D/`±inf` inputs, and passes all 16 unit tests and 6 regression tests. Ready for user authorization to begin `P02`.

---

## P02–P07: DOWNSTREAM PHASES

### Task `EXP-T002`
- **Task ID:** `EXP-T002`
- **Phase ID:** `P02`
- **Objective:** Generate separate missingness-aware experimental dataset (`98 + 56 = 154` features) reusing original raw waveforms, variant seeds, IDs, parent cycles, and splits, after dry-run audit.
- **Assigned agent:** `data-engineer` (P02.1) + `research-agent` (P02.2) + `orchestrator` (P02.3) + `qa-auditor` (P02.4/P02.5)
- **Input artifacts:** `data/raw/uci_hydraulic_447/`, `data/splits/uci_hydraulic_split_manifest.csv`, `data/synthetic/synthetic_benchmark_14ch.csv`, `data/synthetic/synthetic_metadata.csv`, `src/veyra/experimental/missingness_features.py`
- **Authorized files:** `.agents/orchestration/phases/P02_FORENSIC_DESIGN.md`, `scripts/generate_missingness_experimental_dataset.py`, `data/experimental/missingness_aware_benchmark_154f.csv`, `data/experimental/missingness_aware_metadata.json`
- **Expected output:** Separate `4,224 x 185` experimental dataset + metadata JSON + independent 21-variant & full alignment validation
- **Dependencies:** `EXP-T001` (`COMPLETE`)
- **Validation commands:**
  - `python scripts/generate_missingness_experimental_dataset.py`
  - `python -m pytest -q tests/test_missingness_features.py tests/test_t008_ingestion_and_splits.py tests/test_t009_fault_injection.py tests/test_t010_detection.py`
  - `python -m ruff check src/veyra/experimental tests/test_missingness_features.py scripts/generate_missingness_experimental_dataset.py`
  - `git diff --check`
- **Actual test evidence:**
  - Generated `data/experimental/missingness_aware_benchmark_154f.csv` (`4,224 x 185`, SHA-256 `7436aed91902198deffaa98e09313a2102a42eaf68d1862af79c49d3db59b6df`)
  - `INDEPENDENT_21_VARIANT_AND_FULL_ALIGNMENT_VALIDATION_PASS` (`max_stat_diff: 4.55e-13`)
  - `28 passed in 8.26s` (`pytest`); `All checks passed!` (`ruff`); `git diff --check` clean
- **QA verdict:** `PASS` (static read-only audit by `qa-auditor`; runtime validation executed by orchestrator)
- **Retry count:** `0`
- **Final status:** `COMPLETE`
- **Handover summary:** Experimental `154`-feature dataset generated and verified without modifying baseline artifacts; ready for `P03` upon user authorization.

### Task `EXP-T003` (`P03`)
- **Task ID:** `EXP-T003`
- **Phase ID:** `P03`
- **Objective:** Independently validate generated experimental dataset (`4,224 x 185`, `154` features, zero leakage, exact provenance).
- **Assigned agent:** `data-engineer`, `research-agent`, `qa-auditor`, `orchestrator`
- **Input artifacts:** `data/experimental/missingness_aware_benchmark_154f.csv`, `data/experimental/missingness_aware_metadata.json`, `data/synthetic/synthetic_benchmark_14ch.csv`
- **Authorized files:** Read-only + `.agents/orchestration/phases/P03_P04_VALIDATION_AND_BASELINE_AUDIT.md`
- **Expected output:** Independent validation & audit reports (`PASS`)
- **Dependencies:** `EXP-T002` (`COMPLETE`)
- **Validation commands:** 10-check P03 validation script (`P03_ALL_10_CHECKS_PASS`)
- **Actual test evidence:** `P03_ALL_10_CHECKS_PASS 4224 185 max_stat_diff=4.547e-13 7436aed91902198d`
- **QA verdict:** `PASS` (`data-engineer` PASS, `research-agent` PASS, `qa-auditor` static PASS)
- **Retry count:** `0`
- **Final status:** `COMPLETE`
- **Handover summary:** Experimental `154`-feature dataset validated; P06 must report per-fault-type metrics separating `missing_*` from non-missing faults.

### Task `EXP-T004` (`P04`)
- **Task ID:** `EXP-T004`
- **Phase ID:** `P04`
- **Objective:** Reproduce original `98`-feature detector baseline against `EXP-001` and audit metric definitions, diagnosis population mismatch, and recovery limitations.
- **Assigned agent:** `ml-engineer`, `evaluation-agent`, `orchestrator`
- **Input artifacts:** `data/synthetic/synthetic_benchmark_14ch.csv`, `experiments/results/detection_metrics.csv`, `experiments/results/diagnosis_separation.csv`, `experiments/results/recovery_evaluation.csv`
- **Authorized files:** Read-only + `.agents/orchestration/phases/P03_P04_VALIDATION_AND_BASELINE_AUDIT.md`
- **Expected output:** Machine-precision baseline reproduction + methodology audit
- **Dependencies:** `EXP-T003` (`COMPLETE`)
- **Validation commands:** Read-only reproduction of `StatisticalFaultDetector` & `MLSensorFaultDetector` (`seed=20261201`)
- **Actual test evidence:** `BASELINE_REPRO_MAX_ABS_DIFF: 1.110e-16` across all `val`/`test`/`test_interior` detection metrics
- **QA verdict:** `PASS` (`ml-engineer` PASS, `evaluation-agent` audit complete; final QA in Segment 3)
- **Retry count:** `0`
- **Final status:** `COMPLETE`
- **Handover summary:** `98`-feature baseline reproduced to `1.110e-16`. Ready for `P05` authorization.

### Task `EXP-T005` (`P05`)
- **Task ID:** `EXP-T005`
- **Phase ID:** `P05`
- **Objective:** Train augmented `154`-feature detector under identical split/model/seed/hyperparameters.
- **Assigned agent:** `ml-engineer`, `orchestrator`
- **Input artifacts:** `data/experimental/missingness_aware_benchmark_154f.csv`
- **Authorized files:** `src/veyra/experimental/augmented_detector.py`, `scripts/run_missingness_experiment.py`, `tests/test_p05_augmented_detector.py`, `experiments/experimental_missingness/p05_augmented_config.json`
- **Expected output:** Augmented `154`-feature detector + separate config & hashes
- **Dependencies:** `EXP-T003` (`COMPLETE`), `EXP-T004` (`COMPLETE`)
- **Validation commands:** `python -m pytest -q tests/test_p05_augmented_detector.py`
- **Actual test evidence:** `2 passed in 6.30s`; train time `4.7294 s` (`seed=20261201`, `threshold=0.5`)
- **QA verdict:** `PASS`
- **Retry count:** `0`
- **Final status:** `COMPLETE`
- **Handover summary:** `154`-feature detector trained cleanly with zero metadata/label leakage.

### Task `EXP-T006` (`P06`)
- **Task ID:** `EXP-T006`
- **Phase ID:** `P06`
- **Objective:** Controlled comparative evaluation (`Baseline_98f` vs `Augmented_154f`).
- **Assigned agent:** `evaluation-agent`, `qa-auditor`, `orchestrator`
- **Input artifacts:** `experiments/experimental_missingness/p06_*.csv`, `p06_error_analysis.json`
- **Authorized files:** `.agents/orchestration/phases/P05_P06_AUGMENTED_DETECTOR_EVALUATION.md`, `experiments/experimental_missingness/*`
- **Expected output:** Comparative evaluation, per-sensor/per-fault/error analysis, and QA sign-off
- **Dependencies:** `EXP-T004` (`COMPLETE`), `EXP-T005` (`COMPLETE`)
- **Validation commands:** `python scripts/run_missingness_experiment.py`, `python -m pytest -q`, `python -m ruff check`
- **Actual test evidence:** Test `Fault-F1` `0.6891 -> 0.8846`, `missing_faults_recall` `0.1574 -> 0.9954`, `drift` regression `-0.0273`
- **QA verdict:** `PASS`
- **Retry count:** `0`
- **Final status:** `COMPLETE`
- **Handover summary:** Comparative evaluation complete; ready for `P07` final independent audit upon authorization.

### Task `EXP-T007` (`P07`)
- **Task ID:** `EXP-T007` | **Phase ID:** `P07` | **Objective:** Final independent leakage, reliability, and methodology audit | **Assigned agent:** `research-agent`, `data-engineer`, `ml-engineer`, `evaluation-agent`, `qa-auditor` + orchestrator runtime verification | **Input artifacts:** `P02`–`P06` artifacts | **Authorized files:** Read-only + `experiments/experimental_missingness/p07_multiseed_sensitivity.csv` + `.agents/orchestration/phases/P07_FINAL_RESEARCH_AUDIT.md` | **Expected output:** Final research audit | **Dependencies:** `EXP-T006` (`COMPLETE`) | **Validation commands:** `python -m pytest -q`, `python -m ruff check ...`, `git diff --check`, multi-seed (`20261201`–`20261204`), SHA-256 verification | **Actual test evidence:** `35 passed in 31.42s`, `ruff` clean, `git diff --check` clean, `EXP-001` & `154f` hashes verified | **QA verdict:** `CONDITIONAL PASS` (`qa-auditor` static `PASS`, `data-engineer` `PASS`, `ml-engineer` `PASS`, `evaluation-agent` `CONDITIONAL PASS`, `research-agent` `CONDITIONAL PASS`) | **Retry count:** `0` | **Final status:** `COMPLETE` (`CONDITIONAL PASS`) | **Handover summary:** Audit complete in `.agents/orchestration/phases/P07_FINAL_RESEARCH_AUDIT.md`.

### Task `EXP-T008` (`P08`)
- **Task ID:** `EXP-T008` | **Phase ID:** `P08` | **Objective:** Benign missingness robustness, Hybrid detector comparison, and group-level evaluation | **Assigned agent:** `research-agent`, `data-engineer`, `ml-engineer`, `evaluation-agent`, `qa-auditor` + orchestrator | **Input artifacts:** `P02` dataset + `P07` audit | **Authorized files:** `scripts/generate_benign_missingness_dataset.py`, `src/veyra/experimental/hybrid_detector.py`, `tests/test_p08_hybrid_detector.py`, `scripts/run_p08_robustness_experiment.py`, `data/experimental/benign_missingness_*`, `experiments/experimental_missingness/p08_*`, `.agents/orchestration/phases/P08_*` | **Expected output:** `P08_ROBUSTNESS_AND_GENERALISATION.md` | **Dependencies:** `EXP-T007` (`COMPLETE`) | **Validation commands:** `python -m pytest -q`, `python -m ruff check ...`, `git diff --check`, preserved SHA-256 checks | **Actual test evidence:** `37 passed`, `ruff` clean, `git diff --check` clean, all 6 preserved hashes verified | **QA verdict:** `CONDITIONAL PASS` (`data-engineer` `PASS`, `ml-engineer` `PASS`, `evaluation-agent` `PASS`, `research-agent` `CONDITIONAL PASS`, `qa-auditor` static `CONDITIONAL PASS`) | **Retry count:** `0` | **Final status:** `COMPLETE` (`CONDITIONAL PASS`) | **Handover summary:** Complete in `.agents/orchestration/phases/P08_ROBUSTNESS_AND_GENERALISATION.md`.

### Task `EXP-T009` (`P09`)
- **Task ID:** `EXP-T009` | **Phase ID:** `P09` | **Objective:** 28 cross-sensor physical consistency residuals (`4`-fold group-aware OOF) + `val`-only threshold calibration | **Assigned agent:** `research-agent`, `evaluation-agent` + orchestrator | **Final status:** `COMPLETE` (`PASS`) | **Handover summary:** Complete in `.agents/orchestration/phases/P09_CONSISTENCY_AND_CALIBRATION.md`.

### Task `EXP-T010` (`P10`)
- **Task ID:** `EXP-T010` | **Phase ID:** `P10` | **Objective:** Heteroscedastic split-conformal uncertainty + `VeyraPipeline` provenance + conformal recovery | **Assigned agent:** `reliability-engineer` + orchestrator | **Final status:** `COMPLETE` (`PASS`) | **Handover summary:** Complete in `.agents/orchestration/phases/P10_HETEROSCEDASTIC_UNCERTAINTY.md`.

### Task `EXP-T011` (`P11`)
- **Task ID:** `EXP-T011` | **Phase ID:** `P11` | **Objective:** Reliability-weighted 112-feature equipment condition diagnosis + abstention | **Assigned agent:** `ml-engineer` + orchestrator | **Final status:** `COMPLETE` (`PASS`) | **Handover summary:** Complete in `.agents/orchestration/phases/P11_RELIABILITY_DIAGNOSIS.md`.

### Task `EXP-T012` (`P12`)
- **Task ID:** `EXP-T012` | **Phase ID:** `P12` | **Objective:** Upgrade `dashboard/app.py` with Robustness & Reliability Lab (`P08–P11`) tab and verify | **Final status:** `COMPLETE` (`42 passed`, `ruff` clean; live Chrome DevTools skipped due to `DevToolsActivePort` ENOENT) | **Handover summary:** See `.agents/orchestration/phases/SESSION_ENGINEERING_REPORT.md`.

### Task `EXP-T013` (`P13`)
- **Task ID:** `EXP-T013` | **Phase ID:** `P13` | **Objective:** Independent audit of P09–P12 (`P13.1`–`P13.4`) | **Assigned agent:** `research-agent`, `reliability-engineer`, `ml-engineer`, `qa-auditor` | **Final status:** `COMPLETE` (`FAIL` — 2 Critical, 10 Major defects -> P14 remediation) | **Handover summary:** Recorded in `.agents/orchestration/phases/P13_INDEPENDENT_AUDIT.md`.

### Task `EXP-T014` (`P14`)
- **Task ID:** `EXP-T014` | **Phase ID:** `P14` | **Objective:** Remediate P13 Critical & Major defects (`ReliabilityAwareFusion`, `HeteroscedasticConformal`, `ValCal` parity, OOF P11 ablations) | **Final status:** `COMPLETE` (`PASS`) | **Handover summary:** Recorded in `.agents/orchestration/phases/P14_REMEDIATION.md`.

### Tasks `EXP-T015` (`P15`) & `EXP-T016` (`P16`)
- **Tasks:** `EXP-T015` (`P15`), `EXP-T016` (`P16`) | **Objective:** `UnifiedVeyraPipeline`, dynamic reliability, `DecisionState`, conformal recovery integration | **Final status:** `COMPLETE` (`PASS`) | **Handover summary:** Recorded in `P15_UNIFIED_PIPELINE.md` & `P16_RELIABILITY_AND_RECOVERY.md`.

### Task `EXP-T017` (`P17`)
- **Task ID:** `EXP-T017` | **Phase ID:** `P17` | **Objective:** Upgrade `dashboard/app.py` to 5 tabs on `UnifiedVeyraPipeline` & verify via `AppTest` | **Final status:** `COMPLETE` (`PASS` — `1 passed in 81.51s`, `ruff` clean) | **Handover summary:** Recorded in `P17_DASHBOARD_ENGINEERING.md`.

### Task `EXP-T018` (`P18`)
- **Task ID:** `EXP-T018` | **Phase ID:** `P18` | **Objective:** Profile `UnifiedVeyraPipeline` & evaluate `G=8` group-level robustness | **Final status:** `COMPLETE` (`PASS` — `0.629 ms/cycle` inference, `14.55 MB` peak) | **Handover summary:** Recorded in `P18_ROBUSTNESS_AND_PERFORMANCE.md`.

### Task `EXP-T019` (`P19`)
- **Task ID:** `EXP-T019` | **Phase ID:** `P19` | **Objective:** System-wide validation, documentation sync, and research release preparation | **Assigned agent:** `qa-auditor` + orchestrator | **Final status:** `COMPLETE` (`PASS`) | **Handover summary:** Recorded in `.agents/orchestration/phases/P19_SYSTEM_VALIDATION_AND_RELEASE.md`.

### Task `EXP-T020` (`P20`)
- **Task ID:** `EXP-T020` | **Phase ID:** `P20` | **Objective:** Repository-wide engineering audit & defect remediation across P01–P19 | **Assigned agent:** All 6 specialist agents + orchestrator | **Final status:** `COMPLETE` (`CONDITIONAL PASS` — `51 passed`, `ruff` clean, `git diff --check` clean, `5/5` hashes verified) | **Handover summary:** Recorded in `P20_COMPREHENSIVE_AUDIT.md`, `P20_DEFECT_REGISTER.md`, `P20_REMEDIATION_REPORT.md`, `P20_FINAL_VERIFICATION.md`.

### Task `EXP-T021` (`P21`)
- **Task ID:** `EXP-T021` | **Phase ID:** `P21` | **Objective:** Group/sensor uncertainty, cross-modal reconstruction, multi-fault, fault-vs-degradation, sequential recovery, & SenseFusion compliance | **Final status:** `COMPLETE` (`CONDITIONAL PASS` — `51 passed`, `ruff` clean, `9/9` SenseFusion requirements verified) | **Handover summary:** Recorded in `.agents/orchestration/phases/P21_*.md`.

### Task `EXP-T022` (`P22`)
- **Task ID:** `EXP-T022` | **Phase ID:** `P22` | **Objective:** Mathematical foundations & RA-EGCR redesign (`src/veyra/ra_egcr/`), cross-modal & multi-fault evaluation, ablations, dashboard integration, and full verification | **Final status:** `COMPLETE` (`CONDITIONAL PASS` — `59 passed`, `ruff` clean, `5/5` preserved hashes verified) | **Handover summary:** Recorded in `.agents/orchestration/phases/P22_*.md`.

### Task `EXP-T023` (`P23`)
- **Task ID:** `EXP-T023` | **Phase ID:** `P23` | **Objective:** Independent mathematical, statistical, calibration, cross-modal, leakage, and adversarial multi-fault audit of P22 RA-EGCR + targeted defect remediation | **Final status:** `COMPLETE` (`CONDITIONAL PASS` — `65 passed`, `ruff` clean, `5/5` preserved hashes verified) | **Handover summary:** Recorded in `.agents/orchestration/phases/P23_*.md`.

### Task `EXP-T023-8` (`P23.8`)
- **Task ID:** `EXP-T023-8` | **Phase ID:** `P23.8` | **Objective:** Calibration consistency (`selection_masks` + `deduplicate_by_parent`), mathematical proof review, `FS1` multi-fault remediation, sensor-specific width gating, and independent verification | **Final status:** `COMPLETE` (`CONDITIONAL PASS` — `68/68` pytest, `17/17` P22/P23/P23.8 post-format pytest, `ruff` clean, `5/5` hashes verified) | **Handover summary:** Recorded in `.agents/orchestration/phases/P23_8_*.md`.

### Tasks `EXP-T024`–`EXP-T028` (`P24`–`P28`)
- **Task IDs:** `EXP-T024` (`P24`), `EXP-T025` (`P25`), `EXP-T026` (`P26`), `EXP-T027` (`P27`), `EXP-T028` (`P28`) | **Objective:** Baseline hardening, Joint Equipment/Sensor Reasoning, Competing Adaptive Experts, Dynamic Trust Lifecycle, Active Evidence Acquisition, Forensic Provenance, Adversarial Benchmark, Dashboard Upgrade, 8-Stage Demo, and Independent Audit | **Final status:** `COMPLETE` (`CONDITIONAL PASS` — `72/72` pytest, `ruff` clean, `git diff --check` clean, `5/5` preserved hashes verified) | **Handover summary:** Recorded in `.agents/orchestration/phases/P24_*.md`–`P28_*.md`.

### Task `EXP-T029` (`P29`)
- **Task ID:** `EXP-T029` | **Phase ID:** `P29` | **Objective:** Conditional freeze/clipping remediation, external dataset audit & Paderborn-schema adapter, real-data CSV/manual ingestion, evidence-grounded explanations, 9-page industrial dashboard + Plotly charts, benchmark audit, 10-step guided demo, SenseFusion compliance matrix, and final QA freeze | **Final status:** `COMPLETE` (`CONDITIONAL PASS` — `76/76` pytest, `ruff` clean, `git diff --check` clean, `5/5` preserved hashes verified) | **Handover summary:** Recorded in `.agents/orchestration/phases/P29_*.md`.
