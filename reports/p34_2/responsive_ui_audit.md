# VEYRA P34.2-E Responsive Dashboard Layout Audit

**Date:** 2026-12-04  
**Scope:** P34.2-E remediation of P34.1 independent release audit layout, truncation, header-overlap, and chart-legend defects  
**Verification Script:** `scripts/run_p34_2e_responsive_audit.mjs`  
**Raw Metrics:** `reports/p34_2/responsive_ui_metrics.json`  
**Screenshots:** `reports/p34_2/screenshots/responsive/`

---

## 1. Root Causes Identified from P34.1 Audit

1. **Rigid 4- and 5-column `st.columns` KPI rows caused severe truncation at `1024x768`, `768x1024`, and `390x844`:**
   - Streamlit's `st.columns(5)` keeps 5 horizontal columns down to ~640 px. At `768x1024` with an expanded ~280 px sidebar, the main column narrows to ~468 px, squeezing each KPI metric card under ~80 px. Combined with Streamlit's default `white-space: nowrap; text-overflow: ellipsis` on `st.metric`, KPI labels and values collapsed to `M…`, `Ac…`, `S…`.
2. **Hero / top-heading clearance at desktop and tablet viewports:**
   - `.block-container` top padding (`2.0rem`) collided visually with Streamlit's fixed `60 px` top header bar (`header[data-testid="stHeader"]`).
3. **Narrow button columns causing mid-word wrapping / clipping:**
   - Workspace side-by-side UCI sample buttons, 4-across export buttons on Analysis Results, and `st.columns([1, 1, 4])` on Demonstration Lab (`Next Step` / `Restart Demo`) became too narrow at `768x1024` (with sidebar open), splitting words across lines (`Rest / art / Dem / o` caught during visual inspection of the first P34.2-E capture).
4. **Plotly chart legend overlapping chart title & unflagged baseline plotting:**
   - `_style_fig` placed the horizontal legend at `y=1.08` above the plot area, overlapping the chart title on narrow viewports.
   - Demonstration Lab Mode 1 plotted `reconstructed_mean` and conformal intervals even on unflagged baseline steps (`detector_masks[target_ch] == 0`), visually fabricating reconstruction on healthy steps.

---

## 2. Remediations Implemented

| File | Remediation |
| :--- | :--- |
| `dashboard/theme.py` | Increased `.block-container` `padding-block-start` to `3.6rem`; added responsive `.veyra-stepper` CSS Grid (`repeat(auto-fit, minmax(min(100%, 155px), 1fr))`); added `render_kpi_grid(...)` backed by `.veyra-kpi-wrap` (`container-type: inline-size`), `.veyra-kpi-grid` (`repeat(auto-fit, minmax(min(100%, var(--kpi-min, 185px)), 1fr))`), and fluid `clamp(1.12rem, 0.96rem + 0.9cqi, 1.42rem)` values; configured buttons with `min-block-size: 44px`, `block-size: auto`, `white-space: normal`, and `word-break: normal` so labels wrap only at word boundaries without clipping. |
| `dashboard/views/analysis_results.py` | Replaced all 5-column `st.metric` rows with `render_kpi_grid(...)`; rearranged the 4 export buttons into two `st.columns(2)` full-width rows. |
| `dashboard/views/dataset_inspection.py` | Replaced 4-column `st.metric` summary row with `render_kpi_grid(...)`. |
| `dashboard/views/model_validation.py` | Replaced all 4- and 5-column `st.metric` benchmark rows with `render_kpi_grid(...)`. |
| `dashboard/views/demonstration_lab.py` | Replaced 4-column `st.metric` row with `render_kpi_grid(...)`; changed `st.columns([1, 1, 4])` to `st.columns(2)` with `use_container_width=True` after first-pass visual inspection caught mid-word button wrap at `768x1024`; masked `reconstructed_mean`/`lower`/`upper` to `NaN` on healthy unflagged steps (`detector_masks[target_ch] == 0`). |
| `dashboard/views/workspace.py` | Stacked the two UCI sample buttons full-width (`use_container_width=True`) and reduced the manual single-reading input grid from 4 columns to 2 columns. |
| `dashboard/charts.py` | Moved horizontal Plotly legend below the x-axis (`y=-0.22`, `margin.b=88`) so legends never overlap titles at any viewport width. |

