# Track 1 — Analytic & Finite-Shot Sampling Protocol
## Finite-Statistics Feasibility Distribution for Fixed-Angle XY-QAOA

**Document Type:** Formal Analytic Protocol & Statistical Specification  
**Track:** `Track 1 — Shot-Based Sampling and Finite-Statistics Effects`  
**Status:** `DRAFT_READY_FOR_REVIEW`  
**Governing Charter:** [`docs/m3/M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md)  
**Parent Campaign Data:** Task 31D Frozen Results ([`experiments/task31d/transfer_results.json`](../../experiments/task31d/transfer_results.json))  
**Evidence Class:** `IDEAL_STATEVECTOR_DERIVED_ANALYTIC` (Distinct from future `IDEAL_SHOTS`)  
**Execution Authorization:** Strictly **`NONE`** (Task 0 is documentation only; proposed evaluation ceiling under Gate `G-M3-1A` is wall-clock $\le 30.0\text{ s}$, expected $< 5.0\text{ s}$, RAM $512\text{ MiB}$; status is strictly `PROPOSED / APPROVAL_REQUIRED` with zero active authorization).

---

## 1. Scientific Context & Objectives

Task 31D established that single-layer fixed-angle XY-QAOA ($\gamma = 5\pi/8, \beta = 15\pi/8$) enriches the statevector probability of measuring a feasible schedule across 31 of 32 unseen fixtures (mean $P_F(\text{QAOA}) = 15.64\%$ vs mean $P_{\text{uniform}} = 7.48\%$).

However, quantum algorithms do not output infinite-precision statevectors; they output discrete projective measurement bitstrings drawn from finite shot budgets $K$.

The objective of **Track 1** is to determine:
1. With what analytical reliability do practical shot budgets $K \in \{256, 1024, 4096\}$ ensure observing at least one feasible schedule?
2. Does the probability of zero successes ($P_{\text{zero}}$) in ultra-sparse instances pose a severe practical failure risk despite positive transfer enrichment?
3. What is the expected sampling cost (index of first feasible draw) across problem sparsity classes?

---

## 2. Mathematical Model & Analytical Formulations

### 2.1 The Independent Identically Distributed (i.i.d.) Sampling Model

Let $|\psi\rangle$ be the state prepared by the ideal QAOA circuit on an $n$-qubit fixture. Projective measurement in the computational basis yields bitstring $x \in \{0, 1\}^n$ with stationary probability:
$$p(x) = |\langle x | \psi \rangle|^2$$

Let $\mathcal{F}$ denote the set of valid feasible schedules. The exact probability of drawing a feasible solution in a single shot is:
$$P_F = \sum_{x \in \mathcal{F}} |\langle x | \psi \rangle|^2$$

**Core Sampling Assumption:**  
Successive projective measurement shots $X_1, X_2, \dots, X_K$ are assumed to be **independent and identically distributed (i.i.d.)** Bernoulli random variables with success parameter $P_F$:
$$X_k \sim \text{Bernoulli}(P_F), \quad X_k \in \{0, 1\}$$

> [!NOTE]
> Physical readout cross-talk, reset errors, and time-correlated drift can violate i.i.d. assumptions on physical QPUs. Under pure statevector simulation, however, the i.i.d. assumption is mathematically exact.

---

### 2.2 Finite-Shot Probability Formulations ($K \in \{256, 1024, 4096\}$)

For a total shot budget $K$, let $S_K = \sum_{k=1}^K X_k$ denote the total number of feasible bitstrings measured. $S_K$ follows a binomial distribution:
$$S_K \sim \text{Binomial}(K, P_F)$$

From this fundamental distribution, five exact analytical metrics are derived:

1. **Probability of Observing at Least One Feasible Schedule:**
   $$P_{\text{success}}(K) = \Pr(S_K \ge 1) = 1 - (1 - P_F)^K$$
2. **Probability of Complete Sampling Failure (Zero Feasible Shots):**
   $$P_{\text{zero}}(K) = \Pr(S_K = 0) = (1 - P_F)^K$$
3. **Expected Number of Feasible Shots:**
   $$\mathbb{E}[S_K] = K \cdot P_F$$
4. **Variance of Feasible Shots:**
   $$\text{Var}(S_K) = K \cdot P_F (1 - P_F)$$
5. **Expected Shot Index and Median of First Feasible Measurement ($T_{\text{first}}$):**
   Under an unbounded sequence of independent shots, the index $T_{\text{first}} = \min \{k \ge 1 : X_k = 1\}$ follows a geometric distribution with support on positive integers $k \in \{1, 2, 3, \dots\}$ and success parameter $P_F$:
   $$\Pr(T_{\text{first}} = k) = (1 - P_F)^{k-1} P_F, \quad k \in \{1, 2, 3, \dots\}$$
   The expected shot index is:
   $$\mathbb{E}[T_{\text{first}}] = \begin{cases} \text{undefined} \ (\infty), & P_F = 0 \\ 1, & P_F = 1 \\ \frac{1}{P_F}, & 0 < P_F < 1 \end{cases}$$
   The exact median shot index (the smallest integer $k$ such that $\Pr(T_{\text{first}} \le k) = 1 - (1 - P_F)^k \ge 0.5$) is defined across all boundary and interior states as:
   $$\text{Median}(T_{\text{first}}) = \begin{cases} \text{undefined} \ (\infty), & P_F = 0 \\ 1, & P_F = 1 \\ \left\lceil \frac{-\ln(2)}{\ln(1 - P_F)} \right\rceil = \left\lceil \frac{-1}{\log_2(1 - P_F)} \right\rceil, & 0 < P_F < 1 \end{cases}$$

---

## 3. Epistemic Separation: Analytical Derivation vs. Empirical Shots

A critical methodological boundary must be maintained between algebraic evaluations and empirical sampling:

```mermaid
flowchart LR
    SV["Task 31D Frozen P_F (Statevector)"] -->|Algebraic Formula| ANA["IDEAL_STATEVECTOR_DERIVED_ANALYTIC (Zero Sampling Uncertainty)"]
    ANA -.->|Future Authorization G-M3-1B| SHOTS["IDEAL_SHOTS (Aer Simulation, Finite Variance, Wilson CIs)"]
```

### 3.1 `IDEAL_STATEVECTOR_DERIVED_ANALYTIC`
- Calculated directly by substituting the frozen, known scalar $P_F$ into the exact algebraic formulas above.
- **Sampling Uncertainty:** **Zero**. There is no stochastic variation, no Monte Carlo error, and no PRNG seed dependency.
- **Confidence Intervals:** Calculating a binomial sampling confidence interval around $P_{\text{success}}(K)$ in this class is mathematically invalid because $P_F$ is a known statevector constant from the prior closed experiment, not an empirical sample proportion.

### 3.2 `IDEAL_SHOTS` (Future / Gated under G-M3-1B)
- Involves running actual pseudo-random draws using Qiskit Aer Sampler across $R$ independent seeds.
- **Sampling Uncertainty:** **Non-zero**. Yields empirical counts $\hat{S}_K / K$.
- **Confidence Intervals:** Requires Wilson score 95% confidence intervals on $\hat{P}_F = \hat{S}_K / K$.
- **Multi-seed Variance:** Requires empirical standard errors across repetitions.

> [!CAUTION]
> Task 0 explicitly prohibits running any shot simulations or computing numbers on the 32 fixtures. Track 1 begins strictly with analytical derivation upon approval of Gate `G-M3-1A`.

---

## 4. Numerical Stability & Boundary Conditions

To prevent numerical inaccuracy or code exceptions during downstream implementation (Gate `G-M3-1A`), the calculation engine must adhere to the following boundary rules:

1. **Extreme Sparsity ($P_F \to 0$ or $P_F = 0$):**
   - If $P_F = 0$: $P_{\text{success}}(K) = 0.0$, $P_{\text{zero}}(K) = 1.0$, $\mathbb{E}[S_K] = 0.0$, $\text{Var}(S_K) = 0.0$.
   - Both $\mathbb{E}[T_{\text{first}}]$ and $\text{Median}(T_{\text{first}})$ are formally undefined / infinite ($\infty$). In data exports, both must be serialized as `null` with flag `UNDEFINED_ZERO_FEASIBILITY`.
2. **Log-Space Formulation for Zero Risk:**
   - For small $P_F$ and large $K$ (e.g., $P_F \approx 10^{-4}, K = 4096$), direct computation of $(1 - P_F)^K$ can suffer from precision loss.
   - All code must utilize numerically stable logarithmic transforms:
     $$\ln P_{\text{zero}}(K) = K \cdot \text{log1p}(-P_F)$$
     $$P_{\text{zero}}(K) = \exp(K \cdot \text{log1p}(-P_F))$$
     $$P_{\text{success}}(K) = -\text{expm1}(K \cdot \text{log1p}(-P_F))$$
3. **High Concentration ($P_F \to 1$ or $P_F = 1$):**
   - If $P_F = 1.0$: $P_{\text{success}}(K) = 1.0$, $P_{\text{zero}}(K) = 0.0$, $\mathbb{E}[T_{\text{first}}] = 1.0$, and $\text{Median}(T_{\text{first}}) = 1$.

---

## 5. Sample Structure & Comparative Partitioning

All analytical evaluations under Track 1 must report statistics across the balanced $N = 32$ held-out fixtures frozen in Task 31B:

### 5.1 Cohort Definitions
- **Group A (Ultra-Sparse Feasibility, Fixtures 01–16):**
  - Exactly one feasible schedule: $N_{\text{feas}} = 1$.
  - State space $|\mathcal{S}_{\text{one-hot}}| \in [12, 72]$.
  - Baseline feasibility probability $P_{\text{uniform}} \in [0.0139, 0.0833]$.
  - Contains the single known negative transfer fixture: `fixture_12` ($P_F = 0.01304, P_{\text{uniform}} = 0.01389$).
- **Group B (Moderate Feasibility, Fixtures 17–32):**
  - Moderate feasible schedule count: $6 \le N_{\text{feas}} \le 20$.
  - State space $|\mathcal{S}_{\text{one-hot}}| \in [54, 168]$.
  - Baseline feasibility probability $P_{\text{uniform}} \in [0.0556, 0.1778]$.
- **Pooled Distribution ($N = 32$):**
  - Aggregated benchmark distribution for overall platform reporting.

### 5.2 Comparative Baselines
For every fixture $i \in \{1, \dots, 32\}$ and every budget $K \in \{256, 1024, 4096\}$, the following comparisons must be computed:
- **QAOA Statevector vs. Uniform Baseline:**
  $$\Delta P_{\text{success}, i}(K) = P_{\text{success}, i}(\text{QAOA}, K) - P_{\text{success}, i}(\text{uniform}, K)$$
  $$\text{Enrichment}_{\text{success}, i}(K) = \frac{P_{\text{success}, i}(\text{QAOA}, K)}{P_{\text{success}, i}(\text{uniform}, K)}$$
- **Zero-Risk Difference:**
  $$\Delta P_{\text{zero}, i}(K) = P_{\text{zero}, i}(\text{uniform}, K) - P_{\text{zero}, i}(\text{QAOA}, K)$$
  *(Positive values indicate QAOA reduces the risk of zero-solution sampling failure).*

---

## 6. Hypotheses Formalization & Testing Policy

### 6.1 Formal Hypotheses and Mathematical Identities for Track 1

#### Proposition H1.1 (Monotonicity Property — Mathematical Identity)
- **Statement:** For any fixture where $P_F(\text{QAOA}) > P_{\text{uniform}}$, $P_{\text{success}}(\text{QAOA}, K) > P_{\text{success}}(\text{uniform}, K)$ for all identical $K \ge 1$.
- **Epistemic Classification:** **Mathematical Consequence / Analytical Identity (Not an Empirical Discovery)**.
- **Proof / Grounding:** Let $g(p) = 1 - (1 - p)^K$. Since $\frac{dg}{dp} = K(1 - p)^{K-1} > 0$ for all $p \in (0, 1)$ and $K \ge 1$, $g(p)$ is strictly monotonic. Therefore, $P_F > P_{\text{uniform}} \implies g(P_F) > g(P_{\text{uniform}})$.
- **Reporting Rule:** Strictly reported as an analytical identity of probability theory. Generating claims of statistical discovery or independent empirical validation from H1.1 is strictly prohibited.

#### Hypothesis H1.2 (Ultra-Sparse Zero-Success Risk — EXPLORATORY / POST_HOC)
- **Statement:** Despite positive transfer enrichment ($\Delta P_F > 0$), ultra-sparse fixtures ($N_{\text{feas}} = 1$, Group A) under $K = 256$ retain a non-trivial failure risk ($P_{\text{zero}} > 0.01$).
- **Epistemic Classification:** **`EXPLORATORY / POST_HOC` Distributional Characterization (Non-Confirmatory)**.
- **Prior Inspection Disclosure & Rationale:** The specific zero-risk tolerance ($P_{\text{zero}} > 0.01$) and fixture proportion threshold ($\Pi_{\text{risk}} \ge 0.25$, i.e., $\ge 4/16$ Group A fixtures) were formulated after inspecting the Task 31D empirical results in [`experiments/task31d/transfer_results.json`](../../experiments/task31d/transfer_results.json). Under M3 governance rules, thresholds defined after inspecting existing data are strictly exploratory / post-hoc and cannot be registered as confirmatory hypotheses.
- **Estimand:** Proportion of Group A fixtures where $P_{\text{zero}}(256) > 0.01$:
  $$\Pi_{\text{risk}} = \frac{1}{16} \sum_{i \in \text{Group A}} \mathbb{I}(P_{\text{zero}, i}(256) > 0.01)$$
- **Decision Rule & Analytical Outcome:**
  - Evaluated analytically in Task 1A: Only **2 of 16** Group A fixtures (12.5%) satisfy $P_{\text{zero}}(256) > 0.01$:
    - `fixture_10`: $P_F = 0.017207, P_{\text{zero}}(256) = 0.011757$ (1.18%)
    - `fixture_12`: $P_F = 0.013041, P_{\text{zero}}(256) = 0.034723$ (3.47%)
  - All other 14 Group A fixtures (including `fixture_04`, where $P_F = 0.049162 \implies P_{\text{zero}}(256) = 2.48 \times 10^{-6} \ll 0.01$) have zero-risk far below 1%.
  - Since $\Pi_{\text{risk}} = 0.125 < 0.25$, the hypothesis outcome is formally **`NOT_SUPPORTED_EXPLORATORY`** (preserved as a first-class non-support result). Simulated finite-shot sampling under Gate G-M3-1B cannot alter this analytic truth.

#### Proposition H1.3 (Diminishing Marginal Returns to Shot Budget — Mathematical Concavity Identity)
- **Statement:** The binomial success function $f(K) = 1 - (1 - P_F)^K$ satisfies $\frac{d^2f}{dK^2} = -(1 - P_F)^K (\ln(1 - P_F))^2 < 0$ for all $P_F \in (0, 1)$ and $K > 0$, mathematically proving strict concavity. Over discrete shot increments, the marginal rate of return strictly decreases:
  $$\frac{P_{\text{success}}(1024) - P_{\text{success}}(256)}{768} > \frac{P_{\text{success}}(4096) - P_{\text{success}}(1024)}{3072}$$
- **Epistemic Classification:** **Mathematical Consequence / Analytical Identity (Not an Empirical Discovery)**.
- **Verification Rule:** Evaluated analytically as a mathematical property across fixtures with $P_F \in (0, 1)$. It must **NOT** be reported as an empirical statistical discovery or independent verification.

### 6.2 Pre-Registration & Separation from Task 31A
- Task 31A's primary sign test was executed and closed in Task 31D. It must **NOT** be re-used as the confirmatory hypothesis for M3.
- M3 requires its own independent, prospective preregistration. Because the Task 31D data is already observed by researchers, tests on Track 1 derived directly from Task 31D $P_F$ values are classified as **Prospective Analytical Characterizations with Prior Knowledge Disclosure**.
- Any future empirical shot campaign (under G-M3-1B) will require freezing new independent PRNG seeds and registration before running Aer simulation.

---

## 7. Required Reporting Output Schema (for Gate G-M3-1A)

When authorized under Gate G-M3-1A, the analytical evaluation must generate a machine-readable JSON report (`experiments/m3/track1_analytic_results.json`) adhering to this schema:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "meta": {
    "protocol_version": "v1.0.0-m3-track1",
    "evidence_class": "IDEAL_STATEVECTOR_DERIVED_ANALYTIC",
    "source_dataset": "experiments/task31d/transfer_results.json",
    "source_sha256": "207f06b2b3e304671691d68666585dbae89a089607cb643d860bdca322d8f470",
    "shot_budgets": [256, 1024, 4096]
  },
  "fixtures": [
    {
      "slot": 1,
      "fixture_id": "fixture_01",
      "group": "A",
      "N_feas": 1,
      "P_uniform": 0.08333333333333333,
      "P_F_qaoa": 0.1652431201948123,
      "delta_P_F": 0.08190978686147898,
      "enrichment_ratio": 1.9829174423377478,
      "E_T_first": 6.05168918237194,
      "budgets": {
        "256": {
          "P_success_qaoa": 0.9999999999999999,
          "P_zero_qaoa": 1.11e-20,
          "P_success_uniform": 0.99999999978,
          "P_zero_uniform": 2.18e-10,
          "E_S_K": 42.3022,
          "Var_S_K": 35.3117
        },
        "1024": {},
        "4096": {}
      }
    }
  ],
  "subgroup_summary": {
    "Group_A": {},
    "Group_B": {},
    "Pooled": {}
  },
  "hypotheses_evaluation": {
    "H1_1": { "status": "SUPPORTED_ANALYTIC_IDENTITY", "classification": "MATHEMATICAL_IDENTITY" },
    "H1_2": { "status": "NOT_SUPPORTED_EXPLORATORY", "classification": "EXPLORATORY_POST_HOC" },
    "H1_3": { "status": "SUPPORTED_ANALYTIC_IDENTITY", "classification": "MATHEMATICAL_IDENTITY" }
  }
}
```

---

## 8. Statistical Decision Rules for Finite-Shot Sampling (Gate G-M3-1B)

When Gate G-M3-1B authorizes empirical Qiskit Aer sampling campaigns across the 32 fixtures, 3 shot budgets ($K \in \{256, 1024, 4096\}$), and $R = 10$ independent deterministic repeats (total 960 runs, 1,720,320 shots), evaluation must adhere to the following rigorous statistical framework:

### 8.1 Primary Evaluation Goal & Binomial Sampling Model
The primary scientific objective of Gate G-M3-1B is **evaluating the statistical concordance of empirical finite-shot Aer sampling with the frozen ideal Task 31D statevector probabilities ($P_F^{\text{ideal}}$)**.

Under pure statevector Aer simulation, measurement shots within a run are modeled as independent, identically distributed Bernoulli trials:
$$S_{F, r} \sim \text{Binomial}(K, P_F^{\text{ideal}})$$
where $S_{F, r}$ is the number of feasible bitstrings measured in run $r \in \{0, \dots, R-1\}$ under budget $K$. The sample feasibility proportion is:
$$\hat{P}_{F, r} = \frac{S_{F, r}}{K}$$

### 8.2 Primary Concordance Measure & Exact Binomial Test
For each individual run, statistical consistency with the ideal statevector probability is evaluated using the **two-tailed exact binomial test** (probability-sum formulation):
$$p_{\text{exact}} = \sum_{k : \Pr(S=k) \le \Pr(S=S_{F, r})} \binom{K}{k} (P_F^{\text{ideal}})^k (1 - P_F^{\text{ideal}})^{K-k}$$

**Methodological Distinctions & Epistemic Boundaries:**
1. **Exact Test vs. Clopper–Pearson Confidence Interval:**
   The exact binomial test provides a two-tailed p-value by summing point probabilities under the null hypothesis that do not exceed the observed outcome probability. In contrast, the **Clopper–Pearson formulation** specifically denotes the inverted-binomial exact confidence interval. While both derive from the binomial distribution, the point significance test must be distinguished from the interval estimator.
2. **Concordance vs. Proof of Equivalence:**
   Retention of the null hypothesis ($p_{\text{exact}} \ge \alpha$) establishes statistical concordance and absence of detectable deviation under finite sample size $K$. It does **NOT** constitute mathematical proof of identical underlying distributions, nor does it establish formal two-one-sided-tests (TOST) equivalence unless an equivalence margin is pre-registered.
3. **Finite-Sample Subspace Leakage Upper Bound:**
   Observing exactly zero leakage bitstrings across $N_{\text{total}} = 1,720,320$ shots proves zero empirical leakage in the sample. By the statistical Rule of Three, this guarantees a 95% one-sided upper confidence bound on the true leakage rate $p_{\text{leak}} \le \frac{-\ln(0.05)}{N_{\text{total}}} \approx 1.74 \times 10^{-6}$. It demonstrates strict containment within the sampled envelope, but finite sampling cannot mathematically prove an absolute zero leakage probability in infinite limits or under hardware noise.

In addition, the 95% Wilson score confidence interval around $\hat{P}_{F, r}$ must be constructed and verified to contain $P_F^{\text{ideal}}$.

Across the $R = 10$ repetitions for a given (fixture, $K$) pair, the pooled feasibility count is:
$$S_{\text{pooled}} = \sum_{r=0}^{R-1} S_{F, r} \sim \text{Binomial}(R \cdot K, P_F^{\text{ideal}})$$
with pooled estimator $\bar{P}_F = S_{\text{pooled}} / (R \cdot K)$. The standardized normal deviate is:
$$Z_{\text{pooled}} = \frac{\bar{P}_F - P_F^{\text{ideal}}}{\sqrt{\frac{P_F^{\text{ideal}}(1 - P_F^{\text{ideal}})}{R \cdot K}}}$$

### 8.3 Multiple Comparison Control & Scope
The campaign generates 96 distinct evaluation cells (32 fixtures $\times$ 3 shot budgets $K \in \{256, 1024, 4096\}$). To prevent Type I error inflation during comprehensive concordance screening:

1. **Scope of Adjustments:**
   Multiple comparison corrections are formally applied across the full family of $M = 96$ cell-level hypotheses (evaluating whether the empirical feasibility rate deviates significantly from $P_F^{\text{ideal}}$).
2. **Benjamini–Hochberg False Discovery Rate (BH-FDR):**
   Primary screening control at false discovery rate $q = 0.05$. BH-FDR controls the expected proportion of false positive discoveries among rejected nulls across the 96 cells, remaining robust under positive regression dependency or independent test statistics.
3. **Bonferroni Adjustment:**
   Conservative family-wise error rate (FWER) threshold $\alpha_{\text{bonf}} = \frac{0.05}{96} \approx 5.21 \times 10^{-4}$ reported side-by-side for stringent confirmatory screening.
4. **Clarification on Shared Parameter vs. Sample Dependency:**
   Evaluating the same fixture across three shot budgets ($K \in \{256, 1024, 4096\}$) means that the three cells share the identical underlying ideal probability parameter $P_F^{\text{ideal}}$. However, **sharing a common parameter does NOT by itself constitute empirical sample dependence**. Each individual run is initialized with a distinct, disjoint PRNG seed and executed as a separate simulation process. Conditionally on $P_F^{\text{ideal}}$, the resulting shot counts represent statistically independent binomial samples. Genuine sample dependence is evaluated strictly according to PRNG stream independence and the non-overlapping random seed allocation design (see §8.6 and §8.8).

### 8.4 Overdispersion Diagnostic Warning ($\hat{\phi}$)
To detect potential PRNG correlation, simulator state leakage, or variance instability across the $R=10$ repeats:
- Empirical sample variance across repeats:
  $$s^2 = \frac{1}{R - 1} \sum_{r=0}^{R-1} (\hat{P}_{F, r} - \bar{P}_F)^2$$
- Theoretical binomial variance:
  $$\sigma^2_{\text{binom}} = \frac{P_F^{\text{ideal}}(1 - P_F^{\text{ideal}})}{K}$$
- Overdispersion ratio:
  $$\hat{\phi} = \frac{s^2}{\sigma^2_{\text{binom}}}$$

**Diagnostic Warning Semantics & Threshold Interpretation:**
- Under idealized binomial sampling with large expected counts, $(R - 1)\hat{\phi}$ is approximately distributed as $\chi^2(R - 1)$ with expected value $\mathbb{E}[\hat{\phi}] = 1.0$.
- The threshold $\hat{\phi} > 2.41$ corresponds to the 99th percentile of $\chi^2(9)/9$.
- **Tanısal Uyarı (Diagnostic Alert Only):** Exceeding $\hat{\phi} > 2.41$ is strictly classified as a **diagnostic warning (tanısal uyarı)** for closer qualitative inspection, **NOT** an automated pass/fail gate, and **NOT definitive proof of a software defect or implementation bug**.
- **Stochastic Fluctuation Expectation:** Across 96 simultaneous cells, the probability of observing at least one nominal 99th-percentile false alarm under pure binomial sampling is $1 - (1 - 0.01)^{96} \approx 62\%$. An isolated threshold exceedance is therefore statistically expected by chance alone and must not be treated as evidence of an implementation failure without reproducible cross-seed anomalies.

### 8.5 Small Expected Count Safeguards & Chi-Square Limitations
Asymptotic $\chi^2$ goodness-of-fit approximations rely on adequate sample sizes and moderate probabilities:
- **Limitations at Small Probabilities:** When the true success probability $P_F$ is very small (e.g., $P_F \ll 0.05$ as in sparse held-out instances like `fixture_12` where $P_F \approx 0.01304$), the binomial distribution is strongly right-skewed. Consequently:
  1. The sample variance $s^2$ across small repeats ($R=10$) exhibits substantial skewness and heavy tails.
  2. The asymptotic approximation $(R-1)\hat{\phi} \sim \chi^2(R-1)$ degrades, and nominal chi-square percentiles can substantially underestimate or overestimate the actual tail probabilities.
  3. Standard asymptotic $\chi^2$ goodness-of-fit tests lose validity whenever the expected count is small ($\min(K \cdot P_F, K(1-P_F)) < 5$). For example, at $K=256$, `fixture_12` yields an expected feasible count of $256 \times 0.01304 \approx 3.34 < 5$.
- **Safeguard Rule:** When $K \cdot P_F^{\text{ideal}} < 5$, the asymptotic $\chi^2$ approximation is formally prohibited; statistical concordance must rely strictly on the **exact two-tailed binomial test** (§8.2).

### 8.6 Seed Independence & PRNG Verification Boundaries
- Deterministic seeds are generated via $\text{Seed}(\text{slot}, K, r) = 20261015 + 10000 \cdot \text{slot} + 100 \cdot \text{round}(\log_2(K)) + r$.
- **Boundary Disclosure:** Seed uniqueness ensures disjoint initialization states in the underlying PRNG (Qiskit Aer's PCG64 / Mersenne Twister implementation), but does not constitute an algebraic proof of statistical independence. Independence across repeats is an empirical assumption grounded in PRNG distributional quality.

### 8.7 Statistical Deviation Interpretation Policy
A statistically significant deviation ($p < \alpha_{\text{adjusted}}$) between observed shot frequency and statevector probability does **NOT** automatically certify a software defect or implementation bug.
- Legitimate potential sources of deviation include:
  1. Low-probability finite-sample tail realizations.
  2. Floating-point numerical truncation between statevector amplitudes ($2^n$ float64 entries) and the Aer sampler cumulative distribution function.
  3. PRNG sequence periodicity limits.
- **Protocol:** A flagged deviation requires quarantined re-inspection under diagnostic debug tracing, not immediate invalidation.

### 8.8 Dependence Assumptions
- **Within-Fixture Repeats & Budgets:** Evaluated on the basis of PRNG stream design and sampling architecture. Conditionally on $P_F^{\text{ideal}}$, draws across distinct seeds are modeled as mutually independent Bernoulli streams. Sharing a common theoretical parameter $P_F^{\text{ideal}}$ does not introduce sample covariance across separate PRNG streams.
- **Across-Fixture Independence:** Fixtures are treated as independent combinatorial problem instances with distinct constraint graphs and independent random generation seeds.

### 8.9 Formal Exclusion of TOST Equivalence Margin
- Previous drafts considered a Two One-Sided Tests (TOST) equivalence criterion with a fixed tolerance of $\pm 0.005$.
- **Audit Determination:** A fixed $\pm 0.005$ tolerance lacks scientific justification across the heterogeneous $P_F$ spectrum of the 32 fixtures ($P_F \in [0.01304, 0.38071]$). For $P_F = 0.01304$, $\pm 0.005$ allows a massive 38.3% relative deviation; for $P_F = 0.38071$, it imposes an overly stringent 1.3% relative band.
- **Decision:** **TOST equivalence testing is formally REMOVED from the Gate G-M3-1B acceptance criteria.**
- **Absence of Evidence Disclosure:** In concordance testing, failing to reject the null hypothesis ($p \ge \alpha$) simply indicates that observed data are consistent with the binomial model; it must **NEVER** be reported or claimed as mathematical proof of distributional equivalence.

