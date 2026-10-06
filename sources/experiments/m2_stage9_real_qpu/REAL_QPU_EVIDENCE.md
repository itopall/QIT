# QIT M2 Stage 9 — Compliant REAL_QPU Experimental Evidence and Characterization

- Status: `COMPLETE / REAL_QPU_EVIDENCE_READY`
- Milestone: `M2 — Multi-Instance Generalization and Scaling Characterization`
- Canonical Date: 2026-10-06
- Quantum Advantage Claim: **`NONE`** (Quantum advantage is neither claimed nor observed)
- Stage 6 Classification: **`WEAK_OUT_OF_SAMPLE_TRANSFER`** (Preserved across all analyses)

---

## Executive Summary

Stage 9 executed the remaining authorized hardware evaluation on IBM Quantum's Heron r2 processor (`ibm_fez`) under the repaired, fail-closed result-time provenance pipeline. Following the human-authorized Stage 8 mandate and the Stage 9 provenance repair acceptance, exactly the nine remaining authorized jobs (repeats 2–5 for `SLOT-EVAL-N3-MED-01` and repeats 1–5 for `SLOT-EVAL-N4-MED-01`) were submitted sequentially, completed on-target, and independently verified.

Per DEC-0019, historical job `db2j7c42ljfc73d4ij4g` (N3 repeat 1) was **not retried** and remains permanently classified as `POST_EXECUTION_PROVENANCE_RECOVERY` with `satisfies_mandatory_result_time_capture = false`. It is strictly excluded from canonical hardware aggregation.

Hardware sample sizes are frozen as:
- **`SLOT-EVAL-N3-MED-01`**: 4 compliant jobs × 1,024 shots = **4,096 shots** (repeats 2–5).
- **`SLOT-EVAL-N4-MED-01`**: 5 compliant jobs × 1,024 shots = **5,120 shots** (repeats 1–5).

All jobs were executed on the verified Free Open-plan instance (`open-instance`). Quota consumption for the nine jobs was 18 QPU seconds (26s → 44s consumed, 556s remaining). Zero paid resources were accessed.

---

## 1. Free-Only Execution Preflight and Verification

Execution strictly adhered to the Free-Only invariant:
- **Authorized CRN**: `crn:v1:bluemix:public:quantum-computing:us-east:a/a14fe2b6cd0c423fa668957631d0b8d1:305b2145-06a2-4e37-95e6-c6f6eda5b83a::`
- **Instance Name**: `open-instance`
- **Plan**: `open`
- **Pricing Type**: `free`
- **Backend**: `ibm_fez` (Heron r2, active, operational, backend version 1.3.37)
- **Pre-resume Quota**: 26 consumed seconds, 574 remaining seconds (safe envelope >= 450s required for 9 jobs)
- **Post-execution Quota**: 44 consumed seconds, 556 remaining seconds
- **Consumed QPU Time**: 18 seconds (~2.0 seconds/job)
- **Fallback / Paid Access**: Completely disabled; zero billing mutation.

---

## 2. Result-Time Provenance State Progression

Every compliant job strictly traversed the three-phase state progression:
$$\text{JOB\_COMPLETED\_PROVIDER\_SIDE} \longrightarrow \text{RESULT\_CAPTURE\_IN\_PROGRESS} \longrightarrow \text{PROVENANCE\_PERSISTED\_AND\_VERIFIED}$$

Persistence used atomic tempfile writing with `fsync`, immediate hardlinking to target path, followed by independent deserialization and validation through `load_record` before dispatching the next job:
- Verification verified raw result SHA-256 digest, record body SHA-256 digest, BitArray reconstruction, and independent bitstring count derivation.
- Exactly 9 `.capture_state` files exist in `sources/experiments/m2_stage9_real_qpu/`, all confirming `PROVENANCE_PERSISTED_AND_VERIFIED`.

---

## 3. Submitted Hardware Jobs and Per-Job Raw Metrics

