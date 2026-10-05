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

M1 Benchmark Protocol Gate: ACCEPTED/FROZEN by main orchestration review. `QIT_M1_BENCHMARK_PROTOCOL.md` and `QIT_M1_BENCHMARK_CONFIG.json` define the pre-result comparison contract; canonical config SHA-256 `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`. Decision: `decisions/DEC-0004-m1-benchmark-protocol.md`.

M1 Benchmark Parameter Lock Gate: ACCEPTED by main orchestration review. Independent abstract ideal reference evaluated all 25 grid points under the frozen protocol. Primary winning point strictly selected: Grid Index 11, γ=π/2 (1.570796 rad, index 2), β=π/(4√2) (0.555360 rad, index 1), P(optimum)=0.6178511301977578, E[obj|F]=1.577411 cost_point. Table canonical digest: `35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`; parameter-lock canonical digest: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`. Decision: `decisions/DEC-0005-m1-benchmark-parameter-lock.md`; evidence: `experiments/m1-parameter-lock/`. This removes the parameter lock prerequisite from downstream sampling and transpilation evidence classes, but does not itself produce shot, noise, transpilation or QPU evidence.

## Active workstreams
- architecture — ACCEPTED: M1 contracts and evidence model frozen in `QIT_ARCHITECTURE_M1_SPEC.md`; see `workstreams/architecture/STATE.md` and `decisions/DEC-0001-m1-architecture-contracts.md`.
- quantum-core — ACTIVE (specification ACCEPTED; gate-level implementation/validation ACCEPTED; noise/transpilation preparation NEXT/READY). See `workstreams/quantum-core/STATE.md`.
- benchmark — ACCEPTED/FROZEN protocol; parameter lock ACCEPTED: primary operating point locked at (γ=π/2, β=π/(4√2)); downstream evidence gates (IDEAL_SHOTS, NOISE_MODEL, TRANSPILED_RESOURCE) unblocked at parameter level. See `workstreams/benchmark/STATE.md`.
- ibm-qpu — BLOCKED_BY required target-specific transpilation/hardware preparation and explicit human operator approval (`AGENTS.md`). Not blocked by IDEAL_SHOTS or NOISE_MODEL.
- decomposition — PARKED until M1 pipeline is stable.
- problem-library — PARKED until core interfaces are stable.
- research-lab — PARKED; new algorithms/mixers must not distract from M1.

## Immediate next gate
Execute downstream evidence gates at the locked parameter point (`IDEAL_SHOTS` seeds 2026100501–12, `NOISE_MODEL` seeds 2026100601–12, and target-specific `TRANSPILED_RESOURCE`), which can proceed independently/in parallel. IBM QPU remains blocked until target-specific transpilation/hardware preparation is complete and reviewed, and explicit human operator approval is granted. Do not mark M1 complete or claim unrun evidence classes.
