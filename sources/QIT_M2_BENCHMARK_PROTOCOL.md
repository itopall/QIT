# QIT — M2 Benchmark Protocol Specification

Status: PROTOCOL_ARCHITECTURE_FROZEN (Stage 1 Complete)
Milestone: M2 — Multi-Instance Generalization and Scaling Characterization
Date: 2026-10-06
Governing Decisions: `decisions/DEC-0014-m2-protocol-architecture-freeze.md`, `decisions/DEC-0015-m2-milestone-opening.md`

---

## 1. M2 Milestone Purpose & Scientific Framing

### 1.1 Canonical Milestone Definition
`M2 — Multi-Instance Generalization and Scaling Characterization`

### 1.2 Scientific Structure
The milestone is structured into three non-negotiable pillars:
- **A — PRIMARY: Multi-instance generalization**: Systematically evaluate whether the feasible-subspace QAOA formulation consistently finds feasible and optimal solutions across heterogeneous problem instances and varying constraint pressures.
- **B — LIMITED: Scaling/resource characterization**: Measure concrete compilation and hardware resource scaling (logical qubits, routed CZ count, routed depth, active physical qubits) up to $N=8$ ($32$ logical qubits), and assess solution quality degradation across scales $N \in \{3, 4, 5\}$.
- **C — MANDATORY: Strong classical controls**: Benchmarked against exact classical enumeration / ILP references and an honest, non-strawman classical heuristic baseline.

### 1.3 Boundary Declarations
- **Quantum Advantage is NOT assumed and is NOT an M2 success criterion.**
- M2 is **NOT** a speedup experiment. Classical baselines are expected to outperform NISQ quantum heuristics on these problem sizes.
- Automatic problem decomposition remains **PARKED** for Milestone 3 (M3).

---

## 2. Canonical Problem Family: Constrained Resource Allocation

### 2.1 Problem Structure
The canonical primary family for M2 is **Constrained Resource Allocation**:
- **Tasks**: $N$ tasks indexed $t \in \{0, 1, \dots, N-1\}$.
- **Real Resources**: Exactly 3 real resources, $\mathcal{R} = \{R_1, R_2, R_3\}$.
- **Alternatives**: 1 DROP option per task. Options per task: $\mathcal{O} = \{R_1, R_2, R_3, \text{DROP}\}$ ($|\mathcal{O}| = 4$).
- **Hard Capacities**: Integer capacity vector $\mathbf{C} = (C(R_1), C(R_2), C(R_3))$ where:
  $$C(r) \ge 1 \quad \forall r \in \mathcal{R}$$
  (Every real resource has capacity at least 1). $C(\text{DROP}) = \infty$.
- **Heterogeneous Assignment Costs**: $c(t, r) \in [1, 10] \subset \mathbb{Z}^+$ for each task $t$ and real resource $r$.
- **Heterogeneous DROP Penalties**: $d_t = c(t, \text{DROP}) \in \mathbb{Z}^+$ for each task $t$, defined via:
  $$d_t = \max_{r \in \mathcal{R}} c(t, r) + \Delta_t, \quad \Delta_t \in [3, 8] \subset \mathbb{Z}^+$$
  ensuring DROP anti-trivialization ($d_t > \max_r c(t, r)$) while preventing penalty explosion.

### 2.2 Mathematical Model
Binary decision variables $x_{t, o} \in \{0, 1\}$ indicate assignment of task $t$ to option $o \in \mathcal{O}$.
$$\min_{\mathbf{x}} \quad f(\mathbf{x}) = \sum_{t=0}^{N-1} \sum_{o \in \mathcal{O}} c(t, o) \, x_{t, o}$$
subject to:
$$\sum_{o \in \mathcal{O}} x_{t, o} = 1 \quad \forall t \in \{0, \dots, N-1\} \quad \text{(Structural Validity: Exactly One Option per Task)}$$
$$\sum_{t=0}^{N-1} x_{t, r} \le C(r) \quad \forall r \in \mathcal{R} \quad \text{(Hard Capacity Constraints)}$$
$$x_{t, o} \in \{0, 1\} \quad \forall t, o$$

