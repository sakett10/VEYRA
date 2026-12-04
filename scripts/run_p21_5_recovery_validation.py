#!/usr/bin/env python
"""P21.5: Sequential sensor recovery lifecycle & false-readmission validation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.models.detection import MLSensorFaultDetector  # noqa: E402
from veyra.models.reconstruction import CrossSensorHGBReconstructor  # noqa: E402
from veyra.reliability.heteroscedastic_uncertainty import (  # noqa: E402
    HeteroscedasticConformalEstimator,
)
from veyra.reliability.recovery import (  # noqa: E402
    SensorRecoveryMonitor,
    SensorState,
    evaluate_recovery_episodes,
)
from veyra.reliability.uncertainty import ConformalUncertaintyEstimator  # noqa: E402

SEED = 20261201


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    proc_dir = ROOT / "data" / "processed"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(syn_dir / "synthetic_benchmark_14ch.csv")
    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))
    ep_df = pd.read_csv(syn_dir / "recovery_episodes.csv")

    train_df = df[df["split"] == "train"].copy()
    train_healthy = train_df[train_df["fault_type"] == "healthy"].copy()
    val_df = df[df["split"] == "val"].copy()

    det = MLSensorFaultDetector(random_state=SEED).fit(train_df)
    rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)
    homo = ConformalUncertaintyEstimator(alpha=0.10).fit_calibration(rec, val_df, clean_df, scales)
    het = HeteroscedasticConformalEstimator(
        alpha=0.10, abstain_width_ratio=0.45, random_state=SEED
    )
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(rec, val_df, clean_df, scales)

    rows = []
    for sp in ("val", "test"):
        ep_sub = ep_df[ep_df["split"] == sp]
        for label, unc in [
            ("Static_2sigma", None),
            ("HomoscedasticConformal", homo),
            ("HeteroscedasticConformal_r0.45", het),
        ]:
            res = evaluate_recovery_episodes(
                ep_sub,
                det,
                rec,
                scales,
                monitor=SensorRecoveryMonitor(required_clean_cycles=3),
                uncertainty_estimator=unc,
            )
            rows.append(
                {
                    "split": sp,
                    "validator": label,
                    "n_episodes": res["n_episodes"],
                    "recovery_completion_rate": res["recovery_completion_rate"],
                    "mean_recovery_delay_cycles": res["mean_recovery_delay_cycles"],
                    "false_readmission_rate": res["false_readmission_rate"],
                }
            )

    # Synthetic stress checks on SensorRecoveryMonitor state machine
    mon = SensorRecoveryMonitor(required_clean_cycles=3)
    # 1. Residual bias returning sensor blocked by conformal half-width
    st, sk = mon.step(
        SensorState.QUARANTINED, 0, 0.05, False, 10.5, 10.0, 1.0, conformal_half_width=0.2
    )
    assert st == SensorState.QUARANTINED and sk == 0
    # 2. Insufficient neighbors (abstain=True) blocks recovery
    st_ab, _ = mon.step(
        SensorState.RECOVERING,
        2,
        0.05,
        False,
        10.0,
        10.0,
        1.0,
        conformal_half_width=0.2,
        abstain=True,
    )
    assert st_ab == SensorState.QUARANTINED
    # 3. Validated 3-cycle recovery succeeds
    s = SensorState.QUARANTINED
    k = 0
    for _ in range(3):
        s, k = mon.step(s, k, 0.05, False, 10.1, 10.0, 1.0, conformal_half_width=0.2)
    assert s == SensorState.HEALTHY and k == 3

    out_df = pd.DataFrame(rows)
    out_df.to_csv(out_dir / "p21_5_recovery_validation.csv", index=False)
    print(out_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
