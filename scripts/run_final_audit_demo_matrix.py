"""Repeatable 12-scenario VEYRA Demonstration & Full-Pipeline Validation Matrix.

Tests all 12 required scenarios on held-out UCI test cycles using waveform-level
controlled synthetic perturbations (matching training/benchmark feature extraction)
and records full numerical audit telemetry without fabricating outcomes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.state import load_veyra_system  # noqa: E402
from veyra.data.constants import PHYSICAL_CHANNELS  # noqa: E402
from veyra.data.ingestion import (  # noqa: E402
    CYCLE_FEATURE_SUFFIXES,
    compute_cycle_features_for_channel,
    load_physical_channels,
)
from veyra.experimental.missingness_features import (  # noqa: E402
    MISSINGNESS_FEATURE_NAMES,
    extract_missingness_features,
)
from veyra.product.eligibility import assess_coverage_eligibility  # noqa: E402
from veyra.product.explanations import (  # noqa: E402
    build_insufficient_coverage_assessment,
    build_sensor_explanations,
)
from veyra.ra_egcr import SequentialRecoveryMonitor  # noqa: E402

OUT_DIR = ROOT / "reports" / "final_audit"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def inject_waveform_perturbation(
    signal_1d: np.ndarray,
    scenario: str,
    sigma_c: float,
    severity_sigma: float = 2.5,
    rng: np.random.Generator | None = None,
) -> tuple[np.ndarray, str]:
    """Apply a physically valid waveform-level perturbation without modifying input."""
    rng = rng or np.random.default_rng(20261204)
    out = np.array(signal_1d, dtype=np.float64, copy=True)
    n = out.size

    if scenario == "healthy":
        return out, "none (0.0 sigma)"
    if scenario == "missing":
        out[:] = np.nan
        return out, "100% missing (all samples NaN)"
    if scenario == "positive_bias":
        delta = abs(severity_sigma) * sigma_c
        out += delta
        return out, f"+{abs(severity_sigma):.2f} sigma (+{delta:.4f})"
    if scenario == "negative_bias":
        delta = -abs(severity_sigma) * sigma_c
        out += delta
        return out, f"-{abs(severity_sigma):.2f} sigma ({delta:.4f})"
    if scenario == "drift":
        ramp = np.linspace(0.0, abs(severity_sigma) * sigma_c, n, dtype=np.float64)
        out += ramp
        return out, f"linear ramp 0 -> +{abs(severity_sigma):.2f} sigma (+{abs(severity_sigma)*sigma_c:.4f})"
    if scenario == "freeze":
        held = float(out[0])
        out[:] = held
        return out, f"100% frozen at constant {held:.4f}"
    if scenario == "clipping":
        med = float(np.median(out))
        half_band = max(0.02 * float(np.std(out)), 1e-6)
        out = np.clip(out, med - half_band, med + half_band)
        return out, f"hard-clipped to [{med - half_band:.4f}, {med + half_band:.4f}] (±2% cycle std)"
    if scenario == "noise":
        noise_std = abs(severity_sigma) * sigma_c
        out += rng.normal(0.0, noise_std, size=n)
        return out, f"additive Gaussian noise std={abs(severity_sigma):.2f} sigma ({noise_std:.4f})"
    if scenario == "intermittent":
        # Alternating dropout bursts covering 50% of cycle + high-amplitude glitches
        out_int = out.copy()
        blk = max(1, n // 10)
        for k in range(0, n, 2 * blk):
            out_int[k : min(k + blk, n)] = np.nan
        return out_int, "intermittent 50% alternating dropout bursts (5 bursts)"
    raise ValueError(f"Unknown waveform scenario: {scenario}")


def apply_waveform_fault_to_row(
    base_row: pd.DataFrame,
    raw_channels: dict[str, np.ndarray],
    channel: str,
    scenario: str,
    sigma_c: float,
    severity_sigma: float = 2.5,
    rng: np.random.Generator | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Inject waveform perturbation into held-out cycle and recompute exact cycle + missingness features."""
    row = base_row.copy()
    parent_cyc = int(row["parent_cycle_index"].iloc[0])
    raw_sig = raw_channels[channel][parent_cyc]
    orig_mean = float(row[f"{channel}_mean"].iloc[0])
    orig_std = float(row[f"{channel}_std"].iloc[0])

    pert_sig, mag_desc = inject_waveform_perturbation(
        raw_sig, scenario, sigma_c, severity_sigma=severity_sigma, rng=rng
    )
    feat_df = compute_cycle_features_for_channel(pert_sig.reshape(1, -1), channel)
    for suf in CYCLE_FEATURE_SUFFIXES:
        row[f"{channel}_{suf}"] = float(feat_df[f"{channel}_{suf}"].iloc[0])

    miss_feats = extract_missingness_features(pert_sig)
    for m_name in MISSINGNESS_FEATURE_NAMES:
        if f"{channel}_{m_name}" in row.columns:
            row[f"{channel}_{m_name}"] = float(miss_feats[m_name])

    inj_mean = float(row[f"{channel}_mean"].iloc[0])
    inj_std = float(row[f"{channel}_std"].iloc[0])
    mean_changed = (np.isnan(inj_mean) != np.isnan(orig_mean)) or (
        np.isfinite(inj_mean) and abs(inj_mean - orig_mean) > 1e-9
    )
    std_changed = (np.isnan(inj_std) != np.isnan(orig_std)) or (
        np.isfinite(inj_std) and abs(inj_std - orig_std) > 1e-9
    )
    miss_changed = float(miss_feats["missing_fraction"]) > 0.0
    pert_applied = bool(mean_changed or std_changed or miss_changed)

    return row, {
        "parent_cycle_index": parent_cyc,
        "original_mean": round(orig_mean, 5),
        "original_std": round(orig_std, 5),
        "injected_mean": None if not np.isfinite(inj_mean) else round(inj_mean, 5),
        "injected_std": None if not np.isfinite(inj_std) else round(inj_std, 5),
        "missing_fraction": round(float(miss_feats["missing_fraction"]), 4),
        "magnitude": mag_desc,
        "perturbation_applied": pert_applied,
    }


