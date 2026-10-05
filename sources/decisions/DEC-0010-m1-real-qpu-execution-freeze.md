# DEC-0010 — M1 REAL_QPU Readiness and Execution Freeze Acceptance

**Decision:** ACCEPT — main orchestration review, 2026-10-06. This record documents canonical adoption of the accepted `REAL_QPU` readiness and pre-execution freeze candidate; canonical adoption itself remains for final main-orchestration review. **`NO REAL_QPU EXECUTION HAS OCCURRED` (`execution_status = NOT_STARTED`).** Live physical quantum execution is **`NOT AUTHORIZED`** and remains strictly **`BLOCKED`** pending explicit human operator authorization.

---

## 1. Purpose and Rationale

Under the frozen Benchmark Protocol (`QIT_M1_BENCHMARK_PROTOCOL.md`) and Benchmark Config (`QIT_M1_BENCHMARK_CONFIG.json`), physical quantum processor execution requires an explicit, immutable pre-execution device and campaign freeze. The freeze exists to guarantee scientific integrity by separating hardware configuration, execution interfaces, mapping, decoding, and evaluation rules from physical execution:
1. Preventing calibration-shopping, backend-shopping, and qubit-layout search after observing preliminary hardware outcomes.
2. Preventing heuristic option tweaking (e.g. ad hoc twirling, dynamical decoupling, or uncalibrated error mitigation) to inflate solution fidelity.
3. Establishing strict failure, retry, and retention policies so that unfavorable hardware runs cannot be discarded or replaced.
4. Ensuring that bit ordering, register decoding, and independent validation are frozen prior to hardware job submission, avoiding post-result bit interpretation adjustments.

---

## 2. Target Backend and Readiness Observation

The canonical target processor is frozen as:
- **Canonical backend:** `ibm_fez`
- **Processor architecture:** Heron revision 2
- **Physical qubits:** 156
- **Readiness observation timestamp:** `2026-10-05T21:05:00Z`
- **Observed backend state:**
  - Operational: `True` (`status_msg = "active"`)
  - Active physical qubits: Physical 0 and 1 are non-faulty.
  - Native 2Q coupling: `cz(0, 1)` and `cz(1, 0)` are active and supported.
  - Native basis gates: `['cz', 'id', 'rz', 'sx', 'x', 'xslow']`.
  - Max shots per experiment: 100,000 (campaign uses 256 per job).
  - Max experiments per job: 300 (campaign uses 1 circuit per job).
  - Accepted circuit ISA validation (`validate_isa_circuits`): `PASS`.
  - Backend faulty-circuit check (`backend.check_faulty`): `PASS`.
- **Backend readiness snapshot canonical digest (`qit-m1-backend-readiness-snapshot-v1`):**
  `ed5129e0f6ad4c24cb2769483588722d1d692dfecfab03317388334e880105be` (`../experiments/m1-real-qpu/backend_readiness_snapshot.json`).

*Boundary note:* The readiness snapshot is an observation at the recorded time, not a guarantee of future backend state or queue availability.

---

## 3. Circuit Identity and Frozen Physical Mapping

Hardware execution binds strictly to the accepted target-transpiled physical circuit without retranspilation:
- **Accepted target-transpiled QASM SHA-256:** `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564` (`../experiments/m1-transpiled-resource/transpiled_circuit.qasm`).
- **Retranspilation:** Strictly forbidden. No retranspilation, layout search, or qubit reassignment is permitted.
- **Circuit characteristics:**
  - 156 physical qubits in register `q`
  - 2 classical bits in register `c`
  - 14 native CZ gates
  - 32 SX gates
  - 44 RZ gates
  - 1 X gate
  - 2 measurement operations
  - Measured depth: 69
- **Frozen physical mapping:**
  - Logical $q_0 \leftrightarrow x_B \mapsto \text{physical } 0 \to c[0]$
  - Logical $q_1 \leftrightarrow x_A \mapsto \text{physical } 1 \to c[1]$
