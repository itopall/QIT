# Milestone M3: Research Scope and Campaign Architecture Proposal
## Scaling, Physical Realism, and Competitive Boundaries for Feasible-Subspace QAOA

**Document Type:** Formal Research Scope Proposal (Design & Scoping Gate Only)
**Status:** `PROPOSED / NOT_AUTHORIZED_FOR_EXECUTION`
**Date:** 2026-10-15
**Governing Context:** [`sources/AGENTS.md`](../sources/AGENTS.md), [`sources/PROJECT_STATE.md`](../sources/PROJECT_STATE.md)
**Prerequisites Completed:** Milestone M1 (`ACCEPTED / CLOSED`), Milestone M2 (`ACCEPTED / CLOSED`), Task 31D (`ACCEPTED / CLOSED`)
**Execution Authorization:** Strictly **`NONE`**. M3 requires human review, formal charter approval, and independent resource allocation before opening.

---

## 1. Executive Summary & Problem Statement

Milestones M1, M2, and Task 31 established that:
1. **Feasible-Subspace QAOA Generalized In-Sample and Across Held-Out Synthetic Instances:** Single-layer ($p=1$) XY-QAOA fixed angles ($\gamma = 5\pi/8, \beta = 15\pi/8$) transfer statistically significant probability enrichment ($\hat{\theta} = 96.88\%, p < 10^{-8}$) to unseen small scheduling problems under candidate-based one-hot encoding without instance-specific tuning (`IDEAL_STATEVECTOR`).
2. **`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`:** At small problem sizes ($n \le 18$ qubits), classical exact solvers (CP-SAT, DFS) solve instances deterministically in under 2.5 milliseconds. Statevector simulation or shot sampling on QPUs cannot compete with exact classical methods in this regime.

The purpose of **Milestone M3** is to transition the QIT research platform from *proof-of-principle small-scale transfer* to *scaling characterization, noise degradation modeling, and competitive boundary mapping*. M3 will determine whether feasible-subspace QAOA retains its enrichment under physical hardware constraints and whether any combinatorial parameter regime exists where quantum sampling provides measurable value over classical alternatives.

---

## 2. Evaluation of Candidate Research Directions

Six candidate research tracks are evaluated across scientific value, technical risk, resource demands, and architectural feasibility.

### Track 1: Shot-Based Sampling and Finite-Statistics Effects
- **Scientific Question:** Does the theoretical probability enrichment observed in ideal statevectors ($P_F \approx 15.6\%$ vs $P_{\text{uniform}} \approx 7.5\%$) translate reliably to finite shot budgets ($K \in \{256, 1024, 4096\}$ shots) without prohibitive sampling variance or decoding overhead?
- **Expected Evidence:** `IDEAL_SHOTS` (Aer shot simulation). Multinomial sample distributions, empirical feasibility yields, and empirical time-to-first-feasible solution ($T_{\text{first}}$) across the 32 Task 31B fixtures.
- **Main Technical Risks:**
  - High variance in ultra-sparse instances ($N_{\text{feas}} = 1$) where $K=256$ shots may produce zero feasible measurements purely by finite sampling fluctuation.
- **Resource Requirements:** Pure classical Aer simulation; zero QPU cost; low CPU footprint (< 1 hour compute).
- **Acceptance Criteria:**
  - Rejection of the null hypothesis in empirical shot feasibility yields matching statevector expectations within $95\%$ binomial confidence bounds across $R \ge 10$ seeds.
- **Dependencies & Decision Gates:**
  - Gate G-M3-SHOTS: Requires Task 31B fixtures and Aer Sampler configuration freeze.

---

### Track 2: Noise Sensitivity and Physical Error Degradation
- **Scientific Question:** At what physical two-qubit gate error rate ($e_{\text{CZ}}$) and measurement error rate ($e_{\text{meas}}$) does the fixed-angle QAOA distribution degrade to or below the uniform one-hot baseline?
- **Expected Evidence:** `NOISE_MODEL` (density matrix and Pauli twirling noise models calibrated from real QPU calibration snapshots, e.g., Heron `ibm_fez`).
- **Main Technical Risks:**
  - Density matrix simulation scales as $O(4^n)$, becoming intractable on classical CPU beyond $n \approx 14$ qubits without matrix product state (MPS) or tensor network approximations.