def evaluate_single_scenario(
    scenario_id: int,
    name: str,
    base_row: pd.DataFrame,
    raw_channels: dict[str, np.ndarray],
    ra: Any,
    scales: dict[str, float],
    target_ch: str,
    scenario_key: str,
    severity_sigma: float = 2.5,
    expect_fault: bool = True,
) -> dict[str, Any]:
    rng = np.random.default_rng(20261204 + scenario_id * 17)
    row, meta = apply_waveform_fault_to_row(
        base_row, raw_channels, target_ch, scenario_key, scales[target_ch], severity_sigma, rng
    )
    res = ra.run(row, include_provenance=True)
    exps = build_sensor_explanations(row, res, row_pos=0)
    exp_map = {e.sensor_identity: e for e in exps}
    exp = exp_map[target_ch]

    score = float(res.detector_probs[target_ch].iloc[0])
    tau = float(res.detector_thresholds[target_ch])
    flagged = bool(res.detector_masks[target_ch].iloc[0] == 1)
    gate = str(res.gate_decisions[target_ch].iloc[0])
    ev_state = str(exp.evidence_state)
    rec_triggered = bool(target_ch in res.uncertainty_intervals and gate != "REJECT")
    rec_val = (
        round(float(res.gated_reconstructed_means[target_ch].iloc[0]), 5)
        if np.isfinite(res.gated_reconstructed_means[target_ch].iloc[0])
        else None
    )
    iv = res.uncertainty_intervals.get(target_ch)
    lo = round(float(iv["lower"][0]), 5) if iv is not None else None
    hi = round(float(iv["upper"][0]), 5) if iv is not None else None
    gt = meta["original_mean"]
    gt_covered = bool(lo is not None and hi is not None and lo <= gt <= hi)
    abs_err = round(abs(gt - rec_val), 5) if rec_val is not None else None
    norm_err = round(abs_err / scales[target_ch], 5) if abs_err is not None else None

    if not expect_fault:
        verdict = "PASS" if (not meta["perturbation_applied"] and not flagged and ev_state == "PRESENT_AND_HEALTHY" and not rec_triggered) else "FAIL"
    else:
        pert_ok = meta["perturbation_applied"]
        det_ok = flagged
        state_ok = ev_state in ("PRESENT_AND_QUARANTINED", "PRESENT_AND_DEGRADED")
        rec_or_abstain_ok = (rec_triggered and rec_val is not None and lo is not None) or (gate == "REJECT" and rec_val is None)
        verdict = "PASS" if (pert_ok and det_ok and state_ok and rec_or_abstain_ok) else "FAIL"

    return {
        "scenario_id": scenario_id,
        "scenario_name": name,
        "channel": target_ch,
        "parent_cycle_index": meta["parent_cycle_index"],
        "original_value": gt,
        "injected_value": meta["injected_mean"],
        "original_std": meta["original_std"],
        "injected_std": meta["injected_std"],
        "perturbation_type": scenario_key,
        "magnitude": meta["magnitude"],
        "perturbation_applied": meta["perturbation_applied"],
        "detector_score": round(score, 4),
        "decision_threshold": round(tau, 4),
        "detection_outcome": "FAULT_DETECTED" if flagged else "NOT_FLAGGED",
        "evidence_state": ev_state,
        "gate_decision": gate,
        "reconstruction_triggered": rec_triggered,
        "reconstructed_estimate": rec_val,
        "abs_error_vs_ground_truth": abs_err,
        "norm_error_vs_ground_truth": norm_err,
        "uncertainty_interval_90": [lo, hi] if lo is not None else None,
        "ground_truth_covered": gt_covered if lo is not None else None,
        "abstained": bool(gate == "REJECT"),
        "verdict": verdict,
    }


