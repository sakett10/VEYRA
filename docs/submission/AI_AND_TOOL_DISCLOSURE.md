# VEYRA Competition AI, Tooling & Timeline Disclosure

**Competition:** SpectoV National Hackathon 2026 — AI Track  
**Target Challenge Alignment:** **`SNH-AI-04: SenseFusion`** (*AI for Missing-Sensor Intelligence*)  
*(Explicit boundary: VEYRA does not claim or implement intervention-based causal discovery for `SNH-AI-01: CausalTwin`.)*

---

## 1. AI, ML & Software Components Used

- **Machine Learning Architecture (`scikit-learn >= 1.6`, purely CPU / local, zero paid/cloud LLM APIs during inference):**
  - `ConsistencyAwareDetector`: `HistGradientBoostingClassifier` over `182` cross-sensor consistency, physical cycle summary, and missingness features + physical variance plausibility guard (`_apply_std_plausibility_guard`), with `val`-tuned F1 decision thresholds `tau_c`.
  - `OperatingRegimeEstimator`: Unsupervised/regime clustering predicting hydraulic operating regimes (`cooler` 3% / 20% / 100%) strictly without `profile.txt` leakage.
  - `MultiPathwayReconstructor`: Primary and strict cross-modal `HistGradientBoostingRegressor` models with training-time neighbor masking (`mask_prob = 0.15`).
  - `RegimeAwareConformalEstimator`: Split-conformal prediction interval calibrator (`alpha = 0.10`, calibrated strictly on deduplicated held-out `val` residuals).
  - `EvidenceGate`, `DynamicReliabilityEstimator`, `ReliabilityConditionDiagnoser` (`RandomForestClassifier` / tree models), `JointEquipmentSensorReasoner`, and `SequentialRecoveryMonitor`.
- **Execution Runtime & Stack:** Python `3.13.14` (`.venv\Scripts\python.exe`; prior runs also verified on `3.14.7`), `numpy`, `pandas`, `scipy`, `scikit-learn`, `joblib`, `streamlit`, `plotly`, `ruff`, `pytest`, headless Chrome CDP verification via `node`. Zero internet connectivity or external API keys required for dashboard execution or live demos.

## 2. AI Coding Assistant Disclosure & Honest Timeline Separation

Per competition transparency guidelines:
- **Pre-Deadline Foundation & Core Benchmark Development (`T001`–`P35` / `d8f71ad`):** Dataset acquisition (`UCI ID 447`), leakage-safe split strategy (`D013`), `RA-EGCR` modular pipeline (`src/veyra/`), universal 17-module ingestion layer (`src/veyra/product/ingestion/`), scientific validation (`P34.2` separated metrics), algorithmic provenance/quantile vectorizations (`P35`), and baseline commits (`e54e7a4` through `d8f71ad`) were developed prior to this final remediation pass with AI engineering assistance (Antigravity / Gemini models) under strict human governance and automated verification (`138–141` pytest tests, `run_p34_2a_metric_audit.py`, `run_p34_2c_terminology_audit.py`).
- **Final Competition Readiness, UX Transformation & Remediation Phase (Current Uncommitted Additions atop `d8f71ad`):**
  1. Preserved the entire frozen `RA-EGCR` scientific core, thresholds, conformal calibration, raw UCI hashes, and historical `reports/p34/` / `reports/p34_2/` artifacts untouched.
  2. Redesigned the UI/UX (`dashboard/theme.py`, `dashboard/charts.py`, `dashboard/app.py`, and **7 workspaces** — `Overview`, `Analyze`, `Results & Explanation`, `Sensor Intelligence`, `Recovery Studio`, `Evidence Audit`, `Model Validation`) into a graphite-navy workstation (`#0B101B` / `#121926`) with no external font requests, a guided primary workflow (`Overview → Analyze → Results`) and permanently visible specialist tools.
  3. Remediated product/pipeline edge defects (`DEFECT-A1` UCI `"nan"` routing, `DEFECT-A2` `154`-feature missingness parity & `pandas 3.1.2` datetime compatibility, `DEFECT-E1` `gated_fused_means` `REJECT` withholding & `SUPPORTED` blocking, `DEFECT-B1` causal sequential recovery holdover isolation in `run_sequence`, `DEFECT-C1` singleton-modality disclosures & multi-peer adversarial tests, and `DEFECT-B2` multi-cycle Overview flagged-cycle auto-focus & `ea_cycle_idx` clamp), verified across `175/175` `pytest` tests and `10/10` live Chrome CDP checks across `6` viewports (`1920x1080`, `1440x900`, `1366x768`, `1024x768`, `768x1024`, `390x844`) via `run_ui_transformation_browser_qa.mjs`.
  4. **Final submission sprint (2026-12-05, executed with the Freebuff/Codebuff coding agent):** rebuilt the Overview first screen to state product identity, the industrial problem, the monitored dataset, the failure-handling path and the imputation contrast before any metric; added a `Detect → Reconstruct → Gate → Abstain` explainer with an above-the-fold action path; promoted the four specialist workspaces out of a collapsed expander into a visible grouped sidebar; and disabled Streamlit usage telemetry so the demonstration performs no network egress. No scientific artifact, threshold, calibration value, dataset or `EvidenceGate` policy was altered in this sprint.
- Every metric, benchmark number, runtime figure, screenshot, and test count reported in this submission reflects **actual observed tool and script output** — zero fabricated results or test modifications.
