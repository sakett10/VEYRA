"""Reproducible P22 experimental evaluation suite (P22.2–P22.7)."""

from __future__ import annotations

import copy
import json
import sys
import time
import tracemalloc
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, mean_absolute_error, root_mean_squared_error

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.models.diagnosis import EQUIPMENT_TARGETS  # noqa: E402
from veyra.models.reconstruction import (  # noqa: E402
    CrossSensorHGBReconstructor,
    CrossSensorRidgeReconstructor,
    MedianImputerReconstructor,
    mask_faulty_channels,
)
from veyra.ra_egcr import (  # noqa: E402
    MODALITY_SENSORS,
    SENSOR_MODALITY,
    RAEGCRPipeline,
    SequentialRecoveryMonitor,
)
from veyra.reliability.heteroscedastic_uncertainty import (  # noqa: E402
    HeteroscedasticConformalEstimator,
)
from veyra.reliability.recovery import SensorState  # noqa: E402
from veyra.reliability.uncertainty import ConformalUncertaintyEstimator  # noqa: E402
from veyra.unified_pipeline import UnifiedVeyraPipeline  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p22"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _apply_mask_channels(df: pd.DataFrame, channels: list[str]) -> pd.DataFrame:
    out = df.copy()
    for ch in channels:
        for suf in CYCLE_FEATURE_SUFFIXES:
            out[f"{ch}_{suf}"] = np.nan
        if f"fault_mask_{ch}" in out.columns:
            out[f"fault_mask_{ch}"] = 1
        for m in (
            "missing_fraction",
            "longest_missing_run",
            "n_missing_segments",
            "is_all_missing",
        ):
            if f"{ch}_{m}" in out.columns:
                out[f"{ch}_{m}"] = 1.0 if m != "longest_missing_run" else 60.0
    return out


