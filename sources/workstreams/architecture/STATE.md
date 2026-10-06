# Architecture — canonical workstream state

Status: ACCEPTED
Gate: M1 Architecture specification accepted by main orchestration review
Decision date: 2026-10-05

## Accepted contract

- Specification: `../../QIT_ARCHITECTURE_M1_SPEC.md`
- SHA-256: `9d1e58f4a41ac1d54739ddd000ac523d4bdf08f973f0ed7796937cb947b56b1e`
- Durable decision: `../../decisions/DEC-0001-m1-architecture-contracts.md`
- Exit criterion met at design level: Quantum Core and Benchmark can proceed against the shared contracts without inventing cross-module semantics.

The accepted specification is copied byte-for-byte from the reviewed artifact. Its pre-acceptance status and future-tense canonicalization notes are historical text; this state and the decision record carry the current gate outcome. Acceptance covers the contracts and evidence model, not a working implementation or measured result.

## Handoff

- Quantum Core is the next ACTIVE technical workstream. It must freeze a concrete `MixerSpec`, feasible set `F`, `H_M`, initial state, gate equivalence and resource criteria at its own specification gate before implementation.
- Benchmark is READY_PARALLEL. It may freeze the M1 instance, protocol, exact and strong heuristic references, metrics, budgets and replication plan without claiming benchmark results.
- IBM QPU remains BLOCKED_BY a gate-level circuit from Quantum Core and a frozen Benchmark protocol.
- At this architecture gate, M1 remained IN_PROGRESS and REAL_QPU evidence was still required. The later completed path and M1 closure are recorded in `../../decisions/DEC-0013-m1-milestone-closure.md`.

## Open risks / next gate

At the 2026-10-05 architecture gate, the concrete mixer, gate synthesis, benchmark and physical evidence were still future work. Their M1-specific follow-on evidence is now accepted under DEC-0002–DEC-0013; generality beyond the small M1 instance remains unvalidated. Revisions to shared architecture contracts require a new version, rationale and explicit review of affected workstreams; do not silently edit the accepted artifact. Next project-level gate: `NEXT_MILESTONE_REQUIRES_SCOPING`.

Closure handoff: `../../handoffs/2026-10-05-architecture-closure.md`.
