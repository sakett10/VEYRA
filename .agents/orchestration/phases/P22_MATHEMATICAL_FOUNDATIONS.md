# P22.1: Mathematical Foundations and Independent Analysis of VEYRA

**Phase:** `P22.1`  
**Date:** 2026-12-01  
**Baseline Reference:** `HEAD a723b28` (`P01`–`P21`)  
**Scope:** Independent mathematical critique of `P09`–`P21` and formal mathematical specification, theorems, proofs, counterexamples, and complexity bounds for **Regime-Aware Evidence-Gated Conformal Reconstruction (RA-EGCR)**.

---

## 1. Notation & Problem Setting

Let $\mathcal{C} = \{1, \dots, M\}$ ($M = 14$) denote the set of physical sensor channels partitioned into $K = 5$ physical modalities:
$$\mathcal{M} = \{\text{Pressure } (\text{PS1--PS6}),\; \text{Power } (\text{EPS1}),\; \text{Flow } (\text{FS1--FS2}),\; \text{Temperature } (\text{TS1--TS4}),\; \text{Vibration } (\text{VS1})\}.$$
Virtual/derived channels (`CE`, `CP`, `SE`) are strictly excluded ($\mathcal{C}_{\text{virt}} = \emptyset$) to prevent target leakage (`D012`).

For each operating cycle $i \in \mathbb{N}$:
- $X_i \in (\mathbb{R} \cup \{\text{NaN}\})^{M \times d_s}$ ($d_s = 7$ cycle summary statistics: `mean`, `std`, `min`, `max`, `q25`, `q75`, `slope`) is the observed feature matrix, where $X_{i,j} \in (\mathbb{R} \cup \{\text{NaN}\})^{d_s}$ denotes channel $j$.
- $y_{i,j} \in \mathbb{R}$ is the true underlying cycle mean of channel $j$ (unobserved when channel $j$ is faulty or missing).
- $m_{i,j} \in \{0, 1\}$ is the sensor-fault / masking indicator ($m_{i,j} = 1$ if channel $j$ is faulty or masked).
- $g_i \in \mathcal{G}$ is the discrete operating regime (e.g., thermal/cooler state $g_i \in \{3, 20, 100\}$), estimated at inference time as $\hat{g}_i = \arg\max_{g \in \mathcal{G}} \hat{p}_g(X_i^{\text{obs}})$ without access to ground-truth `profile.txt` labels.
- $X_i^{(-j)}$ denotes $X_i$ with all features of channel $j$ and all channels flagged faulty ($m_{i,k}=1$) set to $\text{NaN}$.
- $X_i^{\text{xm}(j)}$ denotes $X_i^{(-j)}$ with all channels in the same physical modality $\mathcal{M}(j)$ as $j$ additionally set to $\text{NaN}$ (strict cross-modal evidence).

---

## 2. Mathematical Limitations of Existing P09–P21 Methods

### 2.1 Existing Heteroscedastic Conformal Prediction (`P10` / `P21`)
In `HeteroscedasticConformalEstimator` (`src/veyra/reliability/heteroscedastic_uncertainty.py`):
- A per-channel difficulty model $\hat{\sigma}_j(x) = \max(\exp(\hat{f}_j(x)) - \epsilon, 0.05 \sigma_j)$ is fit on out-of-fold (OOF) `train` residuals using random neighbor masking `mask_prob = 0.15`.
- A single global quantile $q_j$ per sensor $j$ is calibrated on `val` rows where `fault_mask_j == 1`.

