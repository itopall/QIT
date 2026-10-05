# Handoff — M1 Benchmark parameter-lock gate

**Date:** 2026-10-05. **From:** accepted Benchmark Protocol Gate. **To:** parameter-lock stage/main orchestration. **Status:** READY, not executed.

## Frozen inputs

- Benchmark protocol `../QIT_M1_BENCHMARK_PROTOCOL.md`, file SHA-256 `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884`.
- Benchmark config `../QIT_M1_BENCHMARK_CONFIG.json`, canonical SHA-256 `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`; decision `../decisions/DEC-0004-m1-benchmark-protocol.md`.
- Accepted instance, Quantum Core and gate-level contracts and immutable `IDEAL_STATEVECTOR` evidence are referenced in the protocol; existing evidence does not itself select or lock a benchmark parameter.

## Required next artifact

Apply the protocol's 25-point `(γ,β)` Cartesian grid with the **independent abstract ideal statevector**. Record all 25 exact `P(01)` values, the fixed maximum/tie-break rule, selected single point, input/reference/code digests, numerical precision, UTC time and protocol/config digest in a new immutable `parameter_lock` artifact. Check agreement against accepted gate-level ideal implementation without modifying the selection rule. Main orchestration should review the lock before any IDEAL_SHOTS, NOISE_MODEL, target transpilation or REAL_QPU run.

No parameter calculation, shot simulation, noise run, target-specific transpilation, IBM Runtime connection or QPU execution occurred in this closure. IBM QPU remains BLOCKED pending the lock and target-specific transpilation/hardware preparation. Keep M1 IN_PROGRESS.
