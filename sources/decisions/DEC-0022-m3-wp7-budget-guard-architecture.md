# DEC-0022 — M3 WP7.1-04 Budget Guard Architecture Decisions

- **Status:** `ARCHITECTURAL_DECISIONS_APPROVED`; documentation `DOC_REWORK_PREPARED / PENDING_INDEPENDENT_REVIEW`
- **Decision date:** 2026-10-18
- **Scope:** OQ-01–OQ-05 design decisions for WP7.1-04, not implementation acceptance
- **Human approval source:** Human operator approval stated in task conversation; recorded as operator-reported and independently unverified (F-02).
- **Original contract:** [`docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md`](../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md), internal version `v1.0.1`
- **Original contract SHA-256:** `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`
- **Clarification:** [`QIT-M3-WP7-CONTRACT-01 v1.0.1 — Clarification Addendum v1`](../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_1_CLARIFICATION_ADDENDUM_V1.md)
- **Next gate:** `DOCUMENTATION_INDEPENDENT_REVIEW`

## 1. Authority and evidence limit

OQ-01–OQ-05 architectural approval was stated by the human operator in the task conversation. No independently inspectable repository approval artifact or persistent design-review report has been identified. The approval is recorded as operator-reported and independently unverified. Similarly, human operator explicitly approved F-01 Option A in the task conversation preceding DOC-REWORK-APPLY-01; no independently inspectable repository approval record is asserted.

DEC-0022 records these operator-approved design choices; its own approval statements do not constitute independent repository evidence or retroactive acceptance. This decision records design authority only. It is not independent review acceptance or evidence that the lifecycle, solver, oracle, watchdog or cgroup controls operate correctly. The linked clarification addendum identifies its limited precedence over particular original contract clauses; the original contract file and hash are preserved.

## 2. Decisions, reasons and alternatives

### OQ-01 — Startup handshake

**Decision:** Choose approach B. `T_spawn` is recorded when Popen returns the PID. PID admission, memory-limit verification and successful START write/flush complete within five seconds. `T_admitted` and `T_start` remain distinct. No worker ACK is added. Flush does not prove that the worker read START or passed self-check.

**Reason:** The contract requires a completed handshake, while its prior admission-only interval leaves START outside the measured end event. The existing protocol can demonstrate supervisor transmission without another message. **Alternatives rejected:** A, admission alone, omits START from completion; C adds ACK IPC and new races without an approved need. The addendum resolves the original formula's limited conflict.

### OQ-02 — Thresholds and races

**Decision:** Startup exceeds its limit only at `> 5.0 s`; `C4 > 30.0 s` or `T_dynamic > 30.0 s` is policy timeout. At `T_start + 32.0 s`, a worker still alive is subject to watchdog kill. Preserve separate liveness, kill-action and reap evidence. Do not relabel a verified prior exit. Do not invent a physical mechanism when event order is unproved. A durable terminal outcome cannot be changed by late IPC or telemetry.

**Reason:** Exact boundary behavior follows the contract's comparisons; physical kill attribution needs its own evidence. **Alternative rejected:** deriving watchdog causality from reap time, a deadline timestamp or SIGKILL status alone.

### OQ-03 — Policy versus watchdog

**Decision:** Thirty seconds is a C4/`T_dynamic` policy-classification boundary, with no automatic 30-second kill. The 32-second deadline is the active watchdog boundary. WP7.1-04A validates synthetic C4/C5 arithmetic and decisions only. Synthetic worker payloads are not real solver measurements; real solver timestamp and independent oracle work belongs to WP7.2. Preserve canonical `RunCaseDescriptor.timeout_seconds = 30`.

**Reason:** A completed run can exceed the algorithmic policy yet exit before the watchdog. **Alternative rejected:** making the policy threshold a new termination timer or accepting synthetic durations as real solver evidence.

### OQ-04 — OOM and watchdog causality

