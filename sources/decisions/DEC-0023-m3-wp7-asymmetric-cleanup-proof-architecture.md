# DEC-0023 — M3 WP7 Asymmetric Trusted Cleanup Proof Architecture

- **Status:** `PROPOSED / PENDING INDEPENDENT AUDIT` (original 2026-10-20 status, preserved). Separated status dimensions as of 2026-10-23 are recorded in §7; none of them supersedes this line's pending independent audit.
- **Decision Date:** 2026-10-20
- **Scope:** Architectural specification of asymmetric Ed25519 cleanup proofs, RFC 8785 canonical serialization, key separation, and C5.2 relational schema requirements for Milestone M3 Work Package 7 (TASK-07C.2).
- **Human Approval Source:** Human operator explicitly approved Ed25519 as the intended cleanup proof architecture in task conversation; recorded as operator-approved and pending independent audit per [`sources/AGENTS.md`](../AGENTS.md).
- **Governing Baseline Documents:**
  - [`docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md`](../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md) (`v1.0.1`, SHA-256 `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`)
  - [`docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`](../../docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) (`v1.0.0-canonical`)
  - [`sources/decisions/DEC-0022-m3-wp7-budget-guard-architecture.md`](DEC-0022-m3-wp7-budget-guard-architecture.md)
  - Committed C1–C3 baseline (`eb37b30`, `44d658c`, `96466f2`)
- **Next Gate:** `DEC-0023_INDEPENDENT_SECURITY_AUDIT`

---

## 1. Authority, Scope, and Evidence Boundaries

### 1.1 Decision Authority
1. **Operator Intent:** The human operator explicitly confirmed and approved Ed25519 as the intended cryptographic architecture for Work Package 7 physical cleanup verification.
2. **Missing C4 Acceptance Evidence:** Prior task logs referenced a "C4 Architecture Specification (Accepted by Independent Codex Audit)". Inspection of committed repository history reveals that no formal C4 specification document, review report, or Git commit was materialized in repository storage. Under [`sources/AGENTS.md`](../AGENTS.md) §Authority ("GitHub's approved canonical state is authoritative; conversation history is not canonical project memory"), conversation-only acceptance cannot establish persistent architectural authority. DEC-0023 formally materializes, defines, and establishes this architecture in durable repository storage.
3. **Non-Authorization of Live Operations:** This decision defines architectural contracts and normative specifications only. It does **NOT** authorize production database schema migrations, cgroup manipulation, background daemon deployment, worker process spawning, benchmark execution, Git commit, or remote push. Production automated crash recovery remains strictly deactivated under NORM-12.

---

## 2. Rationale: Supersession of Symmetric HMAC-SHA256 with Asymmetric Ed25519

### 2.1 The Trust-Boundary Vulnerability of Symmetric HMAC-SHA256
In the baseline specification ([`docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`](../../docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) §5.2), proof signatures were specified as HMAC-SHA256 over a pipe-delimited string using an isolated out-of-band secret. This symmetric design exhibits fundamental trust-boundary defects:
1. **Verifier Proof-Forgery Capability:** Symmetric authentication uses the identical secret key for both signature generation and signature verification. Any supervisor component, crash recovery engine, or database reader verifying an HMAC proof must possess the shared secret. Consequently, any verifying entity possesses the mathematical capability to forge arbitrary cleanup proofs.
2. **In-Band Secret Compromise:** Under the single-user test host deployment (UID 1000, `vest`), the supervisor process, worker subprocesses, and SQLite persistence files reside in the same memory and filesystem permission domain. A shared symmetric secret stored or loaded by the supervisor is exposed to compromise by errant or adversarial worker code.
3. **Violation of Separation of Concerns:** A verifier should verify proof authenticity without having the authority to mint proofs. Symmetric HMAC cannot achieve this separation.

### 2.2 Asymmetric Ed25519 Architecture
**Decision:** Supersede symmetric HMAC-SHA256 with **Ed25519 (RFC 8032)** asymmetric public-key digital signatures for all future authoritative TrustedCleanupProof verification.

