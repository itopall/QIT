# QIT-M3-WP7-CONTRACT-01 v1.0.2 — Memory Causality & Attribution Addendum

### § 1. Document Identity, Status and Authority

1. **Document Identity:**
   - Formal Name: `QIT-M3-WP7-CONTRACT-01 v1.0.2 — Memory Causality & Attribution Addendum`
   - Canonical Repository Path: `docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_2_MEMORY_CAUSALITY_ADDENDUM.md`
   - Target Canonical Contract: `docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md` (internal version `v1.0.1`, SHA-256 `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`)
   - Preceding Addendum: `docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_1_CLARIFICATION_ADDENDUM_V1.md`
   - Governing Architectural Decisions: `sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md`
2. **Current Status:**
   `CONTRACT_APPROVED_BY_HUMAN_PENDING_IMPLEMENTATION`
3. **Authority and Precedence:**
   This document is an authoritative normative addendum formally ratified by explicit human operator approval under TASK-04C-D8 following independent canonical review (Antigravity TASK-04C-D7 `ACCEPT_FOR_HUMAN_CONTRACT_APPROVAL`). It specifies binding memory causality, process attribution, and active RSS race classifications supplementing `QIT-M3-WP7-CONTRACT-01 v1.0.1` and `Clarification Addendum v1`. All prior contract terms not explicitly modified herein remain in full force.
4. **Implementation Boundary:**
   Ratification of this normative contract establishes canonical policy consensus only. It does NOT authorize code modifications, test execution, cgroup operations, solver/oracle execution, SQLite database mutations, commit, push, or deployment. Implementation of these ratified principles across `budget_decision_engine.py`, `guarded_case_runner.py`, or `cgroup_lifecycle_guard.py` requires a separate, explicit implementation authorization gate.

---

### § 2. Normative Authority and Precedence Scope

1. **Historical Scope of F-01 Option A:**
   The approved F-01 Option A rule ratified in Clarification Addendum v1 §5 and DEC-0022 governed strictly and exclusively the ambiguous overlap where a verified cgroup `oom_kill` delta increase coincided with a supervisor watchdog intervention at the 32.0 s deadline.
2. **Ratified v1.0.2 Normative Extension:**
   Under explicit human operator approval (TASK-04C-D8), the F-01 Option A principle (namely: setting `status = MEMORY_LIMIT_EXCEEDED`, recording verified constraint evidence in `resource_violation`, reflecting physical cessation truth in `termination_reason` or assigning `UNKNOWN_TERMINATION`, and intentionally leaving `sub_status = None` when physical causality is unproven) is normatively extended to the following operational scenarios:
   - Scenario A1.b (Race 3): Active RSS ceiling breach followed by reaped SIGKILL exit lacking independent signal-sender provenance.
   - Scenario A2: Active RSS ceiling breach followed by natural process exit prior to or during intervention.
   - Scenario A3 (formerly B4): Concurrent active supervisor RSS intervention and kernel OOM counter increment.
   - Scenario B3: Kernel OOM counter increment with reaped SIGKILL exit where independent victim PID evidence is absent.
   - Scenario B5: Cgroup OOM counter increment where the reaped primary worker process completed execution with exit code 0.
   - Scenarios B6a and B6b: Cgroup OOM counter increment where the reaped primary worker process terminated with a non-zero exit code or fatal crash signal.
3. **Strict Non-Expansion of Storage Schema:**
   All classifications under this addendum utilize strictly the existing Contract Section 5.4 enum sets (`TerminalStatus`, `SubStatus`, `TerminationReason`, `ResourceViolation`) and SQLite ledger columns defined in Contract Section 7.1 (`case_records`). No new enum values, columns, tables, or database migrations are authorized.

---

### § 3. Multi-Process OOM Attribution and Physical Causality

