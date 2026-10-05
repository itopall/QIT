# Benchmark — canonical workstream state

Status: ACCEPTED/FROZEN (M1 Benchmark Protocol Gate)  
Date: 2026-10-05  
Basis: `../../QIT_ARCHITECTURE_M1_SPEC.md`, accepted reference instance and Quantum Core contracts.

Reference Instance Gate: ACCEPTED. `../../QIT_M1_REFERENCE_INSTANCE_SPEC.md` fixes `m1-reference-001`, instance digest `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`; `../../experiments/m1-reference-001/CLASSICAL_EXACT.md` proves `F={00,01,10}`, unique optimum `01`, objective `1 cost_point`. The independent Validator is `one_item_validator_v1`.

M1 Benchmark Protocol Gate: ACCEPTED by main orchestration. Frozen artifacts: `../../QIT_M1_BENCHMARK_PROTOCOL.md` and `../../QIT_M1_BENCHMARK_CONFIG.json`; decision `../../decisions/DEC-0004-m1-benchmark-protocol.md`. Config canonical SHA-256 `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`. The protocol fixes a 25-point abstract ideal parameter-selection rule, one immutable point lock before later evidence, 12 independent repeats × 256 shots for each sampled class, exact/uniform-feasible references, Validator and bit-order rules, uncertainty, resource boundaries and invalidation rules. It does not require a separate classical heuristic primary baseline for this four-assignment fixture.

## Current gate and blockers

**Next:** perform the parameter-lock gate under the frozen protocol: calculate the 25 abstract ideal probabilities, record the complete table, selected `(γ,β)`, input/code digests and immutable lock. This state update does **not** perform that calculation or choose the point. See `../../handoffs/2026-10-05-m1-benchmark-parameter-lock.md`.

IDEAL_SHOTS, NOISE_MODEL, TRANSPILED_RESOURCE and REAL_QPU remain unrun for this accepted M1 implementation. Target-specific transpilation/hardware preparation is still required. IBM QPU remains BLOCKED until parameter lock and target preparation are complete and independently reviewed. M1 remains IN_PROGRESS; no quantum advantage or hardware success is claimed. Preserve separate evidence classes, raw counts, failed/partial runs and provenance.
