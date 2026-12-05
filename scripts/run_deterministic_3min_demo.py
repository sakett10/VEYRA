"""Deterministic 3-Minute Live Demo Runner & Verifier (Phase 4).

Executes the exact 12-step hackathon demonstration path offline on held-out UCI data using
actual VEYRA functions (no fabricated metrics, no cached canned outputs) and writes
``reports/final_audit/deterministic_3min_demo.json``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.state import load_veyra_system  # noqa: E402
from dashboard.views.recovery_studio import (  # noqa: E402
    WALKTHROUGH_PREFIX_LEN,
    apply_controlled_demo_fault,
)
from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.product import build_dataset_analysis_summary, build_sensor_explanations  # noqa: E402
from veyra.ra_egcr import SequentialRecoveryMonitor  # noqa: E402

OUT_PATH = ROOT / "reports" / "final_audit" / "deterministic_3min_demo.json"


def execute_deterministic_demo(system: dict[str, Any] | None = None) -> dict[str, Any]:
    sys_obj = load_veyra_system() if system is None else system
    ra = sys_obj["ra_egcr"]
    scales = sys_obj["scales"]
    reasoner = sys_obj["reasoner"]

    # Steps 2-4: Load held-out baseline UCI cycle (parent_cycle_index == 384), 14 channels healthy
    base_row = sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()
    base_res = ra.run(base_row, include_provenance=True)
    base_jr = reasoner.reason(
        base_row,
        base_res.detector_masks,
        base_res.detector_probs,
        base_res.reliability_scores,
        base_res.regime_predictions,
        base_res.diagnosis_predictions,
        base_res.diagnosis_confidence,
        base_res.diagnosis_abstain,
    )
    base_summary = build_dataset_analysis_summary(base_row, base_res, base_jr)
    base_exps = build_sensor_explanations(base_row, base_res, row_pos=0)

    # Steps 5-10: Controlled waveform-level synthetic fault on PS1 (Missing @ 2.5 sigma)
    pert_row, pert_meta = apply_controlled_demo_fault(
        base_row, "PS1", "Missing", 2.5, float(scales["PS1"]), seed=20261204
    )
    fault_res = ra.run(pert_row, include_provenance=True)
    fault_exps = {e.sensor_identity: e for e in build_sensor_explanations(pert_row, fault_res, row_pos=0)}
    ps1_exp = fault_exps["PS1"]
    ps1_prov = [p for p in fault_res.provenance_records if p["sensor"] == "PS1"][0]
    iv = fault_res.uncertainty_intervals["PS1"]

    # Step 11: Deterministic recovery trajectory on held-out test_ep_05_TS2_genuine
    ep_test = sys_obj["episodes_df"][sys_obj["episodes_df"]["split"] == "test"]
    ep_id = sorted(ep_test["episode_id"].unique().tolist())[0]
    ep_sub = ep_test[ep_test["episode_id"] == ep_id].sort_values("episode_step").reset_index(drop=True)
    target_rec_ch = str(ep_sub["target_sensor"].iloc[0])

    milestones = {}
    for step_id in (1, 2, 9, 10):
        sub_view = ep_sub.iloc[: WALKTHROUGH_PREFIX_LEN[step_id]].copy()
        _, trace = ra.run_sequence(sub_view, monitor=SequentialRecoveryMonitor(required_clean_cycles=3))
        ch_t = trace[trace["sensor"] == target_rec_ch].iloc[-1]
        milestones[f"step_{step_id}"] = {
            "cycle_step": int(sub_view["episode_step"].iloc[-1]),
            "sensor_state": str(ch_t["sensor_state"]),
            "anomaly_score": round(float(ch_t["anomaly_score"]), 4),
        }

    # Step 12: Load exact disclosed validation limitations
    val_summary_path = ROOT / "reports" / "p34_2" / "p34_2_model_validation_summary.json"
    val_summary = json.loads(val_summary_path.read_text(encoding="utf-8"))

    payload = {
        "demo_config": {
            "baseline_parent_cycle_index": int(base_row["parent_cycle_index"].iloc[0]),
            "fault_channel": "PS1",
            "fault_family": "Missing",
            "severity_sigma": 2.5,
            "recovery_episode_id": ep_id,
            "seed": 20261204,
            "offline_zero_api": True,
        },
        "baseline_health": {
            "n_physical_channels": len(PHYSICAL_CHANNELS),
            "n_healthy_states": sum(1 for e in base_exps if e.evidence_state == "PRESENT_AND_HEALTHY"),
            "flagged_cycles": len(base_summary["flagged_cycle_indices"]),
            "joint_state": str(base_jr["joint_state"].iloc[0]),
        },
        "controlled_fault_pipeline": {
            "used_raw_waveform": bool(pert_meta["used_raw_waveform"]),
            "withheld_ground_truth": round(float(pert_meta["original_mean"]), 5),
            "corrupted_input": None if pert_meta["injected_mean"] is None else round(float(pert_meta["injected_mean"]), 5),
            "detector_score": round(float(fault_res.detector_probs["PS1"].iloc[0]), 4),
            "detector_threshold": round(float(fault_res.detector_thresholds["PS1"]), 4),
            "detected_fault": int(fault_res.detector_masks["PS1"].iloc[0]),
            "ps1_reliability_during_fault": round(float(fault_res.reliability_scores["PS1"].iloc[0]), 4),
            "ps2_peer_reliability": round(float(fault_res.reliability_scores["PS2"].iloc[0]), 4),
            "evidence_state": ps1_exp.evidence_state,
            "gate_decision": ps1_exp.decision_state,
            "reconstructed_value": round(float(ps1_exp.reconstructed_value), 5) if ps1_exp.reconstructed_value is not None else None,
            "abs_error": round(abs(float(pert_meta["original_mean"]) - float(ps1_exp.reconstructed_value)), 5) if ps1_exp.reconstructed_value is not None else None,
            "conformal_interval_90": [round(float(iv["lower"][0]), 5), round(float(iv["upper"][0]), 5)],
            "ground_truth_covered": bool(float(iv["lower"][0]) <= float(pert_meta["original_mean"]) <= float(iv["upper"][0])),
            "provenance_is_inferred": bool(ps1_prov["is_inferred"]),
            "provenance_method": ps1_exp.reconstruction_method,
            "abstained": bool(ps1_exp.decision_state == "REJECT"),
        },
        "recovery_lifecycle": {
            "target_sensor": target_rec_ch,
            "milestones": milestones,
        },
        "disclosed_limitations": {
            "synthetic_faults_only": True,
            "undercovered_sensors_below_90": val_summary.get("undercovered_sensors", []),
            "observed_uci_alert_rate_heldout_test": val_summary.get("test_df_fault_detection", {}).get("pure_healthy_cycle_alert_rate"),
        },
    }
    return payload


def main() -> None:
    payload = execute_deterministic_demo()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