1. **Aggregate Cgroup Counter vs. Process Identity:**
   In Linux cgroup v2, `memory.events: oom_kill` counts the cumulative number of processes within the cgroup hierarchy terminated by the Linux kernel OOM killer. It constitutes conclusive direct proof of physical memory constraint invalidation within the cgroup slice under Precedence 2, but provides zero process-level attribution (it does not disclose the PID, process group, or command line of the killed entity).
2. **Precedence Hierarchy and Direct Breach vs. Passive Telemetry:**
   - **Precedence 1 Invariant (Infrastructure & Telemetry Integrity):** Any unreadable, missing, or malformed `memory.events` file, or corrupted exit evidence, fails closed immediately as `status = FAILED`, `sub_status = RESOURCE_GUARD_INTEGRITY_ERROR`, and `resource_violation = NONE`. Evidence invalidity must never be treated as a valid OOM breach.
   - **Precedence 2 (Direct Physical Resource Breach):** A verified increment `oom_kill_delta > 0` definitively establishes `status = MEMORY_LIMIT_EXCEEDED` and `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL`. Under Precedence 2, this verified constraint breach strictly overrides Precedence 3 (`TIMEOUT`), Precedence 4 (`SUCCESS`), Precedence 5 (`UNSAT`), and Precedence 6 (`FAILED`).
   - **Passive Telemetry Separation:** Standalone allocation stalls (`oom_delta > 0` with `oom_kill_delta == 0`) and passive resident memory readings below ceiling do NOT constitute direct breach proof and never override timeout (Precedence 3) or domain results (Precedence 4/5).
   - **Preservation of F-01 Option A:** When `oom_kill_delta > 0` coincides with a watchdog expiration at 32.0 s, Precedence 2 ensures the status is `MEMORY_LIMIT_EXCEEDED` (never demoted to `TIMEOUT`), while unprovable physical causality leaves `sub_status = None` and sets `termination_reason = UNKNOWN_TERMINATION`.
3. **Decoupling Constraint Breach from Reaped Worker Cessation:**
   - Although `oom_kill_delta > 0` irrevocably sets `status = MEMORY_LIMIT_EXCEEDED`, the physical `termination_reason` of the directly reaped primary worker cannot be recorded as `SIGKILL_KERNEL_OOM` unless independent, PID-level physical evidence directly confirms that the reaped primary worker was the specific process terminated by the kernel OOM killer.
   - Generic process tracking (such as `cgroup.procs` listing) or generic exit notifications (such as netlink `PROC_EVENT_EXIT`) do not prove OOM victimhood or signal sender. Exit notifications report exit code and signal number; they do not identify the signaling actor or kernel OOM invocation.
   - Independent victim proof requires explicit kernel telemetry matching the reaped worker's PID (such as console logs: `"Out of memory: Killed process <pid> (<comm>)"` or auditd event records). Any proposed kernel telemetry mechanism must be independently audited and proven for the exact fields it exposes before causal attribution is granted.
   - In the absence of direct victim PID evidence, an execution exhibiting `oom_kill_delta > 0` and a reaped SIGKILL exit code must be classified under Scenario B3 (`status = MEMORY_LIMIT_EXCEEDED`, `sub_status = None`, `termination_reason = UNKNOWN_TERMINATION`, `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL`).
4. **Multi-Process Survival Semantics (Direct Evidence vs. Physical Inference):**
   - Directly Observed Evidence: `oom_kill_delta > 0` occurs in the cgroup slice, while the directly reaped primary worker completes with `exit_code == 0` (Scenario B5), `exit_code > 0` (Scenario B6a), or a fatal crash signal other than SIGKILL (Scenario B6b).
   - Physical Truth of Primary Worker: Because kernel OOM termination unconditionally delivers an uncatchable SIGKILL, a primary worker exiting with code 0 or > 0 was definitively NOT killed by the kernel OOM killer.
   - Physical Inference vs. Direct Telemetry: While it is physically inferred that some other descendant process within the cgroup hierarchy was the OOM victim, the identity of that process remains unproved absent kernel logs. Therefore, `termination_reason` must truthfully record the primary worker's directly observed cessation (`EXIT_ZERO`, `EXIT_NONZERO`, or `WORKER_CRASH_SIGNAL`), while `sub_status` is left unassigned (`None`).

