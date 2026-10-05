# QIT — M1 REAL_QPU Readiness & Execution Freeze Report

**Record Status:** ACCEPTED by main orchestration review; canonical adoption prepared for final review
**Protocol:** `m1-benchmark-protocol/1.0.0`
**Date:** 2026-10-05 / 2026-10-06
**Canonical Git HEAD:** `6237c55f519f8a34f29a170379fb8e189b19ba55`
**Execution Config Canonical Digest:** `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2` (`real_qpu_execution_config.json`)
**Backend Snapshot Canonical Digest:** `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be` (`backend_readiness_snapshot.json`)
**Technical Readiness:** `READY_FOR_REAL_QPU_FREEZE`
**Execution Authorization:** `NOT AUTHORIZED`
**Execution Status:** `NOT_STARTED`
**Disposition:** `ACCEPT` (Readiness & Pre-Execution Freeze)

---

## 1. Executive Summary

This readiness and pre-execution freeze package defines the complete, deterministic hardware execution contract for the future physical quantum processor run of the M1 benchmark milestone (`REAL_QPU`).

**Scope & Governance Boundary:**
- This task is strictly a **READINESS + PRE-EXECUTION FREEZE** task.
- **NO quantum jobs were submitted.**
- **ZERO hardware shots were consumed.**
- **ZERO paid Runtime quota was consumed.**
- Future execution is strictly subject to human operator authorization following review and canonical adoption.

All upstream accepted evidence dependencies, the exact target-transpiled physical circuit, live backend capabilities, execution interfaces, mapping, decoding contracts, metrics, failure/retry policies, and provenance requirements have been audited and verified. The candidate package is ready for main orchestration freeze review.

---

## 2. Canonical Start Verification

- **Repository Path:** `/home/vest/QIT`
- **Branch:** `main`
- **Local HEAD:** `6237c55f519f8a34f29a170379fb8e189b19ba55`
- **origin/main:** `6237c55f519f8a34f29a170379fb8e189b19ba55`
- **remote main:** `6237c55f519f8a34f29a170379fb8e189b19ba55`
- **Worktree:** Clean, 0 uncommitted changes at task start, 0 unpushed commits.

---

## 3. Upstream Accepted Evidence Chain

The complete upstream chain was verified against canonical file contents using canonical JSON serialization (`qit-m1-benchmark-json-v1`) and SHA-256 byte hashing:

| Artifact / Gate | Expected SHA-256 / Canonical Digest | Verified | Authoritative File |
|---|---|:---:|---|
| Reference Instance | `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` | PASS | `sources/QIT_M1_REFERENCE_INSTANCE_SPEC.md` |
| Benchmark Protocol | `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884` | PASS | `sources/QIT_M1_BENCHMARK_PROTOCOL.md` |
| Benchmark Config | `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16` | PASS | `sources/QIT_M1_BENCHMARK_CONFIG.json` |
| Parameter Lock | `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25` | PASS | `sources/experiments/m1-parameter-lock/parameter_lock.json` |
| TRANSPILED_RESOURCE | `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4` | PASS | `sources/experiments/m1-transpiled-resource/transpiled_resource.json` |
| Target-Transpiled QASM | `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564` | PASS | `sources/experiments/m1-transpiled-resource/transpiled_circuit.qasm` |
| IDEAL_SHOTS Result Payload | `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1` | PASS | `sources/experiments/m1-ideal-shots/ideal_shots.json` |
| NOISE_MODEL Freeze Config | `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4` | PASS | `sources/experiments/m1-noise-model/noise_model_config.json` |
| NOISE_MODEL Result Payload | `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54` | PASS | `sources/experiments/m1-noise-model/noise_model_result.json` |

---

## 4. Evidence-Class Boundary

`REAL_QPU` is maintained as a strictly separate, sovereign evidence class:
- It must not be merged with `IDEAL_STATEVECTOR`, `IDEAL_SHOTS`, `NOISE_MODEL`, or `TRANSPILED_RESOURCE`.
- Prior simulation results serve only as external comparison baselines; they are never represented as physical hardware evidence.
- Physical execution outcomes are reported as observed, without selective reporting or post-selection.

