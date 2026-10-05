# M1 REAL_QPU result closure handoff — 2026-10-06

## Status and immediate gate

The 12-job physical campaign on `ibm_fez` has completed and received **ACCEPT** in main-orchestration scientific review. The canonical adoption candidate was also accepted; `DEC-0011-m1-real-qpu.md` records the completed result. **REAL_QPU = ACCEPTED/CANONICAL. M1 = IN_PROGRESS. Quantum Advantage Claim = NONE. Next Gate = M1 MILESTONE CLOSURE REVIEW.** No further QPU execution is authorized by this handoff.

Canonical parent: `main` at `0b2313636eeb0654be969aad6945223944bb7041`. The earlier DEC-0010 and `2026-10-06-m1-real-qpu-execution-freeze-closure.md` describe the pre-execution freeze; this handoff records the later completed execution.

## Frozen identity and campaign

- Backend: `ibm_fez` (Heron r2); backend readiness snapshot canonical digest `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be`.
- Execution config canonical digest `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2`; saved target QASM SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`.
- `qiskit_ibm_runtime.SamplerV2`, `job_mode`, 12 independent primary jobs × 256 completed shots = 3,072 valid observations; zero probes, exploratory jobs, technical retries, or exclusions.
- q0 → physical 0 → c0; q1 → physical 1 → c1; provider `c₁c₀ ≡ b₁b₀`. `01` optimum f=1, `10` incumbent f=2, `00` feasible f=4, `11` hard-infeasible.
- No retranspilation, retuning, backend/calibration/layout shopping, twirling, dynamical decoupling, mitigation, post-selection, or error repair.

IBM job IDs in run order (full UTC submission/completion timestamps and provider metadata are in `../experiments/m1-real-qpu/raw/`):

1. `db21e9e8v0ts73c26olg`
2. `db21e9m8v0ts73c26on0`
3. `db21e9vr11fs73964770`
4. `db21ea7r11fs7396477g`
5. `db21eae8v0ts73c26oq0`
6. `db21eak7f06c73ap75n0`
7. `db21eas7f06c73ap75og`
8. `db21eb7r11fs7396479g`
9. `db21ebe8v0ts73c26osg`
10. `db21ebm8v0ts73c26ot0`
11. `db21ebs2ljfc73d3rn20`
12. `db21ec68v0ts73c26oug`

## Evidence and measurements

Raw package: preflight, submission log, 12 individual provider results, and manifest. Raw manifest canonical digest `772477842ba706a51cd1e3ed8adb2b14818fc721e2e7f3ff4462bff15d36cef4`. Result payload canonical digest `962c23307324295428b54880af46e21b975feccef9a396fc1c47ce9de4b0b12f`; per-job payload canonical digest `769dbb6120eb4baadf2e8a452f456d981595f57e919768f059f9ba72f4112b5a`. Raw records and scientific payloads are immutable. Offline reproduction: `python3 sources/experiments/m1-real-qpu/analyze.py` from repository root; the retained evidence can also be decoded independently without provider access. Hardware sampling itself is stochastic.

Pooled `(00,01,10,11,decode_error)=(264,2135,558,115,0)`; feasible `2957/3072`. `P(feasible)=0.962565` (Wilson 95% `[0.955254,0.968721]`), `P(optimum)=P(improving)=0.694987` (`[0.678471,0.711016]`), `P(leakage)=0.037435` (`[0.031279,0.044746]`), decode error 0. Feasible conditional objective `4307/2957≈1.456544`; cluster bootstrap 95% `[1.406556,1.511484]` (12 job clusters, 10,000 draws, seed `2026100701`). Best feasible objective 1, gap 0. Run-level optimum mean `0.694987`, median `0.710938`, sample SD `0.051647`, range `[0.601562,0.753906]`, Student-t 95% `[0.662172,0.727802]`.

| Evidence class | P(optimum) | E[f \| F] |
|---|---:|---:|
| Uniform feasible | 1/3 | 7/3 ≈ 2.333333 |
| IDEAL_STATEVECTOR | 0.617851 | 1.577411 |
| IDEAL_SHOTS | 0.633789 | 1.556315 |
| NOISE_MODEL | 0.525065 | 1.776915 |
| REAL_QPU | **0.694987** | **1.456544** |

REAL_QPU optimum enrichment vs uniform feasible: `2.084961×`, difference `+0.361654`. Differences vs IDEAL_STATEVECTOR `+0.077136`, IDEAL_SHOTS `+0.061198`, NOISE_MODEL `+0.169922`. NOISE_MODEL leakage `0.035482` vs REAL_QPU `0.037435` (difference `+0.001953`). Exploratory Optimization Signal **PASS** because pooled Wilson lower `0.678471 > 1/3` and run-level t lower `0.662172 > 1/3`. This is exploratory only; it is not a validity threshold or quantum advantage, speedup, classical-superiority, or production-usefulness evidence. The observed ordering on this one small instance and one campaign does not generalize to hardware being intrinsically better than ideal simulation.

Open Plan execution-time account provenance: 24 seconds of provider QPU charge across 12 jobs; preflight observed 600 seconds remaining. **576 seconds is derived as 600 − 24**, not independently observed after execution; no post-campaign account snapshot is retained. This is not a scientific metric or permanent quota guarantee.

## Files to review and next gate

Review `../experiments/m1-real-qpu/REAL_QPU.md`, the raw package, result JSON files, `../decisions/DEC-0011-m1-real-qpu.md`, and the canonical `PROJECT_STATE.md`, `README.md`, and quantum-core/benchmark states. The report's comparison table and runs 6–12 completion times were corrected from retained raw evidence without altering result payloads. Main orchestration next conducts a separate milestone-level M1 closure review. Do not mark M1 complete as part of this handoff.