---

### § 4. Active RSS Supervision Races, Cleanup Obligations, and Timestamp Disambiguation

1. **Cgroup-Wide Scope of `cgroup.kill`:**
   In Linux cgroup v2, writing `1` to `cgroup.kill` sends SIGKILL simultaneously to **all processes** currently residing within that cgroup slice hierarchy. It is an indiscriminate slice-level action, not a targeted single-PID signal.
2. **Four Decoupled Operational Concepts:**
   Active RSS monitoring strictly distinguishes four separate operational events:
   - **Limit Observation:** Measured physical resident memory satisfies $\text{RSS}_{\text{peak}} \ge 1073741824\text{ bytes}$ ($1\text{ GiB}$) at timestamp `t_rss_limit_observed`.
   - **Proactive Intervention Attempt:** Supervisor issues `cgroup.kill` targeting an actively living primary worker process at timestamp `t_rss_kill_attempted`. If the primary worker is observed to have already terminated prior to this action, no proactive intervention against that worker is attempted, and `t_rss_kill_attempted` must remain strictly `None`.
   - **Proven Physical Cessation:** Independent kernel provenance demonstrates that the primary worker terminated as a direct causal result of the supervisor's intervention (`rss_kill_completed is True`).
   - **Mandatory Lifecycle Cleanup:** Regardless of whether the primary worker exited naturally, crashed, or was killed, the supervisor retains an absolute obligation to ensure the cgroup slice is completely emptied (`cgroup.events: populated == 0`, `cgroup.procs` empty) during the teardown lifecycle stage (`cleanup_slice`). Cleanup actions are distinct from proactive RSS intervention and must never fabricate an RSS intervention timestamp.
3. **Primary Worker Liveness vs. Cgroup Population:**
   The termination of the primary worker process (PID) does NOT imply that the cgroup slice is empty. If descendant worker processes remain alive in the cgroup (`cgroup.events: populated == 1`), the supervisor must issue `cgroup.kill` as part of `cleanup_slice`. This teardown kill is a lifecycle cleanup obligation, not a proactive RSS intervention, and must never set `t_rss_kill_attempted`.
4. **Precedence 1 Invariant for Cleanup Failures:**
   If background descendant processes remain in the cgroup and the supervisor fails to empty the slice during teardown (`verify_cgroup_empty` returns False), the execution fails immediately with `status = FAILED`, `sub_status = CLEANUP_FAILED`, and `resource_violation = NONE` under Precedence 1. No observed memory limit violation overrides an infrastructure cleanup failure.
5. **Four Active RSS Race Classifications:**
   - **Race 1 (Natural Exit Prior to Intervention):** RSS limit breach is observed, but the primary worker completes natural exit before intervention is initiated (`worker_alive_before_kill is False`). Supervisor does not attempt a proactive worker kill: `t_rss_kill_attempted = None`. Reaped status: `exit_code in (0, >0)`. Classification: Scenario A2.
   - **Race 2 (Natural Exit After Intervention Attempt):** RSS limit breach is observed, supervisor initiates kill at `t_rss_kill_attempted`, but the worker completes exit before signal delivery (`exit_code in (0, >0)`, `rss_kill_completed is False`). Classification: Scenario A2.
   - **Race 3 (Unverified SIGKILL After Intervention Attempt):** RSS limit breach is observed, supervisor initiates kill at `t_rss_kill_attempted`, worker is reaped with SIGKILL (-9), but signal-sender provenance is absent (`rss_kill_completed is None`; GAP-01 condition). Classification: Scenario A1.b.
   - **Race 4 (Proven Supervisor SIGKILL):** RSS limit breach is observed, supervisor initiates kill, worker is reaped with SIGKILL, and independent kernel signal provenance confirms supervisor termination (`rss_kill_completed is True`). Classification: Scenario A1.a (Contract M-06 / S-05).