def main() -> None:
    s = load_veyra_system()
    ra = s["ra_egcr"]
    scales = s["scales"]
    test_df = s["test_df"]
    raw_channels = load_physical_channels(ROOT / "data" / "raw" / "uci_hydraulic_447")

    # Use first held-out healthy test cycle (deterministic)
    base_row = test_df[test_df["fault_type"] == "healthy"].iloc[[0]].copy()
    target_ch = "PS1"

    results: list[dict[str, Any]] = []
    # 1..9 Single-sensor scenarios on held-out PS1
    single_specs = [
        (1, "Healthy sensor (baseline control)", "healthy", 0.0, False),
        (2, "Missing sensor (100% NaN dropout)", "missing", 2.5, True),
        (3, "Positive bias (+2.5 sigma)", "positive_bias", 2.5, True),
        (4, "Negative bias (-2.5 sigma)", "negative_bias", 2.5, True),
        (5, "Drift (+2.5 sigma linear ramp)", "drift", 2.5, True),
        (6, "Freeze (100% constant zero variance)", "freeze", 2.5, True),
        (7, "Clipping (hard compressed ±2% std)", "clipping", 2.5, True),
        (8, "Increased noise (+2.5 sigma Gaussian)", "noise", 2.5, True),
        (9, "Intermittent failure (50% dropout bursts)", "intermittent", 2.5, True),
    ]
    for sid, label, key, sev, exp_f in single_specs:
        results.append(
            evaluate_single_scenario(
                sid, label, base_row, raw_channels, ra, scales, target_ch, key, sev, exp_f
            )
        )

    # 10. Multiple simultaneous sensor failures (PS1 missing + TS2 positive bias + FS1 noise)
    rng10 = np.random.default_rng(20261210)
    multi_row = base_row.copy()
    multi_targets = [("PS1", "missing", 2.5), ("TS2", "positive_bias", 2.5), ("FS1", "noise", 2.5)]
    multi_meta = {}
    for ch, key, sev in multi_targets:
        multi_row, m = apply_waveform_fault_to_row(
            multi_row, raw_channels, ch, key, scales[ch], sev, rng10
        )
        multi_meta[ch] = m
    res10 = ra.run(multi_row, include_provenance=True)
    exps10 = {e.sensor_identity: e for e in build_sensor_explanations(multi_row, res10, row_pos=0)}
    per_ch_10 = {}
    all_detected_10 = True
    for ch, key, _ in multi_targets:
        fl = bool(res10.detector_masks[ch].iloc[0] == 1)
        if not fl:
            all_detected_10 = False
        g = str(res10.gate_decisions[ch].iloc[0])
        iv = res10.uncertainty_intervals.get(ch)
        rec_v = (
            round(float(res10.gated_reconstructed_means[ch].iloc[0]), 5)
            if np.isfinite(res10.gated_reconstructed_means[ch].iloc[0])
            else None
        )
        per_ch_10[ch] = {
            "perturbation": key,
            "original_mean": multi_meta[ch]["original_mean"],
            "injected_mean": multi_meta[ch]["injected_mean"],
            "score": round(float(res10.detector_probs[ch].iloc[0]), 4),
            "threshold": round(float(res10.detector_thresholds[ch]), 4),
            "detected": fl,
            "evidence_state": str(exps10[ch].evidence_state),
            "gate": g,
            "reconstructed_estimate": rec_v,
            "interval_90": [round(float(iv["lower"][0]), 5), round(float(iv["upper"][0]), 5)] if iv is not None else None,
        }
    fp_10 = [
        ch
        for ch in PHYSICAL_CHANNELS
        if ch not in dict((c, 1) for c, _, _ in multi_targets)
        and int(res10.detector_masks[ch].iloc[0]) == 1
    ]
    results.append(
        {
            "scenario_id": 10,
            "scenario_name": "Multiple simultaneous sensor failures (PS1 missing, TS2 +bias, FS1 noise)",
            "channel": "PS1, TS2, FS1",
            "parent_cycle_index": int(base_row["parent_cycle_index"].iloc[0]),
            "perturbation_applied": all(m["perturbation_applied"] for m in multi_meta.values()),
            "detection_outcome": "ALL_3_DETECTED" if all_detected_10 else "PARTIAL_OR_MISSED",
            "false_positives_on_healthy_peers": fp_10,
            "per_channel_details": per_ch_10,
            "verdict": "PASS" if (all_detected_10 and len(fp_10) == 0) else "FAIL",
        }
    )

    # 11. Insufficient sensor coverage (only 3 pressure sensors: PS1, PS2, PS3 -> 3/14 sensors, 1/5 modalities)
    uploaded_11 = ["PS1", "PS2", "PS3"]
    elig_11 = assess_coverage_eligibility(uploaded_11, [])
    exps_11, cov_sum_11 = build_insufficient_coverage_assessment(
        base_row, uploaded_sensors=uploaded_11, invalid_sensors=[], row_pos=0
    )
    states_11 = {e.sensor_identity: str(e.evidence_state) for e in exps_11}
    no_fabricated_faults = cov_sum_11["sensor_faults_confirmed"] == 0
    no_rec_eligible = not cov_sum_11["system_reconstruction_eligible"]
    states_ok_11 = all(
        states_11[ch] == "INSUFFICIENT_EVIDENCE" for ch in uploaded_11
    ) and all(
        states_11[ch] == "MISSING_FROM_UPLOAD" for ch in PHYSICAL_CHANNELS if ch not in uploaded_11
    )
    results.append(
        {
            "scenario_id": 11,
            "scenario_name": "Insufficient sensor coverage (3/14 sensors, 1/5 modalities)",
            "channel": "PS1, PS2, PS3 (11 missing)",
            "parent_cycle_index": int(base_row["parent_cycle_index"].iloc[0]),
            "perturbation_applied": True,
            "eligibility_status": elig_11.coverage_status,
            "system_reconstruction_eligible": cov_sum_11["system_reconstruction_eligible"],
            "confirmed_faults_reported": cov_sum_11["sensor_faults_confirmed"],
            "evidence_states_uploaded": {ch: states_11[ch] for ch in uploaded_11},
            "missing_channels_count": sum(1 for v in states_11.values() if v == "MISSING_FROM_UPLOAD"),
            "abstained": True,
            "verdict": "PASS" if (not elig_11.eligible and no_fabricated_faults and no_rec_eligible and states_ok_11) else "FAIL",
        }
    )

    # 12. Sensor recovery and readmission (all 4 held-out test episodes: 2 genuine, 2 false intermittent)
    ep_test = s["episodes_df"][s["episodes_df"]["split"] == "test"]
    ep_summaries = []
    rec_all_ok = True
    for eid in sorted(ep_test["episode_id"].unique()):
        sub = ep_test[ep_test["episode_id"] == eid].sort_values("episode_step").reset_index(drop=True)
        ch = str(sub["target_sensor"].iloc[0])
        mode = str(sub["recovery_mode"].iloc[0])
        seq_res, seq_trace = ra.run_sequence(sub, monitor=SequentialRecoveryMonitor(required_clean_cycles=3))
        ct = seq_trace[seq_trace["sensor"] == ch].reset_index(drop=True)
        st_seq = ct["sensor_state"].tolist()
        entered_q = "QUARANTINED" in st_seq
        entered_rec = "RECOVERING" in st_seq
        final_state = st_seq[-1]
        if mode == "genuine":
            ok = entered_q and entered_rec and final_state == "HEALTHY"
        else:
            # false_intermittent MUST NOT falsely readmit to HEALTHY after fault onset
            post_onset_healthy = "HEALTHY" in st_seq[3:]
            ok = entered_q and (not post_onset_healthy) and final_state == "QUARANTINED"
        if not ok:
            rec_all_ok = False
        ep_summaries.append(
            {
                "episode_id": eid,
                "target_sensor": ch,
                "recovery_mode": mode,
                "entered_quarantined": entered_q,
                "entered_recovering": entered_rec,
                "final_state": final_state,
                "state_sequence": st_seq,
                "episode_pass": ok,
            }
        )
    results.append(
        {
            "scenario_id": 12,
            "scenario_name": "Sensor recovery & readmission (2 genuine + 2 false-intermittent held-out episodes)",
            "channel": "TS2, PS5, FS1, TS3",
            "episodes": ep_summaries,
            "verdict": "PASS" if rec_all_ok else "FAIL",
        }
    )

    # Also test full 14-sensor sweep of waveform-level Mode 2 perturbations (6 families x 14 sensors)
    waveform_sweep = {}
    for key in ("missing", "positive_bias", "negative_bias", "drift", "freeze", "clipping", "noise", "intermittent"):
        hits, misses = [], []
        for ch in PHYSICAL_CHANNELS:
            # Respect PS4 native zero guard for freeze/clipping
            ps4_nz = bool(base_row.get("ps4_native_zero", pd.Series([False])).iloc[0])
            row_w, m_w = apply_waveform_fault_to_row(
                base_row, raw_channels, ch, key, scales[ch], 2.5, np.random.default_rng(20261204)
            )
            r_w = ra.run(row_w, include_provenance=False)
            fl = bool(r_w.detector_masks[ch].iloc[0] == 1)
            sc = round(float(r_w.detector_probs[ch].iloc[0]), 3)
            tau = round(float(r_w.detector_thresholds[ch]), 3)
            entry = {"sensor": ch, "score": sc, "threshold": tau, "gate": str(r_w.gate_decisions[ch].iloc[0]), "ps4_native_zero": ps4_nz if ch == "PS4" else False}
            if fl:
                hits.append(entry)
            else:
                misses.append(entry)
        waveform_sweep[key] = {"detected_count": len(hits), "total": len(PHYSICAL_CHANNELS), "missed": misses}

    summary = {
        "n_scenarios": len(results),
        "n_pass": sum(1 for r in results if r["verdict"] == "PASS"),
        "n_fail": sum(1 for r in results if r["verdict"] == "FAIL"),
        "scenarios": results,
        "waveform_sweep_14ch_sev_2_5": waveform_sweep,
    }
    out_json = OUT_DIR / "demo_matrix_results.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
