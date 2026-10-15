# QIT — Task 31A: Statistical Analysis Plan Administrative Erratum (v1)

**Document Type:** Formal Protocol Erratum & Traceable Administrative Amendment  
**Version:** `v1.0.0-sap-erratum`  
**Date:** 2026-10-15  
**Governing Milestone:** Task 31 (Benchmark Campaign)  
**Governing Documents:** [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md), [`experiments/task31a/freeze_manifest.md`](freeze_manifest.md)  
**Reference Protocol:** [`experiments/task31a/statistical_analysis_plan.md`](statistical_analysis_plan.md) (Version `v1.0.0-task31a-canonical`)  
**Frozen Statistical Analysis Plan SHA-256:** `d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc`  
**Frozen Freeze Manifest SHA-256:** `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`  
**Status:** `FROZEN_PROTOCOL_ADMINISTRATIVE_AMENDMENT`  
**Execution Authorization:** Task 31D execution remains **`NOT_AUTHORIZED`**.

---

## 1. Objective and Context

During the pre-execution protocol audits for Task 31D (Tasks 31D-E2-R2 and 31D-E2-R3), an administrative underspecification was identified in the frozen Task 31A Statistical Analysis Plan ([`experiments/task31a/statistical_analysis_plan.md`](statistical_analysis_plan.md)):

- The frozen SAP pre-specifies 10,000 resample Bias-Corrected and Accelerated (BCa) bootstrap 95% confidence intervals for secondary hypotheses $T_2$ (Rank-Biserial Correlation $r_B$) and $T_3$ (Spearman Rank Correlation $\rho_s$).
- However, the frozen SAP did not explicitly fix the pseudo-random number generator (PRNG) seed, the exact resampling partition schemes, the quantile interpolation convention, or the numerical degeneracy fallback behavior.

Because all constituent protocol documents of Task 31A are cryptographically sealed in [`experiments/task31a/freeze_manifest.md`](freeze_manifest.md) with SHA-256 digest `d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc`, the original text of `statistical_analysis_plan.md` is **NOT** modified or overwritten. This administrative erratum prospectively locks and discloses all computational choices prior to generating any Task 31D-E2 experimental data.

---

## 2. Prospective Disclosure of Implementation Choices

These parameters represent prospective administrative implementation choices established to ensure 100% bit-exact computational reproducibility across independent replications. They are **NOT** claimed to be part of the original frozen preregistration.

### 2.1. Deterministic Random Seed
- **PRNG Engine:** NumPy 1.22+ `numpy.random.default_rng(seed)`.
- **Locked Seed:** `20261015`.
- **Classification:** `PROSPECTIVE_CONFIGURABLE_SAP_UNSPECIFIED`.
- **Justification:** Aligned with the canonical benchmark project epoch date (`2026-10-15`) utilized in Task 30C-P1 and Task 30D.

### 2.2. Resampling Strategies
- **$T_2$ Rank-Biserial Correlation ($r_B = 1 - \frac{2U}{n_1 n_2}$):**
  - **Strategy:** Independent Stratified Resampling with replacement within Group A ($n_1 = 16$) and Group B ($n_2 = 16$).
  - **Resamples:** $B = 10,000$.
  - **Chunking:** Batched evaluation in chunks of 1,000 resamples to prevent memory spikes.
- **$T_3$ Feasibility Density Rank Correlation ($\rho_s$):**
  - **Strategy:** Paired Bivariate Resampling with replacement over the $N = 32$ tuples $(\phi_{F, i}, \Delta P_{F, i})$.
  - **Resamples:** $B = 10,000$.
  - **Preservation:** Preserves the joint distribution across fixtures.

### 2.3. Quantile Interpolation & Jackknife Acceleration
- **Acceleration Factor ($a$):** Computed via empirical leave-one-out jackknife:
  $$a = \frac{\sum_{i=1}^n (\bar{\theta}_{(\cdot)} - \theta_{(i)})^3}{6 \left[ \sum_{i=1}^n (\bar{\theta}_{(\cdot)} - \theta_{(i)})^2 \right]^{3/2}}$$
  For stratified two-group data ($T_2$), jackknife evaluates leave-one-out across $n_1 + n_2 = 32$ partitions.
- **Bias Correction Factor ($z_0$):**
  $$z_0 = \Phi^{-1}\left( \frac{\#\{\theta^* < \hat{\theta}\}}{B} \right)$$
  Boundaries are floored at $1 / (2B)$ and ceilinged at $1 - 1 / (2B)$ to prevent infinite normal quantiles.
- **Quantile Interpolation:** Standard linear interpolation (`numpy.percentile`).

### 2.4. Degenerate Data Fallback Behavior
If bootstrap samples exhibit zero empirical variance (e.g., constant or tied inputs across all fixtures) or if the acceleration denominator is singular ($a = 0 / 0$):
- Status is reported transparently as `DEGENERATE_BOOTSTRAP`.
- Confidence interval is assigned `[None, None]`.
- Execution fails closed without throwing uncaught exceptions or fabricating artificial non-zero interval widths.

---

## 3. Scientific Impact Assessment

| Dimension | Assessment | Impact |
| :--- | :--- | :---: |
| **Primary Hypothesis ($T_0$)** | Exact one-sided binomial sign test ($N=32, S \ge 22, \alpha=0.05$) is fully analytical; requires zero PRNG sampling. | **NONE** |
| **Secondary Hypothesis $T_1$** | Exact Fisher test and Baptista–Pike OR CI (AS 115) are fully analytical; require zero PRNG sampling. | **NONE** |
| **Secondary Hypotheses $T_2, T_3$ Point Estimates** | Mann-Whitney $U$, rank-biserial $r_B$, and Spearman $\rho_s$ are deterministic rank statistics; invariant to PRNG seed. | **NONE** |
| **Holm-Bonferroni Multiplicity Adjustment** | Operates strictly on exact analytical $p$-values ($p_{T_1}, p_{T_2}, p_{T_3}$); completely independent of bootstrap intervals. | **NONE** |
| **Gate 2 Decision Boundary** | Reject/fail-to-reject decisions are governed strictly by analytical $p$-values and Holm thresholds; bootstrap intervals are descriptive effect size intervals. | **NONE** |

**Conclusion:** The choice of seed `20261015` and BCa stratification protocols affects only the numerical endpoints of the descriptive confidence intervals for $T_2$ and $T_3$. It cannot alter the confirmatory decision outcome of the primary sign test $T_0$ or the Holm-Bonferroni rejection decisions for $T_1, T_2, T_3$.

---

## 4. Traceability and Protocol Invariance

- **Original Document:** [`experiments/task31a/statistical_analysis_plan.md`](statistical_analysis_plan.md) is preserved byte-for-byte with its original SHA-256 digest (`d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc`).
- **Freeze Manifest:** [`experiments/task31a/freeze_manifest.md`](freeze_manifest.md) remains valid and unaltered (`5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`).
- **Prospective Freeze:** This erratum is committed to the repository prior to generating or analyzing any production data for Task 31D-E2.
