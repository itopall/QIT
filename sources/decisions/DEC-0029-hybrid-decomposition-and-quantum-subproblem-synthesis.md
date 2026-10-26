# DEC-0029 — Hybrid Decomposition and Quantum Subproblem Synthesis & Milestone Decision

- **Status:** `ACCEPTED / CANONICAL_DECISION_RECORDED`
- **Date:** 2026-10-26 (TASK_OPT_15C Scientific Synthesis and Milestone Decision)
- **Scope:** Synthesis of evidence from TASK_OPT_14A through TASK_OPT_15B (adversarial benchmark creation, 480-trial classical validation, 600-evaluation classical decomposition pilot, and 99-subproblem quantum vs. classical comparison); evaluation of quantum encoding limitations; architecture milestone decision for QIT hybrid optimization.
- **Repository Base:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted modifications preserved)
- **Related Documents:**
  - Adversarial Discovery Reports: [`reports/task_opt_14a/adversarial_manifest.json`](../../reports/task_opt_14a/adversarial_manifest.json), [`reports/task_opt_14a/adversarial_discovery_report.json`](../../reports/task_opt_14a/adversarial_discovery_report.json), [`reports/task_opt_14a/adversarial_discovery_report.md`](../../reports/task_opt_14a/adversarial_discovery_report.md)
  - Adversarial Validation Reports: [`reports/task_opt_14b/adversarial_validation.json`](../../reports/task_opt_14b/adversarial_validation.json), [`reports/task_opt_14b/adversarial_validation.md`](../../reports/task_opt_14b/adversarial_validation.md)
  - Decomposition Pilot Reports: [`reports/task_opt_15a/pilot_decomposition_report.json`](../../reports/task_opt_15a/pilot_decomposition_report.json), [`reports/task_opt_15a/pilot_decomposition_report.md`](../../reports/task_opt_15a/pilot_decomposition_report.md)
  - Quantum Subproblem Reports: [`reports/task_opt_15b/quantum_subproblem_report.json`](../../reports/task_opt_15b/quantum_subproblem_report.json), [`reports/task_opt_15b/quantum_subproblem_report.md`](../../reports/task_opt_15b/quantum_subproblem_report.md)
  - Preceding Decisions: [`DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md`](DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md), [`DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md`](DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md), [`DEC-0021-m2-milestone-closure.md`](DEC-0021-m2-milestone-closure.md)
  - Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)
  - Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)

---

## 1. Evidence Verification & Comprehensive Audit

An independent quantitative verification of evidence across TASK_OPT_14A–15B was conducted during TASK_OPT_15C:

1. **48 Adversarial Candidates and Provenance (TASK_OPT_14A):**
   - 48 of 48 candidate instances in [`reports/task_opt_14a/candidates/`](../../reports/task_opt_14a/candidates/) were verified.
   - For all 48 instances, the manifest digest in [`reports/task_opt_14a/adversarial_manifest.json`](../../reports/task_opt_14a/adversarial_manifest.json), the internal `sha256` metadata, and the canonical serialization hash (`json.dumps({k: v for k, v in d.items() if k != "sha256"}, sort_keys=True)`) matched bit-for-bit without discrepancy.
   - Breakdown: 32 exploratory discovery candidates and 16 independent holdout candidates spanning 4 adversarial families (`cyclic_permutation_trap`, `deceptive_chasing_chain`, `four_way_exchange_cycle`, `interleaved_bottleneck_cliff`) across $N \in \{10, 25, 50, 100\}$.
   - Status remains preserved as `CANDIDATE` (unsealed).
2. **480 Classical Benchmark Trials (TASK_OPT_14B):**
   - Programmatically audited [`reports/task_opt_14b/adversarial_validation.json`](../../reports/task_opt_14b/adversarial_validation.json) containing 480 solver trial records ($48\text{ instances} \times 2\text{ solvers} \times 5\text{ repeats}$).
   - 240/240 CP-SAT trials certified `PROVEN_OPTIMAL` with dual bound duality gap = 0.0000 under lossless integer scaling.
   - 240/240 classical heuristic trials achieved 100% feasibility and 0 constraint violations.
   - Positive optimality gaps observed in 39/48 instances (81.25%), reaching up to 93.15%. Gaps persisted identically across all 5 repeats per instance, proving deterministic local search entrapment.
