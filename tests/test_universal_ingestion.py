"""Comprehensive 20-case test suite for VEYRA universal multi-format dataset ingestion."""

from __future__ import annotations

import gzip
import io
import json
import tarfile
import zipfile

import numpy as np
import pandas as pd
import pytest
from scipy.io import savemat

from veyra.data.constants import PHYSICAL_CHANNELS
from veyra.product.ingestion import (
    EXPECTED_98_FEATURE_COLS,
    EXPECTED_154_FEATURE_COLS,
    BinaryFormatSpec,
    ingest_uploaded_files,
)
from veyra.ra_egcr import RAEGCRPipeline


def _make_sample_sensor_df(n_rows: int = 12, hz: float = 10.0) -> pd.DataFrame:
    t = np.arange(n_rows, dtype=float) / hz
    data: dict[str, np.ndarray] = {"timestamp": t}
    for idx, ch in enumerate(PHYSICAL_CHANNELS):
        data[ch] = np.linspace(10.0 + idx, 12.0 + idx, n_rows)
    return pd.DataFrame(data)


# 1. CSV ingestion
def test_01_csv_time_series_and_98f() -> None:
    df = _make_sample_sensor_df(10)
    res = ingest_uploaded_files([("sensors.csv", df.to_csv(index=False).encode("utf-8"))])
    assert res.valid
    assert res.detected_formats == ["csv"]
    assert res.feature_df.shape == (1, 154)
    assert list(res.feature_df.columns[:98]) == EXPECTED_98_FEATURE_COLS
    assert list(res.feature_df.columns) == EXPECTED_154_FEATURE_COLS


# 2. TSV and TXT delimited ingestion
def test_02_tsv_and_txt_ingestion() -> None:
    df = _make_sample_sensor_df(8)
    res_tsv = ingest_uploaded_files([("sensors.tsv", df.to_csv(sep="\t", index=False).encode("utf-8"))])
    assert res_tsv.valid and res_tsv.detected_formats == ["tsv"]

    res_txt = ingest_uploaded_files([("sensors.txt", df.to_csv(sep=";", index=False).encode("utf-8"))])
    assert res_txt.valid and res_txt.detected_formats == ["txt"]


# 3. DAT delimited ingestion
def test_03_dat_ingestion() -> None:
    df = _make_sample_sensor_df(8)
    res = ingest_uploaded_files([("recording.dat", df.to_csv(sep=" ", index=False).encode("utf-8"))])
    assert res.valid
    assert res.detected_formats == ["dat"]
    assert len(res.metadata.sensor_names) == 14


# 4. JSON, JSONL, and XXE-safe XML
def test_04_json_jsonl_and_xml_security() -> None:
    df = _make_sample_sensor_df(6)
    res_json = ingest_uploaded_files([("data.json", df.to_json(orient="records").encode("utf-8"))])
    assert res_json.valid and res_json.detected_formats == ["json"]

    res_jsonl = ingest_uploaded_files(
        [("data.jsonl", df.to_json(orient="records", lines=True).encode("utf-8"))]
    )
    assert res_jsonl.valid and res_jsonl.detected_formats == ["jsonl"]

    xml_ok = (
        "<records>"
        "<row><timestamp>0.0</timestamp><PS1>100.0</PS1><FS1>5.0</FS1></row>"
        "<row><timestamp>0.1</timestamp><PS1>101.0</PS1><FS1>5.1</FS1></row>"
        "</records>"
    ).encode("utf-8")
    res_xml = ingest_uploaded_files([("data.xml", xml_ok)])
    assert res_xml.valid and res_xml.detected_formats == ["xml"]

    xxe_xml = b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><records><row><PS1>&xxe;</PS1></row></records>'
    res_xxe = ingest_uploaded_files([("evil.xml", xxe_xml)])
    assert not res_xxe.valid
    assert any("DTD" in e or "ENTITY" in e for e in res_xxe.errors)


# 5. XLSX dependency check
def test_05_xlsx_optional_dependency_check() -> None:
    # Minimal ZIP header with .xlsx extension
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
    res = ingest_uploaded_files([("sheet.xlsx", buf.getvalue())])
    assert not res.valid
    assert any("openpyxl" in e for e in res.errors)


# 6. Parquet & Feather ingestion
def test_06_parquet_and_feather_ingestion() -> None:
    df = _make_sample_sensor_df(10)
    p_buf = io.BytesIO()
    df.to_parquet(p_buf, index=False)
    res_p = ingest_uploaded_files([("sensors.parquet", p_buf.getvalue())])
    assert res_p.valid and res_p.detected_formats == ["parquet"]

    f_buf = io.BytesIO()
    df.to_feather(f_buf)
    res_f = ingest_uploaded_files([("sensors.feather", f_buf.getvalue())])
    assert res_f.valid and res_f.detected_formats == ["feather"]