**Decision (including F-01 Option A):** Verified `oom_kill` delta is direct memory-violation evidence. SIGKILL or `oom` delta alone is not. Keep watchdog and OOM observations separate, preserve the contract's status precedence, and use the existing `termination_reason = UNKNOWN_TERMINATION` when the actual physical mechanism cannot be proved. When verified cgroup `oom_kill` overlaps with a watchdog action and physical termination causality cannot be established, subject to higher-priority integrity and infrastructure rules, `status` remains `MEMORY_LIMIT_EXCEEDED`, `resource_violation` remains `MEMORY_LIMIT_CGROUP_OOM_KILL`, and **no causal terminal sub-status is assigned**. An absent sub-status is intentional and is not an omitted or invalid record. `UNKNOWN_TERMINATION` is strictly a termination reason and is not assigned as a sub-status. Neither `KERNEL_OOM_KILLED` nor `WATCHDOG_KILLED` is assigned without causal proof, the proved memory limit violation is never demoted to `TIMEOUT` or `FAILED`, and no new enum or SQLite column is introduced. Missing or invalid `memory.events` evidence causes a fail-closed integrity error, never a zero assumption.

**Authority source:** Human operator explicitly approved F-01 Option A in the task conversation preceding DOC-REWORK-APPLY-01; no independently inspectable repository approval record is asserted.

**Reason:** Memory violation evidence and physical termination cause are distinct. A causal terminal sub-status cannot be fabricated for unproved causality. Existing terminal fields continue to carry the verified evidence (`MEMORY_LIMIT_EXCEEDED`, `MEMORY_LIMIT_CGROUP_OOM_KILL`, `UNKNOWN_TERMINATION`). Intentionally leaving sub-status unassigned represents the exact causal reality and requires no new enum. A kernel counter and a supervisor kill can both appear within one observation interval without proving which action ended the worker. **Alternatives rejected:** assigning `UNKNOWN_TERMINATION` as a sub-status, guessing `KERNEL_OOM_KILLED` or `WATCHDOG_KILLED` without causal proof, demoting memory violations to `TIMEOUT`/`FAILED`, classifying by exit code or passive `oom`/RSS alone, assigning a definite OOM/watchdog cause from unordered observations, or creating unnecessary schema expansions.

### OQ-05 — Lifecycle security gate

**Decision:** NB-04 fallback PID reuse, NB-05 delegated cgroup v2 root validation, NB-06 duplicate `cgroup.events` keys, and NB-07 `populated` values outside `0/1` are each `BLOCKER_BEFORE_INTEGRATION`. They do not block pure synthetic WP7.1-04A. They require separate remediation and independent review before WP7.1-04B lifecycle integration. L1 synthetic evidence cannot substitute for real cgroup verification.

**Reason:** The findings concern real process identity and kernel-control evidence at the lifecycle boundary. **Alternative rejected:** treating mock decision tests as closure of these real environment risks or deferring them until L2/L3.

## 3. Work split and open verification obligations

- **WP7.1-04A — Pure Budget Decision Engine:** injected monotonic time, timestamp/evidence model, deadline and policy arithmetic, deterministic synthetic decisions. No real subprocess, cgroup, solver or oracle operation.
- **WP7.1-04B — Lifecycle Integration:** spawn/attach/START, watchdog trigger, kill/reap/cleanup, IPC and terminal-result integration. NB-04–07 must be fixed and independently reviewed first.
- Independently review the clarification addendum's startup formula, exact 5/30/32-second boundaries, M-05 limited mechanism rule and terminal immutability against the original contract.
- Later verify actual cgroup v2 delegation, process identity, event parsing, memory-counter integrity and race handling in the appropriate separately authorized environment. Real solver timestamps and oracle results require WP7.2; L2 and L3 retain separate gates.

## 4. Authorization boundary

This decision and its documentation do **not** authorize WP7.1-04A or WP7.1-04B implementation, code or test changes, test execution, subprocess/cgroup operation, real solver/oracle work, benchmark execution, commit or push. Independent documentation review remains pending. The original WP7 contract's separate human gates continue to apply.
