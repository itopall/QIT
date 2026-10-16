# QIT Milestone M3 / Work Package 7 Binding Specification & Acceptance Contract
## Benchmark Execution, Process Isolation & Result Collection Engine (QIT-M3-WP7-CONTRACT-01 v1.0)

**Document Type:** Binding Work Package Specification & Acceptance Contract  
**Contract Identifier:** `QIT-M3-WP7-CONTRACT-01`  
**Version:** `v1.0`  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Gate:** `G-M3-4B / BENCHMARK_EXECUTION_PREPARATION`  
**Decision Status:** `SPECIFICATION_RATIFIED / PENDING_INDEPENDENT_REVIEW`  
**Bound Git HEAD:** `0844a0bdc8c734108d7b1321943f4089b4172d7c`  
**Bound Protocol SHA-256:** `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`  
**Bound WP6 Contract:** [`docs/m3/QIT_M3_WP6_CONTRACT_01_V1_0.md`](QIT_M3_WP6_CONTRACT_01_V1_0.md)  
**Bound Protocol Documents:** [`docs/m3/TRACK4_COMPARISON_PROTOCOL.md`](TRACK4_COMPARISON_PROTOCOL.md), [`docs/m3/TRACK4_COMPARISON_PROTOCOL_ERRATUM_V1.md`](TRACK4_COMPARISON_PROTOCOL_ERRATUM_V1.md)  
**Execution Authorization:** Work Package 7 implementation and benchmark execution remain strictly **`NOT_AUTHORIZED`** without separate explicit human approval.

---

## 1. Scope, Purpose, and Work Package Boundaries

### 1.1 Purpose
Work Package 7 (WP7) defines the execution engine, isolated process supervisor, Linux cgroup v2 resource guard, precision time accounting, IPC protocol, atomic persistence ledger, and telemetry collection infrastructure for the Milestone M3 / Track 4 classical solver benchmark campaign across the 32 canonical Task 31B fixtures.

### 1.2 Strict Dependency on WP6 Manifest Engine
WP7 executes strictly against immutable plans compiled and cryptographically verified by Work Package 6 (WP6):
- **Pre-Execution Invariant:** Execution can only commence if `BenchmarkRunner.verify_manifest(manifest)` evaluates to `True` under binding contract `QIT-M3-WP6-CONTRACT-01 v1.0`.
- **Zero Plan Mutation:** WP7 shall never alter case descriptors, fixture assignments, algorithm identifiers, timeout values, repetition indices, or seed assignments produced by WP6.
- **896 Case Inventory:** The authoritative execution scope comprises exactly 896 cases (416 PRIMARY cases, 480 DIAGNOSTIC timing jitter cases) as defined in [`docs/m3/TRACK4_COMPARISON_PROTOCOL_ERRATUM_V1.md`](TRACK4_COMPARISON_PROTOCOL_ERRATUM_V1.md).

### 1.3 Execution Authorization Boundary
This specification establishes architectural and behavioral requirements. It does **not** authorize real solver execution, domain oracle calls, Aer quantum simulations, or QPU invocations. All execution paths remain fail-closed until unlocked through explicit human decision gates.

---

## 2. Binding Acceptance Conditions (BC-01 through BC-06)

The implementation of WP7 must satisfy six binding acceptance conditions verified through structural inspection and automated test suites:

### 2.1 BC-01: Isolated Subprocess & Delegated cgroup v2 Boundary
1. **Subprocess Isolation:** All solver evaluations and candidate validations must execute in isolated worker subprocesses spawned via `subprocess.Popen(..., shell=False)` with a controlled entry point (`experiments.m3.worker`). In-process solver invocation inside the supervisor or orchestrator process is strictly prohibited (ODD-02).
2. **Dedicated cgroup Dilimi:** Every benchmark case (`case_id`) must execute inside a dedicated Linux cgroup v2 slice (`/sys/fs/cgroup/qit_benchmark/case_<case_id>`).
3. **Startup Handshake Barrier:** The worker process must be spawned into a dormant state and must not execute any solver code, problem loading, or algorithm initialization until the supervisor admits the worker PID into `cgroup.procs` and releases a synchronization barrier.
4. **In-Worker Self-Verification:** Upon barrier release, the worker must inspect `/proc/self/cgroup`, `/sys/fs/cgroup/.../memory.max`, and `memory.swap.max`. If cgroup boundaries or limits are missing or unconfigured, the worker must terminate immediately with exit code `ERR_CGROUP_SELF_CHECK_FAILED` without executing workload.
5. **No Privilege Escalation:** Worker execution operates strictly within pre-delegated user cgroups without requiring `sudo`, setuid binaries, or host kernel configuration mutation.

