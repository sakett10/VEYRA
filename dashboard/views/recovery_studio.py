"""Page 3 — Recovery Studio: STEP A–E live failure injection, EvidenceGate (ACCEPT & REJECT), reconstruction & audit."""

from __future__ import annotations

import html
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from dashboard.charts import (
    plot_fault_and_recovery_timeline,
    plot_observed_vs_reconstructed,
    plot_original_timeseries,
    plot_reconstruction_error_over_time,
    plot_waveform_comparison,
)
from dashboard.state import ensure_adaptive_calibrated
from dashboard.theme import (
    execution_state_badge,
    provenance_badge,
    render_kpi_grid,
    status_pill,
)
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES, compute_cycle_features_for_channel
from veyra.experimental.missingness_features import (
    MISSINGNESS_FEATURE_NAMES,
    extract_missingness_features,
)
from veyra.models.reconstruction import mask_faulty_channels
from veyra.product.explanations import build_sensor_explanations
from veyra.ra_egcr import SequentialRecoveryMonitor

RAW_EXTRACTED_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "uci_hydraulic_447" / "extracted"

WALKTHROUGH_PREFIX_LEN: dict[int, int] = {
    1: 3,
    2: 4,
    3: 5,
    4: 6,
    5: 7,
    6: 8,
    7: 9,
    8: 10,
    9: 12,
    10: 16,
}

DEMO_FAULT_FAMILIES: tuple[str, ...] = (
    "Missing",
    "Positive Bias (+sigma)",
    "Negative Bias (-sigma)",
    "Drift (+sigma)",
    "Noise (+sigma)",
    "Freeze (zero variance)",
    "Clipping (compressed)",
    "Intermittent (dropout bursts)",
)


@st.cache_data(show_spinner=False)
def load_single_raw_cycle_waveform(channel: str, parent_cycle_index: int) -> np.ndarray | None:
    """Read a single held-out raw cycle line from UCI extracted text file without loading full file."""
    path = RAW_EXTRACTED_DIR / f"{channel}.txt"
    if not path.exists() or parent_cycle_index < 0:
        return None
    with path.open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh):
            if idx == parent_cycle_index:
                vals = np.fromstring(line.strip(), sep="\t", dtype=np.float64)
                return vals if vals.size > 0 else None
    return None


