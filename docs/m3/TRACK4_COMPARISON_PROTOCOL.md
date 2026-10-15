# Track 4 — Competitive Classical Comparison Protocol
## End-to-End Fair Cost Accounting & Algorithmic Boundary Mapping

**Document Type:** Formal Benchmark & Cost-Accounting Protocol  
**Track:** `Track 4 — Competitive Classical Controls & End-to-End Resource Accounting`  
**Status:** `DRAFT_READY_FOR_REVIEW`  
**Governing Charter:** [`docs/m3/M3_RESEARCH_CHARTER.md`](M3_RESEARCH_CHARTER.md)  
**Historical Classical Data:** Task 31C Benchmark ([`experiments/task31c/classical_results.json`](../../experiments/task31c/classical_results.json))  
**Evidence Classes:** `CLASSICAL_EXACT`, `CLASSICAL_HEURISTIC`, `CLASSICAL_EMPIRICAL` vs. `TRANSPILED_RESOURCE` & `THEORETICAL_COST_MODEL`  
**Execution Authorization:** Strictly **`NONE`** (Task 0 provides zero execution authorization; harness freeze requires Gate `G-M3-4A` and execution requires Gate `G-M3-4B`)

---

## 1. Scientific Objective & Rationale

In Milestone M1, M2, and Task 31, quantum algorithms demonstrated localized probabilistic enrichment ($P_F(\text{QAOA}) > P_{\text{uniform}}$). However, Task 31C demonstrated that standard classical solvers (CP-SAT and DFS) solve the same 32 synthetic instances in sub-millisecond times ($0.015\text{ ms}$ to $0.88\text{ ms}$).

A persistent risk in quantum algorithm benchmarking is **asymmetric cost accounting**—e.g., comparing raw quantum execution time while ignoring circuit compilation, decoding, and failure retries, or comparing against artificially weakened classical baselines.

The objective of **Track 4** is to enforce a **symmetric, end-to-end fair cost accounting protocol** that evaluates whether fixed-angle QAOA can be competitive with classical methods in finding valid scheduling solutions, and where the break-even boundaries lie.

---

## 2. Benchmark Task Definitions

To prevent conflation between feasibility satisfaction and schedule optimization, two distinct tasks are formally specified:

```mermaid
flowchart TD
    Task1["Primary Task: First Independently Validated Feasible Schedule"]
    Task2["Secondary Task: Reaching Pre-Specified Makespan Quality Threshold"]
    Task1 -.->|Strictly Separated Metrics| Task2
```

### 2.1 Primary Task: Time and Cost to First Validated Feasible Schedule
- **Objective:** Find any machine assignment and start-time schedule that satisfies all problem constraints (machine eligibility, non-overlapping execution, processing durations).
- **Termination Criterion:** Acceptance by the independent classical verifier (`check_schedule` / `IndependentOracle`).
- **Metric:** End-to-end wall-clock time, CPU time, and total cost to the first verified feasible solution ($T_{\text{first-feas}}$).

### 2.2 Secondary Task: Reaching Pre-Specified Solution Quality Threshold
- **Objective:** Find a valid schedule achieving makespan $C_{\max} \le C^*_{\text{threshold}}$.
- **Requirement:** Evaluated strictly using separate optimization metrics; feasibility and makespan optimality must never be conflated.

> [!IMPORTANT]
> **Clarification of CP-SAT `OPTIMAL` Label in Task 31C:**  
> In Task 31C, CP-SAT was executed against the pure feasibility/satisfaction model. In Google OR-Tools CP-SAT, an `OPTIMAL` status returned on a pure satisfaction problem certifies mathematically that the constraints are satisfiable (a feasibility witness has been found). It does **NOT** certify that the schedule achieves minimal makespan unless a makespan objective function was explicitly modeled and solved. Track 4 documents must maintain this strict distinction.

---

## 3. Algorithm Baseline Inventory

### 3.1 Active Classical Solvers (Mandatory Controls)

