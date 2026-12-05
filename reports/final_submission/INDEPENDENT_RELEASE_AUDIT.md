# Independent Release Audit — VEYRA

**Date:** 2026-12-05  
**Repository:** `C:\Users\saket\Documents\VEYRA`  
**Git Baseline:** `main` @ `d8f71ad6cc27f5a49019080478aebdbdf9a88b49` (`STAGED_COUNT = 0`, `MODIFIED = 30`, `UNTRACKED = 31`)  
**Audit Verdict:** **`PASS (0 CRITICAL / 0 HIGH BLOCKERS)`**

---

## 1. Frozen Benchmark & Git Integrity Check

- **Raw UCI Archive (`data/raw/`):** Zero modified/untracked files; `condition+monitoring+of+hydraulic+systems.zip` SHA-256 and `profile.txt` SHA-256 both match `data/splits/manifest_metadata.json` (`archive_ok=True`, `profile_ok=True`).
- **Splits, Processed & Model Artifacts (`data/splits/`, `data/processed/`, `data/synthetic/`, `models/`):** `0` modified/untracked files.
- **Historical Reports (`reports/p34/`):** `0` modified files (`28/28` historical files intact; `reports/p34_2/terminology_metric_audit.md` is the live audit summary output).
- **Working Tree:** `30` modified tracked files and `31` untracked files (new defect regression tests, `reports/final_submission/` deliverables, UI transformation assets), **`0` staged changes**.

---

## 2. Independent Implementation & Metric Reproduction (`task-2243`)

1. **Feature Dimensions:**
   - Augmented base + missingness schema: **`154`** (`98` physical stats + `56` missingness features via `get_augmented_feature_columns()`), present across `val_df` and `test_df`.
   - Detector feature vector: **`182`** (`ConsistencyAwareDetector.feature_cols_`).
2. **Held-Out `test_df` Detection (`n = 828` cycles, `11,592` cells):**
   - `TP = 576`, `FP = 39`, `TN = 10,901`, `FN = 76`
   - `Precision = 0.9366`, `Recall = 0.8834`, `F1 = 0.9092`, `Cell FAR = 0.00356`
   - Pure-healthy held-out cycle alert rate (`n = 348`): `0.014368` (`5/348`).
3. **EvidenceGate `REJECT` Withholding Invariant (`n_rej = 24` masked slots):**
   - `gated_reconstructed_means` on `REJECT`: `100% NaN` (`grec_nan_on_rej = True`).
   - `gated_fused_means` on `REJECT`: `100% NaN` (`gfused_nan_on_rej = True`).
   - `median_fallback_mask` on `REJECT`: `100% True` (`fb_true_on_rej = True`).
4. **Sequential Recovery Held-Out Episodes (`episodes_df[split == 'test']`):**
   - `test_ep_05_TS2_genuine` (`TS2`): terminal `HEALTHY`, `recovery_validated = True`.
   - `test_ep_14_FS1_genuine` (`FS1`): terminal `HEALTHY`, `recovery_validated = True`.
   - `test_ep_09_PS5_false_intermittent` (`PS5`): terminal `QUARANTINED`, `recovery_validated = False`.
   - `test_ep_21_TS3_false_intermittent` (`TS3`): terminal `QUARANTINED`, `recovery_validated = False`.

---

## 3. Blocker Triage (Phase 2 Decision)

- **CRITICAL Blockers:** **0**
- **HIGH Blockers:** **0**
- **Known Medium/Low Disclosures (Documented, Non-Blocking):**
  - `5/14` channels remain empirically undercovered (`< 0.90`) on `test_df` (`PS2 0.882`, `EPS1 0.841`, `FS2 0.869`, `TS2 0.857`, `VS1 0.667`) — preserved without test tuning.
  - Coordinated unflagged 7-peer regime swaps evade per-channel detection (independent healthy-peer assumption explicitly disclosed).
  - Uncommitted working tree awaits explicit human Git commit approval prior to remote push.

Per Phase 2 freeze rules, **no code edits are warranted**; proceed directly to Phase 3 full verification.
