# P29: Interface & Guided Demonstration Report (3-Section Industrial Redesign)

**Phase:** `P29` (UI Redesign)  
**Date:** 2026-12-01  
**Implementation:** `dashboard/app.py`, `dashboard/charts.py`, `tests/test_t021_dashboard_smoke.py`

---

## 1. 3-Section Industrial Architecture (`dashboard/app.py`, `dashboard/charts.py`)
- **Theme:** `#F4F5F7` background, `#FFFFFF` cards, `#2563EB` electric blue primary accent, `#202733` main text, `#667085` secondary text, `#E2E6ED` borders, minimal sidebar.
- **3 Primary Sections:**
  1. **`Workspace` (Dataset-First Landing Page):** Immediately presents **Option A: Upload CSV** (drag-and-drop, accepted schema, automatic + manual column mapping, timestamp/Hz config, validation errors/warnings) and **Option B: Use Sample Dataset (UCI Hydraulic Systems)** (plus expandable Manual Single/Time-Series Input), dataset preview, and one prominent **`Analyse Dataset`** button. Never implies a dataset was uploaded when it was not.
  2. **`Analysis` (7-Step Presentation Order):** (1) Overall System Health, (2) Sensor Health and Reliability, (3) Detected Faults, (4) Equipment Condition, (5) Reconstructed Measurements, (6) Uncertainty, (7) Evidence and Explanations + JSON/CSV export, with expandable Cross-Modal Scatter, Confusion Matrix, and PR Curve.
  3. **`Demonstration` (5 Grouped Tabs):** `Guided Demonstration` (10-step restartable), `Fault Simulation & Experts`, `Sensor Recovery Lifecycle`, `Benchmark Laboratory`, and `Evidence & Decision Audit`.

## 2. Verification
- **AppTest (`tests/test_t021_dashboard_smoke.py`):** **`1 passed in 99.39s`** (opens on `Workspace`, loads UCI sample, clicks `Analyse Dataset`, persists `veyra_analysis` across `Analysis` and `Demonstration`, verifies `Next Step` & `Restart Demo`).
- **CSV & Ingestion Tests (`tests/test_final_csv_e2e.py`, `tests/test_p29_product.py`):** Verified real UCI cycle `384` CSV upload, auto/manual mapping, invalid CSV errors, `< 8` sensor `INSUFFICIENT_EVIDENCE` `REJECT`, and JSON/CSV export.