**Mathematical Limitations:**
1. **Exchangeability Violation Across Regimes:** `train`, `val`, and `test` are partitioned by disjoint contiguous `group_id`s (`D013`). Within `test`, `group_id = 9` (`cooler = 3`, $n=127$) exhibits a residual tail shift ($q_{0.90}$ normalized residual $2.16\times$–$2.46\times$ higher than `val` on `PS1`, `TS2`, `VS1`), causing `group_id = 9` coverage to drop to $0.8110$, `TS2` to $0.75$, and `PS1` to $0.76$ (`P21.1`). A global per-sensor quantile $q_j$ cannot adapt to regime-dependent tail heaviness.
2. **Whole-Modality Masking Shift:** At `mask_prob = 0.15`, the probability that all $5$ other pressure channels are simultaneously masked during OOF difficulty training is $0.15^5 \approx 7.6 \times 10^{-5}$. Consequently, $\hat{\sigma}_j(x)$ severely underestimates scale under `CrossModalOnly` masking, yielding test coverages of $0.351$ on `PS2` and $0.552$ on `TS2` (`P21.2`).
3. **Uncontrolled Calibration Sample Size:** Calibrating only on `val` rows with `fault_mask_j == 1` yields $n_j \in [40, 58]$ globally and $n(g, j) \in [7, 29]$ per `(cooler, sensor)` cell. For $n(g,j) \in \{7, 8\}$ at $\alpha = 0.10$, $\lceil (n+1)(1-\alpha) \rceil > n$, so the finite-sample cell quantile does not exist (collapses to $+\infty$).

### 2.2 Group-Conditional vs. Sensor-Specific Calibration
- **Sensor-specific calibration** ($q_j$) pools across regimes, achieving higher sample size $n_j$ at the cost of mixing heterogeneous residual distributions $F_{S \mid g, j}$ across operating regimes $g$.
- **Group-conditional (Mondrian) calibration** ($q(g, j)$) targets conditional coverage $\mathbb{P}(Y \in C(X) \mid G = g, J = j) \ge 1 - \alpha$, but suffers from **sparse-cell breakdown** when $n(g, j) < \lceil 1/\alpha - 1 \rceil$ and **regime-misclassification leakage** when $\hat{g}(X) \ne g$.

### 2.3 Cross-Modal Reconstruction (`P11` / `P21`)
`CrossSensorHGBReconstructor` outputs a single point estimate $\hat{y}_{i,j}$ without:
- An independent cross-modal pathway check (agreement between all-healthy-donor reconstruction and strict cross-modality reconstruction),
- Physical plausibility / domain-support checks, or
- Explicit separation of `ACCEPT`, `DEGRADED`, and `REJECT` decisions (currently binary `abstain` based only on `n_healthy < 8` or `width > ratio * sigma_j`).

### 2.4 Reliability Estimation (`P09` / `P16` / `P20`)
In `UnifiedVeyraPipeline._compute_dynamic_reliability_and_fusion`:
$$r_{i,j}^{\text{obs}} = (1 - \hat{p}_{i,j}^{\text{fault}}) \cdot \exp\!\left(-0.1 \max(0, |z_{i,j}^{\text{cons}}| - 2)\right).$$
**Mathematical Limitation (Double-Counting):** `ConsistencyAwareDetector` already ingests `consistency_abs_z` ($|z_{i,j}^{\text{cons}}|$) as a feature when predicting $\hat{p}_{i,j}^{\text{fault}}$. Multiplying $(1 - \hat{p}_{i,j}^{\text{fault}})$ by $\exp(-0.1\max(0, |z_{i,j}^{\text{cons}}|-2))$ double-counts the same cross-sensor residual evidence. Furthermore, $r_{i,j}$ is an uncalibrated heuristic score, not a calibrated posterior probability $\mathbb{P}(\text{healthy} \mid X_i)$. It also ignores operating-regime uncertainty $H(\hat{p}_g)$ and correlated donor failures.

### 2.5 Missing-Not-At-Random (MNAR) Observations
When missingness is caused by sensor faults or extreme operating regimes (MNAR: $\mathbb{P}(m_{i,j}=1 \mid y_{i,j}, X_i) \ne \mathbb{P}(m_{i,j}=1 \mid X_i^{(-j)})$), conditioning solely on $X_i^{(-j)}$ without modeling regime or donor correlation can bias $\hat{y}_{i,j}$ toward normal operating regimes. Under benign MCAR/MAR missingness, cross-sensor conditional expectation $\mathbb{E}[Y_{i,j} \mid X_i^{(-j)}]$ remains unbiased if donors are healthy.

### 2.6 Multiple Simultaneous Failures & Correlated Donor Failures
Counting raw healthy sensors $n_{\text{healthy}} = \sum_{k \ne j} (1 - m_{i,k})$ treats all donors as equally informative. Losing all $5$ other pressure sensors (`n_healthy = 8`, `PS` modality completely missing) is far more damaging to `PS1` reconstruction than losing $1$ sensor from each of $5$ modalities (`n_healthy = 9`), because intra-modality correlation is high.

