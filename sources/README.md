# QIT Operating Model v1

This directory is the portable coordination layer for QIT. It is intentionally model-independent and concise.

Start: `AGENTS.md` -> `PROJECT_STATE.md` -> relevant workstream `STATE.md`.

Canonical state is current truth, not conversation history. Durable rationale goes to decisions; measurements go to experiments; transfer context goes to handoffs.

## M1 Architecture and current state

- Accepted design specification: [`QIT_ARCHITECTURE_M1_SPEC.md`](QIT_ARCHITECTURE_M1_SPEC.md). Its original pre-acceptance status text is preserved as part of the accepted artifact; the acceptance decision and current status are recorded below.
- Cross-workstream status: [`PROJECT_STATE.md`](PROJECT_STATE.md).
- Architecture gate status: [`workstreams/architecture/STATE.md`](workstreams/architecture/STATE.md).
- Durable acceptance and evidence-model decision: [`decisions/DEC-0001-m1-architecture-contracts.md`](decisions/DEC-0001-m1-architecture-contracts.md).
- Next workstreams: [`workstreams/quantum-core/STATE.md`](workstreams/quantum-core/STATE.md) and [`workstreams/benchmark/STATE.md`](workstreams/benchmark/STATE.md); their entry handoffs are in [`handoffs/`](handoffs/).
- Accepted M1 reference instance: [`QIT_M1_REFERENCE_INSTANCE_SPEC.md`](QIT_M1_REFERENCE_INSTANCE_SPEC.md); its selection decision is [`decisions/DEC-0002-m1-reference-instance.md`](decisions/DEC-0002-m1-reference-instance.md) and reproducible exact evidence is [`experiments/m1-reference-001/CLASSICAL_EXACT.md`](experiments/m1-reference-001/CLASSICAL_EXACT.md).
- Accepted Quantum Core specification: [`QIT_QUANTUM_CORE_M1_SPEC.md`](QIT_QUANTUM_CORE_M1_SPEC.md); the durable decision is [`decisions/DEC-0003-m1-quantum-core-specification.md`](decisions/DEC-0003-m1-quantum-core-specification.md) and the gate-level implementation handoff is [`handoffs/2026-10-05-quantum-core-gate-level-start.md`](handoffs/2026-10-05-quantum-core-gate-level-start.md).
- Accepted M1 gate-level implementation, independent abstract reference, tests and reproducibility README: [`implementations/m1_gate_level/`](implementations/m1_gate_level/). Its immutable ideal validation record is [`experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`](experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md); the next Quantum Core handoff is [`handoffs/2026-10-05-quantum-core-noise-transpilation-start.md`](handoffs/2026-10-05-quantum-core-noise-transpilation-start.md).
- Accepted/frozen M1 Benchmark Protocol: [`QIT_M1_BENCHMARK_PROTOCOL.md`](QIT_M1_BENCHMARK_PROTOCOL.md) and [`QIT_M1_BENCHMARK_CONFIG.json`](QIT_M1_BENCHMARK_CONFIG.json); durable decision is [`decisions/DEC-0004-m1-benchmark-protocol.md`](decisions/DEC-0004-m1-benchmark-protocol.md).
- Accepted M1 Parameter Lock: [`experiments/m1-parameter-lock/PARAMETER_LOCK.md`](experiments/m1-parameter-lock/PARAMETER_LOCK.md); durable decision is [`decisions/DEC-0005-m1-benchmark-parameter-lock.md`](decisions/DEC-0005-m1-benchmark-parameter-lock.md) and closure handoff is [`handoffs/2026-10-05-benchmark-parameter-lock-closure.md`](handoffs/2026-10-05-benchmark-parameter-lock-closure.md).
- Accepted M1 static `TRANSPILED_RESOURCE` evidence for the captured `ibm_fez` target: [`experiments/m1-transpiled-resource/TRANSPILED_RESOURCE.md`](experiments/m1-transpiled-resource/TRANSPILED_RESOURCE.md); durable decision is [`decisions/DEC-0006-m1-transpiled-resource.md`](decisions/DEC-0006-m1-transpiled-resource.md) and closure handoff is [`handoffs/2026-10-05-m1-transpiled-resource-closure.md`](handoffs/2026-10-05-m1-transpiled-resource-closure.md).
- Accepted M1 `IDEAL_SHOTS` evidence: [`experiments/m1-ideal-shots/IDEAL_SHOTS.md`](experiments/m1-ideal-shots/IDEAL_SHOTS.md); timestamp provenance is retained in [`experiments/m1-ideal-shots/PROVENANCE_TIMESTAMP_REWORK.md`](experiments/m1-ideal-shots/PROVENANCE_TIMESTAMP_REWORK.md), durable decision in [`decisions/DEC-0007-m1-ideal-shots.md`](decisions/DEC-0007-m1-ideal-shots.md), and closure handoff in [`handoffs/2026-10-05-m1-ideal-shots-closure.md`](handoffs/2026-10-05-m1-ideal-shots-closure.md).

Architecture, the M1 reference instance, the Quantum Core specification, gate-level implementation/validation, Benchmark protocol, primary Parameter Lock, `TRANSPILED_RESOURCE`, and `IDEAL_SHOTS` are ACCEPTED. M1 remains IN_PROGRESS. `NOISE_MODEL` remains independently unrun. IBM QPU remains BLOCKED_BY live execution preparation and explicit human operator authorization; the static target-specific transpilation component is satisfied for the captured `ibm_fez` snapshot.