| Solver | Algorithm Family | Implementation / Version | Configuration & Search Strategy | Evidence Class |
| :--- | :--- | :--- | :--- | :--- |
| **CP-SAT** | Exact Constraint Programming | OR-Tools `9.15.6755` | Deterministic constraint propagation, SAT clause learning, single-worker deterministic search | `CLASSICAL_EXACT` |
| **DFS** | Exact Backtracking Search | Pure Python / Custom | Recursive depth-first branch-and-bound on valid machine placements, early-exit on first feasible leaf | `CLASSICAL_EXACT` |
| **Greedy** | Constructive Heuristic | Pure Python / Custom | Earliest-deadline / shortest-processing-time list scheduling without backtracking | `CLASSICAL_HEURISTIC` |
| **Randomized Search** | Monte Carlo Stochastic Search | Pure Python / `random.Random` | Uniform independent one-hot state sampling with replacement ($K=4096, R=10$ repeats, locked seed) | `CLASSICAL_EMPIRICAL` |

### 3.2 Candidate Solvers for Future Scoping (Deferred)
- **Simulated Annealing (SA):** Metropolis-Hastings state transitions over candidate one-hot subspace.
- **Tabu Search (TS):** Local neighborhood search with short-term recency memory.
- **Status:** **PROPOSED CANDIDATE ONLY**. Subject to independent evaluation and human authorization under Gate `G-M3-4A`. Not active in the baseline protocol.

---

## 4. End-to-End Cost Accounting Framework

To establish rigorous parity, all algorithms must be evaluated under a structured cost decomposition that partitions one-off preparation from dynamic search and explicitly prevents double counting:

$$T_{\text{e2e}} = C_{\text{setup}} + C_{\text{dynamic}}$$

where:
$$C_{\text{setup}} = C_1 + C_{2, \text{amort}} + C_3$$
$$C_{\text{dynamic}} = \sum_{j=1}^M \left( C_{4, j} + C_{5, j} + C_{7, j} \right)$$

```mermaid
flowchart LR
    subgraph Upfront Setup [One-Off Setup Costs]
        C1["C1: Load & Encode"] --> C2["C2: Param Tuning (Amortized C2/N)"]
        C2 --> C3["C3: Circuit Synthesis & Transpile"]
    end
    subgraph Dynamic Search [Dynamic Search / Sampling Loop]
        C3 --> C4["C4: Execution & Sampling (Attempt j)"]
        C4 --> C5["C5: Decode & Verify (Attempt j)"]
        C5 --> C7["C7: Queue & Network (QPU Only)"]
        C7 -->|If Infeasible & Retry| C4
    end
    subgraph Accounting [Non-Additive Partitioning]
        Dynamic["Total Dynamic = C_successful + C6 (Failed Retries)"]
    end
```

### 4.1 Cost Component Definitions & Anti-Double-Counting Rules

1. **One-Off Setup & Preparation Costs ($C_{\text{setup}}$):**
   - **$C_1$ — Problem Loading & Representation:** Parsing JSON fixtures, building internal data structures, constructing binary variables or one-hot index mappings (one-off per instance).
   - **$C_2$ — Parameter Search & Tuning Cost (Sunk / Amortized):**
     - For classical solvers: Zero (standard default configurations used).
     - For QAOA: The historical cost of tuning $(\gamma, \beta)$ (e.g., Task 29F 256-point grid search = 256 statevector evaluations). Must be reported both as a sunk fixed setup cost ($C_2$) and amortized across the benchmark family ($C_{2, \text{amort}} = C_2 / N$).
   - **$C_3$ — Circuit Construction & Compilation / Transpilation:** Translating QUBO/Ising Hamiltonians into quantum gates, synthesizing $W$-state initializers, synthesizing ring XY mixers, target hardware layout routing, and pulse scheduling (one-off per instance/circuit). For classical solvers: Zero.

