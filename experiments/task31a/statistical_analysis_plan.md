# QIT — Task 31A: Statistical Analysis Plan (SAP)

**Protocol Version:** `v1.0.0-task31a-canonical`  
**Document Type:** Formal Statistical Analysis Plan  
**Creation Date:** 2026-10-15  
**Canonical Status:** `PROTOCOL_FROZEN / NOT_EXECUTED`  
**Companion Documents:** [`preregistration.md`](preregistration.md), [`fixture_design.md`](fixture_design.md), [`resource_budget.md`](resource_budget.md)

---

## 1. Scope & Estimand Separation

In strict compliance with [`sources/AGENTS.md`](../../sources/AGENTS.md) and [`experiments/task30e/research_limitations.md`](../../experiments/task30e/research_limitations.md), this document pre-specifies all primary and secondary statistical estimands, decision thresholds, confidence intervals, and multiplicity control procedures prior to fixture generation and quantum execution.

Estimands are strictly separated:
- **Sample Median $\Delta P_F$** (the 50th percentile of observed sample differences) is reported as the empirical central tendency.
- **Hodges–Lehmann Pseudomedian** (the median of all pairwise Walsh averages $(X_i + X_j)/2$) is an associated location parameter and is **NOT** automatically treated as identical to the sample median; both estimands must be calculated and reported separately.
- **Success Proportion $\theta = \Pr(\Delta P_F > 0)$** is the primary binomial estimand.

---

## 2. Statistical Decision Hierarchy

To preserve the Family-Wise Error Rate (FWER) at $\alpha = 0.05$, a fixed two-gate sequential hierarchy is enforced:

```mermaid
flowchart TD
    G1["Gate 1: Primary Sign Test (T0: Pr(ΔP_F > 0) > 0.5)"] -->|p < 0.05 and S >= 22| G2["Gate 2: Secondary Family (T1, T2, T3 with Holm-Bonferroni)"]
    G1 -->|p >= 0.05 or S < 22| STOP["Primary Null Not Rejected: Secondary Tests Downgraded to Exploratory"]
```

### 2.1. Gate 1 — Primary Confirmatory Test ($T_0$)

- **Objective:** Establish whether fixed-angle XY-QAOA achieves consistent probability enrichment over the uniform one-hot baseline across the 32 unseen fixtures.
- **Hypotheses:**
  $$H_0^{(0)}: \Pr(\Delta P_F > 0) \le 0.5 \quad \text{vs.} \quad H_1^{(0)}: \Pr(\Delta P_F > 0) > 0.5$$
- **Test:** Exact one-sided Binomial Test (Sign Test).
- **Test Statistic:**
  $$S = \sum_{i=1}^{32} \mathbb{I}(\Delta P_{F, i} > 0)$$
- **Handling of Zero / Neutral Differences:** Any fixture with $\Delta P_F = 0$ is strictly assigned as non-positive ($\mathbb{I} = 0$), serving as evidence for $H_0$. The denominator remains fixed at $N = 32$.
- **Decision Threshold:** Rejection of $H_0^{(0)}$ requires $S \ge 22$ (exact $p = \sum_{k=22}^{32} \binom{32}{k} 0.5^{32} \approx 0.02508 \le 0.05$).
- **Gate Outcome:**
  - If $S \ge 22$ ($p < 0.05$): $H_0^{(0)}$ is rejected; the primary transfer effect is confirmed, and Gate 2 is unlocked.
  - If $S \le 21$ ($p \ge 0.05$): $H_0^{(0)}$ cannot be rejected; the primary claim is NOT SUPPORTED. Secondary hypotheses cannot make confirmatory claims.

### 2.2. Gate 2 — Secondary Hypotheses Family (Holm-Bonferroni Correction)

Secondary hypotheses test specific structural moderation mechanisms. The family of three secondary tests is controlled using the step-down Holm-Bonferroni method at family-wide $\alpha = 0.05$:

1. Calculate raw $p$-values: $p_{T_1}, p_{T_2}, p_{T_3}$.
2. Sort $p$-values in ascending order: $p_{(1)} \le p_{(2)} \le p_{(3)}$.
3. Step 1: If $p_{(1)} \le \alpha / 3 \approx 0.01667$, reject $H_{0, (1)}$ and proceed to Step 2; else stop.
4. Step 2: If $p_{(2)} \le \alpha / 2 = 0.02500$, reject $H_{0, (2)}$ and proceed to Step 3; else stop.
5. Step 3: If $p_{(3)} \le \alpha / 1 = 0.05000$, reject $H_{0, (3)}$; else stop.

