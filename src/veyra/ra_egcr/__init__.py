"""RA-EGCR: Regime-Aware Evidence-Gated Conformal Reconstruction."""

from veyra.ra_egcr.conformal import RegimeAwareConformalEstimator
from veyra.ra_egcr.evaluation import (
    audit_benchmark_cell_populations,
    evaluate_separated_detection_and_reconstruction,
    paired_cluster_bootstrap_ci,
    verify_reconstructor_target_exclusion,
)
from veyra.ra_egcr.gating import EvidenceGate, GateDecision
from veyra.ra_egcr.pipeline import RAEGCRPipeline, RAEGCRResult
from veyra.ra_egcr.reconstruction import MultiPathwayReconstructor, cross_modal_feature_cols
from veyra.ra_egcr.recovery import SequentialRecoveryMonitor
from veyra.ra_egcr.regime import (
    MODALITY_SENSORS,
    SENSOR_MODALITY,
    OperatingRegimeEstimator,
)
from veyra.ra_egcr.reliability import DynamicReliabilityEstimator

__all__ = [
    "DynamicReliabilityEstimator",
    "EvidenceGate",
    "GateDecision",
    "MODALITY_SENSORS",
    "MultiPathwayReconstructor",
    "OperatingRegimeEstimator",
    "RAEGCRPipeline",
    "RAEGCRResult",
    "RegimeAwareConformalEstimator",
    "SENSOR_MODALITY",
    "SequentialRecoveryMonitor",
    "audit_benchmark_cell_populations",
    "cross_modal_feature_cols",
    "evaluate_separated_detection_and_reconstruction",
    "paired_cluster_bootstrap_ci",
    "verify_reconstructor_target_exclusion",
]
