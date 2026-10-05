# DEC-0011 — M1 REAL_QPU Primary Result Acceptance

**Decision:** ACCEPTED/CANONICAL. The completed M1 `REAL_QPU` primary campaign received **ACCEPT** in main-orchestration scientific review on 2026-10-06, followed by acceptance of its canonical-adoption candidate. `REAL_QPU execution occurred and completed.` This is distinct from DEC-0010, which accepted only readiness and the pre-execution freeze.

## Frozen identity and execution

- Canonical parent: `0b2313636eeb0654be969aad6945223944bb7041` on `main`.
- Backend: `ibm_fez` (Heron r2); readiness snapshot canonical digest `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be`.
- Exact saved target-transpiled QASM SHA-256: `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`. Execution config canonical digest: `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2`.
- `qiskit_ibm_runtime.SamplerV2`, `job_mode`, one `(circuit, None, 256)` PUB per job; exactly 12 independent primary jobs × 256 completed shots = 3,072 observations. No probes, exploratory jobs, technical retries, or excluded successful results.
- Logical q0 → physical 0 → c0; q1 → physical 1 → c1. Provider `c₁c₀ ≡ b₁b₀`. `01` is the unique optimum, f=1; `10` incumbent, f=2; `00` feasible, f=4; `11` hard-infeasible leakage.
- Gate and measurement twirling disabled; dynamical decoupling disabled; mitigation/resilience none; post-selection and error repair none. No retranspilation, parameter retuning, backend/calibration/layout shopping, or qubit-pair change.

## Job provenance and retained evidence

All timestamps below are UTC, rounded down to seconds for display; full precision, provider metadata and raw counts are retained in `../experiments/m1-real-qpu/raw/`. Every ID agrees across `submissions.json`, its raw job file, `manifest.json`, and `per_job_results.json`. Every job is `DONE`, 256/256 shots, initial attempt, `retry_of=null`.

| Run | IBM job ID | Submitted | Completion observed |
|---:|---|---|---|
| 1 | `db21e9e8v0ts73c26olg` | 2026-10-05 21:31:16 | 2026-10-05 21:32:37 |
| 2 | `db21e9m8v0ts73c26on0` | 2026-10-05 21:31:17 | 2026-10-05 21:32:38 |
| 3 | `db21e9vr11fs73964770` | 2026-10-05 21:31:19 | 2026-10-05 21:32:39 |
| 4 | `db21ea7r11fs7396477g` | 2026-10-05 21:31:20 | 2026-10-05 21:32:59 |
| 5 | `db21eae8v0ts73c26oq0` | 2026-10-05 21:31:20 | 2026-10-05 21:33:00 |
| 6 | `db21eak7f06c73ap75n0` | 2026-10-05 21:31:21 | 2026-10-05 21:33:49 |
| 7 | `db21eas7f06c73ap75og` | 2026-10-05 21:31:22 | 2026-10-05 21:33:50 |
| 8 | `db21eb7r11fs7396479g` | 2026-10-05 21:31:23 | 2026-10-05 21:33:51 |
| 9 | `db21ebe8v0ts73c26osg` | 2026-10-05 21:31:24 | 2026-10-05 21:33:51 |
| 10 | `db21ebm8v0ts73c26ot0` | 2026-10-05 21:31:25 | 2026-10-05 21:33:52 |
| 11 | `db21ebs2ljfc73d3rn20` | 2026-10-05 21:31:26 | 2026-10-05 21:33:53 |
| 12 | `db21ec68v0ts73c26oug` | 2026-10-05 21:31:27 | 2026-10-05 21:33:53 |

Raw manifest canonical digest: `772477842ba706a51cd1e3ed8adb2b14818fc721e2e7f3ff4462bff15d36cef4`. Result payload canonical digest: `962c23307324295428b54880af46e21b975feccef9a396fc1c47ce9de4b0b12f`. Per-job payload canonical digest: `769dbb6120eb4baadf2e8a452f456d981595f57e919768f059f9ba72f4112b5a`. The raw package includes preflight, submission log, manifest, and all 12 provider result files. No raw or scientific payload was changed during adoption preparation.

## Observed result and uncertainty

Pooled canonical `(00,01,10,11,decode_error)=(264,2135,558,115,0)`. Feasible count 2,957. `P(feasible)=2957/3072=0.962565` (Wilson 95% `[0.955254,0.968721]`); `P(optimum)=P(improving)=2135/3072=0.694987` (`[0.678471,0.711016]`); `P(leakage)=115/3072=0.037435` (`[0.031279,0.044746]`); `P(decode_error)=0`. Feasible conditional objective `4307/2957=1.456544`, with 12-cluster, 10,000-resample bootstrap 95% interval `[1.406556,1.511484]`, seed `2026100701`. Best feasible objective 1; gap 0.

Run-level optimum proportion: mean `0.694987`, median `0.710938`, sample SD `0.051647`, range `[0.601562,0.753906]`, Student-t 95% interval `[0.662172,0.727802]`.

| Measure | Uniform feasible | IDEAL_STATEVECTOR | IDEAL_SHOTS | NOISE_MODEL | REAL_QPU |
|---|---:|---:|---:|---:|---:|
| P(optimum) | 0.333333 | 0.617851 | 0.633789 | 0.525065 | **0.694987** |
| P(feasible) | 1.000000 | 1.000000 | 1.000000 | 0.964518 | **0.962565** |
| P(leakage) | 0 | 0 | 0 | 0.035482 | **0.037435** |
| E[f \| F] | 7/3 ≈ 2.333333 | 1.577411 | 1.556315 | 1.776915 | **4307/2957 ≈ 1.456544** |

The upstream values come from the accepted Parameter Lock, IDEAL_SHOTS and NOISE_MODEL payloads and the uniform feasible definition. REAL_QPU optimum enrichment over uniform feasible is `2.084961×`, absolute difference `+0.361654`. Optimum differences are `+0.077136` vs IDEAL_STATEVECTOR, `+0.061198` vs IDEAL_SHOTS, and `+0.169922` vs NOISE_MODEL. Noise-model leakage is `0.035482`; observed hardware leakage is `0.037435` (difference `+0.001953`). The pre-frozen exploratory criterion passes: pooled Wilson lower `0.678471 > 1/3` and run-level t lower `0.662172 > 1/3`.

## Interpretation and next gate

The pre-frozen M1 optimization signal persisted on physical IBM hardware. This is one small reference instance and one frozen hardware campaign. The observed ordering does not establish that hardware is intrinsically better than ideal simulation. The signal is exploratory, not an evidence validity threshold, quantum advantage, speedup, classical superiority, or production usefulness. **Quantum Advantage Claim = NONE.** Hardware evidence class: **REAL_QPU**.

Offline replay of the retained evidence reproduced the 12 per-job vectors, pooled result, uncertainty and comparisons. **Next Gate = M1 MILESTONE CLOSURE REVIEW. M1 = IN_PROGRESS.**

Execution-time account provenance: Open Plan; 12 provider charge records total 24 seconds. Preflight observed 600 seconds remaining. **576 seconds is derived as 600 − 24**, not independently observed after execution; no post-campaign account snapshot is retained. These figures are not scientific metrics or guarantees of future quota.
