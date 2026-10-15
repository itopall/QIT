# Milestone M3 — Research Charter
## Scaling, Finite-Statistics, and Competitive Boundaries for Feasible-Subspace QAOA

**Document Type:** Formal Milestone Research Charter & Governance Specification  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Initial Gate:** `M3_CHARTER_APPROVAL_PENDING`  
**Current Status:** `M3_CHARTER_DRAFT_READY_FOR_REVIEW`  
**Governing Context:** [`sources/AGENTS.md`](../../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md)  
**Parent Scope Proposal:** [`docs/M3_RESEARCH_SCOPE_PROPOSAL.md`](../M3_RESEARCH_SCOPE_PROPOSAL.md)  
**Historical Evidence:** Milestone M1 (`ACCEPTED / COMPLETE / CLOSED`), Milestone M2 (`ACCEPTED / COMPLETE / CLOSED`), Task 31 (`ACCEPTED / COMPLETE / CLOSED`)  
**Canonical Git Baseline:** `246516eb2fea76327399704777464ff56c148c11`  
**Role & Authority:** Codex (Implementation & Documentation Agent — Research Planning and Protocol Authoring Only)  
**Decision Authorities:** Human Operator (Final Authority) and ChatGPT Research Auditor (Scientific Review Layer)  
**Execution Authorization:** Strictly **`NONE`** (Task 0 provides zero evaluation or experiment authorization)

---

## 1. Scientific Mission & Background

### 1.1 Mission Statement
To transition the QIT hybrid quantum optimization platform from small-scale proof-of-principle transfer to rigorous finite-statistics characterization, end-to-end resource costing, and competitive boundary mapping against state-of-the-art classical solvers. Milestone M3 operates under the strict principle that **quantum advantage is not assumed**, negative results are first-class scientific outcomes, and analytical derivations must never be conflated with empirical physical execution.

### 1.2 Validated Inherited Baseline
- **Milestone M1 (`ACCEPTED / CLOSED`):** Demonstrated the complete evidence chain on a two-qubit reference scheduling instance (`CLASSICAL_EXACT` $\to$ `IDEAL_STATEVECTOR` $\to$ `IDEAL_SHOTS` $\to$ `NOISE_MODEL` $\to$ `TRANSPILED_RESOURCE` $\to$ `REAL_QPU` on `ibm_fez`). Exploratory optimization signal passed; quantum advantage claim: `NONE`.
- **Milestone M2 (`ACCEPTED / CLOSED`):** Multi-instance generalization and scaling characterization across 25 matrix slots ($N=3$ to $N=8$, up to 32 logical qubits) under candidate-based one-hot encoding with ring XY mixer. Hardware execution validated on `ibm_fez` with full execution-time provenance capture; quantum advantage claim: `NONE`.
- **Task 31 Campaign (`ACCEPTED / CLOSED`):** Preregistered transfer experiment of fixed-angle single-layer ($p=1$) XY-QAOA ($\gamma = 5\pi/8, \beta = 15\pi/8$) across $N=32$ unseen held-out synthetic scheduling fixtures (Group A: $N_A=16, N_{\text{feas}}=1$; Group B: $N_B=16, 6 \le N_{\text{feas}} \le 20$; $n \le 18$).
  - **Task 31D Primary Result:** Positive feasible-subspace probability transfer confirmed statistically: $S = 31 / 32$, exact one-sided sign test $p = 7.6834 \times 10^{-9} \ll 0.05$, median $\Delta P_F = +0.073295$, Hodges–Lehmann pseudomedian $+0.078728$ ([`experiments/task31d/scientific_closure.md`](../../experiments/task31d/scientific_closure.md)). Single negative transfer on `fixture_12` ($\Delta P_F = -0.000848, 0.939\times$) preserved uncensored.
  - **Task 31C Classical Baseline:** Classical exact solvers solved all 32 fixtures deterministically in milliseconds: CP-SAT mean $0.88\text{ ms}$ (max $2.35\text{ ms}$), DFS backtracking mean $0.015\text{ ms}$ (max $0.038\text{ ms}$).
  - **Advantage Assessment:** Canonical verdict strictly recorded as `TRANSFER_EFFECT_CONFIRMED_STATISTICALLY_SIGNIFICANT / NO_DEMONSTRATED_QUANTUM_ADVANTAGE`.

