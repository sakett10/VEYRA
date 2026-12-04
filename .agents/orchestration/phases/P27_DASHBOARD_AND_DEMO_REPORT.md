# P27: Dashboard Upgrade & 8-Stage First-Place Demonstration Report

**Phase:** `P27`  
**Date:** 2026-12-01  
**Implementation:** `dashboard/app.py`, `scripts/run_p27_demo_scenario.py`  
**Artifacts:** `experiments/results/p27/p27_demo_stages.json`, `experiments/results/p27/p27_demo_forensic_traces.csv`

---

## 1. Dashboard Upgrade (`dashboard/app.py`)
Preserving all 5 tabs and existing `AppTest` compatibility (`tests/test_t021_dashboard_smoke.py`), `dashboard/app.py` now integrates:
- **Tab 1 (System Overview & Evaluation):** EXP-001, P22, and RA-EGCR coverage/reliability metrics.
- **Tab 2 (Sensor Intelligence & Detection):** Per-sensor reliability bar chart, `JointEquipmentSensorReasoner` (`joint_state`, `n_healthy_modalities`, `confounding_risk`, `reason`), and expandable 25-field `ForensicDecisionRecord` table (`P26`).
- **Tab 3 (Reconstruction Lab & Provenance):** Observed vs. gated reconstruction + conformal uncertainty plot, plus an interactive **Competing Experts & Active Evidence Acquisition** lab where judges inject `Missing`, `Drift (+sigma)`, or `Noise (+std)` on any sensor and inspect `selected_expert`, `disagreement_norm`, `EvidenceGate` decision, and `ActiveEvidenceAcquisitionEngine` recommendation.
- **Tab 4 (Equipment Diagnosis):** Evidence-gated equipment diagnosis (`cooler`, `valve`, `pump`, `accumulator`) and cycle mean reliability.
- **Tab 5 (Recovery Monitoring, Adversarial Lab & 8-Stage Demo):** Sequential recovery trace, `P26` Adversarial Benchmark table (`p26_adversarial_benchmark.csv`), and `P27` 8-stage reproducible demonstration viewer (`p27_demo_stages.json`).

---

## 2. Reproducible 8-Stage End-to-End Demonstration (`p27_demo_stages.json`)

| Stage | Description | Observed Pipeline Output |
| :---: | :--- | :--- |
| **1** | Healthy system (`opt_row`) | `HEALTHY_EQUIP_HEALTHY_SENSORS`, `n_faulty = 0`, `mean_reliability = 0.9999` |
| **2** | Simultaneous sensor faults (`PS1` drift, `FS1` missing, `VS1` noise) | `MULTIPLE_SIMULTANEOUS_SENSOR_FAULTS`, `faulty_sensors = ['PS1', 'FS1']` |
| **3** | Equipment degradation + simultaneous faults | `equipment_degraded = True`, `cooler_pred = 3 == cooler_true = 3` |
| **4** | Adaptive reconstruction (`PS1`) | `y_reg = 172.734`, `y_xm = 172.931`, `y_stat = 171.869`, `ps1_true = 172.836`, `abs_err = 0.102`, `Gate = DEGRADED` |
| **5** | Active evidence recommendation | Recommends `PS2` (`pressure`) |
| **6** | Deliberate evidence destruction (8 sensors missing) | `INSUFFICIENT_EVIDENCE`, `ps1_gate_decision = REJECT`, `ps1_gated_reconstructed = null` |
| **7** | Sensor recovery (`PS1` restored) | `QUARANTINED -> RECOVERING (1, 2) -> VALIDATED (3) -> HEALTHY (trust = 0.96)` |
| **8** | Forensic explanation (`C384-PS1-0`) | Complete 25-field `ForensicDecisionRecord` (`supporting_modalities = 5/5`, `rejected_evidence = ['PS1', 'FS1', 'TS1', 'TS3']`) |
