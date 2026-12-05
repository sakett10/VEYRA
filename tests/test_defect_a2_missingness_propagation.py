"""Regression tests for DEFECT-A2: sample-level missingness & 154f/182f schema propagation."""

from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dashboard.state import load_veyra_system
from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.data.ingestion import load_physical_channels
from veyra.experimental.augmented_detector import get_augmented_feature_columns
from veyra.experimental.consistency_detector import get_consistency_augmented_feature_columns
from veyra.experimental.missingness_features import (
    MISSINGNESS_FEATURE_NAMES,
    extract_missingness_features,
)
from veyra.product.ingestion import (
    EXPECTED_98_FEATURE_COLS,
    EXPECTED_154_FEATURE_COLS,
    ingest_uploaded_files,
)
from veyra.product.ingestion.uci_adapter import summarize_uci_matrix_to_features
from veyra.product.real_data import validate_and_ingest_csv
from veyra.synthetic.fault_injection import inject_fault_into_cycle

ROOT = Path(__file__).resolve().parents[1]


def _uci_bytes(mat: np.ndarray) -> bytes:
    buf = io.BytesIO()
    np.savetxt(buf, mat, delimiter="\t", fmt="%.17g")
    return buf.getvalue()


def test_a2_schema_constants_and_deterministic_ordering() -> None:
    cols_98 = EXPECTED_98_FEATURE_COLS
    cols_154 = EXPECTED_154_FEATURE_COLS
    cols_182 = get_consistency_augmented_feature_columns()

    assert len(cols_98) == 98
    assert len(cols_154) == 154
    assert cols_154 == get_augmented_feature_columns()
    assert cols_154[:98] == cols_98
    assert len(cols_182) == 182
    assert cols_182[:154] == cols_154


def test_a2_complete_and_zero_valued_signals_distinguished_from_nan() -> None:
    df = pd.DataFrame({"timestamp": np.arange(20, dtype=float) / 10.0})
    for idx, ch in enumerate(PHYSICAL_CHANNELS):
        # Legitimate all-zero signal on PS4; non-zero finite waveforms elsewhere
        df[ch] = np.zeros(20, dtype=float) if ch == "PS4" else np.linspace(1.0 + idx, 2.0 + idx, 20)

    csv_res = validate_and_ingest_csv(df, upload_id="complete_with_ps4_zero")
    assert csv_res.valid
    assert list(csv_res.feature_df.columns) == EXPECTED_154_FEATURE_COLS
    assert csv_res.feature_df["PS4_mean"].iloc[0] == 0.0
    assert csv_res.feature_df["PS4_std"].iloc[0] == 0.0
    for ch in PHYSICAL_CHANNELS:
        for m in MISSINGNESS_FEATURE_NAMES:
            assert csv_res.feature_df[f"{ch}_{m}"].iloc[0] == 0.0

    uni_res = ingest_uploaded_files([("complete.csv", df.to_csv(index=False).encode("utf-8"))])
    assert uni_res.valid
    assert list(uni_res.feature_df.columns) == EXPECTED_154_FEATURE_COLS
    assert uni_res.feature_df["PS4_mean"].iloc[0] == 0.0
    assert uni_res.feature_df["PS4_missing_fraction"].iloc[0] == 0.0


