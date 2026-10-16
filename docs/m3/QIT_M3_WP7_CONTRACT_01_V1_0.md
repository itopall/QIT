# QIT Milestone M3 / Work Package 7 Binding Specification & Acceptance Contract
## Benchmark Execution, Process Isolation & Result Collection Engine (QIT-M3-WP7-CONTRACT-01 v1.0.1)

**Document Type:** Binding Work Package Specification & Acceptance Contract  
**Contract Identifier:** `QIT-M3-WP7-CONTRACT-01`  
**Version:** `v1.0.1`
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
2. **5-Second Startup Timeout ($T_{\text{startup\_timeout}} = 5.0$ s):** The supervisor must admit the worker and complete the startup handshake within $5.0$ seconds of $T_{\text{spawn}}$. Failure to complete the handshake aborts the case fail-closed with status `FAILED` (sub-status `RESOURCE_GUARD_INIT_FAILED`).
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
        S->>S: Mark FAILED (RESOURCE_GUARD_INIT_FAILED)
    else Self-Check Passes
        W->>W: Execute C1 (Load) -> C4 (Solve) -> C5 (Oracle Verify)
        alt Solved within 30.0s (C4 <= 30.0s) & Independent Oracle Verified
            W->>S: Emit single JSON result on stdout (< 1 MiB)
            W->>S: Clean Exit (0)
            S->>S: Verify T_dynamic <= 30.0s & Oracle Feasibility -> Mark SUCCESS
        else Exact Infeasibility Proved within 30.0s (C4 <= 30.0s) with Certified Proof
            W->>S: Emit JSON result on stdout (< 1 MiB)
            W->>S: Clean Exit (0)
            S->>S: Verify T_dynamic <= 30.0s & Certified Proof -> Mark UNSAT
        else Search exceeds 30.0s but exits before 32.0s
            W->>S: Emit JSON result on stdout
            W->>S: Clean Exit (0)
            S->>S: Detect C4 > 30.0s -> Mark TIMEOUT (TIMEOUT_POLICY_EXCEEDED)
        else Alive at 32.0s (Watchdog Expiry)
            S->>C: Write 1 to cgroup.kill (SIGKILL)
            S->>S: Record termination=SIGKILL_WATCHDOG, violation=WATCHDOG_TIMEOUT_EXCEEDED -> Mark TIMEOUT (WATCHDOG_KILLED)
        else Kernel OOM-Killer Invoked
            C->>W: Kernel OOM-Killer sends SIGKILL
            S->>C: Detect Delta_oom_kill > 0 in memory.events
            S->>S: Record termination=SIGKILL_KERNEL_OOM, violation=MEMORY_LIMIT_CGROUP_OOM_KILL -> Mark MEMORY_LIMIT_EXCEEDED
        else Physical Memory Ceiling Breached (Pre-Watchdog Active Guard)
            S->>C: Detect RSS_peak >= 1 GiB
            S->>C: Write 1 to cgroup.kill (SIGKILL)
            S->>S: Record termination=SIGKILL_SUPERVISOR_MEMORY, violation=MEMORY_LIMIT_RSS_PEAK -> Mark MEMORY_LIMIT_EXCEEDED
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
Interval: [T_spawn  -->  T_admitted]        : Startup Window (Max 5.0 s; failure -> FAILED (RESOURCE_GUARD_INIT_FAILED))
Interval: [T_solver_start --> T_solver_end] : Solver Search Time C4 (Max 30.0 s; > 30.0 s -> TIMEOUT)
Interval: [T_start  -->  T_exit]            : Watchdog Envelope (Max 32.0 s; >= 32.0 s -> SIGKILL via cgroup.kill)
```

1. **Policy Timeout vs Watchdog Grace:** The 30.0 s limit is the pre-registered algorithmic threshold. A run with $C_4 = 30.5$ s that exits cleanly at 31.2 s is recorded as **`TIMEOUT`** with failure code `TIMEOUT_POLICY_EXCEEDED`. The 2.0 s difference is reserved solely for worker teardown.
2. **Mandatory Oracle Verification for SUCCESS (M-01):** An exit code of 0 alone is strictly insufficient to claim **`SUCCESS`**. The solver candidate schedule must be independently validated and accepted by the domain oracle (`check_schedule` evaluates to valid/feasible, `is_feasible == 1`) within $C_4 \le 30.0\text{ s}$ and $T_{\text{dynamic}} \le 30.0\text{ s}$. If a worker exits with code 0 but the oracle refutes the schedule, or the result payload lacks a verified feasible schedule, the outcome cannot be credited with `SUCCESS` and must be classified as `FAILED` (sub-status `ORACLE_VALIDATION_FAILED` or `INVALID_RESULT_PAYLOAD`).
3. **Certified Proof Requirement for UNSAT Outcomes (M-02):** Solvers proving exact infeasibility within $\le 30.0$ s are recorded as **`UNSAT`** ($T_{\text{unsat}} = C_1 + C_4, C_5 = 0$) only when certified by an exact/complete solver capable of exhaustive refutation (e.g., CP-SAT or exhaustive DFS) emitting an explicit proof certificate (`is_feasible == 0`) ([`TRACK4_COMPARISON_PROTOCOL.md#L189-L194`](TRACK4_COMPARISON_PROTOCOL.md#L189-L194)). An exit code of 0 without valid proof of infeasibility (e.g., heuristic giving up or search termination without refutation) does not qualify as `UNSAT` and is classified as `FAILED`.

