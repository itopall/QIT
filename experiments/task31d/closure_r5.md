# Task 31D-E2-R5 — Execution Boundary Hardening & Regression Preservation Closure Report

**Status:** `ACCEPTED / CLOSED`  
**Execution Class:** `EXECUTION_BOUNDARY_HARDENING / REGRESSION_PRESERVATION / NON_CONSUMING_TESTS`  
**Date:** 2026-10-15  
**PRE_HEAD:** `d16dcd15cf2545331e5d47fd598e4e641dbfacfb`  
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md)
- [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)
- Historical Closures: [`closure.md`](closure.md), [`closure_r1.md`](closure_r1.md), [`closure_r2.md`](closure_r2.md), [`closure_r3.md`](closure_r3.md), [`closure_r4.md`](closure_r4.md)

---

## 1. Executive Summary & Acceptance Distinctions

Task 31D-E2-R5 addresses the root causes of the two HIGH audit findings identified in the independent R4 acceptance audit:
- **Finding R4-01:** Production cgroup manager injection bypass.
- **Finding R4-02:** Direct quantum evaluator invocation outside guarded execution.

All execution boundary protections are hardened with defense-in-depth kernel containment verification. All previously accepted scientific artifacts, budget semantics, startup barrier protections, and working functionality are fully preserved.

