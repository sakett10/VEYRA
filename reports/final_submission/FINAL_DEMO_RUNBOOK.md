# VEYRA Final 3-Minute Competition Demo Runbook

**Launch Command (Offline, Zero External APIs):**
```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```
**URL:** `http://127.0.0.1:8501`  
**CLI Reproducibility Verification:** `.\.venv\Scripts\python.exe scripts/run_deterministic_3min_demo.py` (writes `reports/final_audit/deterministic_3min_demo.json`)

---

## Timed 3-Minute Walkthrough

| Time | Page | Action & Exact Verified System Behavior |
|---|---|---|
| **0:00 – 0:25** | **`Overview`** | State the problem: multi-rate industrial sensors (`100 Hz / 10 Hz / 1 Hz`) suffer missingness, freezes, drift, and bias that corrupt downstream diagnosis when blindly imputed. Click **`Load UCI Sample Dataset`** (`healthy`, Cycle `384`) -> **`Validate and Analyse Dataset`**. Show `14/14` sensors analyzed (`PRESENT_AND_HEALTHY`), `0` flagged cycles, `DEGRADING_EQUIP_HEALTHY_SENSORS`, and mention multi-cycle focus selector (`DEFECT-B2`) + abstention on single-sensor `PS5.txt` uploads. |
| **0:25 – 0:55** | **`Sensor Intelligence`** | Click **`Sensor Intelligence ->`**. Highlight the **All 14 Physical Sensors Matrix** grouped across all `5` modalities (`PS1–PS6`, `EPS1`, `FS1–FS2`, `TS1–TS4`, `VS1`). Select **`PS1`** to inspect raw cycle waveform, anomaly score (`0.000` < `tau_c = 0.20`), and clean `OBSERVED` provenance. |
| **0:55 – 1:45** | **`Recovery Studio`** | Open `Recovery Studio` with **`Deterministic 3-Minute Demo (PS1 Missing @ 2.5σ)`**:<br>1. Show original vs corrupted raw `6,000`-sample waveform (`100%` NaN dropout).<br>2. Show live `RAEGCRPipeline` detection (`score = 0.9999 >= tau_c = 0.20`), dynamic `PS1` reliability drop (`0.1536`) while healthy `PS2` stays `0.9999`, and `PRESENT_AND_DEGRADED`.<br>3. Show `EvidenceGate` permitting `SUPPORTED_WITH_UNCERTAINTY`: withheld ground truth **`172.83617 bar`**, reconstructed **`172.90174 bar`** (`|error| = 0.06557 bar`), 90% split-conformal interval **`[170.79463, 175.00885]`** (**Covered**), provenance `is_inferred = True`, `RA_EGCR_MultiPathway`.<br>4. Toggle **`Severe Multi-Sensor Outage`** (`8` missing channels) -> point out live **`EVIDENCE GATE: REJECT` / `STATE: REJECTED`** with withheld prediction (`None`) rather than fabricated guesses. |
| **1:45 – 2:25** | **`Recovery Studio` (Step E) & `Evidence & Audit`** | Scroll to **Guided 10-Step Recovery Walkthrough** (`test_ep_05_TS2_genuine`): step `Step 1 (Cycle 2 HEALTHY)` -> `Step 2 (Cycle 3 QUARANTINED, score 0.9918)` -> `Step 9 (Cycle 11 RECOVERING dwell)` -> `Step 10 (Cycle 15 HEALTHY readmission)`. Mention holdover isolation (`DEFECT-B1`: `2/2` genuine readmissions & `2/2` false-intermittent blocks). Switch to **`Evidence & Audit`** to show the 6-stage decision timeline, separated equipment diagnosis, and guarded JSON/CSV exports. |
| **2:25 – 3:00** | **`Model Validation`** | Point to `0/0/0` split overlap (`1500/357/348` parent cycles), scale parity (`1.11e-16`), separated synthetic evaluation (`F1 = 0.9092`, `RA-EGCR MAE = 0.0246` vs Ridge `0.0820`), unlabelled UCI alert rate (`0.00103` on held-out `test`), CPU speed (`0.973 s` for `828` cycles / `9.63 MB`), and proactively state all 5 undercovered conformal channels (`PS2, EPS1, FS2, TS2, VS1`), synthetic fault scope, coordinated 7-peer swap limitation, and non-certified prototype boundary. |
