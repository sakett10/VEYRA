"""P26 Evaluation: Dynamic Trust Lifecycle, Active Evidence Acquisition & Adversarial Benchmark."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES  # noqa: E402
from veyra.intelligence import (  # noqa: E402
    ActiveEvidenceAcquisitionEngine,
    DynamicSensorTrustManager,
    TrustLifecycleState,
    build_forensic_decision_traces,
)
from veyra.models.reconstruction import mask_faulty_channels  # noqa: E402
from veyra.ra_egcr import RAEGCRPipeline  # noqa: E402

OUT_DIR = ROOT / "experiments" / "results" / "p26"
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


def eval_trust_lifecycle(ra_pipe: RAEGCRPipeline, episodes_df: pd.DataFrame) -> pd.DataFrame:
    mgr = DynamicSensorTrustManager(required_clean_cycles=3, ewma_thresh=0.85)
    rows = []
    for split_name in ("val", "test"):
        sub = episodes_df[episodes_df["split"] == split_name].copy()
        cons_sub = ra_pipe.consistency_extractor_.transform(sub)
        det_sub = ra_pipe._prepare_detector_df(sub, cons_sub)
        probs_df = ra_pipe.detector_.predict_proba(det_sub)

        delays = []
        gen_total, false_readm, false_total = 0, 0, 0
        for _, ep in sub.groupby("episode_id", sort=False):
            ep = ep.sort_values("episode_step")
            sensor = str(ep["target_sensor"].iloc[0])
            mode = str(ep["recovery_mode"].iloc[0])
            if mode == "genuine":
                gen_total += 1
            elif mode == "false_intermittent":
                false_total += 1

            mask_df = (probs_df.loc[ep.index] >= ra_pipe.detector_.threshold).astype(np.int64)
            mask_df[sensor] = 1
            masked_ep = mask_faulty_channels(ep, mask_df)
            reg_info = ra_pipe.regime_estimator_.predict_regime(masked_ep)
            y_p = ra_pipe.reconstructor_.predict_channel(masked_ep, sensor)
            iv = ra_pipe.uncertainty_.predict_intervals(
                y_p,
                sensor,
                masked_ep,
                regime_id=reg_info["regime_id"],
                regime_probs=reg_info["probs"],
                regime_uncertain=reg_info["uncertain"],
                regime_classes=reg_info.get("classes"),
            )
            _, _, n_xm = ra_pipe._donor_counts(mask_df, sensor)

            state = TrustLifecycleState.HEALTHY
            streak, ewma, att = 0, 0.0, 0
            ever_q, counted_false = False, False
            first_h, readm = None, None
            for pos, r_idx in enumerate(ep.index):
                step_t = int(ep.loc[r_idx, "episode_step"])
                tf = int(ep.loc[r_idx, "true_fault_active"])
                obs = float(ep.loc[r_idx, f"{sensor}_mean"])
                rec = mgr.step(
                    state,
                    streak,
                    ewma,
                    att,
                    float(probs_df.loc[r_idx, sensor]),
                    not np.isfinite(obs),
                    obs,
                    float(y_p[pos]),
                    float(iv["half_width"][pos]),
                    gate_rejected=False,
                    n_healthy_cross_modal=int(n_xm[pos]),
                    regime_entropy=float(reg_info["entropy"][pos]),
                )
                state, streak, ewma, att = (
                    rec.new_state,
                    rec.clean_streak,
                    rec.ewma_res,
                    rec.recovery_attempts,
                )
                if state == TrustLifecycleState.QUARANTINED:
                    ever_q = True
                if mode == "genuine" and step_t >= 9 and tf == 0:
                    if first_h is None:
                        first_h = step_t
                    if state == TrustLifecycleState.HEALTHY and readm is None and ever_q:
                        readm = step_t
                if (
                    mode == "false_intermittent"
                    and not counted_false
                    and ever_q
                    and state == TrustLifecycleState.HEALTHY
                    and (tf == 1 or (step_t >= 9 and tf == 0))
                ):
                    false_readm += 1
                    counted_false = True
            if mode == "genuine" and first_h is not None and readm is not None:
                delays.append(readm - first_h + 1)

        rows.append(
            {
                "split": split_name,
                "n_episodes": int(sub["episode_id"].nunique()),
                "completion_rate": float(len(delays) / max(gen_total, 1)),
                "mean_delay_cycles": float(np.mean(delays)) if delays else float("nan"),
                "false_readmission_rate": float(false_readm / max(false_total, 1)),
            }
        )
    return pd.DataFrame(rows)


def eval_evidence_acquisition(
    ra_pipe: RAEGCRPipeline,
    test_clean: pd.DataFrame,
    clean_indexed: pd.DataFrame,
    scales: dict[str, float],
) -> pd.DataFrame:
    acq = ActiveEvidenceAcquisitionEngine(
        ra_pipe.reconstructor_,
        ra_pipe.uncertainty_,
        ra_pipe.regime_estimator_,
        scales,
        ra_pipe.train_medians_,
    )
    rng = np.random.default_rng(20261201)
    sample = test_clean.iloc[:40].copy()
    target = "PS1"
    masked_out = ["PS1", "PS2", "PS3", "TS1", "FS1", "VS1"]
    masked_df = _apply_mask_channels(sample, masked_out)
    row_masks = pd.Series(
        {ch: (1 if ch in masked_out else 0) for ch in PHYSICAL_CHANNELS},
        index=list(PHYSICAL_CHANNELS),
    )

    rows = []
    for k_add in (0, 1, 2):
        for strat in ("Random", "FixedPriority", "ActiveAcquisition"):
            errs, widths = [], []
            for pos in range(len(sample)):
                r_df = masked_df.iloc[[pos]].copy()
                cur_m = row_masks.copy()
                orig_r = sample.iloc[[pos]]
                for _ in range(k_add):
                    cands = [c for c in masked_out if c != target and int(cur_m[c]) == 1]
                    if strat == "Random":
                        chosen = str(rng.choice(cands))
                    elif strat == "FixedPriority":
                        chosen = cands[0]
                    else:
                        rec = acq.recommend(r_df, cur_m, target, candidate_values_df=None)
                        chosen = str(rec["recommended_sensor"])
                    cur_m[chosen] = 0
                    for suf in CYCLE_FEATURE_SUFFIXES:
                        r_df[f"{chosen}_{suf}"] = orig_r[f"{chosen}_{suf}"].to_numpy()
                reg = ra_pipe.regime_estimator_.predict_regime(r_df)
                yp = ra_pipe.reconstructor_.predict_channel(r_df, target)
                iv = ra_pipe.uncertainty_.predict_intervals(
                    yp,
                    target,
                    r_df,
                    regime_id=reg["regime_id"],
                    regime_probs=reg["probs"],
                    regime_uncertain=reg["uncertain"],
                    regime_classes=reg.get("classes"),
                )
                yt = float(
                    clean_indexed.loc[sample.iloc[pos]["parent_cycle_index"], f"{target}_mean"]
                )
                errs.append(abs(yt - float(yp[0])))
                widths.append(float(iv["width"][0]))
            rows.append(
                {
                    "n_restored_sensors": k_add,
                    "strategy": strat,
                    "mae": float(np.mean(errs)),
                    "mean_width": float(np.mean(widths)),
                }
            )
    return pd.DataFrame(rows)


def eval_adversarial_benchmark(
    ra_pipe: RAEGCRPipeline,
    test_clean: pd.DataFrame,
    clean_indexed: pd.DataFrame,
    scales: dict[str, float],
) -> pd.DataFrame:
    rng = np.random.default_rng(20261201)
    scenarios = []

    # 1. Missingness
    scenarios.append(("sensor_missing_PS1", _apply_mask_channels(test_clean, ["PS1"]), ["PS1"]))
    # 2. Drift
    s_drift = test_clean.copy()
    s_drift["TS2_mean"] += 2.5 * scales["TS2"]
    s_drift["TS2_min"] += 2.0 * scales["TS2"]
    s_drift["TS2_max"] += 3.0 * scales["TS2"]
    s_drift["TS2_half_delta"] += 1.0 * scales["TS2"]
    scenarios.append(("sensor_drift_TS2", s_drift, ["TS2"]))
    # 3. Bias
    s_bias = test_clean.copy()
    s_bias["PS2_mean"] += 2.0 * scales["PS2"]
    s_bias["PS2_min"] += 2.0 * scales["PS2"]
    s_bias["PS2_max"] += 2.0 * scales["PS2"]
    scenarios.append(("sensor_bias_PS2", s_bias, ["PS2"]))
    # 4. Freeze
    s_frz = test_clean.copy()
    s_frz["TS1_std"] = 0.0
    s_frz["TS1_half_delta"] = 0.0
    s_frz["TS1_min"] = s_frz["TS1_mean"]
    s_frz["TS1_max"] = s_frz["TS1_mean"]
    scenarios.append(("sensor_freeze_TS1", s_frz, ["TS1"]))
    # 5. Noise
    s_noise = test_clean.copy()
    s_noise["FS1_std"] += 3.0 * scales["FS1"]
    s_noise["FS1_mean"] += rng.normal(0, 1.5 * scales["FS1"], len(s_noise))
    scenarios.append(("sensor_noise_FS1", s_noise, ["FS1"]))
    # 6. Spikes (extreme max + std spike)
    s_spk = test_clean.copy()
    s_spk["PS1_max"] += 8.0 * scales["PS1"]
    s_spk["PS1_std"] += 3.0 * scales["PS1"]
    scenarios.append(("sensor_spikes_PS1", s_spk, ["PS1"]))
    # 7. Clipping / Saturation (PS1 clipped tightly around mean)
    s_clip = test_clean.copy()
    s_clip["PS1_max"] = s_clip["PS1_mean"] + 0.1 * scales["PS1"]
    s_clip["PS1_min"] = s_clip["PS1_mean"] - 0.1 * scales["PS1"]
    s_clip["PS1_std"] *= 0.10
    scenarios.append(("sensor_clipping_PS1", s_clip, ["PS1"]))
    # 8. Combined: Missing + Drift + Noise
    s_comb = _apply_mask_channels(test_clean, ["PS1"])
    s_comb["TS2_mean"] += 2.5 * scales["TS2"]
    s_comb["TS2_min"] += 2.0 * scales["TS2"]
    s_comb["TS2_max"] += 3.0 * scales["TS2"]
    s_comb["TS2_half_delta"] += 1.0 * scales["TS2"]
    s_comb["FS1_std"] += 3.0 * scales["FS1"]
    s_comb["FS1_mean"] += rng.normal(0, 1.5 * scales["FS1"], len(s_comb))
    scenarios.append(("combined_missing_drift_noise", s_comb, ["PS1", "TS2", "FS1"]))
    # 9. Correlated same-modality failure (PS1+PS2+PS3+PS4+PS5+PS6)
    scenarios.append(
        (
            "correlated_all_pressure_lost",
            _apply_mask_channels(test_clean, ["PS1", "PS2", "PS3", "PS4", "PS5", "PS6"]),
            ["PS1", "PS2", "PS3", "PS4", "PS5", "PS6"],
        )
    )
    # 10. Insufficient evidence (8 sensors missing)
    scenarios.append(
        (
            "insufficient_evidence_8_missing",
            _apply_mask_channels(
                test_clean, ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"]
            ),
            ["PS1", "PS2", "PS3", "TS1", "TS2", "FS1", "FS2", "VS1"],
        )
    )

    rows = []
    for name, s_df, f_chs in scenarios:
        res = ra_pipe.run(s_df, include_provenance=False)
        yt_m = np.zeros((len(s_df), len(PHYSICAL_CHANNELS)), dtype=np.int64)
        for j, ch in enumerate(PHYSICAL_CHANNELS):
            if ch in f_chs:
                yt_m[:, j] = 1
        pm = res.detector_masks[list(PHYSICAL_CHANNELS)].to_numpy(dtype=np.int64)
        rej = float(np.mean([(res.gate_decisions[c] == "REJECT").mean() for c in f_chs]))
        rows.append(
            {
                "scenario": name,
                "n": len(s_df),
                "fault_f1": float(f1_score(yt_m.ravel(), pm.ravel(), zero_division=0)),
                "recall": float(pm[yt_m == 1].mean()),
                "healthy_far": float(pm[yt_m == 0].mean()),
                "reject_rate": rej,
                "fused_nans": int(res.fused_means.isna().sum().sum()),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    t0 = time.perf_counter()
    df = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    clean_df = pd.read_csv(ROOT / "data" / "processed" / "cycle_features_14ch.csv")
    scales = json.loads((ROOT / "data" / "synthetic" / "channel_scales_train.json").read_text())
    episodes_df = pd.read_csv(ROOT / "data" / "synthetic" / "recovery_episodes.csv")

    train_df = df[df["split"] == "train"].copy()
    val_df = df[df["split"] == "val"].copy()
    test_df = df[df["split"] == "test"].copy()
    test_clean = test_df[test_df["fault_type"] == "healthy"].copy()
    clean_indexed = clean_df.set_index("cycle_index")

    ra_pipe = RAEGCRPipeline(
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
    ).fit(train_df, val_df, clean_df, calibrate_thresholds=True)

    trust_df = eval_trust_lifecycle(ra_pipe, episodes_df)
    trust_df.to_csv(OUT_DIR / "p26_trust_lifecycle.csv", index=False)

    acq_df = eval_evidence_acquisition(ra_pipe, test_clean, clean_indexed, scales)
    acq_df.to_csv(OUT_DIR / "p26_evidence_acquisition.csv", index=False)

    adv_df = eval_adversarial_benchmark(ra_pipe, test_clean, clean_indexed, scales)
    adv_df.to_csv(OUT_DIR / "p26_adversarial_benchmark.csv", index=False)

    # Verify forensic provenance on 5 sample rows
    res_5 = ra_pipe.run(test_df.iloc[:5], include_provenance=False)
    traces = build_forensic_decision_traces(test_df.iloc[:5], res_5)

    summary = {
        "runtime_sec": round(time.perf_counter() - t0, 2),
        "n_forensic_records_5_cycles": len(traces),
        "trust_lifecycle": trust_df.to_dict(orient="records"),
        "adversarial_summary": adv_df.to_dict(orient="records"),
    }
    (OUT_DIR / "p26_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(adv_df.to_string(index=False))


if __name__ == "__main__":
    main()
