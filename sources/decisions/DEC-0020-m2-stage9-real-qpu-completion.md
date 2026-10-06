# DEC-0020 — M2 Stage 9 REAL_QPU Validation Completion

Status: COMPLETE / REAL_QPU_EVIDENCE_READY
Decision date: 2026-10-06
Scope: Stage 9 REAL_QPU hardware execution and validation completion
Quantum Advantage Claim: NONE

## 1. Context and Authorization

Following orchestrator acceptance of the Stage 9 provenance persistence rework and verification that Stage 8 human authorization remained valid under original FREE-ONLY execution constraints, the remaining authorized Stage 9 workload was resumed and completed on `ibm_fez` (Heron r2, 156 qubits).

Historical job `db2j7c42ljfc73d4ij4g` was NOT retried. In accordance with DEC-0019, its permanent classification remains `POST_EXECUTION_PROVENANCE_RECOVERY` with `satisfies_mandatory_result_time_capture = false`. It is strictly excluded from canonical compliant REAL_QPU hardware aggregation.

## 2. Executed Hardware Workload

Exactly the authorized nine remaining jobs were executed, captured, and independently verified under the hardened result-time provenance pipeline:

1. `02_SLOT-EVAL-N3-MED-01_repeat_2` (Job ID: `db2johs7f06c73apv2q0`, 1024 shots)
2. `03_SLOT-EVAL-N3-MED-01_repeat_3` (Job ID: `db2jol47f06c73apv300`, 1024 shots)
3. `04_SLOT-EVAL-N3-MED-01_repeat_4` (Job ID: `db2joo42ljfc73d4jf60`, 1024 shots)
4. `05_SLOT-EVAL-N3-MED-01_repeat_5` (Job ID: `db2joqs2ljfc73d4jfcg`, 1024 shots)
5. `06_SLOT-EVAL-N4-MED-01_repeat_1` (Job ID: `db2jou68v0ts73c2um1g`, 1024 shots)
6. `07_SLOT-EVAL-N4-MED-01_repeat_2` (Job ID: `db2jp1m8v0ts73c2um80`, 1024 shots)
7. `08_SLOT-EVAL-N4-MED-01_repeat_3` (Job ID: `db2jp4nr11fs7396s5v0`, 1024 shots)
8. `09_SLOT-EVAL-N4-MED-01_repeat_4` (Job ID: `db2jp7nr11fs7396s63g`, 1024 shots)
9. `10_SLOT-EVAL-N4-MED-01_repeat_5` (Job ID: `db2jpam8v0ts73c2umlg`, 1024 shots)

Canonical compliant hardware aggregation is frozen as:
- N3: 4 jobs × 1024 = 4,096 compliant shots
- N4: 5 jobs × 1024 = 5,120 compliant shots

## 3. Provenance and Free-Plan Guard Enforcement

Every completed job satisfied the mandatory state progression:
`JOB_COMPLETED_PROVIDER_SIDE` → `RESULT_CAPTURE_IN_PROGRESS` → `PROVENANCE_PERSISTED_AND_VERIFIED`.

Free-plan preflight and post-execution checks confirmed:
- Authorized CRN: `crn:v1:bluemix:public:quantum-computing:us-east:a/a14fe2b6cd0c423fa668957631d0b8d1:305b2145-06a2-4e37-95e6-c6f6eda5b83a::` (`open-instance`)
- Plan: `open`, Pricing: `free`
- Backend: `ibm_fez` (operational/active)
- Quota: consumed seconds moved from 26s to 44s (18s total QPU consumed for 9 jobs, exactly 2s per job); 556s remaining out of 600s envelope. No paid fallback occurred.

## 4. Frozen Scientific Policy and Baseline Immutability

Execution strictly adhered to frozen Stage 5 parameters:
- $p = 1$, $\gamma = 0.7$, $\beta = 0.3$ (`GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV`)
- `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`
- optimization_level = 3, seed_transpiler = 20261001
- No mitigation, no twirling, no dynamical decoupling, no postselection, no retuning.

Stage 6 baseline interpretation remains: `WEAK_OUT_OF_SAMPLE_TRANSFER`.
Stage 9 hardware evidence classification:
- N3 (`SLOT-EVAL-N3-MED-01`): `degraded but measurable signal` (P(optimum)=0.000732 vs ideal shots 0.001758; P(feasible)=0.350098 vs ideal shots 0.639453; leakage=0.471924; non-zero optimum counts reproduced across 3/4 repeats).
- N4 (`SLOT-EVAL-N4-MED-01`): `failed to preserve useful signal` (P(optimum)=0.000000 in 5,120 hardware shots; leakage=0.776758; 275 routed CZs at depth 264 suppressed signal below detection threshold).

Quantum Advantage Claim: `NONE`.
No further hardware campaign is authorized.