---

### § 5. Concurrent Memory Violation Collisions (Scenario A3)

1. **Unification of Colliding Branches:**
   Historical Scenario A3 and historical Scenario B4 describe the exact same physical and telemetry state: an active supervisor proactive RSS intervention coincident with a kernel `oom_kill` counter increment, a reaped child exit code of `-signal.SIGKILL` (-9), and unproven physical causality between the two killing mechanisms. They are unified into a single canonical decision branch: **Scenario A3 (formerly B4)**.
2. **Normative Tie-Breaking Rule for Competing Memory Violations:**
   When verified kernel OOM-kill (`oom_kill_delta > 0`) and verified active RSS ceiling breach (`rss_kill_triggered is True`, $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$) coincide without independent proof of which mechanism physically terminated the process:
   - `status = MEMORY_LIMIT_EXCEEDED`
   - `sub_status = None`
   - `termination_reason = UNKNOWN_TERMINATION`
   - `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL`
   **Normative Rationale:** Following the canonical decision matrix sequence (Contract Section 5.5), row M-05 (kernel-level OOM) precedes row M-06 (userspace supervisor RSS intervention). Hardware-enforced kernel memory exhaustion is granted normative reporting priority in `resource_violation` over proactive userspace intervention when both direct physical proofs exist concurrently. Both measurements remain fully preserved in telemetry columns (`oom_kill_delta > 0`, `rss_peak_bytes >= 1073741824`).

---

### § 6. Reaped Worker Abnormal Exit vs. Crash Signal (Scenarios B6a and B6b)

When `oom_kill_delta > 0` occurs in a cgroup and the reaped primary worker did not exit cleanly (`exit_code != 0`), the observed termination reason must strictly separate non-zero return codes from fatal OS crash signals:
1. **Scenario B6a (Non-Zero Process Exit Code):**
   The reaped worker process completed execution with a non-zero exit code (`exit_code > 0`, `fatal_signal is None`).
   - `status = MEMORY_LIMIT_EXCEEDED`
   - `sub_status = None`
   - `termination_reason = EXIT_NONZERO`
   - `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL`
2. **Scenario B6b (Fatal Crash Signal):**
   The reaped worker process was terminated by an unexpected fatal operating system signal other than SIGKILL (`exit_code < 0`, `fatal_signal in (11, 7, 6, 4)`: `SIGSEGV`, `SIGBUS`, `SIGABRT`, `SIGILL`).
   - `status = MEMORY_LIMIT_EXCEEDED`
   - `sub_status = None`
   - `termination_reason = WORKER_CRASH_SIGNAL`
   - `resource_violation = MEMORY_LIMIT_CGROUP_OOM_KILL`

---

### § 7. Contract Ratification vs. Implementation Authority

1. **Two-Stage Authorization Boundary:**
   - **Stage 1 (Contract Approval):** Human operator review and explicit ratification of this Addendum v1.0.2 text. Establishes canonical policy consensus. (Completed in TASK-04C-D8).
   - **Stage 2 (Implementation Approval):** A separate, explicit authorization grant permitting code modifications in `budget_decision_engine.py`, `guarded_case_runner.py`, and `cgroup_lifecycle_guard.py`. (NOT GRANTED in TASK-04C-D8).
2. **Non-Equivalence Principle:**
   Contract approval does NOT automatically grant implementation approval. No code files shall be modified, no test suites altered, and no cgroup execution undertaken until Stage 2 authorization is separately recorded.
3. **GAP-01 Retention:**
   GAP-01 remains open. No execution runner or test suite shall assert physical verification of Scenario A1.a (`SIGKILL_SUPERVISOR_MEMORY`) or Scenario B1 (`SIGKILL_KERNEL_OOM`) on the live host until verified kernel telemetry mechanisms are independently integrated and reviewed.

