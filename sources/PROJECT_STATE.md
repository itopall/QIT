# QIT — Canonical Project State

Status: R&D platform bootstrap
Canonical date: 2026-10-05

## Mission
Build a general-purpose experimental hybrid quantum optimization platform that measures when quantum methods help, do not help, or fail for combinatorial optimization. Quantum advantage is not assumed.

## Evidence classes
`CLASSICAL_EXACT` | `CLASSICAL_HEURISTIC` | `IDEAL_STATEVECTOR` | `IDEAL_SHOTS` | `NOISE_MODEL` | `TRANSPILED_RESOURCE` | `REAL_QPU`

Claims from different classes must never be silently merged.

## Validated inherited baseline
- Hybrid classical/quantum workflow exists conceptually: classical solution -> decomposition -> small combinatorial subproblem -> feasible-subspace quantum search -> exact validation -> accept only feasible improvement.
- Previous BNAO benchmark used 7-task neighborhoods; a 3-resource + DROP encoding used 14 logical qubits.
- Frozen statevector benchmark: p=2 CVaR-QAOA, alpha=0.25; 45 synthetic instances -> 105 neighborhoods -> 29 exact-improvable neighborhoods.
- On those 29, the simulated QAOA distribution beat uniform-feasible sampling on the recorded P(optimum) and P(improving) enrichment metrics.
- These are simulation results, not evidence of quantum advantage or QPU speedup.

## Known gap / not yet validated in the current general-purpose approach
- Target-specific transpilation and physical resource cost for the accepted M1 gate-level circuit.
- Current Qiskit/IBM Runtime end-to-end adapter for this general-purpose solver.
- Noise-model characterization of this latest solver.
- Real-QPU experiments for this latest solver.
- Unified strong classical-vs-quantum benchmark harness across problem families.
- General automatic decomposition policy beyond the inherited prototype.

## Platform principles
1. Backend-independent experiment definitions.
2. Independent exact validation of candidates.
3. Reproducible seeds/configuration and immutable experiment records.
4. Strong classical baselines; no weak-baseline advantage claims.
5. Negative results are first-class results.
6. Resource metrics accompany solution-quality metrics.
7. Agent/model-independent documentation and handoff.

## First research milestone — M1
Demonstrate the same small combinatorial instance through:
`exact reference -> abstract/ideal statevector -> gate-level statevector -> ideal shots -> noise model -> transpiled hardware resources -> real IBM QPU`, with independent validation and comparable metrics.

M1 is NOT complete until all evidence classes actually attempted are labeled and reproducible; REAL_QPU is required for M1 completion.

M1 status: IN_PROGRESS. The M1 Architecture specification is ACCEPTED; this is a design gate, not completion of the milestone or any experimental evidence class.

M1 reference instance: ACCEPTED for specification use. `QIT_M1_REFERENCE_INSTANCE_SPEC.md` fixes the two-qubit instance (`instance_digest=4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`) and has separate `CLASSICAL_EXACT` exhaustive evidence. This reference result alone does not complete M1.

M1 Quantum Core specification: ACCEPTED. `QIT_QUANTUM_CORE_M1_SPEC.md` freezes the initial state, mixer, phase, equivalence tests and resource boundaries; QC-01–QC-09 passed the specification review.

M1 gate-level implementation/validation: ACCEPTED by main orchestration review. The archived implementation and independent reference are in `implementations/m1_gate_level/`; immutable `IDEAL_STATEVECTOR` evidence is in `experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`. The recorded ideal run passed 9/9 unit tests and 675/675 validation checks. Its logical/native resources do not constitute target-transpiled or hardware evidence.

M1 Benchmark Protocol Gate: ACCEPTED/FROZEN by main orchestration review. `QIT_M1_BENCHMARK_PROTOCOL.md` and `QIT_M1_BENCHMARK_CONFIG.json` define the pre-result comparison contract; canonical config SHA-256 `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`. Decision: `decisions/DEC-0004-m1-benchmark-protocol.md`. Parameter selection has not run; an immutable parameter lock is the next Benchmark gate. This protocol acceptance is not a shot, noise, transpilation or QPU result.

## Active workstreams
- architecture — ACCEPTED: M1 contracts and evidence model frozen in `QIT_ARCHITECTURE_M1_SPEC.md`; see `workstreams/architecture/STATE.md` and `decisions/DEC-0001-m1-architecture-contracts.md`.
- quantum-core — ACTIVE (specification ACCEPTED; gate-level implementation/validation ACCEPTED; noise/transpilation preparation NEXT/READY). See `workstreams/quantum-core/STATE.md`.
- benchmark — ACCEPTED/FROZEN protocol: reference instance and `CLASSICAL_EXACT` evidence accepted; immutable parameter lock NEXT. See `workstreams/benchmark/STATE.md`.
- ibm-qpu — BLOCKED_BY immutable parameter lock and required target-specific transpilation/hardware preparation.
- decomposition — PARKED until M1 pipeline is stable.
- problem-library — PARKED until core interfaces are stable.
- research-lab — PARKED; new algorithms/mixers must not distract from M1.

## Immediate next gate
Create and review the immutable Benchmark parameter lock under the frozen protocol; prepare target-specific transpilation/hardware resources and the Quantum Core noise path as separate next gates. IBM QPU remains blocked until parameter lock and target preparation are complete. Do not mark M1 complete or claim unrun evidence classes.
