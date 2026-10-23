# DEC-0024 — M3 WP7 C5.2-B Synthetic Cleanup Proof Persistence

- **Status:** `APPROVED_SYNTHETIC_SCOPE / GOVERNANCE_RECORDING_COMPLETE / INDEPENDENT_SECURITY_AUDIT_PENDING / PRODUCTION_NOT_AUTHORIZED`
- **Synthetic-scope closure (2026-10-23, §13):** `C5_2B_SYNTHETIC_SCOPE_CLOSED / CLOSURE_COMMITTED` (commit `71eee1da9715a5afea7ca1322b6cdce56313439d`). Closes the synthetic/disposable scope only; the status line above remains in force for every other dimension.
- **Decision Date:** 2026-10-23
- **Scope:** Synthetic/disposable C5.2-B persistence of Ed25519 cleanup proofs (DEC-0023 §4) in `experiments/m3/benchmark_ledger.py`, verified through a test-only migration harness.
- **Status meaning:** The status records only (a) the human-approved synthetic-scope exception (D1) and (b) the technical audit result (D2). It is **not** full security acceptance and **not** production authorization. (Original wording also stated "not C5.2-B final closure"; for the synthetic scope only, this is superseded by §13.)
- **Governing documents:**
  - [`DEC-0023`](DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md) (§4 schema, §6 prerequisites, §7 status reconciliation)
  - [`docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md`](../../docs/m3/QIT_M3_WP7_TASK_07C_2_SECURITY_ADDENDUM.md) (`v1.0.0-canonical`, NORM-01–NORM-12)
  - [`docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md`](../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md) (`v1.0.1`, SHA-256 `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`)
- **Repository base:** HEAD `9efb1107cb1f0bc59c5c054b04d121f6cc97f27c`; C5.2-B code is uncommitted working-tree content.
- **Next gate:** `C5_2_DURABLE_BINDING_DESIGN_GATE` (§11)

---

## 1. Audited Code Identity

The D2 technical ACCEPT applies only to these exact content hashes (SHA-256, recorded 2026-10-23 from the working tree):

| File | SHA-256 |
| :--- | :--- |
| `experiments/m3/benchmark_ledger.py` | `3f73d4beeac28bbc745163ce532dcfabb64208e18d78cf7eec436b91f3d40019` |
| `experiments/m3/test_benchmark_ledger.py` | `54afcab8ce1b715fdc3b06a71ff2044743a59fa88e38108971a46a35549d0bd9` |
| `experiments/m3/trusted_cleanup_proof.py` | `4b4e9af2739c6efd890461dc456183ca8c06ceec5e60036697c16c15f77ab338` |
| `requirements.txt` | `7c842453f98cad7853f65633910eb3180c0c9aa938a96813202fab35d06a9569` |

Any change to these files invalidates the D2 ACCEPT for the changed content.

**Hash cross-check (2026-10-23): `FULL_MATCH`.** The archived report texts state only abbreviated hashes (AUDIT-01: 8-character prefixes; AUDIT-02: prefix and suffix), and each abbreviation is consistent with the table above. The full 64-character values were extracted from the original tool outputs in both audit sessions' local transcripts. Each session shows exactly one value per file, and all four are identical to the table above. The table values were recomputed from the working tree during this recording. Evidence level: match against the existing local session records (same limits as §3.1); this is not a cryptographic provenance verification.

## 2. D1 — Human Approval of the Synthetic-Scope Exception

**Decision:** APPROVED. The human operator retroactively accepted the deviation from DEC-0023 §6 prerequisites solely for the synthetic/disposable C5.2-B implementation.

**Limits — D1 does not:**
1. remove the OS-separated authority requirement (DEC-0023 §6 item 2, NORM-06);
2. grant production crash-recovery authority (NORM-07, NORM-12 remain in force);
3. grant persistent/production database migration authority;
4. grant live L3 authority (`BLOCKED_BY_AUTHORITY_DESIGN` remains);
5. start or authorize C6 development.

