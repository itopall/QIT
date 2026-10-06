# DEC-0012 — M1 REAL_QPU provenance exception

**Authority disposition:** `ACCEPT_WITH_DOCUMENTED_PROVENANCE_EXCEPTION`, explicitly issued by main orchestration for the M1 closure review on 2026-10-06. **Canonical adoption status:** candidate, uncommitted, for main-orchestration review. This decision records a bounded exception; it does not assert that the frozen provenance contract was fully satisfied and does not amend DEC-0010, DEC-0011, or the frozen protocol. `REAL_QPU = ACCEPTED/CANONICAL`; `Quantum Advantage Claim = NONE`.

## Original requirement

The accepted `../experiments/m1-real-qpu/real_qpu_execution_config.json` includes `raw_primitive_result` and `calibration_timestamp_utc` in its required provenance fields. `../QIT_M1_BENCHMARK_PROTOCOL.md` §§2, 8 and 10 requires retained raw artifacts and calibration snapshot/time, and treats missing required metadata as a contract defect. The accepted freeze is identified by digest `f9126de8f3b31765100177c376296bb335290ad346225107cf6092365160f3a2`.

## Facts established in closure rework

1. The originally retained package contains all 12 provider job IDs, 12 raw count vectors, provider metrics, submission/completion timestamps, execution options, 256 completed shots per job, the manifest, and exact circuit digest. The accepted result/per-job/manifest digests remain unchanged. Independent raw decoding reproduces `(00,01,10,11)=(264,2135,558,115)`.
2. The original `raw/job_*.json` files do **not** contain the full `PrimitiveResult`/BitArray or a per-job calibration timestamp. They cannot be relabeled as having retained those fields at execution time.
3. Read-only post-execution retrieval of exactly the 12 known jobs recovered the provider `PrimitiveResult` data and metadata. Each recovered 256-shot BitArray reproduces its original raw counts. The retrieval artifact records when the data was fetched and labels it as post-execution recovery.
4. The readiness snapshot had calibration last-update `2026-10-05T19:10:26Z`; the original immediate preflight did not capture a calibration timestamp. Historical `ibm_fez` properties queried after execution at the 12 known submission times returned last-update `2026-10-05T20:42:23Z`. This is a post-execution historical observation, not an originally retained per-job calibration ID or proof of the exact calibration used during execution.
5. The missing frozen statistical intervals have been calculated from retained counts in a separate immutable-candidate analysis. The accepted scientific payloads were not edited.

The detailed field-by-field evidence, retrieval method, timestamps and exact paths are in `../experiments/m1-real-qpu/CLOSURE_REWORK.md` and `../experiments/m1-real-qpu/closure_rework_provider_recovery.json`.

The post-execution recovery JSON file SHA-256 is `ce33bfba235a05624dffc0f55882a7698853fa2cd5827e26b338fb73bf4e31a5`; its read-only retrieval script SHA-256 is `abb747bd3905622d8a40d978cb991b7528cb69b2d1225d1994fedcdea353fa46`. These identify a **later** provenance artifact, not original execution evidence.

## Scientific impact

These two original-retention gaps reduce auditability and violate the frozen provenance schema. They do not alter the 12 recorded provider job identities, raw counts, shot totals, mapping, accepted target QASM hash, or independently recomputed rates. The recovered shot-level data matches the originally retained aggregate counts. The missing calibration record limits interpretation of hardware-versus-model differences and prevents a claim of exact per-job calibration provenance. No causal hardware superiority or quantum-advantage inference is justified.

## Bounded authority disposition

Main orchestration explicitly accepts these two original-retention deviations **for M1 only** as `AUDITABILITY_DEFICIENCY_ACCEPTED_FOR_M1`. The full primitive result is classified as `POST_EXECUTION_PROVENANCE_RECOVERY`; its original-at-execution retention remains **NOT SATISFIED**. The per-job calibration timestamp's original retention also remains **NOT SATISFIED**. Historical properties recovered later provide context, not proof of the exact calibration applied to each job. This authority exception permits a separate M1 closure decision to proceed; it does not convert either missing field to PASS, rewrite the original contract, authorize new hardware work, or apply automatically to later milestones.

Permanent disclosure is required in the M1 closure decision, project state, README, relevant workstream states, and closure handoff. DEC-0010, DEC-0011, the execution freeze, original raw files, and accepted scientific payloads remain unchanged. Only the separate milestone closure review may set `M1 = ACCEPTED / COMPLETE`.
