#!/usr/bin/env python
"""P14.3: Clean OOF-detector P11 ablation ladder (isolating RF/HGB, 14/98f, & reliability)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import f1_score
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.models.detection import MLSensorFaultDetector  # noqa: E402
from veyra.models.diagnosis import (  # noqa: E402
    EQUIPMENT_TARGETS,
    EquipmentConditionDiagnoser,
    evaluate_equipment_diagnosis,
)
from veyra.models.reconstruction import (  # noqa: E402
    CrossSensorHGBReconstructor,
    mask_faulty_channels,
)
from veyra.models.reliability_diagnosis import ReliabilityConditionDiagnoser  # noqa: E402
from veyra.pipeline import VeyraPipeline  # noqa: E402
from veyra.reliability.fusion import ReliabilityAwareFusion  # noqa: E402
from veyra.reliability.heteroscedastic_uncertainty import (  # noqa: E402
    HeteroscedasticConformalEstimator,
)

SEED = 20261201


def _oof_train_fusion(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    clean_df: pd.DataFrame,
    scales: dict[str, float],
    het: HeteroscedasticConformalEstimator,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate out-of-fold fused_means, reliability_scores, fault_masks on train_df."""
    gkf = GroupKFold(n_splits=4)
    groups = train_df["group_id"].to_numpy()
    fused_parts, rel_parts, mask_parts = [], [], []
    for f_idx, (tr_pos, va_pos) in enumerate(gkf.split(train_df, groups=groups)):
        tr_sub = train_df.iloc[tr_pos]
        va_sub = train_df.iloc[va_pos]
        tr_h = tr_sub[tr_sub["fault_type"] == "healthy"]
        det = MLSensorFaultDetector(random_state=SEED + 100 * f_idx).fit(tr_sub)
        rec = CrossSensorHGBReconstructor(random_state=SEED + 100 * f_idx).fit(tr_h)
        pipe = VeyraPipeline(detector=det, reconstructor=rec, uncertainty_estimator=het)
        pipe.is_fitted_ = True
        medians = {ch: float(tr_h[f"{ch}_mean"].median()) for ch in PHYSICAL_CHANNELS}
        res = ReliabilityAwareFusion(pipe, uncertainty=het, train_medians=medians).fuse(va_sub)
        fused_parts.append(res["fused_means"])
        rel_parts.append(res["reliability_scores"])
        mask_parts.append(res["fault_masks"])
    return (
        pd.concat(fused_parts).loc[train_df.index],
        pd.concat(rel_parts).loc[train_df.index],
        pd.concat(mask_parts).loc[train_df.index],
    )


def _eval_subset(
    y_true_df: pd.DataFrame, y_pred_df: pd.DataFrame, keep_df: pd.DataFrame
) -> dict[str, float]:
    scores: dict[str, float] = {}
    rates: list[float] = []
    for target in EQUIPMENT_TARGETS:
        keep = keep_df[target].to_numpy(dtype=bool)
        rates.append(float(keep.mean()))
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
    scores["subset_rate"] = float(np.mean(rates))
    return scores


