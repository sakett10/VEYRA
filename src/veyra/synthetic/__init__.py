"""Synthetic sensor fault simulation for VEYRA (T009)."""

from veyra.synthetic.fault_injection import (
    BASE_FAULT_SEED,
    FAULT_TYPES,
    SEVERITY_TIERS,
    compute_train_channel_scales,
    derive_variant_seed,
    generate_recovery_episodes,
    generate_synthetic_variants,
    inject_fault_into_cycle,
)

__all__ = [
    "BASE_FAULT_SEED",
    "FAULT_TYPES",
    "SEVERITY_TIERS",
    "compute_train_channel_scales",
    "derive_variant_seed",
    "generate_recovery_episodes",
    "generate_synthetic_variants",
    "inject_fault_into_cycle",
]
