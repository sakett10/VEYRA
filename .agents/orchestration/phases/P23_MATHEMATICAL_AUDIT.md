# P23.2: Mathematical Proof Audit

**Phase:** `P23.2`  
**Date:** 2026-12-01  
**Auditor:** Independent `research-agent` + Orchestrator Verification  
**Scope:** `.agents/orchestration/phases/P22_MATHEMATICAL_FOUNDATIONS.md`, `P22_METHOD_SPECIFICATION.md`, and `src/veyra/ra_egcr/{conformal,regime,gating,reliability,recovery,pipeline}.py`.

---

## 1. Summary of Findings

| Severity | Count | Summary |
| :--- | :---: | :--- |
| **Critical** | `2` | **C1:** Conditioning error in Theorem 1 / Proposition 2 (`{G_test = g, g_hat = g}`) & doc-vs-code mismatch (`va_regime["regime_id"]` vs true `g`). **C2:** Exchangeability violations (`parent_cycle_index` duplication `1.056x`, `include_healthy_masked=True` default in `conformal.py`, oracle-mask calibration vs detector-mask inference). |
| **High** | `2` | **H1:** Sparse-cell fallback (`n < 9`) lacks group-specific guarantee; `n = 0` hardcoded `q = 1.0` (fixed in P23.7 to `inf`). **H2:** Doc-vs-code mismatches (`reject_width_ratio` `0.60` vs `0.65`, `eta_donor` `[0.5, 1.0]` vs `[0.6, 1.0]`, EWMA `min(norm_res, 2.0)` clamp undocumented in `P22_MATHEMATICAL_FOUNDATIONS.md`). |
| **Medium** | `2` | **M1:** Proposition 3(3) independence assumption violated by lag-1..3 autocorrelation & EWMA state; saturated fault dwell is `K+1=4`. **M2:** `regime_uncertain` (`max_prob < 0.70`) plausible set (`prob >= 0.10`) can miss true regime if `max_prob >= 0.70` on a misclassified cycle; mild in-sample `regime_estimator_` reuse in `diagnoser_` OOF loop (`pipeline.py:385`). |
| **Low** | `3` | `recovery_attempts` not reset on `HEALTHY` return (fixed in P23.7); `~xm_finite` set to `0.0` in `gating.py` (fixed in P23.7); OOF difficulty `max_iter=120` vs full `150`. |
| **Verified** | `4` | Finite-sample quantile formula `ceil((n+1)*(1-alpha))` & `n >= 9`; `0.05 * sigma` scale floor; non-double-counting reliability; strict quarantine on missingness/`REJECT`. |

---

## 2. Critical & High Mathematical Details

### C1. Theorem 1 & Proposition 2 Conditioning Error
- In `P22_MATHEMATICAL_FOUNDATIONS.md:96-98`, Theorem 1 assumes exchangeability conditional on $(G=g, J=j)$ and concludes:
  $$\mathbb{P}(Y_{\text{test}, j} \in C(X_{\text{test}}, j) \mid G_{\text{test}}=g, \hat{g}(X_{\text{test}})=g) \ge 1-\alpha.$$
  Conditioning on the test-side event $\{\hat{g}(X_{\text{test}}) = g\}$ without applying the same conditioning to the calibration set breaks rank symmetry, so the intermediate $(1-\alpha)(1-\delta_{\text{reg}})$ bound in Proposition 2 (`lines 109, 113`) is unproved.
- **What actually holds:** Under $G$-conditional exchangeability, $\mathbb{P}(S(\text{test}, j) \le q(g, j) \mid G_{\text{test}} = g) \ge 1-\alpha$. By the union bound, $\mathbb{P}(S(\text{test}, j) \le q(G_{\text{test}}, j) \land \hat{g}(X_{\text{test}}) = G_{\text{test}}) \ge 1 - \alpha - \delta_{\text{reg}}$.
- **Doc-vs-Code Mismatch:** `RAEGCRPipeline.fit` (`pipeline.py:341-347`) passes predicted `va_regime["regime_id"]` ($\hat{g}_i$) to `fit_calibration`, yielding Mondrian coverage conditional on $\hat{g}(X_{\text{test}}) = \hat{g}$ rather than true $G = g$.

### C2. Exchangeability Violations in Conformal Calibration
1. **`parent_cycle_index` duplication:** Audited in `experiments/results/p23/p23_calibration_dedup_check.csv`: mean duplication factor across the 14 sensors in `val_df` fault rows is **`1.0564`** (range `1.0227` on `EPS1`/`FS2` to `1.1154` on `VS1`). Multiple fault variants sharing a `parent_cycle_index` share `y_true` and correlated donor features.
2. **Single-channel vs. multi-fault shift:** `conformal.py:179` defaulted `include_healthy_masked=True` (though `pipeline.py:286` defaulted to `False`), pooling 1-sensor-masked healthy rows with multi-fault rows and causing empirical under-coverage (`0.8756` mean, `0.8110` Group 9). Fixed in P23.7 to `False`.
3. **Oracle-mask calibration vs. detector-mask inference:** `fit_calibration` (`conformal.py:191-195`) masks `val_df` with ground-truth `fault_mask_*`, while `predict_regime` (`pipeline.py:341`) and test-time `run()` (`pipeline.py:424-426`) use detector-predicted masks. Any undetected donor fault at test time shifts residual distributions.

### H1 & H2. Edge Cases and Doc-vs-Code Discrepancies
- `n == 0` calibration cell previously returned `q = 1.0` (`conformal.py:216-222`); fixed in P23.7 to `float("inf")` so `EvidenceGate` rejects uncalibrated channels.
- `P22_MATHEMATICAL_FOUNDATIONS.md:128` lists `reject_width_ratio = 0.60` (code uses `0.65` in `gating.py:31`); `line 145` lists $\eta_{\text{donor}} \in [0.5, 1.0]$ (code uses `[0.60, 1.0]` in `reliability.py:62`); `line 149` omits the `min(norm_res, 2.0)` clamp (`recovery.py:66-68`).
