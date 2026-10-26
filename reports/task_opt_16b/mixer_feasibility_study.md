# TASK_OPT_16B — Constraint-Preserving Mixer Feasibility Study

- **Study Date:** 2026-10-26
- **Status:** `READ-ONLY_MATHEMATICAL_RESEARCH`
- **Scope:** Analytical and discrete mathematical evaluation of constraint-preserving quantum mixers (XY ring mixers, complete $K_4$ mixers, multi-task exchange mixers, and compact binary representations) for 4-task combinatorial subproblems.
- **Reference Evidence:** TASK_OPT_15B ([reports/task_opt_15b/quantum_subproblem_report.json](../../reports/task_opt_15b/quantum_subproblem_report.json)), DEC-0029 ([sources/decisions/DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md](../../sources/decisions/DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md)), TASK_OPT_16A ([reports/task_opt_16a/adaptive_lns_benchmark.json](../../reports/task_opt_16a/adaptive_lns_benchmark.json)).

---

## 1. Phase 1 — Encoding Analysis & Feasibility Deficit Breakdown

### 1.1 The 16-Qubit One-Hot Representation
In the canonical constrained resource allocation problem decomposed to $k=4$ tasks ($T = \{t_1, t_2, t_3, t_4\}$) with 4 assignment options per task ($\mathcal{O} = \{R_1, R_2, R_3, \text{DROP}\}$):
- Each (task, option) pair is represented by a binary decision variable $x_{t, o} \in \{0, 1\}$.
- In `qit_solver/quantum_encoding.py`, each variable $x_{t, o}$ is mapped bijectively to a logical qubit index $q \in \{0, \dots, 15\}$:
  - Task $t_1$: qubits $\{0, 1, 2, 3\}$
  - Task $t_2$: qubits $\{4, 5, 6, 7\}$
  - Task $t_3$: qubits $\{8, 9, 10, 11\}$
  - Task $t_4$: qubits $\{12, 13, 14, 15\}$
- Full computational basis: $\mathcal{H} = (\mathbb{C}^2)^{\otimes 16}$, with dimension:
  $$\dim \mathcal{H} = 2^{16} = 65,536$$

### 1.2 Dimension of the Structurally Valid Subspace
A configuration is structurally valid if and only if each task is assigned to exactly one option:
$$\sum_{o \in \mathcal{O}} x_{t, o} = 1 \quad \forall t \in T$$
For each task $t$, the structurally valid subspace $\mathcal{H}_t^{(1)}$ is the Hamming-weight-1 subspace of $\mathbb{C}^4$, spanned by $\{|1000\rangle, |0100\rangle, |0010\rangle, |0001\rangle\}$, with $\dim \mathcal{H}_t^{(1)} = \binom{4}{1} = 4$.
The global structurally valid subspace is the tensor product:
$$\mathcal{H}_{\text{one-hot}} = \bigotimes_{t=1}^4 \mathcal{H}_t^{(1)}$$
$$\dim \mathcal{H}_{\text{one-hot}} = 4^4 = 256$$
The ratio of one-hot states to the total Hilbert space is:
$$\frac{\dim \mathcal{H}_{\text{one-hot}}}{\dim \mathcal{H}} = \frac{256}{65,536} = \frac{1}{256} = 0.00390625 \quad (0.3906\%)$$
**99.6094% of the computational Hilbert space represents unphysical states** where tasks are simultaneously assigned to multiple resources or to no resource at all.

### 1.3 One-Hot Validity vs. Resource-Capacity Feasibility
One-hot validity is a necessary but entirely insufficient condition for full problem feasibility:
- **Structural Validity:** Requires $\sum_o x_{t,o} = 1$ for each task (256 states).
- **Capacity Feasibility:** Requires that for each real resource $r \in \{R_1, R_2, R_3\}$, the number of assigned tasks does not exceed the residual capacity $C_{\text{res}}(r) = C(r) - u_{\text{frozen}}(r)$:
  $$\sum_{t=1}^4 x_{t, r} \le C_{\text{res}}(r)$$