---

## 2. Active Scope vs. Deferred Research Tracks

In accordance with [`docs/M3_RESEARCH_SCOPE_PROPOSAL.md`](../M3_RESEARCH_SCOPE_PROPOSAL.md), M3 candidate research is prioritized to prevent uncontrolled resource expenditure:

```mermaid
flowchart TD
    subgraph Active Scope (Immediate Charter Focus)
        T1["Track 1: Finite-Shot Sampling & Analytic Distribution"]
        T4["Track 4: Competitive Classical Controls & End-to-End Costing"]
    end
    subgraph Deferred / Proposed Scope (Requires Future Human Gating)
        T2["Track 2: Noise Sensitivity & Error Thresholds (NOISE_MODEL)"]
        T3["Track 3: Algorithmic Scaling 20-40 Qubits (MPS/HPC)"]
        T5["Track 5: Real QPU Verification (ibm_fez / Heron r2)"]
        T6["Track 6: Cross-Family Combinatorial Transfer"]
    end

    Active Scope -->|Phase 1 Completion & Human Gate G-M3-FUTURE| Deferred / Proposed Scope
```

- **Active Scope (Tracks 1 & 4):**
  - **Track 1:** Analytical and finite-sampling characterization of feasible solution discovery under shot budgets $K \in \{256, 1024, 4096\}$.
  - **Track 4:** Comprehensive, end-to-end fair resource accounting and competitive comparison against classical baselines (CP-SAT, DFS, Greedy, Randomized Search).
- **Deferred / Proposed Scope (Tracks 2, 3, 5, 6):**
  - Remain strictly proposals. No charter authorization, experiment design freeze, or execution permitted without a separate formal scoping gate (`G-M3-FUTURE`).

---

## 3. Research Questions & Testable Hypotheses

### 3.1 Track 1 — Finite Sampling and Probability Concentration

**Research Question 1 (RQ1):**  
*Given the ideal statevector feasibility probabilities $P_F$ established in Task 31D across 32 fixtures, with what quantitative reliability do finite shot budgets of $K \in \{256, 1024, 4096\}$ guarantee observing at least one valid feasible schedule, and how does this reliability depend on feasibility sparsity?*

#### Hypotheses Formulation