### 2.7 Sequential Sensor Recovery (`P16` / `P21`)
`SensorRecoveryMonitor.step` checks single-cycle conditions (`fault_prob < thresh` and `|obs - rec| <= conformal_hw`) for `K=3` cycles, but:
1. Does not track a sequential drift/bias accumulator (e.g., EWMA/CUSUM of normalized residuals) across the recovery window, allowing oscillating bias just below `conformal_hw` to pass;
2. Does not track repeated recovery attempts (oscillation / chattering between `QUARANTINED` and `RECOVERING`);
3. Lacks formal state-transition proofs in the codebase.

### 2.8 Distribution Shift
Disjoint `group_id`s between `val` and `test` plus lag-1..3 temporal autocorrelation mean that exchangeability holds only approximately within regimes, never strictly across unseen regime combinations. Formal finite-sample guarantees must explicitly state the within-regime exchangeability assumption and treat cross-regime generalization as an empirical property.

---

## 3. Formal Specification of RA-EGCR

### 3.1 Operating-Regime Estimator
- **Input:** $X_i^{\text{obs}} \in (\mathbb{R} \cup \{\text{NaN}\})^{M \times d_s}$ (masked physical sensor features; no `profile.txt` labels).
- **Output:** Regime probability vector $\hat{p}(X_i^{\text{obs}}) \in \Delta^{|\mathcal{G}|-1}$, predicted regime $\hat{g}_i = \arg\max_{g \in \mathcal{G}} \hat{p}_g(X_i^{\text{obs}})$, and normalized regime entropy $H_{\text{reg}}(X_i^{\text{obs}}) = -\frac{1}{\log |\mathcal{G}|} \sum_{g \in \mathcal{G}} \hat{p}_g \log \hat{p}_g \in [0, 1]$.
- **Objective:** Multi-class cross-entropy loss on `train` healthy cycles augmented with both random sensor masking ($p_{\text{mask}} = 0.20$) and whole-modality masking:
  $$\mathcal{L}_{\text{reg}}(\theta) = -\frac{1}{N_{\text{tr}}} \sum_{i=1}^{N_{\text{tr}}} \sum_{g \in \mathcal{G}} \mathbb{I}(g_i = g) \log \hat{p}_g(\tilde{X}_i; \theta).$$
- **Complexity:** Training $O(T_{\text{tree}} N_{\text{tr}} M d_s \log N_{\text{tr}})$; Inference $O(T_{\text{tree}} D_{\text{depth}})$ per cycle.

### 3.2 Regime-Aware Conformal Calibration (`RA-Conformal`)
For target sensor $j \in \mathcal{C}$ and calibration sample $i$ in regime $g$:
- **Nonconformity Score:**
  $$S(i, j) = \frac{|y_{i,j} - \hat{y}_{i,j}|}{\max(\hat{\sigma}_{i,j}, \epsilon_j)}, \quad \epsilon_j = 0.05 \sigma_j^{\text{train}}.$$
- **Group-Specific Quantile:** Let $n(g, j)$ be the number of calibration samples in cell $(g, j)$ and $S_{(1),j} \le \dots \le S_{(n(g,j)),j}$ be the order statistics of $\{S(i,j) : g_i = g\}$. Define:
  $$k(g, j) = \left\lceil (n(g, j) + 1)(1 - \alpha) \right\rceil.$$
  If $k(g, j) \le n(g, j)$ (equivalently $n(g, j) \ge \lceil \frac{1-\alpha}{\alpha} \rceil = 9$ for $\alpha = 0.10$):
  $$q(g, j) = S_{(k(g,j)), j}.$$
- **Sparse-Group Conservative Fallback:** If $k(g, j) > n(g, j)$ (sparse cell), we do **not** silently borrow an unrelated distribution and claim group-specific guarantees. Instead, we set:
  $$q_{\text{eff}}(g, j) = \begin{cases} \max\{S_{(n(g,j)), j},\; q_{\text{sensor}}(j)\} & \text{if } 1 \le n(g, j) < \lceil \frac{1-\alpha}{\alpha} \rceil, \\ q_{\text{sensor}}(j) & \text{if } n(g, j) = 0, \end{cases}$$
  and explicitly set `sparse_fallback = True`, which forces the evidence gate to downgrade `ACCEPT` $\to$ `DEGRADED` (or `REJECT` if $q_{\text{sensor}}(j)$ violates the width gate).