2. **Per-Attempt Dynamic Search Costs ($C_{\text{dynamic}}$):**
   - **$C_4$ — Execution & Measurement / Sampling:**
     - For classical solvers: Solver engine CPU search time for attempt $j$.
     - For quantum simulation: Classical CPU/GPU statevector or Aer shot simulation time for attempt $j$.
     - For physical QPU: Physical gate duration ($T_{\text{gate}} \times \text{depth}$) plus readout time ($T_{\text{meas}}$) multiplied by shot count $K$ for attempt $j$.
   - **$C_5$ — Decoding & Independent Verification:** Monotonic wall-clock time required to convert raw bitstrings/solutions into concrete schedules and evaluate them against the independent oracle (`check_schedule`) for attempt $j$.
   - **$C_7$ — Infrastructure, Queue, and Communication Overhead (Hardware Only):** Cloud API network latency, job serialization, and hardware queue wait time for attempt $j$. Applicable **strictly** to physical QPU evidence classes (Zero for local classical execution).

3. **Failure, Retry, and Timeout Accounting ($C_6$ Partition — Anti-Double-Counting Rule):**
   - An attempt (a single sample in streaming mode, or a $K$-shot batch in batch mode) that yields zero valid feasible schedules is recorded as an unsuccessful attempt.
   - **Strict Anti-Double-Counting Rule:** Total measured monotonic wall-clock runtime $T_{\text{wall}}$ directly measures all elapsed time from process launch to acceptance or timeout. Therefore, $C_6$ is **NOT** an additive surcharge on top of $T_{\text{wall}}$.
   - Rather, $C_6$ is the exact partitioned sum of dynamic costs expended on instrumented unsuccessful attempts:
     - **On `SUCCESS` (solved on attempt $M$):**
       $$C_6 = \sum_{j=1}^{M-1} \left( C_{4, j} + C_{5, j} + C_{7, j} \right)$$
       and total runtime decomposes cleanly without double counting:
       $$T_{\text{e2e}} = C_{\text{setup}} + C_6 + \left( C_{4, M} + C_{5, M} + C_{7, M} \right)$$
       where $(C_{4, M} + C_{5, M} + C_{7, M})$ is the terminal successful attempt cost.
     - **On `TIMEOUT` (no feasible schedule found before hard timeout):**
       $C_6$ is strictly the sum of dynamic costs expended across the $M_{\text{failed}}$ completed unsuccessful attempts prior to timeout abortion:
       $$C_6 = \sum_{j=1}^{M_{\text{failed}}} \left( C_{4, j} + C_{5, j} + C_{7, j} \right)$$
       The total observed wall-clock duration $T_{\text{wall}} \ge T_{\text{timeout}}$ is recorded separately as the observed timeout duration. The equation $C_6 = T_{\text{timeout}}$ is strictly rejected: equating $C_6$ to $T_{\text{timeout}}$ conflates observed elapsed timeout duration with measured failed attempt costs and violates the additive decomposition ($T_{\text{wall}} \ge C_{\text{setup}} + C_6$). In a timeout outcome, $T_{\text{e2e}}$ is undefined / censored (`TIMEOUT`).

---

## 5. Standardized Reporting Metrics & Expected Cost Models

### 5.1 Disambiguation of $P_F$ vs. $P_{\text{success}}(K)$

A fundamental distinction must be maintained between single-candidate feasibility yield and cumulative batch feasibility probability:

1. **$P_F$ (or $P_{\text{feas}}$) — Single-Candidate Feasibility Probability:**  
   The stationary probability that an individually drawn candidate bitstring $x$ belongs to the feasible subspace $\mathcal{F}$:
   $$P_F = \sum_{x \in \mathcal{F}} |\langle x | \psi \rangle|^2 \quad \in [0, 1]$$
   Governs sequential, single-candidate sampling processes (Regime A).
2. **$P_{\text{success}}(K)$ — Cumulative Batch Feasibility Probability:**  
   The probability that a batch of $K$ independent projective measurement shots contains **at least one** feasible bitstring:
   $$P_{\text{success}}(K) = \Pr(S_K \ge 1) = 1 - (1 - P_F)^K \quad \in [0, 1]$$
   Governs atomic batch sampling and QPU job execution (Regime B).