### 1.1 Four-Way Acceptance Distinction
- **`STATIC_IMPLEMENTATION_COMPLETE`:** **CONFIRMED**. Custom manager injection is rejected upfront across production ledger and real evaluator paths in [`harness.py`](harness.py#L226-L248) and [`resource_guard.py`](resource_guard.py#L485-L505); independent kernel-enforced execution containment is verified via `verify_execution_boundary()` in [`resource_guard.py`](resource_guard.py#L380-L465) and invoked prior to statevector allocation in [`evaluator.py`](evaluator.py#L220-L225).
- **`MOCK_VERIFIED`:** **CONFIRMED**. 138/138 automated mock tests in [`test_harness.py`](test_harness.py) (including 15 new R5 regression tests) pass cleanly in ~8.1 seconds.
- **`HOST_CGROUP_DELEGATION_VERIFIED_READ_ONLY`:** **CONFIRMED**. Linux kernel 6.8.0-generic, unified cgroup2 hierarchy mounted at `/sys/fs/cgroup`, and valid delegated user control subtree at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice` with `memory` and `pids` controllers enabled. Exactly 0 host cgroup control files were mutated.
- **`PRODUCTION_RUNTIME_NOT_EXECUTED`:** **CONFIRMED**. Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy; production SQLite ledger `experiments/task31d/budget.sqlite3` does **NOT** exist; zero production authorization tokens or signing secrets created.

---

## 2. Root Cause Analysis & Findings Resolution

### 2.1 Finding R4-01: Production Cgroup Manager Injection Bypass (CLOSED)

#### Root Cause
In R4, `harness.py:execute_campaign` and `resource_guard.py:run_guarded_computation` accepted caller-supplied `cgroup_manager` instances. The condition `if enforce_hard_limit is False and cgroup_manager is None:` treated the presence of any caller-supplied object (`cgroup_manager is not None`) as sufficient to bypass hard enforcement, allowing a mock or dummy manager to be passed to production execution or with the real evaluator. Furthermore, evaluator detection relied on simple string checks (`getattr(target_fn, "__name__", "") == "execute_quantum_evolution"`), which could be evaded via function aliases or wrappers.

#### Architecture & Before/After Call Paths
- **Before:**
  ```text
  Caller -> execute_campaign(cgroup_manager=MockManager(), evaluator=real)
         -> run_guarded_computation(cgroup_manager=MockManager())
         -> MockManager.create_worker_cgroup() [Fake cgroup in /tmp, no kernel memory.max!]
  ```
- **After:**
  ```text
  Caller -> execute_campaign(evaluator=real OR budget=PRODUCTION_LEDGER_PATH)
         -> Assert cgroup_manager is None (fails closed with ResourceMonitorError if injected)
         -> Assert enforce_hard_limit is True (fails closed if False)
         -> Assert guarded is True (fails closed if False)
         -> Test flags (allow_custom_ledger_for_test) CANNOT bypass manager injection checks
         -> run_guarded_computation(target_fn=real)
            -> Assert cgroup_manager is None
            -> Forces trusted CgroupV2Manager(fs_prefix="/sys/fs/cgroup")
            -> Robust evaluator introspection: is_real_quantum_evaluator() unwraps __wrapped__,
               __qualname__, and object identity to prevent evasion
  ```

#### File:Line Evidence
1. **`experiments/task31d/harness.py:226-248`:**
   - Detects real evaluator via `is_real_quantum_evaluator(evaluator_callable)` or production ledger path.
   - Raises `ResourceMonitorError` immediately if `cgroup_manager is not None`.
   - Raises `ResourceMonitorError` immediately if `guarded is False` or `enforce_hard_limit is False`.
   - Forces `effective_guarded = True` and `effective_hard_limit = True`.
2. **`experiments/task31d/harness.py:299-302`:**
   - Explicitly passes `cgroup_manager=None` when `is_real_evaluator or is_production_ledger`.
3. **`experiments/task31d/resource_guard.py:485-505`:**
   - In `run_guarded_computation`: If `is_real_quantum_evaluator(target_fn)`:
     - `cgroup_manager is not None` raises `ResourceMonitorError`.
     - `not enforce_hard_limit` raises `ResourceMonitorError`.
4. **`experiments/task31d/resource_guard.py:605-610`:**
   - Enforces construction of trusted `CgroupV2Manager()` for real quantum evolution.

---

### 2.2 Finding R4-02: Direct Quantum Evaluator Invocation Outside Guarded Execution (CLOSED)

#### Root Cause
In R4, possession of an authenticated `QuantumExecutionCapability` allowed a caller to invoke `execute_quantum_evolution(prepared, capability)` directly in the host process, completely outside `run_guarded_computation`. The evaluator validated authorization claims and transitioned SQLite reservation to `ADMITTED`, but did not check kernel resource containment before proceeding to allocate statevectors and simulate quantum circuits.

#### Architecture & Before/After Call Paths
- **Before:**
  ```text
  Caller in Host Process -> execute_quantum_evolution(prepared, capability)
                         -> verify_execution_capability() [Admitted in SQLite]
                         -> Statevector.from_instruction() [EXECUTED ON HOST WITHOUT GUARDS!]
  ```
- **After:**
  ```text
  Caller in Host Process -> execute_quantum_evolution(prepared, capability)
                         -> verify_execution_capability() [Durable admission: CLAIMED -> ADMITTED]
                         -> verify_execution_boundary() [FAIL CLOSED!]
                            1. Reads /proc/self/cgroup -> must be 0::<relpath>
                            2. Checks cgroup identity -> leaf name MUST start with "qit_worker_"
                            3. Checks /sys/fs/cgroup/<relpath> directory exists
                            4. Checks /sys/fs/cgroup/<relpath>/cgroup.procs contains current pid
                            5. Checks /sys/fs/cgroup/<relpath>/memory.max == "1073741824" (1024 MiB)
                            -> In host process, leaf is app.slice / snap.code / etc., NOT qit_worker_
                            -> Raises ResourceMonitorError BEFORE ANY STATEVECTOR ALLOCATION
                         -> ZERO quantum evolution occurs!
                         -> Capability is consumed and DB is ADMITTED; retries permanently rejected!
  ```

#### File:Line Evidence
1. **`experiments/task31d/resource_guard.py:380-465` (`verify_execution_boundary`):**
   - Implements fail-closed kernel-exposed containment check inspecting `/proc/self/cgroup`, `/sys/fs/cgroup/<relpath>/cgroup.procs`, and `/sys/fs/cgroup/<relpath>/memory.max`.
   - Validates dedicated worker cgroup naming convention (`qit_worker_*`).
   - Validates that current process PID is attached.
   - Validates exact 1024 MiB memory hard ceiling (`DEFAULT_MAX_RSS_BYTES = 1073741824`).
2. **`experiments/task31d/evaluator.py:220-225`:**
   - Unconditionally calls `verify_execution_boundary()` immediately following `verify_execution_capability()`.
   - Fails closed before `ev_start = time.perf_counter()`, `build_initial_w_state_circuit()`, or `Statevector` construction.
3. **`experiments/task31d/test_harness.py:2550-2595` (`test_130` & `test_136`):**
   - Proves statevector instructions are never invoked when called outside guarded worker.
   - Proves reservation remains `ADMITTED`, ensuring single-use protection and blocking retries.

---

## 3. Test Suite & Verification Evidence

All 138 tests in [`experiments/task31d/test_harness.py`](test_harness.py) pass cleanly in ~8.1 seconds:

```text
============================= 138 passed in 8.12s ==============================
```

### Complete Test Structure:
- **Tests 1–20:** Task 31D-I fixture integrity, QUBO verification, and budget caps.
- **Tests 21–44:** Task 31D-E1 monotonic lifecycle, crash durability, authorization checks.
- **Tests 45–64:** Task 31D-E2-R1 execution boundary and capability security defenses.
- **Tests 65–93:** Task 31D-E2-R2 statistical inference and sampled resource supervision.
- **Tests 94–116:** Task 31D-E2-R3 final integration, cgroup limits, and Baptista–Pike exact CI tests.
- **Tests 117–123:** Task 31D-E4 hard limit activation, startup barrier EOF validation, and production invariants.
- **Tests 124–138 (New R5 Regression Suite):**
  - `test_124`: Custom cgroup manager injection rejected on production ledger.
  - `test_125`: Custom cgroup manager injection rejected with real evaluator in harness & guard.
  - `test_126`: Test-only flag `allow_custom_ledger_for_test` cannot override custom manager prohibition.
  - `test_127`: Test-only flag cannot disable hard limit enforcement for real evaluator.
  - `test_128`: Test-only flag cannot disable guarded subprocess execution for real evaluator.
  - `test_129`: Trusted manager selection enforced; introspection unwraps wrappers and rejects mocks.
  - `test_130`: Direct evaluator call in host process fails closed before statevector allocation.
  - `test_131`: Valid capability does not bypass kernel resource isolation.
  - `test_132`: Incorrect cgroup identity (`app.slice` instead of `qit_worker_*`) fails closed.
  - `test_133`: Missing `memory.max` in cgroup hierarchy fails closed.
  - `test_134`: Incorrect `memory.max` (e.g. 512 MiB or `max`) fails closed.
  - `test_135`: Failed worker attachment (PID not in `cgroup.procs`) fails closed.
  - `test_136`: Single-use admission preserved; failure at boundary leaves `ADMITTED` and blocks retry.
  - `test_137`: Conforming worker cgroup hierarchy satisfies execution boundary check.
  - `test_138`: Zero real QAOA statevector evaluations and zero production artifacts after suite execution.

---

## 4. Cryptographic & Protocol Invariance

1. **Git Revision:** PRE_HEAD `d16dcd15cf2545331e5d47fd598e4e641dbfacfb`.
2. **Historical Ledgers:**
   - Task 29H SHA-256: `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8` (Verified)
   - Task 30D SHA-256: `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303` (Verified)
3. **Frozen Task 31A Manifests:** All 6 documents match frozen manifest SHA-256 `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`.
4. **Frozen Task 31B Fixtures:** All 32 fixtures match [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json).
5. **Frozen Task 31C Baseline:** Preserved unchanged in `experiments/task31c/classical_results.json` (`6e19f8226697705a61ed9dc2afd86efc359add80a5051b4e2650f7e7edf900ed`).
6. **Task 31D Production SQLite:** `experiments/task31d/budget.sqlite3` does **NOT** exist.
7. **Task 31D Authorization Artifact:** `experiments/task31d/authorization.json` does **NOT** exist.

---

## 5. Remaining Runtime Limitations & Production Authorization Status

1. **Host Cgroup v2 Delegation Prerequisite:** While read-only inspection confirmed Linux 6.8.0-generic and user delegation availability at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice`, actual runtime subcgroup creation occurs strictly during guarded supervisor execution under production authorization.
2. **No Real Experiment Authorization:** Real QAOA statevector evolution on production fixtures remains strictly prohibited and fail-closed.
3. **Single Local Commit:** Per Task 31D-E2-R5 protocol, exactly one local commit seals these fixes.

**Production Execution Authorization Status: `NOT_AUTHORIZED`**  
**Next Gate: `TASK31D_E2_R5_FINAL_READ_ONLY_ACCEPTANCE_AUDIT`**