- **Analytical State Breakdown (from `analytical_checks.json`):**
  - In `step25_deceptive_chasing` ($C_{\text{res}} = \{R_1: 1, R_2: 1, R_3: 3, \text{DROP}: 4\}$): Exactly **127 of 256** one-hot states are capacity-feasible (**49.61%** of one-hot states).
  - Relative to the 16-qubit Hilbert space, the fully feasible fraction is:
    $$\frac{127}{65,536} = 0.00193787 \quad (0.1938\%)$$
  - **Direct Empirical Validation:** In TASK_OPT_15B ([quantum_subproblem_report.json](../../reports/task_opt_15b/quantum_subproblem_report.json)), depth-1 raw QAOA executed 101,376 shots and produced exactly 194 feasible samples—a sample feasibility rate of **0.1914%**. The empirical rate matches the theoretical uniform probability over the unconstrained 65,536-dimensional space ($0.1938\%$) to within finite-sampling variance ($p > 0.85$).

### 1.4 Failure Mode of the Existing X-Mixer and Initial State
In `qit_solver/quantum_execution.py`, the existing implementation employs:
1. **Initial State:** Uniform superposition across all $2^{16}$ basis states:
   $$|+\rangle^{\otimes 16} = \frac{1}{\sqrt{65,536}} \sum_{x \in \{0, 1\}^{16}} |x\rangle$$
2. **Mixer Hamiltonian:** Transverse X-mixer:
   $$H_M = \sum_{j=0}^{15} X_j$$
   The unitary evolution $e^{-i \beta H_M} = \prod_j (\cos \beta I - i \sin \beta X_j)$ applies independent single-qubit bit-flip rotations.
3. **Penalty Formulation:** Constraints are enforced purely through diagonal energy penalties in $H_C$:
   $$H_{\text{struct}} = P_{\text{struct}} \sum_{t=1}^4 \left(\sum_{o} N_{t, o} - I\right)^2, \quad H_{\text{cap}} = P_{\text{cap}} \sum_{r} \text{Penalty}(r)$$
   Because the transverse mixer does not commute with $\sum_o N_{t, o}$, probability amplitude continuously leaks into unphysical Hamming sectors ($W \ne 1$). At depth $p=1$, a single phase rotation cannot suppress 65,280 invalid states while resolving fine objective differentials.

---

## 2. Phase 2 — XY Mixer Formulation & Subspace Properties

### 2.1 Mathematical Definition of the Per-Task XY Mixer
To eliminate structural invalidity by construction, the mixer must commute with the Hamming weight operator of each individual task:
$$W_t = \sum_{o \in \mathcal{O}} N_{t, o} = \sum_{o \in \mathcal{O}} \frac{I - Z_{t, o}}{2}$$
We define the per-task XY mixer:
$$H_M^{(t)} = \frac{1}{2} \sum_{(j, k) \in E_t} (X_{t, j} X_{t, k} + Y_{t, j} Y_{t, k})$$
$$H_M = \sum_{t=1}^4 H_M^{(t)}$$
where $E_t$ is a connected graph over the 4 option qubits of task $t$.
Using ladder operators $\sigma^+ = |1\rangle\langle 0|$ and $\sigma^- = |0\rangle\langle 1|$:
$$\frac{1}{2} (X_j X_k + Y_j Y_k) = \sigma_j^+ \sigma_k^- + \sigma_j^- \sigma_k^+ = |01\rangle\langle 10| + |10\rangle\langle 01|$$
The operator exchanges an excitation between qubit $j$ and qubit $k$. It acts non-trivially only when exactly one of the two qubits is excited, leaving states with Hamming weight 0, 2, 3, or 4 unchanged.
**Conservation Theorem:**
$$[H_M, W_t] = 0 \quad \forall t \in \{1, 2, 3, 4\}$$
Consequently, for any state $|\psi\rangle \in \mathcal{H}_{\text{one-hot}}$, $e^{-i \beta H_M} |\psi\rangle \in \mathcal{H}_{\text{one-hot}}$ for all $\beta \in \mathbb{R}$.

