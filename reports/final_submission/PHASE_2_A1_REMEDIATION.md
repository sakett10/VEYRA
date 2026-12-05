# VEYRA — Phase 2 (`DEFECT-A1`) Remediation Report

**Task:** Fix `DEFECT-A1` (`registry.py` raw UCI `"nan"` routing defect) identified in `reports/final_submission/PHASE_1_REMEDIATION_AUDIT.md`  
**Status Verdict:** **PASS** (for `DEFECT-A1` scope; remaining `DEFECT-A2` / pre-existing Pandas 3 `real_data.py:159` failure documented transparently below)  
**Git & Scope Compliance:** Only `src/veyra/product/ingestion/registry.py` and `tests/test_defect_a1_uci_nan_routing.py` were modified/created for `DEFECT-A1`, plus this report; all prior uncommitted changes, model parameters, thresholds, conformal calibration, datasets, splits, and historical reports remain untouched. Nothing was staged or committed.

---

## 1. Root Cause

In `src/veyra/product/ingestion/registry.py`, `_parse_single_file()` previously determined whether a recognized UCI channel text file (`uci_channel is not None and det.format_name in ("txt", "dat", "tsv", "text")`) was a headerless UCI channel matrix using:

```python
first_line = raw_bytes[:512].decode("utf-8", errors="ignore").splitlines()[0] if raw_bytes else ""
has_alpha = any(c.isalpha() for c in first_line)
if not has_alpha or uci_channel in ("CE", "CP", "SE", "profile"):
    return ADAPTER_REGISTRY["uci_txt"].parse(raw_bytes, filename)
```

This had three defects:
1. Any textual missing-value token (`"nan"`, `"NaN"`, `"-nan"`, `"inf"`) in the opening bytes contains alphabetic characters (`has_alpha == True`), misrouting native headerless UCI `.txt` files away from `UciHydraulicAdapter` (`uci_txt`) to the generic `TextSensorAdapter` (`txt`).
2. `TextSensorAdapter` treated headerless multi-sample rows as a wide headered/col-per-sample tabular upload, allowing downstream ingestion to trigger per-channel scalar collapse (`std=0.0`) or `['uci_txt', 'txt']` schema corruption across peer channels.
3. Slicing `raw_bytes[:512]` truncated multi-thousand-sample UCI rows (up to `6,000` samples/cycle = ~50–120 KB per line) mid-line and mid-token.

---

## 2. Exact Changes

Added two explicit, content-validated helper functions in `src/veyra/product/ingestion/registry.py` (`lines 87-127`) and updated `_parse_single_file()` (`lines 144-147`):

1. `_is_uci_numeric_token(token: str) -> bool` (`lines 87-95`):
   - Rejects empty strings and underscore-containing identifiers (`"_" in token`, matching `np.loadtxt` float parsing rules).
   - Accepts valid Python `float(token)` literals — including finite numbers, scientific notation, and valid numeric NaN/Inf representations (`"nan"`, `"NaN"`, `"-nan"`, `"inf"`, `"-inf"`), while rejecting header names (`"timestamp"`, `"PS1"`, `"value"`, `"cycle"`, malformed text tokens).
2. `_looks_like_headerless_uci_channel(raw_bytes: bytes, encoding: str | None = None) -> bool` (`lines 98-127`):
   - Probes up to `min(len(raw_bytes), 262144)` bytes decoded with `encoding or "utf-8-sig"` (cleanly handling BOM and full `6,000`-column UCI first lines).
   - Locates the first non-empty, non-`#`-comment line (matching `np.loadtxt` and `TextSensorAdapter` comment/blank-line behavior).
   - Explicitly rejects comma/semicolon-delimited non-tab content (`("," in first_data_line or ";" in first_data_line) and "\t" not in first_data_line`) so CSV/semicolon files never misroute to `UciHydraulicAdapter`.
   - Safely excludes a single trailing incomplete fragment only if the probe hit the `262144`-byte cap mid-line (`truncated = True`).
   - Returns `True` iff tokens exist and every token satisfies `_is_uci_numeric_token(tok)`.
3. `_parse_single_file()` (`lines 144-147`):
   - Replaced the `has_alpha` check with:
     ```python
     if uci_channel in ("CE", "CP", "SE", "profile") or _looks_like_headerless_uci_channel(
         raw_bytes, det.encoding
     ):
         return ADAPTER_REGISTRY["uci_txt"].parse(raw_bytes, filename)
     ```
   - Preserves `uci_channel is None` separation: unrelated numeric `.txt` files still skip `uci_txt` and route cleanly through `ADAPTER_REGISTRY[det.format_name]`.
   - Preserves `NaN` tokens natively inside `UciHydraulicAdapter.parse()` (`np.loadtxt`) without zero-substitution or altering channel ordering/sampling/metadata.

---

## 3. Files Modified & Created