**Authority source:** Human operator decision stated in the C5.2-B governance task; recorded as operator-reported. No separate signed approval artifact exists in the repository.

## 3. Audit Evidence (Archived)

### 3.1 Archived reports

| Archive ID | Report | Archived file | SHA-256 (archived bytes) | Source integrity |
| :--- | :--- | :--- | :--- | :--- |
| AUDIT-01 | QIT C5.2-B — Son Bağımsız Teknik Kabul Raporu (earlier audit) | [`../audits/2026-10-23-m3-wp7-c5-2b-audit-01-final-independent-technical-acceptance.md`](../audits/2026-10-23-m3-wp7-c5-2b-audit-01-final-independent-technical-acceptance.md) | `d1926e9574f9d78cf203061da5753f3b092db2b41baf0fcc5031d8eeb97c5ca4` | `LOCAL_SOURCE_MATCH_VERIFIED` |
| AUDIT-02 | QIT C5.2-B — Bağımsız Teknik Kabul Raporu (D2 audit) | [`../audits/2026-10-23-m3-wp7-c5-2b-audit-02-d2-independent-technical-acceptance.md`](../audits/2026-10-23-m3-wp7-c5-2b-audit-02-d2-independent-technical-acceptance.md) | `837ca647287cdae72cc6e3c9791507fc28dadc8f0849fa034bc179cfdca7780c` | `LOCAL_SOURCE_MATCH_VERIFIED` |

**Provenance:** each archived file is the byte-exact final assistant text of its audit session, extracted mechanically from the local Claude Code transcript. Nothing was reconstructed from memory or summaries, and no trailing newline was added.
- AUDIT-01: session `e28cbe2d-ef63-420b-84cb-ffe88d6e3162`, message `e5931f2b-986e-420c-bbd3-731f9799cbf9`, 2026-10-22T23:37:19Z.
- AUDIT-02: session `476d48e1-7500-4e4a-964f-ff713d316241`, message `cff5c8c6-d96e-45d4-8a73-099fde6669da`, 2026-10-23T00:08:09Z.

**`LOCAL_SOURCE_MATCH_VERIFIED` (2026-10-23):** in a separate read-only verification, both original messages were re-located by the session and message IDs above (exactly one record each, a single text block). Their UTF-8 bytes were compared directly with the archived files: AUDIT-01 14,512 / 14,512 bytes, AUDIT-02 14,906 / 14,906 bytes, byte-identical, with SHA-256 equal to the values in the table.

**Limit:** the transcripts are unsigned local files writable by the same UID (`vest`). This status proves only that the archive matches the transcript as it exists on disk now. It is **not** a cryptographically verified provenance, and it cannot detect a transcript modified after the audit.

### 3.2 Recorded results (AUDIT-02 = D2; AUDIT-01 cross-reference)

| Item | AUDIT-02 (D2) | AUDIT-01 |
| :--- | :--- | :--- |
| Technical | `ACCEPT` — synthetic/disposable scope, four hashes only | `ACCEPT` (P3 notes only) |
| Tests | 508 passed, 14.24 s; composition inferred by auditor from five test files; `test_l2_acceptance` not run | 508 passed, 14.46 s (`REPRODUCED`) |
| H1 — verified proof retrieval | Satisfied (17-scenario HEAD/work equivalence, 0 differences) | `ACCEPT` (192-scenario matrix, 0 differences; 49/50 probe, deviation = P3-1) |
| S-2 — `cryptography` dependency | Audited; findings → P2-2 | `ACCEPT` with version-security uncertainty kept open |
| H2-A — migration isolation | Satisfied | `ACCEPT` |
| Synthetic recovery harness | Audited (§6 of AUDIT-02); GAP-C5.2-01 bindings observed open | — |
| H2-6 — auto-initialization | Does not block synthetic closure; must close before any persistent ledger (WP7.3/C6) | Does not block; belongs to persistent-DB design gate |
| Independence | `PARTIAL` — session separation only; same model family possible, same host and UID | Partial ("kısmi") |
| Governance | `PENDING` | `PENDING` |
| Production | `BLOCKED` | `BLOCKED` |
| Closure recommendation | `CLOSE_AFTER_GOVERNANCE` | "KAPATILAMAZ" until governance records exist |

