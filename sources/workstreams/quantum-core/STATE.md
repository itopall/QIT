# Quantum Core — canonical workstream state

Status: ACTIVE
Date: 2026-10-05
Basis: `../../QIT_ARCHITECTURE_M1_SPEC.md` and `../../decisions/DEC-0001-m1-architecture-contracts.md`

Specification gate: ACCEPTED on 2026-10-05 by main orchestration review; QC-01–QC-09 PASS. Accepted specification: `../../QIT_QUANTUM_CORE_M1_SPEC.md` (SHA-256 `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`); durable decision: `../../decisions/DEC-0003-m1-quantum-core-specification.md`. The earlier **instance/Validator/Encoding/F** input blockage was resolved by accepted `../../QIT_M1_REFERENCE_INSTANCE_SPEC.md` and `../../decisions/DEC-0002-m1-reference-instance.md`.

Gate-level implementation/validation gate: ACCEPTED on 2026-10-05 by main orchestration review. The unchanged implementation, independent reference, tests and run reports are archived at `../../implementations/m1_gate_level/`. Immutable `IDEAL_STATEVECTOR` evidence: `../../experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`. Recorded run: 9/9 unit tests and 675/675 validation checks PASS; this acceptance covers ideal noiseless gate-level validation only.

## Current task and next gate

`TRANSPILED_RESOURCE` gate: ACCEPTED by main orchestration review for the captured `ibm_fez` Heron r2 target (156 physical qubits). Frozen target digest `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`, corrected transpiler config digest `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`, result digest `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`. Offline reproduction passed: q0→physical 0→c0, q1→physical 1→c1, 14 CZ, 0 SWAP, measured depth 69, exact saved QASM and semantic equivalence. Decision: `../../decisions/DEC-0006-m1-transpiled-resource.md`; evidence: `../../experiments/m1-transpiled-resource/`.

Next: define/freeze a device noise model before `NOISE_MODEL` evidence. Static target compilation is complete for the captured snapshot. `IDEAL_SHOTS` remains independent. `REAL_QPU` requires current backend/calibration suitability, Runtime/credential and execution/mapping preparation, and explicit human authorization before job submission. Closure handoff: `../../handoffs/2026-10-05-m1-transpiled-resource-closure.md`.

Gate-level circuit, equivalence results and logical/native untranspiled resource measurements remain in the accepted package. The Benchmark Protocol is ACCEPTED/FROZEN and Parameter Lock ACCEPTED/CANONICAL. Keep ideal statevector, ideal shots, noise, target-transpiled resources and real-QPU evidence separate. The accepted static compilation does not establish live device readiness or hardware fidelity. IBM QPU remains BLOCKED_BY live execution preparation and human authorization. M1 remains IN_PROGRESS.

Entry handoff: `../../handoffs/2026-10-05-quantum-core-start.md`.
Accepted-instance continuation handoff: `../../handoffs/2026-10-05-quantum-core-reference-instance.md`.