---

## 5. Memory Limit & OOM Classification

### 5.1 Disambiguation of OOM, OOM-Kill, RSS, and Supervisor-Initiated SIGKILL
To prevent conflation of distinct kernel and supervisor events, the architecture formally disambiguates four separate concepts:
1. **Kernel OOM-Kill (`oom_kill`):**
   - The Linux kernel out-of-memory killer selects a process in the cgroup and terminates it via kernel-generated `SIGKILL`.
   - Measured strictly via `memory.events` counter delta:
     $$\Delta_{\text{oom\_kill}} = \text{oom\_kill\_final} - \text{oom\_kill\_baseline}$$
   - An increment ($\Delta_{\text{oom\_kill}} > 0$) proves that a kernel-enforced OOM termination occurred.
2. **cgroup Memory Allocation Stall / OOM Condition (`oom`):**
   - The cgroup reaches its memory allocation ceiling (`memory.max`), and kernel direct memory reclaim fails to free sufficient pages or triggers an allocation stall.
   - Measured via `memory.events` counter delta:
     $$\Delta_{\text{oom}} = \text{oom\_final} - \text{oom\_baseline}$$
   - An increment ($\Delta_{\text{oom}} > 0$) records that an allocation stall occurred within the cgroup. Crucially, $\Delta_{\text{oom}} > 0$ in isolation does **not** establish direct proof of a fatal memory limit breach. In the absence of confirmed kernel OOM-killer termination ($\Delta_{\text{oom\_kill}} > 0$) or verified active physical memory ceiling breach ($\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$), an allocation stall accompanied by a non-zero exit code or crash signal cannot be assumed to be a memory limit violation. $\Delta_{\text{oom}}$ is preserved faithfully as diagnostic telemetry (`oom_delta`), but does not on its own elevate an outcome to `MEMORY_LIMIT_EXCEEDED`.
3. **Physical Memory Peak ($\text{RSS}_{\text{peak}}$):**
   - The empirical peak resident set size consumed by the worker process tree, sampled continuously via `/proc/<pid>/statm` (and validated via kernel `memory.peak`).
   - A measured $\text{RSS}_{\text{peak}} \ge 1073741824 \text{ bytes}$ ($1024\text{ MiB} / 1\text{ GiB}$) constitutes direct physical evidence of a memory limit breach, regardless of whether kernel counters incremented.
