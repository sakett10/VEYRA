"""P29 Phase 1 tests for conditional freeze/clipping plausibility guard."""

from __future__ import annotations

import pandas as pd

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.ra_egcr import RAEGCRPipeline


def test_conditional_freeze_clipping_guard_excludes_ps4_and_shutdown() -> None:
    scales = {ch: 1.0 for ch in PHYSICAL_CHANNELS}
    pipe = RAEGCRPipeline(channel_scales=scales)
    pipe.train_std_max_ = {ch: 5.0 for ch in PHYSICAL_CHANNELS}
    pipe.train_std_min_ = {ch: (0.0 if ch == "PS4" else 1.0) for ch in PHYSICAL_CHANNELS}
    pipe.train_rng_min_ = {ch: (0.0 if ch == "PS4" else 2.0) for ch in PHYSICAL_CHANNELS}

    # Row 0: TS1 frozen + PS1 clipped while cross-modal sensors active -> both flagged
    # Row 1: PS4 zero-std (legitimate unpressurized state) -> NOT flagged
    # Row 2: All cross-modal sensors also zero-std (system off/steady) -> NOT flagged
    rows = []
    for _ in range(3):
        r = {}
        for ch in PHYSICAL_CHANNELS:
            r[f"{ch}_std"] = 2.0
            r[f"{ch}_min"] = 8.0
            r[f"{ch}_max"] = 12.0
        rows.append(r)

    rows[0]["TS1_std"] = 0.0
    rows[0]["TS1_min"] = 10.0
    rows[0]["TS1_max"] = 10.0
    rows[0]["PS1_std"] = 0.2
    rows[0]["PS1_min"] = 9.9
    rows[0]["PS1_max"] = 10.1

    rows[1]["PS4_std"] = 0.0
    rows[1]["PS4_min"] = 0.0
    rows[1]["PS4_max"] = 0.0

    for ch in PHYSICAL_CHANNELS:
        rows[2][f"{ch}_std"] = 0.0
        rows[2][f"{ch}_min"] = 10.0
        rows[2][f"{ch}_max"] = 10.0

    df = pd.DataFrame(rows)
    probs = pd.DataFrame(0.01, index=df.index, columns=list(PHYSICAL_CHANNELS))
    masks = pd.DataFrame(0, index=df.index, columns=list(PHYSICAL_CHANNELS))

    out_p, out_m = pipe._apply_std_plausibility_guard(df, probs, masks)
    assert out_m.loc[0, "TS1"] == 1 and out_p.loc[0, "TS1"] >= 0.55
    assert out_m.loc[0, "PS1"] == 1 and out_p.loc[0, "PS1"] >= 0.55
    assert out_m.loc[1, "PS4"] == 0
    assert out_m.loc[2, "TS1"] == 0
    assert out_m.loc[2, "PS1"] == 0
