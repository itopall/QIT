# Handoff — M1 TRANSPILED_RESOURCE Closure

**Date:** 2026-10-05. **Adoption candidate start:** `main` at `ca2af5540841b3318d0adf6734727fb37a854a66` (matching `origin/main`). **Evidence class:** `TRANSPILED_RESOURCE`, accepted by main orchestration; canonical adoption candidate awaits final review. Decision: `../decisions/DEC-0006-m1-transpiled-resource.md`.

The immutable package is `../experiments/m1-transpiled-resource/`. Target: physical `ibm_fez`, Heron r2, 156 qubits. Target snapshot digest: `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`; corrected transpiler config digest: `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`; accepted resource digest: `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`. Parameter Lock digest remains `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25` at Grid Index 11, γ=π/2, β=π/(4√2).

Offline reproduction via `python3 -B sources/experiments/m1-transpiled-resource/reproduce.py` passed without backend access: exact saved QASM, q0→physical 0→c0 and q1→physical 1→c1, canonical `b₁b₀`, 14 CZ, 0 SWAP, 0 ancillas, 91 quantum gates, measured depth 69, state distance about `1.30e-15`, and TV about `6.25e-16`. The frozen Target, `optimization_level=1`, and `seed_transpiler=20261005` were explicit invocation inputs; layout/routing/translation method keywords and initial layout were omitted. Observed mapping was an output.

Remaining M1 evidence: `IDEAL_SHOTS`, `NOISE_MODEL`, and `REAL_QPU`; M1 is IN_PROGRESS. `IDEAL_SHOTS` and `NOISE_MODEL` are independent at parameter level. `NOISE_MODEL` needs its own frozen model definition. Static transpilation does **not** mean hardware execution, noise evidence, hardware fidelity, or quantum advantage.

`REAL_QPU` remains BLOCKED: static target-specific compilation is satisfied for the captured target, while current live backend/calibration suitability, Runtime/credential readiness, and concrete 12×256-shot execution and provider-bit-mapping preparation are not yet demonstrated. Explicit human operator authorization is still required before any costly/real-QPU job. `IDEAL_SHOTS` and `NOISE_MODEL` are not formal QPU prerequisites in the canonical contracts.

Next sensible options: run the independent `IDEAL_SHOTS` gate; freeze a noise/device model and run `NOISE_MODEL`; or prepare and review live REAL_QPU execution readiness before seeking operator authorization. Preserve separate run IDs, raw evidence and failures for each class.
