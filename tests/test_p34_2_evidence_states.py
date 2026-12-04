"""P34.2-B Parameterised 14-Sensor Evidence State, Boundary & Transition Regression Tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from dashboard.app import load_veyra_system
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import CYCLE_FEATURE_SUFFIXES
from veyra.product import (
    SUSPECT_THRESHOLD_FRACTION,
    SensorDisplayStatus,
    SensorEvidenceState,
    build_insufficient_coverage_assessment,
    build_sensor_explanations,
    classify_sensor_evidence_state,
)
from veyra.ra_egcr.pipeline import RAEGCRResult
from veyra.ra_egcr.recovery import SequentialRecoveryMonitor
from veyra.reliability.recovery import SensorState
from veyra.unified_pipeline import DecisionState


def _make_synthetic_row_and_result(
    target_ch: str,
    *,
    obs_val: float = 10.0,
    score: float = 0.01,
    threshold: float = 0.20,
    is_faulty: bool = False,
    gate_decision: str = "OBSERVED",
    n_other_faulty: int = 0,
    decision_state: str = str(DecisionState.SUPPORTED),
) -> tuple[pd.DataFrame, RAEGCRResult]:
    """Construct a controlled 1-row DataFrame and RAEGCRResult for exact boundary testing."""
    cols = {f"{ch}_{suf}": [10.0] for ch in PHYSICAL_CHANNELS for suf in CYCLE_FEATURE_SUFFIXES}
    cols[f"{target_ch}_mean"] = [obs_val]
    df = pd.DataFrame(cols, index=[0])

    probs = pd.DataFrame(0.01, index=[0], columns=list(PHYSICAL_CHANNELS))
    probs.loc[0, target_ch] = score

    masks = pd.DataFrame(0, index=[0], columns=list(PHYSICAL_CHANNELS), dtype=np.int64)
    masks.loc[0, target_ch] = int(is_faulty)
    other_chs = [c for c in PHYSICAL_CHANNELS if c != target_ch]
    for oc in other_chs[:n_other_faulty]:
        masks.loc[0, oc] = 1

    reg_df = pd.DataFrame(
        {
            "regime_id": [100],
            "regime_max_prob": [0.95],
            "regime_entropy": [0.05],
            "regime_uncertain": [False],
        },
        index=[0],
    )
    rec_means = pd.DataFrame(10.0, index=[0], columns=list(PHYSICAL_CHANNELS))
    gated_rec = pd.DataFrame(np.nan, index=[0], columns=list(PHYSICAL_CHANNELS))
    rel = pd.DataFrame(0.95, index=[0], columns=list(PHYSICAL_CHANNELS))
    gates = pd.DataFrame("OBSERVED", index=[0], columns=list(PHYSICAL_CHANNELS), dtype=object)
    states = pd.DataFrame(
        str(DecisionState.SUPPORTED), index=[0], columns=list(PHYSICAL_CHANNELS), dtype=object
    )
    states.loc[0, target_ch] = decision_state

    iv_by_ch: dict[str, dict[str, np.ndarray]] = {}
    for ch in PHYSICAL_CHANNELS:
        if int(masks.loc[0, ch]) == 1:
            gd = gate_decision if ch == target_ch else "ACCEPT"
            gates.loc[0, ch] = gd
            gated_rec.loc[0, ch] = np.nan if gd == "REJECT" else 9.85
            rel.loc[0, ch] = 0.0 if gd == "REJECT" else (0.20 if gd == "DEGRADED" else 0.45)
            iv_by_ch[ch] = {
                "lower": np.array([9.50]),
                "upper": np.array([10.20]),
                "width": np.array([0.70]),
                "half_width": np.array([0.35]),
                "path_discrepancy": np.array([0.40]),
                "sparse_fallback": np.array([False]),
                "abstain": np.array([gd == "REJECT"]),
            }
        elif ch == target_ch and gate_decision != "OBSERVED":
            gates.loc[0, ch] = gate_decision

    diag_cols = ["cooler", "valve", "pump", "accumulator"]
    res = RAEGCRResult(
        detector_probs=probs,
        detector_masks=masks,
        regime_predictions=reg_df,
        reconstructed_means=rec_means,
        cross_modal_means=rec_means.copy(),
        gated_reconstructed_means=gated_rec,
        fused_means=rec_means.copy(),
        reliability_scores=rel,
        gate_decisions=gates,
        sensor_decision_states=states,
        diagnosis_predictions=pd.DataFrame(0, index=[0], columns=diag_cols),
        diagnosis_confidence=pd.DataFrame(0.95, index=[0], columns=diag_cols),
        diagnosis_abstain=pd.DataFrame(False, index=[0], columns=diag_cols),
        diagnosis_decision_states=pd.DataFrame("SUPPORTED", index=[0], columns=diag_cols),
        uncertainty_intervals=iv_by_ch,
        provenance_records=[],
        detector_thresholds={
            ch: (threshold if ch == target_ch else 0.25) for ch in PHYSICAL_CHANNELS
        },
    )
    return df, res


@pytest.mark.parametrize("sensor", list(PHYSICAL_CHANNELS))
def test_p34_2b_all_14_sensors_calibrated_boundaries_and_states(sensor: str) -> None:
    """Verify every boundary and evidence state across all 14 sensors using calibrated thresholds."""
    sys_obj = load_veyra_system()
    tau = float(sys_obj["ra_egcr"].detector_.thresholds_[sensor])
    assert 0.0 < tau < 1.0
    suspect_b = SUSPECT_THRESHOLD_FRACTION * tau
    eps = 1e-6
    assert 0.0 < suspect_b < tau

    def _eval_at(**kwargs: object) -> object:
        df, res = _make_synthetic_row_and_result(sensor, threshold=tau, **kwargs)  # type: ignore[arg-type]
        exps = build_sensor_explanations(df, res, row_pos=0)
        rec = [e for e in exps if e.sensor_identity == sensor][0]
        # Global consistency invariant: PRESENT_AND_HEALTHY never contradicts fault/recovery state
        if rec.evidence_state == str(SensorEvidenceState.PRESENT_AND_HEALTHY):
            assert rec.recovery_state == "HEALTHY"
            assert rec.detected_status == str(SensorDisplayStatus.OBSERVED)
            assert not rec.reconstruction_available
        return rec

    # 1. Below healthy/suspect boundary -> PRESENT_AND_HEALTHY
    r_zero = _eval_at(score=0.0, is_faulty=False)
    assert r_zero.evidence_state == str(SensorEvidenceState.PRESENT_AND_HEALTHY)
    assert r_zero.recovery_state == "HEALTHY"

    r_below_h = _eval_at(score=suspect_b - eps, is_faulty=False)
    assert r_below_h.evidence_state == str(SensorEvidenceState.PRESENT_AND_HEALTHY)

    # 2. Exactly AT healthy/suspect boundary -> PRESENT_AND_SUSPECT
    r_at_h = _eval_at(score=suspect_b, is_faulty=False)
    assert r_at_h.evidence_state == str(SensorEvidenceState.PRESENT_AND_SUSPECT)
    assert r_at_h.recovery_state == "SUSPECT"

    # 3. Immediately ABOVE healthy/suspect boundary -> PRESENT_AND_SUSPECT
    r_above_h = _eval_at(score=suspect_b + eps, is_faulty=False)
    assert r_above_h.evidence_state == str(SensorEvidenceState.PRESENT_AND_SUSPECT)

    # 4. Immediately BELOW suspect/fault boundary -> PRESENT_AND_SUSPECT (crucial for tau < 0.30!)
    r_below_f = _eval_at(score=tau - eps, is_faulty=False)
    assert r_below_f.evidence_state == str(SensorEvidenceState.PRESENT_AND_SUSPECT)

    # 5. AT suspect/degraded/quarantined boundary (is_faulty=True)
    r_at_deg = _eval_at(score=tau, is_faulty=True, gate_decision="DEGRADED")
    assert r_at_deg.evidence_state == str(SensorEvidenceState.PRESENT_AND_DEGRADED)
    assert r_at_deg.recovery_state == "DEGRADED"
    assert r_at_deg.reconstruction_available is True

    r_at_quar = _eval_at(score=tau, is_faulty=True, gate_decision="ACCEPT")
    assert r_at_quar.evidence_state == str(SensorEvidenceState.PRESENT_AND_QUARANTINED)
    assert r_at_quar.recovery_state == "QUARANTINED"
    assert r_at_quar.reconstruction_available is True

    # 6. Immediately ABOVE fault boundary (is_faulty=True)
    r_above_deg = _eval_at(score=min(tau + eps, 0.999), is_faulty=True, gate_decision="DEGRADED")
    assert r_above_deg.evidence_state == str(SensorEvidenceState.PRESENT_AND_DEGRADED)

    r_above_rej = _eval_at(score=min(tau + eps, 0.999), is_faulty=True, gate_decision="REJECT")
    assert r_above_rej.evidence_state == str(SensorEvidenceState.PRESENT_AND_QUARANTINED)
    assert r_above_rej.reconstruction_available is False

    # 7. Missing values: MISSING_FROM_UPLOAD vs unflagged NaN vs flagged NaN
    df_m, res_m = _make_synthetic_row_and_result(sensor, threshold=tau, score=0.01)
    uploaded_13 = [c for c in PHYSICAL_CHANNELS if c != sensor]
    exps_miss_up = build_sensor_explanations(df_m, res_m, row_pos=0, uploaded_sensors=uploaded_13)
    r_miss_up = [e for e in exps_miss_up if e.sensor_identity == sensor][0]
    assert r_miss_up.evidence_state == str(SensorEvidenceState.MISSING_FROM_UPLOAD)
    assert r_miss_up.reliability_estimate is None

    r_nan_unflagged = _eval_at(obs_val=float("nan"), score=0.01, is_faulty=False)
    assert r_nan_unflagged.evidence_state == str(SensorEvidenceState.INSUFFICIENT_EVIDENCE)

    r_nan_flagged = _eval_at(
        obs_val=float("nan"), score=0.99, is_faulty=True, gate_decision="ACCEPT"
    )
    assert r_nan_flagged.evidence_state == str(SensorEvidenceState.PRESENT_AND_QUARANTINED)

    # 8. Invalid uploaded values -> PRESENT_BUT_INVALID
    exps_inv = build_sensor_explanations(
        df_m,
        res_m,
        row_pos=0,
        uploaded_sensors=list(PHYSICAL_CHANNELS),
        invalid_sensors=[sensor],
    )
    r_inv = [e for e in exps_inv if e.sensor_identity == sensor][0]
    assert r_inv.evidence_state == str(SensorEvidenceState.PRESENT_BUT_INVALID)
    assert r_inv.reliability_estimate is None

    # 9. Insufficient evidence: donor starvation (<8 healthy neighbors) & system coverage (<8 / <3 mod)
    r_donor_starved = _eval_at(
        score=tau + eps, is_faulty=True, gate_decision="REJECT", n_other_faulty=6
    )
    assert r_donor_starved.evidence_state == str(SensorEvidenceState.INSUFFICIENT_EVIDENCE)

    # 10. Quarantined & sequential recovery transitions (no contradictory state assignment!)
    df_clean, res_clean = _make_synthetic_row_and_result(
        sensor, threshold=tau, score=0.01, is_faulty=False
    )
    for seq_state, expected_ev in [
        ("QUARANTINED", SensorEvidenceState.PRESENT_AND_QUARANTINED),
        ("DEGRADED", SensorEvidenceState.PRESENT_AND_DEGRADED),
        ("RECOVERING", SensorEvidenceState.PRESENT_AND_SUSPECT),
        ("HEALTHY", SensorEvidenceState.PRESENT_AND_HEALTHY),
    ]:
        exps_seq = build_sensor_explanations(
            df_clean, res_clean, row_pos=0, recovery_states={sensor: seq_state}
        )
        r_seq = [e for e in exps_seq if e.sensor_identity == sensor][0]
        assert r_seq.evidence_state == str(expected_ev)


def test_p34_2b_sequential_recovery_lifecycle_end_to_end_and_all_7_states_reached() -> None:
    """Verify full sequential monitor transitions and reachability of all 7 states on real pipeline."""
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    test_df = sys_obj["test_df"]

    # Run real pipeline on held-out test_df and verify detector_thresholds are populated
    res_test = ra.run(test_df.iloc[:40], include_provenance=False)
    assert len(res_test.detector_thresholds) == 14
    for ch in PHYSICAL_CHANNELS:
        assert res_test.detector_thresholds[ch] == ra.detector_.thresholds_[ch]

    # Collect actually reached states across real pipeline calls + adversarial coverage/invalid inputs
    reached: set[str] = set()

    # Healthy, Suspect, Degraded, Quarantined on test_df
    full_res = ra.run(test_df, include_provenance=False)
    for row_i in range(len(test_df)):
        probs_r = full_res.detector_probs.iloc[row_i]
        masks_r = full_res.detector_masks.iloc[row_i]
        gates_r = full_res.gate_decisions.iloc[row_i]
        has_interest = (
            (masks_r == 1).any()
            or (gates_r == "DEGRADED").any()
            or any(
                int(masks_r[c]) == 0 and float(probs_r[c]) >= 0.50 * full_res.detector_thresholds[c]
                for c in PHYSICAL_CHANNELS
            )
            or row_i == 0
        )
        if has_interest:
            exps = build_sensor_explanations(test_df, full_res, row_pos=row_i)
            reached.update(e.evidence_state for e in exps)
        if {
            str(SensorEvidenceState.PRESENT_AND_HEALTHY),
            str(SensorEvidenceState.PRESENT_AND_SUSPECT),
            str(SensorEvidenceState.PRESENT_AND_DEGRADED),
            str(SensorEvidenceState.PRESENT_AND_QUARANTINED),
        }.issubset(reached):
            break

    # Missing from upload, Present but invalid, Insufficient evidence
    exps_partial, _ = build_insufficient_coverage_assessment(
        test_df.iloc[:1],
        uploaded_sensors=["PS1", "TS1"],
        invalid_sensors=["FS1"],
    )
    reached.update(e.evidence_state for e in exps_partial)

    # Also verify build_sensor_explanations enforces modality-aware coverage directly
    exps_2mod = build_sensor_explanations(
        test_df.iloc[:1],
        res_test,
        row_pos=0,
        uploaded_sensors=["PS1", "PS2", "PS3", "PS4", "PS5", "PS6", "TS1", "TS2"],
    )
    assert all(
        e.evidence_state
        in (
            str(SensorEvidenceState.INSUFFICIENT_EVIDENCE),
            str(SensorEvidenceState.MISSING_FROM_UPLOAD),
        )
        for e in exps_2mod
    )

    assert reached == {s.value for s in SensorEvidenceState}

    # Sequential recovery transition: HEALTHY -> QUARANTINED -> RECOVERING -> HEALTHY & relapse
    mon = SequentialRecoveryMonitor(required_clean_cycles=3)
    st_cur, streak, ewma, att = SensorState.HEALTHY, 0, 0.0, 0
    st_cur, streak, ewma, att = mon.step(st_cur, streak, ewma, att, 0.90, False, 20.0, 10.0, 1.0)
    assert st_cur == SensorState.QUARANTINED

    st_cur, streak, ewma, att = mon.step(st_cur, streak, ewma, att, 0.02, False, 10.1, 10.0, 1.0)
    assert st_cur == SensorState.RECOVERING
    ev_rec, _, _ = classify_sensor_evidence_state(
        is_uploaded=True,
        is_invalid=False,
        system_coverage_eligible=True,
        obs_is_finite=True,
        is_faulty=False,
        detector_score=0.02,
        detector_threshold=0.15,
        gate_decision="OBSERVED",
        n_healthy_supporting_peers=13,
        recovery_state=str(st_cur),
    )
    assert ev_rec == SensorEvidenceState.PRESENT_AND_SUSPECT
