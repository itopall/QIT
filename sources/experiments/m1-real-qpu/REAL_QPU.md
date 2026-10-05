# QIT — M1 REAL_QPU Primary Hardware Execution Report

- **Record Status:** ACCEPTED / CANONICAL REAL_QPU EVIDENCE
- **Protocol:** `m1-benchmark-protocol/1.0.0`
- **Execution Authorization:** Human operator explicitly authorized execution on 2026-10-06
- **Canonical Git HEAD:** `0b2313636eeb0654be969aad6945223944bb7041`
- **Execution Config Digest:** `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2` (`real_qpu_execution_config.json`)
- **Backend Snapshot Digest:** `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be` (`backend_readiness_snapshot.json`)
- **Raw Manifest Canonical Digest:** `772477842ba706a51cd1e3ed8adb2b14818fc721e2e7f3ff4462bff15d36cef4` (`raw/manifest.json`)
- **Result Payload Canonical Digest:** `962c23307324295428b54880af46e21b975feccef9a396fc1c47ce9de4b0b12f` (`real_qpu_result.json`)
- **Per-Job Payload Canonical Digest:** `769dbb6120eb4baadf2e8a452f456d981595f57e919768f059f9ba72f4112b5a` (`per_job_results.json`)
- **Execution Status:** `CAMPAIGN_COMPLETED` (12/12 primary jobs completed, 3,072 observations)

---

## 1. Executive Summary

This report documents the physical execution of the canonical QIT M1 milestone campaign on IBM quantum hardware (`REAL_QPU`). Following explicit human operator authorization, the frozen 12×256-shot campaign was executed on the 156-qubit Heron r2 processor `ibm_fez` using `qiskit_ibm_runtime.SamplerV2` in `job_mode`.

All 12 independent jobs completed on attempt 1 with zero technical failures, zero retries, and zero shot loss, producing exactly 3,072 valid hardware observations. Raw physical counts were extracted, converted directly to canonical scientific bit order ($c_1c_0 \equiv b_1b_0$), and verified via independent validation (`one_item_validator_v1`) without Qiskit runtime dependencies.

### Key Observed Metrics
- **Total Completed Hardware Shots:** 3,072 across 12 independent jobs (256 shots/job)
- **Feasible Sample Proportion:** $P(\text{feasible}) = 0.962565$ (Wilson 95%: $[0.955254, 0.968721]$)
- **Optimum Sample Proportion:** $P(\text{optimum}) = 0.694987$ (Wilson 95%: $[0.678471, 0.711016]$)
- **Leakage (Hard-Infeasible 11):** $P(\text{leakage}) = 0.037435$ (Wilson 95%: $[0.031279, 0.044746]$)
- **Feasible Conditional Objective:** $E[f \mid \mathcal{F}] = 1.456544$ cost points (Bootstrap 95%: $[1.406556, 1.511484]$)
- **Run-Level Variability:** Sample SD $= 0.051647$; Student-$t$ 95% interval: $[0.662172, 0.727802]$
- **Exploratory Optimization Signal:** **PASS** (both Wilson lower bound $0.678471$ and $t$ lower bound $0.662172$ exceed $1/3$)

---

## 2. Canonical Start Verification

Prior to any job submission, repository state and canonical bindings were strictly verified:
- **Repository:** `/home/vest/QIT`
- **Branch:** `main`
- **Local HEAD:** `0b2313636eeb0654be969aad6945223944bb7041`
- **origin/main:** `0b2313636eeb0654be969aad6945223944bb7041`
- **remote main:** `0b2313636eeb0654be969aad6945223944bb7041`
- **Worktree:** Clean; zero unpushed commits.

