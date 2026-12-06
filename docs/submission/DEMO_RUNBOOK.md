# VEYRA — 4–6 Minute Demonstration Runbook

**Audience:** SNH'26 judges (AI Track, `SNH-AI-04: SenseFusion`).
**Goal:** in under six minutes, show a working industrial decision system whose most important output is a *refusal*.
**Pre-condition:** the app is running from the current source (see §0). Every number below was produced by the live pipeline; if a number differs, say the number on screen, not this document.

---

## 0. Before the room fills (5 minutes prior)

```powershell
# from the repository root
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Open <http://127.0.0.1:8501>. Confirm, in this order:

- [ ] Sidebar shows **Navigation** (Overview / Analyze / Results & Explanation) and **Specialist workspaces** (4 tools). If the app was already open, restart it — Streamlit caches imported view modules, so an old tab can show pre-edit UI.
- [ ] Overview hero reads **VEYRA** with the state pill `STATE: READY`.
- [ ] No error banner. Sidebar footer shows `STATE: READY` and `Status: Ready for dataset load`.

If anything is off, restart the server rather than debugging live.

**Timing budget:** 0:00–0:40 framing · 0:40–1:40 healthy monitoring · 1:40–3:10 reconstruction · 3:10–4:20 outage/refusal · 4:20–5:20 audit & close.

---

## 1. Framing — what this is (0:00–0:40)

**On screen:** Overview.

Say:

> "Industrial condition monitoring has a quiet failure mode. When a sensor drops out, most pipelines fill the gap with a plausible number — a median, a forward fill, an interpolation. The plant then operates on data that looks like a measurement but isn't one. VEYRA's job is to decide whether a replacement value has earned the right to exist."

Point at the four-step strip (**Detect → Reconstruct → Gate → Abstain**) and the measured line beneath it:

> "On our held-out benchmark, VEYRA's normalized reconstruction error is 0.0246 against 0.6238 for median imputation on the same cells. But the number we're most proud of is the one where we return nothing at all."

Do **not** claim live plant deployment. This is an offline research prototype evaluated on UCI dataset 447.

---

## 2. Healthy monitoring (0:40–1:40)

**Action:** sidebar → **Analyze** → step 1, load the verified UCI benchmark sample → run the analysis.

**On screen:** coverage confirmation, then the run completing (`STATE: COMPLETED`).

Say:

> "Fourteen physical channels across five modalities — pressure, power, flow, temperature, vibration. Before VEYRA reconstructs anything it checks coverage: at least eight healthy sensors spanning at least three modalities. If that floor isn't met, it abstains before any model runs."

Then sidebar → **Overview**. The KPI strip now reports the analysed state: sensor availability, reliability, active anomalies, quarantined sensors, reconstruction activity, gate decisions.

**Talking point:** reliability here is an internal heuristic weight in `[0,1]`, not a probability — say so if a judge asks.

---

## 3. A single sensor fails — and is repaired honestly (1:40–3:10)

**Action:** sidebar → **Recovery Studio** → preset **"Deterministic 3-Min Demo (PS1 Missing → Permitted)"**.

**On screen (verified values, held-out cycle 384):**

| Field | Value |
|---|---|
| Detector score vs `τ_c` | `0.9999` vs `0.20` → flagged |
| Donors used | `13` (same-modality + cross-modal) |
| Reconstructed value | `172.902` |
| Withheld ground truth | `172.836` (revealed only after the estimate) |
| Absolute error | `0.066` |
| 90% conformal interval | `[170.795, 175.009]` — covers truth |
| EvidenceGate | **`DEGRADED`** — accepted with reduced trust |
| Provenance | `INFERRED`, never `OBSERVED` |

Say:

> "The ground truth is shown for evaluation, not given to the model. The estimate came from peer sensors in other modalities. The interval is a 90% split-conformal interval calibrated on validation data only. And note the gate decision: **DEGRADED**, not ACCEPT. The evidence permits the value but does not fully support it, and the UI says so."

**Judge-proof detail:** the failed channel is never used as its own donor — target exclusion is asserted in code and tested.

---

## 4. Severe outage — the differentiator (3:10–4:20)

**Action:** same page → preset **"Severe Multi-Sensor Outage (Trigger EvidenceGate REJECT)"** (PS1 plus seven peers unavailable).

**On screen (verified):**

| Field | Value |
|---|---|
| Flagged channels | `9` |
| Healthy donors remaining | `5` |
| EvidenceGate | **`REJECT`** |
| Reconstructed value | **none** |
| Interval | **none** |
| Abstention reason | *"Only 5/13 healthy neighbors (<8 required)"* |
| Reliability | `0.0` |

Say:

> "Eight sensors are gone. The reconstructor would happily produce a number — a median fallback sits right there in the pipeline. VEYRA refuses to publish it. No value, no interval, and a stated reason naming the exact donor shortfall. An imputer cannot do this, because an imputer has no representation of 'I don't know'."

**If asked "isn't refusing bad for uptime?"** — that is the right question: a wrong pressure estimate entering a control loop is worse than a declared gap, because the gap is visible to the operator and to the alarm system.

---

## 5. Audit and close (4:20–5:20)

**Action:** sidebar → **Results & Explanation**, then **Evidence Audit**.

Show: per-sensor evidence states, the six-stage decision timeline, provenance ledger, and freshness-guarded exports (exports are blocked if inputs changed since the analysis).

Close:

> "Every conclusion traces to raw input, coverage, detection, reliability, gate decision and provenance. The scientific limits are disclosed in the app, not buried: only one of fourteen channels is statistically undercovered on conformal coverage, and all sensor-fault labels are synthetic because this dataset has no native sensor-fault annotations."

---

## 6. Question bank (prepared answers)

| Likely question | Answer |
|---|---|
| Is this real plant data? | No. UCI Hydraulic Systems (ID 447), 2,205 cycles, offline research prototype. No deployment claim. |
| Are the faults real? | The dataset has no native sensor-fault labels. All labelled sensor-fault metrics use controlled synthetic injections, disclosed in-app. |
| How do you know reconstruction is good? | Detected-TP population `n = 576`: normalized MAE `0.0246` vs ridge `0.0820` and median `0.6238`; the ridge gap has a parent-cluster bootstrap CI of `[-0.0718, -0.0434]`. |
| Is your 90% interval actually 90%? | Macro `0.9158`, micro `0.9187` (`565/615`). One channel, VS1, is statistically undercovered (`0.6667`, `n = 36`, Wilson CI `[0.503, 0.798]`); four others fall below nominal on point estimate but their intervals contain `0.90`. We do not claim universal 90%. |
| What breaks it? | A coordinated unflagged majority of corrupted peers — per-channel consistency checks assume a non-colluding majority. Disclosed in-app. |
| Can it scale? | Runtime is ~1 s for 2,205 cycles on CPU and the pipeline is per-cycle vectorised; the honest limit is model maintenance, not throughput. |

---

## 7. Failure recovery during a live demo

| Symptom | Action |
|---|---|
| **Streamlit will not start** | Run from the repository root. If `ModuleNotFoundError: dashboard`, you launched from the wrong directory. If `command not found`, use `.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py` explicitly. |
| **Port already in use** | Another instance is still running. Either stop it, or start on a free port: `.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.port 8502` and open `http://127.0.0.1:8502`. |
| **Stale process serves old UI** | Streamlit caches imported view modules. Long-running sessions keep the pre-edit code. Kill the process and restart; do not try to debug the live session. |
| **Blank page after code edits** | Same cause: restart the Streamlit process. |
| **`FileNotFoundError: Missing required VEYRA data artifacts`** | The dataset is not in the repo by design. Restore the four artefacts listed in `README.md` §8 (dataset prerequisite) or rebuild them from `data/raw/`. The message names exactly which files are missing. |
| **Dataset fails to load / `STATE: FAILED`** | Click through to **Analyze** for the error text, then reload a sample dataset. A raw-file checksum mismatch means the UCI archive was not extracted intact. |
| **Browser shows a cached page** | Hard refresh (`Ctrl+F5`). The app is a single-page Streamlit session; a stale tab can reconnect to a dead server. |
| **Recovery Studio shows the wrong scenario** | The preset radio has three options: `Interactive Fault & Reconstruction Scenario`, `Deterministic 3-Min Demo (PS1 Missing → Permitted)`, `Severe Multi-Sensor Outage (Trigger EvidenceGate REJECT)`. Re-select the intended preset; the page re-renders from step A. |
| **Recovery Studio shows no values at all** | The preset did not apply because the session predates a data change — restart the server and re-select the preset. |
| **Numbers differ from this sheet** | Quote the screen. This document is a guide, not a script fixture. |

### 7.1 Last-resort fallback (60 seconds before you present)

If the UI cannot be recovered: run the deterministic script and show its terminal output, which exercises the same pipeline and prints the same verified values.

```powershell
.\.venv\Scripts\python.exe scripts/run_final_audit_demo_matrix.py
```
