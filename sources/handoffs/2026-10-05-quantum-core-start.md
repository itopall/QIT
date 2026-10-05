# Handoff — Start Quantum Core

Date: 2026-10-05
From: main orchestration / accepted Architecture gate
To: Quantum Core
Status: ACTIVE

## Objective and inputs

Start the next technical workstream by freezing a concrete M1 mixer/operator specification against `../QIT_ARCHITECTURE_M1_SPEC.md` and `../decisions/DEC-0001-m1-architecture-contracts.md`. Read `../workstreams/quantum-core/STATE.md`. Coordinate the small M1 instance and exact Validator with Benchmark.

## First gate deliverables

- Fix an `EncodingSpec`: bit order, supported feasible states `F`, soundness/completeness scope and initial-state amplitudes/phases.
- Fix a concrete Hermitian `H_M`, transition relation/weights, diagonal terms and `U_M(β)=exp(-iβH_M)` convention; state preservation and connectedness claims separately.
- Fix the QAOA phase energy map, layer/parameter order and any state-preparation assumptions.
- Define abstract-versus-gate-level equivalence checks up to global phase, leakage and output-distribution error, with tolerances and reproducible fixtures.
- Define gate/state-preparation resource accounting and the specification gate's acceptance evidence.

No mixer implementation or experimental result is asserted here. Maintain separate evidence artifacts for abstract and gate-level statevector runs. IBM QPU remains blocked until a gate-level circuit and frozen Benchmark protocol exist.
