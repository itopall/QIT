# QIT M2 Stage 7 — REAL_QPU Readiness

Status: `COMPLETE / REAL_QPU_READY_FOR_HUMAN_APPROVAL`
Date: 2026-10-06
Execution authorization: `REAL_QPU_EXECUTION_NOT_AUTHORIZED`
Next gate: `STAGE_8_EXPLICIT_HUMAN_APPROVAL_PENDING`

## Preflight and scientific question

Starting HEAD was `a59a4bcfea4f2deb021ff26ea22abc21728939f4` with a clean worktree. Stage 5 policy remains frozen and identical to commit `a93a8e1d5e96141554c689ff428a54a76cd50c45`; Stage 6 is `COMPLETE / EVAL_EVIDENCE_READY`. The canonical instance manifest digest remains `3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f`. Five class-separated Stage 6 artifacts were present, their deterministic digests validated, and each contained exactly 18 EVAL results. REAL_QPU was and remains prohibited.

The accepted Stage 6 interpretation is `WEAK_OUT_OF_SAMPLE_TRANSFER`: mean EVAL statevector enrichment 0.18548×, 17/18 slots below uniform-feasible enrichment. Stage 7 asks whether the fixed policy can be reproducibly executed on hardware and how its unmitigated output differs from simulation and classical controls. A hardware run has scientific audit value even if optimization signal remains weak. It cannot establish quantum advantage or speedup by itself. M2 has no canonical noise-model result; none was invented.

## Frozen physical slots and execution policy

| Role | Slot | Canonical instance | Digest |
|---|---|---|---|
| Anchor | `SLOT-EVAL-N3-MED-01` | `ra_n3_medium_s20271021` | `d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df` |
| Scaling | `SLOT-EVAL-N4-MED-01` | `ra_n4_medium_s20271021` | `3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301` |

Both catalog bindings were pinned before EVAL outcomes. They inherit `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV`, p=1, gamma=0.7, beta=0.3, `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER`, optimization level 3, seed 20261001, independent decoding and feasibility validation. No substitute slot or hardware-specific parameter tuning is allowed.

## Frozen pre-hardware comparison baselines

`pre_hardware_baselines.json` contains exact, heuristic, statevector, shot, and transpiled Stage 6 entries for **only** these two slots, with source file hashes. It is the comparison authority after hardware execution.

| Metric | N3 anchor | N4 scaling |
|---|---:|---:|
| `CLASSICAL_EXACT` objective | 5 | 11 |
| Optimum assignment | `[R3,R2,R1]` | `[R3,R2,R1,R1]` |
| Degeneracy | 1 | 1 |
| Exact feasible fraction `phi_F` | 0.531250 | 0.449219 |
| `CLASSICAL_HEURISTIC` optimum hits | 2/5 | 3/5 |
| Heuristic best objective / mean gap | 5 / 3.8 | 11 / 2.4 |
| `IDEAL_STATEVECTOR` P(valid) | ~1 | ~1 |
| Statevector P(feasible) | 0.643379 | 0.504538 |
| Statevector P(optimum) | 0.00144702 | 0.00050757 |
| Statevector enrichment | 0.049199× | 0.058370× |
| Statevector expected feasible objective | 21.927845 | 32.986936 |
| `IDEAL_SHOTS` pooled P(valid) | 1 | 1 |
| Ideal-shot pooled feasible count / 5120 | 3274 | 2605 |
| Ideal-shot pooled optimum count / 5120 | 9 | 1 |
| Ideal-shot mean ± SD P(feasible) | 0.639453 ± 0.015167 | 0.508789 ± 0.007143 |
| Ideal-shot mean ± SD P(optimum) | 0.001758 ± 0.001070 | 0.000195 ± 0.000437 |
| Ideal-shot optimum-count range per seed | 0–3 | 0–1 |
| Ideal-shot expected feasible objective | 22.059255 | 33.060653 |
| `TRANSPILED_RESOURCE` logical / active physical qubits | 12 / 12 | 16 / 16 |
| Stage 6 routed CZ | 132 | 275 |
| Stage 6 total depth / 2Q depth | 184 / 65 | 264 / 89 |

Per-seed ideal optimum counts were `[2,0,2,2,3]` for N3 and `[0,0,1,0,0]` for N4. Per-seed heuristic gaps were `[7,0,1,11,0]` and `[0,1,0,11,0]`. The full counts and trial telemetry remain in the baseline bundle.

## IBM Heron target and circuit readiness

The canonical frozen `ibm_fez` Heron target snapshot digest is `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0`. A read-only live observation at `2026-10-06T17:24:49Z` found backend version 1.3.37 active, 156 physical qubits, native CZ/RZ/SX/X/measurement support, and backend properties updated at `2026-10-06T19:16:47+03:00`. `live_backend_readiness.json` records this observation. Both committed measured QASM files passed live ISA, classical-register, and faulty-qubit checks. The read-only service quota check showed 576 of 600 seconds remaining at observation; neither status nor quota is reserved.