| Hypothesis | Proposition | Epistemic Classification | Measurable Estimand | Comparison / Test | Support / Rejection Criteria | Evidence Class |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **H1.1** | For any fixture where $P_F(\text{QAOA}) > P_{\text{uniform}}$, the probability of observing at least one feasible schedule satisfies $P_{\text{success}}(\text{QAOA}, K) > P_{\text{success}}(\text{uniform}, K)$ for all identical $K \ge 1$. | **Mathematical Monotonicity Identity (Not an Empirical Discovery)** | $P_{\text{success}}(K) = 1 - (1 - P_F)^K$ | Analytic evaluation across 32 fixtures at $K \in \{256, 1024, 4096\}$ | **Supported analytically** as a mathematical identity of probability theory ($P_F > P_{\text{uniform}} \implies 1 - (1 - P_F)^K > 1 - (1 - P_{\text{uniform}})^K$). Generating empirical discovery or statistical validation claims from H1.1 is strictly prohibited. | `IDEAL_STATEVECTOR_DERIVED_ANALYTIC` |
| **H1.2** | In ultra-sparse fixtures ($N_{\text{feas}} = 1$, Group A), a limited shot budget ($K = 256$) leaves a non-negligible risk of zero feasible solutions ($P_{\text{zero}} > 0.01$), even when relative transfer enrichment is positive ($\Delta P_F > 0, E_i > 1$). | **EXPLORATORY / POST_HOC Distributional Characterization (Non-Confirmatory)** | $P_{\text{zero}}(K) = (1 - P_F)^K$ on Group A | Proportion of Group A fixtures with $P_{\text{zero}}(256) > 0.01$ | **`NOT_SUPPORTED_EXPLORATORY`**: In Task 1A analytical evaluation, only 2 of 16 Group A fixtures (12.5%, specifically `fixture_10` at 1.18% and `fixture_12` at 3.47%) exhibited $P_{\text{zero}}(256) > 0.01$, failing the post-hoc $\ge 25\%$ (4/16) threshold. Classified strictly as **EXPLORATORY / POST_HOC**; must not be claimed as a confirmatory hypothesis. | `IDEAL_STATEVECTOR_DERIVED_ANALYTIC` |
| **H1.3** | As the shot budget increases from $K=256$ to $K=1024$ and $K=4096$, the marginal gain in success probability per shot exhibits diminishing returns across both groups. | **Mathematical Concavity Identity (Not an Empirical Discovery)** | Marginal rate of return: $\frac{\Delta P_{\text{success}}}{\Delta K}$ | $\frac{P_{\text{success}}(1024) - P_{\text{success}}(256)}{1024 - 256}$ vs $\frac{P_{\text{success}}(4096) - P_{\text{success}}(1024)}{4096 - 1024}$ | **Supported analytically** as a mathematical property of strictly concave functions ($f''(K) < 0$ for $P_F \in (0, 1)$). Must not be claimed as an empirical discovery or independent statistical finding. | `IDEAL_STATEVECTOR_DERIVED_ANALYTIC` |

> [!IMPORTANT]
> **Separation of Analytical Identities from Empirical Findings:**  
> Both H1.1 and H1.3 are analytical consequences of probability theory and calculus (strict monotonicity and strict concavity of the binomial success function $f(K, p) = 1 - (1-p)^K$ for $p \in (0, 1)$). Neither may ever be cited as an empirical quantum discovery or independent statistical validation.

---

### 3.2 Track 4 — Competitive Classical Comparison & Fair Cost Accounting

**Research Question 4 (RQ4):**  
*Under an end-to-end resource and wall-clock cost model—accounting for circuit compilation, parameter optimization, execution/sampling, and independent validation—can fixed-angle single-layer XY-QAOA be competitive with classical exact solvers (CP-SAT, DFS) or classical heuristics on the task of finding a first verified feasible schedule?*

#### Hypotheses Formulation

