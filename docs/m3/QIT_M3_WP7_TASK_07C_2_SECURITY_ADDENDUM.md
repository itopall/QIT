# QIT M3 WP7 TASK-07C.2 — PROCESS OWNERSHIP AND PHYSICAL CLEANUP SECURITY ADDENDUM

**Document Type:** Binding Normative Security Contract & Acceptance Specification  
**Contract Identifier:** `QIT-M3-WP7-TASK-07C-2-SECURITY-ADDENDUM`  
**Version:** `v1.0.0-canonical`  
**Milestone:** `M3 — Scaling, Physical Realism, and Competitive Boundaries`  
**Work Package:** `WP7 — Benchmark Execution, Process Isolation & Result Collection Engine`  
**Governing Baseline Contracts:**
- `docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md` (`v1.0.1`, SHA-256 `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`)
- `docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_1_CLARIFICATION_ADDENDUM_V1.md`
- `docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_2_MEMORY_CAUSALITY_ADDENDUM.md`
- `sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md`
- `sources/decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md`
- `experiments/m3/benchmark_ledger.py` (TASK-07A & TASK-07C.1 baseline)

**Status:**
`STATUS: CANONICAL SECURITY CONTRACT — IMPLEMENTATION NOT AUTHORIZED`

---

## 1. Document Identity, Scope, and Authority Boundary

### 1.1 Document Authority and Human Approval Scope
1. **Materialization Authority:** Explicit human operator approval authorizes solely the drafting and canonical materialization of this normative security specification (`docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`).
2. **Implementation Non-Authorization:** This document establishes canonical architectural and normative requirements only. It does **NOT** authorize code modifications, schema migrations, unit/integration test mutations, process spawning, cgroup manipulation, or benchmark execution.
3. **Non-Claim of Existing Compliance:** This document does NOT assert or claim that existing production code (`experiments/m3/benchmark_ledger.py`, `cgroup_lifecycle_guard.py`, `worker.py`) currently complies with the requirements defined herein. Implementation and verification remain gated behind a separate human decision gate.
4. **Target Scope:** This specification governs process ownership, pre-admission crash windows, targeted process termination, durable physical cleanup proofs, operating system trust boundaries, and crash recovery semantics across all Work Package 7 execution paths.

---

## 2. Limited Section-by-Section Precedence Table

This addendum supplements and normatively supersedes specific sections of prior WP7 contract documents as detailed below. All clauses of prior contracts not listed in this table remain in full force.

| Prior Contract Section | Prior Subject & Scope | Superseding Addendum Section | Exact Nature of Normative Modification |
| :--- | :--- | :--- | :--- |
| **Contract v1.0.1 §2.4 (BC-04)** | Crash Recovery (`RUNNING` $\to$ `CRASH_ABORTED`) | **§ 6, § 7, § 9, § 10 (NORM-05, NORM-07)** | Prohibits unverified automatic recovery. Requires durable physical cleanup proof and separate OS trust boundary. Enforces `BLOCKED_UNVERIFIED_CLEANUP` and `BLOCKED_UNADMITTED_CRASH`. |
| **Contract v1.0.1 §3.1** | Grandchild Termination via `cgroup.kill` | **§ 4 (FC-02, NORM-02)** | In initial version (v1), `cgroup.kill` and `killpg` are strictly prohibited during normal execution and single-case cleanup; termination is restricted to verified `pidfd` targeted signaling. |
| **Contract v1.0.1 §3** | Sequential Spawn (`Popen` $\to$ `cgroup.procs`) | **§ 3 (FC-01), § 7 (TB-02), § 8** | Establishes the `MAY_HAVE_SPAWNED` ledger state prior to `Popen`. Identifies pre-admission lineage gap $[T_{\text{spawn}}, T_{\text{admitted}}]$. |
| **Contract v1.0.1 §7.1** | Relational Ledger Schema (`case_records`) | **§ 9 (NORM-09, NORM-10)** | Expands persistence architecture with authoritative tables `cleanup_proofs` and `consumed_cleanups` under strict foreign keys and replay protection. |
| **Addendum v1.0.2 §4.1** | Indiscriminate scope of `cgroup.kill` | **§ 4 (FC-02), § 6 (TB-01)** | Reinforces the hazards of `cgroup.kill` in shared slices and binds slice cleanup to verifiable OS security boundaries. |