### 2.2 Initial State Preparation
Because the XY mixer cannot create or destroy excitations, the initial state must reside entirely within $\mathcal{H}_{\text{one-hot}}$:
- **Uniform One-Hot Superposition (W-State Product):**
  $$|\psi_0\rangle = |W_4\rangle_1 \otimes |W_4\rangle_2 \otimes |W_4\rangle_3 \otimes |W_4\rangle_4$$
  $$|W_4\rangle = \frac{1}{2} (|1000\rangle + |0100\rangle + |0010\rangle + |0001\rangle)$$
  Requires deterministic 4-qubit W-state preparation circuits ($O(3)$ controlled rotations per task; 12 two-qubit gates total).
- **Incumbent Assignment Initialization:**
  $$|\psi_0\rangle = |x_{\text{incumbent}}\rangle$$
  Requires $O(4)$ single-qubit $X$ gates with zero entanglement overhead.

### 2.3 Connectivity of the 256 One-Hot Subspace
Let $G_{\text{one-hot}} = (V, E)$ be the transition graph on the 256 one-hot basis states:
- **Ring Topology ($E_{\text{ring}} = \{(0,1), (1,2), (2,3), (3,0)\}$):**
  - Graph is the Cartesian graph product $C_4 \square C_4 \square C_4 \square C_4$.
  - Regular with degree $d = 4 \times 2 = 8$.
  - Total edges: $|E| = \frac{256 \times 8}{2} = 1024$.
  - **Connected:** Yes (1 connected component). Diameter $D = 4 \times 2 = 8$.
- **Complete Topology ($E_{K_4} = \{(j, k) : 0 \le j < k \le 3\}$):**
  - Graph is the Cartesian product $K_4 \square K_4 \square K_4 \square K_4$.
  - Regular with degree $d = 4 \times 3 = 12$.
  - Total edges: $|E| = \frac{256 \times 12}{2} = 1536$.
  - **Connected:** Yes (1 connected component). Diameter $D = 4$.

### 2.4 Why Preserving One-Hot Constraints Does NOT Preserve Capacity
**Fundamental Limitation:**
The per-task XY mixer rotates options *independently* within each task. It contains no cross-task terms.
If tasks $t_1$ and $t_2$ both rotate to resource $R_1$, the number of tasks on $R_1$ becomes 2. If $C_{\text{res}}(R_1) = 1$, the state is capacity-infeasible.
**Theorem (Non-Conservation of Capacity):**
Let $N_r = \sum_{t=1}^4 N_{t, r}$ be the total occupation operator of resource $r$.
$$[H_M^{(t)}, N_r] \ne 0$$
Hence, $[H_M, N_r] \ne 0$. The per-task XY mixer transitions freely between capacity-feasible and capacity-infeasible one-hot states. Capacity constraints MUST still be enforced via soft penalties in $H_C$.

---

## 3. Phase 3 — Capacity-Preserving Alternatives & Counterexamples

### 3.1 The Connectivity Breakdown Counterexample
When resource capacities are tight, what happens to the subgraph of capacity-feasible states induced by the XY mixer?

**Discrete Proof (from `analytical_checks.json`):**
Consider a permutation trap where $C_{\text{res}} = \{R_1: 1, R_2: 1, R_3: 1, \text{DROP}: 1\}$:
- Total one-hot states: 256.
- Feasible states: exactly $4! = 24$ permutations.
- In every feasible state, exactly one task is on each option.
- Any transition under $H_M$ changes the assignment of *exactly one task* $t_i: o_a \to o_b$.
- In the resulting state, option $o_b$ has 2 tasks assigned, and option $o_a$ has 0 tasks assigned.
- Since $C_{\text{res}}(o_b) = 1$, the destination state has $u(o_b) = 2 > 1$, which is **strictly infeasible**.
- **Result:** Under ANY single-task excitation-preserving mixer (Ring, Line, or Complete $K_4$), the induced feasible subgraph has **ZERO edges and 24 isolated connected components**.

