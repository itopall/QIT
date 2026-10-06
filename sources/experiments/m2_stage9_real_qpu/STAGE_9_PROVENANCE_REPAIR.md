# QIT M2 Stage 9 — Result-Time Provenance Persistence Repair and Validation

Status: `STAGE_9_PROVENANCE_REWORK_READY_FOR_REVIEW`
Stage 9 Status: `REWORK_REQUIRED` (pending orchestrator review and authorization)
Date: 2026-10-06
Quantum Advantage Claim: `NONE`

## Executive Summary

On 2026-10-06, during Stage 9 controlled REAL_QPU execution, authorized N3 repeat 1 job `db2j7c42ljfc73d4ij4g` completed on `ibm_fez` (1,024 shots). Immediately upon completion, `persist_record` failed because provider metadata and primitive structures contained non-JSON Python objects (`datetime.datetime` within backend properties and `ExecutionSpans` / `DoubleSliceSpan` within PrimitiveResult metadata). This triggered an execution-time provenance failure and immediate halt under DEC-0019.

This repair strengthens and hardens the offline provenance persistence layer (`sources/implementations/m2_qpu_readiness/provenance.py`) without modifying scientific policies, parameters, or historical classifications. It establishes deterministic type-annotated canonical serialization, fail-closed behavior on unsupported types and non-finite floats, result-time atomicity with multi-stage state transitions, and process-restart safety.

No REAL_QPU jobs were submitted during this repair. Job `db2j7c42ljfc73d4ij4g` remains classified strictly as `POST_EXECUTION_PROVENANCE_RECOVERY`.

---

## 1. Exact Reproduced Failure and Root Cause

### Reproduction Details
- **Exact failing call**: `json.dumps(metadata, ...)` inside `canonical(metadata)` called by `_metadata_check(metadata)`, and `canonical(raw)` called by `serialize_raw(result)`.
- **Failing object types**:
  1. `datetime.datetime` inside `metadata['backend_properties_snapshot']['last_update_date']` and nested gate/qubit/general property dictionaries.
  2. `qiskit_ibm_runtime.execution_span.execution_spans.ExecutionSpans` containing `DoubleSliceSpan` inside `result.metadata['execution']['execution_spans']`.
- **Why Stage 7 synthetic fixtures did not expose it**:
  The Stage 7 test fixtures in `sources/implementations/m2_qpu_readiness/test_readiness.py` used pre-sanitized synthetic metadata where timestamps were ISO strings (`'2000-01-01T00:00:00Z'`) and synthetic primitives where metadata was plain dicts (`{'fixture_schema': 'sampler-v2-compatible'}`). Live Qiskit Runtime objects were not passed through the Stage 7 test pipeline.

### Root Cause Statement
The Stage 7 result-time serializer assumed plain JSON-serializable types for all metadata dictionaries and PrimitiveResult metadata, relying on strict `json.dumps` without provider type mapping. While `execute_stage9.py` used `default=str` for auxiliary logs, `provenance.py` correctly avoided `default=str` but lacked a structured type-preservation handler for native Qiskit/IBM Runtime types. Consequently, when live provider objects were returned, standard JSON encoding raised `TypeError`.

---

## 2. Persistence Architecture and Type Coverage

The persistence layer was enhanced with:
1. `canonical_form(obj)`: A recursive transformation into canonical JSON-compatible structures with explicit type tags (`{"__type__": ...}`) for non-primitive types.
2. `restore_canonical(obj)`: Reconstructs exact runtime objects during record reloading.
3. Strict fail-closed semantics:
   - Unsupported types raise `TypeError`.
   - Non-finite floats (`NaN`, `Infinity`) raise `ValueError`.
   - Dict keys must be string/primitive.
   - Blanket `default=str` serialization is explicitly rejected.

### Supported Types Matrix