3. **Non-Conflation Rule:** $P_F$ and $P_{\text{success}}(K)$ have different numerical values, different scaling behaviors, and apply to different operational regimes. They must never be substituted for each other.

---

### 5.2 Mathematical Formulations of Expected Cost of Success ($\mathbb{E}[C_{\text{success}}]$)

To ensure fair accounting across heterogeneous solver architectures, $\mathbb{E}[C_{\text{success}}]$ is defined explicitly across three distinct algorithmic regimes:

#### Regime A: Sequential Streaming Search (Single-Candidate Draws with Early Exit)
*Applies to:* Classical Randomized Monte Carlo Search, stochastic local search testing candidates sequentially with immediate oracle verification.
- Number of candidate draws until first feasible solution follows a Geometric distribution: $N \sim \text{Geometric}(P_F)$.
- Expected number of draws: $\mathbb{E}[N] = \frac{1}{P_F}$ (strictly for $P_F > 0$).
- Expected wall-clock cost:
  $$\mathbb{E}[C_{\text{success}}^{\text{seq}}] = C_{\text{setup}} + \frac{c_{\text{sample}} + c_{\text{decode}}}{P_F} \quad (\text{for } P_F > 0)$$
  where $c_{\text{sample}}$ and $c_{\text{decode}}$ are the marginal single-candidate sampling and decoding times.

#### Regime B: Batch Sampling ($K$-Shot Execution with Batch Decoding)
*Applies to:* Fixed-angle XY-QAOA executed via Qiskit Aer or physical QPU, where shots are submitted in atomic batches of size $K \in \{256, 1024, 4096\}$.
- Let $q$ denote the probability that an atomic batch of size $K$ contains at least one feasible bitstring:
  $$q = P_{\text{success}}(K) = 1 - (1 - P_F)^K \quad (\text{for } q > 0)$$
- The number of failed batch submissions prior to the first successful batch follows a geometric distribution on failures, $N_{\text{fail}} \sim \text{Geometric}_{\text{failures}}(q)$, with expected value:
  $$\mathbb{E}[N_{\text{fail}}] = \frac{1 - q}{q}$$
- The expected total cost to first verified feasible solution explicitly partitions the conditional costs of failed and successful batches:
  $$\mathbb{E}[C] = C_{\text{setup}} + \left(\frac{1 - q}{q}\right) \mathbb{E}[C_{\text{fail}}] + \mathbb{E}[C_{\text{success\_batch}}]$$
  where:
  - $\mathbb{E}[C_{\text{fail}}] = C_{\text{batch\_exec}}(K) + C_{\text{batch\_decode, fail}}(K) + C_7(K)$ is the conditional expected cost of an unsuccessful batch where all $K$ candidates are decoded and rejected ($C_{\text{batch\_decode, fail}}(K) = K \cdot c_{\text{decode}}$).
  - $\mathbb{E}[C_{\text{success\_batch}}] = C_{\text{batch\_exec}}(K) + \mathbb{E}[C_{\text{batch\_decode, success}}] + C_7(K)$ is the conditional expected cost of the terminal successful batch. If post-processing allows streaming decode with early exit upon finding the first feasible schedule after inspecting $k^* \le K$ candidates, $\mathbb{E}[C_{\text{batch\_decode, success}}] = \mathbb{E}[k^*] \cdot c_{\text{decode}} \le K \cdot c_{\text{decode}}$.
- **Simplified Constant Batch Cost Formulation:**
  Under the simplifying assumption that each batch is processed in full without early exit (or that conditional batch costs are identical, $\mathbb{E}[C_{\text{fail}}] = \mathbb{E}[C_{\text{success\_batch}}] = C_{\text{batch}}(K)$):
  $$\mathbb{E}[C_{\text{success}}^{\text{batch}}] = C_{\text{setup}} + \left( \frac{1 - q}{q} + 1 \right) C_{\text{batch}}(K) = C_{\text{setup}} + \frac{C_{\text{batch}}(K)}{q} = C_{\text{setup}} + \frac{C_{\text{batch\_exec}}(K) + C_{\text{batch\_decode}}(K) + C_7(K)}{P_{\text{success}}(K)}$$
  which preserves the standard geometric division formula as a special case.

