# Handoff — Implement and validate accepted M1 Quantum Core

Date: 2026-10-05
From: main orchestration / accepted Quantum Core specification gate
To: Quantum Core gate-level implementation/validation
Status: NEXT/READY

## Binding inputs

Implement `../QIT_QUANTUM_CORE_M1_SPEC.md` (SHA-256 `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`) as accepted by `../decisions/DEC-0003-m1-quantum-core-specification.md`. Use canonical reference instance `../QIT_M1_REFERENCE_INSTANCE_SPEC.md`, `instance_digest=sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`, Encoding `m1-two-bit-direct/1.0.0`, `one_item_validator_v1`, `|b_1b_0⟩`, `q_1↔x_A`, `q_0↔x_B`, and `F={00,01,10}`. `11` is hard-infeasible.

The implementation must realize **the selected contract**, without reselecting the state or Hamiltonians: `|ψ_0⟩=(|00⟩+|01⟩+|10⟩)/√3`; `H_M=[[0,1,1,0],[1,0,0,0],[1,0,0,0],[0,0,0,0]]`; `H_C=diag(4,1,2,0)`; `p=1`, phase then mixer. `γ∈[0,2π)` and `β∈[0,2π/√2)` with the units and test points in the accepted spec. `E(11)=0` is an explicit phase extension; never substitute diagnostic `−1` or silently add a penalty.

## Required implementation/validation outputs

1. Produce a deterministic state-preparation circuit from `|00⟩` with no postselection and clean ancilla, then a phase block, mixer block and full `p=1` circuit. State the native gate set, qubit/register mapping, any synthesis approximation and all versions.
2. Generate an **independent** abstract reference from the accepted matrices/closed-form `U_M`, separate from the gate decomposition. Compare the full four-dimensional operators with one shared global phase; test preparation, feasible-basis inputs, relative-phase superpositions, `11` outside behavior, and the accepted β/γ grids and deterministic extra pairs.
3. Apply the frozen noiseless limits: `d_prep≤10⁻⁷`, per-block `d_op≤10⁻⁷`, leakage `≤10⁻⁸`, full state distance and total variation `≤10⁻⁶`, reference self-check `≤10⁻¹²`. Report failures and negative fixtures explicitly; do not relax a threshold in place.
4. Measure preparation, phase, mixer and full-circuit logical/ancilla qubits, gate counts, two-qubit gates, unitary/total depth, synthesis steps and time/resource boundaries separately. Record any later transpiled resources in their own `TRANSPILED_RESOURCE` artifact, tied to a named target.
5. Persist independent abstract and gate-level `IDEAL_STATEVECTOR` artifacts with immutable configs, code/circuit digests, parameter values and exact Validator results. An output bitstring is a candidate until independently decoded and validated; `11` remains rejected. Preserve failed/partial attempts.

If an accepted target cannot be implemented or validated, return the observed evidence and a `REWORK` request to the specification owner; do not redesign the contract inside implementation. This handoff authorizes only gate-level implementation/validation. IBM Runtime, real QPU work and the full Benchmark implementation remain outside this handoff. M1 stays IN_PROGRESS and IBM QPU stays blocked until both the gate-level circuit/validation and frozen Benchmark protocol are available.