- **Regime-Uncertain Conservative Fallback:** If $\max_{g} \hat{p}_g(X_i^{\text{obs}}) < \tau_{\text{reg}}$ (default $0.70$), we take the conservative envelope over plausible regimes $\mathcal{G}_{\text{plaus}}(X_i) = \{g : \hat{p}_g(X_i) \ge 0.10\}$:
  $$q_{\text{eff}}(X_i, j) = \max_{g \in \mathcal{G}_{\text{plaus}}(X_i)} q_{\text{eff}}(g, j),$$
  and flag `regime_uncertain = True` (`DEGRADED`).
- **Prediction Interval:**
  $$C(X_i, j) = \left[\hat{y}_{i,j} - q_{\text{eff}}(\hat{g}_i, j)\hat{\sigma}_{i,j},\; \hat{y}_{i,j} + q_{\text{eff}}(\hat{g}_i, j)\hat{\sigma}_{i,j}\right].$$

#### Theorem 1 (Finite-Sample Group-Conditional Coverage)
*Assume that for a fixed regime $g \in \mathcal{G}$ and sensor $j \in \mathcal{C}$, the calibration nonconformity scores $\{S(i,j)\}_{i=1}^{n(g,j)}$ and test score $S(n(g,j)+1, j)$ are exchangeable conditional on $(G = g, J = j)$, and that $n(g, j) \ge \lceil \frac{1-\alpha}{\alpha} \rceil$. Then:*
$$\mathbb{P}\!\left(Y_{\text{test}, j} \in C(X_{\text{test}}, j) \;\middle|\; G_{\text{test}} = g, \hat{g}(X_{\text{test}}) = g\right) \ge 1 - \alpha.$$
*Moreover, if ties occur with probability $0$, this probability is bounded above by $1 - \alpha + \frac{1}{n(g,j)+1}$.*

**Proof:**
By definition of $C(X_{\text{test}}, j)$, $Y_{\text{test}, j} \in C(X_{\text{test}}, j) \iff S(\text{test}, j) \le q(g, j) = S_{(k(g,j)), j}$, where $k(g,j) = \lceil (n(g,j)+1)(1-\alpha) \rceil \le n(g,j)$.
Under within-group exchangeability of $(S(1,j), \dots, S(n(g,j), j), S(\text{test}, j))$, the rank of $S(\text{test}, j)$ among the $n(g,j)+1$ variables is uniformly distributed on $\{1, \dots, n(g,j)+1\}$ (with conservative tie-breaking). Therefore:
$$\mathbb{P}\!\left(S(\text{test}, j) \le S_{(k(g,j)), j} \;\middle|\; G = g\right) \ge \frac{k(g,j)}{n(g,j)+1} = \frac{\lceil (n(g,j)+1)(1-\alpha) \rceil}{n(g,j)+1} \ge 1 - \alpha.$$
$\blacksquare$

#### Proposition 2 (Regime-Misclassification Coverage Bound)
*Suppose within-group exchangeability holds for each true regime $g \in \mathcal{G}$ with $n(g,j) \ge \lceil \frac{1-\alpha}{\alpha} \rceil$, and let $\delta_{\text{reg}} = \mathbb{P}(\hat{g}(X_{\text{test}}) \ne G_{\text{test}})$ be the regime misclassification probability. Then marginal coverage satisfies:*
$$\mathbb{P}\!\left(Y_{\text{test}, j} \in C(X_{\text{test}}, j)\right) \ge (1 - \alpha)(1 - \delta_{\text{reg}}) \ge 1 - \alpha - \delta_{\text{reg}}.$$

**Proof:**
By the law of total probability:
$$\mathbb{P}(Y_{\text{test}, j} \in C) \ge \mathbb{P}(Y_{\text{test}, j} \in C \mid \hat{g} = G)\,\mathbb{P}(\hat{g} = G) = \sum_{g \in \mathcal{G}} \mathbb{P}(Y_{\text{test}, j} \in C \mid G=g, \hat{g}=g)\,\mathbb{P}(G=g, \hat{g}=g) \ge (1-\alpha)(1 - \delta_{\text{reg}}) \ge 1 - \alpha - \delta_{\text{reg}}.$$
$\blacksquare$