### 2.2 BC-02: Resource Guardrails & Decoupled Timeout Mechanics
1. **Hard Memory Ceiling (1 GiB):** The cgroup slice enforces `memory.max = 1073741824` bytes (1024 MiB) and `memory.swap.max = 0` ([`TRACK4_COMPARISON_PROTOCOL.md#L261-L263`](TRACK4_COMPARISON_PROTOCOL.md#L261-L263)).
2. **5-Second Startup Timeout ($T_{\text{startup\_timeout}} = 5.0$ s):** The supervisor must admit the worker and complete the startup handshake within $5.0$ seconds of $T_{\text{spawn}}$. Failure to complete the handshake aborts the case fail-closed with status `RESOURCE_GUARD_INIT_FAILED`.
3. **30.0-Second Algorithm Policy Limit ($T_{\text{policy}} = 30.0$ s):** In accordance with [`RunCaseDescriptor.timeout_seconds = 30`](../../experiments/m3/benchmark_runner.py#L175) and [`TRACK4_COMPARISON_PROTOCOL.md#L203-L205`](TRACK4_COMPARISON_PROTOCOL.md#L203-L205), solvers are allocated a strict 30.0-second search window.
4. **Strict Policy Violation Rule:** If solver search time $C_4 > 30.0$ s or dynamic time $T_{\text{dynamic}} > 30.0$ s, the outcome **MUST BE CLASSIFIED AS `TIMEOUT`** (sub-status `TIMEOUT_POLICY_EXCEEDED`). Even if the solver exits gracefully before 32.0 seconds with a valid solution, it **CANNOT** be credited with `SUCCESS`.
5. **32.0-Second Watchdog Ceiling ($T_{\text{watchdog}} = 32.0$ s):** An external supervisor timer enforces a hard kill at $T_{\text{start}} + 32.0$ s. The 2.0-second grace window ($\Delta_{\text{grace}} = 2.0$ s) exists strictly for graceful shutdown and IPC telemetry serialization; it is not additional search time. Processes active at 32.0 s are terminated via `cgroup.kill` and recorded as `TIMEOUT` (sub-status `WATCHDOG_KILLED`).
6. **Zero Retry on Limit Violation:** Resource limit violations trigger no retry, no credit refund, and no automatic re-execution ([`TRACK4_COMPARISON_PROTOCOL.md#L273`](TRACK4_COMPARISON_PROTOCOL.md#L273)).

### 2.3 BC-03: Precise Time Accounting & Anti-Double-Counting
1. **Component Segregation:** Runtimes for problem setup ($C_1$), search ($C_4$), decoding/verification ($C_5$), failed retries ($C_6$), and supervisor overheads ($T_{\text{spawn\_ipc}}$) are recorded in separate channels ([`TRACK4_COMPARISON_PROTOCOL.md#L99-L130`](TRACK4_COMPARISON_PROTOCOL.md#L99-L130)).
2. **Dynamic Invariant:** For every completed case, the invariant:
   $$T_{\text{dynamic}} = C_4 + C_5$$
   must hold with microsecond consistency ([`classical_adapters.py#L150-L154`](../../experiments/m3/classical_adapters.py#L150-L154)).
3. **Anti-Double-Counting Rule:** Total measured wall-clock time $T_{\text{wall}}$ directly captures elapsed duration. $C_6$ is the sum of dynamic costs across completed unsuccessful attempts; $C_6$ is **never** added on top of $T_{\text{wall}}$ ([`TRACK4_COMPARISON_PROTOCOL.md#L118-L128`](TRACK4_COMPARISON_PROTOCOL.md#L118-L128)).
4. **Supervisor Overhead Isolation:** Worker fork, Python initialization, and pipe transmission durations ($T_{\text{spawn\_ipc}} = T_{\text{proc\_wall}} - (C_1 + T_{\text{dynamic}})$) are recorded in diagnostic telemetry and strictly excluded from official solver solve times ($C_4$).
5. **Diagnostic Jitter Segregation:** Runtimes from the 5-repetition diagnostic jitter campaign ($R_{\text{diag}} = 5$) must be stored in segregated telemetry and never pooled or averaged into primary ($R = 1$) benchmark metrics ([`TRACK4_COMPARISON_PROTOCOL.md#L297-L300`](TRACK4_COMPARISON_PROTOCOL.md#L297-L300)).

### 2.4 BC-04: Atomic Ledger Integrity, Crash Recovery & Durability
1. **Manifest-Scoped Compound Key:** All ledger records are indexed by `(manifest_id, case_id)`.
2. **Pre-Run Cryptographic Verification:** No ledger transaction may open until the target manifest's SHA-256 digest is recomputed and validated against `manifest_content_digest`.
3. **Atomic State Transitions:** State progressions follow a monotonic state machine:
   $$\text{PENDING} \longrightarrow \text{RUNNING} \longrightarrow \{\text{COMPLETED}, \text{TIMEOUT}, \text{MEMORY\_LIMIT\_EXCEEDED}, \text{FAILED}, \text{CRASH\_ABORTED}\}$$
   governed by `BEGIN IMMEDIATE TRANSACTION` blocks.
4. **Strict `max_retries = 0` Recovery:** If the supervisor crashes or reboots, cases found in `RUNNING` status are permanently sealed as `CRASH_ABORTED`. Automated rollbacks to `PENDING` or silent re-executions are strictly prohibited.
5. **Conflicting Result Rejection:** Any attempt to write a contradictory terminal result for an already completed case raises `ConflictingLedgerError` and halts execution.

### 2.5 BC-05: Canonical Execution Ordering & Diagnostic Segregation (ODD-03)
1. **4-Tuple Canonical Sort Order:** Execution proceeds strictly in the canonical order defined in WP6 ([`benchmark_runner.py#L507-L514`](../../experiments/m3/benchmark_runner.py#L507-L514)):
   $$(\text{fixture\_id}, \text{algorithm}, \text{type\_order}, \text{repeat\_index})$$
2. **No Diagnostic Reordering:** Diagnostic cases must not be reordered or batched ahead of primary cases without verified Track 4 protocol alignment (ODD-03).

### 2.6 BC-06: Three-Tier Authorization Gating
1. **Default-Deny Policy:** All solver and benchmark execution capabilities are denied by default (`ExecutionDeniedError`).
2. **Tier Segregation:**
   - **Level 1 (L1) — Mock / Synthetic:** Synthetic fixtures, stub adapters, zero solver/oracle imports. Validates runner mechanics without algorithmic execution.
   - **Level 2 (L2) — Solver Smoke Integration:** Authorized for 1–2 test fixtures (`fixture_01`, `fixture_02`), $\le 5.0$ s timeout, sandbox database. Validates OR-Tools, DFS, Greedy, RS, and oracle bindings.
   - **Level 3 (L3) — Full Track 4 Benchmark (896 Cases):** Requires explicit human approval token (`AUTH_L3_FULL_TRACK4_BENCHMARK_896`), bound Git commit, verified manifest SHA-256, active cgroup v2 verification, and production SQLite ledger.

---

## 3. Process & cgroup v2 Lifecycle Management

```mermaid
sequenceDiagram
    autonumber
    participant S as Orchestrator / Supervisor
    participant C as Linux cgroup v2 (/case_<id>)
    participant W as Worker Subprocess (PID P)

    S->>C: Create cgroup directory
    S->>C: Configure memory.max = 1073741824, memory.swap.max = 0
    S->>C: Snapshot baseline memory.events (oom_baseline, oom_kill_baseline)
    S->>W: Spawn subprocess.Popen(shell=False, stdin=PIPE, stdout=PIPE, stderr=PIPE)
    Note over W: Worker dormant at startup barrier
    S->>C: Write PID P to cgroup.procs
    S->>W: Send START token on stdin (T_start)
    Note over S: Enforce 5s startup timeout (T_admitted - T_spawn <= 5.0s)
    W->>W: Inspect /proc/self/cgroup and memory.max (Self-Check)
    alt Self-Check Fails
        W->>S: Exit with ERR_CGROUP_SELF_CHECK_FAILED (91)
        S->>S: Mark RESOURCE_GUARD_INIT_FAILED
    else Self-Check Passes
        W->>W: Execute C1 (Load) -> C4 (Solve) -> C5 (Oracle Verify)
        alt Solved within 30.0s (C4 <= 30.0s)
            W->>S: Emit single JSON result on stdout (< 1 MiB)
            W->>S: Clean Exit (0)
            S->>S: Verify T_dynamic <= 30.0s -> Mark SUCCESS / UNSAT
        else Search exceeds 30.0s but exits before 32.0s
            W->>S: Emit JSON result on stdout
            W->>S: Clean Exit (0)
            S->>S: Detect C4 > 30.0s -> Mark TIMEOUT (TIMEOUT_POLICY_EXCEEDED)
        else Alive at 32.0s (Watchdog Expiry)
            S->>C: Write 1 to cgroup.kill (SIGKILL)
            S->>S: Mark TIMEOUT (WATCHDOG_KILLED)
        else Kernel OOM Triggered
            C->>W: Kernel OOM-Killer sends SIGKILL
            S->>C: Detect delta in oom / oom_kill counters
            S->>S: Mark MEMORY_LIMIT_EXCEEDED
        end
    end
    S->>W: waitpid(P) to reap direct child
    S->>C: Verify cgroup.events (populated == 0) and cgroup.procs is empty
    S->>C: Remove cgroup directory (rmdir)
    alt cgroup cleanup fails
        S->>S: Halt fail-closed with CLEANUP_FAILED
    end
```

### 3.1 Direct Child Reaping vs Grandchild Termination
- **Direct Child:** The supervisor invokes `proc.wait(timeout=...)` or `os.waitpid(P, 0)` to collect the worker's exit code and clean up process table entries.
- **Grandchildren:** Child processes spawned by the solver cannot be directly waited on by the supervisor. They are contained and terminated via cgroup-level mechanisms:
  - On Linux 5.14+, writing `1` to `cgroup.kill` atomically signals all processes in the cgroup tree.
  - On earlier kernels, all PIDs listed in `cgroup.procs` are sent `SIGKILL` iteratively until the list is empty.
  - The supervisor verifies process termination via two concrete kernel indicators:
    1. `/sys/fs/cgroup/.../cgroup.events` must report `populated 0`.
    2. `/sys/fs/cgroup/.../cgroup.procs` must be empty.
  - Unverifiable claims of "zero system-wide zombies" are explicitly rejected; verification is scoped strictly to the managed cgroup container.
- **Cleanup Failure:** If `rmdir` on the case cgroup fails or processes remain inside after timeout, the supervisor transitions to `CLEANUP_FAILED` and halts fail-closed.

---

## 4. Timing & Timeout Semantics

### 4.1 Discrete Timestamp Markers

| Marker | Subsystem | Semantics |
| :--- | :--- | :--- |
| **$T_{\text{spawn}}$** | Supervisor | Timestamp when `subprocess.Popen` returns the child PID. |
| **$T_{\text{admitted}}$** | Supervisor | Timestamp when child PID is committed to `cgroup.procs` and verified. |
| **$T_{\text{start}}$** | Supervisor | Timestamp when `START` token is transmitted to worker stdin. |
| **$T_{\text{solver\_start}}$** | Worker | Timestamp immediately preceding the solver engine invocation (`perf_counter_ns`). |
| **$T_{\text{solver\_end}}$** | Worker | Timestamp immediately following solver engine return (`perf_counter_ns`). |
| **$T_{\text{exit}}$** | Supervisor | Timestamp when supervisor completes `waitpid` reaping of the worker. |

### 4.2 Timeout Hierarchy and Interpretation

```
Interval: [T_spawn  -->  T_admitted]        : Startup Window (Max 5.0 s; failure -> RESOURCE_GUARD_INIT_FAILED)
Interval: [T_solver_start --> T_solver_end] : Solver Search Time C4 (Max 30.0 s; > 30.0 s -> TIMEOUT)
Interval: [T_start  -->  T_exit]            : Watchdog Envelope (Max 32.0 s; >= 32.0 s -> SIGKILL via cgroup.kill)
```

1. **Policy Timeout vs Watchdog Grace:** The 30.0 s limit is the pre-registered algorithmic threshold. A run with $C_4 = 30.5$ s that exits cleanly at 31.2 s is recorded as **`TIMEOUT`** with failure code `TIMEOUT_POLICY_EXCEEDED`. The 2.0 s difference is reserved solely for worker teardown.
2. **UNSAT Outcomes:** Solvers proving infeasibility within $\le 30.0$ s are recorded as **`UNSAT`** ($T_{\text{unsat}} = C_1 + C_4, C_5 = 0$). This is a definitive mathematical proof, distinct from both `SUCCESS` and `TIMEOUT` ([`TRACK4_COMPARISON_PROTOCOL.md#L189-L194`](TRACK4_COMPARISON_PROTOCOL.md#L189-L194)).

---

## 5. Memory Limit & OOM Classification

### 5.1 Evidence-Based OOM Detection via `memory.events`
To prevent misattributing generic process termination to out-of-memory faults:
1. Supervisor reads `/sys/fs/cgroup/.../memory.events` before $T_{\text{start}}$ to obtain baselines: `oom_baseline`, `oom_kill_baseline`.
2. Supervisor reads `memory.events` immediately after worker termination to obtain finals: `oom_final`, `oom_kill_final`.
3. Event deltas are evaluated:
   $$\Delta_{\text{oom}} = \text{oom\_final} - \text{oom\_baseline}$$
   $$\Delta_{\text{oom\_kill}} = \text{oom\_kill\_final} - \text{oom\_kill\_baseline}$$
4. An outcome is classified as `MEMORY_LIMIT_EXCEEDED` **if and only if**:
   $$(\Delta_{\text{oom\_kill}} > 0) \lor (\Delta_{\text{oom}} > 0) \lor (\text{RSS}_{\text{peak}} \ge 1073741824 \text{ bytes})$$

### 5.2 SIGKILL $\ne$ OOM
A termination caused by `SIGKILL` (signal 9) without $\Delta_{\text{oom}} > 0$ and without $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$ must **never** be labeled as `MEMORY_LIMIT_EXCEEDED`. It must be classified according to the active trigger (e.g., `TIMEOUT` if watchdog fired, `RESOURCE_GUARD_INIT_FAILED` if startup timed out, or `UNKNOWN_TERMINATION`).

### 5.3 Deterministic Precedence Hierarchy
When multiple events coincide at process boundary, supervisor resolves status via strict order of precedence:
1. **Precedence 1 (Infrastructure Fault):** `RESOURCE_GUARD_INIT_FAILED`, `RESOURCE_GUARD_INTEGRITY_ERROR`, `CLEANUP_FAILED`.
2. **Precedence 2 (Physical Resource Breach):** `MEMORY_LIMIT_EXCEEDED` (takes precedence over simultaneous watchdog timeout).
3. **Precedence 3 (Time Truncation):** `TIMEOUT` (`WATCHDOG_KILLED` or `TIMEOUT_POLICY_EXCEEDED`).
4. **Precedence 4 (Verified Feasibility):** `SUCCESS` (Oracle verified, $T_{\text{dynamic}} \le 30.0$ s).
5. **Precedence 5 (Certified Infeasibility):** `UNSAT` (Exact refutation, $T_{\text{dynamic}} \le 30.0$ s).
6. **Precedence 6 (Unclassified Failure):** `UNKNOWN_TERMINATION` / `FAILED`.

### 5.4 Fail-Closed `memory.events` Read Error
If `memory.events` cannot be read or parsed, supervisor **shall not assume success**. It must halt execution with status `RESOURCE_GUARD_INTEGRITY_ERROR`.

---

## 6. IPC Protocol & Buffer Safety

1. **Transport:** Unidirectional JSON transmission over worker `stdout` pipe, with auxiliary diagnostics on `stderr`.
2. **Payload Size Bound:** The complete serialized JSON message emitted on `stdout` must not exceed $1\text{ MiB}$ ($1048576$ bytes). Output exceeding this threshold triggers immediate abort with `IPC_PAYLOAD_LIMIT_EXCEEDED`.
3. **Deadlock Prevention:** The supervisor must read `stdout` and `stderr` concurrently using `proc.communicate(timeout=...)` or non-blocking selector polling. Blocking on `proc.wait()` while pipes are unbuffered is strictly prohibited to avoid standard OS pipe buffer deadlocks ($64\text{ KiB}$).
4. **Schema Enforcement:** The terminal line of worker `stdout` must parse into a valid `ValidatedResultDict` dictionary containing `status`, `is_feasible`, `c4_duration_ns`, `c5_duration_ns`, `makespan`, and `schedule`. Malformed, truncated, or duplicate JSON payloads fail closed with `IPC_SCHEMA_VALIDATION_ERROR`.

---

## 7. Ledger Architecture & Crash Recovery Contract (ODD-01)

In accordance with architectural decision `ODD-01`, SQLite persistence is formally adopted exclusively within **Work Package 7.3** (WP7.3).

### 7.1 SQLite Relational Schema
```sql
CREATE TABLE IF NOT EXISTS benchmark_runs (
    manifest_id TEXT PRIMARY KEY,
    manifest_content_digest TEXT NOT NULL,
    git_head TEXT NOT NULL,
    protocol_sha256 TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('INITIALIZED', 'RUNNING', 'COMPLETED', 'ABORTED'))
);

CREATE TABLE IF NOT EXISTS case_records (
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    fixture_id TEXT NOT NULL,
    algorithm TEXT NOT NULL,
    run_type TEXT NOT NULL CHECK(run_type IN ('PRIMARY', 'DIAGNOSTIC')),
    repeat_index INTEGER NOT NULL,
    seed INTEGER,
    status TEXT NOT NULL CHECK(status IN (
        'PENDING', 'RUNNING', 'COMPLETED', 'TIMEOUT',
        'MEMORY_LIMIT_EXCEEDED', 'FAILED', 'CRASH_ABORTED'
    )),
    c1_duration_ns INTEGER,
    c4_duration_ns INTEGER,
    c5_duration_ns INTEGER,
    dynamic_wall_s REAL,
    proc_wall_s REAL,
    rss_peak_bytes INTEGER,
    makespan INTEGER,
    is_feasible INTEGER CHECK(is_feasible IN (0, 1, NULL)),
    error_message TEXT,
    started_at_utc TEXT,
    completed_at_utc TEXT,
    PRIMARY KEY (manifest_id, case_id),
    FOREIGN KEY (manifest_id) REFERENCES benchmark_runs(manifest_id)
);
```

### 7.2 Crash Recovery Invariants (`max_retries = 0`)
1. **Recovery Sweep:** Upon initiating a `resume` operation, supervisor queries `case_records` where `status = 'RUNNING'`.
2. **Permanent Sealing:** Every orphaned `RUNNING` record is updated to `status = 'CRASH_ABORTED'`, `error_message = 'ORCHESTRATOR_CRASH_OR_UNEXPECTED_TERMINATION'`.
3. **Zero Automated Retry:** `max_retries` is fixed at $0$. Aborted cases are never transitioned back to `PENDING` automatically.
4. **Digest Validation:** If the active manifest's `manifest_content_digest` differs from `benchmark_runs.manifest_content_digest`, the database connection is rejected with `ManifestMismatchError`.

---

## 8. Experimental Partition & Diagnostic Segregation

The 896 benchmark cases are partitioned strictly into two mutually exclusive sets:
1. **PRIMARY Benchmark Cases ($N_{\text{primary}} = 416$):**
   - Deterministic solvers (CP-SAT, DFS, Greedy): $32 \times 3 \times 1 = 96$ cases (`repeat_index = 0`, `seed = None`).
   - Stochastic solver (Randomized Search): $32 \times 1 \times 10 = 320$ cases (`repeat_index = 0..9`, unique PRNG seeds via D-WP6-01).
   - Authoritative for solve rate ($R_{\text{solve}}$), makespan optimality, and primary runtimes.
2. **DIAGNOSTIC Jitter Cases ($N_{\text{diag}} = 480$):**
   - CP-SAT: $32 \times 5 = 160$ cases.
   - DFS: $32 \times 5 = 160$ cases.
   - Greedy: $32 \times 5 = 160$ cases.
   - Randomized Search: $0$ cases.
   - Dedicated exclusively to environmental noise quantification ($s_{\text{jitter}}, \text{CV}_{\text{jitter}}$). Telemetry is isolated and strictly barred from altering primary solve metrics ([`TRACK4_COMPARISON_PROTOCOL.md#L297-L300`](TRACK4_COMPARISON_PROTOCOL.md#L297-L300)).

---

## 9. Phased Subpackage Decomposition (WP7.1, WP7.2, WP7.3)

| Subpackage | Component Title | Primary Artifacts | Scope & Boundaries | Gating Level |
| :--- | :--- | :--- | :--- | :---: |
| **WP7.1** | ResourceGuard & Subprocess Isolation | `experiments/m3/resource_guard.py`<br>`experiments/m3/worker.py`<br>`experiments/m3/test_resource_guard.py` | cgroup v2 manager, memory limits, startup handshake barrier, watchdog timer, process tree reaping, IPC streaming. **Zero real solver execution (mock payload only).** | **L1** |
| **WP7.2** | Solver Adapters & Oracle Integration | `experiments/m3/solver_backends.py`<br>`experiments/m3/test_solver_integration.py` | Real CP-SAT, recursive DFS, Greedy, Randomized Search execution bindings, independent `check_schedule` arbitration, nanosecond timing instrumentation. | **L2** |
| **WP7.3** | Orchestrator & SQLite Ledger Engine | `experiments/m3/benchmark_orchestrator.py`<br>`experiments/m3/benchmark_ledger.py`<br>`experiments/m3/test_orchestrator_ledger.py` | SQLite schema, atomic state engine, crash recovery (`max_retries=0`), canonical 896 case loop, telemetry export (CSV/JSON). | **L3** |

---

## 10. Human Decision Gate Structure & Implementation Authority

```mermaid
flowchart TD
    Contract["QIT-M3-WP7-CONTRACT-01 v1.0 (This Specification)"] --> Gate1["Human Approval Gate G-WP7.1"]
    Gate1 --> Impl1["WP7.1: ResourceGuard & Subprocess Isolation (Mock Only)"]
    Impl1 --> Gate2["Human Approval Gate G-WP7.2"]
    Gate2 --> Impl2["WP7.2: Real Solver Integration & Smoke Testing"]
    Impl2 --> Gate3["Human Approval Gate G-WP7.3"]
    Gate3 --> Impl3["WP7.3: Orchestrator & SQLite Ledger Engine"]
    Impl3 --> GateFull["Human Authorization Gate G-M3-4B-EXEC"]
    GateFull --> FullRun["Official 896-Case Benchmark Campaign"]
```

### 10.1 Implementation Invariants
- Publication of this specification does **not** authorize execution of WP7.1, WP7.2, or WP7.3.
- Advancing to each subpackage requires an explicit human authorization token and a dedicated task packet.
- In accordance with Milestone M3 governance, real benchmark execution remains strictly **`NOT_AUTHORIZED`**.
