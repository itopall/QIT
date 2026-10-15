# Task 31D-E5.2 — Minimal Failure Export & Canonical CLI Default Closure Report
## Scoped Audit Gaps Resolution & Non-Consuming Mock Tests (No Real Experiment)

**Status:** `ACCEPTED / CLOSED`
**Execution Class:** `TARGETED_PRE_PRODUCTION_CLOSURE / NON_CONSUMING_MOCKS / SCIENTIFIC_BLINDING`
**Date:** 2026-10-15
**PRE_HEAD:** `94dbed3e03473d85d9c3115bf7a2c284f946db21`
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md)
- [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)
- Historical Closures: [`closure.md`](closure.md), [`closure_r1.md`](closure_r1.md), [`closure_r2.md`](closure_r2.md), [`closure_r3.md`](closure_r3.md), [`closure_r4.md`](closure_r4.md), [`closure_r5.md`](closure_r5.md), [`closure_e4.md`](closure_e4.md), [`closure_e4_1.md`](closure_e4_1.md)

---

## 1. Executive Summary & Acceptance Distinctions

Task 31D-E5.2 closes exactly two confirmed gaps identified in the Task 31D-E5.1 pre-production audit:
- **Gap G-E5-01:** Export partial results after the first fixture failure.
- **Gap G-E5-02:** Use `experiments/task31d/transfer_results.json` as the default export destination in production execute mode.

The existing stop-on-first-failure behavior, monotonic SQLite lifecycle, single-use reservation semantics, zero-refund/zero-retry rules, and frozen scientific parameters remain strictly unchanged.

