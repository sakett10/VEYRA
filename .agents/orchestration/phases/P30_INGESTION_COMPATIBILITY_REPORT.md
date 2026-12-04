# P30 Phase 1: Dataset & Ingestion Compatibility Report

**Date:** 2026-12-01  
**Scope:** Existing `dashboard/`, `src/veyra/product/real_data.py`, `src/veyra/data/ingestion.py`, UCI Hydraulic raw files, `.32` investigation, and environment dependency audit.

---

## 1. Existing Ingestion Architecture
- `src/veyra/data/ingestion.py` loads extracted UCI Hydraulic `.txt` files (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`) as tab-delimited `float64` matrices (`2205 x 6000/600/60`) and excludes virtual channels `CE`, `CP`, `SE` (`D012`).
- `src/veyra/product/real_data.py` provides `validate_and_ingest_csv()` and `ingest_manual_input()` for CSV DataFrames and manual entries.

## 2. `.32` Extension Findings
- **Repository check:** Zero `.32` files exist in the repository.
- **Safety policy:** Because `.32` is not a self-describing standard format, VEYRA inspects file content first:
  1. Valid UTF-8/ASCII delimited numeric text with `.32` extension is parsed via the text adapter with explicit provenance.
  2. Binary `.32` files are decoded as IEEE-754 `float32` **only** when the user explicitly supplies `BinaryFormatSpec(n_channels, dtype, endianness)`.
  3. Unconfigured raw binary `.32` files are **safely rejected** rather than silently cast to floats.

## 3. Environment Dependency Audit

| Category | Formats | Dependency Status | Support Level |
| :--- | :--- | :--- | :--- |
| **Delimited / Text** | `.csv`, `.tsv`, `.txt`, `.dat` | Python stdlib + `pandas` | **Fully Supported** |
| **Structured Text** | `.json`, `.jsonl`, `.xml` | Python stdlib (`json`, `xml.etree`) | **Fully Supported** (XXE-guarded) |
| **Columnar** | `.parquet`, `.feather` | `pyarrow 26.0.1` (installed) | **Fully Supported** |
| **Numerical** | `.npy`, `.npz` | `numpy 2.5.3` (`allow_pickle=False`) | **Fully Supported** |
| **MATLAB** | `.mat` | `scipy 1.18.1` (installed) | **Fully Supported** (v4/v5) |
| **Archives** | `.zip`, `.tar`, `.tar.gz`, `.gz` | Python stdlib (`zipfile`, `tarfile`, `gzip`) | **Fully Supported** (traversal & bomb guarded) |
| **Excel** | `.xls`, `.xlsx` | `openpyxl` / `xlrd` (**NOT INSTALLED**) | **Explicit Dependency Error** |
| **HDF5** | `.h5`, `.hdf5` | `h5py` (**NOT INSTALLED**) | **Explicit Dependency Error** |