3. **600 Classical Decomposition Evaluations (TASK_OPT_15A):**
   - Audited [`reports/task_opt_15a/pilot_decomposition_report.json`](../../reports/task_opt_15a/pilot_decomposition_report.json) covering all 12 candidate instances at $N=25$ with a budget of 50 neighborhoods per instance ($12 \times 50 = 600$ subproblem evaluations).
   - Solver agreement between exhaustive combinatorial enumeration ($4^4 = 256$ states) and OR-Tools CP-SAT was 100.0% (600/600 evaluations).
   - Decomposition improved 9 of 12 instances (75.0%), reducing the mean heuristic gap from 30.66% to 17.61% (13.05% average gap reduction).
4. **99 Quantum Subproblem Comparisons (TASK_OPT_15B):**
   - Audited [`reports/task_opt_15b/quantum_subproblem_report.json`](../../reports/task_opt_15b/quantum_subproblem_report.json) across 99 evaluated 4-task neighborhoods from the $N=25$ suite (8 neighborhoods per instance for 9 instances, plus 9 neighborhoods for the 3 `deceptive_chasing_chain` instances to evaluate step 25).
   - Exactly 101,376 QAOA shots were executed ($99 \times 1024$ shots, composed of 4 parameter configurations $\times$ 256 shots).
   - Across all 101,376 shots, exactly 194 samples were feasible (overall feasibility rate = 0.1914%).
   - QAOA raw yielded 0 accepted improving moves across all 99 evaluations (0/99).
   - Classical exhaustive enumeration and CP-SAT identified improving moves in 31 of 99 neighborhoods (31/99), matching on optimal objective and move acceptance in 100.0% of cases (99/99).
5. **Runtime Calculations:**
   - Classical enumeration mean runtime per subproblem: **0.6474 ms**.
   - CP-SAT mean runtime per subproblem: **2.8052 ms**.
   - QAOA ($p=1$, AerSimulator) mean total runtime: **366.4757 ms** (circuit simulation: **348.6676 ms**).
   - Classical speedups over QAOA total runtime: **566.1x** for enumeration, **130.6x** for CP-SAT.
6. **Repair-Control Sample Accounting:**
   - Evaluated on exactly 3 targeted improving subproblems with 1024 shots each: step 8 of `cyclic_permutation_trap_n025_s20261201`, step 1 of `interleaved_bottleneck_cliff_n025_s20261201`, and step 25 of `deceptive_chasing_chain_n025_s20261201`.
   - In all 3 runs, both `QAOA_REPAIRED` and `RANDOM_REPAIRED` reached the exact certified subproblem optimum.
