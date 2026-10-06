# DEC-0014 — M2 Benchmark Protocol Architecture Freeze

Status: ACCEPTED
Decision date: 2026-10-06
Authority: Main Orchestration Protocol Architecture Review
Scope: Milestone 2 (M2) Benchmark Protocol Architecture and Execution Rules (Stage 1 Freeze)

---

## 1. Decision Summary

Accept and canonically freeze the scientific architecture and protocol contracts for `M2 — Multi-Instance Generalization and Scaling Characterization`. This completes **M2 Stage 1 (Protocol Architecture Freeze) ONLY**.

Canonical artifacts frozen by this decision:
- Protocol Specification: `../QIT_M2_BENCHMARK_PROTOCOL.md`
- Configuration Contract: `../QIT_M2_BENCHMARK_CONFIG.json`

This decision authorizes **NO** instance generation (Stage 2), **NO** parameter locking (Stage 5), **NO** EVAL execution (Stage 6), and **NO** hardware dispatch (Stage 9).

---

## 2. Scientific Architecture & Bounds

1. **Milestone Purpose**:
   - `M2 — Multi-Instance Generalization and Scaling Characterization`.
   - Primary: Multi-instance generalization of feasible-subspace QAOA.
   - Limited: Scaling and hardware compilation resource characterization up to $N=8$ ($32$ logical qubits).
   - Mandatory: Strong classical controls (exact classical reference + classical heuristic baseline).
   - **Quantum advantage is NOT assumed and is NOT an M2 success criterion.**
   - M2 is **NOT** a speedup experiment. Classical baselines are expected to outperform NISQ quantum heuristics on these problem sizes.
   - Decomposition remains parked for M3.

2. **Problem Family**:
   - Constrained Resource Allocation: $N$ tasks, exactly 3 real resources $\mathcal{R}=\{R_1, R_2, R_3\}$, plus 1 DROP alternative per task ($|\mathcal{O}|=4$).
   - Capacity constraint: $C(r) \ge 1$ for all real resources $r \in \mathcal{R}$; $C(\text{DROP})=\infty$.
   - Heterogeneous assignment costs $c(t, r) \in [1, 10]$ and bounded DROP penalties $d_t = \max_r c(t, r) + \Delta_t$ with $\Delta_t \in [3, 8]$.
   - Independent classical validator contract enforces hard capacity feasibility and structural validity.

3. **Canonical Baseline Encoding**:
   - Designated baseline: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`.
   - Grounded in local empirical probe evidence:
     - Initial Compact Binary vs. One-Hot probe: `ENCODING_GATE_INCONCLUSIVE` (Compact Binary had high-weight Pauli terms requiring 174 routed CZ and depth 529; One-Hot with transverse $X$ had 98.64% structural leakage).
     - Follow-up Subspace Mixer probe: `ONE_HOT_SUBSPACE_MIXER_RECOMMENDED` (deterministic $W_4$ ladder preparation and block-wise XY ring mixer reduced structural leakage to 0.0000%, requiring 159 routed CZ and depth 270 on IBM Heron `ibm_fez`).
   - One-Hot is **not claimed to be universally superior**; it is the canonical baseline under tested empirical evidence.

4. **Instance Pressure Definition**:
   - Exact feasible-state fraction: $\phi_F = |\mathcal{F}| / 4^N$.
   - Pressure bands:
     - HIGH: $\phi_F \le 0.30$
     - MEDIUM: $0.30 < \phi_F \le 0.60$
     - LOW: $\phi_F > 0.60$
   - Derived strictly from exact combinatorial feasibility, not approximate capacity ratios.

5. **Instance Acceptance Architecture (G1–G5)**:
   - G1: Exact combinatorial $\phi_F$ matches slot target pressure band.
   - G2: Resource asymmetry ($\sum_t |c(t, r) - c(t, r')| > 0$ for all $r \ne r'$).
   - G3: DROP anti-trivialization ($d_t > \max c + 3$ and $f^*(\mathcal{F}) < \sum_t d_t$).
   - G4: Capacity contention (unconstrained optimum is capacity-infeasible for HIGH and MEDIUM).
   - G5: Unique feasible optimum ($g^* = 1$).
   - Deterministic reseeding rule: $S^{(k+1)} = (S^{(k)} + 10000) \pmod{2^{31} - 1}$.
   - Lifecycle distinction: Matrix slots specify only initial candidate seeds $S^{(0)}$. Accepted seeds, canonical instance IDs, and SHA-256 instance digests do not exist prior to Stage 2/Stage 3. Stage 2 has not executed.

6. **Classical Heuristic Policy**:
   - Policy A (pre-frozen formula) adopted:
     $$K_{\text{budget}}(N) = \min(16 N^2, \lfloor 0.25 \cdot 4^N \rfloor)$$
   - Wall-clock runtime is diagnostic telemetry only.
   - DEV $k^*$ profiling measures convergence adequacy as telemetry and **MUST NOT alter $K_{\text{budget}}$**.

7. **Quantum Operating Envelope (QOE)**:
   - Descriptive multidimensional empirical operating region recording $(N, \phi_F, P(\text{valid}), P(\text{feasible}), E_{\text{opt}}, N_{\text{CZ}}^{\text{routed}}, D_{2Q}, \text{noise degradation})$.
   - Zero quantum advantage claim.
   - Operational numerical thresholds remain `TO_BE_FROZEN_FROM_DEV_EVIDENCE`.

8. **Transpiler Policy**:
   - Probe baseline: `optimization_level = 1`, `seed_transpiler = 20261005`.
   - DEV may compare alternatives; final policy frozen from DEV before EVAL.
   - Measurements from different transpilation policies must not be silently merged.

9. **REAL_QPU Slot Selection**:
   - Pinned by metadata before instance generation:
     - `SLOT-EVAL-N3-MED-01` (Anchor)
     - `SLOT-EVAL-N4-MED-01` (Scaling)
   - Zero outcome-based substitution permitted.
   - Hardware execution remains blocked pending explicit Stage 8 human approval.

10. **Lifecycle Ordering**:
    - Stage 1: Protocol Architecture Freeze (THIS STAGE ONLY).
    - Stage 2: Deterministic Instance Generation.
    - Stage 3: INSTANCE_SET_FREEZE.
    - Stage 4: DEV Execution & Profiling.
    - Stage 5: PARAMETER_FREEZE.
    - Stage 6: EVAL Unlock & Simulation.
    - Stage 7: REAL_QPU Readiness.
    - Stage 8: Explicit Human Approval.
    - Stage 9: REAL_QPU Execution.

11. **M1 Provenance Remediation**:
    - All future REAL_QPU campaigns must retain provider job IDs, full raw PrimitiveResults, exact circuit/parameter identities, transpiled QASM, physical layouts, backend snapshots, and execution-time calibration timestamps.
    - Post-hoc provenance recovery is strictly prohibited.

---

## 3. Next Gate

`STAGE_2_DETERMINISTIC_INSTANCE_GENERATION_PENDING`
