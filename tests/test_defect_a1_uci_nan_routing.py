"""Regression tests for DEFECT-A1: native headerless UCI TXT routing with textual 'nan' tokens."""

from __future__ import annotations

import numpy as np

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product.ingestion import ingest_uploaded_files
from veyra.product.ingestion.registry import _parse_single_file


def _make_uci_matrix_bytes(matrix: np.ndarray) -> bytes:
    lines = ["\t".join("nan" if np.isnan(v) else f"{v:.6f}" for v in row) for row in matrix]
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_a1_native_uci_finite_routes_to_uci_txt() -> None:
    mat = np.array(
        [
            np.linspace(140.0, 160.0, 20),
            np.linspace(142.0, 162.0, 20),
        ],
        dtype=np.float64,
    )
    raw = _make_uci_matrix_bytes(mat)

    payload = _parse_single_file("PS1.txt", raw)
    assert payload.detected_format == "uci_txt"
    assert payload.dataframe.shape == (2, 11)

    res = ingest_uploaded_files([("PS1.txt", raw)])
    assert res.valid
    assert res.detected_formats == ["uci_txt"]
    assert res.feature_df.shape == (2, 154)
    assert np.isclose(res.feature_df["PS1_mean"].iloc[0], np.mean(mat[0]))
    assert np.isclose(res.feature_df["PS1_std"].iloc[0], np.std(mat[0]))
    assert res.feature_df["PS1_std"].iloc[0] > 5.0


def test_a1_native_uci_all_nan_preserves_nan_without_zero_fill() -> None:
    # Textual 'nan' tokens in row 0 including index 0 must still route to uci_txt
    raw = (
        b"nan\tNaN\t-nan\tnan\n"
        b"nan\tnan\tnan\tnan\n"
    )

    payload = _parse_single_file("PS1.txt", raw)
    assert payload.detected_format == "uci_txt"
    assert payload.dataframe.shape == (2, 11)
    assert payload.dataframe["PS1_mean"].isna().all()
    assert payload.dataframe["PS1_std"].isna().all()

    res = ingest_uploaded_files([("PS1.txt", raw)])
    assert res.detected_formats == ["uci_txt"]
    assert "PS1" in res.invalid_sensors
    assert res.feature_df["PS1_mean"].isna().all()
    assert not (res.feature_df["PS1_mean"] == 0.0).any()


def test_a1_uci_mixed_finite_and_nan_preserves_variance_and_nan_count() -> None:
    row0 = np.linspace(140.0, 160.0, 6000)
    expected_finite = row0[1800:].copy()
    row0[:1800] = np.nan  # 'nan' spans first ~7200 bytes including sample 0
    row1 = np.linspace(145.0, 165.0, 6000)
    raw = _make_uci_matrix_bytes(np.vstack([row0, row1]))

    payload = _parse_single_file("PS1.txt", raw)
    assert payload.detected_format == "uci_txt"
    assert payload.dataframe.shape == (2, 11)

    # Full 14-channel ingest where row 0 has 30% interval NaNs in PS1
    files = [("PS1.txt", raw)]
    for idx, ch in enumerate(PHYSICAL_CHANNELS[1:], start=1):
        clean_mat = np.tile(np.linspace(10.0 + idx, 20.0 + idx, 10), (2, 1))
        files.append((f"{ch}.txt", _make_uci_matrix_bytes(clean_mat)))

    res = ingest_uploaded_files(files)
    assert res.valid
    assert res.detected_formats == ["uci_txt"]
    assert res.n_non_finite_values == 1800
    assert res.feature_df.shape == (2, 154)
    assert np.isclose(res.feature_df["PS1_mean"].iloc[0], np.mean(expected_finite), rtol=1e-6)
    assert np.isclose(res.feature_df["PS1_std"].iloc[0], np.std(expected_finite), rtol=1e-6)
    assert res.feature_df["PS1_std"].iloc[0] > 3.0


def test_a1_genuine_headered_txt_not_routed_to_uci() -> None:
    headered_tab = b"timestamp\tPS1\n0.0\t150.0\n0.1\t151.0\n"
    p_tab = _parse_single_file("PS1.txt", headered_tab)
    assert p_tab.detected_format == "txt"
    assert list(p_tab.dataframe.columns) == ["timestamp", "PS1"]

    headered_space = b"cycle PS1 TS1\n1 150.0 35.0\n2 151.0 35.5\n"
    res = ingest_uploaded_files([("PS1.txt", headered_space)])
    assert res.valid
    assert res.detected_formats == ["txt"]
    assert set(res.metadata.sensor_names) == {"PS1", "TS1"}


def test_a1_malformed_txt_rejected_or_flagged_safely() -> None:
    # Numeric line 0 + malformed non-numeric line 1 hits UciHydraulicAdapter validation
    bad_uci = b"150.0\t151.0\n150.0\tnot_a_float\n"
    res_bad_uci = ingest_uploaded_files([("PS1.txt", bad_uci)])
    assert not res_bad_uci.valid
    assert res_bad_uci.errors

    # Non-numeric free text named PS1.txt must not classify as uci_txt and must not crash silently
    free_text = b"corrupted\theader\nalpha\tbeta\n"
    p_text = _parse_single_file("PS1.txt", free_text)
    assert p_text.detected_format == "txt"

    # Whitespace-only file fails cleanly via TextSensorAdapter
    res_blank = ingest_uploaded_files([("PS1.txt", b"   \n  \n")])
    assert not res_blank.valid
    assert res_blank.errors


def test_a1_unrelated_numeric_txt_not_classified_as_uci() -> None:
    raw = (
        b"10.5\tnan\t12.5\n"
        b"11.0\t11.5\t13.0\n"
    )

    payload = _parse_single_file("custom_plant_log.txt", raw)
    assert payload.detected_format == "txt"
    assert payload.dataframe.shape == (2, 3)

    res = ingest_uploaded_files([("custom_plant_log.txt", raw)])
    assert res.detected_formats == ["txt"]
    assert res.detected_formats != ["uci_txt"]
