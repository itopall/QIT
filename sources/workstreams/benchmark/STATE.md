# Benchmark — canonical workstream state

Status: M1_CLOSED; M2 ACTIVE (Stage 1 Architecture Frozen); Gate = STAGE_3_INSTANCE_SET_FREEZE_PENDING
Date: 2026-10-06
Basis: `../../QIT_M2_BENCHMARK_PROTOCOL.md`, `../../QIT_M2_BENCHMARK_CONFIG.json`, decisions `DEC-0014` and `DEC-0015`.

---

## M1 Status (Archived & Complete)
M1 completed under documented provenance exception DEC-0012 and formal closure decision DEC-0013. The single-instance campaign on `ibm_fez` achieved exploratory optimization signal pass with zero quantum advantage claimed. M1 is closed.

---

## M2 Status (Active)

### Stage 1: Protocol Architecture Freeze — ACCEPTED / FROZEN
- Spec: `../../QIT_M2_BENCHMARK_PROTOCOL.md`
- Config: `../../QIT_M2_BENCHMARK_CONFIG.json`
- Decisions: `../../decisions/DEC-0014-m2-protocol-architecture-freeze.md`, `../../decisions/DEC-0015-m2-milestone-opening.md`
- Milestone: `M2 — Multi-Instance Generalization and Scaling Characterization`
- Primary Family: Constrained Resource Allocation ($N$ tasks, 3 real resources, DROP alternative, $C(r) \ge 1$, independent classical validator).
- Canonical Baseline Encoding: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER` (initial probe `ENCODING_GATE_INCONCLUSIVE`; follow-up `ONE_HOT_SUBSPACE_MIXER_RECOMMENDED`; zero claim of universal superiority).
- Pressure Bands: $\phi_F = |\mathcal{F}| / 4^N$; HIGH ($\le 0.30$), MEDIUM ($0.30 < \phi_F \le 0.60$), LOW ($> 0.60$).
- Instance Acceptance: Gates G1–G5, deterministic reseeding $S^{(k+1)} = (S^{(k)} + 10000) \pmod{2^{31} - 1}$. Pre-generation slots define initial candidate seeds only. No accepted seeds, instance IDs, or instance digests exist prior to Stage 2/3.
- Classical Heuristic Policy: Policy A pre-frozen formula $K_{\text{budget}}(N) = \min(16 N^2, \lfloor 0.25 \cdot 4^N \rfloor)$. Wall clock is telemetry only; DEV $k^*$ profiling is diagnostic and must not alter $K_{\text{budget}}$.
- QOE: Descriptive multidimensional empirical operating region. Numerical thresholds `TO_BE_FROZEN_FROM_DEV_EVIDENCE`.
- Transpiler Policy: Probe baseline `optimization_level=1, seed_transpiler=20261005`. Freeze from DEV before EVAL.
- REAL_QPU Slots: Pre-pinned by metadata (`SLOT-EVAL-N3-MED-01`, `SLOT-EVAL-N4-MED-01`). No outcome-based substitution. Execution strictly blocked pending Stage 8 explicit human approval.
- Provenance Remediation: Mandatory execution-time capture of raw PrimitiveResults, job IDs, calibration timestamps, QASM, layouts, and backend snapshots. Post-hoc recovery prohibited.

### Stage 2: Deterministic Instance Generation — COMPLETE
- Pipeline: `sources/implementations/instance_generator/` (generator, validator, pipeline runner, test suite).
- All 25 frozen matrix slots evaluated through gates G1–G5.
- Total candidate attempts: 42; total rejections logged: 17 (G4: 3, G5: 14; G1, G2, G3: 0).
- 100% of matrix slots resolved deterministically and verified with independent classical validation (exhaustive enumeration + SciPy HiGHS ILP).
- Artifacts:
  - Generation log: `sources/experiments/m2_stage2_generation/generation_log.json`
  - Candidate payloads: `sources/experiments/m2_stage2_generation/candidate_accepted_payloads.json`
  - Independent validation report: `sources/experiments/m2_stage2_generation/independent_validation_report.json`
  - Summary report: `sources/experiments/m2_stage2_generation/STAGE_2_GENERATION_SUMMARY.md`
- Preselected REAL_QPU slots resolved by metadata:
  - `SLOT-EVAL-N3-MED-01`: accepted seed `20271021`, $f^* = 5$
  - `SLOT-EVAL-N4-MED-01`: accepted seed `20271021`, $f^* = 11$

---

## Current Gate and Blockers

`STAGE_3_INSTANCE_SET_FREEZE_PENDING`

- Stage 1 is COMPLETE / FROZEN.
- Stage 2 (Deterministic Instance Generation) is COMPLETE.
- Stage 3 (INSTANCE_SET_FREEZE) is pending cryptographic sealing of the canonical instance set.
- DEV and EVAL remain strictly LOCKED.
- REAL_QPU execution remains PROHIBITED.
- Quantum Advantage Claim = NONE.
- M2 is NOT a speedup experiment.
- Decomposition remains PARKED for M3.
