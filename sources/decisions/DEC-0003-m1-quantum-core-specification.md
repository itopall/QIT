# DEC-0003 — Accept M1 Quantum Core specification

Status: ACCEPTED
Decision date: 2026-10-05 (Europe/Istanbul)
Authority: main orchestration specification gate review
Gate result: QC-01–QC-09 PASS

## Accepted artifact and scope

Accept `../QIT_QUANTUM_CORE_M1_SPEC.md` byte-for-byte as the M1 Quantum Core specification (file SHA-256 `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`). Its proposal/status language records the pre-acceptance draft; this decision records the subsequent gate outcome. The contract applies to accepted reference instance `m1-reference-001`, `instance_digest=sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`, Encoding `m1-two-bit-direct/1.0.0`, canonical basis `(|00⟩,|01⟩,|10⟩,|11⟩)`, `q_1↔x_A`, `q_0↔x_B`, and `F={00,01,10}`. `11` remains hard-infeasible under `one_item_validator_v1`.

## Frozen Quantum Core choices

- Initial state `m1-uniform-feasible/1.0.0`: `|ψ_0⟩=(|00⟩+|01⟩+|10⟩)/√3`, with positive real amplitudes and zero `|11⟩` amplitude. Preparation is deterministic from `|00⟩`; no postselection; any ancilla must be cleaned and included in cost.
- Mixer `m1-feasible-star-adjacency/1.0.0`: `H_M=|00⟩⟨01|+|01⟩⟨00|+|00⟩⟨10|+|10⟩⟨00|`. In the canonical basis, `H_M=[[0,1,1,0],[1,0,0,0],[1,0,0,0],[0,0,0,0]]`. It is Hermitian; `11` has zero diagonal and coupling; `[H_M,P_F]=0`; `U_M(β)=exp(−iβH_M)` preserves `span(F)` for all real β. The feasible transition graph has edges `00–01` and `00–10` and is connected; mixer-only reachability from the uniform initial state is a separate, two-dimensional claim, as documented in the spec.
- Phase `m1-raw-cost-phase/1.0.0`: `H_C=diag(4,1,2,0)` in the canonical basis. Feasible energies are exact raw minimization objectives `4,1,2 cost_point`; `E(11)=0` is an explicit full-space extension, **not** the infeasible diagnostic objective `−1` and not a feasibility penalty.
- Primary circuit semantics: `p=1`, phase then mixer, `|ψ(γ,β)⟩=U_M(β)U_C(γ)|ψ_0⟩`; parameter vector `(γ,β)`, `γ∈[0,2π)` `radian/cost_point`, `β∈[0,2π/√2)` radians. No inherited `p=2`/CVaR setting is silently applied.
- Abstract-versus-gate equivalence: independent closed-form/matrix reference, one global phase for the complete four-dimensional operator, leakage on `|11⟩`, state distance and full-distribution total variation. Frozen noiseless limits: preparation state distance `≤10⁻⁷`; per mixer/phase operator spectral distance up to one global phase `≤10⁻⁷`; intermediate/full leakage `≤10⁻⁸`; full state distance and total variation each `≤10⁻⁶`; reference self-check `≤10⁻¹²`. The accepted spec fixes test grids, deterministic extra parameter pairs, negative fixtures, and resource-measurement boundaries.

The exact symbolic fixture in the accepted spec has SHA-256 `977293d93ed5aef7d946b322eab8dc72b5c7d9bf2ac3320789519451beb572d6` under its stated one-line ASCII JSON rule. This decision does not claim any gate-level circuit, equivalence result, device resource count, noise result or real-QPU evidence.

## Consequences and change control

Quantum Core remains ACTIVE; its specification gate is ACCEPTED and gate-level implementation/validation is NEXT/READY. The implementation workstream realizes and tests this version, rather than selecting another initial state, mixer, phase extension, layer order or threshold. If the contract proves infeasible to realize within its limits, record FAIL/REWORK and request an explicitly reviewed new version and superseding decision. Do not silently weaken tolerances or relabel evidence classes.

M1 remains IN_PROGRESS. IBM QPU remains BLOCKED_BY a validated gate-level circuit and frozen Benchmark protocol; Benchmark's full protocol gate remains open. `../handoffs/2026-10-05-quantum-core-gate-level-start.md` transfers the implementation task.