```mermaid
graph TD
    subgraph "Feasible Subgraph Under Per-Task XY Mixer (Tight Capacities)"
        S1["State 1 (Permutation A)"]
        S2["State 2 (Permutation B)"]
        S3["State 3 (Permutation C)"]
        S24["State 24 (Permutation X)"]
    end
    S1 -. "Edge blocked: violates C=1" .- S2
    S2 -. "Edge blocked: violates C=1" .- S3
```

**Consequence:**
If capacity constraints are enforced as hard projectors (blocking invalid transitions), the quantum walk is **completely trapped** in its initial state and cannot explore alternative feasible permutations.
To move between feasible permutations, the state MUST either:
1. Tunnel through capacity-infeasible intermediate states (requiring soft penalties in $H_C$ and risking severe leakage), or
2. Execute simultaneous multi-task exchanges.

### 3.2 Evaluation of Three Quantum Architectural Alternatives

| Evaluation Dimension | Option A: Per-Task XY Mixer + Soft Penalties | Option B: Multi-Task Feasible Exchange Mixer | Option C: Compact Binary (8-Qubit) Encoding |
| :--- | :--- | :--- | :--- |
| **Qubit Count** | 16 logical qubits | 16 logical qubits | **8 logical qubits** ($4 \times 2$ bits) |
| **One-Hot Feasibility** | **100% (By construction)** | **100% (By construction)** | **100% (By construction)** |
| **Capacity Feasibility** | Partial (Enforced by $H_C$ penalties) | **100% (By construction)** | Partial (Enforced by $H_C$ penalties) |
| **Feasible Subgraph Connectivity** | Connected via penalized paths | Requires 2-task and 3-task swap operators | Connected via standard bit-flips |
| **Mixer Interaction Weight** | 2-qubit ($XX+YY$) | **4-qubit and 6-qubit** terms | **1-qubit** ($X$ rotations) |
| **Gate Depth per Layer** | Low: $\approx 12$ CX gates | High: $\approx 80-150$ CX gates | Low: 0 CX in mixer, dense in $H_C$ |
| **Implementation Complexity** | Moderate | Extreme (Instance-dependent graph synthesis) | Moderate (Higher-order binary expansion) |

---

## 4. Phase 4 — Analytical Circuit Complexity Derivation

### 4.1 Native Gate Decomposition for Option A (XY Ring Mixer)
For each task $t$ with ring edges $E_{\text{ring}} = \{(0,1), (1,2), (2,3), (3,0)\}$:
Each edge requires evolving under $e^{-i \beta \frac{1}{2}(X_j X_k + Y_j Y_k)}$.
In native gate sets (e.g. CNOT + single-qubit rotations):
- $\frac{1}{2}(X_j X_k + Y_j Y_k)$ decomposes into:
  $$\text{CX}(j, k) \to \text{RY}(k, \beta) \to \text{CX}(k, j) \to \text{RY}(k, -\beta) \to \text{CX}(j, k)$$
  or via 2 CX gates using standard Givens rotation gates:
  $$\text{Givens}(\theta) = \begin{pmatrix} 1 & 0 & 0 & 0 \\ 0 & \cos\theta & -\sin\theta & 0 \\ 0 & \sin\theta & \cos\theta & 0 \\ 0 & 0 & 0 & 1 \end{pmatrix}$$
- Number of edges per task: 4 (ring).
- Total mixer 2-qubit gates per QAOA layer:
  $$4\text{ tasks} \times 4\text{ edges} \times 2\text{ CX/edge} = \mathbf{32\text{ CX gates}}$$
- Total mixer circuit depth: $\approx 8$ CX layers with edge coloring.