def apply_controlled_demo_fault(
    base_row: pd.DataFrame,
    channel: str,
    fault_family: str,
    severity_sigma: float,
    channel_scale: float,
    *,
    raw_waveform: np.ndarray | None = None,
    seed: int = 20261204,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Inject a physically consistent synthetic fault into a held-out test cycle row."""
    row = base_row.copy()
    orig_mean = float(row[f"{channel}_mean"].iloc[0])
    orig_std = float(row[f"{channel}_std"].iloc[0])
    rng = np.random.default_rng(seed)

    if raw_waveform is None and "parent_cycle_index" in row.columns:
        raw_waveform = load_single_raw_cycle_waveform(channel, int(row["parent_cycle_index"].iloc[0]))

    used_waveform = raw_waveform is not None and raw_waveform.size > 0
    orig_sig_copy: np.ndarray | None = None
    corr_sig_copy: np.ndarray | None = None

    if used_waveform:
        orig_sig_copy = np.array(raw_waveform, dtype=np.float64, copy=True)
        sig = np.array(raw_waveform, dtype=np.float64, copy=True)
        n = sig.size
        if fault_family == "Missing":
            sig[:] = np.nan
            desc = "100% waveform missing (all samples NaN)"
        elif fault_family == "Positive Bias (+sigma)":
            delta = abs(severity_sigma) * channel_scale
            sig += delta
            desc = f"waveform +{abs(severity_sigma):.2f} sigma (+{delta:.3f})"
        elif fault_family == "Negative Bias (-sigma)":
            delta = -abs(severity_sigma) * channel_scale
            sig += delta
            desc = f"waveform -{abs(severity_sigma):.2f} sigma ({delta:.3f})"
        elif fault_family == "Drift (+sigma)":
            ramp = np.linspace(0.0, abs(severity_sigma) * channel_scale, n, dtype=np.float64)
            sig += ramp
            desc = f"waveform linear ramp 0 -> +{abs(severity_sigma):.2f} sigma"
        elif fault_family == "Noise (+sigma)":
            n_std = abs(severity_sigma) * channel_scale
            sig += rng.normal(0.0, n_std, size=n)
            desc = f"waveform Gaussian noise std={abs(severity_sigma):.2f} sigma ({n_std:.3f})"
        elif fault_family == "Freeze (zero variance)":
            held = float(sig[0])
            sig[:] = held
            desc = f"waveform frozen at constant {held:.3f}"
        elif fault_family == "Clipping (compressed)":
            med = float(np.median(sig))
            half_band = max(0.02 * float(np.std(sig)), 1e-6)
            sig = np.clip(sig, med - half_band, med + half_band)
            desc = f"waveform hard-clipped to [{med - half_band:.3f}, {med + half_band:.3f}]"
        else:
            blk = max(1, n // 10)
            for k in range(0, n, 2 * blk):
                sig[k : min(k + blk, n)] = np.nan
            desc = "waveform intermittent 50% alternating dropout bursts"

        corr_sig_copy = sig
        with np.errstate(all="ignore"):
            feat_df = compute_cycle_features_for_channel(sig.reshape(1, -1), channel)
        for suf in CYCLE_FEATURE_SUFFIXES:
            row[f"{channel}_{suf}"] = float(feat_df[f"{channel}_{suf}"].iloc[0])
        miss_feats = extract_missingness_features(sig)
        for m_name in MISSINGNESS_FEATURE_NAMES:
            if f"{channel}_{m_name}" in row.columns:
                row[f"{channel}_{m_name}"] = float(miss_feats[m_name])
    else:
        if fault_family == "Missing":
            for suf in CYCLE_FEATURE_SUFFIXES:
                row[f"{channel}_{suf}"] = np.nan
            for m_name in MISSINGNESS_FEATURE_NAMES:
                if f"{channel}_{m_name}" in row.columns:
                    row[f"{channel}_{m_name}"] = 1.0
            desc = "feature-space 100% missing"
        elif fault_family in ("Positive Bias (+sigma)", "Negative Bias (-sigma)"):
            sign = 1.0 if fault_family.startswith("Positive") else -1.0
            delta = sign * abs(severity_sigma) * channel_scale
            for s_key in ("mean", "min", "max"):
                row[f"{channel}_{s_key}"] = float(row[f"{channel}_{s_key}"].iloc[0]) + delta
            desc = f"feature-space bias {delta:+.3f}"
        elif fault_family == "Drift (+sigma)":
            delta = abs(severity_sigma) * channel_scale
            row[f"{channel}_mean"] = orig_mean + 0.5 * delta
            row[f"{channel}_max"] = float(row[f"{channel}_max"].iloc[0]) + delta
            row[f"{channel}_half_delta"] = float(row[f"{channel}_half_delta"].iloc[0]) + 0.5 * delta
            row[f"{channel}_std"] = float(np.hypot(orig_std, delta / np.sqrt(12.0)))
            desc = f"feature-space linear drift +{delta:.3f}"
        elif fault_family == "Noise (+sigma)":
            n_std = abs(severity_sigma) * channel_scale
            row[f"{channel}_std"] = float(np.hypot(orig_std, n_std))
            row[f"{channel}_diff1_std"] = float(
                np.hypot(float(row[f"{channel}_diff1_std"].iloc[0]), np.sqrt(2.0) * n_std)
            )
            row[f"{channel}_iqr"] = float(row[f"{channel}_iqr"].iloc[0]) + 1.349 * n_std
            row[f"{channel}_min"] = float(row[f"{channel}_min"].iloc[0]) - 2.5 * n_std
            row[f"{channel}_max"] = float(row[f"{channel}_max"].iloc[0]) + 2.5 * n_std
            desc = f"feature-space Gaussian noise +{n_std:.3f}"
        elif fault_family == "Freeze (zero variance)":
            row[f"{channel}_std"] = 0.0
            row[f"{channel}_diff1_std"] = 0.0
            row[f"{channel}_iqr"] = 0.0
            row[f"{channel}_half_delta"] = 0.0
            row[f"{channel}_min"] = orig_mean
            row[f"{channel}_max"] = orig_mean
            desc = f"feature-space frozen at {orig_mean:.3f}"
        elif fault_family == "Clipping (compressed)":
            band = max(0.02 * orig_std, 1e-6)
            row[f"{channel}_std"] = 0.02 * orig_std
            row[f"{channel}_diff1_std"] = 0.02 * float(row[f"{channel}_diff1_std"].iloc[0])
            row[f"{channel}_iqr"] = 0.02 * float(row[f"{channel}_iqr"].iloc[0])
            row[f"{channel}_half_delta"] = 0.02 * float(row[f"{channel}_half_delta"].iloc[0])
            row[f"{channel}_min"] = orig_mean - band
            row[f"{channel}_max"] = orig_mean + band
            desc = f"feature-space hard-clipped ±{band:.4f}"
        else:
            for m_name in MISSINGNESS_FEATURE_NAMES:
                if f"{channel}_{m_name}" in row.columns:
                    row[f"{channel}_{m_name}"] = 0.5 if m_name != "longest_missing_run_fraction" else 0.1
            desc = "feature-space 50% intermittent dropout"

    inj_mean = float(row[f"{channel}_mean"].iloc[0])
    inj_std = float(row[f"{channel}_std"].iloc[0])
    return row, {
        "used_raw_waveform": used_waveform,
        "description": desc,
        "original_mean": orig_mean,
        "original_std": orig_std,
        "injected_mean": inj_mean if np.isfinite(inj_mean) else None,
        "injected_std": inj_std if np.isfinite(inj_std) else None,
        "original_waveform": orig_sig_copy,
        "corrupted_waveform": corr_sig_copy,
    }


def render_recovery_studio(system: dict[str, Any]) -> None:
    st.markdown(
        '<div class="veyra-surface">'
        '<div class="veyra-kicker">FLAGSHIP DEMONSTRATION WORKSPACE &bull; STEP A TO STEP E</div>'
        '<h1 style="margin:0 0 6px 0; font-size:1.68rem; font-weight:700;">Recovery Studio</h1>'
        f'<p class="veyra-muted" style="margin:0;">{status_pill("SYNTHETIC FAULT INJECTION DEMONSTRATION", "warn")} '
        " &nbsp; Interactive raw-waveform perturbation on held-out UCI test cycle <code>384</code>, live RA-EGCR pipeline "
        "execution (permitting or rejecting inference cleanly), and sequential recovery validation.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    preset = st.radio(
        "Studio Configuration Mode",
        (
            "Interactive Fault & Reconstruction Scenario",
            "Deterministic 3-Min Demo (PS1 Missing -> Permitted)",
            "Severe Multi-Sensor Outage (Trigger EvidenceGate REJECT)",
        ),
        horizontal=True,
        key="rs_preset_mode",
    )

    base_row = system["test_df"][system["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()
    is_outage_reject_mode = preset.startswith("Severe Multi-Sensor Outage")

    # STEP A & STEP B
    st.subheader("STEP A — Sensor Selection & Original Baseline")
    if is_outage_reject_mode:
        lab_ch = "PS1"
        lab_fault = "Missing"
        lab_sev = 2.5
        peer_outage_chs = ["PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1"]
        st.warning(
            "**Outage Simulation Active (`8/14` channels dropped):** Primary sensor `PS1` AND 7 peer channels "
            "(`PS2, PS3, PS4, PS5, PS6, EPS1, FS1`) are degraded/missing simultaneously to verify **honest `EvidenceGate = REJECT` abstention**."
        )
    elif preset.startswith("Deterministic"):
        lab_ch = "PS1"
        lab_fault = "Missing"
        lab_sev = 2.5
        peer_outage_chs = []
        st.info("Deterministic 3-minute hackathon scenario locked: **`PS1`** | **`Missing`** | **`2.50 sigma`**.")
    else:
        c_a, c_b, c_c = st.columns(3)
        lab_ch = c_a.selectbox("STEP A: Target physical sensor", list(PHYSICAL_CHANNELS), key="sim_ch")
        lab_fault = c_b.selectbox("STEP B: Controlled fault scenario", list(DEMO_FAULT_FAMILIES), key="sim_fault")
        lab_sev = c_c.slider("Fault severity (train sigma)", 1.0, 5.0, 2.5, 0.5, key="sim_sev")
        peer_outage_chs = []

    st.subheader("STEP B — Apply Controlled Fault to Raw UCI Waveform")
    pert_row, pert_meta = apply_controlled_demo_fault(
        base_row,
        lab_ch,
        lab_fault,
        lab_sev,
        float(system["scales"][lab_ch]),
    )
    for pch in peer_outage_chs:
        pert_row, _ = apply_controlled_demo_fault(
            pert_row,
            pch,
            "Missing",
            2.5,
            float(system["scales"][pch]),
            raw_waveform=np.full(10, np.nan),
        )

    orig_val = pert_meta["original_mean"]
    corr_val = pert_meta["injected_mean"]
    src_mode_txt = "raw UCI waveform" if pert_meta["used_raw_waveform"] else "feature fallback"
    st.caption(
        f"Original `{lab_ch}` cycle mean: `{orig_val:.3f}`, std: `{pert_meta['original_std']:.4f}` | "
        f"Source: **{src_mode_txt}** ({pert_meta['description']})"
        + (f" + 7 peer outages ({', '.join(peer_outage_chs)})" if peer_outage_chs else "")
    )
    if pert_meta["original_waveform"] is not None and pert_meta["corrupted_waveform"] is not None:
        st.plotly_chart(
            plot_waveform_comparison(
                pert_meta["original_waveform"],
                pert_meta["corrupted_waveform"],
                lab_ch,
                lab_fault if not is_outage_reject_mode else "8-Sensor Outage",
            ),
            use_container_width=True,
        )

    # STEP C: Live Execution
    st.subheader("STEP C — Live Pipeline Execution Lifecycle")
    t0 = time.perf_counter()
    try:
        lab_res = system["ra_egcr"].run(pert_row, include_provenance=True)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        lab_exps = {e.sensor_identity: e for e in build_sensor_explanations(pert_row, lab_res, row_pos=0)}
        lab_exp = lab_exps[lab_ch]
        gate_dec = str(lab_res.gate_decisions[lab_ch].iloc[0])
        exec_status = "Rejected" if gate_dec == "REJECT" else "Completed"
    except Exception as exc:
        st.markdown(f"{execution_state_badge('Failed')}", unsafe_allow_html=True)
        st.error(f"Pipeline execution failed: {type(exc).__name__}: {exc}")
        return

    det_score = float(lab_res.detector_probs[lab_ch].iloc[0])
    det_thresh = float(lab_res.detector_thresholds[lab_ch])
    is_flagged = bool(int(lab_res.detector_masks[lab_ch].iloc[0]) == 1)
    ev_state = str(lab_exp.evidence_state)
    rel_score = float(lab_res.reliability_scores[lab_ch].iloc[0])
    lab_masked = mask_faulty_channels(pert_row, lab_res.detector_masks)
    n_neigh, n_same, _ = system["ra_egcr"]._donor_counts(lab_res.detector_masks, lab_ch)

    st.markdown(
        f'<div class="veyra-muted-box">{execution_state_badge(exec_status)} &nbsp; '
        f'<b>Runtime:</b> <code>{elapsed_ms:.1f} ms</code> &bull; '
        f'<b>Stages Executed:</b> Prep -> Raw Feature Recompute -> 182-Feat Detection -> '
        f'Reliability -> Cross-Modal Donors ({int(n_neigh[0])}/13) -> EvidenceGate ({gate_dec}) -> '
        f'{"Withheld (Abstained)" if gate_dec == "REJECT" else "Conformal Interval"} -> Provenance'
        f'</div>',
        unsafe_allow_html=True,
    )

    # STEP D: Results
    st.subheader("STEP D — Detection, EvidenceGate, Reconstruction & Uncertainty Results")
    render_kpi_grid(
        [
            {"label": "Original Signal Mean", "value": f"{orig_val:.3f} {lab_exp.unit}"},
            {
                "label": "Injected Signal Mean",
                "value": f"{corr_val:.3f} {lab_exp.unit}" if corr_val is not None else "NaN (Missing)",
                "tone": "warn",
            },
            {
                "label": "Detector Score / tau_c",
                "value": f"{det_score:.3f} / {det_thresh:.2f}",
                "sub": f"Detected: {'YES' if is_flagged else 'NO'} | Rel: {rel_score:.3f}",
                "tone": "fail" if is_flagged else ("warn" if ev_state == "PRESENT_AND_SUSPECT" else "pass"),
            },
            {
                "label": "Evidence State & Gate",
                "value": gate_dec,
                "sub": ev_state,
                "tone": "fail" if gate_dec == "REJECT" else ("warn" if gate_dec == "DEGRADED" else "pass"),
            },
        ],
        min_card_px=195,
    )

    if not is_flagged or lab_ch not in lab_res.uncertainty_intervals:
        ps4_note = ""
        if (
            lab_ch == "PS4"
            and bool(base_row.get("ps4_native_zero", pd.Series([False])).iloc[0])
            and lab_fault in ("Freeze (zero variance)", "Clipping (compressed)")
        ):
            ps4_note = " Note: PS4 is natively all-zero/idle on held-out cycle 384 and intentionally guarded against zero-variance false alarms."
        st.markdown(
            f'<div class="veyra-muted-box">{status_pill("RECONSTRUCTION NOT TRIGGERED", "muted")} '
            f'<p style="margin:6px 0 0 0;"><code>{lab_ch}</code> scored below calibrated threshold '
            f"(<code>{det_score:.3f}</code> &lt; <code>{det_thresh:.2f}</code>). Raw observation retained; no reconstruction needed.{ps4_note}</p></div>",
            unsafe_allow_html=True,
        )
        obs_cov_kind = "OBSERVED"
        rec_cov_txt = "Not triggered (observed signal retained)"
    else:
        iv = lab_res.uncertainty_intervals[lab_ch]
        lo_v, hi_v = float(iv["lower"][0]), float(iv["upper"][0])
        hw_v = float(iv["half_width"][0])
        covered_txt = "Covered" if lo_v <= orig_val <= hi_v else "Outside interval"

        if gate_dec == "REJECT":
            st.markdown(
                f'<div class="veyra-surface">{status_pill("EVIDENCE GATE: REJECT — ABSTAINED", "fail")} &nbsp; '
                f'{provenance_badge("REJECTED")}'
                f'<p style="margin:8px 0 0 0;"><b>Reconstruction refused safely.</b> '
                f"EvidenceGate issued <code>REJECT</code> for <code>{lab_ch}</code> "
                f"({lab_exp.abstention_reason or 'insufficient healthy cross-modal donors / excessive interval width'}). "
                f"VEYRA withholds inferred estimates rather than fabricating unsafe values.</p></div>",
                unsafe_allow_html=True,
            )
            obs_cov_kind = "REJECTED"
            rec_cov_txt = f"REJECTED ({lab_exp.abstention_reason or 'Insufficient peers'})"
        else:
            rec_v = float(lab_res.gated_reconstructed_means[lab_ch].iloc[0])
            abs_err = abs(orig_val - rec_v)
            gate_tone = "pass" if gate_dec == "ACCEPT" else "warn"
            st.markdown(
                f'<div class="veyra-surface">{status_pill(f"EVIDENCE GATE: {gate_dec} — RECONSTRUCTION PERMITTED", gate_tone)} &nbsp; '
                f'{provenance_badge("RECONSTRUCTED")}</div>',
                unsafe_allow_html=True,
            )
            render_kpi_grid(
                [
                    {"label": "Reconstructed Estimate", "value": f"{rec_v:.3f} {lab_exp.unit}", "sub": f"|Error| vs withheld truth: {abs_err:.4f} {lab_exp.unit}", "tone": "info"},
                    {"label": "90% Conformal Interval", "value": f"[{lo_v:.3f}, {hi_v:.3f}]", "sub": f"Half-width +/- {hw_v:.3f} ({covered_txt})", "tone": "pass" if covered_txt == "Covered" else "warn"},
                    {"label": "Gate & Provenance", "value": f"{gate_dec} / INFERRED", "sub": f"Healthy donor peers: {int(n_neigh[0])}/13", "tone": gate_tone},
                ],
                min_card_px=210,
            )
            ensure_adaptive_calibrated(system)
            ad = system["adaptive"].predict_and_select(
                lab_masked,
                lab_ch,
                regime_id=lab_res.regime_predictions["regime_id"].to_numpy(),
                regime_uncertain=lab_res.regime_predictions["regime_uncertain"].to_numpy(),
                n_healthy_same_modality=n_same,
                half_width=iv["half_width"],
                channel_scale=system["scales"][lab_ch],
                sparse_fallback=iv["sparse_fallback"],
            )
            rec_acq = system["acq"].recommend(lab_masked, lab_res.detector_masks.iloc[0], lab_ch)
            st.caption(
                f"Adaptive Pathway: `{ad['selected_expert'][0]}` | Advisory Evidence Acquisition: {rec_acq['explanation']}"
            )
            obs_cov_kind = "RECONSTRUCTED"
            rec_cov_txt = f"{rec_v:.3f} {lab_exp.unit} [{lo_v:.3f}, {hi_v:.3f}] ({covered_txt})"

    # STEP E: Recovery Audit & Multi-Cycle Quarantine/Readmission Lifecycle
    st.subheader("STEP E — Recovery Audit & Sequential Quarantine Lifecycle")
    audit_rows = [
        ("Observed Sensors", f"{int(n_neigh[0]) + (0 if is_flagged else 1)} / 14 healthy peer channel(s) retained verbatim"),
        (f"Target {lab_ch} Outcome", f"{obs_cov_kind}: {rec_cov_txt}"),
        ("Evidence Supporting Decision", "; ".join(lab_exp.supporting_evidence) or "Insufficient peer evidence (outage)"),
        ("Justification", lab_exp.justification),
    ]
    rows_html = "".join(
        '<div class="veyra-audit-row">'
        f'<div style="color:#94A3B8;font-size:0.82rem;font-weight:600;">{html.escape(k)}</div>'
        f'<div style="color:#E2E8F0;font-size:0.86rem;line-height:1.45;word-break:break-word;">{html.escape(v)}</div>'
        "</div>"
        for k, v in audit_rows
    )
    st.markdown(f'<div class="veyra-panel">{rows_html}</div>', unsafe_allow_html=True)

    rec_tab1, rec_tab2 = st.tabs(
        ["Guided 10-Step Recovery Walkthrough", "Held-Out Recovery Episodes (2 Genuine + 2 Blocked False-Intermittent)"]
    )
    with rec_tab1:
        if "demo_step" not in st.session_state:
            st.session_state["demo_step"] = 1
        c1, c2 = st.columns(2)
        if c1.button("Next Step", key="demo_next", use_container_width=True) and st.session_state["demo_step"] < 10:
            st.session_state["demo_step"] += 1
        if c2.button("Restart Demo", key="demo_restart", use_container_width=True):
            st.session_state["demo_step"] = 1
        step_num = st.session_state["demo_step"]
        st.progress(step_num / 10.0, text=f"Step {step_num} of 10")

        ep_test = system["episodes_df"][system["episodes_df"]["split"] == "test"]
        ep_id = sorted(ep_test["episode_id"].unique().tolist())[0]
        ep_sub = ep_test[ep_test["episode_id"] == ep_id].sort_values("episode_step").reset_index(drop=True)
        target_ch = str(ep_sub["target_sensor"].iloc[0])
        step_descriptions = {
            1: "Healthy multisensor baseline from held-out UCI Hydraulic test split (cycles 0–2).",
            2: f"Synthetic sensor failure injected on {target_ch} at cycle 3.",
            3: f"Detector identifies degraded/corrupted {target_ch} across modalities (cycles 3–4).",
            4: "Healthy neighbor reliability scores are recalculated dynamically while quarantine holds.",
            5: f"Cross-modal reconstruction infers {target_ch} from healthy modalities during active fault.",
            6: "90% regime-aware split-conformal uncertainty interval is computed for flagged steps.",
            7: "EvidenceGate evaluates ACCEPT / DEGRADED / REJECT across the active fault window (cycles 3–8).",
            8: f"Simulated restoration of {target_ch} back to physical signal at cycle 9 (quarantine holds).",
            9: "Sequential recovery validation enforces clean dwell cycles and EWMA residual checks (RECOVERING at cycles 10–11).",
            10: "Final system state: controlled readmission to HEALTHY at cycle 12+ with full 16-cycle audit trace.",
        }
        prefix_len = min(WALKTHROUGH_PREFIX_LEN.get(step_num, len(ep_sub)), len(ep_sub))
        sub_view = ep_sub.iloc[:prefix_len].copy()
        seq_res_d, seq_trace = system["ra_egcr"].run_sequence(sub_view, monitor=SequentialRecoveryMonitor())
        ch_trace = seq_trace[seq_trace["sensor"] == target_ch].copy().reset_index(drop=True)
        ch_trace["episode_step"] = sub_view["episode_step"].to_numpy()
        ch_trace["observed_mean"] = sub_view[f"{target_ch}_mean"].to_numpy()
        is_flagged_d = seq_res_d.detector_masks[target_ch].to_numpy(dtype=bool)
        is_valid_rec_d = is_flagged_d & (
            seq_res_d.gate_decisions[target_ch].to_numpy(dtype=object) != "REJECT"
        )
        rec_raw_d = seq_res_d.gated_reconstructed_means[target_ch].to_numpy(dtype=np.float64)
        hw_d = ch_trace["conformal_half_width"].to_numpy(dtype=np.float64)
        ch_trace["reconstructed_mean"] = np.where(is_valid_rec_d, rec_raw_d, np.nan)
        ch_trace["lower"] = np.where(is_valid_rec_d, rec_raw_d - hw_d, np.nan)
        ch_trace["upper"] = np.where(is_valid_rec_d, rec_raw_d + hw_d, np.nan)

        cur_state = str(ch_trace["sensor_state"].iloc[-1])
        cur_score = float(ch_trace["anomaly_score"].iloc[-1])
        cur_step_idx = int(ch_trace["episode_step"].iloc[-1])
        st.info(
            f"**Step {step_num} (Cycle {cur_step_idx}, Live State: `{cur_state}`, "
            f"Detector Score: `{cur_score:.3f}`):** {step_descriptions[step_num]}"
        )
        st.plotly_chart(plot_observed_vs_reconstructed(ch_trace, target_ch), use_container_width=True)
        st.plotly_chart(plot_original_timeseries(sub_view, target_ch, x_col="episode_step"), use_container_width=True)

    with rec_tab2:
        ep_test = system["episodes_df"][system["episodes_df"]["split"] == "test"]
        ep_ids = sorted(ep_test["episode_id"].unique().tolist())
        chosen_ep = st.selectbox("Select held-out recovery episode", ep_ids, key="rec_ep")
        ep_sub = ep_test[ep_test["episode_id"] == chosen_ep].sort_values("episode_step")
        target_ch = str(ep_sub["target_sensor"].iloc[0])
        seq_res, seq_trace = system["ra_egcr"].run_sequence(
            ep_sub, monitor=SequentialRecoveryMonitor(required_clean_cycles=3)
        )
        ch_trace = seq_trace[seq_trace["sensor"] == target_ch].copy()
        ch_trace["episode_step"] = ep_sub["episode_step"].to_numpy()
        ch_trace["observed_mean"] = ep_sub[f"{target_ch}_mean"].to_numpy()
        is_flagged_r = seq_res.detector_masks[target_ch].to_numpy(dtype=bool)
        is_valid_rec_r = is_flagged_r & (
            seq_res.gate_decisions[target_ch].to_numpy(dtype=object) != "REJECT"
        )
        rec_raw_r = seq_res.gated_reconstructed_means[target_ch].to_numpy(dtype=np.float64)
        hw_r = ch_trace["conformal_half_width"].to_numpy(dtype=np.float64)
        ch_trace["reconstructed_mean"] = np.where(is_valid_rec_r, rec_raw_r, np.nan)
        ch_trace["lower"] = np.where(is_valid_rec_r, rec_raw_r - hw_r, np.nan)
        ch_trace["upper"] = np.where(is_valid_rec_r, rec_raw_r + hw_r, np.nan)
        ch_trace["abs_error"] = np.where(
            is_valid_rec_r, np.abs(ch_trace["observed_mean"] - rec_raw_r), np.nan
        )
        st.plotly_chart(plot_observed_vs_reconstructed(ch_trace, target_ch), use_container_width=True)
        st.plotly_chart(plot_reconstruction_error_over_time(ch_trace, target_ch), use_container_width=True)
        st.plotly_chart(plot_fault_and_recovery_timeline(ch_trace, target_ch), use_container_width=True)