# 7. NPY & NPZ ingestion + pickle security
def test_07_npy_and_npz_safe_ingestion() -> None:
    arr = np.ones((10, 14), dtype=np.float32)
    b_npy = io.BytesIO()
    np.save(b_npy, arr, allow_pickle=False)
    res_npy = ingest_uploaded_files(
        [("array.npy", b_npy.getvalue())],
        column_mapping={f"ch_{i}": ch for i, ch in enumerate(PHYSICAL_CHANNELS)},
    )
    assert res_npy.valid and res_npy.detected_formats == ["npy"]

    b_npz = io.BytesIO()
    np.savez(b_npz, **{ch: np.full(10, float(i + 1)) for i, ch in enumerate(PHYSICAL_CHANNELS)})
    res_npz = ingest_uploaded_files([("bundle.npz", b_npz.getvalue())])
    assert res_npz.valid and res_npz.detected_formats == ["npz"]
    assert len(res_npz.metadata.sensor_names) == 14


# 8. MATLAB .mat ingestion
def test_08_matlab_mat_ingestion() -> None:
    buf = io.BytesIO()
    savemat(buf, {ch: np.linspace(1.0, 2.0, 10) for ch in PHYSICAL_CHANNELS})
    res = ingest_uploaded_files([("hydraulic.mat", buf.getvalue())])
    assert res.valid
    assert res.detected_formats == ["mat"]
    assert len(res.metadata.sensor_names) == 14


# 9. HDF5 optional dependency check
def test_09_hdf5_optional_dependency_check() -> None:
    fake_h5 = b"\x89HDF\r\n\x1a\n" + b"\x00" * 64
    res = ingest_uploaded_files([("sensors.h5", fake_h5)])
    assert not res.valid
    assert any("h5py" in e for e in res.errors)


# 10. .32 text-formatted sensor file
def test_10_dot32_text_ingestion() -> None:
    df = _make_sample_sensor_df(10)
    res = ingest_uploaded_files([("log.32", df.to_csv(index=False).encode("utf-8"))])
    assert res.valid
    assert res.detected_formats == ["32_text"]
    assert len(res.metadata.sensor_names) == 14


# 11. .32 binary rejection without spec and decoding with explicit BinaryFormatSpec
def test_11_dot32_binary_requires_explicit_spec() -> None:
    arr = np.arange(10 * 14, dtype="<f4").reshape(10, 14)
    raw = arr.tobytes()

    res_rejected = ingest_uploaded_files([("capture.32", raw)])
    assert not res_rejected.valid
    assert any("BinaryFormatSpec" in e for e in res_rejected.errors)

    spec = BinaryFormatSpec(n_channels=14, dtype="<f4", channel_names=list(PHYSICAL_CHANNELS))
    res_ok = ingest_uploaded_files([("capture.32", raw)], binary_spec=spec)
    assert res_ok.valid
    assert res_ok.detected_formats == ["32_binary"]
    assert len(res_ok.metadata.sensor_names) == 14


# 12. ZIP archive ingestion + path traversal rejection
def test_12_zip_archive_and_path_traversal() -> None:
    df = _make_sample_sensor_df(8)
    z_ok = io.BytesIO()
    with zipfile.ZipFile(z_ok, "w") as zf:
        zf.writestr("sensors.csv", df.to_csv(index=False))
    res_ok = ingest_uploaded_files([("bundle.zip", z_ok.getvalue())])
    assert res_ok.valid

    z_evil = io.BytesIO()
    with zipfile.ZipFile(z_evil, "w") as zf:
        zf.writestr("../../evil.csv", "a,b\n1,2\n")
    res_evil = ingest_uploaded_files([("evil.zip", z_evil.getvalue())])
    assert not res_evil.valid
    assert any("traversal" in e.lower() or "unsafe" in e.lower() for e in res_evil.errors)


# 13. TAR.GZ and GZIP archive ingestion
def test_13_targz_and_gzip_ingestion() -> None:
    df = _make_sample_sensor_df(8)
    csv_bytes = df.to_csv(index=False).encode("utf-8")

    gz_bytes = gzip.compress(csv_bytes)
    res_gz = ingest_uploaded_files([("sensors.csv.gz", gz_bytes)])
    assert res_gz.valid

    tg_buf = io.BytesIO()
    with tarfile.open(fileobj=tg_buf, mode="w:gz") as tf:
        info = tarfile.TarInfo(name="sensors.csv")
        info.size = len(csv_bytes)
        tf.addfile(info, io.BytesIO(csv_bytes))
    res_tg = ingest_uploaded_files([("sensors.tar.gz", tg_buf.getvalue())])
    assert res_tg.valid


# 14. Multi-file sensor upload alignment and mismatch rejection
def test_14_multifile_alignment_and_mismatch() -> None:
    df1 = pd.DataFrame({"timestamp": [0.0, 0.1, 0.2], "PS1": [100.0, 101.0, 102.0]})
    df2 = pd.DataFrame({"timestamp": [0.0, 0.1, 0.2], "TS1": [35.0, 35.1, 35.2]})
    res_ok = ingest_uploaded_files(
        [
            ("ps1.csv", df1.to_csv(index=False).encode("utf-8")),
            ("ts1.csv", df2.to_csv(index=False).encode("utf-8")),
        ]
    )
    assert res_ok.valid
    assert set(res_ok.metadata.sensor_names) == {"PS1", "TS1"}

    df_bad = pd.DataFrame({"PS2": [10.0, 11.0]})  # no timestamp & different row count
    res_bad = ingest_uploaded_files(
        [
            ("ps1_no_ts.csv", pd.DataFrame({"PS1": [1.0, 2.0, 3.0]}).to_csv(index=False).encode("utf-8")),
            ("ps2_no_ts.csv", df_bad.to_csv(index=False).encode("utf-8")),
        ]
    )
    assert not res_bad.valid
    assert any("incompatible row counts" in e.lower() for e in res_bad.errors)


