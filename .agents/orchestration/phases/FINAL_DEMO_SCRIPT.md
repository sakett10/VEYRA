# VEYRA 5-Minute Live Competition Demo Script (SNH'26 SenseFusion)

**Launch Command:** `python -m streamlit run dashboard/app.py` (allow ~95s for initial `@st.cache_resource` fit on `train`/`val`).

1. **0:00–0:45 — Problem & System Overview (`System Overview`):**
   - Point out the 14 physical sensors across 5 modalities (Pressure, Power, Flow, Temperature, Vibration; virtual channels `CE, CP, SE` excluded).
   - Select a healthy held-out UCI test cycle: show `HEALTHY_EQUIP_HEALTHY_SENSORS`, `5/5` modalities healthy, reliability `~0.999`.
2. **0:45–1:45 — Real-Data CSV / Fault Injection (`Sensor Analysis`):**
   - Switch to a corrupted cycle (or upload `uci_cycle_384_ps1_missing.csv` and map columns) — explicitly state all sensor faults are **software-simulated** on real UCI measurements.
   - Show per-sensor `INFERRED` / `DEGRADED` status, evidence-grounded justification text, and JSON/CSV export buttons.
3. **1:45–2:45 — Cross-Modal Reconstruction, Experts & Uncertainty (`Multimodal Reconstruction`):**
   - Show the Observed vs. Gated Reconstruction Plotly chart with 90% conformal bands.
   - Inject a simulated `Missing` or `Drift (+2.5 sigma)` fault in the Competing Experts lab: show `selected_expert`, `disagreement_norm`, `EvidenceGate` decision, and `ActiveEvidenceAcquisitionEngine` recommendation.
4. **2:45–3:30 — Safe Abstention (`Insufficient Evidence`):**
   - Note that when `< 8` healthy neighbors remain (e.g., 8-sensor outage), `EvidenceGate` outputs `REJECT` and `INSUFFICIENT_EVIDENCE` rather than silently fabricating values.
5. **3:30–4:30 — Controlled Sensor Recovery (`Sensor Recovery` & `Guided Demonstration`):**
   - Open `Sensor Recovery` (`test_ep_05_TS2_genuine`): show `QUARANTINED` holding during faulted Steps 4–9 (even when single-cycle detector misses Steps 6–7!), and controlled readmission after 3 clean cycles + EWMA check.
   - Step through `Guided Demonstration` (`Next Step` / `Restart Demo`).
6. **4:30–5:00 — Forensic Audit & Honest Scope (`Evidence & Decision Audit` & `Benchmark Laboratory`):**
   - Show the 24-field `ForensicDecisionRecord` table, `P25`/`P26`/`P29` benchmarks (`test_fault_f1 = 0.9092`, `overall_coverage = 0.9291`), and disclose limitations honestly (synthetic faults, research prototype, not safety-certified).