#### Sub-hypothesis 1 ($T_1$) — Negative Transfer Group Comparison
- **Hypothesis:** Ultra-sparse fixtures ($N_{\text{feas}}=1$, Group A) exhibit a significantly higher rate of non-positive transfer ($\Delta P_F \le 0$) than moderate fixtures ($6 \le N_{\text{feas}} \le 20$, Group B).
  $$H_0^{(1)}: \pi_A \le \pi_B \quad \text{vs.} \quad H_1^{(1)}: \pi_A > \pi_B$$
  where $\pi_A = \Pr(\Delta P_F \le 0 \mid \text{Group A})$ and $\pi_B = \Pr(\Delta P_F \le 0 \mid \text{Group B})$.
- **Test:** One-sided Fisher's Exact Test on the $2 \times 2$ contingency table ($N_A = 16, N_B = 16$).

#### Sub-hypothesis 2 ($T_2$) — Continuous Enrichment Difference
- **Hypothesis:** The continuous enrichment ratio distribution $E_i = P_{F, i} / P_{\text{uniform}, i}$ in Group B is stochastically larger than in Group A.
  $$H_0^{(2)}: F_A(x) = F_B(x) \quad \text{vs.} \quad H_1^{(2)}: F_A(x) < F_B(x)$$
- **Test:** One-sided Mann-Whitney U test (Wilcoxon rank-sum test) comparing $E_i$ for Group A ($n_1 = 16$) versus Group B ($n_2 = 16$).

#### Sub-hypothesis 3 ($T_3$) — Feasibility Density Correlation
- **Hypothesis:** Across all $N = 32$ pooled fixtures, feasibility density $\phi_{F, i} = N_{\text{feas}, i} / |\mathcal{S}_{\text{one-hot}, i}|$ exhibits a positive monotonic rank correlation with $\Delta P_{F, i}$.
  $$H_0^{(3)}: \rho_s \le 0 \quad \text{vs.} \quad H_1^{(3)}: \rho_s > 0$$
- **Test:** One-sided Spearman Rank Correlation test ($N = 32$).

---

## 3. Effect Size & Confidence Interval Protocols

Every statistical result must be accompanied by its pre-specified effect size and confidence interval:

| Test | Primary Estimand | Effect Size Metric | Confidence Interval Method |
| :--- | :--- | :--- | :--- |
| **$T_0$ (Sign Test)** | Positive rate $\theta$ | $\hat{\theta} = S / 32$, Sample Median $\Delta P_F$ | Wilson Score $95\%$ CI for $\theta$; Hodges–Lehmann $95\%$ CI for location shift |
| **$T_1$ (Fisher Exact)** | Group rate difference | Risk Difference ($\text{RD} = \hat{\pi}_A - \hat{\pi}_B$), Odds Ratio ($\text{OR}$) | Newcombe-Wilson hybrid-score $95\%$ CI for RD; Baptista-Pike $95\%$ CI for OR |
| **$T_2$ (Mann-Whitney)** | Stochastic dominance | Rank-Biserial Correlation ($r_B = 1 - \frac{2U}{n_1 n_2}$), Cliff's $\delta$ | $10,000$ resample Bias-Corrected and Accelerated (BCa) bootstrap $95\%$ CI |
| **$T_3$ (Spearman)** | Rank monotonicity | Spearman rank correlation coefficient ($\rho_s$) | Fisher $z$-transformation $95\%$ CI and $10,000$ BCa bootstrap $95\%$ CI |

---

## 4. Power & Sensitivity Analysis

### 4.1. Primary Sign Test Power ($N = 32, \alpha = 0.05, S \ge 22$)

$$\text{Power}(\theta) = \sum_{k=22}^{32} \binom{32}{k} \theta^k (1 - \theta)^{32 - k}$$
- Under $\theta = 0.50$ (Null): $\alpha = 0.02508 \le 0.05$.
- Under $\theta = 0.60$: Power $= 19.86\%$.
- Under $\theta = 0.65$: Power $= 39.81\%$.
- Under $\theta = 0.70$: Power $= \mathbf{64.40\%}$.
- Under $\theta = 0.75$: Power $= \mathbf{84.64\%}$.
- Under $\theta = 0.80$: Power $= \mathbf{95.89\%}$.
- Under $\theta = 0.85$: Power $= 99.41\%$.

### 4.2. Distinction from Secondary Fisher Test Power

The exploratory power figure of $\approx 80.4\%$ reported in Task 30E reflects solely the secondary two-sample comparison ($T_1$) under the specific point assumption that $\pi_A = 0.40$ and $\pi_B = 0.05$ with $N_A = 16, N_B = 16$. It must not be cited as the power of the primary sign test.

---

## 5. Shortfall Protocol & Inference Degradation

If the fixture generation process fails to accept 16 valid fixtures in either group:
1. The confirmatory inferential status of this study is **REVOKED**.
2. All hypothesis tests are downgraded to **`EXPLORATORY / DESCRIPTIVE`**.
3. No confirmatory $p$-value claims may be asserted in publications or project milestones.
4. The campaign must report the shortfall transparently with the full generator audit log (`generator_audit.json`).
