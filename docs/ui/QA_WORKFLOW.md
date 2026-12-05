# VEYRA Automated UI Transformation & QA Workflow

**Iterative Sequence:**

`RESEARCH` -> `AUDIT` -> `IMPLEMENT` -> `TEST` -> `CAPTURE` -> `INSPECT` -> `IDENTIFY DEFECTS` -> `FIX` -> `RETEST` -> `FINAL REVIEW`

---

## Mandatory Batch Gate Protocol

For every UI implementation batch:
1. Record files changed and intended UX/functional outcome in `docs/ui/UI_TASK_QUEUE.md`.
2. Implement targeted changes cleanly without altering the frozen scientific core (`src/veyra/ra_egcr/*`, thresholds, calibration).
3. Run targeted `pytest` (`AppTest` + unit/negative tests) and `ruff check`.
4. Run live Streamlit + headless Chrome CDP automation (`scripts/run_ui_transformation_browser_qa.mjs`) to capture **fresh screenshots** across all 5 workspaces and all 5 viewports (`1600×1000`, `1366×768`, `1024×768`, `768×1024`, `390×844`).
5. Inspect fresh screenshots directly with visual image inspection (`read_file`) checking spacing, contrast, overflow, truncated tables/labels, legend clarity, semantic icon+label pills, and responsive stacking.
6. Log every defect found, fix root cause, re-run affected tests + capture fresh screenshot, and advance status `IMPLEMENTED` -> `TESTED` -> `VERIFIED` only upon direct observed proof.

---

## Executed QA Log (2026-12-04)

- **Batch 1 (Unit / AppTest Remediation):** Scenario 12 (`badnum.csv` non-numeric rejection) initially failed `assert inv_num.errors` because `ingest_uploaded_files` populates `invalid_sensors == ["PS1", "PS2"]` and `warnings` (`valid=False`) rather than CSV parse `errors`; updated `tests/test_phase4_ui_transformation.py` and verified `6/6` targeted tests + `ruff` pass.
- **Batch 2 (Live Browser Defect Remediation from Visual Inspection):**
  1. `Recovery Studio` `STEP E` (`st.dataframe` single-line clipping of `Justification`) -> replaced with wrapped `.veyra-audit-row` HTML grid using `html.escape()`.
  2. `Model Validation` Section `0.` (`st.dataframe` right-column truncation of `What VEYRA Claims`) -> replaced with wrapped responsive `.veyra-gt-row` HTML grid + semantic status pills (`✓ Available (D004)`, `◆ Available (D005)`, `✕ UNAVAILABLE`, `! Synthetic/Schema Only`) stacking at `max-width: 900px`.
  3. `Sensor Intelligence` & `Evidence & Audit` default `st.dataframe` height hiding `TS2`–`VS1` (`4` sensors) behind an internal scrollbar -> expanded table heights to fit all `14` rows (`height <= 560`) and sized `Gate` / `Supporting Evidence` columns (`width="medium"` / `"large"`).
  4. Sidebar horizontal scroll clipping left edge on long dataset string -> added `overflow-x: hidden !important` and `overflow-wrap: anywhere; word-break: break-word;` on `[data-testid="stSidebar"]`.
  5. Re-ran live Chrome CDP QA -> `10/10` checks across `5` viewports (`1600×1000`, `1366×768`, `1024×768`, `768×1024`, `390×844`) with `0` overflow, `0` console errors, `0` page errors, `0` failed network requests; re-inspected fresh screenshots and verified clean rendering.
- **Batch 3 (Final Competition Freeze Gate):** `146/146` `pytest -v` (`391.22 s`), `run_deterministic_3min_demo.py`, `run_p34_2c_terminology_audit.py` (`48` files, `28` historical `reports/p34/` files intact), `ruff check`, and `git diff --check` all exited `0`.