def test_a2_missing_interval_and_random_partial_dropouts_in_csv_and_uci() -> None:
    n = 100
    t = np.arange(n, dtype=float) / 10.0
    base = {ch: np.linspace(10.0 + i, 20.0 + i, n) for i, ch in enumerate(PHYSICAL_CHANNELS)}

    # Interval dropout: 30% contiguous run entirely in first half (indices 0..29)
    df_int = pd.DataFrame({"timestamp": t, **{ch: vals.copy() for ch, vals in base.items()}})
    df_int.loc[:29, "TS1"] = np.nan

    res_int = ingest_uploaded_files([("interval.csv", df_int.to_csv(index=False).encode("utf-8"))])
    assert res_int.valid
    assert res_int.feature_df.shape == (1, 154)
    assert np.isclose(res_int.feature_df["TS1_missing_fraction"].iloc[0], 0.30)
    assert np.isclose(res_int.feature_df["TS1_longest_missing_run_fraction"].iloc[0], 0.30)
    assert np.isclose(res_int.feature_df["TS1_first_half_missing_fraction"].iloc[0], 0.60)
    assert np.isclose(res_int.feature_df["TS1_second_half_missing_fraction"].iloc[0], 0.00)

    # Random scattered missingness: 30% non-contiguous
    rng = np.random.default_rng(123)
    rand_idx = rng.choice(n, size=30, replace=False)
    df_rnd = pd.DataFrame({"timestamp": t, **{ch: vals.copy() for ch, vals in base.items()}})
    df_rnd.loc[rand_idx, "FS1"] = np.nan
    expected_m = extract_missingness_features(df_rnd["FS1"].to_numpy())

    res_rnd = validate_and_ingest_csv(df_rnd, upload_id="random_csv")
    assert res_rnd.valid
    for m in MISSINGNESS_FEATURE_NAMES:
        assert np.isclose(res_rnd.feature_df[f"FS1_{m}"].iloc[0], expected_m[m])
    assert res_rnd.feature_df["FS1_longest_missing_run_fraction"].iloc[0] < 0.30


def test_a2_multiple_missing_modalities_and_entirely_missing_channel() -> None:
    df = pd.DataFrame({"timestamp": np.arange(40, dtype=float)})
    for idx, ch in enumerate(PHYSICAL_CHANNELS[:12]):
        df[ch] = np.linspace(5.0 + idx, 8.0 + idx, 40)
    df.loc[10:29, "PS1"] = np.nan  # 50% interval pressure fault
    df.loc[0:15, "TS1"] = np.nan   # 40% temperature fault
    df["EPS1"] = np.nan            # 100% power channel failure (all NaN)
    # FS2, VS1 omitted (multiple missing modalities)

    res = ingest_uploaded_files([("multi_fault.csv", df.to_csv(index=False).encode("utf-8"))])
    assert res.valid
    assert list(res.feature_df.columns) == EXPECTED_154_FEATURE_COLS
    assert np.isclose(res.feature_df["PS1_missing_fraction"].iloc[0], 0.50)
    assert np.isclose(res.feature_df["TS1_missing_fraction"].iloc[0], 0.40)
    assert res.feature_df["EPS1_missing_fraction"].iloc[0] == 1.0
    assert np.isnan(res.feature_df["EPS1_mean"].iloc[0])
    assert res.feature_df["VS1_missing_fraction"].iloc[0] == 1.0
    assert np.isnan(res.feature_df["VS1_mean"].iloc[0])


def test_a2_pre_summarized_154f_preserved_and_98f_fallback_not_silent_zero() -> None:
    bench = pd.read_csv(ROOT / "data" / "experimental" / "missingness_aware_benchmark_154f.csv")
    sub_154 = bench[bench["fault_type"] == "missing_interval"].head(4).copy()
    sub_154_features = sub_154[EXPECTED_154_FEATURE_COLS].copy()

    # Uploading a 154f CSV must preserve non-zero partial missingness features verbatim
    res_154 = ingest_uploaded_files(
        [("bench_154.csv", sub_154_features.to_csv(index=False).encode("utf-8"))]
    )
    assert res_154.valid
    assert res_154.feature_df.shape == (4, 154)
    assert res_154.metadata is not None
    assert res_154.metadata.input_source == "preprocessed_154_features"
    pd.testing.assert_frame_equal(
        res_154.feature_df.reset_index(drop=True),
        sub_154_features.reset_index(drop=True),
        check_dtype=False,
    )

    # Uploading a 98f-only CSV must explicitly warn and set unknown missingness to NaN (not 0.0)
    sub_98 = sub_154[EXPECTED_98_FEATURE_COLS].copy()
    res_98 = ingest_uploaded_files([("bench_98.csv", sub_98.to_csv(index=False).encode("utf-8"))])
    assert res_98.valid
    assert res_98.feature_df.shape == (4, 154)
    assert any("98-feature" in w for w in res_98.warnings)
    # Finite channel means must not be fabricated as 0.0 missingness in feature_df
    assert res_98.feature_df["PS1_missing_fraction"].isna().any()


