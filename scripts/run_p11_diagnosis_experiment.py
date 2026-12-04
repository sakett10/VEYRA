#!/usr/bin/env python
"""P11 Experiment: Reliability-Weighted Equipment Condition Diagnosis on EXP-001."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import sha256_file  # noqa: E402
from veyra.models.detection import MLSensorFaultDetector  # noqa: E402
from veyra.models.diagnosis import (  # noqa: E402
    EQUIPMENT_TARGETS,
    EquipmentConditionDiagnoser,
    evaluate_equipment_diagnosis,
)
from veyra.models.reconstruction import CrossSensorHGBReconstructor  # noqa: E402
from veyra.models.reliability_diagnosis import ReliabilityConditionDiagnoser  # noqa: E402
from veyra.pipeline import VeyraPipeline  # noqa: E402
from veyra.reliability.fusion import ReliabilityAwareFusion  # noqa: E402
from veyra.reliability.heteroscedastic_uncertainty import (  # noqa: E402
    HeteroscedasticConformalEstimator,
)

SEED = 20261201


def _selective_eval(
    y_true_df: pd.DataFrame, y_pred_df: pd.DataFrame, abstain_df: pd.DataFrame
) -> dict[str, float]:
    scores: dict[str, float] = {}
    covs: list[float] = []
    for target in EQUIPMENT_TARGETS:
        keep = ~abstain_df[target].to_numpy(dtype=bool)
        covs.append(float(keep.mean()))
        if keep.sum() < 2:
            scores[f"{target}_macro_f1"] = float("nan")
        else:
            scores[f"{target}_macro_f1"] = float(
                f1_score(
                    y_true_df[target].to_numpy(dtype=np.int64)[keep],
                    y_pred_df[target].to_numpy(dtype=np.int64)[keep],
                    average="macro",
                    zero_division=0,
                )
            )
    scores["mean_macro_f1"] = float(np.nanmean(list(scores.values())))
    scores["accepted_rate"] = float(np.mean(covs))
    return scores


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    proc_dir = ROOT / "data" / "processed"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    out_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(syn_dir / "synthetic_benchmark_14ch.csv")
    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))

    train_df = df[df["split"] == "train"].copy()
    train_healthy = train_df[train_df["fault_type"] == "healthy"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_corrupted = df[(df["split"] == "test") & (df["fault_type"] != "healthy")].copy()

    det = MLSensorFaultDetector(random_state=SEED).fit(train_df)
    rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)
    het = HeteroscedasticConformalEstimator(alpha=0.10, random_state=SEED, n_splits=4)
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(rec, val_df, clean_df, scales)

    pipe = VeyraPipeline(detector=det, reconstructor=rec, uncertainty_estimator=het)
    pipe.is_fitted_ = True
    medians = {ch: float(train_healthy[f"{ch}_mean"].median()) for ch in PHYSICAL_CHANNELS}
    fusion = ReliabilityAwareFusion(pipe, uncertainty=het, train_medians=medians)

    fused_train = fusion.fuse(train_df)
    fused_test = fusion.fuse(test_corrupted)

    # 1 & 2: Baseline 14-mean RF diagnoser (naive vs fused)
    base_diag = EquipmentConditionDiagnoser(random_state=SEED).fit(train_healthy)
    naive_preds = base_diag.predict_from_means(test_corrupted)
    fused_preds = base_diag.predict_from_means(fused_test["fused_means"])
    m_naive = {
        "model": "Naive_14mean_RF",
        "accepted_rate": 1.0,
        **evaluate_equipment_diagnosis(test_corrupted, naive_preds),
    }
    m_fused = {
        "model": "Fused_14mean_RF",
        "accepted_rate": 1.0,
        **evaluate_equipment_diagnosis(test_corrupted, fused_preds),
    }

    # 3 & 4: ReliabilityWeighted 112-feature HGB diagnoser (full vs selective abstention)
    rel_diag = ReliabilityConditionDiagnoser(
        random_state=SEED, abstain_prob_thresh=0.60, min_mean_reliability=0.70
    ).fit(
        train_df,
        fused_means=fused_train["fused_means"],
        reliability_scores=fused_train["reliability_scores"],
        fault_masks=fused_train["fault_masks"],
    )
    rel_preds, _, rel_abstains = rel_diag.predict_with_confidence(
        test_corrupted,
        fused_means=fused_test["fused_means"],
        reliability_scores=fused_test["reliability_scores"],
        fault_masks=fused_test["fault_masks"],
    )
    m_rel = {
        "model": "ReliabilityWeighted_112f_HGB",
        "accepted_rate": 1.0,
        **evaluate_equipment_diagnosis(test_corrupted, rel_preds),
    }
    m_sel = {
        "model": "ReliabilityWeighted_112f_Abstain",
        **_selective_eval(test_corrupted, rel_preds, rel_abstains),
    }

    out_csv = out_dir / "p11_diagnosis_comparison.csv"
    out_cfg = out_dir / "p11_config.json"
    res_df = pd.DataFrame([m_naive, m_fused, m_rel, m_sel])
    res_df.to_csv(out_csv, index=False)
    out_cfg.write_text(
        json.dumps(
            {
                "created_at_utc": datetime.now(UTC).isoformat(),
                "phase": "P11",
                "seed": SEED,
                "artifact_hash_sha256": sha256_file(out_csv),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("P11 experiment complete.")
    print(res_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