---

## 5. Canonical Requirements vs. Readiness Implementation Choices

### Canonical Requirements (Normative from Protocol & Config)
1. **Sampling Budget:** Exactly 12 independent jobs/runs × 256 completed shots per run = 3,072 total completed shots.
2. **Hardware Seed:** `null` (reason: `hardware_rng_uncontrolled`).
3. **Target Continuity:** Must target accepted physical target `ibm_fez`; no backend-shopping.
4. **Circuit:** Must execute accepted circuit corresponding to QASM SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`.
5. **Physical Mapping:** Logical $q_0 \mapsto \text{physical } 0 \to c[0]$; logical $q_1 \mapsto \text{physical } 1 \to c[1]$.
6. **Bit Order & Optimum:** Canonical bit order $b_1 b_0$; unique optimum $01$ ($f^* = 1$); incumbent $10$ ($f = 2$); hard-infeasible $11$.
7. **Decoding & Validation:** Independent validation by `one_item_validator_v1`; independent evaluation by `linear_int_v1`.
8. **Mitigation:** Unmitigated raw physical counts required. No post-selection, no error repair.
9. **Metrics & Statistics:** $P(\text{feasible})$, $P(\text{improving})$, $P(\text{optimum})$, $P(\text{leakage})$, $P(\text{decode\_error})$, expected feasible objective, best feasible objective, 95% Wilson score intervals, repeat variability $t$-interval ($\text{df}=11$), Welch intervals for differences vs simulation, cluster bootstrap for feasible conditional objective.
10. **Failure Retention:** Unfavorable successful jobs must never be discarded or replaced.

### Readiness Implementation Choices (Operational Mechanics)
1. **Execution Interface:** `qiskit_ibm_runtime.SamplerV2` in `job_mode`.
2. **PUB Coercion:** Each job submits a single pub tuple `(circuit, None, 256)`.
3. **Primitive Options:** Explicitly setting `twirling={"enable_gates": False, "enable_measure": False}` and `dynamical_decoupling={"enable": False}` to ensure default IBM runtime behavior does not alter raw physical outputs.
4. **Retry Handling:** Automated retention of technical infrastructure failures (HTTP timeout, job cancellation by provider) while preventing rerun of successful jobs.

---

## 6. Local IBM Execution Environment Readiness

The local execution environment was inspected without executing any QPU jobs:
- **Operating System:** Linux 6.8.0-138-generic x86_64
- **Python Version:** 3.10.12 (GCC 11.4.0)
- **Qiskit Version:** 2.5.2
- **qiskit-ibm-runtime Version:** 0.49.0
- **qiskit-aer Version:** 0.17.2
- **IBM Runtime Service:** Instantiated safely without error.
- **Account Configuration Status:** `configured` (`default-ibm-quantum-platform` in saved accounts, channel `ibm_quantum_platform`, URL `https://cloud.ibm.com`, CRN instance configured).
- **Secrets Governance:** No API keys, tokens, or instance identifiers are printed, stored in files, or committed.

---

## 7. Read-Only Backend Readiness (`ibm_fez`)

A read-only inspection of the canonical target backend `ibm_fez` was performed at observation timestamp **2026-10-05T21:05:00Z**:
- **Backend Identity:** `ibm_fez`
- **Backend Version:** `1.3.37`
- **Operational Status:** `True` (`active`)
- **Number of Physical Qubits:** 156
- **Processor Architecture:** Heron revision 2
- **Supported Basis Gates:** `['cz', 'id', 'rz', 'sx', 'x', 'xslow']`
- **Target Edge Connectivity:** Native CZ is operational in both directions between physical qubits 0 and 1: `cz(0, 1)` and `cz(1, 0)` are active.
- **Qubit Operational Status:** Physical qubits 0 and 1 are non-faulty.
- **Limits:** Max shots = 100,000 (campaign requests 256 per job); max experiments = 300 (campaign uses 1 per job).
- **Queue State:** 1 pending job observed (observational metadata only).
- **Properties Update Timestamp:** `2026-10-05T19:10:26Z`.