### Upstream Evidence Integrity
- Parameter Lock: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25` (**PASS**)
- TRANSPILED_RESOURCE: `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4` (**PASS**)
- Target QASM SHA-256: `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564` (**PASS**)
- IDEAL_SHOTS Result Payload: `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1` (**PASS**)
- NOISE_MODEL Freeze Config: `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4` (**PASS**)
- NOISE_MODEL Result Payload: `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54` (**PASS**)
- Benchmark Protocol SHA-256: `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884` (**PASS**)
- Benchmark Config: `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16` (**PASS**)

---

## 3. Final Live Preflight

Immediately prior to job submission, read-only preflight verification was conducted:
- **Timestamp:** `2026-10-05T21:31:12Z`
- **Target Backend:** `ibm_fez` (version 1.3.37, Heron r2, 156 qubits)
- **Status:** `active` (`operational = True`)
- **Active Physical Qubits:** Qubits 0 and 1 non-faulty; coupling `cz(0,1)` and `cz(1,0)` operational.
- **Circuit Compatibility:** Exact frozen circuit passed `validate_isa_circuits` and `backend.check_faulty`.
- **Account Quota:** Open Plan; limit reached = `False`; remaining = 600s / 600s.
- **Queue State:** 2 pending jobs observed at preflight.

---

## 4. Hardware Campaign Execution

The primary campaign was submitted under strict frozen execution options:
- **Runtime Primitive:** `qiskit_ibm_runtime.SamplerV2`
- **Execution Mode:** `job_mode`
- **PUB:** `(circuit, None, 256)`
- **Twirling:** Explicitly disabled (`enable_gates = False`, `enable_measure = False`)
- **Dynamical Decoupling:** Explicitly disabled (`enable = False`)
- **Mitigation / Resilience:** None (raw unmitigated sampling)
- **Post-Selection / Repair:** None
- **Hardware RNG:** `uncontrolled`

All 12 independent jobs were submitted sequentially between `21:31:16Z` and `21:31:27Z`. The retained completion observations span `21:32:37Z` to `21:33:53Z` (distinct from provider execution timestamps).

---

## 5. Job Provenance Record

| Run Index | IBM Job ID | Submission (UTC) | Completion (UTC) | Status | Shots | Retry Of |
|:---:|---|---|---|:---:|:---:|:---:|
| 1 | `db21e9e8v0ts73c26olg` | 2026-10-05T21:31:16Z | 2026-10-05T21:32:37Z | DONE | 256 | None |
| 2 | `db21e9m8v0ts73c26on0` | 2026-10-05T21:31:17Z | 2026-10-05T21:32:38Z | DONE | 256 | None |
| 3 | `db21e9vr11fs73964770` | 2026-10-05T21:31:19Z | 2026-10-05T21:32:39Z | DONE | 256 | None |
| 4 | `db21ea7r11fs7396477g` | 2026-10-05T21:31:20Z | 2026-10-05T21:32:59Z | DONE | 256 | None |
| 5 | `db21eae8v0ts73c26oq0` | 2026-10-05T21:31:20Z | 2026-10-05T21:33:00Z | DONE | 256 | None |
| 6 | `db21eak7f06c73ap75n0` | 2026-10-05T21:31:21Z | 2026-10-05T21:33:49Z | DONE | 256 | None |
| 7 | `db21eas7f06c73ap75og` | 2026-10-05T21:31:22Z | 2026-10-05T21:33:50Z | DONE | 256 | None |
| 8 | `db21eb7r11fs7396479g` | 2026-10-05T21:31:23Z | 2026-10-05T21:33:51Z | DONE | 256 | None |
| 9 | `db21ebe8v0ts73c26osg` | 2026-10-05T21:31:24Z | 2026-10-05T21:33:51Z | DONE | 256 | None |
| 10 | `db21ebm8v0ts73c26ot0` | 2026-10-05T21:31:25Z | 2026-10-05T21:33:52Z | DONE | 256 | None |
| 11 | `db21ebs2ljfc73d3rn20` | 2026-10-05T21:31:26Z | 2026-10-05T21:33:53Z | DONE | 256 | None |
| 12 | `db21ec68v0ts73c26oug` | 2026-10-05T21:31:27Z | 2026-10-05T21:33:53Z | DONE | 256 | None |

All 12 runs completed on the initial attempt; zero technical retries were triggered.

The raw records retain the full timestamp precision, provider metadata, and per-job usage. The twelve provider `qpu_charge_time_seconds` values sum to 24 seconds. Preflight observed 600 seconds remaining; **576 seconds is derived as 600 − 24**, not independently observed after execution. No separate post-campaign account snapshot is retained. Open Plan and quota figures are account provenance, not scientific metrics or future availability guarantees.

---

## 6. Per-Job Results Breakdown

Canonical bit order: $b_1b_0$. Unique optimum: `01` ($f^* = 1$). Incumbent: `10` ($f = 2$). Baseline: `00` ($f = 4$). Infeasible: `11`.

| Run | $n_{00}$ | $n_{01}$ (opt) | $n_{10}$ | $n_{11}$ (leak) | $n_e$ | $P(\text{opt})$ | $P(\text{feas})$ | $P(\text{leak})$ | $E[f \mid \mathcal{F}]$ |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 1 | 31 | 163 | 51 | 11 | 0 | 0.636719 | 0.957031 | 0.042969 | 1.587755 |
| 2 | 23 | 176 | 48 | 9 | 0 | 0.687500 | 0.964844 | 0.035156 | 1.473684 |
| 3 | 19 | 182 | 42 | 13 | 0 | 0.710938 | 0.949219 | 0.050781 | 1.407407 |
| 4 | 35 | 154 | 55 | 12 | 0 | 0.601562 | 0.953125 | 0.046875 | 1.655738 |
| 5 | 22 | 162 | 55 | 17 | 0 | 0.632812 | 0.933594 | 0.066406 | 1.506276 |
| 6 | 15 | 192 | 32 | 17 | 0 | 0.750000 | 0.933594 | 0.066406 | 1.322176 |
| 7 | 17 | 193 | 41 | 5 | 0 | 0.753906 | 0.980469 | 0.019531 | 1.366534 |
| 8 | 15 | 186 | 48 | 7 | 0 | 0.726562 | 0.972656 | 0.027344 | 1.373494 |
| 9 | 20 | 185 | 45 | 6 | 0 | 0.722656 | 0.976562 | 0.023438 | 1.420000 |
| 10 | 18 | 182 | 45 | 11 | 0 | 0.710938 | 0.957031 | 0.042969 | 1.404082 |
| 11 | 24 | 168 | 60 | 4 | 0 | 0.656250 | 0.984375 | 0.015625 | 1.523810 |
| 12 | 25 | 192 | 36 | 3 | 0 | 0.753906 | 0.988281 | 0.011719 | 1.438735 |
| **Total** | **264** | **2135** | **558** | **115** | **0** | **0.694987** | **0.962565** | **0.037435** | **1.456544** |

---

## 7. Uncertainty and Variability

- **Wilson 95% Confidence Intervals:**
  - $P(\text{optimum}) = 0.694987 \implies [0.678471, 0.711016]$
  - $P(\text{feasible}) = 0.962565 \implies [0.955254, 0.968721]$
  - $P(\text{leakage}) = 0.037435 \implies [0.031279, 0.044746]$
- **Run-Level Statistics for $P(\text{optimum})$:**
  - Sample Mean: $0.694987$
  - Sample Standard Deviation ($\text{ddof} = 1$): $0.051647$
  - Median: $0.710938$
  - Range: $[\min = 0.601562, \max = 0.753906]$
  - Student-$t$ 95% Confidence Interval ($\text{df} = 11$): $[0.662172, 0.727802]$
- **Feasible Conditional Objective Bootstrap:**
  - 10,000 resamples of the 12 count vectors with replacement (seed `2026100701`).
  - 95% Percentile Interval for $E[f \mid \mathcal{F}]$: $[1.406556, 1.511484]$ cost points.

---

## 8. Scientific Comparisons Across Evidence Classes

| Metric | Uniform Feasible | IDEAL_STATEVECTOR | IDEAL_SHOTS | NOISE_MODEL | **REAL_QPU (Observed)** |
|---|:---:|:---:|:---:|:---:|:---:|
| $P(\text{optimum})$ | $0.333333$ | $0.617851$ | $0.633789$ | $0.525065$ | **0.694987** |
| $P(\text{feasible})$ | $1.000000$ | $1.000000$ | $1.000000$ | $0.964518$ | **0.962565** |
| $P(\text{leakage})$ | $0.000000$ | $0.000000$ | $0.000000$ | $0.035482$ | **0.037435** |
| $E[f \mid \mathcal{F}]$ | $7/3 \approx 2.333333$ | $1.577411$ | $1.556315$ | $1.776915$ | **$4307/2957 \approx 1.456544$** |
| Best Feasible Gap | — | 0 | 0 | 0 | **0** |

### Observations:
1. **Vs. Uniform Feasible Baseline:**
   $P(\text{optimum})$ on hardware ($0.694987$) is enriched by $+0.361654$ ($2.085\times$) over random feasible guessing ($1/3$). Expected objective is improved by $-0.876790$ cost points.
2. **Vs. Noise Model Prediction:**
   The measured hardware leakage rate ($0.037435$) matches the frozen noise model prediction ($0.035482$) within $+0.001953$ ($0.20\%$). The overall feasibility rate ($0.962565$) matches the predicted $0.964518$ within $-0.001953$ ($0.20\%$). The observed physical optimum rate ($0.694987$) exceeded the conservative classical density-matrix noise model prediction ($0.525065$).
3. **Vs. Ideal Simulation:**
   Measured hardware $P(\text{optimum})$ exceeded ideal noiseless statevector ($0.617851$) by $+0.077136$ and ideal shots ($0.633789$) by $+0.061198$, showing that coherent phase constructive interference for the optimum state $01$ persisted robustly through physical Heron r2 execution.

---

## 9. Exploratory Optimization Signal

- **Pooled Wilson 95% Lower Bound:** $0.678471 > 1/3$ (**PASS**)
- **Run-Level Student-$t$ 95% Lower Bound:** $0.662172 > 1/3$ (**PASS**)
- **Exploratory Signal Disposition:** **PASS**

*Scientific Boundary:* This signal satisfies the pre-frozen benchmark criteria for enrichment. It is strictly an exploratory signal and does **NOT** establish quantum advantage or algorithmic superiority over classical optimization.

---

## 10. Claim Boundaries

The experimental evidence establishes:
- Authentic execution of the locked M1 instance on Heron r2 quantum hardware (`ibm_fez`).
- Feasibility retention of $96.26\%$ and leakage of $3.74\%$.
- Optimum solution enrichment to $69.50\%$.

The experimental evidence does **NOT** establish:
- Quantum advantage
- Quantum speedup
- Algorithmic superiority over classical solvers
- Production usefulness

Quantum advantage claim remains strictly **NONE**.

---

## 11. Immutability and Artifact Retention

- All raw provider responses are stored under `sources/experiments/m1-real-qpu/raw/`.
- Per-job and aggregate results are verifiable via deterministic replay:
  `python3 sources/experiments/m1-real-qpu/analyze.py`
- All accepted upstream evidence files remain strictly untouched.
