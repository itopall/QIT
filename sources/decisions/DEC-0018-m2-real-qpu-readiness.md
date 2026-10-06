# DEC-0018 — M2 REAL_QPU Readiness

Status: COMPLETE / REAL_QPU_READY_FOR_HUMAN_APPROVAL
Decision date: 2026-10-06
Scope: Stage 7 readiness only
Execution authorization: `REAL_QPU_EXECUTION_NOT_AUTHORIZED`

## Scientific disposition

Stage 6's accepted descriptive interpretation is `WEAK_OUT_OF_SAMPLE_TRANSFER`: mean EVAL statevector enrichment was 0.18548× and 17/18 EVAL slots were below the uniform-feasible reference. This remains permanently visible. Hardware validation is still scientifically justified for the narrower question of whether the frozen M2 circuits execute reproducibly and how real-device measurements compare quantitatively with the pre-frozen ideal statevector, ideal shots, target-transpiled resources, and classical controls. It does not test or establish quantum advantage or speedup. No M2 `NOISE_MODEL` evidence exists for comparison.

## Outcome-independent physical slots and immutable policy

Only `SLOT-EVAL-N3-MED-01` (`ra_n3_medium_s20271021`, digest `d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df`) and `SLOT-EVAL-N4-MED-01` (`ra_n4_medium_s20271021`, digest `3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301`) are eligible. They were pinned before EVAL outcomes; no substitution is permitted. Both inherit `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV`, p=1, gamma=0.7, beta=0.3, `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`, optimization level 3, seed 20261001, independent decoding, and independent feasibility validation. No hardware-specific retuning is allowed.

The pre-hardware comparison baselines are copied byte-for-byte from the selected Stage 6 result entries into `../experiments/m2_stage7_readiness/pre_hardware_baselines.json`, with source file SHA-256 digests. These baselines cannot be altered after hardware execution. The fixed measured QASM files and mapping are sealed in `measured_circuit_manifest.json`. They preserve Stage 6 unmeasured routed CZ/2Q-depth and physical mapping; measurement adds one to total depth.

## Target assessment

The preferred target remains the canonical frozen `ibm_fez` Heron snapshot (digest `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`). A read-only live check on 2026-10-06 found `ibm_fez` version 1.3.37 active, 156 physical qubits, native CZ/RZ/SX/X/measure support, and both fixed circuits passing ISA, classical register, and faulty-qubit checks. Live status and calibration can change; Stage 8/9 must repeat read-only checks without recompiling to a different layout or switching backend. The read-only quota view showed 576 of 600 seconds remaining; this is observation, not a reservation.

## Proposed bounded workload for Stage 8 review

Five independent SamplerV2 jobs per slot, 1024 shots per job: 10 jobs and 10,240 hardware shots total. Hardware randomness is uncontrolled; ideal simulator seed numbers are not hardware seeds. This matches the Stage 6 ideal-shot repeat and shot structure; it does not inherit M1's 12×256 budget. Each job has a proposed 50-second QPU execution cap, for a 500-second aggregate cap if all jobs reach it. No automatic replacement or retry is permitted. Disable gate/measurement twirling and dynamical decoupling; use raw unmitigated counts without postselection. IBM's published Pay-As-You-Go starting rate is $96/minute, implying an illustrative $800 ceiling at the proposed aggregate cap; the account plan and actual quantum seconds/charge remain unverified and must be confirmed at Stage 8. [IBM pricing](https://www.ibm.com/quantum/pricing), [execution-time cost limits](https://quantum.cloud.ibm.com/docs/en/guides/max-execution-time).

## Mandatory execution-time provenance

Before any dispatch, verify approval, exact committed QASM digest and mapping, live target compatibility, quota/cost cap, full backend properties/calibration snapshot and timestamp, and a writable durable raw-result destination. For **every** job retain at execution time: full `PrimitiveResult`/`BitArray` bytes and metadata, independently derived raw counts, job ID, backend name and version, execution timestamp, backend properties/calibration snapshot and timestamp, transpiled circuit, physical layout, QASM/digest, execution configuration, shot count, policy ID, instance ID/digest, and software/runtime versions. Persist and reload the complete record before another job is submitted. Missing mandatory provenance blocks dispatch; if result-time capture fails, halt the remaining campaign and record an execution/provenance failure. Post-execution recovery is not a substitute. `../implementations/m2_qpu_readiness/provenance.py` enforces this contract offline; `fixture_provenance.json` is explicitly synthetic, not REAL_QPU evidence.

## Predeclared comparisons and claims

For each slot, report unmitigated `P(valid)`, `P(feasible)`, `P(optimum)`, enrichment against the frozen uniform-feasible denominator, expected feasible objective, invalid/leakage probability, per-job and pooled shot uncertainty, ideal-statevector-to-hardware degradation, and ideal-shots-to-hardware difference. Use 95% Wilson intervals for proportions, retain between-job variation, and use a cluster bootstrap for conditional feasible objective when defined. Independently decode every raw bitstring and validate feasibility/objective. Compare against the exact and heuristic controls without a speedup inference. No noise comparison is fabricated.

Possible reports include reproduced useful optimization signal, degraded but measurable signal, failed preservation of useful signal, and execution/provenance failure. No hardware outcome changes Stage 5 policy, erases Stage 6 weak transfer, or establishes quantum advantage by itself. This descriptive QOE has no post-hoc success threshold.

Next gate: `STAGE_8_EXPLICIT_HUMAN_APPROVAL_PENDING`. Stage 7 submitted no jobs and consumed zero hardware shots.