### Frozen Execution Configuration
- Parameter Policy: `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV`
- Depth: $p = 1$
- Angles: $\gamma = 0.7$, $\beta = 0.3$
- Encoding: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`
- Transpiler Optimization Level: 3, Transpiler Seed: `20261001`
- Shots per job: 1,024
- Error Mitigation: `none`
- Dynamical Decoupling: `False`
- Twirling: `gates = False, measure = False`

### Compliant Per-Job Results Table

| Index | Prefix | Job ID | Shots | Valid | Feas | Opt | $P(\text{valid})$ | $P(\text{feas})$ | $P(\text{opt})$ | $E[\text{obj} \mid F]$ | Enrichment |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 02 | `02_SLOT-EVAL-N3-MED-01_repeat_2` | `db2johs7f06c73apv2q0` | 1,024 | 545 | 371 | 1 | 0.5322 | 0.3623 | 0.000977 | 22.9515 | 0.0332× |
| 03 | `03_SLOT-EVAL-N3-MED-01_repeat_3` | `db2jol47f06c73apv300` | 1,024 | 572 | 369 | 0 | 0.5586 | 0.3604 | 0.000000 | 22.4282 | 0.0000× |
| 04 | `04_SLOT-EVAL-N3-MED-01_repeat_4` | `db2joo42ljfc73d4jf60` | 1,024 | 527 | 340 | 1 | 0.5146 | 0.3320 | 0.000977 | 22.8706 | 0.0332× |
| 05 | `05_SLOT-EVAL-N3-MED-01_repeat_5` | `db2joqs2ljfc73d4jfcg` | 1,024 | 519 | 354 | 1 | 0.5068 | 0.3457 | 0.000977 | 22.8983 | 0.0332× |
| 06 | `06_SLOT-EVAL-N4-MED-01_repeat_1` | `db2jou68v0ts73c2um1g` | 1,024 | 237 | 113 | 0 | 0.2314 | 0.1104 | 0.000000 | 33.2301 | 0.0000× |
| 07 | `07_SLOT-EVAL-N4-MED-01_repeat_2` | `db2jp1m8v0ts73c2um80` | 1,024 | 237 | 118 | 0 | 0.2314 | 0.1152 | 0.000000 | 31.8475 | 0.0000× |
| 08 | `08_SLOT-EVAL-N4-MED-01_repeat_3` | `db2jp4nr11fs7396s5v0` | 1,024 | 226 | 109 | 0 | 0.2207 | 0.1064 | 0.000000 | 31.6055 | 0.0000× |
| 09 | `09_SLOT-EVAL-N4-MED-01_repeat_4` | `db2jp7nr11fs7396s63g` | 1,024 | 213 | 108 | 0 | 0.2080 | 0.1055 | 0.000000 | 33.5370 | 0.0000× |
| 10 | `10_SLOT-EVAL-N4-MED-01_repeat_5` | `db2jpam8v0ts73c2umlg` | 1,024 | 230 | 127 | 0 | 0.2246 | 0.1240 | 0.000000 | 31.7953 | 0.0000× |

### Historical Failed-Provenance Job (Noncanonical)

| Index | Prefix | Job ID | Shots | Valid | Feas | Opt | Classification | In Canonical Aggregate? |
|---|---|---|---|---|---|---|---|---|
| 01 | `01_SLOT-EVAL-N3-MED-01_repeat_1` | `db2j7c42ljfc73d4ij4g` | 1,024 | 545 | 359 | 2 | `POST_EXECUTION_PROVENANCE_RECOVERY` | **NO (STRICTLY EXCLUDED)** |

---

## 4. Canonical Hardware Aggregates

### N3 Aggregate: `SLOT-EVAL-N3-MED-01` (4 Repeats, 4,096 Shots)
- **Compliant Job IDs**: `db2johs7f06c73apv2q0`, `db2jol47f06c73apv300`, `db2joo42ljfc73d4jf60`, `db2joqs2ljfc73d4jfcg`
- **Total Valid Observations**: 2,163 / 4,096
- **$P(\text{valid})$**: $0.528076 \pm 0.022949$
- **$P(\text{invalid / leakage})$**: $0.471924$
- **Total Feasible Observations**: 1,434 / 4,096
- **$P(\text{feasible})$**: $0.350098 \pm 0.014140$
- **Total Optimum Observations**: 3 / 4,096
- **$P(\text{optimum})$**: $0.000732 \pm 0.000488$
- **95% Wilson Confidence Interval for $P(\text{opt})$**: $[0.000249, 0.002151]$
- **Uniform-Feasible Reference**: $1 / 34 = 0.029412$
- **Optimization Enrichment over Uniform**: $0.024902\times$
- **Expected Feasible Objective $E[\text{obj} \mid F]$**: $22.784519 \pm 0.241665$
- **Pooled Unique Bitstrings**: 899 unique patterns
- **Predeclared Scientific Outcome**: **`degraded but measurable signal`**

### N4 Aggregate: `SLOT-EVAL-N4-MED-01` (5 Repeats, 5,120 Shots)
- **Compliant Job IDs**: `db2jou68v0ts73c2um1g`, `db2jp1m8v0ts73c2um80`, `db2jp4nr11fs7396s5v0`, `db2jp7nr11fs7396s63g`, `db2jpam8v0ts73c2umlg`
- **Total Valid Observations**: 1,143 / 5,120
- **$P(\text{valid})$**: $0.223242 \pm 0.009682$
- **$P(\text{invalid / leakage})$**: $0.776758$
- **Total Feasible Observations**: 575 / 5,120
- **$P(\text{feasible})$**: $0.112305 \pm 0.007596$
- **Total Optimum Observations**: 0 / 5,120
- **$P(\text{optimum})$**: $0.000000 \pm 0.000000$
- **95% Wilson Confidence Interval for $P(\text{opt})$**: $[0.000000, 0.000750]$
- **Uniform-Feasible Reference**: $1 / 115 = 0.008696$
- **Optimization Enrichment over Uniform**: $0.000000\times$
- **Expected Feasible Objective $E[\text{obj} \mid F]$**: $32.379130 \pm 0.906496$
- **Pooled Unique Bitstrings**: 2,349 unique patterns
- **Predeclared Scientific Outcome**: **`failed to preserve useful signal`**

---

## 5. Multi-Class Baseline Comparison

### `SLOT-EVAL-N3-MED-01` ($N=3, 12$ logical qubits, 34 feasible states)

| Metric | `CLASSICAL_EXACT` | `CLASSICAL_HEURISTIC` (Policy A, $K=16$) | `IDEAL_STATEVECTOR` ($p=1$) | `IDEAL_SHOTS` (5,120 shots) | `REAL_QPU` (Compliant 4,096 shots) |
|---|---|---|---|---|---|
| Optimum Objective | 5 | 5 | — | — | — |
| Optimum Hit Rate / $P(\text{opt})$ | 1.0 (exhaustive) | 0.400 (2/5 seeds hit $f^*=5$) | 0.001447 | 0.001758 (9/5,120) | **0.000732** (3/4,096) |
| Feasibility Rate | 0.53125 (34/64) | 1.000 | 0.643379 | 0.638672 | **0.350098** |
| Structural Validity | 1.000 | 1.000 | 1.000000 | 1.000000 | **0.528076** |
| Leakage Probability | 0.000 | 0.000 | 0.000000 | 0.000000 | **0.471924** |
| Optimization Enrichment | — | 13.60× | 0.0492× | 0.0598× | **0.0249×** |
| $E[\text{obj} \mid F]$ | 23.3235 (uniform) | 7.4 (mean best) | 21.9278 | 21.9679 | **22.7845** |
| Physical Hardware Resources | — | — | — | — | 12 qubits, 132 CZs, 2Q-depth 65 |

### `SLOT-EVAL-N4-MED-01` ($N=4, 16$ logical qubits, 115 feasible states)

| Metric | `CLASSICAL_EXACT` | `CLASSICAL_HEURISTIC` (Policy A, $K=64$) | `IDEAL_STATEVECTOR` ($p=1$) | `IDEAL_SHOTS` (5,120 shots) | `REAL_QPU` (Compliant 5,120 shots) |
|---|---|---|---|---|---|
| Optimum Objective | 11 | 11 | — | — | — |
| Optimum Hit Rate / $P(\text{opt})$ | 1.0 (exhaustive) | 0.400 (2/5 seeds hit $f^*=11$) | 0.000624 | 0.000781 (4/5,120) | **0.000000** (0/5,120) |
| Feasibility Rate | 0.449219 (115/256) | 1.000 | 0.530752 | 0.536133 | **0.112305** |
| Structural Validity | 1.000 | 1.000 | 1.000000 | 1.000000 | **0.223242** |
| Leakage Probability | 0.000 | 0.000 | 0.000000 | 0.000000 | **0.776758** |
| Optimization Enrichment | — | 46.00× | 0.0718× | 0.0898× | **0.0000×** |
| $E[\text{obj} \mid F]$ | 32.8696 (uniform) | 13.6 (mean best) | 30.8872 | 30.8241 | **32.3791** |
| Physical Hardware Resources | — | — | — | — | 16 qubits, 202 CZs, 2Q-depth 72 |

---

## 6. Scientific Interpretation

Using only the predeclared outcome classes:

1. **At $N=3$ (Anchor Slot `SLOT-EVAL-N3-MED-01`)**:
   - The observed hardware outcome is classified as **`degraded but measurable signal`**.
   - Feasible-subspace structural validity drops from 100% to 52.81% due to gate infidelity across 132 physical CZ gates.
   - Despite noise, 3 optimum bitstrings were observed across repeats 2, 4, and 5 ($P(\text{opt}) = 0.0732\%$, approximately half the ideal simulation rate of $0.1447\%$).
   - The signal survived hardware decoherence and readout errors, confirming measurable transfer on hardware at $N=3$.

2. **At $N=4$ (Scaling Slot `SLOT-EVAL-N4-MED-01`)**:
   - The observed hardware outcome is classified as **`failed to preserve useful signal`**.
   - Due to the deeper circuit (202 physical CZ gates across 16 active qubits), cumulative noise causes 77.68% of shots to leak outside the one-hot valid subspace, leaving only 11.23% feasible samples.
   - Zero optimum counts were observed across 5,120 hardware shots ($P(\text{opt}) = 0.00\%$).
   - Given the ideal simulation rate of $0.0624\%$ (which yielded 4 counts in 5,120 ideal shots), the combination of circuit depth and hardware noise extinguished the signal below the finite detection threshold of 5,120 shots.

3. **Generalization and Advantage Conclusions**:
   - Stage 6 classification remains strictly **`WEAK_OUT_OF_SAMPLE_TRANSFER`**.
   - Quantum Advantage Claim is strictly **`NONE`**.
   - Classical heuristic baselines substantially outperform the $p=1$ quantum policy across both instances (Classical Heuristic achieves $40\%$ optimum hit rate within its modest evaluation budgets $K=16$ and $K=64$, with $100\%$ feasibility).
   - This experiment demonstrates how depth scaling rapidly attenuates weak variational optimization signals on current unmitigated QPUs.

---

## 7. Auditability and Reproducibility Declarations

- **Restart Idempotency**: `compute_remaining_sequence(OUT)` returns `[]`. Process restart produces zero additional submissions.
- **Job Uniqueness**: Exactly 10 unique job IDs exist across all submissions; zero duplicates.
- **Audit Isolation**: Historical job `db2j7c42ljfc73d4ij4g` was not rewritten, replaced, or pooled into canonical results.
- **Campaign Closure**: Stage 9 is complete. No further hardware jobs or campaigns are authorized.