---

## 3. FC-01: Spawn Crash Gap and MAY_HAVE_SPAWNED Persistence

### 3.1 The Spawn Crash Window
In a standard sequential execution sequence:
1. Supervisor prepares case execution.
2. Supervisor invokes `subprocess.Popen(..., shell=False)`.
3. Kernel creates child process (PID assigned).
4. Supervisor attempts to record child PID into local state and SQLite ledger.

If the supervisor experiences a fatal crash, hardware fault, kernel panic, or power interruption between Step 2 and Step 4, the operating system has created a child process, but the supervisor's persistent store contains zero record of the spawned PID. This constitutes the **Spawn Crash Gap (FC-01)**.

### 3.2 Normative Requirement: Durable Pre-Spawn Intent (NORM-01)
1. **Pre-Spawn Commitment:** Before `subprocess.Popen` is invoked, the supervisor must commit an intent record to the durable SQLite ledger within a serialized transaction:
   - Case status transitions from `PENDING` to `RUNNING`.
   - Execution token and authorization are consumed via `claim_and_consume_case`.
   - A durable flag `spawn_intent_committed = TRUE` and timestamp $T_{\text{spawn\_intent}}$ are persisted.
2. **The `MAY_HAVE_SPAWNED` Semantic:** Any orphaned case discovered in `RUNNING` status where $T_{\text{admitted}}$ is null must be evaluated under the premise that a child process **MAY HAVE SPAWNED**. 
3. **No Optimistic Assumption:** Recovery engines must never assume that an unadmitted running case did not spawn. Recovery cannot treat the absence of a recorded PID as evidence that no process was created on the host.

---

## 4. FC-02: Targeted Termination Safety and Prohibition of Indiscriminate Signals

### 4.1 Prohibition of `cgroup.kill` and `killpg` in Version 1
1. **Indiscriminate Blast Radius:** In Linux cgroup v2, writing `1` to `cgroup.kill` signals every process in the cgroup hierarchy. In rootless or system-managed user slices (such as `app.slice` or `user@1000.service`), a misconfigured path or sub-slice delegation failure risks sending `SIGKILL` to unrelated host processes or the supervisor itself.
2. **`os.killpg` Vulnerability:** Process group signaling (`killpg` or `kill(-pgid, sig)`) is inherently vulnerable to process group leader recycling and does not guarantee containment across processes that invoke `setpgrp()` or `setsid()`.
3. **Binding Invariant (NORM-02):**
   - The use of `cgroup.kill` is **STRICTLY PROHIBITED** during routine single-case lifecycle supervision and single-case teardown in Version 1.
   - The use of `os.killpg` or negative-PID signaling is **STRICTLY PROHIBITED** across all execution and cleanup routines.

### 4.2 Targeted Termination via Verified Pidfd
1. **Mandatory Pidfd Usage:** Process termination must be executed exclusively via target-specific Linux `pidfd` mechanisms (`os.pidfd_open` and `signal.pidfd_send_signal`).
2. **Identity Verification:** Before signaling a process, the supervisor must verify the target process identity:
   - Compare `/proc/<pid>/stat` field 22 (`starttime`) against the starttime snapshot obtained at spawn.
   - If starttime diverges or `/proc/<pid>` does not match the expected credentials, signaling is aborted fail-closed with `PidfdIdentityMismatchError`.
3. **No Unauthenticated Signaling:** Under no circumstances shall signals be transmitted to arbitrary PIDs discovered in process listings without verified starttime cryptographic or kernel identity confirmation.

---

## 5. FC-03: Physical Cleanup Proof Requirements