The fixed measured circuits are in `hardware_circuits/`, with SHA-256 and physical layouts in `measured_circuit_manifest.json`:

| Slot | QASM SHA-256 | Active physical qubits | CZ | Total depth with measurement | 2Q depth |
|---|---|---|---:|---:|---:|
| N3 anchor | `a5352a9a6988b32c8b16f5bbbf6a9738dc150a45d2fe8b6c57dc8499b334ee48` | `105,117,120,121,122,123,124,125,136,142,143,144` | 132 | 185 | 65 |
| N4 scaling | `8b31f2b67a7403de2abd7d1524e170d031e13508de439999c59c05d9c63ae17d` | `91,92,93,94,95,98,99,109,110,111,112,113,114,115,118,119` | 275 | 265 | 89 |

Each measured circuit uses the exact Stage 6 unmeasured routing and appends logical-to-physical measurements, preserving the 2Q resource counts and mapping. Stage 8/9 must recheck these **exact** QASM files against live target and faults. If incompatible, stop for review; do not silently reroute or shop for another backend.

## Proposed workload and cost exposure — not executed

The proposal is 5 independent SamplerV2 jobs × 1024 shots **per slot**: 10 jobs, 5120 shots per instance, 10,240 total hardware shots. Hardware RNG has no controlled seed. Each job would request a 50-second maximum QPU execution time, bounding the ten-job plan to 500 QPU seconds if all caps are reached. Twirling, dynamical decoupling, mitigation, and postselection remain off. No automatic retry or replacement is authorized. This matches M2's ideal-shot comparison size; M1's 12×256 budget is not inherited.

The account plan and actual billed seconds are unverified. IBM lists Pay-As-You-Go starting at $96 USD/minute, so 500 seconds would correspond to an **illustrative** $800 upper exposure at that starting rate; the actual plan may have different charging or quota treatment. Queue time is outside QPU usage accounting. Stage 8 must reconfirm quota, plan, rate, cap, and human acceptance before any dispatch. [IBM pricing](https://www.ibm.com/quantum/pricing), [QPU time limits](https://quantum.cloud.ibm.com/docs/en/guides/max-execution-time).

Expected artifacts: one execution-time raw record per job, job/submission IDs and timestamps, full backend properties and calibration snapshot, exact QASM/layout, independent decoded counts, per-job and pooled metrics, uncertainty analysis, and failure records. The proposed plan is machine-readable in `readiness_plan.json`.

## M1 provenance remediation and dry-run

`../implementations/m2_qpu_readiness/provenance.py` defines a lossless PrimitiveResult/BitArray-byte serializer, independently derives counts, validates all mandatory metadata, writes atomically, reloads raw bytes, and verifies SHA-256 integrity. Required fields are job ID, backend name/version, execution timestamp, full backend properties/calibration snapshot and timestamp, measured circuit/QASM and layout, execution options and shots, frozen policy ID, instance ID/digest, and software/runtime versions. Per-job raw capture must occur **at execution time** before any next job is dispatched. Stage 8 approval cannot rely on later provider retrieval.

`fixture_provenance.json` is a **local synthetic four-shot fixture**, explicitly marked `LOCAL_PROVENANCE_FIXTURE` and `hardware_evidence=false`. The persistence round trip, independent count replay, tamper detection, missing-properties failure, and changed-parameter failure passed. No hardware result is represented by the fixture. If required pre-dispatch provenance is unavailable, do not submit. If capture after a completed job fails, halt remaining jobs and record execution/provenance failure.

## Hardware comparison and claim contract

For each slot, independently decode raw `c` bitstrings and validate structural one-hot status, capacities, and objective. Preserve unmitigated `P(valid)`, `P(feasible)`, `P(optimum)`, enrichment, expected feasible objective, and `P(invalid)`/leakage. Report per-job and pooled 95% Wilson intervals for proportions and between-job variation; use a job-cluster bootstrap for conditional expected objective when feasible shots exist. Compare hardware to frozen statevector and ideal-shot values with signed differences and uncertainty. Keep exact and heuristic controls distinct. M2 has no canonical noise-model baseline.

Possible outcomes are reproduced useful optimization signal, degraded but measurable signal, failed preservation of useful signal, and execution/provenance failure. These descriptions do not create a quantum-advantage threshold. No hardware result may retune Stage 5 policy or erase Stage 6 weak transfer.

**No REAL_QPU job was submitted. No paid hardware shots were consumed. Stage 8 explicit human approval is required.**
