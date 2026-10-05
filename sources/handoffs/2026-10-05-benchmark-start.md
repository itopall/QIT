# Handoff — Start Benchmark preparation

Date: 2026-10-05
From: main orchestration / accepted Architecture gate
To: Benchmark
Status: READY_PARALLEL

## Objective and inputs

Prepare, in parallel with Quantum Core, a frozen M1 benchmark protocol against `../QIT_ARCHITECTURE_M1_SPEC.md` and `../decisions/DEC-0001-m1-architecture-contracts.md`. Read `../workstreams/benchmark/STATE.md`. Coordinate the instance, encoding assumptions and exact Validator with Quantum Core.

## First gate deliverables

- Choose one small instance and pin its digest, objective sense, constraints and exact evaluator/Validator versions.
- Record an exact proof or bound/gap status; keep `best_known` distinct from `proven_optimum`.
- Select strong classical heuristic references and record tuning, seeds and comparable budgets.
- Freeze candidate selection, repetitions, confidence/uncertainty treatment, zero-denominator handling, and solution/resource metric definitions.
- Define how abstract statevector, gate-level statevector, ideal shots, noise, transpilation and QPU artifacts will be linked without evidence-class promotion.
- Define a reproducible ExperimentSpec/Record and acceptance gate for the protocol.

This handoff authorizes preparation of the protocol; no benchmark implementation or result is asserted. IBM QPU stays blocked until this protocol and Quantum Core's gate-level circuit are ready.
