# Benchmark — canonical workstream state

Status: PARAMETER_LOCKED (M1 Benchmark Parameter Lock Gate)
Date: 2026-10-05  
Basis: `../../QIT_ARCHITECTURE_M1_SPEC.md`, accepted reference instance, Quantum Core contracts, and frozen Benchmark Protocol.

Reference Instance Gate: ACCEPTED. `../../QIT_M1_REFERENCE_INSTANCE_SPEC.md` fixes `m1-reference-001`, instance digest `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`; `../../experiments/m1-reference-001/CLASSICAL_EXACT.md` proves `F={00,01,10}`, unique optimum `01`, objective `1 cost_point`. The independent Validator is `one_item_validator_v1`.

M1 Benchmark Protocol Gate: ACCEPTED/FROZEN. Frozen artifacts: `../../QIT_M1_BENCHMARK_PROTOCOL.md` and `../../QIT_M1_BENCHMARK_CONFIG.json`; decision `../../decisions/DEC-0004-m1-benchmark-protocol.md`. Config canonical SHA-256 `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`.

M1 Parameter Lock Gate: ACCEPTED by main orchestration review. Independent abstract ideal reference evaluated all 25 grid points under the frozen protocol (`m1-benchmark-protocol/1.0.0`). Primary winning point strictly selected: Grid Index 11, γ=π/2 (1.570796 rad, index 2), β=π/(4√2) (0.555360 rad, index 1) with exact P(optimum)=P(01)=0.6178511301977578 and E[obj|F]=1.577411 cost_point. Table canonical digest: `35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`; parameter lock canonical digest: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`. Decision: `../../decisions/DEC-0005-m1-benchmark-parameter-lock.md`. Gate-level cross-check passed with d_state=5.39e-16 (consistency check only, not selection authority). Immutable evidence: `../../experiments/m1-parameter-lock/`.

## Current gate and blockers

Next: downstream evidence gates at the locked parameter point (`IDEAL_SHOTS` with seeds 2026100501–12, `NOISE_MODEL` with seeds 2026100601–12, and target-specific `TRANSPILED_RESOURCE`) are now unblocked at the parameter level and can proceed independently/in parallel. See `../../handoffs/2026-10-05-benchmark-parameter-lock-closure.md`.

No shot, noise, transpilation or QPU evidence was produced by this gate. The parameter lock must not be retuned based on later results. IBM QPU remains BLOCKED until target-specific transpilation and hardware environment preparation are complete and reviewed, and explicit human operator approval is granted (`../../AGENTS.md`). IBM QPU is NOT blocked by `IDEAL_SHOTS` or `NOISE_MODEL`. M1 remains IN_PROGRESS; no quantum advantage or hardware success is claimed. Preserve separate evidence classes, raw counts, failed/partial runs and provenance.
