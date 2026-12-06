"""Dashboard Industrial Workstation view modules."""

from __future__ import annotations

from dashboard.views.analyze import render_analyze
from dashboard.views.educational import render_how_veyra_works
from dashboard.views.evidence_audit import render_evidence_audit
from dashboard.views.model_validation import render_model_validation
from dashboard.views.overview import render_overview
from dashboard.views.recovery_studio import render_recovery_studio
from dashboard.views.results_explanation import render_results_explanation
from dashboard.views.sensor_intelligence import render_sensor_intelligence

__all__ = [
    "render_analyze",
    "render_evidence_audit",
    "render_how_veyra_works",
    "render_model_validation",
    "render_overview",
    "render_recovery_studio",
    "render_results_explanation",
    "render_sensor_intelligence",
]
