# Task 31D-E2-R4 — Hard-Limit Activation & Startup Barrier Closure Report

**Status:** `ACCEPTED / CLOSED`  
**Execution Class:** `HARD_LIMIT_ENFORCEMENT / STARTUP_BARRIER / NON_CONSUMING_TESTS`  
**Date:** 2026-10-15  
**PRE_HEAD:** `8e5cc0dd8e7bae16fd2a2a5c8d48bedf2c8badd5`  
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md)
- [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)
- Historical Closures: [`closure.md`](closure.md), [`closure_r1.md`](closure_r1.md), [`closure_r2.md`](closure_r2.md), [`closure_r3.md`](closure_r3.md)

---

## 1. Executive Summary & Acceptance Distinctions

Task 31D-E2-R4 implements mandatory Linux cgroup v2 hard memory ceiling activation in the production execution harness, closes the startup barrier synchronization EOF bypass, repairs test coverage for attachment ordering, and clarifies fixture dimension specifications across canonical documentation. All four pre-execution audit findings (FINDING-31D-E2-01 through FINDING-31D-E2-04) are fully resolved and verified by 123 non-consuming tests.

### 1.1 Four-Way Acceptance Distinction
- **`STATIC_IMPLEMENTATION_COMPLETE`:** **CONFIRMED**. Hard limit enforcement is explicitly required in production call paths in [`harness.py`](harness.py#L225-L245); startup barrier byte validation (`b"1"`) and EOF abortion are enforced in [`resource_guard.py`](resource_guard.py#L370-L410).
- **`MOCK_VERIFIED`:** **CONFIRMED**. 123/123 automated mock tests in [`test_harness.py`](test_harness.py) pass cleanly in ~6.5 seconds.
- **`HOST_CGROUP_DELEGATION_VERIFIED_READ_ONLY`:** **CONFIRMED**. Non-mutating host inspection verified Linux kernel 6.8.0-generic, unified cgroup2 hierarchy mounted at `/sys/fs/cgroup`, and valid delegated user control subtree at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice` with `memory` and `pids` controllers enabled. Zero cgroup control files were created or modified during tests.
- **`PRODUCTION_RUNTIME_NOT_EXECUTED`:** **CONFIRMED**. Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy; production SQLite ledger `experiments/task31d/budget.sqlite3` does **NOT** exist; zero production authorization tokens or HMAC secrets created.

---

## 2. Findings Resolution & Evidence References

### 2.1 Finding FINDING-31D-E2-01: Hard-Limit Activation & Production Invariant (CLOSED)
- **Defect:** `harness.py:261` previously invoked `run_guarded_computation` without passing `enforce_hard_limit=True`. Because `resource_guard.py` defaulted `enforce_hard_limit=False`, production execution silently relied on sampled RSS polling without cgroup v2 hard enforcement.
- **Resolution:**
  1. **Production-Mode Invariant in Harness:** In [`harness.py`](harness.py#L225-L245), whenever `budget_path == PRODUCTION_LEDGER_PATH` or `evaluator_callable is execute_quantum_evolution`:
     - `effective_guarded` is forced to `True`.
     - `effective_hard_limit` is forced to `True`.
     - Explicit attempts to pass `guarded=False` or `enforce_hard_limit=False` immediately fail closed with `ResourceMonitorError`.
  2. **Production-Mode Invariant in Resource Guard:** In [`resource_guard.py`](resource_guard.py#L356-L362), if `target_fn` is `execute_quantum_evolution` and `enforce_hard_limit` is not enabled (without a cgroup manager), it fails closed with `ResourceMonitorError`.
  3. **Mock Preservation:** Synthetic testing paths (`MockEvaluator`, `spy_evaluator`) on temporary ledgers default `enforce_hard_limit=False`, allowing tests to run without host cgroup mutation.

### 2.2 Finding FINDING-31D-E2-02: Startup Barrier EOF & Byte Validation (CLOSED)
- **Defect:** `resource_guard.py:371-375` previously executed `os.read(barrier_read_fd, 1)` without verifying the received byte, permitting an unattached worker to unblock and run if the supervisor crashed or closed the pipe on setup failure.
- **Resolution:**
  1. **Exact Byte Authorization:** In [`resource_guard.py`](resource_guard.py#L370-L410), the child worker reads the barrier release byte and asserts `barrier_byte == b"1"`. Interrupted reads are handled cleanly with `InterruptedError` retry loops.
  2. **Fail-Closed on EOF / Disconnection:** If the parent crashes or closes the descriptor without writing `b"1"`, `os.read()` returns `b""` (EOF). `barrier_authorized` evaluates to `False`, the child writes a `FATAL` payload, closes descriptors, and terminates immediately via `os._exit(1)`.
  3. **Zero Target Invocations on Barrier Abort:** The target payload (`target_fn`) is placed strictly after the authorization check, guaranteeing zero code execution if the barrier fails.

### 2.3 Finding FINDING-31D-E2-03: Fixture Dimension Documentation Clarification (CLOSED)
- **Defect:** R3 closure text and `README.md` previously claimed that production Task 31B fixtures feature $n \in \{28, 32\}$ binary decision variables, which conflicted with the actual frozen fixtures ($7 \le n \le 18$) and implied an infeasible 4–64 GiB statevector allocation.
- **Resolution:**
  1. **Clarification of $n$ vs. $N$:**
     - $n$: Number of binary QUBO variables and qubits per fixture ($7 \le n \le 18$, strictly bounded by Gate C1 $n \le 18$).
     - $N = 32$: Total frozen fixture count (16 Group A, 16 Group B).
     - $N \ge 28$: Preregistered shortfall threshold under SAP Section 5 for descriptive reporting.
     - Dense complex128 statevector memory: $2^n \times 16\text{ bytes} \le 2^{18} \times 16 = 4.0\text{ MiB}$ of raw amplitudes, well within the 1024 MiB cgroup limit.
  2. **README Updated:** Updated [`experiments/task31d/README.md`](README.md#L33) to state exact dimensions and statevector bounds.
  3. **Historical Invariance:** Historical `closure_r3.md` is preserved unmodified; this closure report documents the definitive reconciliation.

### 2.4 Finding FINDING-31D-E2-04: Test 107 Coverage Repair & New Mock Tests (CLOSED)
- **Defect:** Prior `test_107` called `run_guarded_computation` without enabling the cgroup manager, providing zero coverage for attachment ordering.
- **Resolution:**
  1. **Repaired Test 107:** [`test_harness.py`](test_harness.py#L2132-L2168) verifies that a mocked cgroup manager delay blocks the worker from starting before attachment verification is committed.
  2. **New Tests 117–123 Added:**
     - `test_117`: Startup barrier EOF terminates child with zero target execution.
     - `test_118`: Startup barrier invalid release byte (`b"0"`) terminates child with zero target execution.
     - `test_119`: Production harness selects hard cgroup enforcement across all 32 fixtures.
     - `test_120`: Explicit attempts to disable hard limits on production ledger fail closed with `ResourceMonitorError`.
     - `test_121`: Direct invocation of `execute_quantum_evolution` without `enforce_hard_limit=True` fails closed.
     - `test_122`: Mock execution remains non-consuming without cgroup mutation.
     - `test_123`: Production invariant preserves monotonic reservation state (`CLAIMED`) on setup abort.

---

## 3. Test Suite & Verification Evidence

All 123 tests in [`experiments/task31d/test_harness.py`](test_harness.py) pass cleanly:

```text
============================= 123 passed in 6.45s ==============================
```

### Test Suite Structure:
- **Tests 1–20:** Task 31D-I fixture integrity, QUBO verification, and budget caps.
- **Tests 21–44:** Task 31D-E1 monotonic lifecycle, crash durability, authorization checks.
- **Tests 45–64:** Task 31D-E2-R1 execution boundary and capability security defenses.
- **Tests 65–93:** Task 31D-E2-R2 statistical inference and sampled resource supervision.
- **Tests 94–116:** Task 31D-E2-R3 final integration, cgroup limits, and Baptista–Pike exact CI tests.
- **Tests 117–123:** Task 31D-E2-R4 hard limit activation, startup barrier EOF validation, and production invariants.

---

## 4. Cryptographic & Protocol Invariance

1. **Git Revision:** PRE_HEAD `8e5cc0dd8e7bae16fd2a2a5c8d48bedf2c8badd5`.
2. **Historical Ledgers:**
   - Task 29H SHA-256: `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8` (Verified)
   - Task 30D SHA-256: `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303` (Verified)
3. **Frozen Task 31A Manifests:** All 6 documents match frozen manifest SHA-256 `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`.
4. **Frozen Task 31B Fixtures:** All 32 fixtures match [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json).
5. **Frozen Task 31C Baseline:** Preserved unchanged in `experiments/task31c/classical_results.json`.
6. **Task 31D Production SQLite:** `experiments/task31d/budget.sqlite3` does **NOT** exist.
7. **Task 31D Authorization Artifact:** `experiments/task31d/authorization.json` does **NOT** exist.

---

## 5. Authorization Status & Next Gate

### Production Execution Authorization Status: **`NOT_AUTHORIZED`**
Real QAOA statevector evolution on production fixtures remains strictly prohibited.

**Next Gate:** **`TASK31D_E2_R4_FINAL_READ_ONLY_AUDIT_REQUIRES_HUMAN_AUTHORIZATION`**