### 5.1 Definition of Physical Cleanup Proof
A **Physical Cleanup Proof** is an immutable, verifiable cryptographic record certifying that:
1. The targeted primary worker process has physically terminated and its process table entry has been reaped.
2. All child, descendant, and ancillary processes within the dedicated cgroup slice have terminated.
3. The dedicated cgroup slice has reached `populated == 0` and `cgroup.procs` is empty.
4. The dedicated cgroup slice directory has been completely deleted via `rmdir`.

### 5.2 Mandatory Telemetry and Cryptographic Evidence

#### 5.2.1 Historical Legacy Implementation (Milestone C1)
In the initial baseline implementation (`experiments/m3/benchmark_ledger.py` lines 620–630), physical cleanup proofs were signed using symmetric HMAC-SHA256 calculated over a pipe-delimited string representation of 11 fields using a shared secret. This legacy mechanism is preserved strictly as historical C1 code and does not satisfy the asymmetric trust separation requirements established under DEC-0023.

#### 5.2.2 Proposed Authoritative Asymmetric Architecture (DEC-0023 / Milestone C5)
Under decision DEC-0023, the authoritative TrustedCleanupProof architecture replaces symmetric HMAC-SHA256 with **Ed25519 (RFC 8032)** asymmetric public-key cryptography combined with **RFC 8785 (JSON Canonicalization Scheme / JCS)** canonical serialization.

Every valid cleanup proof must encapsulate an authoritative, versioned `ProofPayload` containing:
- `schema_version`: String literal identifying the canonical proof schema version (`qit-cleanup-proof-v1.0.0`).
- `proof_id`: A UUIDv4 string uniquely identifying the proof record.
- `proof_nonce`: A cryptographically secure 256-bit (64-character hexadecimal) single-use random token.
- `manifest_id`: The canonical benchmark manifest identifier.
- `case_id`: The unique case identifier.
- `execution_id`: The authoritative benchmark execution identifier.
- `authorization_id`: The external human cryptographic authorization identifier.
- `worker_identity`: Object containing `primary_pid`, `primary_starttime`, `reaped` (must be `True`), and `exit_code`.
- `cgroup_identity`: Object containing `cgroup_object_id` (64-bit inode `stx_ino`), `boot_id`, `mount_id`, `cgroup_path`, and `cgroup_nonce`.
- `cleanup_observations`: Object certifying physical destruction:
  - `cgroup_events_populated == 0`
  - `cgroup_procs_count == 0`
  - `directory_removed == True`
  - `post_removal_enoent == True`
- `authority`: Object containing `authority_identity`, `authority_type` (restricted to `CANONICAL_AUTHORITY_TYPES`), and `public_key_id`.
- `verified_at_utc`: Canonical UTC ISO 8601 timestamp certifying the physical cleanup verification event.
- `created_at_utc`: Canonical UTC ISO 8601 timestamp certifying proof payload generation.
- `admitted_at_utc`: Canonical UTC ISO 8601 timestamp certifying worker admission into `cgroup.procs`.
- `trust_classification`: Pinned to `SYNTHETIC_TEST_ONLY_MOCK_PROOF` in C5.1 foundation; embedded inside the signed payload to prevent synthetic proofs from asserting production authority.
- `proof_signature`: 128-hex-character (64-byte) Ed25519 cryptographic signature calculated over the RFC 8785 canonical bytes of the above payload using the authority's private key.

#### 5.2.3 Chronological Timestamp Consistency and Epistemic Bounds
1. **Chronological Invariant:** Every valid proof payload must satisfy strict chronological ordering:
   $$\texttt{admitted\_at\_utc} \le \texttt{verified\_at\_utc} \le \texttt{created\_at\_utc}$$
   Any payload violating this sequence represents an impossible event progression and shall be rejected fail-closed with `ProofValidationError`.
2. **Epistemic Boundary on Admission Telemetry:** The presence of `admitted_at_utc` in a cleanup proof payload represents an attestation by the signing authority; it does **NOT** constitute independent kernel-level proof that the worker was safely admitted before any fork or crash. Independent admission verification requires kernel lifecycle guard telemetry (C2/C3). Proofs lacking `admitted_at_utc` trigger the fail-closed interlock `BLOCKED_UNADMITTED_CRASH` (NORM-04, NORM-05).