### 2.3 Independent Classical Feasibility Validation
Candidates are decoded into assignment tuples $a = (a_0, \dots, a_{N-1}) \in \mathcal{O}^N$ and validated independently:
1. Verify $|a| = N$ and $a_t \in \mathcal{O}$.
2. Resource usage: $U(r) = \sum_{t=0}^{N-1} \mathbb{I}[a_t = r]$ for each $r \in \mathcal{R}$.
3. Violations: $V(r) = \max(0, U(r) - C(r))$. Total violations: $V = \sum_{r \in \mathcal{R}} V(r)$.
4. An assignment is structurally valid iff exactly one option is selected per task.
5. An assignment is capacity feasible iff it is structurally valid and $V = 0$.
6. Feasible set $\mathcal{F} \subset \mathcal{O}^N$, with $|\mathcal{F}| \le 4^N$.

---

## 3. Canonical Encoding Baseline & Mixer Architecture

### 3.1 Encoding Baseline
The canonical baseline for M2 is:
$$\text{ONE\_HOT + FEASIBLE\_SUBSPACE\_XY\_RING\_MIXER}$$

### 3.2 Encoding Gate Empirical Evidence
The baseline was established via two local empirical probes on an $N=3$ (64-assignment) fixture:
1. **Initial Compact Binary vs. One-Hot Probe (`ENCODING_GATE_INCONCLUSIVE`)**:
   - Compact Binary (6 logical qubits, $\lceil \log_2 4 \rceil = 2$ bits/task) eliminated structural invalidity by construction, but introduced high-weight Pauli operators (3-body and 4-body projectors), transpiling to **174 routed CZ** gates and **routed depth 529** on IBM Heron (`ibm_fez`).
   - One-Hot (12 logical qubits) with standard transverse $X$ mixer suffered catastrophic structural leakage ($P_{\text{invalid}} = 0.9864$, $P_{\text{optimum}} \approx 4.2 \times 10^{-6}$), rendering naive One-Hot unviable without subspace preservation.
   - Initial comparison was strictly inconclusive.
2. **Follow-Up Subspace Mixer Probe (`ONE_HOT_SUBSPACE_MIXER_RECOMMENDED`)**:
   - Introduced deterministic $|W_4\rangle^{\otimes N}$ ladder state preparation and block-wise XY ring mixers:
     $$H_M^{(t)} = \frac{1}{2} \sum_{o=0}^3 \left( X_{4t+o} X_{4t+(o+1)\bmod 4} + Y_{4t+o} Y_{4t+(o+1)\bmod 4} \right)$$
   - Mathematically and numerically proved $[H_M^{(t)}, \sum_{o=0}^3 N_{4t+o}] = 0$.
   - Structural leakage dropped to exactly zero ($P_{\text{invalid}} = 0.0000$).
   - On the Heron layout, the One-Hot subspace circuit transpiled to **159 routed CZ** (fewer than Compact Binary's 174) and **routed depth 270** (less than half of Compact Binary's 529), because One-Hot interactions contain strictly 2-local $ZZ$ terms.
   - At the frozen exploratory test point ($\gamma=0.5, \beta=0.5$), $P(\text{optimum})$ reached $2.22\%$ (vs $0.064\%$ for Compact Binary).
3. **Evidence Distinction & Scientific Claim Boundaries**:
   - One-Hot is **NOT claimed to be universally superior**.
   - It is designated strictly as the **M2 baseline under tested empirical evidence**.
   - The observed $P(\text{optimum})$ improvement is an exploratory compilation/confinement property, **NOT evidence of quantum advantage**.

---

## 4. Instance Pressure Definition

### 4.1 Exact Feasible-State Fraction
Instance pressure is defined by the exact combinatorial feasible-state fraction $\phi_F$:
$$\phi_F = \frac{|\mathcal{F}|}{4^N}$$
where $|\mathcal{F}|$ is the exact count of capacity-feasible assignments out of the total $4^N$ structurally valid states.

### 4.2 Pressure Bands
Pressure labels derive strictly from exact feasible-state fraction $\phi_F$, not approximate capacity ratios:
- **HIGH Pressure**: $\phi_F \le 0.30$
- **MEDIUM Pressure**: $0.30 < \phi_F \le 0.60$
- **LOW Pressure**: $\phi_F > 0.60$

---

## 5. Instance Acceptance Architecture (G1–G5) & Reseeding

