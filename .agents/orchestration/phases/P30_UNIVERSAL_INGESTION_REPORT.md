# P30 Universal Multi-Format Dataset Ingestion Report

## 1. Objective & Scope

Upgraded VEYRA's dataset ingestion architecture into a modular, extensible, security-hardened multi-format system under `src/veyra/product/ingestion/` and redesigned the `Workspace` import section in `dashboard/app.py`, while leaving all `RA-EGCR` algorithms, conformal calibration, reconstruction models, and benchmark results untouched.

## 2. Supported Formats

### Natively Supported (Installed Dependencies Verified)
- **Tabular Text:** `.csv`, `.tsv`, `.txt`, `.dat` (automatic encoding detection UTF-8/UTF-8-SIG/UTF-16/Latin-1, delimiter sniffing, comment-line skipping).
- **Semi-Structured:** `.json`, `.jsonl`, `.xml` (XXE-safe parser rejecting `<!DOCTYPE>` and `<!ENTITY>` declarations).
- **Columnar Binary:** `.parquet`, `.feather` (via `pyarrow 26.0.1`).
- **Scientific Arrays:** `.npy`, `.npz` (via `numpy 2.5.3` with `allow_pickle=False` and object-array rejection), `.mat` (via `scipy 1.18.1`).
- **`.32` Extension:**
  - Repository scan confirmed zero `.32` files exist in the VEYRA repository.
  - Text-encoded `.32` logs are parsed as delimited sensor tables (`32_text`).
  - Binary `.32` files (`32_binary`) are **never** silently guessed as float32/int32; they require an explicit `BinaryFormatSpec(n_channels, dtype, channel_names)`.
- **Compressed Archives:** `.zip`, `.tar`, `.tar.gz`/`.tgz`, `.gz` (in-memory extraction with path-traversal rejection, 100-file limit, 100 MB uncompressed limit, and 50x expansion-ratio bomb protection).
- **Native UCI Hydraulic Systems:** Raw `<CHANNEL>.txt` files (`PS1`–`PS6`, `EPS1`, `FS1`–`FS2`, `TS1`–`TS4`, `VS1`) individually, in multi-file uploads, or inside archives, automatically excluding virtual/target files (`CE`, `CP`, `SE`, `profile`) to prevent leakage.

### Dependency-Checked Optional Formats
- **Excel (`.xlsx`, `.xls`):** Supported via `ExcelSensorAdapter`, which checks `importlib.util.find_spec("openpyxl")` / `"xlrd"` and raises an explicit `UnsupportedFormatError` naming the missing package when absent (`openpyxl` and `xlrd` are not installed in this environment).
- **HDF5 (`.h5`, `.hdf5`):** Supported via `Hdf5SensorAdapter`, which checks `importlib.util.find_spec("h5py")` and raises an explicit `UnsupportedFormatError` naming `h5py` when absent (`h5py` is not installed in this environment).

## 3. Architecture & UI Changes

- **Ingestion Package (`src/veyra/product/ingestion/`):**
  - `base_adapter.py`, `format_detection.py`, `csv_adapter.py`, `text_adapter.py`, `json_adapter.py`, `excel_adapter.py`, `parquet_adapter.py`, `numpy_adapter.py`, `matlab_adapter.py`, `hdf5_adapter.py`, `binary_adapter.py`, `uci_adapter.py`, `archive_adapter.py`, `sensor_mapping.py`, `schema_detection.py`, `validation.py`, `registry.py`, `__init__.py`.
- **Exports (`src/veyra/product/__init__.py`):** Exported `ingest_uploaded_files`, `UniversalIngestionResult`, and `BinaryFormatSpec` alongside existing `validate_and_ingest_csv` and `ingest_manual_input`.
- **Dashboard (`dashboard/app.py`):** Replaced the CSV-only upload box in `_render_workspace` with an **Import Dataset** workflow supporting Single Dataset and Multiple Sensor Files modes, all supported extensions, Dataset Summary & Preview, Dataset Configuration (sensor mapping, timestamp selector, expected Hz, missing-data policy, optional binary `.32` spec), and **Validate and Analyse Dataset** while preserving the 3-section (`Workspace`, `Analysis`, `Demonstration`) navigation.

## 4. Verification Results

- `tests/test_universal_ingestion.py`: **20 passed in 4.55s** (CSV, TSV/TXT, DAT, JSON/JSONL/XML + XXE rejection, XLSX dependency check, Parquet/Feather, NPY/NPZ, MAT, HDF5 dependency check, `.32` text, `.32` binary rejection & explicit spec, ZIP + path traversal, TAR.GZ/GZ, multi-file alignment & mismatch, UCI native archive virtual-channel exclusion, unknown format, corrupted files, invalid/duplicate timestamps, sampling mismatch & missing sensors, size limit & `RAEGCRPipeline` schema check).
- `tests/test_p29_product.py` (3/3), `tests/test_final_csv_e2e.py` (1/1), `tests/test_t008_ingestion_and_splits.py` (6/6): **all passed** in the combined run.
- `tests/test_t021_dashboard_smoke.py`: **1 passed in 147.01s** when run standalone (note: timed out at the 150s AppTest cold-start limit during the combined multi-file pytest run).
- `git diff --check`: **0 issues** (exit code 0).

## 5. Known Limitations

1. `openpyxl`, `xlrd`, and `h5py` are not installed in the current Python environment; Excel and HDF5 adapters fail gracefully with actionable `UnsupportedFormatError` messages until those packages are installed.
2. `ruff` is not installed on PATH in this environment.
3. Cold-start Streamlit `AppTest` execution (`test_t021_dashboard_smoke.py`) takes ~147s (close to its 150s timeout) due to fitting `RAEGCRPipeline` on startup.