def _eval_conformal_on_df(
    est_name: str,
    estimator: object,
    reconstructor: object,
    eval_df: pd.DataFrame,
    clean_indexed: pd.DataFrame,
    regime_info: dict[str, np.ndarray] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    mask_df = pd.DataFrame(
        {ch: eval_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
        index=eval_df.index,
    )
    masked_inputs = mask_faulty_channels(eval_df, mask_df)
    n_healthy_total = (14 - mask_df.sum(axis=1)).to_numpy(dtype=np.int64)
    parent_idx = eval_df["parent_cycle_index"].to_numpy(dtype=np.int64)
    group_arr = eval_df["group_id"].to_numpy(dtype=np.int64)

    rows = []
    for ch in PHYSICAL_CHANNELS:
        t_mask = eval_df[f"fault_mask_{ch}"].to_numpy(dtype=bool)
        if not t_mask.any():
            continue
        sub = masked_inputs.loc[t_mask]
        y_true = clean_indexed.loc[parent_idx[t_mask], f"{ch}_mean"].to_numpy(dtype=np.float64)
        y_pred = reconstructor.predict_channel(sub, ch)
        ch_faulty = mask_df.loc[t_mask, ch].to_numpy(dtype=np.int64)
        n_neigh = n_healthy_total[t_mask] - (1 - ch_faulty)

        if hasattr(estimator, "regime_quantiles_") and regime_info is not None:
            iv = estimator.predict_intervals(
                y_pred,
                ch,
                sub,
                regime_id=regime_info["regime_id"][t_mask],
                regime_probs=regime_info["probs"][t_mask],
                regime_uncertain=regime_info["uncertain"][t_mask],
                regime_classes=regime_info.get("classes"),
            )
            abstain = np.zeros(len(y_pred), dtype=bool)
        elif hasattr(estimator, "fit_difficulty"):
            iv = estimator.predict_intervals(y_pred, ch, n_neigh, feature_df=sub)
            abstain = iv["abstain"]
        else:
            iv = estimator.predict_intervals(y_pred, ch, n_neigh)
            abstain = iv["abstain"]

        covered = (y_true >= iv["lower"]) & (y_true <= iv["upper"])
        abs_err = np.abs(y_true - y_pred)
        g_sub = group_arr[t_mask]
        for k in range(len(y_true)):
            rows.append(
                {
                    "estimator": est_name,
                    "sensor": ch,
                    "group_id": int(g_sub[k]),
                    "covered": int(covered[k]),
                    "width": float(iv["width"][k]),
                    "abs_err": float(abs_err[k]),
                    "abstain": int(abstain[k]),
                }
            )

    raw_df = pd.DataFrame(rows)
    sensor_summary = (
        raw_df.groupby(["estimator", "sensor"], as_index=False)
        .agg(
            n=("covered", "count"),
            coverage=("covered", "mean"),
            mean_width=("width", "mean"),
            mae=("abs_err", "mean"),
            abstain_rate=("abstain", "mean"),
        )
    )
    group_summary = (
        raw_df.groupby(["estimator", "group_id"], as_index=False)
        .agg(
            n=("covered", "count"),
            coverage=("covered", "mean"),
            mean_width=("width", "mean"),
            mae=("abs_err", "mean"),
        )
    )
    return sensor_summary, group_summary


def run_cross_modal_eval(
    train_h: pd.DataFrame,
    test_clean: pd.DataFrame,
    scales: dict[str, float],
    ra_pipe: RAEGCRPipeline,
    p21_het: HeteroscedasticConformalEstimator,
) -> pd.DataFrame:
    med = MedianImputerReconstructor().fit(train_h)
    ridge = CrossSensorRidgeReconstructor().fit(train_h)
    hgb_p21 = CrossSensorHGBReconstructor(random_state=20261201, mask_prob=0.15).fit(train_h)
    mp_rec = ra_pipe.reconstructor_
    assert mp_rec is not None and ra_pipe.regime_estimator_ is not None
    assert ra_pipe.uncertainty_ is not None and ra_pipe.gate_ is not None

    targets = ["PS1", "PS2", "TS1", "TS2", "FS1", "FS2", "VS1", "EPS1"]
    rows = []
    for ch in targets:
        mod = SENSOR_MODALITY[ch]
        same_peers = [c for c in MODALITY_SENSORS[mod] if c != ch]
        xm_peers = [c for c in PHYSICAL_CHANNELS if SENSOR_MODALITY[c] != mod]
        y_true = test_clean[f"{ch}_mean"].to_numpy(dtype=np.float64)
        sigma = scales[ch]

        scenarios = []
        if same_peers:
            scenarios.append(("WithinModalityOnly", [ch] + xm_peers, len(same_peers)))
        scenarios.append(("CrossModalOnly", [ch] + same_peers, len(xm_peers)))
        scenarios.append(("AllOther13Sensors", [ch], 13))

        for scen_name, mask_chs, n_avail in scenarios:
            masked_df = _apply_mask_channels(test_clean, mask_chs)
            n_neigh = np.full(len(masked_df), n_avail, dtype=np.int64)

            for model_name, rec_obj, is_ra in [
                ("MedianBaseline", med, False),
                ("CrossSensorRidge", ridge, False),
                ("P21_CrossSensorHGB", hgb_p21, False),
                ("RA_EGCR_Primary", mp_rec, True),
            ]:
                if model_name == "MedianBaseline" and scen_name != "AllOther13Sensors":
                    continue
                y_pred = rec_obj.predict_channel(masked_df, ch)
                mae = float(mean_absolute_error(y_true, y_pred))
                rmse = float(root_mean_squared_error(y_true, y_pred))
                norm_mae = mae / sigma

                cov = float("nan")
                width = float("nan")
                rej_rate = float("nan")
                deg_rate = float("nan")
                sel_mae = float("nan")

                if model_name == "P21_CrossSensorHGB":
                    iv = p21_het.predict_intervals(y_pred, ch, n_neigh, feature_df=masked_df)
                    cov = float(((y_true >= iv["lower"]) & (y_true <= iv["upper"])).mean())
                    width = float(iv["width"].mean())
                    rej_rate = float(iv["abstain"].mean())
                    acc = ~iv["abstain"]
                    sel_mae = (
                        float(np.abs(y_true[acc] - y_pred[acc]).mean())
                        if acc.any()
                        else float("nan")
                    )
                elif is_ra:
                    reg_info = ra_pipe.regime_estimator_.predict_regime(masked_df)
                    iv = ra_pipe.uncertainty_.predict_intervals(
                        y_pred,
                        ch,
                        masked_df,
                        regime_id=reg_info["regime_id"],
                        regime_probs=reg_info["probs"],
                        regime_uncertain=reg_info["uncertain"],
                        regime_classes=reg_info.get("classes"),
                    )
                    y_xm = mp_rec.predict_cross_modal_channel(masked_df, ch)
                    n_same = np.full(
                        len(masked_df),
                        len(same_peers) if scen_name != "CrossModalOnly" else 0,
                        dtype=np.int64,
                    )
                    n_xm = np.full(
                        len(masked_df),
                        0 if scen_name == "WithinModalityOnly" else len(xm_peers),
                        dtype=np.int64,
                    )
                    gate = ra_pipe.gate_.evaluate(
                        target_ch=ch,
                        y_primary=y_pred,
                        y_cross_modal=y_xm,
                        interval_width=iv["width"],
                        channel_scale=sigma,
                        train_bounds=mp_rec.train_bounds_[ch],
                        n_healthy_neighbors=n_neigh,
                        n_healthy_same_modality=n_same,
                        n_healthy_cross_modal=n_xm,
                        sparse_fallback=iv["sparse_fallback"],
                        regime_uncertain=reg_info["uncertain"],
                    )
                    cov = float(((y_true >= iv["lower"]) & (y_true <= iv["upper"])).mean())
                    width = float(iv["width"].mean())
                    rej_rate = float(gate["reject"].mean())
                    deg_rate = float(gate["degraded"].mean())
                    acc = ~gate["reject"]
                    sel_mae = (
                        float(np.abs(y_true[acc] - y_pred[acc]).mean())
                        if acc.any()
                        else float("nan")
                    )

                rows.append(
                    {
                        "target": ch,
                        "modality": mod,
                        "scenario": scen_name,
                        "model": model_name,
                        "avail_sensors": n_avail,
                        "mae": mae,
                        "rmse": rmse,
                        "norm_mae": norm_mae,
                        "coverage": cov,
                        "mean_width": width,
                        "rejection_rate": rej_rate,
                        "degraded_rate": deg_rate,
                        "selective_mae": sel_mae,
                    }
                )
    return pd.DataFrame(rows)


def run_multi_fault_and_degradation(
    ra_pipe: RAEGCRPipeline,
    p21_pipe: UnifiedVeyraPipeline,
    test_df: pd.DataFrame,
    benign_test: pd.DataFrame,
    clean_indexed: pd.DataFrame,
    scales: dict[str, float],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    test_clean = test_df[test_df["fault_type"] == "healthy"].copy()
    rng = np.random.default_rng(20261201)

    scenarios: list[tuple[str, pd.DataFrame, list[str]]] = [
        ("clean_control", test_clean.copy(), []),
        (
            "two_pressure_missing",
            _apply_mask_channels(test_clean, ["PS1", "PS2"]),
            ["PS1", "PS2"],
        ),
        (
            "pressure_temp_missing",
            _apply_mask_channels(test_clean, ["PS1", "TS1"]),
            ["PS1", "TS1"],
        ),
        (
            "flow_vibration_missing",
            _apply_mask_channels(test_clean, ["FS1", "VS1"]),
            ["FS1", "VS1"],
        ),
        (
            "four_modality_missing",
            _apply_mask_channels(test_clean, ["PS1", "TS1", "FS1", "VS1"]),
            ["PS1", "TS1", "FS1", "VS1"],
        ),
        (
            "insufficient_evidence_8_missing",
            _apply_mask_channels(
                test_clean, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"]
            ),
            ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"],
        ),
    ]

    # Missingness + drift + noise unseen combination
    mix_df = _apply_mask_channels(test_clean, ["PS1"])
    mix_df["TS2_mean"] = mix_df["TS2_mean"] + 2.5 * scales["TS2"]
    mix_df["TS2_min"] = mix_df["TS2_min"] + 2.0 * scales["TS2"]
    mix_df["TS2_max"] = mix_df["TS2_max"] + 3.0 * scales["TS2"]
    mix_df["TS2_half_delta"] = mix_df["TS2_half_delta"] + 1.0 * scales["TS2"]
    mix_df["FS1_std"] = mix_df["FS1_std"] + 3.0 * scales["FS1"]
    mix_df["FS1_mean"] = mix_df["FS1_mean"] + rng.normal(0, 1.5 * scales["FS1"], len(mix_df))
    for ch in ("TS2", "FS1"):
        mix_df[f"fault_mask_{ch}"] = 1
    scenarios.append(("missing_plus_drift_plus_noise", mix_df, ["PS1", "TS2", "FS1"]))

    mf_rows = []
    for scen_name, s_df, faulty_chs in scenarios:
        y_true_masks = np.zeros((len(s_df), len(PHYSICAL_CHANNELS)), dtype=np.int64)
        for j, ch in enumerate(PHYSICAL_CHANNELS):
            if ch in faulty_chs:
                y_true_masks[:, j] = 1

        for pipe_name, pipe_obj in [("P21_Unified", p21_pipe), ("RA_EGCR", ra_pipe)]:
            res = pipe_obj.run(s_df, include_provenance=False)
            pred_masks = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
            f1 = float(f1_score(y_true_masks.ravel(), pred_masks.ravel(), zero_division=0))
            rec = (
                float(pred_masks[y_true_masks == 1].mean())
                if (y_true_masks == 1).any()
                else float("nan")
            )
            far = (
                float(pred_masks[y_true_masks == 0].mean())
                if (y_true_masks == 0).any()
                else 0.0
            )
            rej_rate = float("nan")
            norm_mae = float("nan")
            if faulty_chs:
                errs = []
                rejs = []
                for ch in faulty_chs:
                    yt = clean_indexed.loc[s_df["parent_cycle_index"], f"{ch}_mean"].to_numpy()
                    yp = res.reconstructed_means[ch].to_numpy()
                    errs.append(np.abs(yt - yp) / scales[ch])
                    if pipe_name == "RA_EGCR":
                        rejs.append((res.gate_decisions[ch] == "REJECT").to_numpy(dtype=float))
                    else:
                        rejs.append(
                            (res.sensor_decision_states[ch] == "RECONSTRUCTION_REJECTED").to_numpy(
                                dtype=float
                            )
                        )
                norm_mae = float(np.mean(np.concatenate(errs)))
                rej_rate = float(np.mean(np.concatenate(rejs)))
            mf_rows.append(
                {
                    "scenario": scen_name,
                    "pipeline": pipe_name,
                    "n_faulty_chs": len(faulty_chs),
                    "fault_f1": f1,
                    "recall": rec,
                    "healthy_far": far,
                    "mean_norm_mae": norm_mae,
                    "rejection_rate": rej_rate,
                    "fused_nans": int(res.fused_means.isna().sum().sum()),
                }
            )

    # Benign missingness + Fault vs Degradation slices
    benign_res = ra_pipe.run(benign_test, include_provenance=False)
    benign_masks = benign_res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
    benign_true = benign_test[[f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]].to_numpy(
        dtype=np.int64
    )

    is_opt = (
        (test_df["cooler"] == 100)
        & (test_df["valve"] == 100)
        & (test_df["pump"] == 0)
        & (test_df["accumulator"] == 130)
    )
    is_healthy_s = test_df["fault_type"] == "healthy"
    slices = {
        "normal_operating_healthy": test_df[is_healthy_s & is_opt],
        "equipment_degradation_only": test_df[is_healthy_s & (~is_opt)],
        "sensor_fault_optimal_equip": test_df[(~is_healthy_s) & is_opt],
        "combined_fault_and_degradation": test_df[(~is_healthy_s) & (~is_opt)],
    }

    deg_rows = [
        {
            "slice": "benign_missingness_test",
            "pipeline": "RA_EGCR",
            "n_rows": len(benign_test),
            "sensor_far": float(benign_masks[benign_true == 0].mean()),
            "sensor_recall": float(benign_masks[benign_true == 1].mean())
            if (benign_true == 1).any()
            else float("nan"),
            "diag_macro_f1": float("nan"),
            "mean_reliability": float(benign_res.reliability_scores.mean().mean()),
        }
    ]
    for sl_name, sl_df in slices.items():
        res = ra_pipe.run(sl_df, include_provenance=False)
        pm = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
        tm = sl_df[[f"fault_mask_{ch}" for ch in PHYSICAL_CHANNELS]].to_numpy(dtype=np.int64)
        diag_f1s = [
            f1_score(sl_df[t], res.diagnosis_predictions[t], average="macro", zero_division=0)
            for t in EQUIPMENT_TARGETS
        ]
        deg_rows.append(
            {
                "slice": sl_name,
                "pipeline": "RA_EGCR",
                "n_rows": len(sl_df),
                "sensor_far": float(pm[tm == 0].mean()) if (tm == 0).any() else 0.0,
                "sensor_recall": float(pm[tm == 1].mean()) if (tm == 1).any() else float("nan"),
                "diag_macro_f1": float(np.mean(diag_f1s)),
                "mean_reliability": float(res.reliability_scores.mean().mean()),
            }
        )

    return pd.DataFrame(mf_rows), pd.DataFrame(deg_rows)


def run_recovery_eval(
    ra_pipe: RAEGCRPipeline, episodes_df: pd.DataFrame
) -> pd.DataFrame:
    mon = SequentialRecoveryMonitor()
    assert ra_pipe.detector_ is not None
    assert ra_pipe.reconstructor_ is not None
    assert ra_pipe.uncertainty_ is not None
    assert ra_pipe.regime_estimator_ is not None
    assert ra_pipe.gate_ is not None

    rows = []
    for split_name in ("val", "test"):
        sub = episodes_df[episodes_df["split"] == split_name].copy()
        cons_sub = ra_pipe.consistency_extractor_.transform(sub)
        det_sub = ra_pipe._prepare_detector_df(sub, cons_sub)
        probs_df = ra_pipe.detector_.predict_proba(det_sub)

        genuine_delays = []
        genuine_total = 0
        false_readm = 0
        false_total = 0

        for _, ep in sub.groupby("episode_id", sort=False):
            ep = ep.sort_values("episode_step")
            sensor = str(ep["target_sensor"].iloc[0])
            mode = str(ep["recovery_mode"].iloc[0])
            if mode == "genuine":
                genuine_total += 1
            elif mode == "false_intermittent":
                false_total += 1

            mask_df = (probs_df.loc[ep.index] >= ra_pipe.detector_.threshold).astype(np.int64)
            mask_df[sensor] = 1
            masked_ep = mask_faulty_channels(ep, mask_df)
            reg_info = ra_pipe.regime_estimator_.predict_regime(masked_ep)
            y_p, y_xm = ra_pipe.reconstructor_.predict_both_pathways(masked_ep, sensor)
            iv = ra_pipe.uncertainty_.predict_intervals(
                y_p,
                sensor,
                masked_ep,
                regime_id=reg_info["regime_id"],
                regime_probs=reg_info["probs"],
                regime_uncertain=reg_info["uncertain"],
            )
            n_neigh, n_same, n_xm = ra_pipe._donor_counts(mask_df, sensor)
            gate = ra_pipe.gate_.evaluate(
                target_ch=sensor,
                y_primary=y_p,
                y_cross_modal=y_xm,
                interval_width=iv["width"],
                channel_scale=ra_pipe.channel_scales[sensor],
                train_bounds=ra_pipe.reconstructor_.train_bounds_[sensor],
                n_healthy_neighbors=n_neigh,
                n_healthy_same_modality=n_same,
                n_healthy_cross_modal=n_xm,
                sparse_fallback=iv["sparse_fallback"],
                regime_uncertain=reg_info["uncertain"],
            )

            state = SensorState.HEALTHY
            streak = 0
            ewma = 0.0
            attempts = 0
            ever_q = False
            first_h = None
            readm = None
            counted_false = False

            for pos, r_idx in enumerate(ep.index):
                step_t = int(ep.loc[r_idx, "episode_step"])
                tf = int(ep.loc[r_idx, "true_fault_active"])
                obs = float(ep.loc[r_idx, f"{sensor}_mean"])
                fp = float(probs_df.loc[r_idx, sensor])
                state, streak, ewma, attempts = mon.step(
                    prev_state=state,
                    clean_streak=streak,
                    ewma_res=ewma,
                    recovery_attempts=attempts,
                    fault_prob=fp,
                    is_missing=not np.isfinite(obs),
                    obs_mean=obs,
                    rec_mean=float(y_p[pos]),
                    conformal_half_width=float(iv["half_width"][pos]),
                    gate_rejected=bool(gate["reject"][pos]),
                )
                if state in (SensorState.QUARANTINED, SensorState.MISSING):
                    ever_q = True
                if mode == "genuine" and step_t >= 9 and tf == 0:
                    if first_h is None:
                        first_h = step_t
                    if state == SensorState.HEALTHY and readm is None and ever_q:
                        readm = step_t
                if (
                    mode == "false_intermittent"
                    and not counted_false
                    and ever_q
                    and state == SensorState.HEALTHY
                    and (tf == 1 or (step_t >= 9 and tf == 0))
                ):
                    false_readm += 1
                    counted_false = True

            if mode == "genuine" and first_h is not None and readm is not None:
                genuine_delays.append(readm - first_h + 1)

        rows.append(
            {
                "split": split_name,
                "validator": "RA_EGCR_Sequential",
                "n_episodes": int(sub["episode_id"].nunique()),
                "recovery_completion_rate": float(len(genuine_delays) / genuine_total),
                "mean_recovery_delay_cycles": (
                    float(np.mean(genuine_delays)) if genuine_delays else float("nan")
                ),
                "false_readmission_rate": float(false_readm / false_total) if false_total else 0.0,
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    t0 = time.perf_counter()

    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    benign_df = pd.read_csv(
        ROOT / "data" / "experimental" / "benign_missingness_benchmark_154f.csv"
    )
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())
    episodes_df = pd.read_csv(ROOT / "data" / "synthetic" / "recovery_episodes.csv")

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()
    benign_test = benign_df[benign_df["split"] == "test"].copy()
    train_h = train_df[train_df["fault_type"] == "healthy"].copy()
    test_clean = test_df[test_df["fault_type"] == "healthy"].copy()
    clean_indexed = clean_df.set_index("cycle_index")

    # Fit P21 baseline
    print("Fitting P21 UnifiedVeyraPipeline...", flush=True)
    t_p21 = time.perf_counter()
    p21_pipe = UnifiedVeyraPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        abstain_width_ratio=0.45,
        use_consistency_detector=True,
        cv_splits=2,
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)
    p21_fit_sec = time.perf_counter() - t_p21
    print(f"P21 fit done in {p21_fit_sec:.1f}s", flush=True)

    # Fit P22 RA-EGCR
    print("Fitting P22 RAEGCRPipeline...", flush=True)
    t_ra = time.perf_counter()
    ra_pipe = RAEGCRPipeline(
        channel_scales=scales,
        random_state=20261201,
        alpha=0.10,
        min_healthy_sensors=8,
        accept_width_ratio=0.45,
        reject_width_ratio=0.65,
        use_consistency_detector=True,
        cv_splits=2,
    ).fit(
        train_df,
        val_df,
        clean_df,
        calibrate_thresholds=True,
        include_healthy_val_calibration=False,
    )
    ra_fit_sec = time.perf_counter() - t_ra
    print(f"P22 fit done in {ra_fit_sec:.1f}s", flush=True)

    # Also fit P10 Homoscedastic conformal for comparison
    p10_homo = ConformalUncertaintyEstimator(alpha=0.10, abstain_width_ratio=0.45).fit_calibration(
        p21_pipe.reconstructor_, val_df, clean_df, scales
    )

    # 1. Conformal calibration comparison on test_df (using ground-truth fault_mask)
    test_mask_df = pd.DataFrame(
        {ch: test_df[f"fault_mask_{ch}"].to_numpy() for ch in PHYSICAL_CHANNELS},
        index=test_df.index,
    )
    test_masked = mask_faulty_channels(test_df, test_mask_df)
    test_reg = ra_pipe.regime_estimator_.predict_regime(test_masked)

    s1, g1 = _eval_conformal_on_df(
        "P10_Homoscedastic", p10_homo, p21_pipe.reconstructor_, test_df, clean_indexed
    )
    s2, g2 = _eval_conformal_on_df(
        "P21_Heteroscedastic",
        p21_pipe.uncertainty_,
        p21_pipe.reconstructor_,
        test_df,
        clean_indexed,
    )
    s3, g3 = _eval_conformal_on_df(
        "P22_RA_EGCR",
        ra_pipe.uncertainty_,
        ra_pipe.reconstructor_,
        test_df,
        clean_indexed,
        test_reg,
    )

    sensor_cmp = pd.concat([s1, s2, s3], ignore_index=True)
    group_cmp = pd.concat([g1, g2, g3], ignore_index=True)
    sensor_cmp.to_csv(OUT_DIR / "p22_conformal_sensor_comparison.csv", index=False)
    group_cmp.to_csv(OUT_DIR / "p22_conformal_group_comparison.csv", index=False)

    # 2. Cross-modal evaluation
    xm_df = run_cross_modal_eval(train_h, test_clean, scales, ra_pipe, p21_pipe.uncertainty_)
    xm_df.to_csv(OUT_DIR / "p22_cross_modal_evaluation.csv", index=False)

    # 3. Multi-fault and degradation evaluation
    mf_df, deg_df = run_multi_fault_and_degradation(
        ra_pipe, p21_pipe, test_df, benign_test, clean_indexed, scales
    )
    mf_df.to_csv(OUT_DIR / "p22_multi_fault_evaluation.csv", index=False)
    deg_df.to_csv(OUT_DIR / "p22_fault_vs_degradation.csv", index=False)

    # 4. Recovery evaluation
    rec_df = run_recovery_eval(ra_pipe, episodes_df)
    rec_df.to_csv(OUT_DIR / "p22_recovery_evaluation.csv", index=False)

    # 5. Ablations (no regime awareness, no healthy cal expansion)
    unc_noreg = copy.deepcopy(ra_pipe.uncertainty_)
    for key in list(unc_noreg.regime_quantiles_.keys()):
        unc_noreg.regime_quantiles_[key] = unc_noreg.sensor_quantiles_[key[1]]
    s_noreg, g_noreg = _eval_conformal_on_df(
        "Ablation_NoRegime", unc_noreg, ra_pipe.reconstructor_, test_df, clean_indexed, test_reg
    )

    unc_spcal = copy.deepcopy(ra_pipe.uncertainty_)
    va_cons = ra_pipe.consistency_extractor_.transform(val_df)
    va_masks = ra_pipe.detector_.predict(ra_pipe._prepare_detector_df(val_df, va_cons))
    va_reg = ra_pipe.regime_estimator_.predict_regime(mask_faulty_channels(val_df, va_masks))
    unc_spcal.fit_calibration(
        ra_pipe.reconstructor_,
        val_df,
        clean_df,
        scales,
        regime_ids=va_reg["regime_id"],
        include_healthy_masked=True,
    )
    s_spcal, g_spcal = _eval_conformal_on_df(
        "Ablation_HealthyExpandedCal",
        unc_spcal,
        ra_pipe.reconstructor_,
        test_df,
        clean_indexed,
        test_reg,
    )

    abl_sensor = pd.concat([s3, s_noreg, s_spcal, s2], ignore_index=True)
    abl_group = pd.concat([g3, g_noreg, g_spcal, g2], ignore_index=True)
    abl_sensor.to_csv(OUT_DIR / "p22_ablation_sensor.csv", index=False)
    abl_group.to_csv(OUT_DIR / "p22_ablation_group.csv", index=False)

    tracemalloc.start()
    _ = ra_pipe.run(test_df.head(50), include_provenance=False)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    summary = {
        "total_runtime_sec": round(time.perf_counter() - t0, 2),
        "p21_fit_sec": round(p21_fit_sec, 2),
        "ra_egcr_fit_sec": round(ra_fit_sec, 2),
        "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        "overall_coverage": sensor_cmp.groupby("estimator")["coverage"].mean().to_dict(),
        "min_sensor_coverage": sensor_cmp.groupby("estimator")["coverage"].min().to_dict(),
        "min_group_coverage": group_cmp.groupby("estimator")["coverage"].min().to_dict(),
        "group_9_coverage": group_cmp[group_cmp["group_id"] == 9]
        .set_index("estimator")["coverage"]
        .to_dict(),
        "sparse_cells_ra_egcr_default": int(sum(ra_pipe.uncertainty_.sparse_cells_.values())),
        "sparse_cells_healthy_expanded_cal": int(sum(unc_spcal.sparse_cells_.values())),
    }
    (OUT_DIR / "p22_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