### 5.3 Prohibition of Synthetic Self-Declaration
A worker process, unverified in-process thread, or caller-provided boolean flag (`verified_cleanup = True`) does **NOT** constitute a physical cleanup proof. The ledger engine shall reject raw boolean parameters for crash recovery.

---

## 6. TB-01: Real Operating System Trust Boundary Requirements

### 6.1 Vulnerability of In-Process and Same-UID Boundaries
1. **Software-Only Boundaries are Illusory:** A Python class structure (e.g., `TrustedCleanupExecutor`), a private constructor (`_init`), function name mangling, or in-memory shared secrets do NOT establish an operating system security boundary.
2. **The Same-UID Attack Surface:** In environments where supervisor, workers, and recovery tools execute under the identical Unix UID (`vest`, UID 1000):
   - The worker subprocess shares the same filesystem access rights as the supervisor.
   - The worker can directly open the SQLite database file (`budget.sqlite3` / `benchmark_ledger.sqlite3`) and execute arbitrary SQL mutations.
   - The worker can forge rows in `cleanup_proofs` or manipulate `case_records`.
3. **Binding Invariant (NORM-06):** In-band cleanup verification under a shared, unisolated UID is formally unprovable against an adversarial or compromised solver subprocess.

### 6.2 Operating System Trust Boundary Prerequisites
Durable physical cleanup proof emission and automated crash recovery are authorized to operate **ONLY IF** one of the following verified operating system trust boundaries is active:
1. **Separate Service UID (Multi-User Boundary):** The supervisor and persistence engine run under a dedicated system user (e.g., `qit_supervisor`, UID 900), while worker subprocesses execute under an unprivileged sandboxed user (e.g., `qit_worker`, UID 901) with database file permissions locked to `0600` owned by `qit_supervisor`.
2. **Mount Namespace Isolation (Filesystem Boundary):** Worker subprocesses execute in a private mount namespace (via `unshare` or bubblewrap) where the ledger database file and parent directory are unmapped or mounted strictly read-only / tmpfs.
3. **Isolated IPC Socket Daemon:** The database engine is accessible solely via an authenticated Unix domain socket managed by an independent supervisor daemon running in a separated cgroup and process namespace.

### 6.3 Mandatory Fail-Closed Interlock: `BLOCKED_UNVERIFIED_CLEANUP` (NORM-07)
In the absence of a verified operating system trust boundary satisfying §6.2:
- Automated crash recovery is **STRICTLY DISABLED**.
- Any call to crash recovery routines shall fail closed and emit:
  $$\mathbf{BLOCKED\_UNVERIFIED\_CLEANUP}$$
- The case shall remain permanently in `RUNNING` status.
- Automated transition to `CRASH_ABORTED` is strictly forbidden.
- Resolution requires manual host inspection and human operator intervention.

---

## 7. TB-02: Pre-Admission Process Lineage and Unadmitted Crash Invariant

### 7.1 The Pre-Admission Lineage Gap
The supervisor uses a sequential launch sequence:
$$\text{subprocess.Popen} \longrightarrow \text{Commit worker PID to } \texttt{cgroup.procs} \longrightarrow \text{Release barrier}$$
Between the execution of `Popen` ($T_{\text{spawn}}$) and attachment to `cgroup.procs` ($T_{\text{admitted}}$), the worker process executes outside the cgroup slice.

### 7.2 Non-Proof of Empty Cgroups for Pre-Admission Lineage (NORM-04)
1. **Uncontained Fork Window:** If the worker executes `fork()` or `clone()` before admission into `cgroup.procs`, any created descendant processes reside in the supervisor's default cgroup or the host root cgroup, NOT in `/case_<id>`.
2. **The Empty Cgroup Fallacy:** If the supervisor or worker crashes before $T_{\text{admitted}}$, the case cgroup slice will report:
   $$\texttt{cgroup.events: populated == 0} \quad \text{and} \quad \texttt{cgroup.procs is empty}$$
   This state **DOES NOT PROVE** that pre-admission descendant processes are terminated. It merely proves they were never admitted into that slice.
