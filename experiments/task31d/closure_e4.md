# Task 31D-E4 — Production Execution Integration Closure Report
## Scoped Code + Mock Tests + Documentation Only (No Real Experiment)

**Status:** `ACCEPTED / CLOSED`
**Execution Class:** `PRODUCTION_EXECUTION_INTEGRATION / NON_CONSUMING_MOCKS / SCIENTIFIC_BLINDING`
**Date:** 2026-10-15
**PRE_HEAD:** `438bdaeecbb78d32cf9e582c700537dc6c3401ad`
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md)
- [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)
- Historical Closures: [`closure.md`](closure.md), [`closure_r1.md`](closure_r1.md), [`closure_r2.md`](closure_r2.md), [`closure_r3.md`](closure_r3.md), [`closure_r4.md`](closure_r4.md), [`closure_r5.md`](closure_r5.md)

---

## 1. Executive Summary & Acceptance Distinctions

Task 31D-E4 completes the production execution integration for the Task 31 benchmark campaign, replacing the intentional `run_execute()` placeholder with an authorization-gated production entry point. All execution paths are wired to canonical endpoints under fail-closed security constraints without activating or executing any real QAOA statevector simulations.

### 1.1 Four-Way Acceptance Distinction
- **`STATIC_IMPLEMENTATION_COMPLETE`:** **CONFIRMED**. The unconditional `NotImplementedError` in `run_execute()` has been replaced in [`experiments/task31d/harness.py`](harness.py#L358-L425) with a narrow, fail-closed integration binding human authorization, exact revision HEAD, frozen fixture inventory, algorithm parameters, canonical production SQLite ledger path, mandatory cgroup v2 hard limits, subprocess containment, and single-use monotonic budget guards.
- **`MOCK_VERIFIED`:** **CONFIRMED**. All 155 automated tests in [`experiments/task31d/test_harness.py`](test_harness.py) (including 17 new Task 31D-E4 integration tests, Tests 139–155) pass cleanly in ~8.4 seconds.
- **`HOST_CGROUP_DELEGATION_VERIFIED_READ_ONLY`:** **CONFIRMED**. Unified cgroup v2 hierarchy at `/sys/fs/cgroup` and delegated user control subtree at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice` inspected read-only. Exactly 0 host cgroup control files were mutated.
- **`PRODUCTION_RUNTIME_NOT_EXECUTED`:** **CONFIRMED**. Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy; production SQLite ledger `experiments/task31d/budget.sqlite3` does **NOT** exist; zero production authorization tokens or signing secrets created.

---

## 2. Production Integration Architecture & Call Graph

The complete production execution path is mapped from CLI invocation to statistical report generation:

```mermaid
flowchart TD
    CLI["CLI / main() --mode execute"] --> GateAuth["Authorization Validation (validate_authorization)"]
    GateAuth --> InvariantsCheck["Production Invariants Check (guarded=True, hard_limit=True, manager=None)"]
    InvariantsCheck --> CampaignInit["Campaign Orchestration (execute_campaign)"]
    CampaignInit --> FixtureLoop["Iterate 32 Authorized Fixtures (fixture_01..fixture_32)"]
    FixtureLoop --> CheckExisting{"Result in SQLite?"}
    CheckExisting -- Yes --> SkipEval["Reuse Committed Result"]
    CheckExisting -- No --> PrepClassical["Classical Preparation (prepare_classical_structures)"]
    PrepClassical --> BudgetEval["TransferBudget.evaluate()"]

    subgraph IrreversibleBudgetTransition ["First Irreversible State Transition"]
        BudgetEval --> Step1Commit["BEGIN IMMEDIATE: used = used + 1, status = RESERVED (Disk Commit)"]
    end

    Step1Commit --> CapabilityClaim["TransferBudget.claim_execution_capability()"]
    CapabilityClaim --> GuardedSubproc["run_guarded_computation()"]

    subgraph SupervisorIsolation ["Guarded Supervisor Boundary"]
        GuardedSubproc --> ForkWorker["os.fork() Child Worker"]
        ForkWorker --> CgroupSetup["CgroupV2Manager: create worker cgroup & memory.max=1024MiB"]
        CgroupSetup --> PidAttach["Attach child PID to cgroup.procs"]
        PidAttach --> BarrierRelease["Write b'1' to Startup Barrier Pipe"]
    end

    BarrierRelease --> WorkerBarrier["Worker Barrier Read: b'1' Verified"]
    WorkerBarrier --> EvalEntry["execute_quantum_evolution()"]

    subgraph KernelContainmentCheck ["Kernel Execution Boundary Check"]
        EvalEntry --> EvalCapabilityVerify["verify_execution_capability(): Claims & Revision Verified"]
        EvalCapabilityVerify --> DurableAdmission["admit_execution_reservation(): CLAIMED -> ADMITTED (Disk Commit)"]
        DurableAdmission --> BoundaryCheck["verify_execution_boundary(): /proc/self/cgroup, memory.max=1024MiB, PID verified"]
    end

    BoundaryCheck --> RealQuantumSim["Quantum Evolution: Initial W-state, Cost Unitary, Ring XY Mixer, NumPy Validation"]
    RealQuantumSim --> WorkerReturn["Serialize Result via Pipe to Supervisor"]
    WorkerReturn --> SupervisorReap["Reap Process Group & Cleanup Worker Cgroup"]
    SupervisorReap --> PersistResult["BEGIN IMMEDIATE: completed_results & status = COMPLETED (Disk Commit)"]
    PersistResult --> ExportJSON["Derived JSON Export (Atomic Rename)"]
    ExportJSON --> StatisticalAnalysis["Preregistered Statistical Analysis (analyze_transfer_results)"]
```

---

## 3. Exact Authorization Gate Evidence

The authorization gate enforces fail-closed execution at three defensive tiers:

1. **Production Entry Point Gate ([`experiments/task31d/harness.py:358-425`](harness.py#L358-L425)):**
   - Rejects caller-injected cgroup managers (`cgroup_manager is not None` $\to$ `ResourceMonitorError`).
   - Rejects attempts to disable guarded execution (`guarded is False` $\to$ `ResourceMonitorError`).
   - Rejects attempts to disable hard limits (`enforce_hard_limit is False` $\to$ `ResourceMonitorError`).
   - Validates cryptographic authorization artifact at `auth_path` against external human secret.
   - Enforces scope `production_experiment_execution` and explicit approval.
   - Hardwires `budget_path=PRODUCTION_LEDGER_PATH` (`experiments/task31d/budget.sqlite3`).
   - Hardwires `evaluator_callable=execute_quantum_evolution`.
   - Never logs secrets, raw signatures, or full payload bodies.

2. **Authorization Claims & Cryptographic Verification Gate ([`experiments/task31d/authorization.py:343-435`](authorization.py#L343-L435)):**
   - Binds `experiment_id` to exact string `"Task 31D-E2"`.
   - Binds `scope` to exact string `"production_experiment_execution"`.
   - Binds `task31a_manifest_sha256` to frozen manifest digest (`5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d`).
   - Binds `task31b_fixtures_sha256` to frozen fixtures digest (`340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7`).
   - Binds algorithm parameters: $p = 1$, $\gamma = 5\pi/8$, $\beta = 15\pi/8$, `evaluator_id = "ideal_statevector_qaoa_p1"`.
   - Binds fixture inventory: exactly the 32 authorized fixtures (`fixture_01`–`fixture_32`), max 32 evaluations.
   - Binds exact git commit revision: `claims["approved_revision"] == get_current_git_head()`.
   - Binds HMAC-SHA256 signature verification over canonical JSON serialization.

3. **Evaluator Kernel Execution Boundary Gate ([`experiments/task31d/evaluator.py:220-225`](evaluator.py#L220-L225), [`experiments/task31d/resource_guard.py:372-477`](resource_guard.py#L372-L477)):**
   - Requires valid, unconsumed `QuantumExecutionCapability`.
   - Atomically commits durable admission in SQLite (`CLAIMED` $\to$ `ADMITTED`).
   - Directly inspects `/proc/self/cgroup`, `/sys/fs/cgroup/<relpath>/cgroup.procs`, and `/sys/fs/cgroup/<relpath>/memory.max`.
   - Enforces dedicated worker naming convention (`qit_worker_*`), PID attachment, and exact 1024 MiB ceiling before allocating any statevector.

---

## 4. Irreversible Budget Transition & Execution Ordering

The first irreversible state transition occurs in **Step 1 of `TransferBudget.evaluate()`** ([`experiments/task31d/budget.py:210-260`](budget.py#L210-L260)):

```python
# Step 1: Durable atomic reservation on disk
with sqlite3.connect(self.path, timeout=60.0) as connection:
    self._init_db(connection)
    connection.execute("BEGIN IMMEDIATE")
    ...
    connection.execute(
        "UPDATE budget SET used = used + 1, lifecycle_state = ?, active_reservation_id = ? WHERE fixture = ?",
        (LIFECYCLE_RESERVED, reservation_id, fixture),
    )
    connection.execute(
        "INSERT INTO reservations (reservation_id, fixture, status) VALUES (?, ?, ?)",
        (reservation_id, fixture, LIFECYCLE_RESERVED),
    )
    connection.execute(
        "INSERT INTO audit_events (fixture, reservation_id, event_type) VALUES (?, ?, 'RESERVATION_COMMITTED')",
        (fixture, reservation_id),
    )
    connection.commit()
```

### Irreversibility Invariants:
1. Once `connection.commit()` executes in Step 1, `used` becomes `1` on disk.
2. The per-fixture evaluation cap is `1` (`fixture_cap = 1`).
3. Any subsequent call to `budget.evaluate()` on this fixture reads `used >= limit_count` and immediately aborts with `TransferBudgetExceeded`.
4. Therefore, **any failure occurring after Step 1 is strictly budget-consuming**.
5. No credit refunds or automatic retries are permitted by the architecture.

---

## 5. Review of Budget Failure Semantics (Resolving E3 Audit Misconceptions)

The E3 audit report incorrectly asserted that setup failures (such as cgroup delegation failure, memory.max write failure, and PID attachment failure) were "non-consuming".

Independent inspection of the actual control flow confirms the contrary:
- In `harness.py:execute_campaign()`, `prepare_classical_structures()` is invoked *before* reservation. Failures during classical preparation do not reserve budget.
- Once `budget.evaluate()` is invoked, **Step 1 executes before worker setup, capability claiming, fork, or cgroup attachment**.
- Consequently, when cgroup creation or PID attachment fails, the reservation is **ALREADY committed to disk** (`used == 1`).
- The exception is caught by `except Exception as exc:` in `budget.evaluate()`, which updates `budget.lifecycle_state` to `RESOURCE_MONITOR_ERROR` and leaves `used = 1`.
- Any subsequent attempt to evaluate this fixture raises `TransferBudgetExceeded`.

This behavior is completely aligned with the frozen Task 31A Resource Budget specification ([`experiments/task31a/resource_budget.md:36`](../task31a/resource_budget.md#L36)):
> *"Pre-Execution Reservation: Before evaluating QAOA for fixture fixture_XX, the process must execute an atomic transaction reserving exactly 1 evaluation credit... Any unhandled exception during evolution permanently consumes the slot reservation, preventing unrecorded retries."*

### Complete Failure-Stage Budget Matrix

| Failure Stage | `used` == 1? | Reservation Exists? | Claim Issued? | ADMITTED Reached? | Real Evolution Began? | Retry Permitted? | Terminal Status Persisted in SQLite |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Missing authorization** | 0 | No | No | No | No | Yes (pre-run) | None (process aborted before DB) |
| **Invalid signature** | 0 | No | No | No | No | Yes (pre-run) | None (process aborted before DB) |
| **Missing dependency** | 0 | No | No | No | No | Yes (pre-run) | None (process aborted before DB) |
| **Fixture preparation failure** | 0 | No | No | No | No | Yes (pre-reservation) | None (fails before evaluate call) |
| **Budget reservation failure** | 0 | No | No | No | No | No (cap) / Yes (IO) | None (transaction rolled back) |
| **Capability claim failure** | **1** | **Yes** | No | No | No | **NO** | `FAILED` |
| **Fork failure** | **1** | **Yes** | **Yes** | No | No | **NO** | `FAILED` / `RESOURCE_MONITOR_ERROR` |
| **Cgroup delegation failure** | **1** | **Yes** | **Yes** | No | No | **NO** | `RESOURCE_MONITOR_ERROR` |
| **memory.max write failure** | **1** | **Yes** | **Yes** | No | No | **NO** | `RESOURCE_MONITOR_ERROR` |
| **PID attachment failure** | **1** | **Yes** | **Yes** | No | No | **NO** | `RESOURCE_MONITOR_ERROR` |
| **Startup barrier failure** | **1** | **Yes** | **Yes** | No | No | **NO** | `WORKER_TERMINATED` |
| **Evaluator boundary failure** | **1** | **Yes** | **Yes** | **Yes** | No | **NO** | `RESOURCE_MONITOR_ERROR` (DB state `ADMITTED`) |
| **Worker crash before admission** | **1** | **Yes** | **Yes** | No | No | **NO** | `WORKER_TERMINATED` |
| **Worker crash after admission** | **1** | **Yes** | **Yes** | **Yes** | Maybe/Yes | **NO** | `WORKER_TERMINATED` |
| **Timeout (30.0s)** | **1** | **Yes** | **Yes** | **Yes** | Yes | **NO** | `TIMEOUT` |
| **OOM (cgroup / RSS)** | **1** | **Yes** | **Yes** | **Yes** | Yes | **NO** | `MEMORY_LIMIT_EXCEEDED` |
| **Result persistence failure** | **1** | **Yes** | **Yes** | **Yes** | Yes | **NO** | `RESULT_PERSISTENCE_FAILED` |
| **Parent interruption (SIGINT/crash)** | **1** | **Yes** | Yes/No | Maybe | Maybe | **NO** | Retained in-flight state (`RESERVED`/`CLAIMED`/`ADMITTED`) |

---

## 6. R5 Security Protections & Defense-in-Depth Verification

All R5 execution boundary protections remain intact:
1. **No Custom Cgroup Manager Injection:** Rejected in `harness.py:run_execute()`, `harness.py:execute_campaign()`, and `resource_guard.py:run_guarded_computation()`.
2. **Evaluator Identity Introspection:** `is_real_quantum_evaluator()` unwraps `__wrapped__`, `__qualname__`, and function identity, preventing evasion.
3. **Fail-Closed Boundary Check:** `verify_execution_boundary()` is invoked unconditionally inside `execute_quantum_evolution()` prior to statevector allocation.
4. **Kernel Containment Checks:** Inspects `/proc/self/cgroup`, `/sys/fs/cgroup/<relpath>/cgroup.procs`, and `/sys/fs/cgroup/<relpath>/memory.max == "1073741824"`.
5. **Durable Admission Guard:** Single-use admission in SQLite prevents duplicate worker processes from ever executing under cloned capabilities.

---

## 7. Synthetic Integration Test Evidence

All 155 automated tests in [`experiments/task31d/test_harness.py`](test_harness.py) pass cleanly in ~8.4 seconds:

```text
============================= 155 passed in 8.45s ==============================
```

### Complete Test Structure:
- **Tests 1–20:** Task 31D-I fixture integrity, QUBO verification, and budget caps.
- **Tests 21–44:** Task 31D-E1 monotonic lifecycle, crash durability, authorization checks.
- **Tests 45–64:** Task 31D-E2-R1 execution boundary and capability security defenses.
- **Tests 65–93:** Task 31D-E2-R2 statistical inference and sampled resource supervision.
- **Tests 94–116:** Task 31D-E2-R3 final integration, cgroup limits, and Baptista–Pike exact CI tests.
- **Tests 117–123:** Task 31D-E4 hard limit activation, startup barrier EOF validation, and production invariants.
- **Tests 124–138:** Task 31D-E2-R5 execution boundary hardening and regression preservation.
- **Tests 139–155 (New Task 31D-E4 Production Integration Suite):**
  - `test_139`: Missing authorization rejects before campaign invocation.
  - `test_140`: Invalid/forged signature rejects before campaign invocation.
  - `test_141`: Valid synthetic authorization wires production path and reaches only mocked campaign.
  - `test_142`: Exact revision and fixture inventory binding enforced.
  - `test_143`: Production path rejects custom cgroup managers immediately.
  - `test_144`: Production path cannot disable hard limits (`enforce_hard_limit=False` fails closed).
  - `test_145`: Production path cannot disable guarded execution (`guarded=False` fails closed).
  - `test_146`: Production path targets canonical production ledger (`experiments/task31d/budget.sqlite3`).
  - `test_147`: Production path selects real evaluator (`execute_quantum_evolution`) without executing it.
  - `test_148`: Test doubles cannot accidentally execute real quantum evolution.
  - `test_149`: One-time budget transitions remain atomic under `BEGIN IMMEDIATE`.
  - `test_150`: No retry after irreversible credit consumption.
  - `test_151`: Cgroup setup failure classified according to actual reservation timing (verified consuming).
  - `test_152`: Worker failure before and after admission recorded and unretryable.
  - `test_153`: Interrupted campaign preserves consumed credits and reports incomplete reservations.
  - `test_154`: Zero production SQLite or authorization artifacts created; historical ledgers untouched.
  - `test_155`: Zero actual host cgroup mutation and zero real QAOA simulations confirmed.

---

## 8. Cryptographic & Protocol Invariance

1. **Git Revision:** PRE_HEAD `438bdaeecbb78d32cf9e582c700537dc6c3401ad`.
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
4. **Frozen Task 31B Fixtures:** All 32 fixtures match [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json).
5. **Frozen Task 31C Baseline:** Preserved unchanged in `experiments/task31c/classical_results.json` (`6e19f8226697705a61ed9dc2afd86efc359add80a5051b4e2650f7e7edf900ed`).
6. **Task 31D Production SQLite:** `experiments/task31d/budget.sqlite3` does **NOT** exist.
7. **Task 31D Authorization Artifact:** `experiments/task31d/authorization.json` does **NOT** exist.

---

## 9. Remaining Runtime Limitations & Production Prerequisites

1. **External Human Authorization Prerequisite:** Production execution remains strictly locked. It cannot run without a valid signed `experiments/task31d/authorization.json` artifact matching the exact commit HEAD, signed by the human operator's external key.
2. **Host Cgroup v2 Delegation Prerequisite:** While read-only inspection confirmed Linux 6.8.0-generic and user delegation availability at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice`, actual runtime subcgroup creation occurs strictly during guarded supervisor execution under production authorization.
3. **No Real Experiment Execution:** Zero real QAOA evaluations were performed during this integration task.

---

## 10. Explicit Statement on Quantum Evaluations

**Exactly zero (0) real QAOA statevector evaluations, zero circuit transpilations, zero QPU evaluations, and zero shot-based simulations were performed during Task 31D-E4.**

---

## 11. Next Gate

**`TASK31D_E4_FINAL_READ_ONLY_ACCEPTANCE_AUDIT`**