---

## 8. Target Continuity

Canonical target continuity preference for `ibm_fez` is strictly maintained. No backend shopping, queue shopping, or calibration comparison across alternative backends (`ibm_kingston`, `ibm_marrakesh`) was performed.

---

## 9. Circuit Readiness & Drift Assessment

The exact accepted target-transpiled circuit artifact (`sources/experiments/m1-transpiled-resource/transpiled_circuit.qasm`, SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`) was evaluated against the live `ibm_fez` interface:
1. **Instruction / Basis Compatibility:** The physical circuit consists exclusively of `{rz, sx, cz, x, measure}`, all of which remain supported on the target qubits.
2. **Addressability:** Physical qubits 0 and 1 remain addressable and non-faulty.
3. **Live ISA Check:** The exact circuit passed `qiskit_ibm_runtime.base_primitive.validate_isa_circuits` against the live `ibm_fez` target.
4. **Backend Faulty Check:** `backend.check_faulty(circuit)` passed with zero faults.
5. **Classical Register Check:** `validate_classical_registers` passed with 2 clbits.
6. **No Retranspilation Required:** The exact saved circuit artifact can be submitted unchanged to `ibm_fez`. Retranspilation is technically unnecessary and scientifically forbidden under target continuity rules.

---

## 10. Frozen Physical Mapping

The physical layout and readout mapping are frozen:
- **Logical $q_0 \leftrightarrow x_B \mapsto$ Physical Qubit 0 $\to$ Classical Bit $c[0]$**
- **Logical $q_1 \leftrightarrow x_A \mapsto$ Physical Qubit 1 $\to$ Classical Bit $c[1]$**
- **Canonical bitstring format:** $b_1 b_0$ (where left character $b_1 \leftrightarrow x_A$, right character $b_0 \leftrightarrow x_B$).
- **Qiskit register format:** $c_1 c_0 \equiv b_1 b_0$.
- No dynamic qubit-pair search, remapping, or layout optimization is permitted.

---

## 11. Proposed Hardware Campaign

| Parameter | Frozen Value |
|---|---|
| Target Backend | `ibm_fez` |
| Runtime Primitive | `qiskit_ibm_runtime.SamplerV2` |
| Execution Mode | `job_mode` (independent jobs) |
| Number of Independent Jobs | 12 |
| Shots per Job | 256 |
| Total Primary Campaign Shots | 3,072 |
| Circuit | `transpiled_circuit.qasm` (SHA-256 `43163973...`) |
| Seed | `null` (`hardware_rng_uncontrolled`) |
| Twirling | Disabled (`enable_gates=False`, `enable_measure=False`) |
| Dynamical Decoupling | Disabled (`enable=False`) |
| Error Mitigation / Resilience | None / Raw counts |
| Post-selection | None |

---

## 12. Failure and Retry Contract

Prior to execution, the handling of operational events is frozen:
- **Successful Job:** Any completed 256-shot job is retained permanently in the campaign regardless of observed solution quality or error rate. Unfavorable results cannot be replaced.
- **Submission Failure:** Recorded in provenance; retry permitted with new job ID linked to failed submission.
- **Queue / Provider Cancellation:** Recorded in provenance; retry permitted with new job ID.
- **Backend / System Error:** Recorded in provenance; retry permitted with new job ID.
- **Timeout:** Recorded in provenance; retry permitted with new job ID.
- **Partial Job (< 256 shots):** Marked `INVALID` / `insufficient_shots` for primary campaign; partial data archived under exploratory quarantine; no silent top-up.

---

## 13. Result Decoding & Independent Validation

- **Conversion Contract:** Raw counts key $c_1 c_0$ is mapped directly to canonical bitstring $b_1 b_0$ via `counts_key_to_canonical(raw_key, register_order="c1c0")`.
- **Reversed-Order Rejection:** An explicit test verifies that any reversed register manifest (`c0c1`) is rejected with `ValueError("INVALID_BIT_ORDER")`.
- **Independent Validation:** Each decoded string is passed to `candidate_validation.decode_and_validate`, which operates without Qiskit dependencies.
- **Evaluator:** Exact linear evaluator computes $f(b_1 b_0) = 4 - 2x_A - 3x_B$.

---

## 14. Metrics and Scientific Comparisons

Frozen analysis contract:
- $N = \sum_b n_b + n_e = 256$ per job, $3,072$ pooled.
- $P(\text{feasible}) = (n_{00} + n_{01} + n_{10}) / N$.
- $P(\text{optimum}) = P(\text{improving}) = n_{01} / N$.
- $P(\text{leakage}) = n_{11} / N$.
- $P(\text{decode\_error}) = n_e / N$.
- Feasible conditional objective: $E[f \mid F] = (4n_{00} + 1n_{01} + 2n_{10}) / n_F$.
- Best feasible objective: $\min \{ f(b) : b \in F, n_b > 0 \}$.
- 95% Wilson score confidence intervals ($z = 1.9599639845$) for all proportions.
- Run-level variability: sample standard deviation ($\text{ddof}=1$) and $t$-confidence interval ($\text{df}=11$).
- Comparison vs `IDEAL_STATEVECTOR`: difference of proportions and QPU run-level $t$-interval.
- Comparison vs `IDEAL_SHOTS` & `NOISE_MODEL`: Welch 95% confidence interval for difference of repeat means.
- Cluster bootstrap (seed `2026100701`, 10,000 resamples) for feasible conditional objective.
- Exploratory optimization signal: Both pooled Wilson and run-level $t$ 95% lower bounds for $P(\text{optimum})$ exceed $1/3$.

---

## 15. Claim Boundaries

- A successful physical quantum run establishes genuine hardware evidence (`REAL_QPU`).
- It does **NOT** establish:
  - Quantum advantage
  - Quantum speedup
  - Algorithmic superiority over classical optimization
  - Production usefulness
- These boundaries are frozen prior to hardware execution.

---

## 16. Cost, Quota, and Shot Budget

- **Total Requested Shots:** 3,072 shots across 12 jobs (256 shots/job).
- **Execution Resource Requirement:** On a 2-qubit depth-69 circuit, 256 shots execute on physical hardware in milliseconds of quantum execution time (total physical execution across 12 jobs is estimated at $\le 10$ seconds).
- **Readiness-Time Account / Quota Observation:**
  - Plan observed: Open Plan (600 seconds monthly quantum runtime allocation).
  - Consumed observed: 0 seconds.
  - Remaining observed: 600 seconds.
  - Limit reached observed: False.
- **Quota & Cost Interpretation:** This is a readiness-time account/quota observation, not a permanent guarantee or claim of guaranteed zero financial cost. The proposed campaign appeared to fit within the observed available allocation at readiness time; actual execution availability and account policy must be rechecked immediately before submission.

---

## 17. Candidate Readiness Package

The complete candidate package is located in `sources/experiments/m1-real-qpu/`:
- `REAL_QPU_READINESS.md`: This comprehensive readiness report.
- `real_qpu_execution_config.json`: Deterministic machine-readable execution contract (canonical digest: `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2`).
- `backend_readiness_snapshot.json`: Captured read-only backend metadata (canonical digest: `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be`).
- `environment.json`: Toolchain versions, platform details, and input digests.
- `validate_readiness.py`: Standalone offline/read-only validation script.
- `validate_readiness.stdout.txt`: Captured validation run output.

---

## 18. Human Authorization Boundary

**CRITICAL IMMUTABLE RULE:**
Even though this readiness freeze has established full technical and operational preparedness, **NO EXECUTION IS AUTHORIZED**.
Physical QPU execution requires:
1. Main orchestration review of this readiness package,
2. Canonical adoption of the freeze,
3. Git commit and push of the canonical freeze artifacts,
4. Final execution task delegation,
5. Explicit human operator authorization.

---

## 19. Disposition

- **Main Orchestration Disposition:** `ACCEPT`
- **Technical Readiness:** `READY_FOR_REAL_QPU_FREEZE`
- **Execution Authorization:** `NOT AUTHORIZED` (physical submission blocked pending explicit human operator authorization)
- **Execution Status:** `NOT_STARTED`