| Hypothesis | Proposition | Epistemic Classification | Measurable Estimand | Comparison / Test | Support / Rejection Criteria | Evidence Class |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **H4.1** | On the current synthetic scheduling family ($n \le 18$), classical exact solvers (CP-SAT, DFS) maintain an overwhelming end-to-end wall-clock and computational cost advantage over QAOA when all lifecycle costs are included. | **Testable Empirical Baseline Hypothesis** | Total end-to-end wall-clock time $T_{\text{e2e}}$ to first verified feasible solution | Ratio $\frac{T_{\text{e2e}}(\text{QAOA})}{T_{\text{e2e}}(\text{CP-SAT})}$ and $\frac{T_{\text{e2e}}(\text{QAOA})}{T_{\text{e2e}}(\text{DFS})}$ | **Supported** if classical exact solvers achieve smaller wall-clock and zero failure rate across 100% (32/32) of fixtures against measured quantum costs. **Mandatory Telemetry Rule:** If quantum execution costs are unmeasured, telemetry must be recorded as `NOT_MEASURED` and the outcome evaluated as `INCONCLUSIVE`. Inferring algorithmic superiority from unmeasured channels is prohibited. **Not Supported** if QAOA matches or outperforms classical exact solvers on any fixture under complete telemetry. | `CLASSICAL_EXACT` vs `TRANSPILED_RESOURCE` / `IDEAL_STATEVECTOR_DERIVED_ANALYTIC` |
| **H4.2** | Probability enrichment ($\Delta P_F > 0$) achieved by QAOA does not translate into practical algorithmic superiority over classical randomized or greedy heuristics when decoding and validation overheads are incorporated. | **Testable Comparative Hypothesis** | Expected wall-clock cost per verified success $\mathbb{E}[C_{\text{success}}]$ according to solver paradigm: sequential streaming $C_{\text{setup}} + \frac{c_{\text{sample}} + c_{\text{decode}}}{P_F}$, batch $K$-shot $C_{\text{setup}} + \frac{1-q}{q}\mathbb{E}[C_{\text{fail}}] + \mathbb{E}[C_{\text{success\_batch}}]$ with $q = 1 - (1-P_F)^K$ (or $C_{\text{setup}} + \frac{C_{\text{batch}}(K)}{q}$ under constant batch cost), or deterministic exact $T_{\text{e2e}} = C_{\text{success}}^{\text{exact}}$ strictly conditional on `SUCCESS` | $\mathbb{E}[C_{\text{success}}](\text{QAOA, batch } K)$ vs $\mathbb{E}[C_{\text{success}}](\text{Randomized, seq})$ vs $C_{\text{success}}(\text{Greedy})$ | **Supported** if $\mathbb{E}[C_{\text{success}}](\text{QAOA}) > \mathbb{E}[C_{\text{success}}](\text{Classical})$ across $\ge 80\%$ of fixtures where all cost components are empirically measured. **Mandatory Telemetry Rule:** If quantum sampling, decoding, or execution times are missing or `NOT_MEASURED`, the outcome must evaluate to `INCONCLUSIVE`. Inferring algorithmic superiority or inferiority from unmeasured channels is prohibited. **Not Supported** otherwise. | `CLASSICAL_HEURISTIC` vs `CLASSICAL_EMPIRICAL` vs `IDEAL_STATEVECTOR_DERIVED_ANALYTIC` |
| **H4.3** | When accounting for parameter discovery amortization, state preparation, circuit transpilation, execution, and verification, the break-even problem scale cannot be directly extrapolated from small synthetic instances ($n \le 18$). | **Methodological Boundary Statement** | Extrapolation error and scaling fit variance across instance sizes | Goodness-of-fit of runtime scaling models across $n \in [7, 18]$ | **Supported** if runtime variance and overhead components dominate asymptotic exponents in this regime. | Multi-Class Analytical Synthesis |

> [!WARNING]
> **No Pre-Judged Findings & Telemetry Integrity:** None of H4.1, H4.2, or H4.3 are considered pre-validated findings. They are structured hypotheses subject to formal pre-registration and benchmark execution gates. If key quantum cost telemetry is `NOT_MEASURED`, outcomes must strictly evaluate to `INCONCLUSIVE` rather than asserting confirmed classical or quantum performance superiority.

---

## 4. Evidence Classification & Separation Rules

In strict compliance with [`sources/AGENTS.md`](../../sources/AGENTS.md) and [`sources/PROJECT_STATE.md`](../../sources/PROJECT_STATE.md), evidence classes must remain strictly isolated:

```text
CLASSICAL_EXACT               Deterministic exact solvers (CP-SAT, DFS Backtracking)
CLASSICAL_HEURISTIC           Deterministic polynomial heuristics (Greedy List Scheduler)
CLASSICAL_EMPIRICAL           Stochastic classical sampling (Randomized Monte Carlo search)
IDEAL_STATEVECTOR_DERIVED_ANALYTIC  Exact algebraic functions of frozen Task 31D statevectors
IDEAL_SHOTS                   Simulated finite Aer sampling with multinomial variance
NOISE_MODEL                   Density matrix or Pauli twirling noisy simulation (Deferred)
TRANSPILED_RESOURCE           Gate counts, layout routing, and circuit depth for hardware targets
REAL_QPU                      Physical quantum processor execution (Deferred)
```