---

### § 8. Decision Matrix and Scope Specification

#### 8.1 Scope Specification
This decision matrix specifies the terminal state mappings for executions encountering verified active supervisor RSS interventions ($\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$) or verified cgroup kernel OOM-killer invocations (`oom_kill_delta > 0`) under the Track 4 comparison protocol.
- **In-Scope Boundary:** Mutually exclusive combinations of verified RSS ceiling enforcement, verified cgroup OOM counter increments, primary worker exit telemetry, watchdog deadline coincidence, and lifecycle cleanup.
- **Out-of-Scope Boundary:** Executions lacking direct breach evidence (such as allocation stalls without limit breach $\Delta_{\text{oom}} > 0, \Delta_{\text{oom\_kill}} = 0$, governed by Contract rows M-07/M-08), clean executions within policy limits (rows M-01/M-02), clean policy timeouts (row M-03), startup handshake faults (row M-10), and infrastructure/integrity errors (Precedence 1) remain governed exclusively by Contract Section 5.5.

#### 8.2 Decision Scenarios

##### Senaryo A1.a: Kanıtlanmış Supervisor RSS Kill (Tarihsel A1)
- **Evidence conditions:** `rss_telemetry_evidence_state == "VALID"`, `rss_peak_bytes >= 1073741824`, `t_rss_limit_observed < T_start + 32.0 s`, `rss_kill_triggered == True`, `t_rss_kill_attempted` valid, `exit_code == -signal.SIGKILL`, `fatal_signal == 9`, `rss_kill_completed == True` (proven via independent kernel signal sender telemetry), `oom_kill_delta == 0`, `watchdog_triggered == False`.
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `RSS_CEILING_EXCEEDED`
- **Termination reason:** `SIGKILL_SUPERVISOR_MEMORY`
- **Resource violation:** `MEMORY_LIMIT_RSS_PEAK`
- **Normative authority:** Original Contract Section 5.5 (M-06) and Section 5.6 (S-05).
- **Real guard feasibility:** **BLOCKED BY GAP-01**. The real guard cannot produce `rss_kill_completed == True` from userspace without kernel signal-sender provenance. Testable strictly via synthetic mock injection.
- **Acceptance dependency:** Requires future implementation and verification of kernel-level signal-sender telemetry (GAP-01 closure).

