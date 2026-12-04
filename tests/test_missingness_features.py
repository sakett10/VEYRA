"""Unit tests for the independent experimental missingness feature extractor."""

from __future__ import annotations

import numpy as np
import pytest

from veyra.experimental import MISSINGNESS_FEATURE_NAMES, extract_missingness_features


def test_completely_observed_waveform() -> None:
    waveform = np.array([1.0, 2.0, 3.0, 4.0], dtype=np.float64)
    feats = extract_missingness_features(waveform)
    assert tuple(feats.keys()) == MISSINGNESS_FEATURE_NAMES
    assert feats == {
        "missing_fraction": 0.0,
        "longest_missing_run_fraction": 0.0,
        "first_half_missing_fraction": 0.0,
        "second_half_missing_fraction": 0.0,
    }


def test_completely_missing_waveform() -> None:
    waveform = np.array([np.nan, np.nan, np.nan, np.nan], dtype=np.float64)
    feats = extract_missingness_features(waveform)
    assert feats == {
        "missing_fraction": 1.0,
        "longest_missing_run_fraction": 1.0,
        "first_half_missing_fraction": 1.0,
        "second_half_missing_fraction": 1.0,
    }


def test_one_missing_sample() -> None:
    # Length 4: mid=2 -> first_half=[0,1], second_half=[2,3]; NaN at index 1
    waveform = np.array([10.0, np.nan, 20.0, 30.0], dtype=np.float64)
    feats = extract_missingness_features(waveform)
    assert feats["missing_fraction"] == pytest.approx(0.25)
    assert feats["longest_missing_run_fraction"] == pytest.approx(0.25)
    assert feats["first_half_missing_fraction"] == pytest.approx(0.5)
    assert feats["second_half_missing_fraction"] == pytest.approx(0.0)


def test_one_contiguous_missing_interval() -> None:
    # Length 10: mid=5; NaNs at indices 3, 4, 5, 6 (run of 4; 2 in first half, 2 in second half)
    waveform = np.arange(10, dtype=np.float64)
    waveform[3:7] = np.nan
    feats = extract_missingness_features(waveform)
    assert feats["missing_fraction"] == pytest.approx(0.4)
    assert feats["longest_missing_run_fraction"] == pytest.approx(0.4)
    assert feats["first_half_missing_fraction"] == pytest.approx(0.4)
    assert feats["second_half_missing_fraction"] == pytest.approx(0.4)


def test_multiple_separated_missing_intervals() -> None:
    # Length 8: mid=4; NaNs at [0] (len 1) and [4, 5, 6] (len 3) -> total 4/8, max run 3/8
    waveform = np.array([np.nan, 1.0, 2.0, 3.0, np.nan, np.nan, np.nan, 7.0], dtype=np.float64)
    feats = extract_missingness_features(waveform)
    assert feats["missing_fraction"] == pytest.approx(0.5)
    assert feats["longest_missing_run_fraction"] == pytest.approx(3.0 / 8.0)
    assert feats["first_half_missing_fraction"] == pytest.approx(0.25)
    assert feats["second_half_missing_fraction"] == pytest.approx(0.75)


def test_missingness_only_in_first_half() -> None:
    waveform = np.array([np.nan, np.nan, 2.0, 3.0, 4.0, 5.0], dtype=np.float64)
    feats = extract_missingness_features(waveform)
    assert feats["missing_fraction"] == pytest.approx(2.0 / 6.0)
    assert feats["longest_missing_run_fraction"] == pytest.approx(2.0 / 6.0)
    assert feats["first_half_missing_fraction"] == pytest.approx(2.0 / 3.0)
    assert feats["second_half_missing_fraction"] == pytest.approx(0.0)