- **Bit order and candidate classification:**
  - Canonical scientific bit order: $b_1 b_0$ (where $b_1 \leftrightarrow x_A$, $b_0 \leftrightarrow x_B$).
  - Provider measurement register: $c_1 c_0 \equiv b_1 b_0$.
  - Unique optimum: `01` ($(x_A, x_B) = (0, 1)$, objective $f^* = 1$ cost point).
  - Incumbent: `10` ($(x_A, x_B) = (1, 0)$, objective $f = 2$ cost points).
  - Hard-infeasible: `11` ($(x_A, x_B) = (1, 1)$, violates constraint $x_A + x_B \le 1$).
- **No shopping:** No qubit-pair shopping, alternative layout search, or calibration-driven qubit reassignment is permitted.

---

## 4. Execution Interface and Frozen Options

- **Primitive:** `qiskit_ibm_runtime.SamplerV2`.
- **Execution mode:** `job_mode` (independent asynchronous jobs).
- **PUB format:** Single PUB tuple `(circuit, None, 256)`.
- **Twirling options:**
  - Gate twirling: `enable_gates = False` (disabled).
  - Measurement twirling: `enable_measure = False` (disabled).
- **Dynamical decoupling:** `enable = False` (disabled).
- **Resilience / Error mitigation:** None (raw unmitigated sampling).
- **Post-selection:** None.
- **Error repair:** None.
- **Execution config canonical digest (`qit-m1-real-qpu-execution-config-v1`):**
  `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2` (`../experiments/m1-real-qpu/real_qpu_execution_config.json`).

Provider defaults that would silently activate dynamical decoupling, twirling, or mitigation must remain explicitly overridden to false.

---

## 5. Primary Sampling Campaign and RNG Boundary

- **Campaign structure:** Exactly 12 independent hardware jobs.
- **Shots per job:** Exactly 256 completed shots per job.
- **Total primary campaign shots:** Exactly 3,072 requested hardware shots.
- **Hardware RNG:** `uncontrolled` / `hardware_rng_uncontrolled`.
  - There is no scientific hardware seed.
  - The documentation and analysis must not imply deterministic hardware replay.
- **Full retention:** Every successful completed job must be retained in full. No unfavorable jobs may be discarded, pruned, or replaced.

---

## 6. Failure and Retry Contract

Operational contingencies are governed by pre-result failure rules:
- **Successful job (256 completed shots):**
  - Always retained in the primary campaign regardless of observed objective value, error rate, or solution quality.
  - Unfavorable results cannot be replaced or re-run.
- **Technical failure (submission failure, queue cancellation, backend error, timeout):**
  - Complete provenance must be retained (failure logs, error messages, timestamps).
  - Technical retry is permitted strictly under the frozen contract.
  - New job ID must explicitly link to the failed attempt (`retry_of`).
- **Partial job (< 256 completed shots):**
  - Marked invalid for the primary campaign due to insufficient shots.
  - No silent top-up is permitted.
  - Preserved in quarantined/auxiliary provenance.
- **No result-based retries:** Retries triggered by solution quality, unexpected bit frequencies, or low fidelity are strictly prohibited.

---

## 7. Decoding Contract and Independent Validation

- **Mapping:** Provider register representation $c_1 c_0$ maps directly to canonical $b_1 b_0$.
- **Validation toolchain:**
  - Independent validator: `one_item_validator_v1` (`candidate_validation.decode_and_validate`, independent of Qiskit).
  - Exact objective evaluator: `linear_int_v1` ($f(b_1 b_0) = 4 - 2x_A - 3x_B$).
  - Reversed-register rejection: Explicit verification that reversed register order `c0c1` raises `ValueError("INVALID_BIT_ORDER")`.
- **Optimum permanence:** The unique optimum remains `01`. No post-result bit-order or endianness alterations are permitted.

---

## 8. Frozen Metrics and Scientific Comparisons

