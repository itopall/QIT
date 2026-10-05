# Handoff — M1 Benchmark Parameter Lock Closure

**Date:** 2026-10-05.
**From:** accepted M1 Benchmark Parameter Lock gate.
**To:** Downstream gates (`IDEAL_SHOTS`, `NOISE_MODEL`, `TRANSPILED_RESOURCE`, `ibm-qpu`).
**Status:** ACCEPTED (Decision: `../decisions/DEC-0005-m1-benchmark-parameter-lock.md`).

## 1. Locked Benchmark Operating Point

Under the frozen Benchmark Protocol (`sources/QIT_M1_BENCHMARK_PROTOCOL.md`) and Benchmark Config (`sources/QIT_M1_BENCHMARK_CONFIG.json`), the primary parameter point has been determined by the independent abstract ideal mathematical reference (`abstract_reference.py`) across all 25 Cartesian grid points:

- **Grid Index:** `11` ($(\gamma_{\text{idx}}=2, \beta_{\text{idx}}=1)$)
- **Phase Parameter $\gamma$:** `pi/2` ($1.5707963267948966$ rad)
- **Mixer Parameter $\beta$:** `pi/(4*sqrt(2))` ($0.5553603672697958$ rad)
- **Analytical Optima Probability:** $P(01) = \frac{6 + \sqrt{2}}{12} \approx 0.6178511301977578$
- **Feasible Conditional Expected Objective:** $E[f|\mathcal{F}] = \frac{13}{6} - \frac{5\sqrt{2}}{12} \approx 1.5774110156778773\text{ cost_point}$
- **Gate-Level Cross-Check:** Passed with state distance $d_{\text{state}} = 5.39 \times 10^{-16}$ and total variation $\text{TV} = 4.44 \times 10^{-16}$.

## 2. Immutable Cryptographic Anchor

- Benchmark Config Canonical Digest (`qit-m1-benchmark-json-v1`): `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`
- 25-Point Result Table Canonical Digest: `35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`
- Parameter Lock Canonical Digest (`qit-m1-parameter-lock-json-v1`): `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`
- Canonical Artifact Directory: `sources/experiments/m1-parameter-lock/`

## 3. Scope and Dependencies for Downstream Execution Gates

Upon main orchestration acceptance of this parameter lock:

1. **`IDEAL_SHOTS` (READY):** Executable at the locked parameter point using 12 independent repeats × 256 shots with frozen simulator seeds `2026100501` through `2026100512`. Does not require noise, transpilation, or QPU completion.
2. **`NOISE_MODEL` (READY):** Executable at the locked parameter point under a frozen device noise model / snapshot with seeds `2026100601` through `2026100612`. Does not require `IDEAL_SHOTS` completion or prior `TRANSPILED_RESOURCE` gate review.
3. **`TRANSPILED_RESOURCE` (READY):** Executable at the locked parameter point once a target backend, coupling map, basis gates, and transpiler settings are specified. Does not require shot or noise simulations.
4. **Parallelism / Independence:** `IDEAL_SHOTS`, `NOISE_MODEL`, and `TRANSPILED_RESOURCE` can proceed independently and in parallel; no mandatory sequential gate ordering exists between them.
5. **`REAL_QPU` Status (BLOCKED):** `REAL_QPU` remains **BLOCKED** pending:
   - Target-specific transpilation and hardware environment preparation (`TRANSPILED_RESOURCE` on target backend, per `QIT_M1_BENCHMARK_PROTOCOL.md` §2 and `PROJECT_STATE.md`).
   - Explicit human operator authorization for costly / real-QPU execution (`sources/AGENTS.md` §Authority and task lifecycle).
   - `REAL_QPU` is **NOT** blocked by `IDEAL_SHOTS` or `NOISE_MODEL` completion or review.
6. **Protocol Invariant:** Re-tuning parameters based on hardware performance, calibration drift, or simulator outcomes is strictly prohibited.