**Reported procedural notes (preserved, not remediated here):** AUDIT-01 wrote two `.pyc` files under git-ignored `experiments/m3/__pycache__/`. AUDIT-02 made one read-only `pip index versions` query to PyPI.

The DEC-0023 independent security audit requirement (§6 item 1) remains **OPEN**. Neither archived audit claims to satisfy it.

## 4. Persisted Schema — 14-Column `cleanup_proofs`

The canonical schema is the DEC-0023 §4.2 DDL: `proof_id` (PK), `manifest_id`, `case_id`, `cgroup_object_id`, `boot_id`, `mount_id`, `cgroup_path`, `primary_pid`, `primary_starttime`, `authority_type` (CHECK over `ISOLATED_SERVICE_UID`, `NAMESPACED_DAEMON`, `HUMAN_AUDITED_MANUAL`), `verified_at_utc`, `proof_signature` (UNIQUE), `created_at_utc`, `proof_payload`; FK `(manifest_id, case_id) → case_records ON DELETE RESTRICT`; index `idx_cleanup_proofs_case`.

Supporting invariants in the audited code:
- `consumed_cleanups` single-use consumption with `uq_consumed_cleanups_case(manifest_id, case_id)` (NORM-10).
- Immutability triggers `trg_cleanup_proofs_no_update/no_delete` and `trg_consumed_cleanups_no_update/no_delete`.
- Schema classification and validation (`classify_cleanup_proofs_schema`, `verify_canonical_cleanup_schema`); a legacy C1 13-column table is never silently written.
- Row reconstruction (`trusted_cleanup_proof_from_row`) compares every duplicated relational column against the signed payload (DEC-0023 §4.3).

## 5. Test-Only Migration

1. The production `BenchmarkLedger` exposes **no** migration path; a legacy C1 13-column table is left untouched and requires an explicit, versioned, independently audited migration plan (Addendum §9).
2. The C1→C5.2 migration exists only in `test_benchmark_ledger.py` as `DisposableMigrationHarness` on a harness-owned temporary database: empty C1 tables migrate in place; populated C1 tables are rejected without mutation; foreign-key check failure and post-ALTER validation failure roll back; `PRAGMA foreign_keys` must be ON.
3. Existing databases (`experiments/task29h|task30d|task31d/budget.sqlite3`) are not migrated or modified.

## 6. Signed Proof Verification

1. Ed25519 (RFC 8032) over RFC 8785 JCS canonical payloads; public-only `SyntheticKeyStore` for verification.
2. `trust_classification` is signed and pinned to `SYNTHETIC_TEST_ONLY_MOCK_PROOF`; synthetic proofs cannot authorize production recovery.
3. Persisted proofs are re-verified from `proof_payload` + `proof_signature`; tampered, re-signed-with-invalid-evidence, foreign-bound, or unverifiable-key proofs are rejected.
4. Verification uses the internal UTC clock; future attestation timestamps beyond a 60-second drift tolerance are rejected (AUDIT-02 P3-2, §9).

## 7. GAP-C5.2-01 — Missing Durable Authorization and Worker Identity Binding

**Status:** `OPEN`

**Missing bindings:** the signed proof carries the following fields, but no durable execution/admission record in the ledger is matched against them:
1. durable `authorization_id` binding;
2. durable worker PID/starttime binding;
3. cgroup identity binding: an arbitrary `cgroup_path` is accepted (AUDIT-02 §6). AUDIT-02 observed that a mismatched `cgroup_nonce` or `boot_id` is rejected (`CgroupIdentityMismatchError`). Binding of `mount_id` and `cgroup_object_id` is not evidenced either way;
4. authority identity binding: an arbitrary `authority_identity` is accepted (AUDIT-02 §6).

Empirical basis (AUDIT-02 §6): in the synthetic harness an `authorization_id` that was never issued, a random `primary_pid`/`primary_starttime`, a random `cgroup_path` and a random `authority_identity` are each accepted and seal the case as `CRASH_ABORTED`. `consumed_authorizations` has no such column; `case_records` stores no worker identity.

