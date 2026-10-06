# Handoff — M2 Stage 7 REAL_QPU Readiness

Date: 2026-10-06
Status: COMPLETE / REAL_QPU_READY_FOR_HUMAN_APPROVAL
Next gate: `STAGE_8_EXPLICIT_HUMAN_APPROVAL_PENDING`
Authorization: `REAL_QPU_EXECUTION_NOT_AUTHORIZED`

Read `../decisions/DEC-0018-m2-real-qpu-readiness.md` and `../experiments/m2_stage7_readiness/REAL_QPU_READINESS.md`. The only eligible physical slots remain `SLOT-EVAL-N3-MED-01` and `SLOT-EVAL-N4-MED-01`. Stage 6 baselines, exact measured QASM/layouts, live read-only target observation, and the proposed bounded 10-job/10,240-shot workload are sealed in `../experiments/m2_stage7_readiness/`. The fixed policy remains p=1, gamma=0.7, beta=0.3 with the frozen encoding and transpiler. The accepted Stage 6 interpretation remains `WEAK_OUT_OF_SAMPLE_TRANSFER`.

Before Stage 8 can authorize dispatch, reconfirm live backend status/faults/ISA, current quota and actual cost plan, exact QASM digests, approval scope, a writable raw-result destination, and full backend properties/calibration capture. The per-job provenance pipeline must persist and reload full raw BitArray bytes and all mandatory metadata before any next job; failure halts the campaign. A local synthetic fixture passed round-trip and fail-closed tests. It is not hardware evidence.

Stage 7 submitted no IBM Runtime jobs and consumed zero hardware shots. No Stage 8 approval or Stage 9 execution occurred. No quantum advantage or speedup is claimed.