3. **PID Absence is Not Lineage Proof:** The exit or absence of the primary PID does not establish that background child processes spawned before admission have exited.

### 7.3 Mandatory Fail-Closed Interlock: `BLOCKED_UNADMITTED_CRASH` (NORM-05)
If a crash, failure, or unhandled exception occurs prior to verified cgroup admission ($T_{\text{crash}} < T_{\text{admitted}}$, or where $T_{\text{admitted}}$ is null):
- The condition must be classified as:
  $$\mathbf{BLOCKED\_UNADMITTED\_CRASH}$$
- Automated recovery to `CRASH_ABORTED` is **STRICTLY PROHIBITED**.
- The case record shall remain in `RUNNING` status.
- The case cannot be rolled back to `PENDING` or retried (`max_retries = 0`).
- Automated recovery scripts are forbidden from sealing the case without out-of-band human audit verifying complete system-wide process tree termination.

---

## 8. Cgroup Object Identity and Path Reuse Protection

### 8.1 Vulnerabilities of Path-Based Resolution
Filesystem paths in `/sys/fs/cgroup/` are mutable. If a cgroup slice directory is deleted and a new directory with the identical path is created, relying on path strings alone exposes the system to:
- ABA path recycling races.
- Inadvertent inspection of an unrelated slice belonging to a subsequent run.
- Telemetry corruption across rapid case cycles.

### 8.2 Reliable Cgroup Object Identity Acquisition (NORM-03)
1. **File-Descriptor-Bound Identity:** The supervisor must open the cgroup slice directory immediately upon creation using `os.open(slice_path, os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)`.
2. **Immutable Identity Tuple:** The supervisor must read and record the cgroup slice identity tuple:
   $$\text{SliceIdentity} = (\text{boot\_id}, \text{mount\_id}, \text{cgroup\_ino}, \text{nonce})$$
   where:
   - `boot_id`: Read from `/proc/sys/kernel/random/boot_id`.
   - `mount_id`: Verified from `/proc/self/mountinfo`.
   - `cgroup_ino`: 64-bit inode number obtained via `statx()` (`STATX_INO`).
   - `nonce`: Cryptographically secure 128-bit random token generated per case.
3. **Commit Before Worker Spawn:** This identity tuple must be durably registered in the ledger before the worker process is spawned.
4. **Post-Crash Pidfd Invalidation:** Linux `pidfd` structures are ephemeral kernel-space descriptors destroyed on process death. Any recovery process must treat pre-crash `pidfd` references as void and must not attempt re-verification via stale descriptor numbers.

---

## 9. SQLite Relational Schema: `cleanup_proofs` and `consumed_cleanups`

To enforce the durability and single-use invariants of physical cleanup proofs, the SQLite ledger relational schema defined in Contract v1.0.1 §7.1 is normatively extended with two authoritative tables (NORM-09, NORM-10).

### 9.1 Authoritative Relational DDL

#### 9.1.1 Legacy Milestone C1 Relational Schema (13 Columns)
In Milestone C1 (`experiments/m3/benchmark_ledger.py`), the `cleanup_proofs` table was defined with 13 columns:
```sql
-- Legacy C1 Table: cleanup_proofs (13 columns)
CREATE TABLE IF NOT EXISTS cleanup_proofs (
    proof_id TEXT PRIMARY KEY NOT NULL,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    cgroup_object_id INTEGER NOT NULL,
    boot_id TEXT NOT NULL,
    mount_id INTEGER NOT NULL,
    cgroup_path TEXT NOT NULL,
    primary_pid INTEGER NOT NULL,
    primary_starttime INTEGER NOT NULL,
    authority_type TEXT NOT NULL CHECK(authority_type IN ('ISOLATED_SERVICE_UID', 'NAMESPACED_DAEMON', 'HUMAN_AUDITED_MANUAL')),
    verified_at_utc TEXT NOT NULL,
    proof_signature TEXT NOT NULL UNIQUE,
    created_at_utc TEXT NOT NULL,
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
);
```