- **Resource Requirements:** Aer noise simulation on classical servers; requires approx. 16–32 GiB RAM for MPS/extended stabilizer simulation.
- **Acceptance Criteria:**
  - Quantitative identification of the "critical error threshold" $e^*$ where enrichment drops to $1.0\times$.
- **Dependencies & Decision Gates:**
  - Gate G-M3-NOISE: Requires target physical backend snapshot freeze (preserving DEC-0012 calibration logging standards).

---

### Track 3: Larger Scheduling Instances and Algorithmic Scaling ($n = 20$ to $40$ Qubits)
- **Scientific Question:** Does the fixed-angle transfer effect persist as problem size increases from $n \le 18$ to $n \in [20, 40]$ logical qubits, or do deeper phase-cancellation and dilution effects suppress $\Delta P_F$?
- **Expected Evidence:** `IDEAL_STATEVECTOR` / `MPS_STATEVECTOR` (Matrix Product State simulation for low entanglement circuits with $p=1$).
- **Main Technical Risks:**
  - Full statevector simulation becomes physically impossible on classical hardware ($n > 30$ requires $> 8\text{ GiB}$ per vector; $n=40$ requires 8 TiB).
  - Truncation error in MPS simulations must be rigorously bounded ($< 10^{-6}$) to prevent false claims.
- **Resource Requirements:** HPC cluster nodes with 128 GiB RAM and GPU acceleration (cuStateVec / Qiskit Aer GPU).
- **Acceptance Criteria:**
  - Validated enrichment ($\Delta P_F > 0$) across at least 16 scaled fixtures with bounded MPS truncation fidelity ($> 0.999$).
- **Dependencies & Decision Gates:**
  - Gate G-M3-SCALE: Requires new synthetic fixture generator for $n \in [20, 40]$ with independent exact classical oracle verification.

---

### Track 4: Competitive Classical Controls & End-to-End Resource Accounting
- **Scientific Question:** In an end-to-end fair resource accounting model (including parameter compilation, circuit compilation, QPU queue/latency, and error mitigation vs. classical solver wall-clock), what is the exact wall-clock parity boundary between QAOA and classical heuristics?
- **Expected Evidence:** `CLASSICAL_EXACT` vs `CLASSICAL_HEURISTIC` vs `TRANSPILED_RESOURCE` unified cost matrix.
- **Main Technical Risks:**
  - Apples-to-oranges comparisons if queue times or simulator artifacts are confounded with algorithmic runtimes.
- **Resource Requirements:** Standard CPU testbed; comprehensive profiling instrumentation.
- **Acceptance Criteria:**
  - Exact reporting of energy and wall-clock costs across CP-SAT, simulated annealing, Tabu search, and transpiled QAOA circuits.
- **Dependencies & Decision Gates:**
  - Gate G-M3-BENCHMARK: Requires standardized wall-clock and shot-budget conversion protocol.

---

### Track 5: Real Quantum Hardware (QPU) Feasibility & Targeted Verification
- **Scientific Question:** Can candidate-based one-hot XY-QAOA circuits be transpiled and executed on physical superconducting hardware (e.g., IBM Quantum Heron r2) with heavy-hex layout such that measurable feasible-solution enrichment ($P_F > P_{\text{uniform}}$) survives gate compilation and error mitigation?
- **Expected Evidence:** `REAL_QPU` (hardware shot execution with DEC-0012 complete provenance capture: raw bitstrings, layout mapping, transpiled QASM, backend calibration timestamp).
- **Main Technical Risks:**
  - All-to-all or ring connectivity in the XY mixer requires significant SWAP gate overhead on physical nearest-neighbor architectures, potentially multiplying two-qubit gate count by $3\times$ to $5\times$ and pushing circuit depth beyond hardware coherence times.
  - Hardware credit and execution budget constraints on IBM Quantum platforms.
