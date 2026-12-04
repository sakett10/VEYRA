"""Documentation view: workflow, formats, 7-state evidence model, metric definitions & scope."""

from __future__ import annotations

from typing import Any

import streamlit as st


def render_documentation(system: dict[str, Any]) -> None:
    _ = system
    st.header("Documentation & System Reference")

    st.subheader("1. Core Analysis Workflow")
    st.markdown(
        "1. **Upload files (`Workspace`):** Upload a single multi-sensor table, multiple "
        "per-sensor files (such as UCI `PS1.txt`–`VS1.txt`), or a compressed archive.\n"
        "2. **Configure sensor mapping (`Workspace`):** Resolve unmapped columns and verify "
        "sampling rate and missing-data policy. Duplicate target mappings are rejected.\n"
        "3. **Inspect dataset (`Dataset inspection`):** Review full raw-sample scan statistics, "
        "per-channel distributions, waveforms, and severity-ordered data-quality findings.\n"
        "4. **Run analysis (`Workspace`):** Execute `RAEGCRPipeline` across all uploaded cycles "
        "(or abstain honestly if coverage/modality requirements are not met).\n"
        "5. **Review results (`Analysis results`):** Inspect system validity, per-sensor evidence "
        "states, reconstructions, split-conformal intervals, and export JSON/CSV reports."
    )

    st.subheader("2. Supported File Formats & Binary `.32` Policy")
    st.markdown(
        "- **Operational Formats:** `CSV`, `TSV`, `TXT`, `DAT`, `JSON`, `JSONL`, `XML` "
        "(XXE-protected), `Parquet`, `Feather`, `NPY`, `NPZ`, `MAT`, `ZIP`, `TAR`, `TAR.GZ`, "
        "`GZ`, and `.32`.\n"
        "- **Optional Formats:** Excel (`.xlsx`/`.xls`) requires `openpyxl`/`xlrd`; HDF5 "
        "(`.h5`/`.hdf5`) requires `h5py` (not installed in this environment).\n"
        "- **`.32` Handling:** Text-encoded `.32` files are parsed as delimited text. Binary "
        "`.32` files **never** guess `float32`/`int32`; you must supply an explicit channel "
        "count and numeric dtype (`BinaryFormatSpec`).\n"
        "- **Virtual Channel Exclusion (D012):** Derived UCI channels `CE`, `CP`, `SE`, and "
        "`profile.txt` are automatically excluded at ingestion to prevent circular leakage."
    )

    st.subheader("3. Coverage Eligibility & 7-State Sensor Evidence Model")
    st.markdown(
        "Cross-modal inference requires **at least 8 valid physical sensors** spanning **at "
        "least 3 distinct physical modalities** (`pressure`, `power`, `flow`, `temperature`, "
        "`vibration`).\n\n"
        "| Evidence State | Exact Condition & Meaning |\n"
        "|---|---|\n"
        "| `PRESENT_AND_HEALTHY` | Finite observed sensor, not flagged faulty, `recovery_state == HEALTHY`, and `score < 0.50 * threshold_c` (statistically consistent with cross-modal peers). |\n"
        "| `PRESENT_AND_SUSPECT` | Finite observed sensor, not flagged faulty, with elevated anomaly score `0.50 * threshold_c <= score < threshold_c` or in sequential `RECOVERING`/`SUSPECT` probation. |\n"
        "| `PRESENT_AND_DEGRADED` | Active anomaly passing `EvidenceGate` as `DEGRADED` (or sequential `DEGRADED` holdover); reconstruction accepted with reduced trust. |\n"
        "| `PRESENT_AND_QUARANTINED` | Active anomaly (`score >= threshold_c` or variance plausibility guard) or sequential `QUARANTINED` holdover; raw observation quarantined from fusion. |\n"
        "| `MISSING_FROM_UPLOAD` | Channel omitted from upload; reliability is `None` and never counted as a sensor fault. |\n"
        "| `PRESENT_BUT_INVALID` | Uploaded channel contained unparseable/non-numeric values (`reliability = None`). |\n"
        "| `INSUFFICIENT_EVIDENCE` | System `< 8` valid sensors or `< 3` modalities, unflagged `NaN`, or `< 8` healthy donor peers during `REJECT` abstention. |"
    )

    st.subheader("4. Metric Definitions, Calibration Status & Denominators")
    st.markdown(
        "| Metric | Calibration / Scope | Formula & Exact Benchmark Denominator |\n"
        "|---|---|---|\n"
        "| **Detector Anomaly Score** | Uncalibrated `[0, 1]` score | `ConsistencyAwareDetector` tree score combined with `_apply_std_plausibility_guard`; compared against validation F1 threshold `threshold_c` (`0.10`–`0.55`). Not a calibrated probability. |\n"
        "| **Reliability Score** | Heuristic `[0, 1]` weight | Observed: `(1 - score) * (1 - 0.15 * H_reg)`; Reconstructed: capped at `0.50` (`ACCEPT`), `0.25` (`DEGRADED`), `0.00` (`REJECT`). Not a probability. |\n"
        "| **Detection Precision / Recall** | Synthetic Benchmark (`test_df`) | `Precision = TP / (TP + FP) = 576 / 615`; `Recall = TP / (TP + FN) = 576 / 652` across `828` held-out rows (`348` parent cycles). |\n"
        "| **Non-Faulty Channel FAR** | Synthetic Benchmark (`test_df`) | `FP / (TN + FP) = 39 / 10,940 = 0.00356` across uncorrupted channels in `test_df`. |\n"
        "| **Observed UCI Alert Rate** | Observed Unlabelled UCI | Held-out out-of-sample `test` split: `5 / 4,872 = 0.00103` (`348` cycles). Full `2,205` cycles: `13 / 30,870 = 0.00042` (`84.2%` train/val in-sample; no native sensor-fault ground truth). |\n"
        "| **Normalized MAE (`TP` vs `Oracle`)** | Synthetic Benchmark (`test_df`) | `mean(|y_clean - y_hat| / sigma_train)`. Conditional `TP` (`y_true=1 & y_pred=1`, `n=576`): `0.0246`; Oracle-masked (`y_true=1`, `n=652`): `0.0287`. Paired 95% CIs resample independent `parent_cycle_index` clusters. |\n"
        "| **Split-Conformal Coverage** | Empirical Frequentist Coverage | Fraction of detected faulty test observations (`n=615`) where `y_clean in [lower, upper]`, calibrated on `val_df` (`alpha=0.10`). Macro sensor mean `0.9158`, micro pooled `565/615 = 0.9187` (`TP-only`: `540/576 = 0.9375`). |\n"
        "| **Train Channel Scale (`sigma_c`)** | Train-Only Normalization | Group-balanced law of total variance `sqrt(sum w_i * (std_i^2 + (mean_i - mu_w)^2))` over `1,419` non-purged primary `train` cycles (`max_diff = 1.11e-16`). |"
    )

    st.subheader("5. Scope & Safety Notice")
    st.info(
        "VEYRA is a research prototype developed on the UCI Condition Monitoring of Hydraulic "
        "Systems dataset (ID 447). It is not safety-certified for production industrial control. "
        "Uncertainty intervals are split-conformal estimates calibrated on held-out validation "
        "cycles, not calibrated probabilities of physical equipment failure."
    )