##### Senaryo A1.b: Nedenselliği Belirsiz Supervisor RSS Müdahalesi (Race 3)
- **Evidence conditions:** `rss_telemetry_evidence_state == "VALID"`, `rss_peak_bytes >= 1073741824`, `t_rss_limit_observed < T_start + 32.0 s`, `rss_kill_triggered == True`, `t_rss_kill_attempted` valid, `exit_code == -signal.SIGKILL`, `fatal_signal == 9`, `oom_kill_delta == 0`, `watchdog_triggered == False`, **ancak** bağımsız sinyal kaynağı kanıtı bulunmadığından `rss_kill_completed is None` (gerçek guard'ın doğal durumu).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `UNKNOWN_TERMINATION`
- **Resource violation:** `MEMORY_LIMIT_RSS_PEAK`
- **Normative authority:** Ratified v1.0.2 Normative Extension (§4.5, Race 3). F-01 Option A prensibinin aktif RSS sinyal belirsizliğine uygulanması.
- **Real guard feasibility:** Gerçek guard'ın canlı RSS aşımı müdahalesindeki doğal çıktı durumudur.
- **Acceptance dependency:** Normatif olarak onaylanmıştır (TASK-04C-D8); kod uygulaması ayrı yetki gerektirir.

##### Senaryo A2: RSS Sınır Aşımı Sonrası Doğal Çıkış (Kill Yok veya Yetişmedi)
- **Evidence conditions:** `rss_telemetry_evidence_state == "VALID"`, `rss_peak_bytes >= 1073741824`, `t_rss_limit_observed < T_start + 32.0 s`, `oom_kill_delta == 0`, `watchdog_triggered == False`. Either Variant A2.1 (`worker_alive_before_kill is False`, `t_rss_kill_attempted is None`) or Variant A2.2 (`t_rss_kill_attempted` recorded, `rss_kill_completed is False`). Reaped worker: `exit_code in (0, >0)`, `fatal_signal is None`. Cgroup cleanup successful (`populated == 0`).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `EXIT_ZERO` (`exit_code == 0` ise) veya `EXIT_NONZERO` (`exit_code > 0` ise)
- **Resource violation:** `MEMORY_LIMIT_RSS_PEAK`
- **Normative authority:** Ratified v1.0.2 Normative Extension (§4.5, Race 1 & Race 2).
- **Real guard feasibility:** Fully verifiable via synthetic test injection; observable under real guard during narrow microsecond exit races.
- **Acceptance dependency:** Normatif olarak onaylanmıştır (TASK-04C-D8); guard kodundaki zaman damgası düzeltmesi ayrı uygulama görevi gerektirir.

##### Senaryo A3 (formerly B4): Aktif RSS Müdahalesi ile Kernel OOM Çakışması
- **Evidence conditions:** `rss_peak_bytes >= 1073741824`, `rss_kill_triggered == True`, `oom_kill_delta > 0`, `exit_code == -signal.SIGKILL`, `fatal_signal == 9`, `causality.causality_established == False` (unproven physical killing mechanism).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `UNKNOWN_TERMINATION`
- **Resource violation:** `MEMORY_LIMIT_CGROUP_OOM_KILL`
- **Normative authority:** Ratified v1.0.2 Normative Extension (§5.2). M-05 öncelikli tie-breaking kuralı.
- **Real guard feasibility:** Verifiable via synthetic test injection; real execution produces this state when cgroup OOM occurs during an ongoing RSS kill sequence.
- **Acceptance dependency:** Normatif olarak onaylanmıştır (TASK-04C-D8); kod uygulaması ayrı yetki gerektirir.

##### Senaryo B1: Bağımsız Kanıtlanmış Kernel OOM Kill
- **Evidence conditions:** `memory_events == "VALID"`, `oom_kill_delta > 0`, `exit_code == -signal.SIGKILL`, `fatal_signal == 9`, `watchdog_triggered == False`, active RSS intervention not triggered, **and** independent kernel console/audit telemetry explicitly confirms the reaped primary worker PID was the OOM victim (`causality.causality_established == True`, `causality.proven_mechanism == "KERNEL_OOM"`).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `KERNEL_OOM_KILLED`
- **Termination reason:** `SIGKILL_KERNEL_OOM`
- **Resource violation:** `MEMORY_LIMIT_CGROUP_OOM_KILL`
- **Normative authority:** Original Contract Section 5.5 (M-05) and Section 5.6 (S-04).
- **Real guard feasibility:** **NOT PRODUCED BY STANDALONE REAL GUARD**. Real guard inspects `memory.events` but does not parse kernel logs (`/dev/kmsg`); without an external kernel telemetry provider, live OOM runs classify as B3.
- **Acceptance dependency:** Requires independent kernel victim PID telemetry integration and verification.

##### Senaryo B2: Kernel OOM ve Watchdog Çakışması
- **Evidence conditions:** `oom_kill_delta > 0`, `watchdog_triggered == True` veya `worker_alive_at_deadline == True`, `exit_code == -signal.SIGKILL`, `fatal_signal == 9`, killing mechanism unprovable (`causality.causality_established == False`).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `UNKNOWN_TERMINATION`
- **Resource violation:** `MEMORY_LIMIT_CGROUP_OOM_KILL`
- **Normative authority:** Approved Normative Rule: Clarification Addendum v1 §5 (F-01 Option A) and DEC-0022 §2 (OQ-04).
- **Real guard feasibility:** Fully verified in synthetic tests ([`test_budget_decision_engine.py#L428`](file:///home/vest/QIT/experiments/m3/test_budget_decision_engine.py#L428)); achievable in real executions under simultaneous timeout and OOM.
- **Acceptance dependency:** Already ratified; zero new dependency.

##### Senaryo B3: OOM Sayaç Artışı ve Nedenselliği Belirsiz SIGKILL (Gerçek Guard Durumu)
- **Evidence conditions:** `memory_events == "VALID"`, `oom_kill_delta > 0`, `exit_code == -signal.SIGKILL`, `fatal_signal == 9`, `watchdog_triggered == False`, active RSS intervention not triggered, **however** independent proof that the reaped primary worker was the specific OOM victim is absent (`causality.causality_established == False`).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `UNKNOWN_TERMINATION`
- **Resource violation:** `MEMORY_LIMIT_CGROUP_OOM_KILL`
- **Normative authority:** Ratified v1.0.2 Normative Extension (§3.3).
- **Real guard feasibility:** **DEFAULT REAL GUARD BEHAVIOR** during live cgroup OOM events in the absence of kernel log scraping.
- **Acceptance dependency:** Normatif olarak onaylanmıştır (TASK-04C-D8); kod uygulaması ayrı yetki gerektirir.

##### Senaryo B5: OOM Sayaç Artışı ve Reaped Ana Worker Doğal Çıkışı (Exit 0)
- **Evidence conditions:** `oom_kill_delta > 0`, directly reaped primary worker `exit_code == 0`, `fatal_signal is None`, `watchdog_triggered == False`, cgroup cleanup successful (`populated == 0`).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `EXIT_ZERO`
- **Resource violation:** `MEMORY_LIMIT_CGROUP_OOM_KILL`
- **Normative authority:** Ratified v1.0.2 Normative Extension (§3.4). Precedence 2 overrides Precedence 4 (`SUCCESS`), while physical exit 0 is truthfully recorded.
- **Real guard feasibility:** Fully testable with multi-process workers spawning an OOM-terminated child while parent exits 0.
- **Acceptance dependency:** Normatif olarak onaylanmıştır (TASK-04C-D8); kod uygulaması ayrı yetki gerektirir.

##### Senaryo B6a: OOM Sayaç Artışı ve Reaped Ana Worker Hata Kodu ile Çıkışı (Exit > 0)
- **Evidence conditions:** `oom_kill_delta > 0`, directly reaped primary worker `exit_code > 0`, `fatal_signal is None`, `watchdog_triggered == False`, cgroup cleanup successful (`populated == 0`).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `EXIT_NONZERO`
- **Resource violation:** `MEMORY_LIMIT_CGROUP_OOM_KILL`
- **Normative authority:** Ratified v1.0.2 Normative Extension (§6.1). Precedence 2 overrides Precedence 6 (`FAILED`).
- **Real guard feasibility:** Verifiable with multi-process workers where child OOM causes parent to handle error and exit with code > 0.
- **Acceptance dependency:** Normatif olarak onaylanmıştır (TASK-04C-D8); kod uygulaması ayrı yetki gerektirir.

##### Senaryo B6b: OOM Sayaç Artışı ve Reaped Ana Worker Ölümcül Sinyal ile Çökmesi
- **Evidence conditions:** `oom_kill_delta > 0`, directly reaped primary worker killed by fatal signal other than SIGKILL (`exit_code < 0`, `fatal_signal in (11, 7, 6, 4)`: `SIGSEGV`, `SIGBUS`, `SIGABRT`, `SIGILL`), `watchdog_triggered == False`, cgroup cleanup successful (`populated == 0`).
- **Status:** `MEMORY_LIMIT_EXCEEDED`
- **Sub-status:** `None`
- **Termination reason:** `WORKER_CRASH_SIGNAL`
- **Resource violation:** `MEMORY_LIMIT_CGROUP_OOM_KILL`
- **Normative authority:** Ratified v1.0.2 Normative Extension (§6.2). Precedence 2 overrides Precedence 6 (`FAILED`).
- **Real guard feasibility:** Verifiable via synthetic injection and multi-process crash tests.
- **Acceptance dependency:** Normatif olarak onaylanmıştır (TASK-04C-D8); kod uygulaması ayrı yetki gerektirir.

---

### § 9. Acceptance Dependencies and Open Evidence Gaps

1. **GAP-01 Retention (Userspace Signal Origin Indeterminacy):**
   - Status: **STRICTLY OPEN**.
   - Description: A userspace write of `1` to `cgroup.kill` followed by reaped status `-signal.SIGKILL` cannot differentiate supervisor termination from an external SIGKILL or kernel OOM kill without kernel signal-sender provenance.
   - Consequence: Scenario A1.a (`SIGKILL_SUPERVISOR_MEMORY`) cannot be physically claimed on live hosts.
2. **GAP-02 Status (Evidence Integrity vs. Physical Causality):**
   - Status: **INTEGRITY CLOSED / CAUSALITY OPEN**.
   - Description: Telemetry consistency checks in `budget_decision_engine.py` (matching `fatal_signal == -exit_code` and enforcing $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$) ensure fail-closed `RESOURCE_GUARD_INTEGRITY_ERROR` handling on corrupted inputs. However, this integrity logic does not resolve external physical causality or victim identification.
3. **PID-Level OOM Telemetry Dependency:**
   - Status: **OPEN ARCHITECTURAL PREREQUISITE FOR B1**.
   - Description: Distinguishing Scenario B1 from Scenario B3 on live runs requires an audited kernel log ingestion mechanism. Until such an adapter is ratified and integrated, live host runs encountering cgroup OOM terminate under Scenario B3.

---

### § 10. Canonical Compatibility and Supersession Boundaries

1. **Strict Preservation of Contract Precedence Hierarchy (Section 5.7):**
   - **Precedence 1 (Infrastructure & Integrity Faults):** `RESOURCE_GUARD_INIT_FAILED`, `RESOURCE_GUARD_INTEGRITY_ERROR`, `CLEANUP_FAILED`. Strictly unassailable by any memory event.
   - **Precedence 2 (Direct Physical Resource Breach):** `MEMORY_LIMIT_EXCEEDED` (applies strictly to direct breach evidence: verified `oom_kill_delta > 0` or verified active pre-watchdog $\text{RSS}_{\text{peak}} \ge 1\text{ GiB}$). Strictly overrides Precedence 3 (`TIMEOUT`), Precedence 4 (`SUCCESS`), Precedence 5 (`UNSAT`), and Precedence 6 (`FAILED`).
   - **Precedence 3 (Time Truncation):** `TIMEOUT` (`WATCHDOG_KILLED`, `TIMEOUT_POLICY_EXCEEDED`). Passive memory telemetry (`oom_delta > 0`, passive high RSS) never overrides timeout.
   - **Precedence 4 (Verified Feasibility):** `COMPLETED` (`SUCCESS`). Requires oracle pass and zero constraint breach.
   - **Precedence 5 (Certified Infeasibility):** `COMPLETED` (`UNSAT`). Requires certificate and zero constraint breach.
   - **Precedence 6 (Unclassified Failure):** `FAILED`.
2. **Preservation of Existing Decision Rows:**
   Rows M-01, M-02, M-03, M-04, M-07, M-08, M-09, M-10, M-11, M-12, M-13 remain 100% active and unaltered.
3. **Preservation of Synthetic Scenarios:**
   Scenarios S-01, S-02, S-03, S-06, S-07, S-08, S-09 remain 100% active and unaltered. S-04 maps to proven B1 (or B3 in real guard). S-05 maps to proven A1.a.