**Schema Incompatibility Notice:** Existing 13-column databases are **not compatible** with complete C5.1 Ed25519 proof persistence. The legacy schema omits `proof_nonce`, `execution_id`, `authorization_id`, `cgroup_nonce`, `cleanup_observations`, `worker_identity` reaped/exit fields, `authority_identity`, `public_key_id`, and `trust_classification`. Persisting C5.1 proofs into this legacy table drops these fields, preventing cryptographic re-verification from database rows. Direct insertion of C5.1 proofs into this unmigrated table is strictly rejected fail-closed (`IncompatibleSchemaError`).

#### 9.1.2 Proposed Milestone C5.2 Migrated Relational DDL (14 Columns)
Per decision DEC-0023, the relational schema is normatively updated to include `proof_payload TEXT NOT NULL` to preserve complete, verifiable canonical JSON payloads:
```sql
-- Proposed C5.2 Table: cleanup_proofs (14 columns)
-- Stores immutable cryptographic proofs of verified physical process and cgroup destruction.
CREATE TABLE IF NOT EXISTS cleanup_proofs (
    proof_id TEXT PRIMARY KEY NOT NULL,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    cgroup_object_id INTEGER NOT NULL,
    boot_id TEXT NOT NULL,
    mount_id INTEGER NOT NULL,
    cgroup_path TEXT NOT NULL,
    primary_pid INTEGER NOT NULL,
    primary_starttime INTEGER NOT NULL,
    authority_type TEXT NOT NULL CHECK(authority_type IN ('ISOLATED_SERVICE_UID', 'NAMESPACED_DAEMON', 'HUMAN_AUDITED_MANUAL')),
    verified_at_utc TEXT NOT NULL,
    proof_signature TEXT NOT NULL UNIQUE,
    created_at_utc TEXT NOT NULL,
    proof_payload TEXT NOT NULL,
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_cleanup_proofs_case 
ON cleanup_proofs (manifest_id, case_id);

-- Table: consumed_cleanups
-- Guarantees atomic, single-use consumption of cleanup proofs preventing replay attacks.
CREATE TABLE IF NOT EXISTS consumed_cleanups (
    proof_id TEXT PRIMARY KEY NOT NULL,
    manifest_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    consumed_at_utc TEXT NOT NULL,
    recovery_execution_id TEXT NOT NULL UNIQUE,
    FOREIGN KEY (proof_id) REFERENCES cleanup_proofs (proof_id) ON DELETE RESTRICT,
    FOREIGN KEY (manifest_id, case_id) REFERENCES case_records (manifest_id, case_id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_consumed_cleanups_case
ON consumed_cleanups (manifest_id, case_id);
```

#### 9.1.3 Migration Prerequisites for Persistent Databases
Existing production and campaign databases (`benchmark_ledger.sqlite3`, `budget.sqlite3`) must **NOT** be modified without an explicit, versioned, independently audited migration plan. Any migration to C5.2 must preserve existing records, verify schema integrity via `verify_sqlite_schema_compatibility`, and enforce foreign key constraints.

### 9.2 Relational and Lifecycle Rules
1. **Single-Use Invariant:** A `proof_id` can be inserted into `consumed_cleanups` exactly once. Attempting to consume a proof more than once raises `ConflictingLedgerError`.
2. **Atomic Recovery Transaction:** The transition of an orphaned case from `RUNNING` to `CRASH_ABORTED` must occur within a single `BEGIN IMMEDIATE` transaction that:
   - Verifies the proof exists in `cleanup_proofs` and its signature is cryptographically valid.
   - Inserts the consumption record into `consumed_cleanups`.
   - Verifies that case status is strictly `RUNNING` and updates it to `CRASH_ABORTED`.
   - Updates `benchmark_runs.status` to `ABORTED`.