def test_missingness_only_in_second_half() -> None:
    waveform = np.array([0.0, 1.0, 2.0, 3.0, np.nan, 5.0], dtype=np.float64)
    feats = extract_missingness_features(waveform)
    assert feats["missing_fraction"] == pytest.approx(1.0 / 6.0)
    assert feats["longest_missing_run_fraction"] == pytest.approx(1.0 / 6.0)
    assert feats["first_half_missing_fraction"] == pytest.approx(0.0)
    assert feats["second_half_missing_fraction"] == pytest.approx(1.0 / 3.0)


def test_odd_length_waveform() -> None:
    # Length 5: mid=2 -> first_half=[0,1] (len 2), second_half=[2,3,4] (len 3)
    waveform = np.array([1.0, np.nan, np.nan, 4.0, np.nan], dtype=np.float64)
    feats = extract_missingness_features(waveform)
    assert feats["missing_fraction"] == pytest.approx(3.0 / 5.0)
    assert feats["longest_missing_run_fraction"] == pytest.approx(2.0 / 5.0)
    assert feats["first_half_missing_fraction"] == pytest.approx(1.0 / 2.0)
    assert feats["second_half_missing_fraction"] == pytest.approx(2.0 / 3.0)


def test_single_sample_waveform() -> None:
    obs = extract_missingness_features(np.array([42.0]))
    assert obs == {
        "missing_fraction": 0.0,
        "longest_missing_run_fraction": 0.0,
        "first_half_missing_fraction": 0.0,
        "second_half_missing_fraction": 0.0,
    }
    miss = extract_missingness_features(np.array([np.nan]))
    assert miss == {
        "missing_fraction": 1.0,
        "longest_missing_run_fraction": 1.0,
        "first_half_missing_fraction": 1.0,
        "second_half_missing_fraction": 1.0,
    }


def test_empty_waveform_rejection() -> None:
    with pytest.raises(ValueError, match="empty"):
        extract_missingness_features(np.array([], dtype=np.float64))


def test_infinite_value_rejection() -> None:
    with pytest.raises(ValueError, match="infinite"):
        extract_missingness_features(np.array([1.0, np.inf, 3.0]))
    with pytest.raises(ValueError, match="infinite"):
        extract_missingness_features(np.array([1.0, -np.inf, np.nan]))


def test_multidimensional_input_rejection() -> None:
    with pytest.raises(ValueError, match="1D"):
        extract_missingness_features(np.zeros((2, 3), dtype=np.float64))
    with pytest.raises(ValueError, match="1D"):
        extract_missingness_features(np.array(5.0))


def test_input_immutability() -> None:
    waveform = np.array([1.0, np.nan, 3.0, 4.0, np.nan], dtype=np.float64)
    snapshot = waveform.copy()
    _ = extract_missingness_features(waveform)
    assert np.array_equal(waveform, snapshot, equal_nan=True)


def test_deterministic_repeated_execution() -> None:
    waveform = np.array([np.nan, 1.0, np.nan, np.nan, 4.0, 5.0, np.nan], dtype=np.float64)
    first = extract_missingness_features(waveform)
    second = extract_missingness_features(waveform)
    assert first == second
    assert all(isinstance(v, float) and np.isfinite(v) for v in first.values())


def test_boolean_string_object_and_complex_rejection() -> None:
    with pytest.raises(ValueError, match="real numeric"):
        extract_missingness_features(np.array([True, False, True], dtype=bool))
    with pytest.raises(ValueError, match="real numeric"):
        extract_missingness_features(np.array(["1.0", "2.0", "3.0"]))
    with pytest.raises(ValueError, match="real numeric"):
        extract_missingness_features(np.array([1.0, None, 2.0], dtype=object))
    with pytest.raises(ValueError, match="real numeric"):
        extract_missingness_features(np.array([1.0 + 2.0j, 3.0 + 0.0j]))


def test_integer_dtype_accepted() -> None:
    waveform = np.array([1, 2, 3, 4], dtype=np.int64)
    feats = extract_missingness_features(waveform)
    assert feats == {
        "missing_fraction": 0.0,
        "longest_missing_run_fraction": 0.0,
        "first_half_missing_fraction": 0.0,
        "second_half_missing_fraction": 0.0,
    }