**Counterexample / Failure Conditions:**
1. *Unseen Regime Shift:* In `VEYRA`, `group_id = 9` is a held-out `cooler = 3` group whose residual distribution $F_{S \mid \text{group}=9}$ differs from `val` `cooler = 3` groups (`1`, `11`), violating within-regime exchangeability. Theorem 1 does not guarantee $1-\alpha$ coverage on `group_id = 9` individually.
2. *Sparse Calibration Cell:* If $n(g, j) = 7$ and $\alpha = 0.10$, $k(g,j) = 8 > 7$, so Theorem 1 does not apply without fallback.
3. *Multiple-Comparison Effects:* Joint coverage across $M = 14$ sensors simultaneously is bounded by Bonferroni as $\ge 1 - M\alpha$ (not $1 - \alpha$); per-sensor intervals are marginal per sensor, not simultaneous confidence bands.

### 3.3 Dual-Pathway Evidence-Gated Reconstruction (`ACCEPT` / `DEGRADED` / `REJECT`)
For each masked/faulty target sensor $j$:
- **Pathway A (Primary):** $\hat{y}_{i,j}^{(A)} = f_j^{(A)}(X_i^{(-j)})$ trained with mixed random + whole-modality masking augmentation.
- **Pathway B (Strict Cross-Modal):** $\hat{y}_{i,j}^{(B)} = f_j^{(B)}(X_i^{\text{xm}(j)})$ using *only* sensors from other physical modalities $\mathcal{M} \setminus \{\mathcal{M}(j)\}$.
- **Evidence Gate Conditions:**
  1. *Donor Sufficiency:* $n_{\text{healthy}}(i) \ge n_{\min}$ (default $8$) AND at least $1$ non-target modality has a healthy sensor.
  2. *Physical Plausibility:* $\hat{y}_{i,j}^{(A)} \in [y_{j,\min}^{\text{train}} - \gamma \sigma_j, \; y_{j,\max}^{\text{train}} + \gamma \sigma_j]$ (default $\gamma = 1.0$).
  3. *Uncertainty Width Gate:* Normalized width $w_{i,j} / \sigma_j \le r_{\text{reject}}$ (default $0.60$), with tight acceptance $w_{i,j} / \sigma_j \le r_{\text{accept}}$ (default $0.45$).
  4. *Pathway Agreement Gate:* Normalized pathway discrepancy
     $$d_{i,j}^{\text{path}} = \frac{|\hat{y}_{i,j}^{(A)} - \hat{y}_{i,j}^{(B)}|}{\max(\frac{1}{2} w_{i,j},\; 0.05 \sigma_j)} \le \tau_{\text{agree}} \quad (\text{default } 2.0).$$
- **Decision Rule:**
  - `REJECT`: Any of (Donor Sufficiency fails), (Physical Plausibility fails), or ($w_{i,j} / \sigma_j > r_{\text{reject}}$). Fused value is NOT silently imputed from an unreliable regressor; `reliability = 0.0`.
  - `DEGRADED`: Not `REJECT`, and any of ($w_{i,j} / \sigma_j > r_{\text{accept}}$), ($d_{i,j}^{\text{path}} > \tau_{\text{agree}}$), (`sparse_fallback`), (`regime_uncertain`), or (all same-modality donors failed).
  - `ACCEPT`: All gates pass strictly.

**Limitation Disclosure (Risk Guarantee):** Because `val` and `test` have disjoint `group_id`s with temporal autocorrelation, an exact distribution-free selective-risk bound $\mathbb{E}[\ell(Y, \hat{Y}) \mid \text{ACCEPT}] \le R^*$ cannot be guaranteed analytically without i.i.d. assumptions; instead, thresholds $(r_{\text{accept}}, r_{\text{reject}}, \tau_{\text{agree}})$ are calibrated on `val` and empirically verified on `test`.

