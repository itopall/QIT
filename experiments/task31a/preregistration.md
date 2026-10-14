# QIT — Task 31A: Preregistered Research Protocol Specification

**Protocol Version:** `v1.0.0-task31a-canonical`  
**Document Type:** Formal Research Preregistration  
**Creation Date:** 2026-10-15  
**Canonical Status:** `PROTOCOL_FROZEN / NOT_EXECUTED`  
**Governing Documents:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md)  
**Execution Authorization:** Task 31A is documentation and freeze ONLY. Task 31B execution is **`NOT_AUTHORIZED`**.

---

## 1. Research Objective

This preregistered protocol defines the scientific contract to evaluate whether single-layer ($p=1$) XY-QAOA fixed angles ($\gamma = 5\pi/8, \beta = 15\pi/8$), originally optimized in Task 29F on a single synthetic reference problem (`base`, $T=10$, 11 logical qubits), transfer positive feasible-solution probability enrichment to independent, previously unseen synthetic scheduling fixtures without instance-specific angle re-optimization.

- **Evidence Class:** `IDEAL_STATEVECTOR` (deterministic linear-algebra statevector simulation).
- **Core Scientific Boundary:** Quantum advantage, speedup, scaling superiority, physical QPU fidelity, or industrial scheduling generalization are **NOT** claimed and are not tested by this synthetic benchmark.
- **Negative Result Policy:** In accordance with [`sources/AGENTS.md`](../../sources/AGENTS.md), negative transfer, null findings, and classical superiority are first-class scientific outcomes and will be reported without censorship.

---

## 2. Fixed Quantum Configuration

All quantum statevector evaluations under this protocol must use strictly frozen parameters:

- **Circuit Depth:** $p = 1$.
- **Fixed Angle Pair:**
  $$\gamma = \frac{5\pi}{8} \approx 1.9634954084936207\text{ rad}, \quad \beta = \frac{15\pi}{8} \approx 5.890486225480862\text{ rad}$$
- **State Preparation & Mixer:** Candidate-based one-hot encoding with uniform $W$-state initial superposition per job and ring XY mixer $H_M = \sum_{j \in J} \sum_{(u, v) \in \text{Ring}(j)} \frac{1}{2}(X_u X_v + Y_u Y_v)$ preserving one-hot Hamming weight (subspace leakage $< 10^{-30}$).
- **Zero In-Flight Tuning:** Target-specific angle optimization, angle sweeps, grid searches, heuristic perturbations, or any post-hoc parameter adjustments using held-out fixture feedback are **STRICTLY PROHIBITED**.

---

## 3. Fixed Sample Design

The sample size is pre-fixed and immutable at $N = 32$ independent synthetic scheduling fixtures, partitioned into two balanced structural groups:

- **Group A (Ultra-Sparse Feasibility):**
  - Sample size: $N_A = 16$ fixtures (Slots 1–16).
  - Feasibility constraint: Exactly one feasible schedule exists ($N_{\text{feas}} = 1$).
  - Logical qubit bound: $n = \sum_{j \in J} |\text{candidates}(j)| \le 18$.
- **Group B (Moderate Feasibility):**
  - Sample size: $N_B = 16$ fixtures (Slots 17–32).
  - Feasibility constraint: Moderate feasible schedule count ($6 \le N_{\text{feas}} \le 20$).
  - Logical qubit bound: $n = \sum_{j \in J} |\text{candidates}(j)| \le 18$.

**Strict Sampling Constraints:**
- No conditional sample expansion (e.g., expansion to 48 is prohibited).
- No optional stopping, adaptive resizing, or outcome-based instance replacement.
- Scientific inference is strictly restricted to the preregistered synthetic fixture-generating distribution.

---

## 4. Primary Hypothesis

### 4.1. Formal Definition

For each fixture $i \in \{1, \dots, 32\}$, let:
$$\Delta P_{F, i} = P_{F, i}(\text{QAOA}) - P_{\text{uniform}, i}$$
where $P_{F, i}(\text{QAOA}) = \sum_{x \in \mathcal{F}_i} |\langle x | \psi_i(\gamma, \beta) \rangle|^2$ is the ideal statevector probability of measuring a feasible schedule, and $P_{\text{uniform}, i} = N_{\text{feas}, i} / |\mathcal{S}_{\text{one-hot}, i}|$ is the exact combinatorial uniform one-hot baseline.

The primary hypothesis tests whether fixed-angle XY-QAOA has a consistent tendency to enrich feasible probability across the held-out distribution:
$$H_0^{(0)}: \Pr(\Delta P_F > 0) \le 0.5 \quad \text{vs.} \quad H_1^{(0)}: \Pr(\Delta P_F > 0) > 0.5$$