- **Resource Requirements:** Formal IBM Quantum allocation; QPU execution credits; fail-closed external hardware authorization pipeline.
- **Acceptance Criteria:**
  - At least 1 physical instance demonstrating $P_F(\text{QPU}) > P_{\text{uniform}}$ at $\alpha = 0.05$ with full calibration auditability.
- **Dependencies & Decision Gates:**
  - Gate G-M3-QPU: Strictly gated on successful completion of Track 1 (Shots), Track 2 (Noise), and explicit human budget authorization.

---

### Track 6: Cross-Family Problem Transfer Robustness
- **Scientific Question:** Do the fixed parameters ($\gamma = 5\pi/8, \beta = 15\pi/8$) transfer to combinatorial problems outside Job-Shop/Resource Scheduling (e.g., Graph Coloring, Max-Cut, or Vehicle Routing under one-hot constraint encodings)?
- **Expected Evidence:** `IDEAL_STATEVECTOR` across non-scheduling combinatorial problem libraries.
- **Main Technical Risks:**
  - Problem graph topologies in graph coloring differ drastically from the bipartite structure of job-machine constraints; transfer may fail completely.
- **Resource Requirements:** Standard classical simulation.
- **Acceptance Criteria:**
  - Empirical evaluation of transfer sign across at least 2 distinct problem classes (16 instances each).
- **Dependencies & Decision Gates:**
  - Gate G-M3-CROSS: Requires formal problem library expansion and encoding specification.

---

## 3. Recommended Phased Prioritization

Based on scientific value, risk minimization, and budget prudence, the tracks are prioritized into three sequential phases:

```mermaid
flowchart TD
    subgraph Phase 1: Near-Term Classical Realism
        T1["Track 1: Shot-Based Sampling (IDEAL_SHOTS)"]
        T4["Track 4: Competitive Classical Controls & Costing"]
    end
    subgraph Phase 2: Error Modeling & Algorithmic Scaling
        T2["Track 2: Noise Sensitivity & Error Thresholds (NOISE_MODEL)"]
        T3["Track 3: Scaling to 20-40 Qubits (MPS/HPC)"]
    end
    subgraph Phase 3: Hardware Verification & Transfer Boundaries
        T5["Track 5: Real QPU Pilot (ibm_fez / Heron)"]
        T6["Track 6: Cross-Family Robustness"]
    end

    Phase 1 -->|Pass Gate G-M3-1| Phase 2
    Phase 2 -->|Pass Gate G-M3-2| Phase 3
```

### Priority Ranking
1. **Priority 1 (Immediate / Low Risk / High Informational Value): Track 1 & Track 4.**
   - Completely classical execution. Zero cost. Directly resolves how shot-variance and end-to-end wall-clock costs impact the statistical results established in Task 31D.
2. **Priority 2 (Intermediate / Moderate Risk): Track 2 & Track 3.**
   - Identifies the physical boundaries (noise thresholds and qubit scaling) where the method breaks down or scales.
3. **Priority 3 (Long-Term / High Risk / External Cost): Track 5 & Track 6.**
   - Physical QPU execution and cross-family expansion should only be authorized if Phase 1 and Phase 2 confirm positive survival under shot noise and calibrated simulation noise models.

---

## 4. Architectural Rules & Governance for M3

1. **Negative Results Policy:** Any degradation under noise, failure under shot sampling, or classical domination must be reported as primary findings without censorship.
2. **Strict Evidence Separation:** `IDEAL_STATEVECTOR`, `IDEAL_SHOTS`, `NOISE_MODEL`, `TRANSPILED_RESOURCE`, and `REAL_QPU` must never be conflated.
3. **Budget and Execution Guardrails:** Any hardware or long-running simulation execution must be protected by deterministic SQLite ledgers, resource ceilings, and explicit human authorization tokens.
4. **No Quantum Advantage Presumption:** Research must focus on characterization and physical boundary mapping; no unjustified claims of quantum superiority are permitted.
