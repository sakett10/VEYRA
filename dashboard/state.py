"""Session state, deterministic content-hash caching, invalidation, progress & artifact loaders."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import OrderedDict
from collections.abc import Callable, MutableMapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
import streamlit as st

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.intelligence import (
    ActiveEvidenceAcquisitionEngine,
    AdaptiveReconstructionSystem,
    JointEquipmentSensorReasoner,
)
from veyra.models.reconstruction import mask_faulty_channels
from veyra.product import (
    BinaryFormatSpec,
    ScanStatus,
    build_dataset_analysis_summary,
    build_insufficient_coverage_assessment,
    build_sensor_explanations,
    ingest_uploaded_files,
)
from veyra.product.eligibility import assess_coverage_eligibility
from veyra.ra_egcr import RAEGCRPipeline, SequentialRecoveryMonitor

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "experiments" / "results"
SYN_DIR = ROOT / "data" / "synthetic"
PROCESSED_DIR = ROOT / "data" / "processed"
P34_REPORTS_DIR = ROOT / "reports" / "p34"
P34_2_REPORTS_DIR = ROOT / "reports" / "p34_2"
RAW_EXTRACTED_DIR = ROOT / "data" / "raw" / "uci_hydraulic_447" / "extracted"

CACHE_CODE_VERSION = "p34_2_v1_cv2_alpha0.10_min8"
MAX_SESSION_CACHE_ENTRIES = 8

# Bounded process-level ingestion cache so progress callbacks fire on real misses while
# unchanged files + configurations reuse validated ingestion results without recomputation.
_INGESTION_LRU_CACHE: OrderedDict[str, Any] = OrderedDict()


class StaleAnalysisError(RuntimeError):
    """Raised when an export or downstream action attempts to use stale or invalid analysis."""


@st.cache_resource
def load_veyra_system() -> dict[str, Any]:
    """Load validated UCI datasets and fit RA-EGCR + P25–P29 modules on train/val only."""
    required = [
        SYN_DIR / "synthetic_benchmark_14ch.csv",
        PROCESSED_DIR / "cycle_features_14ch.csv",
        SYN_DIR / "channel_scales_train.json",
        SYN_DIR / "recovery_episodes.csv",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required VEYRA data artifacts: {missing}")

    exp_154 = ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv"
    bench_file = exp_154 if exp_154.exists() else SYN_DIR / "synthetic_benchmark_14ch.csv"

    # Keep cache signature compatible with existing disk cache if same model config
    legacy_sig = (
        "p34_v1_cv2_alpha0.10_min8",
        tuple((p.name, p.stat().st_size, int(p.stat().st_mtime)) for p in [bench_file, *required[1:]]),
    )
    sig = (
        CACHE_CODE_VERSION,
        tuple((p.name, p.stat().st_size, int(p.stat().st_mtime)) for p in [bench_file, *required[1:]]),
    )
    cache_path = ROOT / ".cache" / "veyra_dashboard_system.joblib"
    if cache_path.exists():
        try:
            cached = joblib.load(cache_path)
            if isinstance(cached, dict) and cached.get("_cache_sig") in (sig, legacy_sig):
                return cached["system"]
        except Exception:
            pass

    df = pd.read_csv(bench_file)
    clean_df = pd.read_csv(PROCESSED_DIR / "cycle_features_14ch.csv")
    scales = json.loads((SYN_DIR / "channel_scales_train.json").read_text(encoding="utf-8"))
    episodes_df = pd.read_csv(SYN_DIR / "recovery_episodes.csv")

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()

    ra_egcr = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        use_consistency_detector=True,
        cv_splits=2,
        sensor_specific_width_gate=True,
        std_plausibility_margin_sigma=1.0,
    ).fit(
        train_df,
        val_df,
        clean_df,
        calibrate_thresholds=True,
        include_healthy_val_calibration=False,
    )

    train_h = train_df[train_df["fault_type"] == "healthy"].copy()
    reasoner = JointEquipmentSensorReasoner(min_healthy_sensors=8, min_healthy_modalities=3)
    adaptive = AdaptiveReconstructionSystem().fit(train_h, ra_egcr.reconstructor_)
    acq = ActiveEvidenceAcquisitionEngine(
        ra_egcr.reconstructor_,
        ra_egcr.uncertainty_,
        ra_egcr.regime_estimator_,
        scales,
        ra_egcr.train_medians_,
    )

    system = {
        "val_df": val_df,
        "test_df": test_df,
        "clean_df_raw": clean_df,
        "clean_df": clean_df.set_index("cycle_index"),
        "scales": scales,
        "episodes_df": episodes_df,
        "ra_egcr": ra_egcr,
        "reasoner": reasoner,
        "adaptive": adaptive,
        "adaptive_calibrated": False,
        "acq": acq,
    }
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"_cache_sig": sig, "system": system}, cache_path, compress=3)
    except Exception:
        pass
    return system


def ensure_adaptive_calibrated(system: dict[str, Any]) -> None:
    if not system.get("adaptive_calibrated", False):
        va_df = system["val_df"]
        va_cons = system["ra_egcr"].consistency_extractor_.transform(va_df)
        va_det_df = system["ra_egcr"]._prepare_detector_df(va_df, va_cons)
        va_probs = system["ra_egcr"].detector_.predict_proba(va_det_df)
        va_masks = system["ra_egcr"].detector_.predict(va_det_df)
        _, va_masks = system["ra_egcr"]._apply_std_plausibility_guard(va_df, va_probs, va_masks)
        va_masked = mask_faulty_channels(va_df, va_masks)
        va_reg = system["ra_egcr"].regime_estimator_.predict_regime(va_masked)
        system["adaptive"].calibrate_selector(
            va_df,
            system["clean_df_raw"],
            va_masks,
            va_reg["regime_id"],
            system["ra_egcr"].uncertainty_,
        )
        system["adaptive_calibrated"] = True


def compute_files_signature(
    files: list[tuple[str, bytes]],
    *,
    mode: str,
    column_mapping: dict[str, str] | None,
    timestamp_col: str | None,
    expected_hz: float | None,
    missing_policy: str,
    binary_spec: BinaryFormatSpec | None,
) -> str:
    """Deterministic SHA-256 signature covering uploaded bytes and all Step 2 config inputs."""
    h = hashlib.sha256()
    bin_repr = (
        f"{binary_spec.n_channels}|{binary_spec.dtype}|{binary_spec.channel_names}"
        if binary_spec is not None
        else "None"
    )
    h.update(f"{mode}|{timestamp_col}|{expected_hz}|{missing_policy}|{bin_repr}".encode())
    if column_mapping:
        h.update(json.dumps(column_mapping, sort_keys=True).encode())
    for fname, raw_bytes in files:
        h.update(fname.encode("utf-8"))
        h.update(b"\x00")
        h.update(hashlib.sha256(raw_bytes).digest())
    return h.hexdigest()


def compute_manual_signature(kind: str, payload: dict[str, Any] | pd.DataFrame) -> str:
    """Deterministic SHA-256 content signature for manual single-reading or time-series inputs."""
    h = hashlib.sha256()
    h.update(kind.encode("utf-8"))
    if isinstance(payload, pd.DataFrame):
        h.update(payload.to_json(orient="split", double_precision=10).encode("utf-8"))
    else:
        normalized = {
            k: (None if isinstance(v, float) and pd.isna(v) else v)
            for k, v in sorted(payload.items())
        }
        h.update(json.dumps(normalized, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def ingest_files_with_progress(
    sig: str,
    files: list[tuple[str, bytes]],
    *,
    upload_id: str,
    mode: str,
    column_mapping: dict[str, str] | None,
    timestamp_col: str | None,
    expected_hz: float | None,
    missing_policy: str,
    binary_spec: BinaryFormatSpec | None,
    progress_callback: Callable[[ScanStatus, str, int, int], None] | None = None,
    cache_store: OrderedDict[str, Any] | None = None,
) -> tuple[Any, bool]:
    """Ingest uploaded files with real progress callbacks and bounded content-hash cache reuse.

    Returns ``(UniversalIngestionResult, cache_hit)``.
    """
    store = _INGESTION_LRU_CACHE if cache_store is None else cache_store
    if sig in store:
        store.move_to_end(sig)
        cached_res = store[sig]
        if progress_callback is not None:
            progress_callback(
                ScanStatus.COMPLETE
                if cached_res.valid
                else ScanStatus.FAILED,
                "Reused validated cached scan result (unchanged files & configuration)",
                1,
                1,
            )
        return cached_res, True

    result = ingest_uploaded_files(
        files,
        upload_id=upload_id,
        mode=mode,
        column_mapping=column_mapping,
        timestamp_col=timestamp_col,
        expected_hz=expected_hz,
        missing_policy=missing_policy,  # type: ignore[arg-type]
        binary_spec=binary_spec,
        progress_callback=progress_callback,
    )
    store[sig] = result
    store.move_to_end(sig)
    while len(store) > MAX_SESSION_CACHE_ENTRIES:
        store.popitem(last=False)
    return result, False


def cached_ingest_files(
    sig: str,
    files: list[tuple[str, bytes]],
    *,
    upload_id: str,
    mode: str,
    column_mapping: dict[str, str] | None,
    timestamp_col: str | None,
    expected_hz: float | None,
    missing_policy: str,
    binary_spec: BinaryFormatSpec | None,
    progress_callback: Callable[[ScanStatus, str, int, int], None] | None = None,
) -> Any:
    """Backward-compatible wrapper returning ``UniversalIngestionResult`` with progress support."""
    res, _ = ingest_files_with_progress(
        sig,
        files,
        upload_id=upload_id,
        mode=mode,
        column_mapping=column_mapping,
        timestamp_col=timestamp_col,
        expected_hz=expected_hz,
        missing_policy=missing_policy,
        binary_spec=binary_spec,
        progress_callback=progress_callback,
    )
    return res


def is_analysis_current(
    staged: dict[str, Any] | None,
    analysis: dict[str, Any] | None,
) -> bool:
    """Return True iff ``analysis`` exists, succeeded, and matches ``staged`` configuration."""
    if not analysis or not isinstance(analysis, dict):
        return False
    if analysis.get("analysis_status") in ("FAILED", "CANCELLED"):
        return False
    if staged is None:
        return bool(analysis.get("source_signature") is not None)
    staged_sig = staged.get("source_signature")
    analysis_sig = analysis.get("source_signature")
    if staged_sig is None or analysis_sig is None:
        return False
    return str(staged_sig) == str(analysis_sig)


def guard_export_freshness(
    staged: dict[str, Any] | None,
    analysis: dict[str, Any] | None,
) -> None:
    """Raise ``StaleAnalysisError`` if analysis is missing, failed, or stale vs staged config."""
    if not analysis:
        raise StaleAnalysisError("No valid analysis result is available for export.")
    if not is_analysis_current(staged, analysis):
        raise StaleAnalysisError(
            "Export blocked: staged dataset or Step 2 configuration changed after the last "
            "analysis run. Re-run 'Validate and Analyse Dataset' before exporting."
        )


def get_execution_state(
    state_store: MutableMapping[str, Any] | None = None,
    staged: dict[str, Any] | None = None,
    analysis: dict[str, Any] | None = None,
) -> str:
    """Return explicit Phase 4 execution state: Ready | Running | Completed | Rejected | Failed."""
    store: MutableMapping[str, Any] = st.session_state if state_store is None else state_store
    if store.get("veyra_analysis_error"):
        return "Failed"
    explicit = store.get("veyra_exec_state")
    if explicit == "Running":
        return "Running"
    st_obj = store.get("veyra_staged") if staged is None else staged
    an_obj = store.get("veyra_analysis") if analysis is None else analysis
    if an_obj and is_analysis_current(st_obj, an_obj):
        if an_obj.get("insufficient_coverage"):
            return "Rejected"
        return "Completed"
    return "Ready"


def invalidate_stale_analysis(
    state_store: MutableMapping[str, Any],
    current_source_signature: str | None,
    *,
    reason: str = (
        "Dataset or configuration changed after the previous analysis; "
        "previous results were cleared. Re-run analysis before viewing or exporting results."
    ),
) -> bool:
    """Clear ``veyra_analysis`` if its ``source_signature`` does not match the active config."""
    existing = state_store.get("veyra_analysis")
    if not existing:
        return False
    prev_sig = existing.get("source_signature")
    if current_source_signature is None or str(prev_sig) != str(current_source_signature):
        state_store.pop("veyra_analysis", None)
        state_store["veyra_exec_state"] = "Ready"
        state_store["veyra_analysis_invalidated_reason"] = reason
        return True
    return False


def run_analysis_into_state(
    system: dict[str, Any],
    feature_df: pd.DataFrame,
    meta: dict[str, Any],
    *,
    uploaded_sensors: list[str] | None = None,
    invalid_sensors: list[str] | None = None,
    n_non_finite_values: int = 0,
    source_signature: str | None = None,
    progress_callback: Callable[[str, str, int, int], None] | None = None,
    force_recompute: bool = False,
    state_store: MutableMapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Execute full multi-cycle VEYRA pipeline with progress reporting, caching & safe error handling.

    On exception or cancellation, preserves ``veyra_staged`` intact, clears any stale/partial
    ``veyra_analysis``, records the error in ``veyra_analysis_error``, and returns ``None``.
    """
    store: MutableMapping[str, Any] = st.session_state if state_store is None else state_store
    store.pop("veyra_analysis_error", None)
    store.pop("veyra_analysis_invalidated_reason", None)
    store["veyra_exec_state"] = "Running"

    def _emit(stage: str, detail: str, cur: int, tot: int) -> None:
        if progress_callback is not None:
            progress_callback(stage, detail, cur, tot)

    # Check bounded in-session analysis cache for unchanged source_signature
    analysis_cache: OrderedDict[str, dict[str, Any]] = store.setdefault(
        "veyra_analysis_cache", OrderedDict()
    )
    if (
        not force_recompute
        and source_signature is not None
        and source_signature in analysis_cache
    ):
        analysis_cache.move_to_end(source_signature)
        cached_payload = dict(analysis_cache[source_signature])
        cached_payload["cache_hit"] = True
        store["veyra_analysis"] = cached_payload
        store["veyra_exec_state"] = "Rejected" if cached_payload.get("insufficient_coverage") else "Completed"
        _emit("CACHED", "Reused valid cached analysis for current configuration", 5, 5)
        return cached_payload

    analysis_id = f"VEYRA-{uuid.uuid4().hex[:8].upper()}"
    analysis_ts = datetime.now(UTC).isoformat()

    try:
        _emit("ELIGIBILITY", "Checking sensor and physical-modality coverage eligibility...", 1, 5)
        if uploaded_sensors is not None:
            elig = assess_coverage_eligibility(uploaded_sensors, invalid_sensors)
            if not elig.eligible:
                _emit(
                    "ABSTAINED",
                    "Insufficient sensor/modality coverage; generating abstention assessment...",
                    2,
                    2,
                )
                exps, cov_summary = build_insufficient_coverage_assessment(
                    feature_df,
                    uploaded_sensors=uploaded_sensors,
                    invalid_sensors=invalid_sensors,
                    row_pos=0,
                    min_required_channels=8,
                    min_required_modalities=3,
                )
                payload = {
                    "analysis_id": analysis_id,
                    "analysis_timestamp": analysis_ts,
                    "analysis_status": "INSUFFICIENT_COVERAGE",
                    "source_signature": source_signature,
                    "cache_hit": False,
                    "insufficient_coverage": True,
                    "coverage_summary": cov_summary,
                    "dataset_summary": None,
                    "feature_df": feature_df,
                    "meta": meta,
                    "res": None,
                    "exps": exps,
                    "jr_df": None,
                    "uploaded_sensors": uploaded_sensors,
                    "invalid_sensors": invalid_sensors or [],
                }
                store["veyra_analysis"] = payload
                store["veyra_exec_state"] = "Rejected"
                if source_signature is not None:
                    analysis_cache[source_signature] = payload
                    analysis_cache.move_to_end(source_signature)
                    while len(analysis_cache) > MAX_SESSION_CACHE_ENTRIES:
                        analysis_cache.popitem(last=False)
                return payload

        _emit(
            "INFERENCE",
            f"Running RA-EGCR detection, reconstruction & conformal intervals ({len(feature_df)} cycle(s))...",
            2,
            5,
        )
        recovery_trace: pd.DataFrame | None = None
        if len(feature_df) > 1 and hasattr(system["ra_egcr"], "run_sequence"):
            res, recovery_trace = system["ra_egcr"].run_sequence(
                feature_df, monitor=SequentialRecoveryMonitor(required_clean_cycles=3)
            )
        else:
            res = system["ra_egcr"].run(feature_df, include_provenance=True)

        rec_states_0 = (
            {str(k): str(v) for k, v in res.recovery_states.iloc[0].to_dict().items()}
            if getattr(res, "recovery_states", None) is not None
            else None
        )

        _emit("EXPLANATIONS", "Building per-sensor evidence states and explanations...", 3, 5)
        exps = build_sensor_explanations(
            feature_df,
            res,
            row_pos=0,
            recovery_states=rec_states_0,
            uploaded_sensors=uploaded_sensors,
            invalid_sensors=invalid_sensors,
        )

        _emit("REASONING", "Running joint equipment-sensor reasoning across all cycles...", 4, 5)
        jr_df = system["reasoner"].reason(
            feature_df,
            res.detector_masks,
            res.detector_probs,
            res.reliability_scores,
            res.regime_predictions,
            res.diagnosis_predictions,
            res.diagnosis_confidence,
            res.diagnosis_abstain,
        )

        _emit("SUMMARY", "Compiling multi-cycle validity summary and provenance...", 5, 5)
        dataset_summary = build_dataset_analysis_summary(
            feature_df,
            res,
            jr_df,
            uploaded_sensors=uploaded_sensors,
            invalid_sensors=invalid_sensors,
            n_non_finite_values=n_non_finite_values,
        )
        payload = {
            "analysis_id": analysis_id,
            "analysis_timestamp": analysis_ts,
            "analysis_status": "COMPLETE",
            "source_signature": source_signature,
            "cache_hit": False,
            "insufficient_coverage": False,
            "coverage_summary": None,
            "dataset_summary": dataset_summary,
            "feature_df": feature_df,
            "meta": meta,
            "res": res,
            "exps": exps,
            "jr_df": jr_df,
            "recovery_trace": recovery_trace,
            "uploaded_sensors": uploaded_sensors
            if uploaded_sensors is not None
            else list(PHYSICAL_CHANNELS),
            "invalid_sensors": invalid_sensors or [],
        }
        store["veyra_analysis"] = payload
        store["veyra_exec_state"] = "Completed"
        if source_signature is not None:
            analysis_cache[source_signature] = payload
            analysis_cache.move_to_end(source_signature)
            while len(analysis_cache) > MAX_SESSION_CACHE_ENTRIES:
                analysis_cache.popitem(last=False)
        return payload

    except KeyboardInterrupt:
        store.pop("veyra_analysis", None)
        store["veyra_exec_state"] = "Failed"
        store["veyra_analysis_error"] = {
            "status": "CANCELLED",
            "message": "Analysis was cancelled before completion. Your staged dataset was preserved.",
            "source_signature": source_signature,
        }
        _emit("CANCELLED", "Analysis cancelled; staged dataset preserved.", 0, 5)
        return None
    except Exception as exc:
        # Preserve veyra_staged untouched so user can adjust configuration or retry safely
        store.pop("veyra_analysis", None)
        store["veyra_exec_state"] = "Failed"
        store["veyra_analysis_error"] = {
            "status": "FAILED",
            "message": f"Analysis failed: {type(exc).__name__}: {exc}",
            "source_signature": source_signature,
        }
        _emit("FAILED", f"Analysis failed: {exc}", 0, 5)
        return None


