# DEC-0026 — M3 WP7 M7A Pure Verifiers (P-2 / P-5) Acceptance

- **Status:** `LIMITED_ACCEPTANCE_APPROVED / PURE_VERIFIERS_ONLY / PRODUCTION_NOT_AUTHORIZED` (Approved by human operator for pure parsing and value comparison only; previous: `PROPOSED / PENDING_HUMAN_APPROVAL`).
- **Date:** 2026-10-25 (task QIT-M7A-GOV-02, limited acceptance record; previous: 2026-10-23)
- **Scope:** Only the two pure, synthetic-tested M7-a verifiers listed in §1: P-2 (reduced-credential verifier, M7A-T1) and P-5 (cgroup v2 path verifier, M7A-T2).
- **Repository base:** HEAD [`1a7e3673f974b061547aaf2f871ca1d4378199a3`](file:///home/vest/QIT). All five files in §1 are **untracked** working-tree content (not staged, not committed).
- **Related:** [`DEC-0025`](DEC-0025-m3-wp7-durable-execution-identity-binding.md) (`DRAFT / PROPOSED — PENDING HUMAN REVIEW`; **not approved by this record**), [`DEC-0024`](DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md), evidence index [`../audits/2026-10-23-m3-wp7-m7a-evidence-index.md`](../audits/2026-10-23-m3-wp7-m7a-evidence-index.md).

---

## 1. Code Identity

The limited acceptance applies strictly and exclusively to these exact SHA-256 values (re-verified 2026-10-25 against working tree on HEAD `1a7e367`):

| Component | File | SHA-256 |
| :--- | :--- | :--- |
| P-2 / shared | [`experiments/m3/m7_errors.py`](../../experiments/m3/m7_errors.py) | `e06d5a4a87038409090035b34482874026631cfb005ddbec6daf569f2d8f36fb` |
| P-2 | [`experiments/m3/m7_credential_verifier.py`](../../experiments/m3/m7_credential_verifier.py) | `b8d6e0e468427169808c29422263793a5d8d4071c02f0a58558f31a0fc948e06` |
| P-2 tests | [`experiments/m3/test_m7_credential_verifier.py`](../../experiments/m3/test_m7_credential_verifier.py) | `cb7f372fadc06fd0e0fbaf5c04053a229db0f6060015b09475abef76ff835eae` |
| P-5 | [`experiments/m3/m7_cgroup_path_verifier.py`](../../experiments/m3/m7_cgroup_path_verifier.py) | `d164e36397a344cbd7895b2ff18903557690037c4bc5f16931c8a672db6c7cc6` |
| P-5 tests | [`experiments/m3/test_m7_cgroup_path_verifier.py`](../../experiments/m3/test_m7_cgroup_path_verifier.py) | `326a3b9220e76f6daf57171632c05ad4454cc37b437a428f20f36f6cd6c3fe5f` |

Any change to these files invalidates this record for the changed content.

## 2. What the Verifiers Do

- **P-2 (`m7_credential_verifier.py`):** parses the credential lines of a `/proc/<pid>/status` text and checks the reduced worker state of DEC-0025 §4.4 step 9 / O-08: all four `Uid` and `Gid` slots equal the non-root expected IDs, `Groups` empty, `CapInh`/`CapPrm`/`CapEff`/`CapAmb` zero, `NoNewPrivs` = 1. `CapBnd` is recorded, not enforced. Expected UID/GID `0` is rejected as an invalid request. Evidence class `PROC_STATUS_CREDENTIAL_SNAPSHOT`.
- **P-5 (`m7_cgroup_path_verifier.py`):** parses a `/proc/<pid>/cgroup` text that must be exactly one unified-hierarchy line `0::<path>`, applies strict path rules (no normalisation, no `.`/`..`/empty components, length limits, forbidden Unicode categories, no ` (deleted)` suffix) and compares observed and expected paths for exact equality. Evidence class `PROC_CGROUP_V2_PATH_SNAPSHOT`.
- Both fail closed through the `M7SecurityError` hierarchy (`m7_errors.py`); error messages carry no observed values.
- Both return unsigned, frozen observation records with `identity_binding == "NOT_ESTABLISHED"`.

## 3. Evidence Basis

| Evidence | Class | Status |
| :--- | :--- | :--- |
| Controlled local test reproduction (QIT-M7A-EVIDENCE-01, 2026-10-25): P-2 231 PASS (0.24s), P-5 240 PASS (0.18s), combined 471 PASS (0.40s); Python 3.10.12, pytest 6.2.5 | `REPRODUCED_SYNTHETIC_TEST_RESULT` | Independently verified in read-only run; exit code 0; 0 FAIL, 0 SKIP |
| R4 synthetic test run (historical): P-2 231 PASS, P-5 240 PASS, combined 471 PASS | `FRESH_SYNTHETIC_TEST_RESULT` | Operator-reported in R5 task |
| Original M7A-T1 / M7A-T2 GATE-2 review reports and test logs | `PENDING_EVIDENCE` / `ACCEPTED_GAP` | Not archived in repository; formally accepted as historical evidence gap |
| File hashes in §1 | Local hash check | `FULL_MATCH` (5/5) |

**Reproduction Details:**
- P-2 run: `python3 -m pytest -q experiments/m3/test_m7_credential_verifier.py` (231 passed in 0.24s).
- P-5 run: `python3 -m pytest -q experiments/m3/test_m7_cgroup_path_verifier.py` (240 passed in 0.18s).
- Combined: `python3 -m pytest experiments/m3/test_m7_credential_verifier.py experiments/m3/test_m7_cgroup_path_verifier.py` (471 passed in 0.40s).
- Environment: Ubuntu 22.04 LTS, Linux 6.8.0-138-generic, Python 3.10.12, pytest 6.2.5.

**Evidence Separation Rules & Accepted Gaps:**
- The 471/471 synthetic test pass confirms reproducible in-memory parsing behavior. It is **not** an independent security audit and does **not** evaluate real-process execution.
- Missing original GATE-2 reports are formally acknowledged and recorded as an **accepted historical evidence gap**; no audit completion is inferred from missing records.

## 4. Limited Decision — APPROVED

The human operator has explicitly authorized the **limited acceptance** of P-2 and P-5 **only** as pure string-parsing and value-comparison components, at the §1 hashes, on synthetic test evidence.

**Limits — This approval strictly does NOT:**
1. approve DEC-0025 or any of its DB-xx decisions (DEC-0025 remains `DRAFT / PENDING_HUMAN_REVIEW`);
2. establish process identity binding (pidfd, starttime, `cgroup_id`, PID-reuse protection);
3. verify real cgroup membership (a matching path string is a name check, not kernel controller verification; DEC-0025 DB-09);
4. verify separate-UID isolation (DEC-0025 A-12a, O-01/O-02/O-07 remain `UNVERIFIED`);
5. close GAP-C5.2-01, NORM-06 or GAP-01/B1;
6. authorize production recovery, live L3, durable/persistent database migration or C6;
7. treat evidence records as authorization tokens or attested identity;
8. assert any quantum advantage claim.

## 5. Known Limits

- `read_and_verify` contains a default reader that opens `/proc/<pid>/status`. It is not exercised by synthetic tests (all tests inject readers or fixed texts). No real-process execution evidence exists.
- P-5 accepts only a pure cgroup v2 hierarchy; hybrid v1/v2 documents are rejected by design.
- Path context (namespace root vs delegated root) is the caller's contract.

## 6. Mandatory Boundaries Unchanged

| Item | Status |
| :--- | :--- |
| Identity binding | `NOT_ESTABLISHED` |
| Actual cgroup containment | `NOT_VERIFIED` |
| GAP-C5.2-01 | `OPEN` |
| NORM-06 | `OPEN` |
| GAP-01 / B1 | `STRICTLY OPEN` |
| DEC-0025 | `DRAFT / NOT_APPROVED` |
| Production recovery | `BLOCKED` |
| Live L3 | `BLOCKED` |
| Persistent migration | `NOT_AUTHORIZED` |
| C6 | `NOT_AUTHORIZED` |
| Quantum advantage | `NO_CLAIM` |

## 7. Next Action & Tracking Commit Scope

Limited acceptance governance is complete. The component code and documentation are prepared for a dedicated, isolated tracking commit:

**Proposed Tracking Commit Scope (5 verifiers + 3 governance files):**
1. `experiments/m3/m7_errors.py`
2. `experiments/m3/m7_credential_verifier.py`
3. `experiments/m3/test_m7_credential_verifier.py`
4. `experiments/m3/m7_cgroup_path_verifier.py`
5. `experiments/m3/test_m7_cgroup_path_verifier.py`
6. `sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md`
7. `sources/audits/2026-10-23-m3-wp7-m7a-evidence-index.md`
8. `sources/handoffs/2026-10-23-m3-wp7-m7a-canonical-integration.md`
*(Plus canonical references in `sources/PROJECT_STATE.md` and `sources/workstreams/benchmark/STATE.md`).*

Commit execution requires separate human authorization.