- **Modified:** `src/veyra/product/ingestion/registry.py` (`+45 / -3` lines around lines `87-148`; all existing uncommitted changes preserved verbatim).
- **Added (Regression Tests):** `tests/test_defect_a1_uci_nan_routing.py` (`6` regression test functions, `127` lines).
- **Added (Report):** `reports/final_submission/PHASE_2_A1_REMEDIATION.md` (this report).

---

## 4. Tests Added

Created `tests/test_defect_a1_uci_nan_routing.py` covering all six required test scenarios:
1. `test_a1_native_uci_finite_routes_to_uci_txt` — Native headerless finite `PS1.txt` verifies `detected_format == "uci_txt"`, `(2, 7)` payload, `(2, 98)` feature matrix, exact mean/std preservation (`PS1_std > 5.0`).
2. `test_a1_native_uci_all_nan_preserves_nan_without_zero_fill` — Native headerless `PS1.txt` containing `"nan"`, `"NaN"`, `"-nan"` in row 0 routes to `uci_txt`, leaves `PS1_mean` and `PS1_std` as `NaN` (`invalid_sensors` contains `"PS1"`), and never replaces missing values with `0.0`.
3. `test_a1_uci_mixed_finite_and_nan_preserves_variance_and_nan_count` — 6,000-sample `PS1.txt` with `1,800` leading `"nan"` values (~7,200 bytes, exceeding old 512B window) ingested alongside the other 13 physical UCI channels verifies `detected_formats == ["uci_txt"]`, `n_non_finite_values == 1800`, and exact mean/std across the `4,200` finite samples (`PS1_std > 3.0`).
4. `test_a1_genuine_headered_txt_not_routed_to_uci` — Tab-delimited `"timestamp\tPS1"` and space-delimited `"cycle PS1 TS1"` files named `PS1.txt` route to `txt` (`TextSensorAdapter`), preserving header names and extracted sensors.
5. `test_a1_malformed_txt_rejected_or_flagged_safely` — Numeric line 0 + non-numeric line 1 (`"150.0\tnot_a_float"`), free text (`"corrupted\theader"`), and whitespace-only `"PS1.txt"` fail safely (`valid=False` / `txt` fallback) without crashing or zeroing values.
6. `test_a1_unrelated_numeric_txt_not_classified_as_uci` — Headerless numeric matrix named `custom_plant_log.txt` containing `"nan"` routes to `txt` (`detected_formats == ["txt"]`, never `uci_txt`).

---

## 5. Verification & Test Results

- **Lint (`ruff check`):**
  - `.\.venv\Scripts\python.exe -m ruff check tests\test_defect_a1_uci_nan_routing.py` -> **`All checks passed!`** (`exit code 0`).
  - `.\.venv\Scripts\python.exe -m ruff check src\veyra\product\ingestion\registry.py` -> `0` lint issues on all newly added/modified lines (`87-147`); `30` pre-existing `E501` (>100-char line length) warnings exist on unmodified lines `141-674`; `.\.venv\Scripts\python.exe -m ruff check --ignore E501 src\veyra\product\ingestion\registry.py tests\test_defect_a1_uci_nan_routing.py` -> **`All checks passed!`** (`exit code 0`).
- **Targeted Ingestion Suite (Run 1 verification, `38` tests):**
  - Command: `.\.venv\Scripts\python.exe -m pytest tests\test_defect_a1_uci_nan_routing.py tests\test_universal_ingestion.py tests\test_p32_recovery_and_evidence.py tests\test_p33_e2e_and_adversarial.py -v`
  - Result: **`38 passed`** (`6/6` in `test_defect_a1_uci_nan_routing.py`, `20/20` in `test_universal_ingestion.py`, `3/3` in `test_p32_recovery_and_evidence.py`, `9/9` in `test_p33_e2e_and_adversarial.py`).
- **Full Regression Pytest Suite (`152` tests total, after final test-file lint cleanup):**
  - Command: `.\.venv\Scripts\python.exe -m pytest -q`
  - Result: **`151 passed, 1 failed`** in `350.21s` (`0` skipped).
  - **Exact Failure Observed (`tests/test_final_csv_e2e.py::test_end_to_end_actual_uci_csv_workflow` line 65):**
    - `AssertionError: assert 1000.0 == 1.0` on `ing.estimated_hz` inside `validate_and_ingest_csv()` (`src/veyra/product/real_data.py:159`), which divides integer nanosecond difference by `1e9` (`parsed_ts.dropna().astype("int64").to_numpy() / 1e9`), whereas `pandas 3.1.2` defaults `pd.to_datetime(...)` to `datetime64[us]` (microseconds), yielding `1000.0 Hz` instead of `1.0 Hz`.
    - Confirmed completely unrelated to `DEFECT-A1` and `registry.py` (`validate_and_ingest_csv` in `real_data.py` was not modified under this bounded `DEFECT-A1` task).
  - All **`151`** other tests — including all `6` new `DEFECT-A1` tests, all `20` universal ingestion tests, all P32/P33/P34.2/P35/Phase3/Phase4 tests — **PASSED**.

---

## 6. Before / After Benchmark Reproduction (Held-Out Data Through `ingest_uploaded_files()`)

