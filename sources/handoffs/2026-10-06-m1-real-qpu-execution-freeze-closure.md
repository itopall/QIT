# Handoff — M1 REAL_QPU Readiness & Execution Freeze Closure

**Date:** 2026-10-06
**Canonical Adoption Start HEAD:** `6237c55f519f8a34f29a170379fb8e189b19ba55`
**Evidence Class:** `REAL_QPU` readiness & pre-execution freeze accepted by main orchestration
**Durable Decision:** `../decisions/DEC-0010-m1-real-qpu-execution-freeze.md`
**Candidate Package:** `../experiments/m1-real-qpu/`
**Execution Status:** **`NOT_STARTED`**
**Execution Authorization:** **`NOT AUTHORIZED`** (submission blocked pending explicit human operator authorization)

---

## 1. Executive Context for Execution Agent

This handoff is a self-contained operational specification for the agent tasked with physical hardware execution of the QIT M1 milestone. It transfers all necessary parameters, digests, policies, and boundaries without requiring conversation history.

**CRITICAL MANDATE:**
Execution has **NOT** occurred. Submission to IBM QPU hardware requires **explicit human operator authorization** (`AGENTS.md`). No job may be submitted, no test/probe job run, and no hardware shots consumed without explicit human approval.

---

## 2. Canonical Source Head and Upstream Evidence Digests

The execution agent must verify that the worktree builds on canonical git HEAD `6237c55f519f8a34f29a170379fb8e189b19ba55` and preserves all accepted upstream evidence:

| Artifact / Milestone Gate | Authoritative File | Expected SHA-256 / Canonical Digest |
|---|---|---|
| Benchmark Protocol | `QIT_M1_BENCHMARK_PROTOCOL.md` | `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884` |
| Benchmark Config | `QIT_M1_BENCHMARK_CONFIG.json` | `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16` |
| Reference Instance Spec | `QIT_M1_REFERENCE_INSTANCE_SPEC.md` | `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` |
| Parameter Lock | `experiments/m1-parameter-lock/parameter_lock.json` | `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25` |
| TRANSPILED_RESOURCE | `experiments/m1-transpiled-resource/transpiled_resource.json` | `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4` |
| Target-Transpiled QASM | `experiments/m1-transpiled-resource/transpiled_circuit.qasm` | `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564` |
| IDEAL_SHOTS Result | `experiments/m1-ideal-shots/ideal_shots.json` (payload) | `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1` |
| NOISE_MODEL Freeze Config | `experiments/m1-noise-model/noise_model_config.json` | `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4` |
| NOISE_MODEL Result | `experiments/m1-noise-model/noise_model_result.json` (payload) | `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54` |

---

## 3. Accepted Readiness Digests

- **Backend Readiness Snapshot:** `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be` (`sources/experiments/m1-real-qpu/backend_readiness_snapshot.json`)
- **REAL_QPU Execution Config:** `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2` (`sources/experiments/m1-real-qpu/real_qpu_execution_config.json`)

Both files must be verified with canonical JSON serialization (`qit-m1-benchmark-json-v1`) before any execution activity.

---

## 4. Frozen Target Backend

- **Backend Name:** `ibm_fez`
- **Architecture:** Heron revision 2 (156 physical qubits)
- **Active Physical Qubits:** 0 and 1
- **Live Readiness State (at 2026-10-05T21:05:00Z):**
  - Operational: `True` (`active`)
  - Target edges `cz(0, 1)` and `cz(1, 0)`: operational
  - Circuit ISA validation: `PASS`
  - Faulty qubit check: `PASS`
- **Target Continuity:** Strict adherence to `ibm_fez`. No backend shopping, queue shopping, or calibration hunting across alternatives is permitted.

---

## 5. Frozen Physical Circuit and Mapping

