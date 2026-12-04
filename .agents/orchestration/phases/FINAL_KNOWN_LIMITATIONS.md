# FINAL KNOWN LIMITATIONS (P29 Submission Freeze)

1. **Live Browser Verification (`NOT VERIFIED`):** Chrome DevTools MCP could not connect (`DevToolsActivePort` unavailable on this headless host). UI rendering across all 9 pages was verified via Streamlit `AppTest` (`tests/test_t021_dashboard_smoke.py`), not a live Chrome browser.
2. **Synthetic Sensor Faults:** All sensor failures (UCI and external Paderborn-schema) are software-injected; naturally occurring, independently labelled sensor faults are not present in UCI Hydraulic (`ID 447`).
3. **External Dataset Scope:** No real Paderborn `.mat` files were downloaded; `evaluate_external_multisignal_domain()` validates schema compatibility and standalone HGBR + split-conformal behavior on synthetic 6-channel windows.
4. **Per-Sensor Conformal Undercoverage:** While overall mean sensor coverage is `0.9291` (`Group 9 = 0.9134`), `EPS1` (`0.8043`), `FS2` (`0.8730`), `PS2` (`0.8684`), and `VS1` (`0.8667`) remain below `0.90` on `test_df`.
5. **Equipment/Sensor Confounding (`n = 11`):** On `ts2_drift_no_equip_temp_deg`, `+2.5*sigma` `TS2` drift yields `0.0769` neighboring FAR and `0.8182` equipment accuracy (`0.0000` exact joint-state match).
6. **Latency & Memory Measurement Scope:** `1.419 ms/cycle` and `7.61 MB` reflect batched (`n = 828`) `pipe.run(test_df, include_provenance=False)` inference only, excluding `fit()` (`106.69s`), `provenance_records`, `build_sensor_explanations()`, and base model memory.
7. **CSV Multi-Row UX:** Multi-row raw CSVs collapse to 1 cycle summary; multi-row pre-summarized 98-feature CSVs display `row_pos=0` in the dashboard.
8. **Type Checking:** `mypy` is not installed in the Python environment.