| Type Category | Specific Types | Canonical Tag | Round-Trip / Determinism |
|---|---|---|---|
| Primitives | `None`, `bool`, `int`, `float`, `str` | Native JSON | Exact |
| NumPy scalars | `np.bool_`, `np.integer`, `np.floating` | Coerced to native JSON primitive | Exact numeric value |
| Complex numbers | `complex`, `np.complexfloating` | `{"__type__": "complex", "real": ..., "imag": ...}` | Exact (finite only) |
| Binary data | `bytes`, `bytearray` | `{"__type__": "bytes", "data_base64": ...}` | Base64 lossless |
| Timestamps | `datetime.datetime` (aware/naive), `datetime.date`, `datetime.time` | `{"__type__": "datetime" / "date" / "time", "iso": ...}` | ISO 8601 UTC-normalized |
| Enumerations | `enum.Enum` | `{"__type__": "Enum", "enum_class": ..., "name": ..., "value": ...}` | Exact enum name & value |
| Sequences | `tuple`, `list` | `{"__type__": "tuple", ...}` / JSON list | Exact sequence order |
| Sets | `set`, `frozenset` | `{"__type__": "set" / "frozenset", "items": [...]}` | Deterministically sorted items |
| NumPy arrays | `np.ndarray` | `{"__type__": "ndarray", "shape": ..., "dtype": ..., "data_base64": ...}` | C-order byte-exact base64 |
| IBM Runtime | `ExecutionSpans`, `DoubleSliceSpan` | `{"__type__": "ExecutionSpans" / "DoubleSliceSpan", ...}` | Exact spans, slices, and datetimes |

---

## 3. Result-Time Atomicity and State Progression

The result capture path was strengthened to enforce atomic, verified state transitions:
1. `JOB_COMPLETED_PROVIDER_SIDE`: Job completed on provider hardware.
2. `RESULT_CAPTURE_IN_PROGRESS`: Staged state written to `.capture_state` before persistence.
3. Durable write: Atomic write to temporary file with `fsync`, linked to target path.
4. Independent verification: `load_record` re-reads the persisted file from disk, verifies raw result SHA-256, record body SHA-256, BitArray reconstruction, and independent count derivation.
5. `PROVENANCE_PERSISTED_AND_VERIFIED`: Only written to `.capture_state` after verification passes.
6. Partial writes, missing fields, or digest mismatches fail closed immediately. Target files cannot be overwritten (`FileExistsError`).

---

## 4. Restart Safety and Free-Plan Guards

- **Restart Idempotency**:
  - Scanning existing submissions reveals exactly 1 submitted job (`01_SLOT-EVAL-N3-MED-01_repeat_1`, ID `db2j7c42ljfc73d4ij4g`).
  - No automatic retry of job 1 is authorized or permitted.
  - Remaining authorized workload is deterministically computed as **exactly 9 jobs**.
  - The next authorized repeat is deterministically `02_SLOT-EVAL-N3-MED-01_repeat_2`.
  - Process restart does not duplicate submissions.
- **Free-Plan Guard Verification**:
  - Requires authorized CRN `open-instance`.
  - Enforces `plan == 'open'`.
  - Enforces `pricing_type == 'free'`.
  - Enforces operational active backend `ibm_fez`.
  - Enforces sufficient quota (`remaining_seconds >= remaining_jobs * 50`).
  - Rejects paid instances, non-free plans, and fallback routing.
- **Read-Only Account Observation**:
  - Current consumed quota: 26 seconds.
  - Remaining free quota: 574 seconds (sufficient for 9 jobs × 50s = 450s).

---

## 5. Historical Job Classification Preserved

In accordance with DEC-0019:
- Completed job `db2j7c42ljfc73d4ij4g` remains strictly classified as:
  `evidence_class = POST_EXECUTION_PROVENANCE_RECOVERY`
  `satisfies_mandatory_result_time_capture = false`
- The repair does NOT promote or rewrite this historical record into compliant `REAL_QPU` evidence.
- Stage 6 remains `WEAK_OUT_OF_SAMPLE_TRANSFER`.
- Quantum Advantage Claim remains `NONE`.

---

## 6. Verification and Regression Test Suite

All 76 repository tests pass cleanly:
- `test_stage9_persistence_repair.py`: 7 passed (type coverage, fail-closed, db2j7c42ljfc73d4ij4g replay, atomicity, historical preservation, restart safety, free-plan guards).
- `test_stage9_stop.py`: 3 passed (DEC-0019 stop verification).
- `test_readiness.py`: 5 passed (Stage 7 readiness contracts).
- `test_stage6_eval.py`: 5 passed (Stage 6 baselines).
- `test_stage5_freeze.py`: 5 passed (Stage 5 freeze contracts).
- All gate-level, instance generation, dev profiler, and encoding probe tests: 51 passed.
Total: **76 passed**.
