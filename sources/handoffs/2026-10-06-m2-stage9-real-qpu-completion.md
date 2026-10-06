# Handoff — M2 Stage 9 REAL_QPU Validation Completion

Status: `COMPLETE / REAL_QPU_EVIDENCE_READY`.
Date: 2026-10-06.

Read `../decisions/DEC-0020-m2-stage9-real-qpu-completion.md` and `../experiments/m2_stage9_real_qpu/REAL_QPU_EVIDENCE.md`.

Stage 9 resumed under orchestrator authorization following provenance persistence hardening. Exactly nine authorized jobs were submitted to `ibm_fez` on the verified IBM Quantum Open/free plan, completing 1,024 shots each. Mandatory result-time provenance capture succeeded for all nine jobs without fallback or manual intervention.

Historical job `db2j7c42ljfc73d4ij4g` remains classified strictly as `POST_EXECUTION_PROVENANCE_RECOVERY` under DEC-0019 and is excluded from canonical aggregates.

Compliant hardware aggregates:
- N3 (`SLOT-EVAL-N3-MED-01`, 4,096 shots across repeats 2–5): P(valid)=0.528076, P(feasible)=0.350098, P(optimum)=0.000732, leakage=0.471924, expected feasible objective=22.784519. Outcome: `degraded but measurable signal`.
- N4 (`SLOT-EVAL-N4-MED-01`, 5,120 shots across repeats 1–5): P(valid)=0.223242, P(feasible)=0.112305, P(optimum)=0.000000, leakage=0.776758, expected feasible objective=32.379130. Outcome: `failed to preserve useful signal`.

Pre-execution quota: 26s consumed / 574s remaining.
Post-execution quota: 44s consumed / 556s remaining (18s total QPU consumed for 9 jobs).
Stage 6 baseline remains: `WEAK_OUT_OF_SAMPLE_TRANSFER`.
Quantum Advantage Claim: `NONE`.
Campaign is fully completed and closed. No further hardware campaigns authorized.