- **Circuit File:** `sources/experiments/m1-transpiled-resource/transpiled_circuit.qasm` (SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`).
- **Retranspilation:** **STRICTLY PROHIBITED.** The circuit passes live ISA validation and must be submitted exactly as saved.
- **Circuit Profile:** 156 qubits, 2 clbits, 14 CZ, 32 SX, 44 RZ, 1 X, 2 measurements, measured depth 69.
- **Physical Mapping:**
  - Logical $q_0 \leftrightarrow x_B \mapsto \text{physical } 0 \to c[0]$
  - Logical $q_1 \leftrightarrow x_A \mapsto \text{physical } 1 \to c[1]$
- **Bit Ordering & Codewords:**
  - Canonical bit order: $b_1 b_0$ (left $b_1 \leftrightarrow x_A$, right $b_0 \leftrightarrow x_B$)
  - Provider measurement register: $c_1 c_0 \equiv b_1 b_0$
  - Unique optimum: `01` ($f^* = 1$ cost point)
  - Incumbent: `10` ($f = 2$ cost points)
  - Hard-infeasible: `11` ($x_A + x_B = 2 > 1$)
- **No Layout Shopping:** Active physical qubits are frozen to `{0, 1}`. No dynamic layout search or qubit relocation is permitted.

---

## 6. Campaign Specification and Execution Settings

- **Primitive:** `qiskit_ibm_runtime.SamplerV2`
- **Execution Mode:** `job_mode`
- **Campaign Volume:** Exactly 12 independent jobs × 256 shots/job = 3,072 total requested hardware shots.
- **PUB Definition:** `(circuit, None, 256)`
- **Twirling:**
  - `twirling={"enable_gates": False, "enable_measure": False}` (explicitly disabled)
- **Dynamical Decoupling:**
  - `dynamical_decoupling={"enable": False}` (explicitly disabled)
- **Resilience / Error Mitigation:** None (raw unmitigated sampling).
- **Post-Selection / Error Repair:** None.
- **Hardware RNG:** `uncontrolled` / `hardware_rng_uncontrolled`. No deterministic hardware seed exists.

---

## 7. Failure, Retry, and Retention Contract

- **Successful 256-Shot Job:** Always retained permanently in the campaign. Never discarded or replaced due to unfavorable solution quality, high error rates, or unexpected counts.
- **Technical Failures (Network, HTTP timeout, service 5xx, queue cancellation):**
  - Technical retry permitted under the frozen campaign contract.
  - Complete error details, HTTP status, and failed job ID must be retained in provenance.
  - Replacement job must explicitly record `retry_of = <failed_job_id>`.
- **Partial Jobs (< 256 completed shots):**
  - Marked `INVALID` for the primary campaign due to incomplete shots.
  - No silent top-up is permitted.
  - Data preserved in quarantine/auxiliary provenance.
- **No Result-Based Retries:** Retries based on observed bit frequencies or objective values are strictly forbidden.

---

## 8. Decoding Contract and Validation

- **Mapping Function:** `counts_key_to_canonical(raw_key, register_order="c1c0")` maps provider `c1c0` directly to canonical `b1b0`.
- **Reversed-Order Rejection:** Reversed register manifests (`c0c1`) are rejected with `ValueError("INVALID_BIT_ORDER")`.
- **Independent Validation:** Each observed bitstring is evaluated using `candidate_validation.decode_and_validate` and `linear_int_v1` without Qiskit runtime dependencies.
- **Immutable Optimum:** Unique optimum remains `01`. Post-result reinterpretation of bit ordering is prohibited.

---

## 9. Metrics and Statistical Comparisons

- **Counts & Rates:** $N = \sum n_b + n_e = 256$ per job, 3,072 pooled. $P(\text{feasible})$, $P(\text{improving}) = P(\text{optimum})$, $P(\text{leakage})$, $P(\text{decode\_error})$.
- **Objective Metrics:** Feasible conditional objective $E[f \mid \mathcal{F}] = (4n_{00} + 1n_{01} + 2n_{10}) / n_F$, best feasible objective, and best gap.
- **Uncertainty:** Wilson 95% score intervals ($z = 1.9599639845$); run-level sample SD ($\text{ddof} = 1$); Student-$t$ 95% interval ($\text{df} = 11$); 10,000-resample cluster bootstrap across the 12 count vectors for $E[f \mid \mathcal{F}]$ (seed `2026100701`).
- **Baselines for Comparison:**
  - `IDEAL_STATEVECTOR` ($P_{\text{opt}} \approx 0.617851$, $E[f \mid \mathcal{F}] \approx 1.577411$)
  - `IDEAL_SHOTS` ($P_{\text{opt}} = 0.633789$, counts `(292, 1947, 833, 0)`)
  - `NOISE_MODEL` ($P_{\text{opt}} = 0.525065$, counts `(476, 1613, 874, 109)`)
  - Uniform-feasible baseline ($P_{\text{opt}} = 1/3$, $P_{\text{feasible}} = 1$, $E[f \mid \mathcal{F}] = 7/3$)
- **Exploratory Optimization Signal:** Pooled Wilson lower bound $> 1/3$ and run-level $t$ lower bound $> 1/3$. This is an exploratory signal criterion, **not** a validity requirement or quantum advantage claim. A technically compliant run remains valid evidence even if the signal is not achieved.

---

## 10. Provenance Requirements

Execution output must record complete, audit-grade provenance:
- Required fields: backend name and version, calibration timestamp, target circuit digest, requested/completed shots, submission/start/completion timestamps, raw provider result dictionary, raw counts, canonical counts, job IDs, retry links (`retry_of`), status transitions, runtime options, and environment package versions.
- **Credentials Governance:** API tokens, secrets, credentials, and full instance CRNs must **never** appear in logs, provenance JSON, or git artifacts.

---

## 11. Readiness-Time Quota Observation

- Plan observed at readiness: Open Plan (600 seconds monthly allocation).
- Consumed observed: 0 seconds.
- Remaining observed: 600 seconds.
- Limit reached observed: `False`.
- **Policy:** This is a **readiness-time account/quota observation**, not a permanent guarantee or claim of guaranteed zero financial cost. Actual execution availability and account policy must be rechecked immediately prior to submission.

---

## 12. Execution Status

**`execution_status = NOT_STARTED`**
M1 milestone remains **`IN_PROGRESS`**.
Quantum advantage claim: **`NONE`**.