**Non-Negotiable Isolation Constraints:**
1. **Analytic vs. Shot:** Results derived algebraically from statevector probabilities $P_F$ are classified as `IDEAL_STATEVECTOR_DERIVED_ANALYTIC`. They must **NEVER** be reported as `IDEAL_SHOTS` or empirical sampling.
2. **Simulator Time vs. QPU Time:** Classical simulation CPU time (evaluating Qiskit statevectors or Aer shots) must **NEVER** be presented as quantum processor execution time.
3. **Hypothetical Cost Models:** Any model extrapolating physical QPU execution times must be explicitly marked as `THEORETICAL_COST_MODEL` and kept strictly distinct from empirically measured wall-clock telemetry.

---

## 5. Governance & Human Decision Gate Structure

Milestone M3 establishes an explicit sequence of human-controlled decision gates. No gate opens automatically:

```mermaid
flowchart TD
    G0["G-M3-0: Charter & Protocol Approval (Human & Auditor)"] --> G1A["G-M3-1A: Analytic Evaluation Authorization (Track 1)"]
    G0 --> G4A["G-M3-4A: Benchmark Protocol & Harness Freeze (Track 4)"]
    G1A -->|Review Analytic Findings| G1B["G-M3-1B: Empirical Shot Simulation Authorization"]
    G4A -->|Review Benchmark Harness| G4B["G-M3-4B: Benchmark Execution Authorization"]
    G1B & G4B -->|Phase 1 Synthesis Review| GFUTURE["G-M3-FUTURE: Scoping for Tracks 2, 3, 5, 6"]
```

1. **Gate G-M3-0 — Charter & Protocol Approval (Present Gate):**
   - Review and formal approval of this Charter, Track 1 Protocol, Track 4 Protocol, Acceptance Criteria, and Budget Proposal.
2. **Gate G-M3-1A — Track 1 Analytic Authorization:**
   - Authorizes computing the analytical finite-shot metrics on the 32 frozen Task 31D fixtures without any quantum simulation (proposed runtime ceiling $\le 30.0$ seconds wall-clock, expected $< 5.0$ seconds, RAM $512\text{ MiB}$; status is strictly `PROPOSED / APPROVAL_REQUIRED` with zero active authorization).
3. **Gate G-M3-1B — Track 1 Shot Simulation Authorization:**
   - Authorizes empirical Aer shot simulation, PRNG seeds, and finite-sample replication campaigns.
4. **Gate G-M3-4A — Track 4 Benchmark Design Freeze:**
   - Freezes the end-to-end cost accounting harness, independent oracle instrumentation, and classical solver configurations.
5. **Gate G-M3-4B — Track 4 Benchmark Execution Authorization:**
   - Authorizes executing the standardized comparative benchmark harness on the 32 fixtures.
6. **Gate G-M3-FUTURE — Milestone Extension Gate:**
   - Scoping and resource authorization for Tracks 2, 3, 5, and 6.

---

## 6. Prohibitions & Stop Conditions

The following actions are strictly prohibited in Task 0 and throughout Milestone M3 planning:
1. **No Rerunning Historical Tasks:** Task 29, Task 30, and Task 31 artifacts must not be modified, overwritten, or recomputed.
2. **No Access to Protected Ledgers:** `authorization.json` and `budget.sqlite3` from past tasks are immutable and must not be accessed or modified.
3. **Zero Real Execution in Task 0:** No QAOA evaluations, no Aer shot simulations, no benchmark executions, no remote calls, and no git pushes.
4. **No Unjustified Upgrades:** No prototype or hypothesis may be marked as validated without reproducible, peer-reviewed evidence.
5. **Stop Condition:** If any uncommitted changes threaten historical evidence, or if canonical HEAD diverges from `246516eb2fea76327399704777464ff56c148c11`, execution must immediately halt with status `BLOCKED`.