4. **Supervisor-Initiated `SIGKILL`:**
   - A signal 9 intentionally transmitted by the supervisor process (via writing `1` to `cgroup.kill` or invoking `os.killpg(pgrp, signal.SIGKILL)`).
   - Occurs strictly due to:
     - Hard watchdog expiration at $T_{\text{start}} + 32.0$ s (`SIGKILL_WATCHDOG`);
     - Startup handshake timeout at $5.0$ s (`SIGKILL_STARTUP_TIMEOUT`);
     - Active memory ceiling enforcement when $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$ is actively detected prior to watchdog expiry (`SIGKILL_SUPERVISOR_MEMORY`).
   - Supervisor-initiated `SIGKILL` is an external orchestrator action and must **never** be labeled as a kernel OOM-kill.

### 5.2 Direct Evidence Criteria for Memory Limit Violation
1. **Unyielding 1 GiB Ceiling:** In strict accordance with Track 4 specification ([`TRACK4_COMPARISON_PROTOCOL.md#L261-L263`](TRACK4_COMPARISON_PROTOCOL.md#L261-L263)), the memory ceiling is strictly 1 GiB ($1073741824$ bytes) with `memory.swap.max = 0`. Under no circumstances is this ceiling relaxed, raised, or given soft tolerance.
2. **Direct Proof Principle:** An execution outcome is classified as `MEMORY_LIMIT_EXCEEDED` if and only if direct, verified physical proof of memory limit breach is established through either:
   - **Criterion A (Verified Kernel OOM-Killer Invocation):** $\Delta_{\text{oom\_kill}} > 0$, confirming that the kernel OOM killer terminated the worker process group.
   - **Criterion B (Active Supervisor Memory-Guard Intervention):** Measured $\text{RSS}_{\text{peak}} \ge 1073741824\text{ bytes}$ ($1\text{ GiB}$) triggering proactive supervisor memory termination (`SIGKILL_SUPERVISOR_MEMORY`) prior to watchdog expiration.
3. **Exclusion of Standalone `Δoom > 0` as Memory Limit Violation:** An allocation stall counter increment ($\Delta_{\text{oom}} > 0$) with $\Delta_{\text{oom\_kill}} = 0$ and $\text{RSS}_{\text{peak}} < 1\text{ GiB}$ does **not** constitute direct proof of a memory limit breach. Non-zero exits or worker crashes occurring in the presence of $\Delta_{\text{oom}} > 0$ without Criterion A or B must not be classified as `MEMORY_LIMIT_EXCEEDED`; they are classified as `FAILED` (sub-status `UNKNOWN_TERMINATION` or `WORKER_ABNORMAL_EXIT`), with `resource_violation = NONE` while $\Delta_{\text{oom}}$ is preserved in the `oom_delta` telemetry column.
4. **Decoupling Violation Proof from OOM-Kill:** A memory limit breach does not strictly require a kernel OOM-kill if proactive supervisor memory-guard intervention established $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$ (Criterion B). Conversely, a verified kernel OOM-kill ($\Delta_{\text{oom\_kill}} > 0$, Criterion A) is definitive proof of memory exhaustion regardless of the sampled RSS reading.

### 5.3 Anti-Misclassification: Watchdog Timeout vs. Memory Limit Violations
1. **The Signal 9 Ambiguity:** When the 32.0 s watchdog expires, the supervisor writes `1` to `cgroup.kill`, terminating the worker process group via `SIGKILL`. The reaped child exit code indicates termination by signal 9.
2. **Mandatory Non-Conflation Rule:** A process terminated by supervisor watchdog (`SIGKILL_WATCHDOG`) must **never** be classified as `MEMORY_LIMIT_EXCEEDED` merely because $\Delta_{\text{oom}} > 0$ or because of a passive high RSS reading.
3. **Watchdog Verification Gate (M-09):** When the supervisor issues a watchdog kill at $T_{\text{proc}} \ge 32.0\text{ s}$:
   - If $\Delta_{\text{oom\_kill}} = 0$ and no active supervisor memory-guard kill was triggered prior to 32.0 s, the run is strictly recorded as:
     - `status = TIMEOUT` (sub-status `WATCHDOG_KILLED`)
     - `termination_reason = SIGKILL_WATCHDOG`
     - `resource_violation = WATCHDOG_TIMEOUT_EXCEEDED`
   - Any observed allocation stall count ($\Delta_{\text{oom}}$) and physical memory peak ($\text{RSS}_{\text{peak}}$) are recorded orthogonally in telemetry columns (`oom_delta`, `rss_peak_bytes`), but do **not** override the `TIMEOUT` classification.
   - Verified kernel OOM-kill ($\Delta_{\text{oom\_kill}} > 0$) or active pre-watchdog supervisor memory-guard intervention ($\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$, `SIGKILL_SUPERVISOR_MEMORY`) are evaluated strictly on their own independent direct evidence (Criterion A or B). In the absence of such direct intervention or kernel OOM evidence, watchdog termination remains definitively `TIMEOUT`.
   - Labeling a watchdog timeout as `MEMORY_LIMIT_EXCEEDED` due to passive memory readings or signal 9 exit status is an invalid classification and constitutes a contract breach.

### 5.4 Dedicated Telemetry Segregation: Termination Reason vs. Resource Violation Evidence
To prevent information loss and enable unambiguous post-run forensics, the execution engine records process termination mechanics and resource violation evidence in separate, orthogonal telemetry fields:
1. **`termination_reason` (Physical Mechanism of Process Cessation):**
   - `EXIT_ZERO`: Worker exited cleanly with return code 0.
   - `EXIT_NONZERO`: Worker terminated with a non-zero exit code (e.g., uncaught Python exception, internal solver error).
   - `SIGKILL_WATCHDOG`: Supervisor terminated process via `cgroup.kill` due to 32.0 s watchdog timer expiration.
   - `SIGKILL_STARTUP_TIMEOUT`: Supervisor terminated process due to 5.0 s startup handshake timeout.
   - `SIGKILL_KERNEL_OOM`: Linux kernel OOM-killer terminated process via SIGKILL ($\Delta_{\text{oom\_kill}} > 0$).
   - `SIGKILL_SUPERVISOR_MEMORY`: Supervisor terminated process via `cgroup.kill` prior to watchdog expiry upon detecting active $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$.
   - `WORKER_CRASH_SIGNAL`: Worker killed by unexpected fatal signal (`SIGSEGV`, `SIGBUS`, `SIGABRT`, `SIGILL`).
   - `UNKNOWN_TERMINATION`: Worker disappeared or terminated under unclassified circumstances.
2. **`resource_violation` (Evidence of Constraint Invalidation):**
   - `NONE`: No resource ceiling or policy threshold was breached by direct verified evidence.
   - `MEMORY_LIMIT_CGROUP_OOM_KILL`: Kernel OOM-killer killed process ($\Delta_{\text{oom\_kill}} > 0$).
   - `MEMORY_LIMIT_RSS_PEAK`: Physical resident memory reached or exceeded 1 GiB ceiling under active supervisor enforcement ($\text{RSS}_{\text{peak}} \ge 1073741824\text{ bytes}$).
   - `WALL_TIME_POLICY_EXCEEDED`: Algorithmic search time exceeded 30.0 s policy limit ($C_4 > 30.0$ s or $T_{\text{dynamic}} > 30.0$ s).
   - `WATCHDOG_TIMEOUT_EXCEEDED`: Process execution remained active at 32.0 s ($T_{\text{proc\_wall}} \ge 32.0$ s).
   - `STARTUP_TIMEOUT_EXCEEDED`: Startup handshake barrier exceeded 5.0 s ($T_{\text{admitted}} - T_{\text{spawn}} > 5.0$ s).

Both attributes are durably committed to the SQLite ledger (`case_records.termination_reason`, `case_records.resource_violation`) and emitted in JSON telemetry artifacts, while cgroup allocation stall counts ($\Delta_{\text{oom}}$) are stored in `case_records.oom_delta`.

### 5.5 OOM, Timeout & Termination Decision Matrix

The following authoritative decision matrix governs all terminal state classifications:

| Row | Execution Event / Physical State | Reaped Exit Status | $\Delta_{\text{oom\_kill}}$ | $\Delta_{\text{oom}}$ | $\text{RSS}_{\text{peak}}$ | Time Envelope | `termination_reason` | `resource_violation` | Terminal `status` | Sub-Status / Failure Code |
| :---: | :--- | :--- | :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- |
| **M-01** | Feasible solve verified by independent oracle (`check_schedule` valid, `is_feasible == 1`) within limits (Exit code 0 alone insufficient) | Exit code 0 | 0 | 0 | $< 1\text{ GiB}$ | $C_4 \le 30.0\text{ s}, T_{\text{dyn}} \le 30.0\text{ s}$ | `EXIT_ZERO` | `NONE` | `COMPLETED` | `SUCCESS` |
| **M-02** | Exact infeasibility proved by complete solver with valid certificate (`is_feasible == 0`) within limits (Exit code 0 alone insufficient) | Exit code 0 | 0 | 0 | $< 1\text{ GiB}$ | $C_4 \le 30.0\text{ s}, T_{\text{dyn}} \le 30.0\text{ s}$ | `EXIT_ZERO` | `NONE` | `COMPLETED` | `UNSAT` |
| **M-03** | Policy search overrun, clean exit | Exit code 0 | 0 | 0 | $< 1\text{ GiB}$ | $C_4 > 30.0\text{ s}, T_{\text{proc}} < 32.0\text{ s}$ | `EXIT_ZERO` | `WALL_TIME_POLICY_EXCEEDED` | `TIMEOUT` | `TIMEOUT_POLICY_EXCEEDED` |
| **M-04** | Supervisor watchdog expiry (baseline memory) | `SIGKILL` (9) | 0 | 0 | $< 1\text{ GiB}$ | $T_{\text{proc}} \ge 32.0\text{ s}$ | `SIGKILL_WATCHDOG` | `WATCHDOG_TIMEOUT_EXCEEDED` | `TIMEOUT` | `WATCHDOG_KILLED` |
| **M-05** | Kernel OOM killer termination | `SIGKILL` (9) | $> 0$ | $\ge 0$ | Any | Any | `SIGKILL_KERNEL_OOM` | `MEMORY_LIMIT_CGROUP_OOM_KILL` | `MEMORY_LIMIT_EXCEEDED` | `KERNEL_OOM_KILLED` |
| **M-06** | Supervisor RSS ceiling active termination | `SIGKILL` (9) | 0 | $\ge 0$ | $\ge 1\text{ GiB}$ | $T_{\text{proc}} < 32.0\text{ s}$ | `SIGKILL_SUPERVISOR_MEMORY` | `MEMORY_LIMIT_RSS_PEAK` | `MEMORY_LIMIT_EXCEEDED` | `RSS_CEILING_EXCEEDED` |
| **M-07** | Non-zero exit with allocation stall, lacking direct limit breach proof | Exit code $\ne 0$ | 0 | $> 0$ | $< 1\text{ GiB}$ | $T_{\text{proc}} < 32.0\text{ s}$ | `EXIT_NONZERO` | `NONE` | `FAILED` | `UNKNOWN_TERMINATION` |
| **M-08** | Worker crash signal with allocation stall, lacking direct limit breach proof | Fatal Signal | 0 | $> 0$ | $< 1\text{ GiB}$ | $T_{\text{proc}} < 32.0\text{ s}$ | `WORKER_CRASH_SIGNAL` | `NONE` | `FAILED` | `UNKNOWN_TERMINATION` |
| **M-09** | Supervisor watchdog expiry with passive allocation stall or passive RSS | `SIGKILL` (9) | 0 | $\ge 0$ | Any (passive) | $T_{\text{proc}} \ge 32.0\text{ s}$ | `SIGKILL_WATCHDOG` | `WATCHDOG_TIMEOUT_EXCEEDED` | `TIMEOUT` | `WATCHDOG_KILLED` |
| **M-10** | Startup handshake timeout | `SIGKILL` (9) | 0 | 0 | $< 1\text{ GiB}$ | $T_{\text{admitted}} - T_{\text{spawn}} > 5.0\text{ s}$ | `SIGKILL_STARTUP_TIMEOUT` | `STARTUP_TIMEOUT_EXCEEDED` | `FAILED` | `RESOURCE_GUARD_INIT_FAILED` |
| **M-11** | Worker crash (unrelated signal, no memory events) | Fatal Signal | 0 | 0 | $< 1\text{ GiB}$ | $T_{\text{proc}} < 32.0\text{ s}$ | `WORKER_CRASH_SIGNAL` | `NONE` | `FAILED` | `WORKER_CRASHED` |
| **M-12** | Worker non-zero abnormal exit (no memory events) | Exit code $\ne 0$ | 0 | 0 | $< 1\text{ GiB}$ | $T_{\text{proc}} < 32.0\text{ s}$ | `EXIT_NONZERO` | `NONE` | `FAILED` | `WORKER_ABNORMAL_EXIT` |
| **M-13** | Exit code 0 with oracle validation failure or invalid payload | Exit code 0 | 0 | 0 | $< 1\text{ GiB}$ | $C_4 \le 30.0\text{ s}$ | `EXIT_ZERO` | `NONE` | `FAILED` | `ORACLE_VALIDATION_FAILED` |

### 5.6 Synthetic Acceptance Scenarios
WP7 validation test suites verify compliance using nine deterministic synthetic test scenarios:
- **Scenario S-01 (Nominal Compliant Run):** Worker completes search in $14.2$ s, verifies solution in $0.1$ s, emits valid JSON, and exits with code 0. Measured $\text{RSS}_{\text{peak}} = 210\text{ MiB}$, $\Delta_{\text{oom}} = 0, \Delta_{\text{oom\_kill}} = 0$. Independent domain oracle (`check_schedule`) validates candidate schedule (`is_feasible == 1`, $T_{\text{dynamic}} = 14.3\text{ s} \le 30.0\text{ s}$). Result: `status = COMPLETED` (`SUCCESS`), `termination_reason = EXIT_ZERO`, `resource_violation = NONE`. Confirms that exit code 0 must be coupled with independent oracle verification for `SUCCESS`.
- **Scenario S-02 (Policy Overrun with Clean Shutdown):** Worker search completes at $C_4 = 30.7$ s, worker exits code 0 at $T_{\text{proc}} = 31.2$ s. Measured $\text{RSS}_{\text{peak}} = 310\text{ MiB}$, $\Delta_{\text{oom}} = 0, \Delta_{\text{oom\_kill}} = 0$. Result: `status = TIMEOUT` (`TIMEOUT_POLICY_EXCEEDED`), `termination_reason = EXIT_ZERO`, `resource_violation = WALL_TIME_POLICY_EXCEEDED`.
- **Scenario S-03 (Supervisor Watchdog Kill vs. OOM Disambiguation):** Worker executes an infinite loop without allocating excess memory ($\text{RSS}_{\text{peak}} = 250\text{ MiB}$, $\Delta_{\text{oom}} = 0, \Delta_{\text{oom\_kill}} = 0$). At $32.0$ s, supervisor timer expires and writes `1` to `cgroup.kill`. Child process terminates with exit status indicating `SIGKILL` (signal 9). Supervisor reads `memory.events`, verifies $\Delta_{\text{oom\_kill}} = 0, \Delta_{\text{oom}} = 0$, and records: `status = TIMEOUT` (`WATCHDOG_KILLED`), `termination_reason = SIGKILL_WATCHDOG`, `resource_violation = WATCHDOG_TIMEOUT_EXCEEDED`. The event is **not** recorded as OOM.
- **Scenario S-04 (Kernel OOM-Killer Invocation):** Worker rapidly allocates a massive contiguous array exceeding the 1 GiB cgroup limit. Kernel OOM-killer sends `SIGKILL` to the worker process. Supervisor reaps the child (killed by signal 9) and reads `memory.events`, detecting $\Delta_{\text{oom\_kill}} = 1$. Result: `status = MEMORY_LIMIT_EXCEEDED`, `termination_reason = SIGKILL_KERNEL_OOM`, `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL`.
- **Scenario S-05 (Physical RSS Ceiling Breach without Kernel OOM-Kill):** Worker incrementally allocates memory until supervisor RSS poller observes $\text{RSS}_{\text{peak}} \ge 1073741824\text{ bytes}$ ($1024\text{ MiB}$) prior to watchdog expiry. Supervisor immediately issues `cgroup.kill` before kernel direct reclaim invokes the OOM killer ($\Delta_{\text{oom\_kill}} = 0$). Result: `status = MEMORY_LIMIT_EXCEEDED`, `termination_reason = SIGKILL_SUPERVISOR_MEMORY`, `resource_violation = MEMORY_LIMIT_RSS_PEAK`. Confirms direct supervisor-verified physical memory breach.
- **Scenario S-06 (cgroup Allocation Stall with Non-Zero Exit / Lacking Direct Breach Proof):** Worker attempts allocation and triggers a reclaim stall; process terminates with exit code 1 at $T = 6.4$ s without receiving `SIGKILL`. Supervisor reads `memory.events`, discovering $\Delta_{\text{oom}} = 1$ and $\Delta_{\text{oom\_kill}} = 0$, with measured $\text{RSS}_{\text{peak}} < 1\text{ GiB}$. Because there is no direct proof of memory limit breach (no kernel OOM-kill and peak RSS remained below 1 GiB), this combination is **not** classified as `MEMORY_LIMIT_EXCEEDED`. Result: `status = FAILED` (`UNKNOWN_TERMINATION`), `termination_reason = EXIT_NONZERO`, `resource_violation = NONE`. The stall counter $\Delta_{\text{oom}} = 1$ is recorded in telemetry (`oom_delta = 1`) without asserting a false memory limit breach.
- **Scenario S-07 (Watchdog Termination with Passive Allocation Stall or Passive RSS):** Worker remains active at $32.0$ s and supervisor initiates watchdog termination via `cgroup.kill` (`SIGKILL_WATCHDOG`). Inspection of `memory.events` shows $\Delta_{\text{oom\_kill}} = 0$, while $\Delta_{\text{oom}} > 0$ or a passive high RSS was recorded without prior supervisor guard intervention. Because termination was caused by watchdog expiry and no kernel OOM-kill or pre-watchdog active memory guard kill occurred, the event is strictly classified as: `status = TIMEOUT` (`WATCHDOG_KILLED`), `termination_reason = SIGKILL_WATCHDOG`, `resource_violation = WATCHDOG_TIMEOUT_EXCEEDED`. Passive memory telemetry is recorded orthogonally in `oom_delta` and `rss_peak_bytes` without overriding timeout.
- **Scenario S-08 (Startup Handshake Timeout):** Worker process is spawned but fails to confirm readiness within $5.0$ s. Supervisor terminates worker via `cgroup.kill`. Result: `status = FAILED` (`RESOURCE_GUARD_INIT_FAILED`), `termination_reason = SIGKILL_STARTUP_TIMEOUT`, `resource_violation = STARTUP_TIMEOUT_EXCEEDED`.
- **Scenario S-09 (Oracle Validation Failure on Exit Zero):** Worker terminates with exit code 0 within $12.0$ s emitting a candidate solution, but the independent domain oracle (`check_schedule`) refutes the schedule (e.g., precedence constraint violated, `is_feasible == 0` for a claimed feasible run). Exit code 0 is insufficient. Result: `status = FAILED` (`ORACLE_VALIDATION_FAILED`), `termination_reason = EXIT_ZERO`, `resource_violation = NONE`.

### 5.7 Deterministic Precedence Hierarchy
When multiple events coincide at process boundary, supervisor resolves status via strict order of precedence:
1. **Precedence 1 (Infrastructure Fault):** `FAILED` (`RESOURCE_GUARD_INIT_FAILED`), `RESOURCE_GUARD_INTEGRITY_ERROR`, `CLEANUP_FAILED`.
2. **Precedence 2 (Direct Physical Resource Breach):** `MEMORY_LIMIT_EXCEEDED` (applies only upon direct proof: verified kernel OOM-kill $\Delta_{\text{oom\_kill}} > 0$ or active pre-watchdog supervisor memory-guard intervention $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$; passive high RSS or $\Delta_{\text{oom}} > 0$ without active intervention does not override watchdog timeout).
3. **Precedence 3 (Time Truncation):** `TIMEOUT` (`WATCHDOG_KILLED` or `TIMEOUT_POLICY_EXCEEDED`).
4. **Precedence 4 (Verified Feasibility):** `SUCCESS` (Oracle verified with valid schedule, $T_{\text{dynamic}} \le 30.0$ s, exit code 0 alone insufficient).
5. **Precedence 5 (Certified Infeasibility):** `UNSAT` (Exact refutation proof by complete solver, $T_{\text{dynamic}} \le 30.0$ s, exit code 0 alone insufficient).
6. **Precedence 6 (Unclassified Failure):** `UNKNOWN_TERMINATION` / `FAILED` (includes non-zero exits or crash signals lacking direct memory breach proof, even if $\Delta_{\text{oom}} > 0$).

### 5.8 Fail-Closed `memory.events` Read Error
If `memory.events` cannot be read or parsed, supervisor **shall not assume success**. It must halt execution with status `RESOURCE_GUARD_INTEGRITY_ERROR`.

---

## 6. IPC Protocol & Buffer Safety

1. **Transport:** Unidirectional JSON transmission over worker `stdout` pipe, with auxiliary diagnostics on `stderr`.
2. **Payload Size Bound:** The complete serialized JSON message emitted on `stdout` must not exceed $1\text{ MiB}$ ($1048576$ bytes). Output exceeding this threshold triggers immediate abort with `IPC_PAYLOAD_LIMIT_EXCEEDED`.
3. **Deadlock Prevention:** The supervisor must read `stdout` and `stderr` concurrently using `proc.communicate(timeout=...)` or non-blocking selector polling. Blocking on `proc.wait()` while pipes are unbuffered is strictly prohibited to avoid standard OS pipe buffer deadlocks ($64\text{ KiB}$).
4. **Schema Enforcement & Oracle Validation Gate:** The terminal line of worker `stdout` must parse into a valid `ValidatedResultDict` dictionary containing `status`, `is_feasible`, `c4_duration_ns`, `c5_duration_ns`, `makespan`, and `schedule`. Malformed, truncated, or duplicate JSON payloads fail closed with `IPC_SCHEMA_VALIDATION_ERROR`. Furthermore, exit code 0 alone does not establish `SUCCESS` or `UNSAT`: candidate schedules claiming feasibility (`is_feasible == 1`) must undergo independent oracle validation (`check_schedule`), and infeasibility claims (`is_feasible == 0`) must provide certified complete solver proof. Unverified payloads transition to `FAILED` (sub-status `ORACLE_VALIDATION_FAILED` or `INVALID_RESULT_PAYLOAD`).
5. **Supervisor Telemetry Enrichment:** Before committing terminal case outcomes, the supervisor augments worker payload metrics with independent kernel/cgroup guard observables: `termination_reason`, `resource_violation`, `rss_peak_bytes`, `oom_delta`, and `oom_kill_delta`.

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
    termination_reason TEXT,
    resource_violation TEXT,
    oom_delta INTEGER,
    oom_kill_delta INTEGER,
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
    Contract["QIT-M3-WP7-CONTRACT-01 v1.0.1 (This Specification)"] --> Gate1["Human Approval Gate G-WP7.1"]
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