def main() -> int:
    syn_dir = ROOT / "data" / "synthetic"
    proc_dir = ROOT / "data" / "processed"
    out_dir = ROOT / "experiments" / "experimental_missingness"
    df = pd.read_csv(syn_dir / "synthetic_benchmark_14ch.csv")
    clean_df = pd.read_csv(proc_dir / "cycle_features_14ch.csv")
    scales = json.loads((syn_dir / "channel_scales_train.json").read_text(encoding="utf-8"))

    train_df = df[df["split"] == "train"].copy()
    train_healthy = train_df[train_df["fault_type"] == "healthy"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_corr = df[(df["split"] == "test") & (df["fault_type"] != "healthy")].copy()
    test_clean = df[(df["split"] == "test") & (df["fault_type"] == "healthy")].copy()

    det = MLSensorFaultDetector(random_state=SEED).fit(train_df)
    rec = CrossSensorHGBReconstructor(random_state=SEED, mask_prob=0.15).fit(train_healthy)
    het = HeteroscedasticConformalEstimator(alpha=0.10, random_state=SEED, n_splits=4)
    het.fit_difficulty(train_df, scales)
    het.fit_calibration(rec, val_df, clean_df, scales)

    pipe = VeyraPipeline(detector=det, reconstructor=rec, uncertainty_estimator=het)
    pipe.is_fitted_ = True
    medians = {ch: float(train_healthy[f"{ch}_mean"].median()) for ch in PHYSICAL_CHANNELS}
    fusion = ReliabilityAwareFusion(pipe, uncertainty=het, train_medians=medians)

    oof_fused, oof_rel, oof_masks = _oof_train_fusion(train_df, val_df, clean_df, scales, het)
    fused_corr = fusion.fuse(test_corr)
    fused_clean = fusion.fuse(test_clean)

    mean_cols = [f"{ch}_mean" for ch in PHYSICAL_CHANNELS]
    stat_cols = [f"{ch}_{suf}" for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES]

    # 1 & 2: RF 14-mean baselines
    rf14 = EquipmentConditionDiagnoser(random_state=SEED).fit(train_healthy)
    # 3: HGB 14-mean on train_df
    hgb14_models = {}
    for i, t in enumerate(EQUIPMENT_TARGETS):
        c = HistGradientBoostingClassifier(
            max_iter=150, max_depth=6, learning_rate=0.08, random_state=SEED + i
        )
        c.fit(train_df[mean_cols].to_numpy(dtype=np.float64), train_df[t].to_numpy(dtype=np.int64))
        hgb14_models[t] = c

    # 4: HGB 98-feature masked/fused (NO reliability scores)
    tr_98_work = mask_faulty_channels(train_df, oof_masks)
    for ch in PHYSICAL_CHANNELS:
        tr_98_work[f"{ch}_mean"] = oof_fused[ch].to_numpy(dtype=np.float64)
    x_tr98 = tr_98_work[stat_cols].to_numpy(dtype=np.float64)
    hgb98_models = {}
    for i, t in enumerate(EQUIPMENT_TARGETS):
        c = HistGradientBoostingClassifier(
            max_iter=150, max_depth=6, learning_rate=0.08, random_state=SEED + i
        )
        c.fit(x_tr98, train_df[t].to_numpy(dtype=np.int64))
        hgb98_models[t] = c

    # 5: HGB 112-feature (98 stats + 14 OOF reliability scores)
    rel_diag = ReliabilityConditionDiagnoser(
        random_state=SEED, abstain_prob_thresh=0.60, min_mean_reliability=0.70
    ).fit(train_df, fused_means=oof_fused, reliability_scores=oof_rel, fault_masks=oof_masks)

    results: list[dict] = []
    for split_label, eval_df, f_res in [
        ("test_corrupted", test_corr, fused_corr),
        ("test_clean", test_clean, fused_clean),
    ]:
        p_rf_naive = rf14.predict_from_means(eval_df)
        p_rf_fused = rf14.predict_from_means(f_res["fused_means"])
        p_hgb14 = pd.DataFrame(
            {
                t: hgb14_models[t].predict(eval_df[mean_cols].to_numpy(dtype=np.float64))
                for t in EQUIPMENT_TARGETS
            },
            index=eval_df.index,
        )
        ev_98 = mask_faulty_channels(eval_df, f_res["fault_masks"])
        for ch in PHYSICAL_CHANNELS:
            ev_98[f"{ch}_mean"] = f_res["fused_means"][ch].to_numpy(dtype=np.float64)
        x_ev98 = ev_98[stat_cols].to_numpy(dtype=np.float64)
        p_hgb98 = pd.DataFrame(
            {t: hgb98_models[t].predict(x_ev98) for t in EQUIPMENT_TARGETS}, index=eval_df.index
        )
        p_rel, _, abst = rel_diag.predict_with_confidence(
            eval_df,
            fused_means=f_res["fused_means"],
            reliability_scores=f_res["reliability_scores"],
            fault_masks=f_res["fault_masks"],
        )

        for mname, preds in [
            ("Naive_14mean_RF", p_rf_naive),
            ("Fused_14mean_RF", p_rf_fused),
            ("Naive_14mean_HGB", p_hgb14),
            ("MaskedFused_98f_HGB", p_hgb98),
            ("ReliabilityWeighted_112f_HGB", p_rel),
        ]:
            results.append(
                {
                    "eval_split": split_label,
                    "model": mname,
                    "subset_rate": 1.0,
                    **evaluate_equipment_diagnosis(eval_df, preds),
                }
            )
        results.append(
            {
                "eval_split": split_label,
                "model": "ReliabilityWeighted_112f_Accepted",
                **_eval_subset(eval_df, p_rel, ~abst),
            }
        )
        results.append(
            {
                "eval_split": split_label,
                "model": "ReliabilityWeighted_112f_Rejected",
                **_eval_subset(eval_df, p_rel, abst),
            }
        )

    out_df = pd.DataFrame(results)
    out_df.to_csv(out_dir / "p14_p11_diagnosis_ablations.csv", index=False)
    print(out_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