#### Regime C: Deterministic Exact Solvers (CP-SAT, DFS Backtracking)
*Applies to:* Google OR-Tools CP-SAT, custom recursive DFS branch-and-bound, and deterministic greedy list schedulers.
- Search follows a single, deterministic branch-and-bound or constraint propagation trajectory. There is **no** Bernoulli trial sequence, and geometric division is mathematically inapplicable.
- **Conditional Identity Strictly on `SUCCESS`:**
  The identity $T_{\text{e2e}} = C_{\text{success}}^{\text{exact}}$ applies **strictly and exclusively** when the solver successfully finds and independently verifies a feasible schedule (`SUCCESS`):
  $$C_{\text{success}}^{\text{exact}} = T_{\text{e2e}} = C_{\text{setup}} + C_{\text{dynamic}} = C_1 + C_4 + C_5 \quad (\text{strictly conditional on status } \text{SUCCESS})$$
  (Directly measured as monotonic elapsed time $T_{\text{wall}}$ via `time.perf_counter_ns()`).
- **Separate Classification for `TIMEOUT` and `UNSAT`:**
  Deterministic runs that do not produce a verified feasible schedule must **never** equate $T_{\text{e2e}}$ to $C_{\text{success}}$:
  1. **`TIMEOUT` (Unresolved Execution Truncation):**
     If the deterministic solver exceeds the hard time ceiling ($T_{\text{wall}} \ge T_{\text{timeout}}$) before finding a solution or certifying unsatisfiability, the run is classified as `TIMEOUT` ($R_{\text{timeout}} = 1.0$). Here, $C_{\text{success}}^{\text{exact}}$ is formally **undefined** (`null`), and $T_{\text{wall}}$ reflects the elapsed truncation limit rather than a cost of success.
  2. **`UNSAT` (Mathematically Certified Infeasibility):**
     If the solver exhaustively explores the decision space or proves via conflict refutation that the problem instance admits zero feasible solutions (e.g., CP-SAT returns status `INFEASIBLE`, or DFS exhausts all branches with zero solutions):
     - The run is classified strictly as `UNSAT` (a valid, definitive mathematical certificate of infeasibility, distinct from both `SUCCESS` and `TIMEOUT`).
     - Because no feasible schedule exists in the instance, success is impossible, and $C_{\text{success}}$ is mathematically **not applicable** (`NOT_APPLICABLE_UNSAT`).
     - The measured elapsed time is recorded separately as the refutation / unsatisfiability proving runtime $T_{\text{unsat}} = C_1 + C_4$ (with $C_5 = 0$), and must **never** be labeled as $C_{\text{success}}$ or counted as an algorithmic failure.

---

### 5.3 Validity Assumptions and Boundary Conditions for $\mathbb{E}[C_{\text{success}}]$

1. **i.i.d. Bernoulli Process Assumption:** For stochastic solvers (QAOA shots, randomized search), successive candidate draws (Regime A) or successive batches (Regime B) are assumed to be independent and identically distributed with stationary probability $P_F$ or $P_{\text{success}}(K)$.
2. **Stationarity of Marginal Costs:** Execution and verification runtimes per candidate ($c_{\text{sample}}, c_{\text{decode}}$) or per batch ($C_{\text{batch\_exec}}, C_{\text{batch\_decode}}$) are assumed stationary across retries.
3. **Strict Positivity ($P > 0$):** Geometric expectation $\frac{1}{P}$ is strictly conditional on $P > 0$.
   - If $P_F = 0 \implies P_{\text{success}}(K) = 0$: $\mathbb{E}[C_{\text{success}}]$ is formally undefined / infinite ($\infty$). In serialized benchmark exports, it must be recorded as `null` with flag `UNDEFINED_ZERO_FEASIBILITY`.
