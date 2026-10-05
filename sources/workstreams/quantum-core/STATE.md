# Quantum Core — canonical workstream state

Status: ACTIVE (REAL_QPU readiness & freeze ACCEPTED; execution NOT_STARTED)
Date: 2026-10-06
Basis: `../../QIT_ARCHITECTURE_M1_SPEC.md` and `../../decisions/DEC-0001-m1-architecture-contracts.md`

Specification gate: ACCEPTED on 2026-10-05 by main orchestration review; QC-01–QC-09 PASS. Accepted specification: `../../QIT_QUANTUM_CORE_M1_SPEC.md` (SHA-256 `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`); durable decision: `../../decisions/DEC-0003-m1-quantum-core-specification.md`. The earlier **instance/Validator/Encoding/F** input blockage was resolved by accepted `../../QIT_M1_REFERENCE_INSTANCE_SPEC.md` and `../../decisions/DEC-0002-m1-reference-instance.md`.

Gate-level implementation/validation gate: ACCEPTED on 2026-10-05 by main orchestration review. The unchanged implementation, independent reference, tests and run reports are archived at `../../implementations/m1_gate_level/`. Immutable `IDEAL_STATEVECTOR` evidence: `../../experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`. Recorded run: 9/9 unit tests and 675/675 validation checks PASS; this acceptance covers ideal noiseless gate-level validation only.

## Current task and next gate

`TRANSPILED_RESOURCE` gate: ACCEPTED by main orchestration review for the captured `ibm_fez` Heron r2 target (156 physical qubits). Frozen target digest `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`, corrected transpiler config digest `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`, result digest `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`. Offline reproduction passed: q0→physical 0→c0, q1→physical 1→c1, 14 CZ, 0 SWAP, measured depth 69, exact saved QASM and semantic equivalence. Decision: `../../decisions/DEC-0006-m1-transpiled-resource.md`; evidence: `../../experiments/m1-transpiled-resource/`.

`NOISE_MODEL` gate: ACCEPTED by main orchestration review; canonical adoption prepared for final review. Freeze established in `../../decisions/DEC-0008-m1-noise-model-freeze.md`. Frozen campaign executed on target-transpiled circuit with 12 seeds × 256 shots (3,072 observations), pooled canonical counts `(476, 1613, 874, 109)`, `P(optimum)=0.5250651042`, `P(feasible)=0.9645182292`, `P(leakage)=0.0354817708`, `E[f|F]=1.7769152886`. Model-predicted degradation vs. ideal statevector is `-0.0927860260`. Offline bit-exact replay verified. Result payload digest: `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54`. Decision: `../../decisions/DEC-0009-m1-noise-model.md`; evidence: `../../experiments/m1-noise-model/`; closure handoff: `../../handoffs/2026-10-05-m1-noise-model-closure.md`.

`REAL_QPU` Readiness & Freeze gate: ACCEPTED by main orchestration review; canonical adoption prepared for final review. Live backend compatibility verified for `ibm_fez` (Heron r2). The exact saved circuit artifact (QASM SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`) passes live ISA validation and requires no retranspilation. Execution contract, physical mapping (q0→physical 0→c0, q1→physical 1→c1), decoding (`c1c0` to `b₁b₀`), and failure/retry policies frozen (readiness config digest `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2`, backend snapshot digest `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be`). Decision: `../../decisions/DEC-0010-m1-real-qpu-execution-freeze.md`; candidate package: `../../experiments/m1-real-qpu/`; closure handoff: `../../handoffs/2026-10-06-m1-real-qpu-execution-freeze-closure.md`. `NO REAL_QPU EXECUTION HAS OCCURRED` (`execution_status = NOT_STARTED`). Live submission remains BLOCKED pending explicit human operator authorization.

Next: obtain explicit human operator authorization and execute the frozen 12×256-shot REAL_QPU campaign on `ibm_fez`.

Gate-level circuit, equivalence results and logical/native untranspiled resource measurements remain in the accepted package. The Benchmark Protocol is ACCEPTED/FROZEN and Parameter Lock ACCEPTED/CANONICAL. Keep ideal statevector, ideal shots, noise, target-transpiled resources and real-QPU evidence separate. The accepted static compilation does not establish live device readiness or hardware fidelity. IBM QPU remains BLOCKED_BY live execution authorization. M1 remains IN_PROGRESS.

Entry handoff: `../../handoffs/2026-10-05-quantum-core-start.md`.
Accepted-instance continuation handoff: `../../handoffs/2026-10-05-quantum-core-reference-instance.md`.
