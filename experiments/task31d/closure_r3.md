# Task 31D-E2-R3 — Final Integration, Resource Enforcement & Protocol Closure Report

**Status:** `ACCEPTED / CLOSED`  
**Execution Class:** `FINAL_INTEGRATION / RESOURCE_ENFORCEMENT / PROTOCOL_CLOSURE / NON_CONSUMING_TESTS`  
**Date:** 2026-10-15  
**PRE_HEAD:** `2be009a57ab567f5e0834da90e0a6bc464d0fb4a`  
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md)
- [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)
- Historical Closures: [`closure.md`](closure.md), [`closure_r1.md`](closure_r1.md), [`closure_r2.md`](closure_r2.md)

---

## 1. Executive Summary & Acceptance Distinctions

Task 31D-E2-R3 delivers the final integration, durable execution admission, Linux cgroup v2 hard memory ceiling, exact statistical confidence reporting, and canonical documentation reconciliation. All pre-execution audit findings (F-01 through F-06) are formally resolved, verified by 116 non-consuming tests, and sealed.

### 1.1 Four-Way Acceptance Distinction
- **`STATIC_IMPLEMENTATION_COMPLETE`:** **CONFIRMED**. Complete fail-closed integration between [`harness.py`](harness.py), [`budget.py`](budget.py), [`authorization.py`](authorization.py), [`resource_guard.py`](resource_guard.py), and [`analysis.py`](analysis.py).
- **`MOCK_VERIFIED`:** **CONFIRMED**. 116/116 automated tests in [`test_harness.py`](test_harness.py) pass in 5.82s.
- **`HOST_CGROUP_DELEGATION_VERIFIED_READ_ONLY`:** **CONFIRMED**. Non-mutating host inspection verified Linux kernel 6.8.0-generic, unified cgroup2 hierarchy mounted at `/sys/fs/cgroup`, and valid delegated user control subtree at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice` with `memory` and `pids` controllers enabled.
- **`PRODUCTION_RUNTIME_NOT_EXECUTED`:** **CONFIRMED**. Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy; production SQLite ledger `experiments/task31d/budget.sqlite3` does **NOT** exist; zero production authorization tokens or HMAC secrets created.

---

## 2. Findings Resolution & Evidence References

### 2.1 Finding F-06: Capability Integration & Durable One-Time Worker Admission (CLOSED)
- **Defect:** `harness.py` previously passed raw `res_id` strings to evaluators, and process-local `QuantumExecutionCapability._consumed` flags were vulnerable to child process inheritance after `os.fork()`.
- **Resolution:**
  1. **Harness Capability Claim:** In [`harness.py`](harness.py#L235-L270), whenever dispatching to `execute_quantum_evolution` or on `PRODUCTION_LEDGER_PATH`, the harness acquires an authenticated `QuantumExecutionCapability` via `budget.claim_execution_capability(fix_id, res_id)` before starting the worker. Raw reservation ID strings are never passed to the real evaluator.
  2. **Durable Admission State (`CLAIMED` $\to$ `ADMITTED`):** Implemented `admit_execution_reservation()` in [`budget.py`](budget.py#L425-L485) and [`authorization.py`](authorization.py#L320-L345). Under `BEGIN IMMEDIATE` SQLite transaction serialization, the reservation transitions from `CLAIMED` to `ADMITTED` recording `admitted_at`.
  3. **Fork & Concurrency Safety:** Because admission is verified and committed in SQLite on disk prior to quantum computation, a copied in-memory capability or concurrent child worker cannot start a second evaluation. If multiple processes race to admit the same reservation, exactly one winner succeeds; all others fail closed with `ExecutionCapabilityError`.
  4. **No Retry / No Refund:** A crash after admission leaves the reservation in `ADMITTED`, consuming the credit permanently without retry or refund.

### 2.2 Finding F-04: Memory Hard Limit via Linux cgroup v2 & Startup Barrier (CLOSED)
- **Defect:** Process RSS polling every 5 ms provided sampled telemetry but not an operating-system-enforced hard ceiling against sudden allocation spikes.
- **Resolution:**
  1. **Linux cgroup v2 Architecture:** Implemented `CgroupV2Manager` in [`resource_guard.py`](resource_guard.py#L90-L275). When hard limit enforcement is enabled, a dedicated child cgroup is created with `memory.max = 1073741824` (1024 MiB) and verified before child execution.
  2. **Startup Barrier:** `run_guarded_computation` spawns the worker in a blocked state via a synchronization pipe. The worker blocks on `os.read(barrier_read_fd, 1)` until the supervisor creates the dedicated cgroup, writes `memory.max`, attaches the worker PID to `cgroup.procs`, and verifies attachment.
  3. **Fail-Closed on Setup Failure:** If any setup step fails (e.g. cgroup delegation denied, write failure, or attachment mismatch), the supervisor closes the pipes and terminates the child immediately with `SIGKILL` before any quantum or target payload executes.
  4. **Active OOM Event Supervision:** The supervisor monitors `memory.events` for `oom` and `oom_kill` increments. Violations trigger immediate `SIGKILL` to the entire process group and record `MEMORY_LIMIT_EXCEEDED`.
  5. **Diagnostic Telemetry:** Physical RSS sampling via `/proc/<pid>/statm` is retained solely for diagnostic reporting (`peak_rss_kib`).

### 2.3 Finding F-03: Statistical Reporting & Administrative Erratum (CLOSED)
- **Defect:** Preregistered secondary hypothesis $T_1$ requires a 95% confidence interval for the odds ratio (frozen SAP Section 3.2.1), and computational BCa bootstrap choices (seed, resampling schemes, degeneracy) were unspecified in the original SAP.
- **Resolution:**
  1. **Baptista–Pike Exact Odds Ratio CI:** Implemented Algorithm AS 115 (`compute_baptista_pike_or_ci`) in [`analysis.py`](analysis.py#L125-L235) based on exact non-central hypergeometric distribution tails solved via `scipy.optimize.brentq`. Verified against exact literature standards (`ORCI::BPexact.CI(4, 89, 24, 148)` $\to [0.059478, 0.747327]$).
  2. **Schema Integration:** $T_1$ output reports `odds_ratio`, `baptista_pike_or_ci_95`, and `baptista_pike_details` alongside Fisher's exact test $p$-value and Newcombe–Wilson Risk Difference CI.
  3. **Formal Administrative Erratum:** Prepared prospective erratum [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md) (SHA-256 `9c3314247b19ca7b3b72f867e03ca11ad74033f0b5bbda2994ea1bda350f770f`). Prospectively discloses locked seed `20261015`, 10,000 resamples, stratified two-group resampling for $T_2$, paired bivariate resampling for $T_3$, linear quantile interpolation, and fail-closed degeneracy handling (`DEGENERATE_BOOTSTRAP`). Confirms that the original frozen SAP (`d0b95a3b...`) is unchanged and that analytical confirmatory decisions ($T_0$ sign test, Holm multiplicity) are mathematically invariant to PRNG choices.

### 2.4 Finding F-05: Restored Canonical Crash-Window Semantics (`F-05-CRASH-WINDOW`) (CLOSED)
- **Defect:** Rework documentation previously conflated post-computation crash handling with safe resume or classical oracle scaling.
- **Resolution:** Restored canonical `F-05-CRASH-WINDOW` protocol:
  - If a crash occurs after quantum computation but before SQLite commit, the reservation remains permanently in terminal state (`ADMITTED` or `FAILED`).
  - The per-fixture credit is permanently consumed. Zero automatic retry, zero credit refund, zero hidden second evaluation.
  - The missing fixture is handled strictly under the frozen Task 31A missing data policy: a shortfall of up to 4 fixtures ($N \ge 28$) permits descriptive reporting but immediately revokes confirmatory claims (`INCOMPLETE_CONFIRMATORY_DATA`).
  - Pre-execution aborts (e.g., verifier failure or startup barrier failure) safely abort before credit consumption.

### 2.5 Observation OBS-ORACLE-SCALE: Classical Backtracking Oracle Scale (ISOLATED)
- **Disposition:** Clarified and isolated from F-05.
- **Scope:** References in preliminary documentation to 16-variable / $2^{16}$ states applied to early developmental prototype subproblems (e.g. Task 29B/30D). In Task 31B and Task 31D, the 32 frozen production fixtures feature scheduling problems with $n \in \{28, 32\}$ binary decision variables. The classical backtracking oracle runtime scales accordingly and verified all 32 fixtures in Task 31B (0 false positives, 0 false negatives).
- **Invariance:** Task 31B fixtures and Task 31C classical baseline results remain frozen; no rerun of Task 31C is required or permitted.

---

## 3. Test Suite & Verification Evidence

All 116 tests in [`experiments/task31d/test_harness.py`](test_harness.py) pass cleanly:

```text
============================= 116 passed in 5.82s ==============================
```

### Test Suite Structure:
- **Tests 1–20:** Task 31D-I fixture integrity, QUBO verification, and budget caps.
- **Tests 21–44:** Task 31D-E1 monotonic lifecycle, crash durability, authorization checks.
- **Tests 45–64:** Task 31D-E2-R1 execution boundary and capability security defenses.
- **Tests 65–93:** Task 31D-E2-R2 statistical inference and sampled resource supervision.
- **Tests 94–116:** Task 31D-E2-R3 final integration and cgroup hard limit tests:
  - `test_94`: Harness claims execution capability before production worker dispatch.
  - `test_95`: Raw reservation ID never passed to real evaluator.
  - `test_96`: Concurrent duplicate worker admission produces at most one winner via `BEGIN IMMEDIATE`.
  - `test_97`: Copied capability cannot authorize a second worker on disk.
  - `test_98`: Worker crash after admission does not allow retry or credit refund.
  - `test_99`: Existing mock campaign behavior remains unchanged (PASS on 32 fixtures).
  - `test_100`: Host cgroup environment read-only inspection.
  - `test_101`: Cgroup unavailable fails closed.
  - `test_102`: Cgroup delegation denied fails closed.
  - `test_103`: Memory.max write failure fails closed.
  - `test_104`: Worker pid attachment failure fails closed.
  - `test_105`: Effective limit mismatch fails closed.
  - `test_106`: Startup barrier not released on cgroup setup failure; worker killed with SIGKILL.
  - `test_107`: Worker cannot begin execution before verified attachment.
  - `test_108`: Simulated cgroup OOM event triggers SIGKILL and MEMORY_LIMIT_EXCEEDED.
  - `test_109`: Wall-clock timeout terminates process group without zombie processes.
  - `test_110`: Baptista-Pike odds ratio point estimate and known reference coverage.
  - `test_111`: Baptista-Pike boundary zero-cell handling without arbitrary +0.5 shifts.
  - `test_112`: Baptista-Pike symmetric/neutral contingency table invariance.
  - `test_113`: Baptista-Pike group directionality consistency.
  - `test_114`: Secondary T1 reporting schema compliance with Baptista-Pike fields.
  - `test_115`: Bootstrap administrative erratum v1 consistency and reference verification.
  - `test_116`: Production SQLite database remains absent and zero QAOA invocations executed.

---

## 4. Cryptographic & Protocol Invariance

1. **Git Revision:** PRE_HEAD `2be009a57ab567f5e0834da90e0a6bc464d0fb4a`.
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

### Remaining Conditions for Production Execution:
1. Formal human operator authorization.
2. Injection of the human-held HMAC-SHA256 signing secret into an isolated production environment.
3. Generation of the canonical `experiments/task31d/authorization.json` bearer artifact bound to the post-R3 commit HEAD.
4. Explicit manual launch of `harness.py --mode execute` under supervisor monitoring.

**Next Gate:** **`TASK31D_E2_FINAL_READ_ONLY_REAUDIT_REQUIRES_HUMAN_AUTHORIZATION`**