4. **Finite Horizon & Timeout Truncation Disclosure:** Theoretical geometric expectations assume an unbounded sequence of trials. In empirical benchmarking with a hard timeout $T_{\text{timeout}}$ (e.g., $30.0\text{ s}$):
   - If a solver exceeds $T_{\text{timeout}}$ without finding a feasible schedule, empirical $\mathbb{E}[C_{\text{success}}]$ cannot be evaluated. The run must be terminated and recorded as `TIMEOUT`, with failure rate $R_{\text{timeout}} = 1.0$. The observed total timeout duration ($T_{\text{wall}} \ge T_{\text{timeout}}$) is recorded separately from the measured costs of completed unsuccessful attempts ($C_6$).
5. **Deterministic Non-Applicability & Outcome Classification:** CP-SAT and DFS must never be assigned an artificial $P_{\text{feas}}$ denominator. The identity $T_{\text{e2e}} = C_{\text{success}}$ holds strictly upon `SUCCESS`. For `TIMEOUT` and `UNSAT` outcomes, $C_{\text{success}}$ is recorded as `null` (with tags `TIMEOUT` and `NOT_APPLICABLE_UNSAT` respectively), and runtimes are classified under $T_{\text{timeout}}$ or $T_{\text{unsat}}$.

---

### 5.4 Standardized Reporting Metrics Table

Every solver run on every fixture must capture and serialize the following metrics:

| Metric | Notation | Unit | Description | Missing Data Policy |
| :--- | :--- | :--- | :--- | :--- |
| **Wall-Clock Time to First Solution** | $T_{\text{wall}}$ | Milliseconds (ms) | Elapsed monotonic wall-clock time from invocation start to independent verification acceptance. | Recorded as `TIMEOUT` if exceeded. |
| **CPU Time** | $T_{\text{CPU}}$ | Milliseconds (ms) | Sum of user and system CPU time consumed by solver process. | Recorded as `NOT_AVAILABLE` if process killed. |
| **Peak Memory Usage** | $\text{RSS}_{\text{peak}}$ | Megabytes (MiB) | Maximum physical resident set size tracked via Linux cgroups / `/proc/<pid>/statm`. | Must be reported for all completed runs. |
| **Single-Candidate Feasibility Yield** | $P_F$ ($P_{\text{feas}}$) | Probability $[0, 1]$ | Empirical proportion of measured candidates that are independently valid. | Must be verifiable by independent oracle. |
| **Batch Feasibility Probability** | $P_{\text{success}}(K)$ | Probability $[0, 1]$ | Cumulative probability of $\ge 1$ feasible solution in $K$ shots: $1 - (1 - P_F)^K$. | Labeled `NOT_APPLICABLE` for deterministic solvers. |
| **Terminal Outcome Status** | `status` | Categorical String | Solver termination classification: `SUCCESS` (feasible schedule verified), `TIMEOUT` (cutoff exceeded), or `UNSAT` (certified infeasibility). | Mandatory field for all runs. |
| **Expected Cost per Success** | $\mathbb{E}[C_{\text{success}}]$ | Milliseconds (ms) | Expected time to find one valid solution according to applicable regime (Sequential, Batch with split conditional costs, or Deterministic `SUCCESS`). | `UNDEFINED` / `null` if $P = 0$ or instance is `UNSAT`; `TIMEOUT` if timed out. |
| **Certified Refutation Time** | $T_{\text{unsat}}$ | Milliseconds (ms) | Elapsed monotonic wall-clock time for exact solver to mathematically prove that no feasible schedule exists. | Labeled `NOT_APPLICABLE` for satisfiable instances or stochastic solvers. |
| **Timeout Failure Rate** | $R_{\text{timeout}}$ | Proportion $[0, 1]$ | Frequency with which the solver failed to terminate before the allocated timeout. | Mandatory metric. |
| **Problem Solve Rate** | $R_{\text{solve}}$ | Proportion $[0, 1]$ | Proportion of satisfiable fixtures successfully solved ($N_{\text{solved}} / N_{\text{sat}}$). Instances proven `UNSAT` are segregated from solve rate denominators. | Mandatory metric. |
| **Circuit Gate Complexity** | $N_{\text{gates}}, d$ | Integer count | Total 2-qubit CZ gates and transpiled circuit depth (quantum only). | Labeled `NOT_APPLICABLE` for classical solvers. |