def test_a2_invalid_and_unsupported_inputs() -> None:
    inf_df = pd.DataFrame({"timestamp": [0.0, 0.1], "PS1": [100.0, np.inf], "FS1": [5.0, 5.1]})
    bad_csv = validate_and_ingest_csv(inf_df)
    assert not bad_csv.valid
    assert any("Inf" in e for e in bad_csv.errors)

    mat_inf = np.array([[1.0, np.inf, np.nan, 4.0]])
    s_df = summarize_uci_matrix_to_features("PS1", mat_inf, include_missingness=True)
    assert s_df["PS1_missing_fraction"].iloc[0] == 0.5


@pytest.mark.skipif(
    not (ROOT / "data" / "raw" / "uci_hydraulic_447" / "extracted" / "PS1.txt").exists(),
    reason="Raw UCI files required for benchmark feature parity check",
)
def test_a2_product_ingestion_vs_benchmark_154f_parity_and_detection() -> None:
    sys_obj = load_veyra_system()
    ra = sys_obj["ra_egcr"]
    test_df = sys_obj["test_df"]
    scales = sys_obj["scales"]
    raw_ch = load_physical_channels(ROOT / "data" / "raw" / "uci_hydraulic_447")
    meta_map = pd.read_csv(
        ROOT / "data" / "synthetic" / "synthetic_metadata.csv"
    ).set_index("variant_id")
    bench_map = pd.read_csv(
        ROOT / "data" / "synthetic" / "synthetic_benchmark_14ch.csv"
    ).set_index("variant_id")

    sub = (
        test_df[test_df["fault_type"].isin(["missing_interval", "missing_random"])]
        .head(10)
        .copy()
    )
    chs = list(PHYSICAL_CHANNELS)
    mats = {
        ch: np.vstack(
            [raw_ch[ch][int(sub.iloc[r]["parent_cycle_index"])].copy() for r in range(len(sub))]
        ).astype(np.float64)
        for ch in chs
    }
    for r, vid in enumerate(sub["variant_id"].tolist()):
        m_row = meta_map.loc[vid]
        b_row = bench_map.loc[vid]
        chosen = json.loads(str(m_row["corrupted_sensors"]))
        v_rng = np.random.default_rng(int(m_row["seed"]))
        ps4_zero = bool(b_row["ps4_native_zero"])
        for ch in chosen:
            sig, _ = inject_fault_into_cycle(
                mats[ch][r],
                fault_type=str(m_row["fault_type"]),
                severity=str(m_row["severity"]),
                sigma_c=float(scales[ch]),
                rng=v_rng,
                ps4_native_zero=(ch == "PS4" and ps4_zero),
            )
            mats[ch][r] = sig

    # Reverse upload order to verify deterministic feature ordering
    files = [(f"{ch}.txt", _uci_bytes(mats[ch])) for ch in reversed(chs)]
    ing = ingest_uploaded_files(files)
    assert ing.valid
    assert ing.detected_formats == ["uci_txt"]
    assert list(ing.feature_df.columns) == EXPECTED_154_FEATURE_COLS
    assert ra._has_missingness_cols(ing.feature_df)

    # Feature-by-feature parity with benchmark 154f DataFrame (%.17g preserves float64)
    for col in EXPECTED_154_FEATURE_COLS:
        np.testing.assert_allclose(
            ing.feature_df[col].to_numpy(dtype=np.float64),
            sub[col].to_numpy(dtype=np.float64),
            rtol=1e-12,
            atol=1e-12,
            equal_nan=True,
        )

    res_ing = ra.run(ing.feature_df, include_provenance=False)
    res_bench = ra.run(sub.reset_index(drop=True), include_provenance=False)
    pd.testing.assert_frame_equal(res_ing.detector_masks, res_bench.detector_masks)