The analysis protocol is frozen before hardware execution:
- **Sample size:** $N = \sum_{b} n_b + n_e = 256$ per job, $N = 3,072$ pooled.
- **Core metrics:**
  - Feasibility rate: $P(\text{feasible}) = (n_{00} + n_{01} + n_{10}) / N$.
  - Improving / Optimum rate: $P(\text{improving}) = P(\text{optimum}) = n_{01} / N$.
  - Leakage rate: $P(\text{leakage}) = n_{11} / N$.
  - Decode error rate: $P(\text{decode\_error}) = n_e / N$.
  - Feasible conditional objective: $E[f \mid \mathcal{F}] = (4n_{00} + 1n_{01} + 2n_{10}) / (n_{00} + n_{01} + n_{10})$.
  - Best feasible objective and best gap to optimum $f^* = 1$.
- **Uncertainty and variability:**
  - Wilson 95% score confidence intervals ($z = 1.9599639845$) for all proportions.
  - Run-level sample standard deviation ($\text{ddof} = 1$) across the 12 jobs.
  - Student-$t$ 95% confidence interval ($\text{df} = 11$) for run-level variability.
  - 10,000-resample cluster bootstrap across the 12 count vectors with replacement (seed `2026100701`) for $E[f \mid \mathcal{F}]$.
- **Comparisons against prior baselines:**
  - `IDEAL_STATEVECTOR` ($P(\text{optimum}) \approx 0.617851$, $E[f \mid \mathcal{F}] \approx 1.577411$).
  - `IDEAL_SHOTS` ($P(\text{optimum}) = 0.633789$, counts `(292, 1947, 833, 0)`).
  - `NOISE_MODEL` ($P(\text{optimum}) = 0.525065$, counts `(476, 1613, 874, 109)`).
  - Uniform-feasible baseline ($P(\text{optimum}) = 1/3$, $P(\text{feasible}) = 1$, $E[f \mid \mathcal{F}] = 7/3$).

Metrics and analysis definitions cannot be modified after hardware results are observed.

---

## 9. Exploratory Optimization Signal Definition and Boundary

The benchmark protocol preserves the pre-result exploratory optimization signal definition:
- Pooled Wilson 95% lower bound for $P(\text{optimum}) > 1/3$.
- Run-level Student-$t$ 95% lower bound for $P(\text{optimum}) > 1/3$.

**CRITICAL SCIENTIFIC BOUNDARY:**
This is an **exploratory optimization-signal criterion**. It is NOT:
- a validity threshold for `REAL_QPU` evidence,
- a quantum-advantage criterion,
- a quantum-speedup criterion, or
- proof of classical superiority.

A technically valid hardware campaign executed in accordance with the frozen contract remains fully valid scientific evidence regardless of whether this signal is satisfied.

---

## 10. Readiness-Time Account / Quota Provenance

The IBM Runtime service status observed during readiness validation is recorded:
- Plan observed: Open Plan
- Allocation observed: 600 seconds / month
- Consumed observed: 0 seconds
- Remaining observed: 600 seconds
- Limit reached observed: `False`

**Quota & Cost Interpretation:**
This is a **readiness-time account/quota observation**, not a permanent guarantee or claim of guaranteed zero financial cost. The proposed campaign appeared to fit within the observed available allocation at readiness time; actual execution availability and account policy must be rechecked immediately before submission.

---

## 11. Upstream Evidence Bindings

This freeze binds strictly to the accepted upstream evidence chain:
- Parameter Lock digest: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`
- TRANSPILED_RESOURCE digest: `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`
- Target QASM SHA-256: `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`
- IDEAL_SHOTS result digest: `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1`
- NOISE_MODEL freeze digest: `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4`
- NOISE_MODEL result digest: `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54`

All upstream digests are verified and preserved unchanged.

---

## 12. Claim Boundaries

The future physical quantum execution:
- Does **NOT** demonstrate quantum advantage.
- Does **NOT** demonstrate quantum speedup.
- Does **NOT** demonstrate superiority over classical algorithms.
- Does **NOT** establish production usefulness.

Any claims of advantage or superiority are strictly prohibited.

---

## 13. Human Authorization Boundary and Execution Status

**`NO REAL_QPU EXECUTION HAS OCCURRED.`**
Execution status remains **`NOT_STARTED`**.

Physical hardware submission is **`BLOCKED`** pending:
1. Completion and canonical adoption of this freeze record.
2. Formal handoff to the execution agent.
3. Explicit human operator authorization immediately before launching hardware jobs.