### 5.1 Sequential Acceptance Gates G1–G5
Every candidate instance generated for a matrix slot must satisfy:
- **G1 — Feasible Fraction Band**: Exact combinatorial fraction $\phi_F(N, \mathbf{C})$ must strictly lie within the slot's target pressure band (HIGH $\le 0.30$, $0.30 < \text{MEDIUM} \le 0.60$, LOW $> 0.60$).
- **G2 — Resource Asymmetry**: Resources must not be permutation-symmetric:
  $$\sum_{t=0}^{N-1} |c(t, r) - c(t, r')| > 0 \quad \forall r \ne r' \in \mathcal{R}$$
- **G3 — DROP Anti-Trivialization**:
  - $d_t > \max_{r \in \mathcal{R}} c(t, r) + \Delta_t$ with $\Delta_t \in [3, 8]$.
  - The all-DROP assignment must not be optimal: $f^*(\mathcal{F}) < \sum_{t=0}^{N-1} d_t$.
- **G4 — Capacity Contention (HIGH / MEDIUM)**:
  For HIGH and MEDIUM pressure slots, the unconstrained cost optimum (assigning every task to its cheapest option $\arg\min_{o} c(t, o)$) must be capacity-infeasible ($V > 0$).
- **G5 — Unique Feasible Optimum**:
  Ground-state degeneracy in the feasible subspace must satisfy $g^* = 1$, ensuring unambiguous evaluation of $P(\text{optimum})$.

### 5.2 Deterministic Reseeding Rule
If a candidate instance drawn from seed $S^{(k)}$ fails any gate G2–G5, the generator deterministically reseeds:
$$S^{(k+1)} = (S^{(k)} + 10000) \pmod{2^{31} - 1}$$
and re-evaluates until all gates pass.

### 5.3 Canonical Terminology Distinction
- **Matrix Slot**: Abstract matrix entry defined prior to generation ($\text{Slot ID}, N, \mathbf{C}, \text{target band}, \text{replica}, S^{(0)}$).
- **`initial_candidate_seed`**: Starting pseudo-random seed $S^{(0)}$ assigned to a matrix slot.
- **Candidate Instance**: Ephemeral problem realization generated from $S^{(k)}$ prior to validation.
- **`accepted_seed`**: Exact seed $S^*$ that passes G1–G5.
- **`accepted_instance_id`**: Canonical identifier `ra_n{N}_{band}_s{accepted_seed}` assigned upon gate passage.
- **`instance_digest`**: SHA-256 hash of the canonical JSON representation of the accepted instance payload.
- **Generation / Rejection Log**: Append-only log recording all attempts, gate failures, and transitions.

**STATUS**: At Stage 1, NO accepted instance IDs, accepted seeds, or instance digests exist. Stage 2 has NOT executed.

---

## 6. Pre-Generation Matrix Slot Specifications

| Slot ID | $N$ | Logical Qubits | Capacities $\mathbf{C}$ | Feasible Fraction $\phi_F$ (Exact) | Target Pressure Band | Replica | Initial Candidate Seed $S^{(0)}$ | Deterministic Reseeding Rule | Set Allocation | Required Evidence Classes |
|---|---|---|---|---|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | 3 | 12 | (1, 1, 1) | 34/64 = 0.531250 | MEDIUM | 1 | 20261011 | $+10000 \pmod{2^{31}-1}$ | DEV | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-DEV-N3-MED-02` | 3 | 12 | (1, 1, 1) | 34/64 = 0.531250 | MEDIUM | 2 | 20261012 | $+10000 \pmod{2^{31}-1}$ | DEV | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-DEV-N4-HIGH-01`| 4 | 16 | (1, 1, 1) | 73/256 = 0.285156 | HIGH | 1 | 20261013 | $+10000 \pmod{2^{31}-1}$ | DEV | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-DEV-N4-MED-01` | 4 | 16 | (2, 1, 1) | 115/256 = 0.449219 | MEDIUM | 1 | 20261014 | $+10000 \pmod{2^{31}-1}$ | DEV | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N3-MED-01`| 3 | 12 | (1, 1, 1) | 34/64 = 0.531250 | MEDIUM | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED`, `NOISE`, `REAL_QPU` [ANCHOR] |
| `SLOT-EVAL-N3-MED-02`| 3 | 12 | (1, 1, 1) | 34/64 = 0.531250 | MEDIUM | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N3-LOW-01` | 3 | 12 | (2, 1, 1) | 43/64 = 0.671875 | LOW | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N3-LOW-02` | 3 | 12 | (2, 1, 1) | 43/64 = 0.671875 | LOW | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N4-HIGH-01`| 4 | 16 | (1, 1, 1) | 73/256 = 0.285156 | HIGH | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N4-HIGH-02`| 4 | 16 | (1, 1, 1) | 73/256 = 0.285156 | HIGH | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N4-MED-01` | 4 | 16 | (2, 1, 1) | 115/256 = 0.449219 | MEDIUM | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED`, `NOISE`, `REAL_QPU` [SCALING] |
| `SLOT-EVAL-N4-MED-02` | 4 | 16 | (2, 1, 1) | 115/256 = 0.449219 | MEDIUM | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N4-LOW-01` | 4 | 16 | (2, 2, 2) | 217/256 = 0.847656 | LOW | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N4-LOW-02` | 4 | 16 | (2, 2, 2) | 217/256 = 0.847656 | LOW | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N5-HIGH-01`| 5 | 20 | (1, 1, 1) | 136/1024 = 0.1328125| HIGH | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N5-HIGH-02`| 5 | 20 | (1, 1, 1) | 136/1024 = 0.1328125| HIGH | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N5-MED-01` | 5 | 20 | (2, 2, 1) | 456/1024 = 0.4453125| MEDIUM | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N5-MED-02` | 5 | 20 | (2, 2, 1) | 456/1024 = 0.4453125| MEDIUM | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N5-LOW-01` | 5 | 20 | (3, 2, 2) | 796/1024 = 0.7773438| LOW | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N5-LOW-02` | 5 | 20 | (3, 2, 2) | 796/1024 = 0.7773438| LOW | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `SV`, `SHOTS`, `TRANSPILED` |
| `SLOT-EVAL-N6-HIGH-01`| 6 | 24 | (2, 1, 1) | 544/4096 = 0.1328125| HIGH | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `TRANSPILED` |
| `SLOT-EVAL-N6-HIGH-02`| 6 | 24 | (2, 1, 1) | 544/4096 = 0.1328125| HIGH | 2 | 20261022 | $+10000 \pmod{2^{31}-1}$ | EVAL | `EXACT`, `HEURISTIC`, `TRANSPILED` |
| `SLOT-EVAL-N6-MED-01` | 6 | 24 | (2, 2, 2) | 2074/4096 = 0.506348| MEDIUM | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | SCALING | `EXACT`, `HEURISTIC`, `TRANSPILED` |
| `SLOT-EVAL-N7-MED-01` | 7 | 28 | (3, 2, 2) | 7666/16384 = 0.467896| MEDIUM | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | SCALING | `EXACT` (ILP), `HEURISTIC`, `TRANSPILED` |
| `SLOT-EVAL-N8-MED-01` | 8 | 32 | (3, 3, 2) | 30993/65536 = 0.472916| MEDIUM | 1 | 20261021 | $+10000 \pmod{2^{31}-1}$ | SCALING | `EXACT` (ILP), `HEURISTIC`, `TRANSPILED` |

---

## 7. Classical Heuristic Policy

### 7.1 Evaluator Budget Contract
The classical heuristic evaluation budget is permanently frozen as:
$$K_{\text{budget}}(N) = \min \left( 16 \cdot N^2, \, \lfloor 0.25 \cdot 4^N \rfloor \right)$$

Values:
- $N = 3$: $\min(144, 16) = \mathbf{16}$ evaluations (25.0% of state space)
- $N = 4$: $\min(256, 64) = \mathbf{64}$ evaluations (25.0% of state space)
- $N = 5$: $\min(400, 256) = \mathbf{256}$ evaluations (25.0% of state space)
- $N = 6$: $\min(576, 1024) = \mathbf{576}$ evaluations (14.1% of state space)
- $N = 7$: $\min(784, 4096) = \mathbf{784}$ evaluations (4.8% of state space)
- $N = 8$: $\min(1024, 16384) = \mathbf{1024}$ evaluations (1.6% of state space)

### 7.2 Non-Normative Telemetry
- **Wall-clock runtime** is recorded via monotonic timers as secondary diagnostic telemetry only.
- **DEV $k^*$ profiling** (evaluating empirical convergence on DEV instances) is purely diagnostic adequacy telemetry and **MUST NOT alter $K_{\text{budget}}$**.

---

## 8. Quantum Operating Envelope (QOE)

### 8.1 Descriptive Definition
The Quantum Operating Envelope (QOE) is a **descriptive multidimensional empirical operating region** characterizing where the NISQ circuit execution produces meaningful optimization signal. **It does NOT create or assert a quantum advantage claim.**

### 8.2 State Vector & Dimensions
The QOE records at minimum:
1. Problem scale $N$
2. Exact feasible fraction $\phi_F$
3. Validity rate $P(\text{valid})$
4. Feasibility rate $P(\text{feasible})$
5. Optimization enrichment relative to frozen reference: $E_{\text{opt}} = P(\text{optimum}) / P_{\text{unif}}(\text{optimum})$
6. Routed CZ / two-qubit count
7. Two-qubit depth
8. Observed noise / hardware degradation where applicable
9. $P(\text{optimum})$
10. Expected feasible objective

### 8.3 Status of Operational Numerical Thresholds
Stage 5 freezes the measurement dimensions, including $P(\text{optimum})$ and expected feasible objective, as a descriptive QOE. There is no numerical advantage or speedup threshold. See `decisions/DEC-0017-m2-stage5-parameter-freeze.md`.

---

## 9. Transpiler Policy

### 9.1 Accepted Probe Baseline
The accepted probe transpiler baseline is:
$$\text{optimization\_level} = 1, \quad \text{seed\_transpiler} = 20261005$$

### 9.2 DEV Comparison & Freeze Rules
- M2 DEV execution may compare an alternative policy (e.g. `optimization_level = 3`, `seed_transpiler = 20261001`).
- Any final M2 transpiler policy must be selected using **DEV evidence only** and frozen before EVAL.
- Probe and future M2 transpilation measurements from different policies **must NOT be silently merged**.
- Stage 5 froze `optimization_level=3`, `seed_transpiler=20261001` from DEV evidence.

---

### 9.3 Stage 5 Frozen EVAL Execution Contract
Every Stage 6 EVAL instance uses one global `p=1`, `(gamma,beta)=(0.7,0.3)` pair with `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`, the frozen classical budget, deterministic seeds `[20261001,20261002,20261003,20261004,20261005]`, 1024 `IDEAL_SHOTS` per seed, and the frozen transpiler policy. Independently decode each sample and validate feasibility. EVAL results may not change any policy. Stage 6 remains pending; EVAL performance is unseen. `IDEAL_SHOTS` and `IDEAL_STATEVECTOR` remain separate evidence classes.

## 10. REAL_QPU Slot Selection & Hardware Governance

### 10.1 Pre-Selected Physical Slots
The two physical execution target slots are frozen a priori based strictly on metadata:
1. `SLOT-EVAL-N3-MED-01` (Anchor: $N=3$, MEDIUM, replica 1, initial candidate seed `20261021`)
2. `SLOT-EVAL-N4-MED-01` (Scaling: $N=4$, MEDIUM, replica 1, initial candidate seed `20261021`)

### 10.2 Outcome-Independence
- These slots are chosen before instance generation and before observing any solver or simulation performance.
- They resolve to accepted instance IDs only at Stage 3 (`INSTANCE_SET_FREEZE`).
- **No outcome-based substitution is permitted.**

### 10.3 Explicit Human Approval Requirement
REAL_QPU execution is blocked at Stage 7 readiness and **strictly requires an explicit human approval gate (Stage 8)** before any hardware dispatch occurs.

---

## 11. M2 Lifecycle Ordering

The authoritative M2 lifecycle consists of exactly nine sequential stages:

```
Stage 1 — Protocol Architecture Freeze
Stage 2 — Deterministic Instance Generation
Stage 3 — INSTANCE_SET_FREEZE
Stage 4 — DEV Execution & Profiling
Stage 5 — PARAMETER_FREEZE
Stage 6 — EVAL Unlock & Simulation
Stage 7 — REAL_QPU Readiness
Stage 8 — Explicit Human Approval
Stage 9 — REAL_QPU Execution
```

---

## 12. M1 Provenance Remediation

To eliminate the provenance and auditability deficiencies permanently documented in DEC-0012, all future `REAL_QPU` executions in M2 must capture and retain at execution time:
1. Provider job IDs
2. Full raw primitive results (complete `SamplerV2` `PrimitiveResult`, bitstrings, and provider metadata)
3. Exact circuit and parameter identity
4. Transpiled circuit / exact QASM and SHA-256 digest
5. Physical qubit mapping (initial and final layout)
6. Backend identity and full configuration/properties snapshot
7. Exact execution-time calibration timestamps from provider
8. Timestamps (submission, execution, completion)
9. Immutable artifact digests immediately sealed on disk

Post-hoc recovery is prohibited.
