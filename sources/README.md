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

Architecture, the M1 reference instance, the Quantum Core specification and gate-level implementation/validation are ACCEPTED. M1 remains IN_PROGRESS, and IBM QPU remains BLOCKED_BY the frozen Benchmark protocol and required target-specific transpilation/hardware preparation.
