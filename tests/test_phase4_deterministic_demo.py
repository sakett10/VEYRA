"""Phase 4 Test: Verify the deterministic 3-minute demonstration path & idempotence."""

from __future__ import annotations

from scripts.run_deterministic_3min_demo import execute_deterministic_demo


def test_deterministic_3min_demo_is_reproducible_and_verified() -> None:
    run1 = execute_deterministic_demo()
    run2 = execute_deterministic_demo()
    assert run1 == run2, "Deterministic 3-minute demo must produce identical outputs across runs."

    assert run1["baseline_health"]["n_physical_channels"] == 14
    assert run1["baseline_health"]["n_healthy_states"] == 14
    assert run1["baseline_health"]["flagged_cycles"] == 0

    cf = run1["controlled_fault_pipeline"]
    assert cf["used_raw_waveform"] is True
    assert cf["detected_fault"] == 1
    assert cf["abstained"] is False
    assert cf["reconstructed_value"] is not None
    assert cf["ground_truth_covered"] is True
    assert cf["provenance_is_inferred"] is True
    assert cf["detector_score"] > cf["detector_threshold"]

    ms = run1["recovery_lifecycle"]["milestones"]
    assert ms["step_1"]["sensor_state"] == "HEALTHY"
    assert ms["step_2"]["sensor_state"] == "QUARANTINED"
    assert ms["step_9"]["sensor_state"] == "RECOVERING"
    assert ms["step_10"]["sensor_state"] == "HEALTHY"

    assert run1["disclosed_limitations"]["synthetic_faults_only"] is True
    assert len(run1["disclosed_limitations"]["undercovered_sensors_below_90"]) == 5