### 3.4 Non-Double-Counting Dynamic Reliability Model
To avoid double-counting `consistency_abs_z` (which is already inside `detector_prob` $\hat{p}_{i,j}^{\text{fault}}$), we decompose reliability into orthogonal factors:
- **When sensor $j$ is observed ($m_{i,j} = 0$ and finite):**
  $$r_{i,j}^{\text{obs}} = \text{clip}\!\left((1 - \hat{p}_{i,j}^{\text{fault}}) \cdot \left(1 - \lambda_{\text{reg}} H_{\text{reg}}(X_i)\right),\; 0,\; 1\right),$$
  where $\lambda_{\text{reg}} = 0.15$. Here $r_{i,j}^{\text{obs}}$ represents the *regime-adjusted probability of sensor health* (calibrated via `ConsistencyAwareDetector` on `val`).
- **When sensor $j$ is reconstructed ($m_{i,j} = 1$):**
  $$r_{i,j}^{\text{rec}} = \begin{cases} 0.0 & \text{if } \text{Gate} = \text{REJECT}, \\ \text{clip}\!\left(\kappa_{\text{gate}} \cdot (1 - \frac{w_{i,j}}{r_{\text{reject}} \sigma_j}) \cdot \eta_{\text{donor}}(i,j) \cdot (1 - \lambda_{\text{reg}} H_{\text{reg}}(X_i)),\; 0.05,\; \kappa_{\text{gate}}\right) & \text{otherwise}, \end{cases}$$
  where $\kappa_{\text{gate}} = 0.50$ for `ACCEPT`, $\kappa_{\text{gate}} = 0.25$ for `DEGRADED`, and $\eta_{\text{donor}}(i,j) \in [0.5, 1.0]$ penalizes correlated same-modality donor loss.

### 3.5 Sequential Sensor Recovery State Machine
States: $\mathcal{S} = \{\text{HEALTHY}, \text{DEGRADED}, \text{MISSING}, \text{QUARANTINED}, \text{RECOVERING}\}$.
At step $t$, with clean streak $c_t \in \mathbb{N}_0$, EWMA normalized residual $e_t = \beta \frac{|\text{obs}_t - \text{rec}_t|}{\max(\text{hw}_t, \epsilon)} + (1-\beta) e_{t-1}$ ($\beta = 0.5$):
- **Clean-Validation Predicate** $V_t$:
  $$V_t \iff (\neg \text{is\_missing}_t) \land (\text{Gate}_t \ne \text{REJECT}) \land (\hat{p}_t^{\text{fault}} < \theta_{\text{rec}}) \land (|\text{obs}_t - \text{rec}_t| \le \text{hw}_t) \land (e_t \le \tau_{\text{ewma}}).$$

#### Proposition 3 (Minimum Dwell Time & Strict Quarantine)
1. *Strict Quarantine:* Whenever $\text{is\_missing}_t = \text{True}$, the state transitions immediately to $\text{MISSING}$ with $c_{t+1} = 0$. Whenever $\text{Gate}_t = \text{REJECT}$ from $\text{QUARANTINED}/\text{MISSING}/\text{RECOVERING}$, the state transitions to $\text{QUARANTINED}$ with $c_{t+1} = 0$.
2. *Minimum Dwell Time:* Starting from $\text{QUARANTINED}$ or $\text{MISSING}$ ($c_0 = 0$), reaching $\text{HEALTHY}$ requires at least $K$ consecutive cycles with $V_t = \text{True}$ ($K = 3$ by default, or $K + \text{escalation}$ after repeated failures).
3. *False Re-admission Bound:* If an intermittent/persistent fault has single-cycle validation pass probability $\le p_f$ independently across cycles, the probability of false re-admission in a $K$-cycle window is at most $p_f^K$.

**Proof:**
(1) Follows directly from the transition guard: `is_missing` precedes all other branches and resets `clean_streak = 0`; `not V_t` from `{QUARANTINED, MISSING, RECOVERING}` resets `clean_streak = 0` and returns `QUARANTINED`.
(2) `clean_streak` increments by at most $+1$ per step iff $V_t = \text{True}$, and transitions to `HEALTHY` iff `clean_streak >= K`. Thus at least $K$ consecutive steps with $V_t = \text{True}$ are necessary.
(3) Under independent fault cycles with $\mathbb{P}(V_t = \text{True} \mid \text{fault}) \le p_f$, $\mathbb{P}(\bigcap_{t=1}^K \{V_t = \text{True}\}) \le p_f^K$. $\blacksquare$
