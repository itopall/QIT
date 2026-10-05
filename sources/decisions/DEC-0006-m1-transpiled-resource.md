# DEC-0006 — M1 TRANSPILED_RESOURCE Acceptance

**Decision:** ACCEPT — main orchestration review, 2026-10-05. This record documents adoption of that accepted evidence; canonical adoption itself remains for final main-orchestration review.

## Scope and accepted evidence

The accepted `TRANSPILED_RESOURCE` package at `../experiments/m1-transpiled-resource/` statically compiles the accepted measured two-qubit M1 circuit at locked Grid Index 11 (γ=π/2, β=π/(4√2)) for the captured physical `ibm_fez` target (Heron r2, 156 physical qubits). The Parameter Lock canonical digest remains `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`.

- Frozen target snapshot canonical digest (`qit-m1-target-snapshot-v1`): `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`.
- Corrected transpiler configuration canonical digest (`qit-m1-transpiler-config-v1`): `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`.
- Accepted resource result canonical digest (`qit-m1-transpiled-resource-v1`): `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`.

The exact effective Qiskit 2.5.2 invocation passed the measured logical circuit as its positional input and supplied the reconstructed frozen `Target`, `optimization_level=1`, and `seed_transpiler=20261005`. It did **not** supply `initial_layout`, `layout_method`, `routing_method`, or `translation_method`; the null values in the configuration mean omitted keywords with API defaults of `None`. The observed q0→physical 0 and q1→physical 1 mapping is an output, not a frozen input.

## Backend selection provenance

The frozen Benchmark Protocol did not prescribe an exact backend-selection rule. The accepted package documents the minimal deterministic pre-result rule used for this gate, applied to the original discovery set: accessible physical backend; operational at discovery; sufficient target/coupling/native-operation metadata; compatibility with the two-qubit M1 circuit; then ascending lexicographical backend-name tie-break. The discovered names were `ibm_fez`, `ibm_kingston`, and `ibm_marrakesh`. The `ibm_fez` snapshot proves its eligibility and no earlier-name candidate appears in that discovery set. Complete target metadata for the later-name candidates was not retained; their eligibility is not asserted. Only `ibm_fez` was transpiled. The rule was documented during candidate rework and is not represented as a previously frozen protocol rule. Pending-job queue data is observational metadata only; neither queue load nor favorable resource results selected the backend. The Benchmark Protocol is unchanged.

## Result and validation

The accepted output uses two active physical qubits (0 and 1), q0→c0 and q1→c1, preserving canonical `b₁b₀` order. It has 91 quantum gates, including 14 native CZ gates, zero SWAPs, zero ancillas, and measured depth 69. Offline reproduction from the frozen snapshot produced the saved QASM exactly, the same mapping and resources, and all three canonical digests. Semantic comparison with the locked ideal result passed: state distance approximately `1.30e-15`, total variation approximately `6.25e-16`; the output distribution agrees with the accepted locked ideal distribution.

## Boundaries and downstream state

This decision establishes target-specific **static compilation/resource** evidence for the captured target snapshot. It establishes no `IDEAL_SHOTS`, `NOISE_MODEL`, `REAL_QPU`, hardware fidelity, hardware enrichment, runtime advantage, or quantum advantage. Calibration data in the snapshot is historical, not current live device state.

`IDEAL_SHOTS` remains independently available at the locked parameter point. `NOISE_MODEL` remains independently available once its own device/noise model is defined and frozen; neither class requires completion of the other, and this resource record is not noise evidence.

For `REAL_QPU`, the target-specific static transpilation/resource component is satisfied for captured `ibm_fez`. The frozen protocol supplies the 12 separate jobs × 256 completed shots plan, but current backend/calibration suitability, Runtime/credential readiness, and the concrete execution and provider-bit-mapping setup remain to be verified before submission. Explicit human operator authorization for costly/real-QPU execution remains mandatory under `../AGENTS.md`. `REAL_QPU` is not declared READY by this decision. M1 remains IN_PROGRESS.
