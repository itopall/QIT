# Handoff: M2 Instance Set Freeze (Stage 3 Complete)

Date: 2026-10-06
From: Instance Set Canonicalization Agent
To: Next Execution / Orchestration Agent
Subject: M2 Stage 3 INSTANCE_SET_FREEZE Sealed; Opening Gate for Stage 4 DEV Execution & Profiling

---

## 1. Summary of Completed Work (Stage 3 Only)

The canonical instance set for Milestone 2 has been cryptographically sealed and verified under the accepted Stage 1 protocol rules and Stage 2 generation outputs:

1. **Canonical Instance Catalog Sealed**:
   - Catalog: `sources/QIT_M2_INSTANCES.json`
   - Canonicalization format ID: `qit-m2-canonical-instances-json-v1`
   - Manifest SHA-256 Digest:
     **`3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f`**
   - 25 / 25 matrix slots sealed with unique canonical instance IDs and unique per-instance SHA-256 digests.

2. **Stage 2 Reproduction & Audit**:
   - Clean reproduction from frozen Stage 1 configuration reproduces 100% byte-identical instances, attempt logs, and validation reports.
   - Provenance chain unbroken: Matrix slot -> Initial candidate seed -> Logged attempts/rejections -> Accepted seed -> Accepted payload -> Canonical instance ID -> Per-instance digest -> Manifest digest.
   - Independent validation (exhaustive enumeration + HiGHS ILP) confirmed 25/25 instances pass gates G1–G5 with unique optimum $g^* = 1$.

3. **REAL_QPU Target Slot Bindings Sealed**:
   - `SLOT-EVAL-N3-MED-01` -> `ra_n3_medium_s20271021` (SHA-256: `d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df`)
   - `SLOT-EVAL-N4-MED-01` -> `ra_n4_medium_s20271021` (SHA-256: `3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301`)
   - Pre-pinned by metadata during Stage 1; zero outcome-based substitution occurred.

4. **DEV/EVAL Firewall Active**:
   - DEV instances (`SLOT-DEV-*`, 4 instances) are unlocked for Stage 4 execution.
   - EVAL instances (`SLOT-EVAL-*`, 21 instances) remain strictly **LOCKED** behind the EVAL firewall.
   - EVAL instances must not be used to calibrate QAOA parameters or choose transpiler settings.
   - REAL_QPU execution remains strictly **PROHIBITED** until explicit human authorization at Stage 8.

---

## 2. Canonical Artifacts Created / Updated

- Instance Catalog: [`sources/QIT_M2_INSTANCES.json`](file:///home/vest/QIT/sources/QIT_M2_INSTANCES.json)
- Decision Record: [`sources/decisions/DEC-0016-m2-instance-set-freeze.md`](file:///home/vest/QIT/sources/decisions/DEC-0016-m2-instance-set-freeze.md)
- Configuration: [`sources/QIT_M2_BENCHMARK_CONFIG.json`](file:///home/vest/QIT/sources/QIT_M2_BENCHMARK_CONFIG.json) (updated with sealed manifest digest and resolved hardware slot bindings)
- Workstream State: [`sources/workstreams/benchmark/STATE.md`](file:///home/vest/QIT/sources/workstreams/benchmark/STATE.md)
- Project State: [`sources/PROJECT_STATE.md`](file:///home/vest/QIT/sources/PROJECT_STATE.md)
- Tests: [`sources/implementations/instance_generator/test_stage3_instance_freeze.py`](file:///home/vest/QIT/sources/implementations/instance_generator/test_stage3_instance_freeze.py)

---

## 3. Next Lifecycle Gate

`STAGE_4_DEV_EXECUTION_AND_PROFILING_PENDING`

- Stage 3 is COMPLETE / FROZEN.
- Stage 4 will execute classical exact/heuristic baselines, statevector, and transpilation sweeps on DEV instances ONLY.
- DEV profiling is diagnostic adequacy telemetry and will not alter $K_{\text{budget}}$.
- REAL_QPU remains strictly prohibited.