> [!CAUTION]
> **Handling of Unmeasured Telemetry & Prevention of Spurious Superiority Claims:**  
> 1. **Mandatory `NOT_MEASURED` Tagging:** Any metric or cost component ($C_1$ through $C_7$) that was not directly instrumented or recorded in an experiment must be labeled strictly as **`NOT_MEASURED`**. Fabricating proxy values, omitting unmeasured stages, or treating unmeasured overheads as zero is prohibited.
> 2. **Prohibition of Superiority Inferences from Unmeasured Channels:** Under no circumstances may an algorithmic performance superiority claim (neither classical over quantum nor quantum over classical) be declared based on cost components that are `NOT_MEASURED`.
> 3. **Mandatory `INCONCLUSIVE` Outcome on Telemetry Gaps:** When evaluating comparative hypotheses (such as H4.1 or H4.2), if key quantum execution ($C_4$), compilation ($C_3$), decoding ($C_5$), or queue/infrastructure ($C_7$) telemetry is `NOT_MEASURED` on physical hardware, the empirical hypothesis outcome must evaluate strictly to **`INCONCLUSIVE`** rather than `SUPPORTED`. Theoretical cost models (`THEORETICAL_COST_MODEL`) provide analytical boundaries but cannot serve as empirical proofs of superiority.

---

## 6. Simulation vs. Hardware Separation Rules

1. **Prohibition of Simulator Wall-Clock as QPU Time:**  
   Classical CPU simulation time (evaluating a statevector or Aer shots on an x86 server) reflects classical matrix multiplication speed, **NOT** quantum processor speed. It must **NEVER** be presented as quantum hardware latency.
2. **Physical QPU Model Separation:**  
   If a theoretical hardware execution time is modeled (e.g., assuming $100\text{ ns}$ CZ gates and $1\text{ }\mu\text{s}$ readout):
   - It must be explicitly tagged as `THEORETICAL_COST_MODEL`.
   - It must be reported side-by-side with actual transpiled circuit depth and gate counts.
   - It must never be merged with empirical classical CPU wall-clock times.
3. **Identical Experimental Conditions:**  
   Classical and quantum benchmarks must be executed on:
   - Identical 32 Task 31B fixtures (`fixtures/task31b/sha256.json`).
   - Identical independent verifier (`qit_solver.verifier.check_schedule`).
   - Identical CPU core pinning and thread allocation (BLAS threads fixed to 1).
   - Uniform hard timeout limit (e.g., 30.0s per instance).
4. **Enforcement of NOT_MEASURED and INCONCLUSIVE in Performance Claims:**  
   If physical quantum hardware runs are not conducted (such that physical $C_4$ and $C_7$ are absent), classical solvers cannot claim an empirical performance victory over physical quantum processors. The comparative outcome is strictly recorded as `INCONCLUSIVE` with respect to physical hardware advantage, and any comparison is bounded strictly to classical simulation cost analysis.

---

## 7. Classical Benchmark Re-Profiling (Gate G-M3-4B Roadmap)

While Task 31C provided initial runtimes for CP-SAT, DFS, Greedy, and Randomized Search, those measurements captured solver-core runtimes without instrumenting all 7 cost components (specifically problem ingestion and detailed memory profiling).

Upon authorization of Gate `G-M3-4A` (Harness Freeze) and Gate `G-M3-4B` (Execution Authorization), the re-profiling campaign will:
1. Wrap all classical solvers in a unified `BenchmarkHarness` instrumented with `time.perf_counter_ns()` and `/proc/self/statm` RSS trackers.
2. Synthesize and transpile the $p=1$ XY-QAOA circuits for all 32 fixtures to a standard target topology (e.g., IBM Heron r2 heavy-hex) to extract exact gate counts ($C_3$).
3. Generate a unified cost matrix comparing classical wall-clock against transpiled quantum resource requirements.