@st.cache_data(show_spinner=False)
def load_p34_validation_artifacts() -> dict[str, Any]:
    out: dict[str, Any] = {}
    json_files = {
        "summary": (
            P34_2_REPORTS_DIR / "p34_2_model_validation_summary.json",
            P34_REPORTS_DIR / "p34_model_validation_summary.json",
        ),
        "metric_audit": (P34_2_REPORTS_DIR / "metric_audit.json",),
        "coverage_16384": (
            P34_2_REPORTS_DIR / "p34_2_coverage_16384_summary.json",
            P34_REPORTS_DIR / "p34_coverage_16384_summary.json",
        ),
        "full_inf": (
            P34_2_REPORTS_DIR / "p34_2_full_dataset_inference_summary.json",
            P34_REPORTS_DIR / "p34_full_dataset_inference_summary.json",
        ),
        "runtime": (
            P34_2_REPORTS_DIR / "p34_2_runtime_memory.json",
            P34_REPORTS_DIR / "p34_runtime_memory.json",
        ),
        "dataset_audit": (
            P34_2_REPORTS_DIR / "p34_2_feature_verification.json",
            P34_REPORTS_DIR / "p34_feature_verification.json",
        ),
    }
    csv_files = {
        "per_sensor": (
            P34_2_REPORTS_DIR / "p34_2_per_sensor_metrics.csv",
            P34_REPORTS_DIR / "p34_per_sensor_metrics.csv",
        ),
        "fault_family": (
            P34_2_REPORTS_DIR / "p34_2_fault_family_metrics.csv",
            P34_REPORTS_DIR / "p34_fault_family_metrics.csv",
        ),
        "baseline_comp": (
            P34_2_REPORTS_DIR / "p34_2_baseline_comparison.csv",
            P34_REPORTS_DIR / "p34_baseline_comparison.csv",
        ),
        "uncertainty_cov": (
            P34_2_REPORTS_DIR / "p34_2_uncertainty_coverage.csv",
            P34_REPORTS_DIR / "p34_uncertainty_coverage.csv",
        ),
    }
    for k, candidates in json_files.items():
        for p in candidates:
            if p.exists():
                out[k] = json.loads(p.read_text(encoding="utf-8"))
                break
    for k, candidates in csv_files.items():
        for p in candidates:
            if p.exists():
                out[k] = pd.read_csv(p)
                break
    return out
