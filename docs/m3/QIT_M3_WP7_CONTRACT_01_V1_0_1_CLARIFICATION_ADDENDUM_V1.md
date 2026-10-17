# QIT-M3-WP7-CONTRACT-01 v1.0.1 — Clarification Addendum v1

- **Document type:** Limited normative clarification of the WP7 contract
- **Task:** `QIT-M3-WP7.1-04-DOC-REWORK-APPLY-01`
- **Status:** `DOC_REWORK_PREPARED / PENDING_INDEPENDENT_REVIEW`
- **Decision record:** [DEC-0022](../../sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md)
- **Original contract:** [`docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md`](QIT_M3_WP7_CONTRACT_01_V1_0.md), internal version `v1.0.1`
- **Original contract SHA-256:** `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`

The original contract is unchanged. This addendum covers only approved OQ-01–OQ-05 decisions. Its normative priority is limited to the exact clauses identified in the table below. All other contract terms, including the separate authorization gates, remain in force. Preparing this document neither establishes independent review acceptance nor authorizes implementation, tests, subprocess or cgroup execution, solver/oracle work, or benchmark execution. WP7.1-04A, WP7.1-04B, L2 and L3 require separate authorization.

## 1. Limited precedence map

| Original contract clause | Scope of this addendum's priority |
| :--- | :--- |
| BC-02 startup completion, line 47; sequence diagram, lines 97–102; timing interval, line 170; `STARTUP_TIMEOUT_EXCEEDED`, line 243; M-10, line 262 | Sections 2 and 3 replace **only** the interpretation that `T_admitted - T_spawn` alone completes the five-second startup handshake. The completion measure is successful START flush: `T_start - T_spawn <= 5.0 s`. Admission remains a separate prerequisite and timestamp. |
| Timestamp table, lines 160–162 | Section 2 specifies the exact capture events for these three existing markers, particularly the successful completion of START flush for `T_start`. |
| Watchdog envelope, lines 50 and 172; `WATCHDOG_TIMEOUT_EXCEEDED`, line 242; M-04/M-09, lines 256 and 261 | Section 3 requires evidence that the worker was still alive at `T_start + 32.0 s`. Reap completion or process wall time alone is not proof of liveness at that instant. The existing timeout classification applies when watchdog termination is established. |
| Terminal state and conflicting-write rules, lines 65–69 | Section 3 specifies the treatment of late IPC and telemetry after a terminal result has been durably committed. |
| OOM/watchdog discussion, lines 214–245; M-05, line 257; precedence, lines 279–286 | Section 5 preserves the status precedence but limits M-05's definite `SIGKILL_KERNEL_OOM` physical-mechanism attribution and `KERNEL_OOM_KILLED` causal sub-status to cases with causal evidence. An ambiguous same-interval mechanism uses the existing `UNKNOWN_TERMINATION` value, leaves terminal sub-status unassigned, and preserves independently proved resource violation and counter evidence separately. |
| `memory.events` integrity rule, lines 288–289 | Section 5 makes missing files, malformed content and missing required counters explicit fail-closed read/parse failures. |
| WP7.1/WP7.2 boundary, lines 378–380; authorization, lines 398–401 | Sections 4 and 6 specify the 04A/04B split and the NB-04–07 integration gate without opening any implementation or execution gate. |

This map does not grant general precedence over the original contract. In particular, the memory ceiling, oracle requirements, no-retry rule, IPC terminal schema and ledger authorization remain governed by the original text.

## 2. OQ-01 — Five-second startup handshake

The supervisor records monotonic timestamps at these distinct events:

1. `T_spawn`: `subprocess.Popen` returns the worker PID. A timestamp taken before the call is not `T_spawn`.
2. `T_admitted`: the PID has been written to `cgroup.procs` and readback has verified its membership. This timestamp is retained separately.
3. `T_start`: writing the START token and flushing worker stdin have both completed successfully. START must not be sent until PID membership, `memory.max = 1073741824` and `memory.swap.max = 0` have been verified.

PID admission, both limit verifications and successful START flush must complete no later than `T_spawn + 5.0 s`. The startup completion rule is `T_start - T_spawn <= 5.0 s`; a duration `> 5.0 s`, or failure of any required startup operation, yields `FAILED` with sub-status `RESOURCE_GUARD_INIT_FAILED`. An operation that fails within five seconds is still a startup failure; elapsed-time violation evidence is asserted only when the applicable five-second boundary was exceeded.

The original diagram and M-10 use `T_admitted - T_spawn <= 5.0 s` as the startup window. That expression remains useful for admission telemetry but is **not sufficient** for completed handshake acceptance. Section 1 gives this correction limited priority over those expressions. The worker receives no new ACK protocol. Successful flush proves supervisor transmission, not that the worker read START or passed its subsequent cgroup self-check; those outcomes require their own evidence.

## 3. OQ-02 — Thresholds, watchdog and event ordering

| Boundary | Decision |
| :--- | :--- |
| Startup exactly `5.0 s` | Within the limit when all Section 2 operations succeeded by that instant. Exceedance is strictly `> 5.0 s`. |
| `C4` or `T_dynamic` exactly `30.0 s` | No policy violation solely from that duration. If either is `> 30.0 s`, classify `TIMEOUT` with `TIMEOUT_POLICY_EXCEEDED`. |
| `T_start + 32.0 s` | If the worker is still alive at that deadline, initiate watchdog termination. No automatic kill is introduced at 30 seconds. |

