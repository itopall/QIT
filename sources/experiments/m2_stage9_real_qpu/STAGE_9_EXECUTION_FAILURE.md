# QIT M2 Stage 9 — controlled REAL_QPU execution stopped

Status: `REWORK_REQUIRED / EXECUTION_OR_PROVENANCE_FAILURE`
Stage 8: `STAGE_8_EXPLICIT_HUMAN_APPROVAL = APPROVED / COMPLETE`
Date: 2026-10-06
Quantum Advantage Claim: `NONE`

The human operator approved Stage 8 and authorized only the verified free IBM Quantum Open instance. Expected HEAD `fe0217a9b40ce6dce38f2f1ea5d9db3852d73530` and clean worktree were verified before execution. Stage 7 readiness, Stage 5 frozen policy, Stage 6 frozen baselines, pinned slots, instance manifest, and deterministic measured-circuit digests passed preflight. Both circuits rebuilt byte for byte to the Stage 7 QASM hashes; live `ibm_fez` target ISA and faulty-qubit checks passed. No retuning, rerouting, mitigation, slot substitution, or exploratory job occurred.

The immediately pre-dispatch account observation recorded `open-instance` on the exact configured CRN, `plan=open`, `pricing_type=free`, and active `ibm_fez` version 1.3.37. Free quota was 600 seconds limit, 24 consumed, 576 remaining. The authorized plan was five independent 1,024-shot jobs for each of the N3 and N4 slots, capped at 50 QPU seconds per job. Only the first N3 job was submitted:

| Slot | Repeat | Job ID | Provider result | Provenance disposition |
|---|---:|---|---|---|
| `SLOT-EVAL-N3-MED-01` | 1/5 | `db2j7c42ljfc73d4ij4g` | `DONE`, 1,024 shots | Mandatory result-time persistence failed |

The provider reported running at `2026-10-06T17:45:23.556271Z`, finished at `2026-10-06T17:45:43.577408Z`, and charged 2 QPU seconds. Immediately after `job.result()`, `persist_record` failed because the backend properties metadata contained a `datetime` that the canonical JSON writer could not serialize. The process exited before writing the raw result. A later read-only retrieval also exposed an `ExecutionSpans` object incompatible with the Stage 7 raw serializer. This is an **execution-time provenance failure** under DEC-0018. The remaining nine jobs were stopped. No retry occurred. Post-execution recovery is not treated as satisfying mandatory result-time capture.

The first job's raw PrimitiveResult was retrieved later for audit and saved as `POST_EXECUTION_PROVENANCE_RECOVERY`, including serialized result bytes, BitArray bytes, independent counts, job metadata, and integrity digest. It contains 1,024 shots and 372 distinct bitstrings. Independent decoding found 545 structurally valid, 359 capacity-feasible, and 2 optimum shots; 479 were structurally invalid. These are **descriptive recovered single-job statistics only**: P(valid)=0.532227, P(feasible)=0.350586, P(optimum)=0.001953, P(invalid)=0.467773, enrichment=0.066406×, and feasible conditional objective=22.253482. The five-job anchor and scaling aggregates, between-job variation, full hardware-vs-frozen-baseline comparisons, and Stage 7 hardware outcome classification are unavailable. Stage 6 remains `WEAK_OUT_OF_SAMPLE_TRANSFER`.

The post-stop read-only account check found the same `open-instance`, `plan=open`, `pricing_type=free`, and active backend. Consumed free quota was 26 seconds and 574 remained; the 2-second difference matches the provider job charge. The account exposed resource units, not a separate currency billing statement. No billing settings changed and no paid instance was used.

The source artifacts in this directory preserve approval, pre-dispatch account/backend observations, circuit checks, the sole submission, post-stop account observation, recovered raw data, and partial analysis. The Stage 7 frozen baselines and QASM files were not changed. A new reviewed execution decision and a tested result-time serializer would be needed before any further hardware submission; this record does not authorize resumption.