**Trust boundary:** the match between the signed proof and the durable execution/admission records. Until closed, a validly signed proof is authenticated only as "signed by an accepted key", not as "bound to the execution that was actually authorized and admitted".

**Closure requires:**
1. an approved durable schema design;
2. durable recording of the authorization identity;
3. durable recording of worker identity;
4. negative security tests (mismatched authorization, PID/starttime, cgroup and authority identity);
5. independent audit.

GAP-C5.2-01 is distinct from GAP-01/B1, which remains **STRICTLY OPEN** and is not closed by this decision.

## 8. Policy B — Strict Terminal Immutability

**Terminal states:** `COMPLETED`, `TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `FAILED`, `CRASH_ABORTED`.

**Rule:**
1. Once a case record reaches a terminal state, every subsequent state-changing attempt is rejected (`TerminalStateImmutableError` / `ConflictingLedgerError`), including recovery attempts carrying a fresh valid proof.
2. A rewrite with identical content is **not** treated as success; exact replay is rejected, not silently accepted as idempotent.
3. Rejection leaves the database unchanged.

**Limits:** Policy B grants no new retry or recovery authority. `max_retries = 0` is preserved (NORM-08); no case returns to `PENDING`.

**Alternative not adopted:** idempotent acceptance of byte-identical terminal rewrites. Under `max_retries = 0` no legitimate path needs to rewrite a terminal record, and rejecting exact replays keeps replay attempts visible.

## 9. Open Risk Register (Reconciled against AUDIT-01 and AUDIT-02)

Each risk is counted once, under its first-report identifier. Source integrity of both reports is `LOCAL_SOURCE_MATCH_VERIFIED` (§3.1; not cryptographic provenance). No risk is closed: neither report contains closure evidence for any item below.

| First source / ID | Later ID / severity | Risk | Current status | Closure evidence |
| :--- | :--- | :--- | :--- | :--- |
| AUDIT-01 P3-1 (P3, `REPRODUCED`) | AUDIT-02 P2-1 (P2) | Documented "read-only" `get_trusted_cleanup_proof` can create the parent directory and an empty WAL file, and converts a journal-mode DB header to WAL. Inherited from the pre-existing open path. AUDIT-02 classes it as the new C5.2-B risk within H2-6 (rows 9–10). | OPEN — escalated to P2 | None. Required: read-only open (`mode=ro`) design (persistent-DB gate) |
| AUDIT-01 P3-2 (P3, `REPRODUCED`) | Not re-raised in AUDIT-02 | Trigger validation relies on substring matching; a trigger neutralized with `WHEN 0` is accepted and `DELETE` succeeds. Defence-in-depth gap: a same-UID attacker already has write access. | OPEN | None |
| AUDIT-01 BİLGİ (auto-init trigger repair erases tamper trace) | AUDIT-02 P2-3 (P2) | Init path runs `_create_schema` (`benchmark_ledger.py:1398`) before classification (`:1399`), so a missing immutability trigger/index is silently recreated and not detected on the init path. Pre-existing at HEAD. Related to P3-2 (trigger integrity) but a distinct mechanism (repair ordering vs. body validation); counted separately. | OPEN | None |
| AUDIT-01 P3-3 (P3, `SOURCE-BASED`) | No later ID; AUDIT-02 H2-A satisfied | `_synthetic_migrate_empty_cleanup_proofs_table(ledger)` accepts any `BenchmarkLedger`; path isolation depends only on the harness usage convention. AUDIT-02 confirmed the production module has no migration path and the harness rejects caller paths, but did not re-examine the helper's signature. | OPEN — H2-A covers production isolation only | None for the helper signature |
| AUDIT-01 P3-4 (P3, `REPRODUCED`, same as HEAD) | No later ID | `consumed_cleanups` without `cleanup_proofs` on the auto-init path raises a raw `sqlite3.OperationalError` (rolled back; fail-closed). AUDIT-02 observed `IncompatibleSchemaError` for partial/`consumed_cleanups`-only schemas on the **migration-harness** path; that does not cover the auto-init path. Both audits examined the same code hashes, so no remediation occurred between them. | OPEN | None for the auto-init path |
| AUDIT-01 BİLGİ (cryptography floor/CVE; hard dependency) + S-2 | AUDIT-02 P2-2 (P2) | `benchmark_ledger.py:48` makes `cryptography` a transitive hard dependency of the ledger, `cgroup_lifecycle_guard`, `guarded_case_runner` and `run_l2_smoke_tests` (fail-closed `ModuleNotFoundError`). `worker`, `resource_guard`, `l2_authorization` and `benchmark_runner` are unaffected. `requirements.txt` floor `>=3.4.8` has no upper bound; upstream 3.4.8 has known CVEs (cited as unverified online; Ubuntu backports not checked). | OPEN | None |
| AUDIT-01 §6 / AUDIT-02 §7 H2-6 (pre-existing) | Not a separate severity | Remaining auto-initialization effects, pre-existing at HEAD and not C5.2-B regressions: parent directory/file creation with `auto_initialize=True`, WAL conversion and ledger tables added to unrelated DBs, `ALTER` of old `case_records`. The read-API part is P3-1/P2-1 and the repair part is P2-3; neither is counted here. Must close before any persistent ledger is opened (WP7.3/C6). | OPEN | None |
| AUDIT-02 P3-1 | P3 | Durable binding gap = GAP-C5.2-01 (§7); counted once | OPEN | None |
| AUDIT-02 P3-2 | P3 | 60 s future-attestation tolerance (`trusted_cleanup_proof.py:1098`) documented in code but not defined in DEC-0023 §3.3 | OPEN | None |
| AUDIT-02 P3-3 | P3 | Empty-C1 migration relies on SQLite ≥ 3.37 behaviour (`ADD COLUMN ... NOT NULL` on an empty table); verified only on 3.37.2 | OPEN | None |
| Addendum §12.2 / both audits | — | GAP-01 / B1 kernel termination telemetry gap | STRICTLY OPEN | None |
| AUDIT-02 §10 | — | NORM-06 OS-separated authority not implemented; persistent replay protection exists only in synthetic DBs | OPEN | None |

**Identifier note:** AUDIT-02 numbers its own P3 items 1–3. These are a different series from AUDIT-01 P3-1…P3-4 and are always cited with the `AUDIT-02` prefix. The descriptive labels used in earlier drafts of this decision ("D2-P3 …", "H2-6 severity H2") are superseded by this table.

**Out-of-scope observation preserved from AUDIT-02 §11.6:** the frozen TRACK4 SHA recorded in `PROJECT_STATE.md` (`a0dc9e…`) matches the uncommitted working copy of `docs/m3/TRACK4_COMPARISON_PROTOCOL.md`, while the HEAD version hashes to `497b8f…`. This is not reconciled here; `PROJECT_STATE.md` and the protected path were not modified.

## 10. Production Blockers

Production use remains `BLOCKED` until all of the following are resolved under separate human gates:
1. DEC-0023 independent security audit (§6 item 1) — OPEN.
2. OS-separated authority (separate UID / namespace / daemon; NORM-06) — not materialized.
3. GAP-C5.2-01 closure — OPEN.
4. Approved, versioned, independently audited persistent migration plan — none.
5. H2-6, P2-1, P2-2, P2-3 remediation or explicit risk acceptance — OPEN.
6. NORM-07/NORM-12 in-band automated recovery prohibition remains in force; `recover_orphaned_case()` in production fails closed.
7. Live L3: `BLOCKED_BY_AUTHORITY_DESIGN`. C6: not authorized.

## 11. Next Design Gate

`C5_2_DURABLE_BINDING_DESIGN_GATE` — design-only: propose a durable schema binding `authorization_id`, worker PID/starttime, cgroup identity and authority identity to the execution/admission records, with negative security test plan; resolve P2-3 ordering and H2-6/P2-1 read-path side effects in the design. Requires explicit human approval before any implementation. Does not authorize code changes, persistent migration, L3 or C6.

## 12. Closure State

*Original pre-closure record, preserved. Items 1–3 are satisfied and the synthetic-scope closure is recorded in §13; items 4–5 remain open.*

C5.2-B final closure is **not declared**. Remaining conditions:
1. Archive source: `LOCAL_SOURCE_MATCH_VERIFIED` (§3.1) — done; not cryptographic provenance.
2. Full code hash: `FULL_MATCH` (§1) — done.
3. Commit of the audited content with hash verification (requires separate human approval).
4. Reconciliation of the TASK-07A–C5.1 canonical records (recorded in benchmark `STATE.md`).
5. All §9 risks remain OPEN; they are carried to later gates and do not block synthetic-scope closure per both audits, but none may be recorded as closed without evidence.

## 13. C5.2-B Synthetic-Scope Closure (2026-10-23)

**Closure status:** `C5_2B_SYNTHETIC_SCOPE_CLOSED`
**Record state:** `CLOSURE_COMMITTED`. This closure record is committed in `71eee1da9715a5afea7ca1322b6cdce56313439d` (parent `cfa85f81e71e9ef949e8c9f626e67e74573127f9`) and is durable in local Git history; it is not pushed.

**Scope closed:** only synthetic/disposable cleanup-proof persistence, the test-only migration (`DisposableMigrationHarness`) and the synthetic recovery harness (`DisposableMockRecoveryHarness`).

**Basis:**
1. Technical ACCEPT (AUDIT-02, synthetic/disposable scope, four hashes only). Sub-verdicts:
   - H1: satisfied (AUDIT-02) / `ACCEPT` (AUDIT-01).
   - H2-A: satisfied (AUDIT-02) / `ACCEPT` (AUDIT-01).
   - Synthetic recovery harness: audited in AUDIT-02 §6 and covered by the overall technical ACCEPT; AUDIT-02 gives no separate verdict label for the harness.
2. 508 PASS, reported in both archived audits (AUDIT-01: 14.46 s; AUDIT-02: 14.24 s).
3. AUDIT-01 (`d1926e9574f9d78cf203061da5753f3b092db2b41baf0fcc5031d8eeb97c5ca4`) and AUDIT-02 (`837ca647287cdae72cc6e3c9791507fc28dadc8f0849fa034bc179cfdca7780c`), archived under `../audits/`.
4. Archive source `LOCAL_SOURCE_MATCH_VERIFIED`: byte-level match against mutable local session records; not cryptographic provenance verification.
5. Code hash `FULL_MATCH` (§1).
6. Local commit `cfa85f81e71e9ef949e8c9f626e67e74573127f9`, containing exactly the four audited code files, five governance files and two audit archives. Not pushed; `origin/main` remains `86c084c`.

**Limits (unchanged by this closure):**
- Audit independence: `PARTIAL`.
- Independent security audit (DEC-0023 §6 item 1): `PENDING`.
- Production: `NOT_AUTHORIZED`; production recovery remains fail-closed (NORM-07, NORM-12).
- Live L3: `BLOCKED` (`BLOCKED_BY_AUTHORITY_DESIGN`).
- Persistent migration: `NOT_AUTHORIZED`.
- GAP-01/B1: OPEN. GAP-C5.2-01: OPEN. NORM-06: OPEN.
- All §9 risks: OPEN.
- C6: not started, not authorized.
- D1 (§2) remains valid for the synthetic scope only.

This closure creates no production, migration, L3 or C6 authority.

**Open items not closed by this closure:**
1. TASK-07A–C5.1 canonical-record reconciliation.
2. TRACK4 SHA mismatch (§9 note).
3. GAP-C5.2-01 durable binding design (`C5_2_DURABLE_BINDING_DESIGN_GATE`, §11).
4. NORM-06 OS authority separation.
5. Independent security audit.
6. §9 risks.
7. `PROJECT_STATE.md` still states that C5.2-B final closure is not declared; it was read-only for this task and needs a separate update.
