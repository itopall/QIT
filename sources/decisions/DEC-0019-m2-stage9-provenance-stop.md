# DEC-0019 — M2 Stage 9 provenance stop

Status: `REWORK_REQUIRED / EXECUTION_OR_PROVENANCE_FAILURE`
Date: 2026-10-06

Stage 8 explicit human approval was recorded for the verified free `open-instance` only. Stage 9 preflight verified the pinned N3/N4 slots, frozen policy and baselines, exact measured circuits, live `ibm_fez` compatibility, and 576 seconds of remaining free quota.

One authorized N3 repeat, IBM job `db2j7c42ljfc73d4ij4g`, completed with 1,024 shots and a 2-second provider QPU charge. Mandatory result-time raw persistence failed on non-JSON provider metadata. Execution stopped immediately; no other job or retry was submitted. Subsequent raw retrieval is retained strictly as `POST_EXECUTION_PROVENANCE_RECOVERY`, not canonical result-time `REAL_QPU` evidence. The 10-job protocol remains incomplete (1 submitted, 9 unsubmitted).

The same Open/free instance was confirmed after stopping: 24→26 consumed seconds, 576→574 remaining. Stage 6 `WEAK_OUT_OF_SAMPLE_TRANSFER` and Quantum Advantage Claim `NONE` remain unchanged. See `../experiments/m2_stage9_real_qpu/STAGE_9_EXECUTION_FAILURE.md` and its machine-readable artifacts. No continuation is authorized by this decision.
