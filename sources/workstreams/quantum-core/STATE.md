# Quantum Core — canonical workstream state

Status: ACTIVE
Date: 2026-10-05
Basis: `../../QIT_ARCHITECTURE_M1_SPEC.md` and `../../decisions/DEC-0001-m1-architecture-contracts.md`

Specification gate: ACCEPTED on 2026-10-05 by main orchestration review; QC-01–QC-09 PASS. Accepted specification: `../../QIT_QUANTUM_CORE_M1_SPEC.md` (SHA-256 `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`); durable decision: `../../decisions/DEC-0003-m1-quantum-core-specification.md`. The earlier **instance/Validator/Encoding/F** input blockage was resolved by accepted `../../QIT_M1_REFERENCE_INSTANCE_SPEC.md` and `../../decisions/DEC-0002-m1-reference-instance.md`.

Gate-level implementation/validation gate: ACCEPTED on 2026-10-05 by main orchestration review. The unchanged implementation, independent reference, tests and run reports are archived at `../../implementations/m1_gate_level/`. Immutable `IDEAL_STATEVECTOR` evidence: `../../experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`. Recorded run: 9/9 unit tests and 675/675 validation checks PASS; this acceptance covers ideal noiseless gate-level validation only.

## Current task and next gate

Next gate: noise/transpilation preparation — NEXT/READY. Freeze the target, noise model, transpiler settings and run configuration before gathering new evidence; preserve the accepted two-qubit contract and keep each evidence class separate. Entry handoff: `../../handoffs/2026-10-05-quantum-core-noise-transpilation-start.md`.

Gate-level circuit, equivalence results and logical/native untranspiled resource measurements are recorded in the accepted package. Keep ideal statevector, ideal shots, noise, target-transpiled resources and real-QPU evidence separate. The full Benchmark protocol is not frozen, and target-specific transpilation/hardware preparation has not been validated. IBM QPU remains BLOCKED_BY those two prerequisites. M1 remains IN_PROGRESS.

Entry handoff: `../../handoffs/2026-10-05-quantum-core-start.md`.
Accepted-instance continuation handoff: `../../handoffs/2026-10-05-quantum-core-reference-instance.md`.
