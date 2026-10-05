# Benchmark — canonical workstream state

Status: PARAMETER_LOCKED; TRANSPILED_RESOURCE ACCEPTED
Date: 2026-10-05  
Basis: `../../QIT_ARCHITECTURE_M1_SPEC.md`, accepted reference instance, Quantum Core contracts, and frozen Benchmark Protocol.

Reference Instance Gate: ACCEPTED. `../../QIT_M1_REFERENCE_INSTANCE_SPEC.md` fixes `m1-reference-001`, instance digest `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`; `../../experiments/m1-reference-001/CLASSICAL_EXACT.md` proves `F={00,01,10}`, unique optimum `01`, objective `1 cost_point`. The independent Validator is `one_item_validator_v1`.

M1 Benchmark Protocol Gate: ACCEPTED/FROZEN. Frozen artifacts: `../../QIT_M1_BENCHMARK_PROTOCOL.md` and `../../QIT_M1_BENCHMARK_CONFIG.json`; decision `../../decisions/DEC-0004-m1-benchmark-protocol.md`. Config canonical SHA-256 `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`.

M1 Parameter Lock Gate: ACCEPTED by main orchestration review. Independent abstract ideal reference evaluated all 25 grid points under the frozen protocol (`m1-benchmark-protocol/1.0.0`). Primary winning point strictly selected: Grid Index 11, γ=π/2 (1.570796 rad, index 2), β=π/(4√2) (0.555360 rad, index 1) with exact P(optimum)=P(01)=0.6178511301977578 and E[obj|F]=1.577411 cost_point. Table canonical digest: `35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`; parameter lock canonical digest: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`. Decision: `../../decisions/DEC-0005-m1-benchmark-parameter-lock.md`. Gate-level cross-check passed with d_state=5.39e-16 (consistency check only, not selection authority). Immutable evidence: `../../experiments/m1-parameter-lock/`.

M1 `TRANSPILED_RESOURCE` Gate: ACCEPTED by main orchestration review for the frozen `ibm_fez` target snapshot. Target digest `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`; corrected transpiler config digest `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`; result digest `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`. Decision: `../../decisions/DEC-0006-m1-transpiled-resource.md`; evidence: `../../experiments/m1-transpiled-resource/`.

## Current gate and blockers

Next: `IDEAL_SHOTS` with seeds 2026100501–12 remains independently available. `NOISE_MODEL` with seeds 2026100601–12 remains independently available after its own device/noise model is defined and frozen. Neither requires the other; accepted `TRANSPILED_RESOURCE` is not noise evidence. See `../../handoffs/2026-10-05-m1-transpiled-resource-closure.md`.

No shot, noise or QPU evidence has been produced. The parameter lock must not be retuned based on later results. Target-specific static transpilation is accepted for the captured `ibm_fez` snapshot; IBM QPU remains BLOCKED pending live hardware-execution preparation and explicit human operator authorization (`../../AGENTS.md`). It is not blocked by `IDEAL_SHOTS` or `NOISE_MODEL`. M1 remains IN_PROGRESS; no quantum advantage or hardware success is claimed. Preserve separate evidence classes, raw counts, failed/partial runs and provenance.