The supervisor must keep distinct evidence for the deadline liveness observation, watchdog kill request and outcome, and direct-child reap. A previously verified worker exit is never relabeled as a watchdog kill. `T_exit` denotes completion of reaping and, alone, cannot establish that the worker was alive at the watchdog deadline. When the ordering of exit and kill cannot be proved, do not assert a definite physical `termination_reason`; use the contract's existing `UNKNOWN_TERMINATION` value. This rule does not turn a mere deadline timestamp or a SIGKILL exit code into proof of watchdog termination.

After a terminal result is durably committed, later IPC or telemetry cannot change it. A contradictory terminal write remains subject to the original `ConflictingLedgerError` rule. Evidence needed for the first terminal decision must be collected before that durable decision; this addendum does not authorize rewriting it after commit.

## 4. OQ-03 — Policy timing and evidence boundary

The 30-second limit classifies measured `C4` and `T_dynamic = C4 + C5`; it is not a 30-second automatic kill rule. The 32-second watchdog is the active termination boundary for a worker still alive at `T_start + 32.0 s`. The canonical `RunCaseDescriptor.timeout_seconds = 30` planning value remains unchanged.

WP7.1-04A may validate only synthetic C4/C5 arithmetic, consistency and decision logic. A synthetic worker's duration fields are synthetic input, not evidence that a real solver or oracle took that time. Real solver start/end instrumentation and independent oracle validation remain WP7.2 responsibilities. A supervisor can independently observe its own lifecycle timestamps, but these do not independently locate the internal solver invocation boundaries.

## 5. OQ-04 — OOM, watchdog and physical causality

An independently verified increase in `memory.events` `oom_kill` from the baseline is direct memory-violation evidence. SIGKILL exit status or an increase in `oom` alone is not OOM-kill proof. Active pre-watchdog RSS intervention remains the other direct memory-violation criterion under the original contract. Watchdog liveness/kill evidence and OOM counter evidence must be retained separately. The original infrastructure-fault, direct-memory-breach and timeout **status precedence** remains unchanged.

`resource_violation` records the independently verified constraint evidence; `termination_reason` records the physical mechanism of cessation. If OOM-kill and watchdog indications appear in the same observation interval and the mechanism that actually ended the worker cannot be proved, assign the existing `termination_reason = UNKNOWN_TERMINATION` rather than inventing a causal order. Verified `oom_kill` still supports `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL` and the contract's `MEMORY_LIMIT_EXCEEDED` status, subject to the original higher infrastructure-fault precedence. Conversely, a verified watchdog kill without `oom_kill` or prior active RSS intervention retains the contract's watchdog timeout result.

**Limited M-05 correction:** The M-05 `SIGKILL_KERNEL_OOM` mechanism and `KERNEL_OOM_KILLED` causal sub-status apply when kernel OOM-kill is shown to have ended the worker. An `oom_kill` delta by itself proves an OOM kill occurred in the managed cgroup, but does not resolve which same-interval kill ended this worker when a watchdog kill is also indicated.

**Approved normative rule (F-01 Option A):** When a verified cgroup oom_kill increase overlaps with a watchdog action and the physical termination mechanism cannot be causally established, no causal terminal sub-status is assigned. Subject to the existing higher-priority integrity and infrastructure rules, status remains MEMORY_LIMIT_EXCEEDED, resource_violation remains MEMORY_LIMIT_CGROUP_OOM_KILL, and termination_reason is UNKNOWN_TERMINATION. The OOM counter evidence and watchdog observation/action evidence are preserved separately. An absent causal sub-status is intentional and is not an omitted or invalid terminal record.

This rule has limited priority over the original contract M-05 row's unconditional assignment of `KERNEL_OOM_KILLED` sub-status solely under this ambiguous causal overlap condition:
- Applicable conditions: verified `oom_kill` delta increase present, overlapping OOM and watchdog indications, physical termination mechanism causally unprovable, and no higher-priority infrastructure or integrity error present.
- Field mapping: `status = MEMORY_LIMIT_EXCEEDED`, `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL`, `termination_reason = UNKNOWN_TERMINATION`, terminal sub-status: unassigned (none), with OOM and watchdog evidence preserved separately.
- `UNKNOWN_TERMINATION` is strictly a `termination_reason` value, never assigned as a terminal sub-status. Neither `KERNEL_OOM_KILLED` nor `WATCHDOG_KILLED` is assigned without causal proof, the proved memory limit violation is never demoted to `TIMEOUT` or `FAILED`, and no new enum or SQLite column is introduced. Other M-05 behaviors and all other decision matrix rows remain unchanged.

Missing, unreadable, malformed or required-counter-incomplete `memory.events` data must never be treated as zero delta. Apply the original fail-closed `RESOURCE_GUARD_INTEGRITY_ERROR` result. A successful exit or a watchdog indication cannot override this integrity fault.

## 6. OQ-05 — Security gate and authorization split

| Finding | Integration obligation |
| :--- | :--- |
| NB-04 — fallback PID reuse | Resolve process-identity and signaling risk before lifecycle integration. |
| NB-05 — delegated cgroup v2 root | Verify the authorized delegated cgroup v2 root before lifecycle integration. |
| NB-06 — duplicate `cgroup.events` keys | Remediate ambiguous control data before lifecycle integration. |
| NB-07 — `populated` outside `0` or `1` | Remediate invalid control values before lifecycle integration. |

Each finding is `BLOCKER_BEFORE_INTEGRATION`: it does not block the pure synthetic WP7.1-04A decision model, but requires a separate safety fix and independent review before WP7.1-04B lifecycle integration. L1 synthetic evidence cannot close checks that require a real cgroup. WP7.1-04A, WP7.1-04B, L2 and L3 remain separately unauthorized; this document grants no implementation, test, solver, oracle or benchmark execution authority.
