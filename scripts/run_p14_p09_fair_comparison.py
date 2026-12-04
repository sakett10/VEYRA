#!/usr/bin/env python
"""P14.1: Fair P09 comparison adding Augmented_154f_ValCal and noise/bias recalls."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.experimental.augmented_detector import AugmentedMissingnessDetector  # noqa: E402
from veyra.experimental.consistency_detector import ConsistencyAwareDetector  # noqa: E402
from veyra.experimental.consistency_features import CrossSensorConsistencyExtractor  # noqa: E402
from veyra.models.detection import MLSensorFaultDetector  # noqa: E402

SEED = 20261201
FAULT_MASK_COLS = [f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]
BENIGN_HEALTHY = ("benign_missing_samples", "benign_missing_interval", "benign_missing_random")


def _calibrate_augmented_154(
    det: AugmentedMissingnessDetector, val_df: pd.DataFrame
) -> dict[str, float]:
    candidates = np.round(np.arange(0.10, 0.901, 0.05), 4)
    probs = det.predict_proba(val_df)
    cal: dict[str, float] = {}
    for ch in PHYSICAL_CHANNELS:
        y_true = val_df[f"fault_mask_{ch}"].to_numpy(dtype=np.int64)
        p_ch = probs[ch].to_numpy(dtype=np.float64)
        best_t = 0.5
        best_f1 = -1.0
        for t in candidates:
            sc = float(f1_score(y_true, (p_ch >= t).astype(np.int64), zero_division=0))
            if sc > best_f1 + 1e-12 or (
                abs(sc - best_f1) <= 1e-12 and abs(float(t) - 0.5) < abs(best_t - 0.5)
            ):
                best_f1 = sc
                best_t = float(t)
        cal[ch] = best_t
    return cal


def _predict_with_thresholds(
    det: AugmentedMissingnessDetector, df: pd.DataFrame, thresholds: dict[str, float]
) -> pd.DataFrame:
    probs = det.predict_proba(df)
    return pd.DataFrame(
        {
            ch: (probs[ch].to_numpy(dtype=np.float64) >= thresholds[ch]).astype(np.int64)
            for ch in PHYSICAL_CHANNELS
        },
        index=df.index,
    )


def _metrics(df: pd.DataFrame, preds: pd.DataFrame) -> dict[str, float]:
    yt = df[FAULT_MASK_COLS].to_numpy(dtype=np.int64)
    yp = preds[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
    fault_f1 = float(f1_score(yt.ravel(), yp.ravel(), zero_division=0))

    def _rec(ft: tuple[str, ...]) -> float:
        m = df["fault_type"].isin(ft).to_numpy()
        pos = yt[m].ravel() == 1
        return float(yp[m].ravel()[pos].mean()) if pos.any() else float("nan")

    benign_h = df["scenario_name"].isin(BENIGN_HEALTHY).to_numpy()
    bm_fps, bm_tot = 0, 0
    for idx, row in df.loc[benign_h].iterrows():
        for ch in json.loads(str(row["benign_missing_sensors"])):
            bm_fps += int(preds.loc[idx, ch])
            bm_tot += 1
    return {
        "fault_f1": fault_f1,
        "missing_recall": _rec(("missing_interval", "missing_random")),
        "frozen_recall": _rec(("frozen",)),
        "noise_recall": _rec(("noise",)),
        "drift_recall": _rec(("drift",)),
        "bias_recall": _rec(("bias",)),
        "benign_missing_sensor_far": float(bm_fps / bm_tot) if bm_tot else float("nan"),
    }


def main() -> int:
    df = pd.read_csv(ROOT / "data" / "experimental" / "benign_missingness_benchmark_154f.csv")
    scales = json.loads(
        (ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text(encoding="utf-8")
    )
    test_df = df[df["split"] == "test"].copy()
    regimes = {
        "regime_a_unseen_benign": (
            df[(df["split"] == "train") & (~df["has_benign_missingness"].astype(bool))].copy(),
            df[(df["split"] == "val") & (~df["has_benign_missingness"].astype(bool))].copy(),
        ),
        "regime_b_benign_aware": (
            df[df["split"] == "train"].copy(),
            df[df["split"] == "val"].copy(),
        ),
    }

    rows: list[dict] = []
    for rname, (tr, va) in regimes.items():
        ext = CrossSensorConsistencyExtractor(scales, random_state=SEED, n_splits=4)
        tr_182 = pd.concat([tr, ext.fit_transform_train(tr)], axis=1)
        va_182 = pd.concat([va, ext.transform(va)], axis=1)
        te_182 = pd.concat([test_df, ext.transform(test_df)], axis=1)

        m_98 = MLSensorFaultDetector(random_state=SEED).fit(tr)
        m_154 = AugmentedMissingnessDetector(random_state=SEED).fit(tr)
        cal_154 = _calibrate_augmented_154(m_154, va)
        m_182 = ConsistencyAwareDetector(random_state=SEED).fit(tr_182)
        m_182_cal = ConsistencyAwareDetector(random_state=SEED).fit(tr_182)
        m_182_cal.calibrate_thresholds(va_182)

        evals = [
            ("Baseline_98f", m_98.predict(test_df), test_df),
            ("Augmented_154f", m_154.predict(test_df), test_df),
            ("Augmented_154f_ValCal", _predict_with_thresholds(m_154, test_df, cal_154), test_df),
            ("Consistency_182f", m_182.predict(te_182), te_182),
            ("Consistency_182f_ValCal", m_182_cal.predict(te_182), te_182),
        ]
        for mname, preds, eval_df in evals:
            rows.append({"regime": rname, "model": mname, **_metrics(eval_df, preds)})

    out_path = ROOT / "experiments" / "experimental_missingness" / "p14_p09_fair_comparison.csv"
    out_df = pd.DataFrame(rows)
    out_df.to_csv(out_path, index=False)
    print(out_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
