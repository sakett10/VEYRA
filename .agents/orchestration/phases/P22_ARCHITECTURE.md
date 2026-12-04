# P22.5: VEYRA Architecture Specification

**Phase:** `P22.5`  
**Date:** 2026-12-01  
**Status:** Implemented & Tested (`src/veyra/ra_egcr/`)

---

## 1. Architectural Review & Separation of Concerns

VEYRA `P01`–`P21` placed consistency extraction, detection, reconstruction, conformal uncertainty, reliability fusion, recovery, and diagnosis across `models/`, `experimental/`, `reliability/`, and `unified_pipeline.py`. To preserve 100% reproducibility of `P01`–`P21` (`51/51` existing tests and `5/5` preserved hashes) while eliminating tight coupling in the new research design, `RA-EGCR` is structured into clean, single-responsibility modules under `src/veyra/ra_egcr/`:

| Component | Module | Responsibility |
| :--- | :--- | :--- |
| Data Ingestion & Provenance | `src/veyra/data/` | 14-channel schema (`CE/CP/SE` excluded), regime-group splits (`D013`) |
| Signal Integrity & Consistency | `src/veyra/experimental/` | Missingness features (`154f`), OOF cross-sensor consistency (`182f`), `ConsistencyAwareDetector` |
| Operating-Regime Estimation | `src/veyra/ra_egcr/regime.py` | Masking-tolerant `OperatingRegimeEstimator` + physical modality map |
| Cross-Modal Reconstruction | `src/veyra/ra_egcr/reconstruction.py` | `MultiPathwayReconstructor` (Primary + strict `CrossModalOnly` pathway) |
| Regime-Aware Calibration | `src/veyra/ra_egcr/conformal.py` | `RegimeAwareConformalEstimator` (OOF scale + `(regime, sensor)` quantiles + sparse fallback) |
| Evidence-Gated Decision | `src/veyra/ra_egcr/gating.py` | `EvidenceGate` (`ACCEPT` / `DEGRADED` / `REJECT`) |
| Dynamic Reliability | `src/veyra/ra_egcr/reliability.py` | `DynamicReliabilityEstimator` (non-double-counted reliability) |
| Sequential Recovery | `src/veyra/ra_egcr/recovery.py` | `SequentialRecoveryMonitor` (EWMA + escalation + conformal validation) |
| Unified RA-EGCR Orchestrator | `src/veyra/ra_egcr/pipeline.py` | `RAEGCRPipeline` (`fit`, `run`, `run_sequence`, full provenance) |
| Equipment Diagnosis | `src/veyra/models/reliability_diagnosis.py` | `ReliabilityConditionDiagnoser` (OOF-trained, reliability-gated) |
| Dashboard & Reporting | `dashboard/app.py` | Interactive 5-tab Streamlit dashboard with explicit provenance & gating |

## 2. Compatibility Guarantee
All `P01`–`P21` classes (`VeyraPipeline`, `UnifiedVeyraPipeline`, `HeteroscedasticConformalEstimator`, `ConformalUncertaintyEstimator`, `SensorRecoveryMonitor`) remain intact and unmodified, ensuring full backward reproducibility.