7. **Audit Findings & Discrepancy Flagging:**
   - *Draft Inconsistency in Discovery Report:* [`reports/task_opt_14a/adversarial_discovery_report.md`](../../reports/task_opt_14a/adversarial_discovery_report.md#L21-L22) text claims 36 positive gap instances (75.0%) and 12 holdout positive instances (75.0%), whereas the raw JSON data, summary tables, and TASK_OPT_14B audit confirm exactly 39 positive gap instances (81.25%) and 13 holdout positive instances (81.25%).
   - *Unverified Speedup Assertion in Report Text:* [`reports/task_opt_15b/quantum_subproblem_report.md`](../../reports/task_opt_15b/quantum_subproblem_report.md#L74) asserts classical enumeration is "~1,700x faster than QAOA p=1 simulation". While individual tail cases reached 2085x, the verified mean speedup is 566.1x (total) and 538.6x (simulation), and median speedup is 449.3x. The 1,700x claim is an unrepresentative tail figure.
   - *Repair Sample Size Qualification:* The repair control finding is robust across the evaluated cases, but the sample size ($N_{\text{repair}} = 3$) must be explicitly stated to prevent conflation with a full-suite 99-subproblem evaluation.

---

## 2. Scientific Synthesis & Analytical Findings

### 2.1 Why Classical Four-Task Decomposition Improves the Original Heuristic
The canonical classical heuristic relies on 1-opt (single-task reassignment) and 2-opt (pairwise swap) local search moves across 5 multi-starts. Adversarial families construct combinatorial energy barriers:
- In `deceptive_chasing_chain`, a greedy move places a decoy task on resource $R_1$, forcing a victim to DROP (+40 penalty). Swapping the decoy back incurs a +100 penalty on DROP, making every pairwise swap worsening (+60). Only a coordinated 3-tier cyclic shift ($DROP \to R_1, R_1 \to R_2, R_2 \to R_3$) can escape the trap.
- In `cyclic_permutation_trap` and `four_way_exchange_cycle`, capacities are saturated ($C_1 + C_2 + C_3 = N$), and off-diagonal cost penalties penalize intermediate 1-opt and 2-opt transitions.
- A 4-task decomposition operator simultaneously reassigns all 4 tasks within the neighborhood, considering all $4^4 = 256$ assignments at once. This natively executes 3-cycles, 4-cycles, and 3-tier displacement chains in a single step, bypassing intermediate energy barriers that block $(1\text{-opt} + 2\text{-opt})$ steepest descent.

### 2.2 Why QAOA Raw Fails to Find Improving Assignments
In all 99 evaluated neighborhoods (101,376 shots), QAOA raw produced zero accepted moves (0/99). The failure is two-fold:
1. *Extreme Feasibility Deficit:* Out of 101,376 shots, only 194 shots were feasible (0.191%). In 20 of 99 neighborhoods, zero feasible shots were sampled.
2. *Energy Hierarchy Inversion:* In the remaining 79 neighborhoods where feasible states were sampled, the lowest-energy states sampled by QAOA corresponded either to the existing incumbent or to non-improving sub-optimal configurations. Not a single shot sampled a state strictly better than the incumbent.

### 2.3 256 Logical Assignments vs. 65,536 Computational Basis States
The representation gap is mathematically fundamental:
- In the 4-task subproblem, each task has 4 discrete assignment options (resources $R_1, R_2, R_3$, or DROP). The true logical solution space contains exactly $4^4 = 256$ discrete configurations.
- Under the one-hot binary encoding, each (task, option) pair is mapped to an independent binary variable $x_{t, \text{opt}} \in \{0, 1\}$, requiring $4 \times 4 = 16$ logical qubits.
- The quantum computational basis spans $2^{16} = 65,536$ states in Hilbert space.
- The ratio of structurally valid one-hot states to computational basis states is:
  $$\frac{256}{65,536} = \frac{1}{256} \approx 0.00390625 \quad (0.3906\%)$$
- More than 99.6% of the computational Hilbert space corresponds to unphysical states where a task is simultaneously assigned to multiple resources or to no resource at all.

### 2.4 Influence of One-Hot Encoding and Soft Constraint Penalties
In [`qit_solver/quantum_execution.py`](../../qit_solver/quantum_execution.py#L71-L84), QAOA initializes an unconstrained uniform superposition $|+\rangle^{\otimes 16}$ using Hadamard gates and evolves under standard transverse X-mixers ($\sum_j X_j$). Constraints are enforced solely via soft quadratic penalties in the diagonal Hamiltonian $H_C$:
$$H_{\text{struct}} = P_{\text{struct}} \sum_t \left(\sum_{\text{opt}} N_{t, \text{opt}} - I\right)^2, \quad H_{\text{cap}} = P_{\text{cap}} \sum_r \text{Penalty}(r)$$
Because the mixer operates across all computational basis states, the wavepacket disperses across the 65,536-dimensional space. Soft penalties distort the objective landscape: if penalty coefficients are too low, the ground state violates constraints; if too high, the cost gradient is dominated by constraint terms rather than objective optimization.

### 2.5 Decomposition of the Feasibility Deficit
The observed 0.191% feasibility rate is not attributable to a single cause, but to an compounding interaction:
1. *Encoding Representation:* 99.61% of states are structurally invalid by construction.
2. *Mixer Architecture:* Transverse X-mixers rotate freely across subspace boundaries, continuously populating invalid Hamming-weight sectors.
3. *QAOA Depth ($p=1$):* A single phase-separation and mixer layer has limited expressive power. It cannot suppress 65,280 invalid states while resolving fine objective cost differences.
4. *Parameter Selection:* Grid sweep over $(\gamma, \beta)$ was restricted to 4 configurations $\times$ 256 shots to preserve budget parity ($N_{\text{shots}} \le 1024$). This grid cannot find optimal fine-tuned angles for each distinct neighborhood Hamiltonian.
*Conclusion:* The feasibility deficit is caused primarily by the combination of unconstrained one-hot encoding with an unconstrained X-mixer at depth $p=1$, compounded by limited parameter sampling budget.

### 2.6 Attribution of Classical Repair
The repair control experiment demonstrates that applying minimum-Hamming-distance classical repair to raw QAOA outputs yields identical solution quality to applying the same repair operator to uniform random bitstrings (`QAOA_REPAIRED` = 10.0, 16.5, 16.0 vs `RANDOM_REPAIRED` = 10.0, 16.5, 16.0). Both reach the exact certified optimum.
*Finding:* Solution quality in repaired QAOA is entirely attributable to the classical repair operator and tie-breaking mechanism. Asserting quantum improvement based on repaired samples masks the absence of quantum signal and constitutes false attribution.

### 2.7 What the Experiments Can and Cannot Establish About Quantum Advantage
- **What they establish:**
  1. For 4-task ($n=16$ qubit) subproblems, classical exhaustive enumeration is **566x faster** than simulated QAOA at $p=1$, guarantees 100% feasibility, and achieves provably optimal moves without parameter tuning.
  2. Standard soft-penalty QAOA with unconstrained transverse mixers suffers from severe subspace leakage and cannot compete with elementary classical routines on small subproblems.
  3. Hybrid decomposition is a viable classical metaheuristic strategy: it closed 37.5% of the gap on deceptive instances classically.
- **What they cannot establish:**
  1. The experiments do not establish an intrinsic upper bound on quantum algorithms in general (e.g., higher depth $p \ge 2$, constraint-preserving mixers, or alternative encodings like domain-wall or qudits).
  2. The experiments do not establish physical QPU performance, noise effects, or algorithmic scaling asymptotic limits.

---

## 3. Architecture Decision & Strategic Comparison

Three strategic directions for QIT development were evaluated:

| Criterion | Option A: Constraint-Preserving Quantum Encoding | Option B: Classical Large-Neighborhood Optimization | Option C: Measurable-Evidence Hybrid Architecture |
| :--- | :--- | :--- | :--- |
| **Description** | Replace one-hot/X-mixer with feasible subspace XY-mixers or domain-wall encodings to eliminate structural invalidity. | Focus entirely on classical LNS, tabu mechanisms, and CP-SAT neighborhood solving without quantum components. | Construct a modular hybrid harness where classical exact/heuristic solvers are default, and quantum adapters are optional plug-ins gated by empirical evidence. |
| **Scientific Value** | Tests whether eliminating subspace leakage restores competitive quantum sampling on small subproblems. | Maximizes classical solving capability; addresses practical scheduling scale ($N=100$). | Preserves QIT's core mission (hybrid quantum-classical evaluation) while enforcing strict classical control baselines. |
| **Resource Cost** | High quantum simulation/transpilation effort; requires custom circuit synthesis. | Low; leverages existing fast classical infrastructure. | Bounded; prevents speculative or expensive quantum execution without prior classical justification. |
| **Advantage Potential** | Low on $N_{\text{sub}} \le 4$ where classical enumeration takes $<1$ ms. | High classical performance, zero quantum advantage claim. | High epistemic integrity: quantifies exact crossover boundaries if they exist. |

### Decision: Adopt Option C (Measurable-Evidence Hybrid Architecture) with Option B Foundation

QIT shall adopt **Option C: Measurable-Evidence Hybrid Architecture**, phased systematically:
1. **Classical Decomposition Foundation (Phase 1):** Strengthen classical neighborhood search (adaptive neighborhood selection, variable neighborhood size $k \in \{4, 6, 8\}$, CP-SAT subproblem solving) on the adversarial benchmark suite. This provides the definitive classical performance boundary.
2. **Constrained Subspace Quantum Modeling (Phase 2 - Research Only):** Implement an analytical / statevector-only benchmark comparing constraint-preserving XY-mixers (as prototyped in M1/M2) against the unconstrained X-mixer on 4-task subproblems.
3. **Strict Gate Barrier:** No physical QPU execution or expanded shot campaigns shall be authorized for subproblem solving unless Phase 2 demonstrates:
   - Feasible sample rate $P_{\text{feas}} \ge 50\%$.
   - Improving proposal rate strictly exceeding uniform classical random sampling within identical shot/time budgets.

---

## 4. Practical Development Sequence & Acceptance/Stopping Criteria

```mermaid
flowchart TD
    Step1["Step 1: Classical LNS & Adaptive Selection Engine"] --> Step2["Step 2: Constraint-Preserving Quantum Formulation"]
    Step2 --> GateA{"Gate A: In-Sample Statevector Feasibility >= 50%?"}
    GateA -- No --> StopQuantum["STOP: Park Quantum Subproblem Research; Retain Classical Solver"]
    GateA -- Yes --> Step3["Step 3: Controlled Shot Simulation vs Random Control"]
    Step3 --> GateB{"Gate B: Quantum Enrichment > Random Control?"}
    GateB -- No --> Reevaluate["STOP: Negative Result Closure; Document Bound"]
    GateB -- Yes --> Step4["Step 4: Scoped Physical Hardware Readiness (M3)"]
```

### Acceptance and Stopping Criteria:
1. **Classical Baseline Gate:** Classical subproblem enumeration ($k=4$, 256 states) must remain the mandatory control baseline, executing in $<1\text{ ms}$.
2. **Subspace Leakage Stopping Rule:** If an encoding exhibits $>90\%$ invalid states in simulation, it is disqualified from further shot evaluation.
3. **No-Advantage Declaration:** If quantum subproblem optimization cannot outperform 256-state classical enumeration in either runtime or solution quality, the negative result must be formally recorded in canonical project state, and quantum subproblem execution must remain disabled by default.

---

## 5. Canonical Status and Verdict

The scientific evidence from TASK_OPT_14A through TASK_OPT_15B is **ACCEPTED AS METHODOLOGICALLY RIGOROUS AND REPRODUCIBLE**.
- DEC-0029 is formally established.
- 48 adversarial candidates remain preserved as `CANDIDATE` (unsealed).
- Quantum advantage claim: **NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**.

---

## 6. Post-Decision Execution & Research Branch Closure (DEC-0030)

- **Execution Outcome (TASK_OPT_16C):** Evaluated 16 representative 4-task neighborhoods across 3 seeds (98,304 quantum shots, 49,152 control shots) comparing Formulation A (16-qubit XY ring mixer) and Formulation B (8-qubit compact binary) against Control C (uniform random one-hot) and Control D (existing 16-qubit X-mixer QAOA).
- **Gate Evaluation:**
  - Gate A (Feasible sampling $\ge 50\%$): **FAILED** (Formulation A: 32.75%, Formulation B: 32.23%).
  - Gate B (Statistical enrichment over Control C): **FAILED** (Risk difference: -0.085% for Form A, -0.075% for Form B; strictly non-positive).
- **Formal Status:** The quantum subproblem research branch under DEC-0029 is **CLOSED AND PARKED** pursuant to [`DEC-0030`](DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md). No physical QPU execution or campaign expansion is authorized. Operational optimization is transitioned to classical CP-SAT and Large-Neighborhood Search.
