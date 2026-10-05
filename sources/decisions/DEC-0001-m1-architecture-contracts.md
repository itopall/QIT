# DEC-0001 — Accept M1 Architecture contracts and evidence model

Status: ACCEPTED
Decision date: 2026-10-05
Authority: main orchestration Architecture gate review
Scope: M1 platform contracts and evidence model

## Decision

Accept `../QIT_ARCHITECTURE_M1_SPEC.md` as the M1 Architecture specification. The accepted file's SHA-256 is `9d1e58f4a41ac1d54739ddd000ac523d4bdf08f973f0ed7796937cb947b56b1e`. Preserve the reviewed artifact unchanged; its own pre-acceptance wording records when it was drafted, while this decision and `../workstreams/architecture/STATE.md` record the subsequent gate outcome.

The specification fixes ownership and shared interfaces for Problem/Instance, Encoding, Candidate/Decoded/Validated Solution, Mixer, Algorithm, Backend, Validator, ExperimentSpec/immutable ExperimentRecord, metrics, provenance and repository boundaries. A raw quantum output remains a candidate until deterministic decode and independent exact validation. Failure and partial outcomes remain explicit records.

Evidence classes stay distinct: `CLASSICAL_EXACT`, `CLASSICAL_HEURISTIC`, `IDEAL_STATEVECTOR`, `IDEAL_SHOTS`, `NOISE_MODEL`, `TRANSPILED_RESOURCE`, `REAL_QPU`. An artifact cannot be relabeled as a stronger class. Abstract and gate-level statevector evidence use separate artifacts. Cross-class comparisons require the same instance digest, objective and Validator, with budgets and resource boundaries reported. No quantum advantage follows from accepting this design.

## Rationale and consequences

The Architecture exit gate asks whether Quantum Core and Benchmark can proceed without inventing cross-module semantics. The reviewed specification defines basis/bit order, feasible set and operator conventions, typed error/decode/validation behavior, evidence provenance and comparable metric rules. It therefore satisfies the design gate. Concrete mixer operators, benchmark choices and provider details remain owned by their respective workstreams.

Quantum Core becomes ACTIVE as the next technical workstream. Benchmark becomes READY_PARALLEL for protocol and reference preparation. IBM QPU stays `BLOCKED_BY` a gate-level circuit and frozen benchmark protocol. M1 remains IN_PROGRESS and still requires reproducible REAL_QPU evidence for completion.

## Change control

The SHA-256 above identifies this accepted version. Any change to a shared contract or evidence semantics needs a new version/digest, a new or superseding decision, and explicit impact review by Quantum Core and Benchmark. Workstream-specific values may be fixed in their own specification gates when consistent with these contracts. Experimental records remain immutable; retries receive new run IDs.
