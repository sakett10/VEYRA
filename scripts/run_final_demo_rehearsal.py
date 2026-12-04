"""Final Competition Verification: Reproducible 10-Step Demo Rehearsal from Clean Launch."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.product import build_sensor_explanations  # noqa: E402
from veyra.ra_egcr import RAEGCRPipeline, SequentialRecoveryMonitor  # noqa: E402

OUT_PATH = ROOT / "experiments" / "results" / "p29" / "final_demo_rehearsal.json"


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())
    episodes_df = pd.read_csv(ROOT / "data" / "synthetic" / "recovery_episodes.csv")

    pipe = RAEGCRPipeline(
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
        df[df["split"] == "train"].copy(),
        df[df["split"] == "val"].copy(),
        clean_df,
        calibrate_thresholds=True,
    )

    ep_test = episodes_df[episodes_df["split"] == "test"]
    ep_id = sorted(ep_test["episode_id"].unique().tolist())[0]
    ep_sub = (
        ep_test[ep_test["episode_id"] == ep_id].sort_values("episode_step").reset_index(drop=True)
    )
    target_ch = str(ep_sub["target_sensor"].iloc[0])

    seq_res, seq_trace = pipe.run_sequence(
        ep_sub, monitor=SequentialRecoveryMonitor(required_clean_cycles=3)
    )
    ch_trace = seq_trace[seq_trace["sensor"] == target_ch].reset_index(drop=True)

    # Extract key rehearsal snapshots: Step 1 (healthy), Step 4 (faulty), Step 10 (restored)
    exps_fault = build_sensor_explanations(ep_sub, seq_res, row_pos=3)
    target_exp_fault = [e.to_dict() for e in exps_fault if e.sensor_identity == target_ch][0]

    steps_log = []
    for idx in range(min(10, len(ep_sub))):
        obs_v = float(ep_sub.loc[idx, f"{target_ch}_mean"])
        rec_v = float(seq_res.reconstructed_means.loc[ep_sub.index[idx], target_ch])
        hw_v = float(ch_trace.loc[idx, "conformal_half_width"])
        steps_log.append(
            {
                "step": idx + 1,
                "simulated_fault_active": int(ep_sub.loc[idx, "true_fault_active"]),
                "observed_mean": obs_v if np.isfinite(obs_v) else None,
                "detected_fault": int(seq_res.detector_masks.loc[ep_sub.index[idx], target_ch]),
                "reliability": round(
                    float(seq_res.reliability_scores.loc[ep_sub.index[idx], target_ch]), 4
                ),
                "reconstructed_mean": round(rec_v, 4),
                "conformal_half_width": round(hw_v, 4),
                "gate_decision": str(seq_res.gate_decisions.loc[ep_sub.index[idx], target_ch]),
                "recovery_state": str(ch_trace.loc[idx, "sensor_state"]),
            }
        )

    out = {
        "episode_id": ep_id,
        "target_sensor": target_ch,
        "fault_label_disclosure": (
            "All sensor faults in this demonstration are software-simulated on held-out UCI cycles."
        ),
        "fault_step_explanation": target_exp_fault,
        "steps": steps_log,
    }
    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