### 4.2 Native Gate Decomposition for Option B (Multi-Task Exchange)
A 2-task swap operator exchanging $(t_1, o_1) \leftrightarrow (t_1, o_2)$ and $(t_2, o_2) \leftrightarrow (t_2, o_1)$ has the form:
$$H_{\text{swap}} = \frac{1}{2} (X_1 X_2 + Y_1 Y_2)(X_3 X_4 + Y_3 Y_4)$$
Expanding yields 4 Pauli strings of weight 4:
$$X_1 X_2 X_3 X_4 + X_1 X_2 Y_3 Y_4 + Y_1 Y_2 X_3 X_4 + Y_1 Y_2 Y_3 Y_4$$
- Each weight-4 Pauli string requires $2 \times (4 - 1) = 6$ CNOT gates.
- A single 2-task swap term requires $4 \times 6 = \mathbf{24\text{ CX gates}}$.
- For $\binom{4}{2} = 6$ task pairs and multiple option exchanges, the mixer alone requires **$>150$ CX gates per QAOA layer**.
- On NISQ hardware with 2-qubit error rate $\epsilon \approx 10^{-2}$, circuit fidelity drops to $e^{-150 \times 0.01} \approx 0.22$, rendering the mixer unviable on near-term hardware.

---

## 5. Phase 5 — Scientific Synthesis & Milestone Decision Criteria

### 5.1 Epistemic Status Matrix
To preserve absolute scientific rigor per AGENTS.md, we categorize the analytical findings:

| Assertion | Epistemic Classification | Justification |
| :--- | :--- | :--- |
| **XY mixer guarantees 100% one-hot validity** | **PROVEN MATHEMATICALLY** | $[H_M, W_t] = 0$ preserves Hamming weight 1 by conservation of excitation. |
| **XY mixer eliminates the 99.6% non-one-hot leakage** | **PROVEN MATHEMATICALLY** | Restricts Hilbert space exploration from 65,536 basis states to 256 one-hot states. |
| **XY mixer guarantees full capacity feasibility** | **DISPROVEN / FALSE** | Counterexample demonstrates that independent per-task rotations do not conserve $N_r = \sum_t x_{t,r}$. |
| **Feasible subgraph is disconnected under tight capacities** | **PROVEN MATHEMATICALLY** | When $\sum_r C(r) = 4$, all single-task moves are blocked ($E_{\text{feas}} = 0$, 24 isolated components). |
| **Option A will satisfy DEC-0029 criteria ($\ge 50\%$ feasible sampling)** | **UNPROVEN HYPOTHESIS** | While one-hot baseline feasibility is 49.6% on Step 25, true QAOA sampling concentration depends on depth $p$ and parameter optimization. |
| **Option A demonstrates quantum advantage over classical LNS** | **REFUTED FOR $k=4$** | Classical enumeration solves $k=4$ subproblems in **0.65 ms** (TASK_OPT_15B) and CP-SAT solves $k=6$ in **1.56 ms** (TASK_OPT_16A). |

### 5.2 Recommendation Regarding Quantum Experiments
1. **Physical QPU Execution:** **STRICTLY BLOCKED / NOT JUSTIFIED**.
   No QPU execution should be authorized because classical exact solvers solve subproblems in 1 ms, and the multi-task exchange mixer is too deep for physical fidelity.
2. **Bounded Classical Statevector Simulation Study:** **CONDITIONALLY JUSTIFIED AS DESK RESEARCH ONLY**.
   A bounded, non-consuming numerical statevector simulation comparing:
   - Baseline unconstrained X-mixer (16 qubits)
   - Option A: Per-task XY ring mixer (16 qubits)
   - Option C: Compact binary encoding (8 qubits)
   is mathematically justified to determine whether Option A can meet the DEC-0029 milestone gate ($P_{\text{feas}} \ge 50\%$) on representative adversarial neighborhoods.

---

## 6. Summary of Deliverables

- **Machine-Readable Checks:** [`reports/task_opt_16b/analytical_checks.json`](analytical_checks.json) (exact state counts, graph dimensions, connectivity matrices, and degree distributions across 4 representative capacity regimes).
- **Comprehensive Research Synthesis:** [`reports/task_opt_16b/mixer_feasibility_study.md`](mixer_feasibility_study.md) (this document).