---

## 3. Live Headless Browser Verification Results (All 5 Viewports)

Executed against live Streamlit (`http://127.0.0.1:8501`) via headless Chrome `158.0.8127.89` CDP with a fresh profile (`reports/p34_2/responsive_ui_metrics.json`):

- **Overall Status:** `PASS` (`13 / 13` checks passing, `0` failing checks)
- **Console Errors:** `0`
- **Uncaught Exceptions:** `0`

| Page | Viewport | Main Width | Header Bottom / First Content Top | Horizontal Overflow | KPI Issues | Button Issues | Plotly Issues | Screenshot (Visually Inspected) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| Analysis results | `1600x1000` | `1599 px` | `60 px / 74 px` (clear) | `false` | `0` (10 cards) | `0` (4 btns) | `0` | `responsive/analysis_1600x1000.png` |
| Analysis results | `1366x768` | `1365 px` | `60 px / 74 px` (clear) | `false` | `0` (10 cards) | `0` (4 btns) | `0` | `responsive/analysis_1366x768.png` |
| Analysis results | `1024x768` | `1023 px` | `60 px / 74 px` (clear) | `false` | `0` (10 cards) | `0` (4 btns) | `0` | `responsive/analysis_1024x768.png` |
| Analysis results | `768x1024` | `767 px` | `60 px / 70 px` (clear) | `false` | `0` (10 cards) | `0` (4 btns) | `0` | `responsive/analysis_768x1024.png` |
| Analysis results | `390x844` | `390 px` | `60 px / 70 px` (clear) | `false` | `0` (10 cards) | `0` (4 btns) | `0` | `responsive/analysis_390x844.png` |
| Workspace | `1366x768` | `1066 px` | `60 px / 74 px` (clear) | `false` | `0` | `0` (5 btns) | `0` | `responsive/workspace_1366x768.png` |
| Workspace | `768x1024` | `468 px` | `60 px / 70 px` (clear) | `false` | `0` | `0` (5 btns) | `0` | `responsive/workspace_768x1024.png` |
| Workspace | `390x844` | `390 px` | `60 px / 70 px` (clear) | `false` | `0` | `0` (5 btns) | `0` | `responsive/workspace_390x844.png` |
| Model validation | `1366x768` | `1365 px` | `60 px / 74 px` (clear) | `false` | `0` (16 cards) | `0` | `0` | `responsive/validation_1366x768.png` |
| Model validation | `768x1024` | `767 px` | `60 px / 70 px` (clear) | `false` | `0` (23 cards) | `0` | `0` | `responsive/validation_768x1024.png` |
| Model validation | `390x844` | `390 px` | `60 px / 70 px` (clear) | `false` | `0` (23 cards) | `0` | `0` | `responsive/validation_390x844.png` |
| Demonstration lab | `1366x768` | `1066 px` | `60 px / 74 px` (clear) | `false` | `0` | `0` (2 btns) | `0` | `responsive/demo_1366x768.png` |
| Demonstration lab | `768x1024` | `468 px` | `60 px / 70 px` (clear) | `false` | `0` | `0` (2 btns) | `0` | `responsive/demo_768x1024.png` |

---

## 4. Regression Tests & Known Limitations

- **Lint:** `C:\Python314\python.exe -m ruff check --ignore E501 dashboard` -> `All checks passed!`
- **Pytest:** `C:\Python314\python.exe -m pytest -v tests/test_t021_dashboard_smoke.py tests/test_p34_2_app_state_and_progress.py` -> `4 passed in 11.40s`
- **Known limitation:** Wide multi-column data tables (`st.dataframe`) intentionally scroll horizontally within their own table viewport on narrow screens (`768x1024` and `390x844`), which is standard Streamlit table behavior and does not introduce page-level horizontal overflow.