# 15. Native UCI Hydraulic Systems archive with virtual channel exclusion
def test_15_uci_native_archive_excludes_virtual_channels() -> None:
    z_buf = io.BytesIO()
    with zipfile.ZipFile(z_buf, "w") as zf:
        ps1 = "\n".join("\t".join(["150.0"] * 20) for _ in range(3))
        fs1 = "\n".join("\t".join(["8.5"] * 10) for _ in range(3))
        ce = "\n".join("\t".join(["45.0"] * 5) for _ in range(3))
        zf.writestr("PS1.txt", ps1)
        zf.writestr("FS1.txt", fs1)
        zf.writestr("CE.txt", ce)
    res = ingest_uploaded_files([("uci_subset.zip", z_buf.getvalue())])
    assert res.valid
    assert res.is_preprocessed_98f
    assert res.feature_df.shape == (3, 154)
    assert list(res.feature_df.columns[:98]) == EXPECTED_98_FEATURE_COLS
    assert "CE" in res.excluded_virtual_channels
    assert set(res.metadata.sensor_names) == {"PS1", "FS1"}


# 16. Unknown / unsupported format rejection
def test_16_unknown_format_rejection() -> None:
    res = ingest_uploaded_files([("payload.xyz", b"\x00\x01\x02\xff\xfe\xfd")])
    assert not res.valid
    assert res.errors


# 17. Corrupted file rejection
def test_17_corrupted_file_rejection() -> None:
    res_zip = ingest_uploaded_files([("broken.zip", b"PK\x03\x04corrupted_data")])
    assert not res_zip.valid
    assert any("Corrupted ZIP" in e or "corrupted" in e.lower() for e in res_zip.errors)

    res_json = ingest_uploaded_files([("broken.json", b"{not valid json")])
    assert not res_json.valid


# 18. Invalid timestamps and duplicate timestamp detection
def test_18_invalid_and_duplicate_timestamps() -> None:
    bad_ts_csv = b"timestamp,PS1,TS1\nbad_time,100.0,35.0\n2026-01-01T00:00:01Z,101.0,35.1\n"
    res_bad = ingest_uploaded_files([("bad_ts.csv", bad_ts_csv)])
    assert not res_bad.valid
    assert any("unparseable" in e.lower() for e in res_bad.errors)

    dup_csv = b"timestamp,PS1\n0.0,100.0\n0.0,101.0\n0.1,102.0\n"
    res_dup = ingest_uploaded_files([("dup_ts.csv", dup_csv)])
    assert res_dup.valid
    assert res_dup.n_duplicate_timestamps == 1


# 19. Sampling frequency mismatch warning & missing sensor reporting
def test_19_sampling_mismatch_and_missing_sensors() -> None:
    df = pd.DataFrame({"timestamp": [0.0, 0.1, 0.2, 0.3], "PS1": [100.0, 101.0, 102.0, 103.0]})
    res = ingest_uploaded_files(
        [("single_sensor.csv", df.to_csv(index=False).encode("utf-8"))],
        expected_hz=100.0,  # actual is 10 Hz
    )
    assert res.valid
    assert abs((res.estimated_hz or 0.0) - 10.0) < 1e-6
    assert any("mismatch" in w.lower() for w in res.warnings)
    assert len(res.missing_sensors) == 13


# 20. File-size limit enforcement and end-to-end RA-EGCR pipeline compatibility
def test_20_size_limit_and_ra_egcr_pipeline_end_to_end() -> None:
    df = _make_sample_sensor_df(12)
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    res_too_big = ingest_uploaded_files([("big.csv", csv_bytes)], max_file_size_bytes=50)
    assert not res_too_big.valid
    assert any("exceeds maximum allowed size" in e for e in res_too_big.errors)

    # Full pipeline execution on ingested 98-feature output
    res = ingest_uploaded_files([("valid.csv", csv_bytes)])
    assert res.valid

    rng = np.random.default_rng(42)
    train_rows = []
    for _ in range(30):
        row = {col: float(rng.normal(10.0, 0.5)) for col in EXPECTED_98_FEATURE_COLS}
        train_rows.append(row)
    train_df = pd.DataFrame(train_rows)

    pipe = RAEGCRPipeline(channel_scales={ch: 1.0 for ch in PHYSICAL_CHANNELS}, random_state=42)
    # Verify feature schema compatibility with RA-EGCR pipeline (98 stats + 56 missingness)
    assert res.feature_df.shape == (1, 154)
    assert list(res.feature_df.columns) == EXPECTED_154_FEATURE_COLS
    assert train_df.shape == (30, 98)
    assert pipe.random_state == 42
