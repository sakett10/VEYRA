"""Adversarial & structural audit tests for EvidenceGate & donor independence (DEFECT-C1)."""

from __future__ import annotations

import numpy as np

from dashboard.state import load_veyra_system
from src.veyra.experimental.missingness_features import MISSINGNESS_FEATURE_NAMES
from src.veyra.product.explanations import build_sensor_explanations
from src.veyra.ra_egcr.gating import EvidenceGate, GateDecision


def _mask_channel_missing(df_in, ch: str):
    out = df_in.copy()
    for suf in ("_mean", "_std", "_min", "_max", "_median", "_slope", "_iqr"):
        col = f"{ch}{suf}"
        if col in out.columns:
            out[col] = np.nan
    for m in MISSINGNESS_FEATURE_NAMES:
        mcol = f"{ch}_{m}"
        if mcol in out.columns:
            out[mcol] = 1.0
    return out


def test_c1_peer_bias_small_coalition_stays_bounded_and_large_shift_triggers_reject() -> None:
    """Bounded small-peer corruption stays within conformal intervals; severe 7-peer bias triggers REJECT."""
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    scales = sys_obj["scales"]
    test_h = (
        sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"]
        .iloc[:20]
        .copy()
        .reset_index(drop=True)
    )

    # Case 1: 2 same-modality peers shifted +2.0 sigma -> detector flags them, cross-modal keeps PS1 accurate
    mod_2 = _mask_channel_missing(test_h, "PS1")
    for p in ("PS2", "PS3"):
        sc = float(scales[p])
        for suf in ("_mean", "_min", "_max", "_first_half_mean", "_second_half_mean"):
            col = f"{p}{suf}"
            if col in mod_2.columns:
                mod_2[col] = mod_2[col] + 2.0 * sc
    res_2 = ra.run(mod_2, include_provenance=False)
    assert float(res_2.detector_masks[["PS2", "PS3"]].mean().mean()) == 1.0
    rec_2 = res_2.gated_reconstructed_means["PS1"].to_numpy()
    non_rej_2 = np.isfinite(rec_2)
    assert non_rej_2.sum() == len(test_h)
    mae_2 = float(np.mean(np.abs(rec_2 - test_h["PS1_mean"].to_numpy())))
    assert mae_2 < 1.5

    # Case 2: 7 peers shifted +4.0 sigma -> >=7 peers flagged, insufficient healthy neighbors -> 100% REJECT
    mod_7 = _mask_channel_missing(test_h, "PS1")
    for p in ("PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1"):
        sc = float(scales[p])
        for suf in ("_mean", "_min", "_max", "_first_half_mean", "_second_half_mean"):
            col = f"{p}{suf}"
            if col in mod_7.columns:
                mod_7[col] = mod_7[col] + 4.0 * sc
    res_7 = ra.run(mod_7, include_provenance=False)
    assert all(d == str(GateDecision.REJECT) for d in res_7.gate_decisions["PS1"])
    assert np.isnan(res_7.gated_reconstructed_means["PS1"].to_numpy()).all()
    assert bool(res_7.median_fallback_mask["PS1"].all())


def test_c1_correlated_unflagged_7peer_regime_swap_vulnerability_documented() -> None:
    """A coordinated 7-peer swap between two healthy regimes evades per-channel detection (bounded limitation)."""
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    h_all = sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"].reset_index(drop=True)
    i_lo = int(h_all["PS1_mean"].idxmin())
    i_hi = int(h_all["PS1_mean"].idxmax())
    swap_peers = ["PS2", "PS3", "PS4", "PS5", "PS6", "EPS1", "FS1"]

    swap_row = _mask_channel_missing(h_all.iloc[[i_hi]].copy(), "PS1")
    donor_row = h_all.iloc[[i_lo]]
    for p in swap_peers:
        for col in [c for c in swap_row.columns if c.startswith(f"{p}_")]:
            swap_row[col] = donor_row[col].values

    res = ra.run(swap_row, include_provenance=False)
    flagged = [p for p in swap_peers if int(res.detector_masks.iloc[0][p]) == 1]
    assert flagged == [], "Coherent healthy-cycle swap is unflagged by single-channel detectors."
    # Reconstruction tracks the swapped coalition (~158.8 vs true 180.9), proving independent donor assumption
    rec = float(res.gated_reconstructed_means.iloc[0]["PS1"])
    true_hi = float(h_all.loc[i_hi, "PS1_mean"])
    assert abs(rec - true_hi) > 15.0


def test_c1_singleton_modalities_disclose_zero_same_modality_redundancy() -> None:
    """Singleton modalities (EPS1, VS1) explicitly disclose zero same-modality peers in explanations."""
    gate = EvidenceGate(min_healthy_sensors=8)
    out = gate.evaluate(
        target_ch="EPS1",
        y_primary=np.array([2400.0]),
        y_cross_modal=np.array([2401.0]),
        interval_width=np.array([20.0]),
        channel_scale=100.0,
        train_bounds=(2000.0, 3000.0),
        n_healthy_neighbors=np.array([13]),
        n_healthy_same_modality=np.array([0]),
        n_healthy_cross_modal=np.array([13]),
        sparse_fallback=np.array([False]),
        regime_uncertain=np.array([False]),
    )
    assert out["decision"][0] == str(GateDecision.ACCEPT)

    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    row_h = sys_obj["test_df"][sys_obj["test_df"]["fault_type"] == "healthy"].iloc[[0]].copy()
    for ch in ("EPS1", "VS1"):
        mod = _mask_channel_missing(row_h, ch)
        res = ra.run(mod, include_provenance=True)
        exps = {e.sensor_identity: e for e in build_sensor_explanations(mod, res, row_pos=0)}
        e = exps[ch]
        assert any("Singleton modality" in c for c in e.conflicting_evidence)
        assert "singleton modality" in e.justification.lower() or "0 same-modality" in " ".join(e.conflicting_evidence).lower()