3. **Immutability:** Records in `cleanup_proofs` and `consumed_cleanups` are permanently immutable once committed.

### 9.3 Relational Row Consistency Contract (F-06)
When reconstructing proof objects from the relational database:
1. Every duplicated relational column (`proof_id`, `manifest_id`, `case_id`, `cgroup_object_id`, `boot_id`, `mount_id`, `cgroup_path`, `primary_pid`, `primary_starttime`, `authority_type`, `verified_at_utc`, `created_at_utc`, `proof_signature`) must be strictly compared against the corresponding field inside the embedded signed `proof_payload`.
2. Any discrepancy indicates database record tampering or partial overwrite and shall raise `ProofBindingMismatchError` fail-closed. Reconstructing proofs from rows lacking `proof_payload` is strictly prohibited.

---

## 10. Normative Acceptance Conditions (NORM-01 through NORM-12)

Every implementation of TASK-07C.2 must strictly satisfy twelve binding normative acceptance conditions:

- **NORM-01 (Pre-Spawn Intent Persistence):** The supervisor must commit `spawn_intent_committed = TRUE` to the durable ledger before invoking `subprocess.Popen`. Any unadmitted orphaned case must be treated as `MAY_HAVE_SPAWNED`.
- **NORM-02 (Prohibition of Indiscriminate Signals):** All signals must be delivered strictly via verified `pidfd` structures matching the spawn starttime. `cgroup.kill` and `os.killpg` are strictly prohibited in Version 1.
- **NORM-03 (Reliable Cgroup Identity Acquisition):** Cgroup identity must be bound to an open directory file descriptor and snapshot `(boot_id, mount_id, cgroup_ino, nonce)` before worker spawn.
- **NORM-04 (Lineage Indeterminacy Acknowledgment):** The system must formally acknowledge that an empty cgroup does not prove the absence of pre-admission descendants.
- **NORM-05 (Pre-Admission Crash Interlock):** Any crash occurring before $T_{\text{admitted}}$ must trigger `BLOCKED_UNADMITTED_CRASH`. Automated recovery to `CRASH_ABORTED` is prohibited; case remains `RUNNING`.
- **NORM-06 (OS Trust Boundary Prerequisite):** Durable cleanup proof generation requires verified operating system privilege separation (separate UID, mount namespace, or daemon). In-process Python mechanisms are rejected.
- **NORM-07 (Fail-Closed Unverified Cleanup Interlock):** In the absence of a verified OS trust boundary, crash recovery triggers `BLOCKED_UNVERIFIED_CLEANUP`. Automated recovery is disabled; case remains `RUNNING`.
- **NORM-08 (Monotonic State Integrity & Zero Retries):** `max_retries = 0` is strictly immutable. No recovered or orphaned case shall ever transition back to `PENDING` or be re-executed.
- **NORM-09 (Authoritative Proof Persistence):** Cleanup proofs must be recorded in the relational `cleanup_proofs` table matching schema §9.1.
- **NORM-10 (Atomic Proof Consumption):** Each cleanup proof is consumed once via `consumed_cleanups` under serialized `BEGIN IMMEDIATE` transactions. Proof reuse or replay raises `ConflictingLedgerError`.
- **NORM-11 (TASK-07C.1 Atomic Token Co-preservation):** Authorization consumption via `consumed_authorizations` must remain strictly enforced and unbypassable by any crash recovery action.
- **NORM-12 (Production In-Band Automated Recovery Prohibition):** In the current unprivileged single-user host deployment, in-band automated crash recovery is completely deactivated.

---

## 11. Mock-Only Acceptance Matrix

Because live operating system trust boundaries are not yet implemented on the test host, verification of TASK-07C.2 requirements must be conducted strictly through isolated mock test scenarios:

| Test ID | Target Condition | Injected Pre-Condition | Expected Behavior & Assertion | Terminal Status Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **TB01-M1** | NORM-06, NORM-07 | Orphaned case in `RUNNING`; caller invokes recovery without verified OS boundary. | Raises `BlockedUnverifiedCleanupError`; database rollback; zero rowcount update. | Case remains `RUNNING`. |
| **TB01-M2** | NORM-09, NORM-10 | Valid synthetic `MockTrustedCleanupProof` injected under authorized mock harness. | Atomically records proof in `cleanup_proofs` and `consumed_cleanups`; commits `CRASH_ABORTED`. | Case sealed as `CRASH_ABORTED`. |
| **TB01-M3** | NORM-10 | Attempt to reuse previously consumed `proof_id` for another case. | Raises `ConflictingLedgerError` on unique constraint violation; rollback. | Target case unaffected. |
| **TB02-M1** | NORM-01, NORM-05 | Case crashed between $T_{\text{spawn}}$ and $T_{\text{admitted}}$ (`admitted_at_utc IS NULL`); cgroup reports empty. | Recovery detects unadmitted state; raises `BlockedUnadmittedCrashError`. | Case remains `RUNNING`. |
| **TB02-M2** | NORM-03 | Cgroup path exists, but `stx_ino` or `boot_id` does not match recorded pre-spawn tuple. | Detects ABA reuse race; raises `CgroupIdentityMismatchError`; aborts recovery. | Case remains `RUNNING`. |
| **FC01-M1** | NORM-01 | Supervisor crash simulated immediately after `claim_and_consume_case` before `Popen`. | Case found in `RUNNING` with `spawn_intent_committed = TRUE`; treated as `MAY_HAVE_SPAWNED`. | Requires proof before resolution. |
| **FC02-M1** | NORM-02 | Attempt to terminate worker where `/proc/<pid>/stat` starttime does not match spawn record. | Raises `PidfdIdentityMismatchError`; zero signal delivered via pidfd. | Signaling rejected fail-closed. |
| **FC02-M2** | NORM-02 | Invocations of `cgroup.kill` or `os.killpg` inside test runner. | Test linter / static analysis confirms zero occurrences in execution path. | PASS / Clean verification. |

---

## 12. Residual Risks, Prohibitions, and Implementation Prerequisites

### 12.1 Residual Architectural Risks
1. **Uncontained Pre-Admission Fork Vulnerability:** Without Linux kernel `CLONE_INTO_CGROUP` support (requiring `clone3` system call), the worker process briefly runs outside the dedicated cgroup slice. If malicious or erratic code forks during this window, host processes cannot be discovered via cgroup telemetry.
2. **Same-UID Database Tampering:** Until separate system users or filesystem mount namespaces are established, child worker processes retain the physical operating system ability to write directly to `budget.sqlite3`.

### 12.2 Strict Invariants and Prohibitions
- **Prohibition of Automated Recovery in Current Host Environment:** In the current single-UID environment (`vest`), automated crash recovery is **STRICTLY PROHIBITED**.
- **Prohibition of Reset to PENDING:** Resetting an orphaned case to `PENDING` is forbidden under all circumstances (`max_retries = 0`).
- **Preservation of Canonical Limits:**
  - Startup timeout: $5.0\text{ s}$
  - Policy search limit: $30.0\text{ s}$
  - Watchdog limit: $32.0\text{ s}$
  - Memory ceiling: $1073741824\text{ bytes}$ ($1\text{ GiB}$)
  - Swap ceiling: $0\text{ bytes}$
- **Telemetry Boundaries:**
  - GAP-01 and Scenario B1 remain strictly **OPEN**.
  - Live Level 3 (L3) execution remains strictly **`BLOCKED_BY_AUTHORITY_DESIGN`**.
  - The 896-case canonical inventory and ordering remain inviolate.

### 12.3 Prerequisites for Implementation Authorization
Future implementation of TASK-07C.2 requires:
1. Formal human operator approval of this normative addendum.
2. An architectural design decision establishing either a separate system user (`qit_worker`), a bubblewrap / unshare mount namespace sandbox, or an isolated database daemon.
3. Explicit Stage 2 human implementation authorization.