### 4.2. Statistical Test and Decision Threshold

- **Primary Test:** Exact one-sided binomial test (Sign Test).
- **Nominal Significance Level:** $\alpha = 0.05$.
- **Sample Size:** $N = 32$.
- **Zero Difference Handling:** Any fixture yielding $\Delta P_F = 0$ (neutral transfer) is conservatively counted as **non-positive (evidence for $H_0$)**.
- **Test Statistic:**
  $$S = \sum_{i=1}^{32} \mathbb{I}(\Delta P_{F, i} > 0)$$
- **Critical Threshold:** Under $H_0 \sim \text{Binomial}(32, 0.5)$, the critical value is **$S \ge 22$** ($\Pr(S \ge 22 \mid H_0) \approx 0.0251 \le 0.05$; whereas $\Pr(S \ge 21 \mid H_0) \approx 0.0551 > 0.05$). Rejection of $H_0^{(0)}$ requires at least 22 positive transfer outcomes.

### 4.3. Statistical Power of Primary Sign Test

For $N = 32$ and $\alpha = 0.05$ (critical value $S \ge 22$):
- If true population success rate $\theta = 0.70$: Power is **$64.40\%$**.
- If true population success rate $\theta = 0.75$: Power is **$84.64\%$**.
- If true population success rate $\theta = 0.80$: Power is **$95.89\%$**.

*(Note: The historical power figure of $80.4\%$ cited in exploratory analyses applies exclusively to the secondary Fisher exact test between Group A and Group B under specific distributional assumptions, NOT to this primary Sign Test).*

---

## 5. Secondary Hypotheses & Multiplicity Control

Secondary hypotheses are evaluated only within a pre-registered hierarchical gate:

- **Gate 1 (Primary Gate):** Primary Sign Test must reject $H_0^{(0)}$ at $\alpha = 0.05$. If $H_0^{(0)}$ is not rejected, all secondary evaluations are strictly exploratory.
- **Gate 2 (Secondary Family with Holm-Bonferroni Correction, $\alpha = 0.05$):**
  - **$T_1$ (Sub-hypothesis 1 - Negative Transfer Rate Difference):**
    $$H_0^{(1)}: \pi_A \le \pi_B \quad \text{vs.} \quad H_1^{(1)}: \pi_A > \pi_B \quad (\text{One-sided Fisher's Exact Test})$$
    Tests whether ultra-sparse fixtures exhibit a significantly higher rate of non-positive transfer ($\Delta P_F \le 0$) than moderate fixtures.
  - **$T_2$ (Sub-hypothesis 2 - Continuous Enrichment Difference):**
    $$H_0^{(2)}: F_A(x) = F_B(x) \quad \text{vs.} \quad H_1^{(2)}: F_A(x) < F_B(x) \quad (\text{One-sided Mann-Whitney U Test})$$
    Tests whether the enrichment ratio ($P_F / P_{\text{uniform}}$) in Group B is stochastically greater than in Group A.
  - **$T_3$ (Sub-hypothesis 3 - Feasibility Density Correlation):**
    $$H_0^{(3)}: \rho_s \le 0 \quad \text{vs.} \quad H_1^{(3)}: \rho_s > 0 \quad (\text{One-sided Spearman Rank Correlation})$$
    Tests whether feasibility density $\phi_F = N_{\text{feas}} / |\mathcal{S}_{\text{one-hot}}|$ correlates positively with $\Delta P_F$.

---

## 6. Shortfall Policy

If the deterministic fixture generator fails to produce 16 valid fixtures for Group A or Group B within the maximum allowed 500 attempts per slot:
1. Attempt counts will **NOT** be increased beyond 500.
2. Generation rules and problem dimensions will **NOT** be relaxed.
3. Replacement seeds will **NOT** be searched.
4. The campaign will be stamped `SHORTFALL_CONFIRMED`.
5. The analysis will be immediately downgraded to **`EXPLORATORY / LIMITED-SCOPE`**.
6. Confirmatory hypothesis testing claims will be completely forfeited.
7. Full audit accounting for all rejected attempts will be preserved.

---

## 7. Companion Protocol Documents

This preregistration is supplemented by three binding canonical specifications:
- [`statistical_analysis_plan.md`](statistical_analysis_plan.md): Detailed statistical estimands, confidence intervals, and decision thresholds.
- [`fixture_design.md`](fixture_design.md): Generator distributions, deterministic PRNG seed formula, screening gates, and blinding rules.
- [`resource_budget.md`](resource_budget.md): Classical and quantum execution ceilings, timeouts, fail-closed SQLite budget guard, and memory limits.
- [`freeze_manifest.md`](freeze_manifest.md): Cryptographic SHA-256 manifest sealing the protocol.
