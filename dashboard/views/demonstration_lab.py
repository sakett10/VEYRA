"""Demonstration Lab backward-compatible module exporting Recovery Studio logic."""

from __future__ import annotations

from dashboard.views.recovery_studio import (
    DEMO_FAULT_FAMILIES,
    WALKTHROUGH_PREFIX_LEN,
    apply_controlled_demo_fault,
    load_single_raw_cycle_waveform,
    render_recovery_studio,
)

render_demonstration_lab = render_recovery_studio

__all__ = [
    "DEMO_FAULT_FAMILIES",
    "WALKTHROUGH_PREFIX_LEN",
    "apply_controlled_demo_fault",
    "load_single_raw_cycle_waveform",
    "render_demonstration_lab",
]