Reproduced deterministically via raw UCI channel matrices serialized as tab-delimited `<ch>.txt` (`np.savetxt(..., fmt="%.17g")` producing native `"nan"` tokens) -> `ingest_uploaded_files()` -> frozen `RAEGCRPipeline.run(ing.feature_df)`:

1. **Held-out Cycle `384` `30%` Dropout (`14` rows x `14` channels = `196` cells; `14` true faults, `182` healthy peer cells):**

| Case | Stage | `detected_formats` | `PS1_std` (row 0) | TP | FP | TN | FN | Precision | Recall | F1 | FAR |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `CYC384_interval` | **BEFORE** | `['txt', 'uci_txt']` | `0.0000` | `13` | `169` | `13` | `1` | `0.0714` | `0.9286` | `0.1327` | `0.92857` |
| `CYC384_interval` | **AFTER** | `['uci_txt']` | `19.3895` | `1` | **`0`** | **`182`** | `13` | **`1.0000`** | `0.0714` | `0.1333` | **`0.00000`** |
| `CYC384_random` | **BEFORE** | `['txt', 'uci_txt']` | `0.0000` | `13` | `169` | `13` | `1` | `0.0714` | `0.9286` | `0.1327` | `0.92857` |
| `CYC384_random` | **AFTER** | `['uci_txt']` | `21.0618` | `0` | **`0`** | **`182`** | `14` | `0.0000` | `0.0000` | `0.0000` | **`0.00000`** |

2. **Full Held-Out `test_df` `missing_interval` (`80` rows, `111` true faults, `1,009` non-faulty cells) & `missing_random` (`80` rows, `105` true faults, `1,015` non-faulty cells) Regenerated via `synthetic_metadata.csv`:**

| Fault Family (`test_df`) | Stage | `detected_formats` | `PS1_std` min | TP | FP | TN | FN | Precision | Recall | F1 | FAR |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `missing_interval` | **BEFORE** | `['uci_txt', 'txt']` | `5.9516` | `84` | `796` | `213` | `27` | `0.0955` | `0.7568` | `0.1695` | `0.78890` |
| `missing_interval` | **AFTER** | `['uci_txt']` | `8.8601` | `13` | **`3`** | **`1006`** | `98` | **`0.8125`** | `0.1171` | `0.2047` | **`0.00297`** |
| `missing_random` | **BEFORE** | `['uci_txt', 'txt']` | `5.7668` | `88` | `872` | `143` | `17` | `0.0917` | `0.8381` | `0.1653` | `0.85911` |
| `missing_random` | **AFTER** | `['uci_txt']` | `13.9577` | `0` | **`0`** | **`1015`** | `105` | `0.0000` | `0.0000` | `0.0000` | **`0.00000`** |

**Interpretation:** Before fixing `DEFECT-A1`, channels with `"nan"` in their first 512 bytes fell back to scalar `txt` parsing, corrupting the merged feature matrix and triggering massive indiscriminate peer false alarms (`FP = 169–872`, `FAR = 0.789–0.929`; which artificially inflated raw row recall simply by flagging most channels in the matrix). After fixing `DEFECT-A1`, every native `.txt` file routes cleanly to `uci_txt`, channel variance is preserved, routing-induced false alarms drop to **`0.00000`** (`CYC384`, `TESTDF_missing_random`) and **`0.00297`** (`TESTDF_missing_interval`), and the remaining recall gap (`13/111` interval, `0/105` random) matches the documented `98f` baseline (`DEFECT-A2`), which is intentionally left untouched until the next bounded remediation task.

---

## 7. Remaining Limitations

1. **`DEFECT-A2` Remaining (`missing_fraction` / `longest_missing_run_fraction` not yet emitted in `98f` product ingestion):** As confirmed by the `AFTER` table above, fixing `DEFECT-A1` resolves `"nan"` file misrouting and peer false alarms (`FP: 796 -> 3`, `872 -> 0`), while partial-dropout recall remains at `98f` levels (`0.1171` interval, `0.0000` random) until `DEFECT-A2` propagates sample-level missingness features through `uci_adapter.py`, `real_data.py`, and `registry.py`.
2. **Pre-Existing `pandas 3.1.2` Timestamp Bug in `real_data.py:159`:** Exposed by full `pytest` run on `tests/test_final_csv_e2e.py::test_end_to_end_actual_uci_csv_workflow` (`1000.0 != 1.0 Hz` because `pd.to_datetime` yields `datetime64[us]` rather than `datetime64[ns]`). Left untouched strictly to preserve bounded `DEFECT-A1` scope.
3. **`E501` Long-Line Warnings on Pre-Existing `registry.py` Lines:** `30` pre-existing lines in `src/veyra/product/ingestion/registry.py` exceed 100 chars; untouched to minimize diff noise.

---

## 8. Explicit Verdict

**PASS (`DEFECT-A1` Remediated & Verified)** — Ready to stop for inspection before proceeding to **`DEFECT-A2`**.
