# P23.8: Independent Mathematical Proof Review

**Phase:** `P23.8`  
**Date:** 2026-12-01  
**Reviewer:** Independent `research-agent` + Orchestrator Verification  
**Scope:** `P22_MATHEMATICAL_FOUNDATIONS.md`, `P23_MATHEMATICAL_AUDIT.md`, `src/veyra/ra_egcr/{conformal,pipeline,regime,gating}.py`.

---

## 1. Resolution of Product Bound $(1 - \alpha)(1 - \delta_{\text{reg}})$ vs. Union Bound $1 - \alpha - \delta_{\text{reg}}$

### What `P22_MATHEMATICAL_FOUNDATIONS.md` Claimed (`Disproved`)
- Theorem 1 (`lines 96-105`) assumed $G$-conditional exchangeability and concluded:
  $$\mathbb{P}(Y_{\text{test}, j} \in C(X_{\text{test}}, j) \mid G_{\text{test}} = g, \hat{g}(X_{\text{test}}) = g) \ge 1 - \alpha.$$
  This is **invalid**: conditioning on the test-side feature event $\{\hat{g}(X_{\text{test}}) = g\}$ without applying the same selection to the calibration set breaks rank symmetry between $S(\text{test}, j)$ and calibration scores.
- **Counterexample (`Uniform(0,1)`):** For $G \equiv 0$, $X_i = S_i = U_i \stackrel{\text{i.i.d.}}{\sim} \text{Uniform}(0,1)$, $\hat{g}(X) = \mathbb{I}\{X \le 0.10\}$ ($\delta_{\text{reg}} = 0.10$), $\alpha = 0.10$, and $q_G(1) = 0$: as $n \to \infty$, $\mathbb{P}(S_{\text{test}} \le q_G(0) \mid G_{\text{test}}=0, \hat{g}=0) \to 0.80/0.90 = 0.8889 < 0.90$, and marginal coverage $\to 0.80 = 1 - \alpha - \delta_{\text{reg}} < 0.81 = (1-\alpha)(1-\delta_{\text{reg}})$.
- Therefore, Proposition 2's $(1-\alpha)(1-\delta_{\text{reg}})$ bound is **disproved** unless an unproved conditional independence / positive quadrant dependence assumption holds between $\{S_{\text{test}} \le q_G(G_{\text{test}}, j)\}$ and $\{\hat{g}(X_{\text{test}}) = G_{\text{test}}\}$.

### What Holds Under True-$G$ Calibration (`Mathematically Proved` under $G$-Conditional Exchangeability)
- With $n(g,j) \ge \lceil (1-\alpha)/\alpha \rceil = 9$, $\mathbb{P}(S_{\text{test}} \le q_G(g,j) \mid G_{\text{test}}=g) \ge 1 - \alpha$, and by the union bound:
  $$\mathbb{P}(Y_{\text{test}, j} \in C(X_{\text{test}}, j)) \ge 1 - \alpha - \delta_{\text{reg}}.$$

### What Actually Holds in the Implementation (`pipeline.py:380-394`, `conformal.py:201-249`)
- `RAEGCRPipeline` calibrates cells by **predicted** regime $\hat{G}_i = \hat{g}(X_i^{\text{det-masked}})$ rather than true $G_i$.
- **Exact Conditional Event:** $\hat{G}_{\text{test}} = g$ (with `regime_uncertain` taking $\max$ over $\{pg : \hat{p}_{pg} \ge 0.10\}$, which always contains $\hat{g}_i$ since $\max \hat{p} \ge 1/3 > 0.10$, hence $q_{\text{eff}} \ge q(\hat{g}_i, j)$ pointwise).
- **Applicable Guarantee:** Under ideal joint `val`/`test` exchangeability with frozen `train` models and detector-matched masking ($n(\hat{g}, j) \ge 9$), Mondrian conformal prediction yields:
  $$\mathbb{P}(Y_{\text{test}, j} \in C(X_{\text{test}}, j) \mid \hat{G}_{\text{test}} = g) \ge 1 - \alpha \quad \text{and} \quad \mathbb{P}(Y_{\text{test}, j} \in C(X_{\text{test}}, j)) \ge 1 - \alpha,$$
  where $\delta_{\text{reg}}$ affects true-$G$ conditional coverage and interval efficiency rather than marginal coverage.

---

## 2. Status Classification

| Claim / Component | Classification |
| :--- | :--- |
| Finite-sample quantile $k = \lceil (n+1)(1-\alpha) \rceil$ & $n \ge 9$ threshold | **Mathematically Proved** |
| True-$G$ calibration union bound $1 - \alpha - \delta_{\text{reg}}$ (under $G$-exchangeability, $n \ge 9$) | **Mathematically Proved** |
| $\hat{G}$-conditional & marginal $1 - \alpha$ bound (under joint `val`/`test` exchangeability, $n \ge 9$) | **Mathematically Proved** |
| `P22` Theorem 1 ($\{G_{\text{test}}=g, \hat{g}=g\}$) & Proposition 2 product bound $(1-\alpha)(1-\delta_{\text{reg}})$ | **Unsupported / Disproved** |
| Literal finite-sample $1-\alpha$ coverage on VEYRA `test` (due to disjoint `group_id`s, lag-1..3 autocorrelation, `group_id=9` shift, `val`-calibrated detector) | **Unsupported** (empirical coverage `0.9291` is **Empirically Supported**) |
| Sparse-cell ($n < 9$) group-conditional $1-\alpha$ coverage | **Unsupported** (flagged `sparse_fallback=True` -> `DEGRADED`) |
