# Handoff: Opening M2 Benchmark Protocol Architecture (Stage 1 Freeze)

Date: 2026-10-06
From: Protocol Architecture & Documentation Agent
To: Next Execution / Orchestration Agent
Subject: M2 Stage 1 Architecture Frozen; Opening Gate for Stage 2 Instance Generation

---

## 1. Summary of Completed Work (Stage 1 Only)

Human review completed with final verdict `ACCEPT`, moving status to `M2_PROTOCOL_READY_FOR_CANONICALIZATION`. This execution task completed **Stage 1 (Protocol Architecture Freeze) ONLY**:

1. **Milestone Formally Opened**:
   - `M2 — Multi-Instance Generalization and Scaling Characterization`.
   - Scientific Structure: Primary = Multi-instance generalization; Limited = Scaling/resource characterization; Mandatory = Strong classical controls.
   - Quantum advantage claim = **NONE**. Not assumed, not an M2 success criterion.
   - Problem decomposition remains **PARKED** for M3.
   - M1 remains **COMPLETE / CLOSED** and was not reopened.

2. **Problem Family Frozen**:
   - Constrained Resource Allocation: $N$ tasks, exactly 3 real resources $\mathcal{R}=\{R_1, R_2, R_3\}$, plus DROP alternative ($|\mathcal{O}|=4$).
   - Capacity constraint: $C(r) \ge 1$ for all real resources. $C(\text{DROP})=\infty$.
   - Heterogeneous assignment costs $c(t, r) \in [1, 10]$, bounded DROP penalties $d_t = \max_r c(t, r) + \Delta_t$ with $\Delta_t \in [3, 8]$.

3. **Encoding Baseline Frozen**:
   - Canonical M2 baseline: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`.
   - Supported by accepted local probe evidence:
     - Initial Compact Binary vs. One-Hot probe: `ENCODING_GATE_INCONCLUSIVE`.
     - Follow-up Subspace Mixer probe: `ONE_HOT_SUBSPACE_MIXER_RECOMMENDED`.
   - Distinctly documented that One-Hot is not claimed to be universally superior, but is the empirical baseline for M2.

4. **Pressure Bands & Acceptance Architecture Frozen**:
   - Exact feasible-state fraction: $\phi_F = |\mathcal{F}| / 4^N$.
   - Bands: HIGH ($\phi_F \le 0.30$), MEDIUM ($0.30 < \phi_F \le 0.60$), LOW ($\phi_F > 0.60$).
   - Acceptance gates G1–G5 defined.
   - Deterministic reseeding rule: $S^{(k+1)} = (S^{(k)} + 10000) \pmod{2^{31} - 1}$.
   - Matrix slots specify only initial candidate seeds $S^{(0)}$. **NO accepted instance IDs, accepted seeds, or digests were fabricated.**

5. **Classical Heuristic Policy Frozen**:
   - Policy A (pre-frozen formula): $K_{\text{budget}}(N) = \min(16 N^2, \lfloor 0.25 \cdot 4^N \rfloor)$.
   - Wall-clock runtime is telemetry only; DEV $k^*$ profiling is diagnostic and must not alter $K_{\text{budget}}$.

6. **Descriptive QOE & Transpiler Policy Frozen**:
   - QOE defined as descriptive multidimensional empirical operating region. Operational numerical thresholds remain `TO_BE_FROZEN_FROM_DEV_EVIDENCE`.
   - Transpiler baseline: `opt_level=1, seed=20261005`. DEV may compare alternatives; freeze before EVAL. Measurements must not be silently merged.

7. **REAL_QPU Target Slots Frozen**:
   - Pinned by metadata before generation: `SLOT-EVAL-N3-MED-01` and `SLOT-EVAL-N4-MED-01`.
   - Zero outcome-based substitution. Execution requires explicit Stage 8 human approval.

8. **M1 Provenance Remediation Captured**:
   - Execution-time retention of provider job IDs, full raw PrimitiveResults, circuit/parameter identity, QASM, layout, backend snapshot, and calibration timestamps.

---

## 2. Canonical Artifacts Created / Updated

- Specification: [`sources/QIT_M2_BENCHMARK_PROTOCOL.md`](file:///home/vest/QIT/sources/QIT_M2_BENCHMARK_PROTOCOL.md)
- Configuration: [`sources/QIT_M2_BENCHMARK_CONFIG.json`](file:///home/vest/QIT/sources/QIT_M2_BENCHMARK_CONFIG.json)
- Decisions:
  - [`sources/decisions/DEC-0014-m2-protocol-architecture-freeze.md`](file:///home/vest/QIT/sources/decisions/DEC-0014-m2-protocol-architecture-freeze.md)
  - [`sources/decisions/DEC-0015-m2-milestone-opening.md`](file:///home/vest/QIT/sources/decisions/DEC-0015-m2-milestone-opening.md)
- Workstream State: [`sources/workstreams/benchmark/STATE.md`](file:///home/vest/QIT/sources/workstreams/benchmark/STATE.md)
- Project State: [`sources/PROJECT_STATE.md`](file:///home/vest/QIT/sources/PROJECT_STATE.md)
- Handoff: [`sources/handoffs/2026-10-06-m2-protocol-architecture-freeze.md`](file:///home/vest/QIT/sources/handoffs/2026-10-06-m2-protocol-architecture-freeze.md)

---

## 3. Strict Prohibitions & Next Steps

- **DO NOT** execute Stage 2 instance generation without a separate task invocation.
- **DO NOT** execute any quantum simulation or hardware runs.
- **DO NOT** push to remote repository (local commit only).
- **Next Gate**: `STAGE_2_DETERMINISTIC_INSTANCE_GENERATION_PENDING`.