### 1.1 Acceptance Verification Distinctions
- **`STATIC_IMPLEMENTATION_COMPLETE`:** **CONFIRMED**.
  1. [`experiments/task31d/harness.py`](harness.py#L341-L364) catches fixture failures during the sequential execution loop, performs a best-effort export of committed partial results via `TransferBudget.export_results_json()`, preserves secondary export failures without secret leakage, and re-raises the original exception.
  2. [`experiments/task31d/harness.py`](harness.py#L79,L443-L447,L549-L553) defines `DEFAULT_EXECUTE_EXPORT_PATH = (ROOT / "experiments/task31d/transfer_results.json").resolve()`, applies this canonical destination default strictly to production execute mode when no explicit `--export-json` is provided, validates safety before computation, preserves explicit overrides, and leaves inspect/test modes completely unaffected.
- **`MOCK_VERIFIED`:** **CONFIRMED**. All 188 automated tests in [`experiments/task31d/test_harness.py`](test_harness.py) (including 13 new tests, Tests 176–188) pass cleanly in ~11.3 seconds.
- **`HOST_CGROUP_DELEGATION_VERIFIED_READ_ONLY`:** **CONFIRMED**. Exactly 0 host cgroup control files were mutated.
- **`PRODUCTION_RUNTIME_NOT_EXECUTED`:** **CONFIRMED**. Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy; production SQLite ledger `experiments/task31d/budget.sqlite3` does **NOT** exist; production authorization `experiments/task31d/authorization.json` does **NOT** exist; production export artifact `experiments/task31d/transfer_results.json` does **NOT** exist; zero production HMAC tokens or signing secrets created.

---

## 2. Root Cause Analysis & Implementations

### 2.1 Gap G-E5-01: Partial Export on First Fixture Failure (CLOSED)

#### Root Cause
In Task 31D-E4.1, `execute_campaign()` in `harness.py` executed `budget.evaluate()` in an unwrapped loop. If a fixture failed (e.g. timeout, memory limit exceeded, numerical divergence, or evaluator error), `budget.evaluate()` committed the terminal status to SQLite and raised an exception. Because the loop was unwrapped, the exception immediately terminated `execute_campaign()` before derived JSON export could occur. While the SQLite ledger preserved all completed records and consumed credits, derived JSON export was skipped entirely.

#### Architecture & Implementation
[`experiments/task31d/harness.py`](harness.py#L265-L365):
1. **Loop Error Containment:** The sequential fixture loop over `AUTHORIZED_FIXTURES` is wrapped in a `try...except Exception as exc:` block.
2. **Stop-on-First-Failure Preservation:** The first failure immediately transfers control to the `except` block. No subsequent fixtures are ever evaluated, reserved, claimed, or admitted.
3. **Partial Export Trigger:** In the `except` block, if `export_json_path` was specified, `budget.export_results_json(output_path=export_json_path, metadata=...)` is called.
4. **Metadata Integrity:** Exported metadata marks:
   - `campaign_status`: `"FAILED"`
   - `confirmatory_analysis`: `"INCOMPLETE_OR_UNAVAILABLE"`
   - `failed_fixture_id`: identifier of the failed fixture
   - `failure_type`: `type(exc).__name__`
   This prevents any partial campaign export from being misconstrued as a full or successful campaign.
5. **Secondary Export Failure Isolation:** If `export_results_json()` itself raises an `Exception` (e.g. disk full), that exception is caught, logged to `sys.stderr` without exposing secrets, and attached to `exc.export_error` as secondary diagnostic information.
6. **Authoritative Exception Re-Raising:** The original fixture failure `exc` is unconditionally re-raised.
7. **BaseException Excluded:** Only `Exception` is caught; `KeyboardInterrupt`, `SystemExit`, and other `BaseException` variants terminate normally without attempting uncoordinated filesystem writes.

---

### 2.2 Gap G-E5-02: Production Execute-Mode Canonical Export Default (CLOSED)

#### Root Cause
In Task 31D-E4.1, `harness.py:main()` defined `--export-json` with default `None`. If an operator ran production execute mode without passing an explicit `--export-json`, derived JSON results were not exported to the standard project location `experiments/task31d/transfer_results.json`.

#### Architecture & Implementation
[`experiments/task31d/harness.py`](harness.py#L79,L443-L447):
1. **Canonical Path Constant:**
   `DEFAULT_EXECUTE_EXPORT_PATH = (ROOT / "experiments/task31d/transfer_results.json").resolve()`
2. **Execute-Mode Scoping:**
   In `run_execute()`, when `export_json_path is None`, it defaults to `DEFAULT_EXECUTE_EXPORT_PATH`.
3. **Explicit Override Preservation:**
   When a caller or CLI operator passes `--export-json <custom_path>`, `run_execute()` resolves and uses that explicit path.
4. **Inspect and Test Modes Unaffected:**
   Neither `run_inspect()` nor `run_test()` calls `run_execute()` or references `DEFAULT_EXECUTE_EXPORT_PATH`. They do not create or write to `experiments/task31d/transfer_results.json`.
5. **Path Validation Barrier:**
   `validate_safe_export_path(target_export_path, PRODUCTION_LEDGER_PATH)` is executed at the very entry of `run_execute()`, ensuring the destination is safe before any authorization checking or campaign execution.

---

## 3. Scientific Analysis Safety Verification

A partial campaign must never produce a false confirmatory claim:
1. `analyze_transfer_results()` in [`experiments/task31d/analysis.py`](analysis.py#L554-L572) checks `len(fixtures_results) < TOTAL_PLANNED_FIXTURES (32)`.
2. When shortfall is detected, it returns status `INCOMPLETE_CONFIRMATORY_DATA`.
3. Confirmatory inferential claims are explicitly revoked:
   - `primary_test.decision = "INCONCLUSIVE_INCOMPLETE_DATA"`
   - `secondary_tests.gate_status = "LOCKED"`
4. Zero secondary confirmatory tests ($T_1, T_2, T_3$) are evaluated on incomplete data.
5. In `harness.py`, `execute_campaign()` re-raises the failure exception and does not return a normal `PASS` dict.
6. The partial export JSON metadata declares `confirmatory_analysis: "INCOMPLETE_OR_UNAVAILABLE"` and `campaign_status: "FAILED"`.

---

## 4. Test Coverage Matrix (Tests 176–188)

13 targeted automated unit and integration tests were added to [`experiments/task31d/test_harness.py`](test_harness.py):

| Test ID | Requirement Verified | Evidence Classification | Result |
| :--- | :--- | :---: | :---: |
| `test_176` | First fixture failure immediately stops campaign loop | `COVERED_BY_MOCK` | **PASS** |
| `test_177` | No later fixture evaluation or reservation after failure | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_178` | Successful partial export after fixture failure | `COVERED_BY_MOCK` | **PASS** |
| `test_179` | Exact completed-result count in partial export JSON | `COVERED_BY_MOCK` | **PASS** |
| `test_180` | Original exception type and message preserved and re-raised | `COVERED_BY_MOCK` | **PASS** |
| `test_181` | Export failure does not mask original fixture failure | `COVERED_BY_MOCK` | **PASS** |
| `test_182` | No retry or refund; failed fixture permanently spent | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_183` | Existing failed ledger cannot restart failed fixture | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_184` | Execute mode defaults export destination to canonical path | `COVERED_BY_MOCK` | **PASS** |
| `test_185` | Execute mode honors explicit `--export-json` override | `COVERED_BY_MOCK` | **PASS** |
| `test_186` | Inspect and test modes unaffected by execute default export path | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_187` | No false confirmatory success on incomplete data | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_188` | Zero real QAOA and zero production artifacts after E5.2 suite | `COVERED_BY_STATIC_ASSERTION` | **PASS** |

Total test suite: **188 passed in ~11.3 seconds**.

---

## 5. Cryptographic & Scientific Invariance

1. **Git Revision:** PRE_HEAD `94dbed3e03473d85d9c3115bf7a2c284f946db21`.
2. **Historical Ledgers:**
   - Task 29H SHA-256: `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8` (Verified)
   - Task 30D SHA-256: `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303` (Verified)
3. **Frozen Task 31A Manifests & Documents:**
   - `experiments/task31a/freeze_manifest.md`: `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d` (Verified)
   - `experiments/task31a/preregistration.md`: `617b5ccebf80793ad44eb42d806091a8b2ec987bde59360bb1021a90a15c80de` (Verified)
   - `experiments/task31a/statistical_analysis_plan.md`: `d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc` (Verified)
   - `experiments/task31a/fixture_design.md`: `363f99b84c362ada76a9c41628798e9834ce6b8c0745d19c8170f2e60a9f273f` (Verified)
   - `experiments/task31a/resource_budget.md`: `d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f` (Verified)
   - `experiments/task31a/resource_budget_erratum_v1.md`: `972be3a807477378512ef1a44ee0f420d4c2f4210d21a03d054114b929b8efee` (Verified)
   - `experiments/task31a/statistical_analysis_plan_erratum_v1.md`: `9c3314247b19ca7b3b72f867e03ca11ad74033f0b5bbda2994ea1bda350f770f` (Verified)
4. **Frozen Task 31B Fixtures:** All 32 fixtures match [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json) (`340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7`).
5. **Frozen Task 31C Baseline:** Preserved unchanged in `experiments/task31c/classical_results.json` (`6e19f8226697705a61ed9dc2afd86efc359add80a5051b4e2650f7e7edf900ed`).
6. **Production Artifacts Absent:**
   - `experiments/task31d/budget.sqlite3`: **DOES NOT EXIST**.
   - `experiments/task31d/authorization.json`: **DOES NOT EXIST**.
   - `experiments/task31d/transfer_results.json`: **DOES NOT EXIST**.
7. **Host Cgroup Integrity:** Zero host cgroups mutated, zero leaked worker subcgroups.

---

## 6. Explicit Statement on Quantum Evaluations

**Exactly zero (0) real QAOA statevector evaluations, zero circuit transpilations, zero QPU evaluations, and zero shot-based simulations were performed during Task 31D-E5.2.**

---

## 7. Next Gate

**`TASK31D_E5_FINAL_HUMAN_AUTHORIZATION_PREPARATION`**
