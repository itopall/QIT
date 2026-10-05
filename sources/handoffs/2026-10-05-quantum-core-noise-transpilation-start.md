# Handoff — Quantum Core M1 noise/transpilation preparation

Date: 2026-10-05  
From: accepted gate-level implementation/validation closure  
To: next Quantum Core technical gate  
Status: NEXT/READY for preparation; no noise or target-transpiled run accepted yet

## Binding inputs

Read `../PROJECT_STATE.md`, `../workstreams/quantum-core/STATE.md`, accepted `../QIT_QUANTUM_CORE_M1_SPEC.md` and the immutable `../experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`. Use the unchanged implementation in `../implementations/m1_gate_level/`; its separate `abstract_reference.py` remains the ideal reference. The reference instance digest is `sha256:4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`.

The accepted 9/9 unit tests and 675/675 ideal validation checks establish only the noiseless logical gate-level result. Do not redesign the frozen state, `H_M`, `H_C`, basis/order or `p=1` sequence. If a contract change becomes necessary, submit a versioned change for review rather than editing the accepted evidence.

## Next gate

1. Select and record the target basis/coupling/backend or simulator, calibration identity when relevant, transpiler version/settings/seed and noise-model provenance before measuring resources or noise behavior.
2. Define separately reproducible `NOISE_MODEL` and `TRANSPILED_RESOURCE` experiment records, with immutable circuits/configuration, hardware-aware depth/two-qubit counts and clear comparison to the accepted logical/native resource baseline. Do not relabel native counts as target-transpiled counts.
3. Preserve independent decoding and `one_item_validator_v1`; retain invalid `11` outcomes and leakage in raw results without repair/postselection.
4. Coordinate with the Benchmark workstream on a frozen full protocol and comparable classical references. Its reference instance is ACCEPTED, but its full protocol gate is still open.
5. Propose the next gate disposition with measured evidence. Keep `IDEAL_SHOTS`, `NOISE_MODEL`, `TRANSPILED_RESOURCE` and `REAL_QPU` distinct.

IBM QPU remains BLOCKED_BY a frozen Benchmark protocol and required target-specific transpilation/hardware preparation. This handoff does not authorize claiming QPU or noise evidence from the accepted ideal validation, and M1 remains IN_PROGRESS.
