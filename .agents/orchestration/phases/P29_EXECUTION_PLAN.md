# P29 Execution Plan: Product Refinement, Real-Data Intelligence & Competition Readiness

**Date:** 2026-12-01  
**Baseline `HEAD`:** `a723b28` (`72/72` pytest passing, `5/5` preserved hashes verified)  
**Target:** SpectoV National Hackathon SNH'26 SenseFusion Track (Deadline: Dec 6, 2026)

| Phase | Scope | Key Deliverables |
| :---: | :--- | :--- |
| **0** | Repository Audit & Protection | `P29_EXECUTION_PLAN.md`, updated `PROJECT_STATE.md` |
| **1** | Scientific Defect Remediation | Conditional freeze/clipping/saturation detection (`train`/`val`-only), conformal undercoverage & joint-reasoning refinement |
| **2** | External Dataset Investigation | Licence/size/domain audit of Paderborn, NASA IMS, CWRU; separate adapter & cross-domain evaluation if feasible |
| **3** | Real-Data Input & Analysis | CSV upload validator + column mapper, manual single/time-series input, full analysis metadata |
| **4** | Result Explanation & Evidence Engine | Evidence-grounded per-sensor explanations, 7 explicit states, JSON/CSV export |
| **5–6** | Industrial UI Redesign & Plotly Charts | `#F4F5F7`/`#FFFFFF`/`#2563EB`/`#202733` theme, 9 logical areas, 12 interactive Plotly charts |
| **7** | Benchmark & Performance Audit | Fair multi-expert benchmark (MAE, RMSE, P/R/F1, FAR, coverage, width, selective risk, latency, memory) |
| **8–9** | Guided Demo & SenseFusion Audit | 10-step restartable demo + 11-criterion SenseFusion compliance matrix & rubric mapping |
| **10–11** | Final QA & Submission Freeze | Full test/ruff/browser/upload/demo QA + 6 `P29_*.md` reports + `README.md`/`PROJECT_STATE.md`/`TASK_QUEUE.md`/`DECISIONS.md` |