**Reasons:**
1. **Strict Cryptographic Privilege Separation:** Signing authority is restricted exclusively to an entity possessing the 32-byte Ed25519 private key (an out-of-band daemon, isolated service user, or human auditor). Verification requires exclusively the 32-byte Ed25519 public key. Verifiers, supervisors, and persistence layers can verify proofs fail-closed without possessing the capability to forge proofs.
2. **Deterministic High-Performance Verification:** Ed25519 generates deterministic 64-byte (128 hex character) signatures with no entropy dependency at sign time, zero risk of nonce-reuse private key leakage, and sub-millisecond verification times.
3. **Clean Security Boundaries:** The public key can be safely embedded in verifier registries, ledger inspection tools, and immutable audit logs without security risk.

**Alternatives Rejected:**
- *Retaining HMAC-SHA256:* Rejected because verifiers cannot be isolated from proof minting.
- *RSA (PKCS#1 v1.5 or PSS):* Rejected due to large key/signature sizes (2048–4096 bits), complex padding-oracle attack surfaces, and slower verification.
- *ECDSA (secp256r1):* Rejected due to vulnerability to biased random nonce generation and malleability complexities.

---

## 3. Core Architectural Specifications

### 3.1 RFC 8785 (JCS) Canonical JSON Serialization
To guarantee deterministic signature calculation across independent programming languages, runtimes, and platforms, all signed proof payloads must be serialized strictly according to **RFC 8785 (JSON Canonicalization Scheme / JCS)**.

**Explicitly Supported Data Profile:**
1. **Object Key Sorting:** Dictionary keys must be sorted lexicographically by their UTF-16 code units (`kv[0].encode("utf-16be")`), ensuring supplementary Unicode characters (surrogate pairs U+10000..U+10FFFF) sort before high-BMP characters (U+FFFF) per RFC 8785 §3.2.3.
2. **Whitespace:** Zero extraneous whitespace (no spaces after colons `:` or commas `,`).
3. **String Escaping:** Characters outside ASCII control ranges (U+0000..U+001F) serialized as raw UTF-8 without escaping `/`. Control characters escaped as lowercase `\uhhhh` or standard two-character escapes (`\b`, `\t`, `\n`, `\f`, `\r`).
4. **Strict Floating-Point Prohibition:** Floating-point numbers (`float`) are **strictly prohibited** in canonical proof payloads to eliminate cross-platform IEEE 754 precision and formatting divergences. Numerical fields must be integers.
5. **Unicode Normalization & Surrogate Rejection:** Lone surrogates (e.g. `\ud800`) or malformed Unicode strings must terminate serialization fail-closed with `CanonicalSerializationError`.

### 3.2 Key Management and Public-Only Verification Registries
1. **Model Separation:**
   - `SyntheticKeyPair`: Contains private key, public key, and signing method `sign(data) -> str`.
   - `SyntheticPublicKey`: Contains strictly public key material (`key_id`, `public_key`, `public_key_hex`, `status`, `validity_window`, `allowed_authority_types`).
2. **Verification Key Store:** The verification registry (`SyntheticKeyStore`) stores strictly `SyntheticPublicKey` records. Verification engines operate with zero access to private signing keys.
3. **Key-Hex Identity Invariant:** `public_key_hex` must match the exact 32-byte raw Ed25519 public key bytes (`public_key.public_bytes(Raw, Raw).hex()`). Any discrepancy fails closed with `ProofKeyError`.
4. **Authority Binding:** Keys must declare `allowed_authority_types` (`ISOLATED_SERVICE_UID`, `NAMESPACED_DAEMON`, `HUMAN_AUDITED_MANUAL`). A key cannot sign for an authority type outside its declared permissions.

### 3.3 Signing Authority, Key Lifecycle, and Dual-Clock Temporal Policy
1. **Key Status:** Keys transition through `ACTIVE` $\to$ `REVOKED` or `EXPIRED`. Revocation is immediate and irrevocable.
2. **Dual-Clock Validity Window Enforcement:**
   - Keys declare optional UTC timestamps `not_before_utc` (activation) and `not_after_utc` (expiration).
   - Inverted intervals (`not_before_utc > not_after_utc`) fail closed upon registration.
   - **Verification Clock Policy:** The production verification engine must use a **trusted internal UTC clock** (`datetime.now(timezone.utc)`). Caller-controlled verification timestamps are strictly prohibited in public verification interfaces.
   - **Dual Evaluation:** Key validity is evaluated against:
     - The attestation timestamp (`verified_at_utc`): Proves the key was valid at the physical event time.
     - The verification timestamp (`current_time_utc`): Proves the key is not expired at verification time, preventing replay of proofs signed by stale/expired authority keys.
   - Attestation timestamps in the future relative to the verifier's clock are rejected fail-closed.

### 3.4 Chronological Timestamp Ordering and Admission Evidence
Every valid proof payload encapsulates three mandatory timestamps with strict chronological consistency:
$$\texttt{admitted\_at\_utc} \le \texttt{verified\_at\_utc} \le \texttt{created\_at\_utc}$$

1. **`admitted_at_utc`:** Timestamp when the worker PID was admitted into the cgroup slice.
2. **`verified_at_utc`:** Timestamp when physical cgroup and worker termination was verified.
3. **`created_at_utc`:** Timestamp when the cryptographic proof payload was minted.
4. **Epistemic Invariant:** The presence of `admitted_at_utc` in a proof payload is a **signed attestation** by the authority; it does NOT constitute independent kernel proof of admission. Live kernel verification requires lifecycle guard evidence (C2/C3). Missing `admitted_at_utc` triggers fail-closed interlock `BLOCKED_UNADMITTED_CRASH` (NORM-04, NORM-05).

### 3.5 Replay Resistance: In-Memory Mock vs Durable Relational Engine
1. **`InMemoryNonceTracker`:** Designated strictly as `TEST_HARNESS_ONLY`. Employs `threading.Lock()` for atomic check-and-consume operations in unit tests. Nonces are ephemeral and cleared on process restart.
2. **Durable Replay Mandate (NORM-10):** Production crash recovery requires durable persistence of consumed proof records in the SQLite relational table `consumed_cleanups` under serialized `BEGIN IMMEDIATE` transactions. Single-use consumption is enforced by unique constraints on `proof_id` and `(manifest_id, case_id)`.
3. **Fail-Closed API:** The general-purpose verification interface requires a valid `nonce_tracker`. Omitting replay tracking strictly raises `ProofReplayError`.

### 3.6 Signed Trust Classification
To prevent test or synthetic proofs from being presented as production evidence:
1. `trust_classification` is included **inside the signed `ProofPayload`** and is cryptographically sealed by the Ed25519 signature.
2. In C5.1, `trust_classification` is strictly pinned to `SYNTHETIC_TEST_ONLY_MOCK_PROOF`.
3. Any alteration or mismatch raises `ProofTrustClassificationError`.
4. Synthetic proofs cannot authorize production crash recovery under any circumstance.

---

## 4. SQLite Relational Persistence Contract (C5.2 Migration Requirement)

### 4.1 Incompatibility of Legacy C1 Schema
The committed C1 schema (`experiments/m3/benchmark_ledger.py` line 191) defines `cleanup_proofs` with exactly 13 columns.
This schema is **incompatible** with complete C5.1 cryptographic proof persistence because it omits:
- `proof_nonce`
- `execution_id`
- `authorization_id`
- `cgroup_nonce`
- `cleanup_observations` (`cgroup_events_populated`, `cgroup_procs_count`, `directory_removed`, `post_removal_enoent`)
- `worker_identity` (`reaped`, `exit_code`)
- `authority_identity`, `public_key_id`
- `trust_classification`, `admitted_at_utc`

Persisting a proof into the 13-column table discards these fields, making cryptographic re-verification of the Ed25519 signature from persisted state impossible.

### 4.2 Proposed C5.2 Migrated DDL
In Milestone C5.2, `cleanup_proofs` will be formally migrated to 14 columns:

```sql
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
```

### 4.3 Full Row-Level Consistency Contract
When reconstructing `TrustedCleanupProofV1` from a database row (`from_relational_row`):
1. The engine parses the embedded canonical JSON in `proof_payload`.
2. Every duplicated relational column (`proof_id`, `manifest_id`, `case_id`, `cgroup_object_id`, `boot_id`, `mount_id`, `cgroup_path`, `primary_pid`, `primary_starttime`, `authority_type`, `verified_at_utc`, `created_at_utc`, `proof_signature`) is compared against the corresponding signed payload field.
3. Any divergence raises `ProofBindingMismatchError`.
4. Direct insertion into unmigrated tables missing `proof_payload` is rejected fail-closed (`IncompatibleSchemaError`).

---

## 5. Compatibility with Committed C1–C3 Baseline

1. **Legacy C1 Preservation:** The C1 HMAC-SHA256 implementation (`compute_proof_signature` in `benchmark_ledger.py`) remains preserved as historical C1 execution code. Existing databases (`budget.sqlite3`) remain untouched.
2. **Production Fail-Closed Invariant:** The production recovery method `benchmark_ledger.recover_orphaned_case()` unconditionally fails closed with `BlockedUnverifiedCleanupError` under NORM-06, NORM-07, and NORM-12.
3. **C2/C3 Pinned Telemetry:** The tuple `(boot_id, mount_id, cgroup_object_id, cgroup_nonce)` recorded by C2/C3 guards matches the cgroup identity required by C5.1 proofs.

---

## 6. Implementation Prerequisites for C5.2

Before C5.2 ledger migration and C6 broker integration can proceed:
1. Formal independent audit of DEC-0023 and the amended Security Addendum.
2. Materialization of an isolated OS-level authority daemon or separate service UID (`qit_worker`).
3. Explicit human operator implementation authorization for Stage 2.

---

## 7. Status Reconciliation (2026-10-23, C5.2-B Governance Recording)

This section was appended under the C5.2-B governance-recording task. Sections 1–6 above are preserved unchanged. The four acceptance dimensions below are separate; acceptance in one dimension does not imply acceptance in another.

| Dimension | Status | Evidence / Limit |
| :--- | :--- | :--- |
| Architecture (design) acceptance | `OPERATOR_REPORTED / UNVERIFIED` | Operator approval of Ed25519 is recorded in §1.1 from task conversation; commit `9efb110` materialized this file. No independently inspectable design-review report exists in the repository. |
| C5.2-B synthetic implementation acceptance | `TECHNICAL_ACCEPT (SYNTHETIC SCOPE ONLY)` | D2 audit result, recorded in [`DEC-0024`](DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md): ACCEPT bound to the content hashes of the four audited files only; 508 PASS reported by both archived audits (DEC-0024 §3; archives `LOCAL_SOURCE_MATCH_VERIFIED` — byte-level match against mutable local session records, not cryptographic provenance verification). |
| Independent security audit (this decision and the Security Addendum) | `PENDING / OPEN` | The D2 audit achieved session separation only; audit independence is `PARTIAL`. It is not a full independent security audit and does not satisfy §6 item 1. |
| Production authorization | `NOT_AUTHORIZED` | No production recovery, persistent database migration, live L3, or C6 authorization exists. NORM-06, NORM-07 and NORM-12 remain in force. |

### 7.1 D1 — Synthetic-Scope Deviation from §6 (Human-Approved)
1. The human operator retroactively accepted the deviation from the §6 prerequisites **solely** for the synthetic/disposable C5.2-B implementation (test-only migration harness, synthetic keys, `SYNTHETIC_TEST_ONLY_MOCK_PROOF` trust classification).
2. The §6 prerequisites are **not** deleted, waived for any other scope, or represented as retroactively satisfied:
   - §6 item 1 (formal independent audit): **OPEN**.
   - §6 item 2 (isolated OS-level authority / separate service UID): **OPEN**; the OS-separated authority requirement is not removed.
   - §6 item 3 (explicit Stage 2 implementation authorization): satisfied only within the D1 synthetic scope; no Stage 2 authorization exists for production paths.
3. D1 does not grant production recovery authority, persistent database migration authority, live L3 authority, or authority to start C6 development.

### 7.2 Next Gate
`DEC-0023_INDEPENDENT_SECURITY_AUDIT` remains the next gate for this decision. C5.2-B follow-up gates are recorded in DEC-0024 §11.
