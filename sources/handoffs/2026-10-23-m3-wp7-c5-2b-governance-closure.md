# Handoff — M3 WP7 C5.2-B Governance Recording

Status: `APPROVED_SYNTHETIC_SCOPE / GOVERNANCE_RECORDING_COMPLETE / INDEPENDENT_SECURITY_AUDIT_PENDING / PRODUCTION_NOT_AUTHORIZED`.
Date: 2026-10-23.

## Closure summary (2026-10-23)
- **Status:** `C5_2B_SYNTHETIC_SCOPE_CLOSED / CLOSURE_COMMITTED` (DEC-0024 §13; commit `71eee1da9715a5afea7ca1322b6cdce56313439d`). The status line above is kept as the original recording.
- The synthetic scope is technically accepted, and the audited content was committed locally as `cfa85f81e71e9ef949e8c9f626e67e74573127f9`. That commit contains the earlier version of this handoff; this closure summary is committed in `71eee1da9715a5afea7ca1322b6cdce56313439d`.
- Both audit archives exist under `../audits/` (AUDIT-01 `d1926e95…`, AUDIT-02 `837ca647…`), with source status `LOCAL_SOURCE_MATCH_VERIFIED` (not cryptographic provenance).
- Full code hash match (`FULL_MATCH`) is verified.
- The closure covers the synthetic/disposable scope only. Production and independent-security gates are **not** open: production NOT_AUTHORIZED, live L3 BLOCKED, persistent migration NOT_AUTHORIZED, independent security audit PENDING, audit independence PARTIAL.
- Nothing was pushed; `origin/main` remains `86c084c`.

**Open work (not closed by this closure):**
1. TASK-07A–C5.1 canonical-record reconciliation.
2. TRACK4 SHA mismatch.
3. GAP-C5.2-01 durable binding design.
4. NORM-06 OS authority separation.
5. Independent security audit.
6. DEC-0024 §9 risks.

Also open: `PROJECT_STATE.md` still says final closure is not declared (read-only in this task).

Read `../decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md`, `../decisions/DEC-0023-m3-wp7-asymmetric-cleanup-proof-architecture.md` §7 and `../workstreams/benchmark/STATE.md` (C5.2-B section).

## Repository
- HEAD: `9efb1107cb1f0bc59c5c054b04d121f6cc97f27c` (unchanged by governance recording).
- C5.2-B code is uncommitted working-tree content.

## Audited code (D2 ACCEPT bound to these SHA-256 values)
- `experiments/m3/benchmark_ledger.py`: `3f73d4beeac28bbc745163ce532dcfabb64208e18d78cf7eec436b91f3d40019`
- `experiments/m3/test_benchmark_ledger.py`: `54afcab8ce1b715fdc3b06a71ff2044743a59fa88e38108971a46a35549d0bd9`
- `experiments/m3/trusted_cleanup_proof.py`: `4b4e9af2739c6efd890461dc456183ca8c06ceec5e60036697c16c15f77ab338`
- `requirements.txt`: `7c842453f98cad7853f65633910eb3180c0c9aa938a96813202fab35d06a9569`

## Technical acceptance evidence
- D2 technical audit: `ACCEPT` for the four hashes above only.
- Tests: 508 PASS, reproduced in both archived audits (not re-run during governance recording, no code changed).
- Reported sub-verdicts: H1 `ACCEPT`, S-2 `ACCEPT`, H2-A `ACCEPT`; synthetic recovery harness audited; H2-6 open risks.
- Evidence: both reports archived verbatim. AUDIT-01: `../audits/2026-10-23-m3-wp7-c5-2b-audit-01-final-independent-technical-acceptance.md`, SHA-256 `d1926e9574f9d78cf203061da5753f3b092db2b41baf0fcc5031d8eeb97c5ca4`. AUDIT-02 (D2): `../audits/2026-10-23-m3-wp7-c5-2b-audit-02-d2-independent-technical-acceptance.md`, SHA-256 `837ca647287cdae72cc6e3c9791507fc28dadc8f0849fa034bc179cfdca7780c`. Archive source `LOCAL_SOURCE_MATCH_VERIFIED`: byte-identical to the original messages in the unsigned, same-UID-writable local session records; not cryptographic provenance. Full code hash `FULL_MATCH`: the full SHA-256 values in both audit sessions' tool outputs equal the recomputed working-tree values.

## Decisions
- **D1 — APPROVED:** human operator retroactively accepted the DEC-0023 §6 deviation solely for the synthetic/disposable C5.2-B scope. Does not remove the OS-separated authority requirement; grants no production recovery, persistent DB migration, live L3 or C6 authority.
- **D2 — Audit result:** Technical ACCEPT (four hashes); 508 PASS; audit independence `PARTIAL`; governance recorded (this task); production `BLOCKED`.

## Audit independence limit
The D2 audit was performed in a new, separate session (session separation). It is not a full independent security audit and must not be cited as one. The DEC-0023 independent security audit requirement remains OPEN.

## Decision status
- DEC-0023: original status `PROPOSED / PENDING INDEPENDENT AUDIT` preserved; §7 separates design acceptance (`OPERATOR_REPORTED / UNVERIFIED`), synthetic implementation acceptance (technical ACCEPT, synthetic only), independent security audit (`PENDING`), production (`NOT_AUTHORIZED`). §6 prerequisites retained, not shown as satisfied.
- DEC-0024: created; status as above.

## GAP-C5.2-01 — OPEN
No durable binding of `authorization_id`, worker PID/starttime, cgroup identity or authority identity between the signed proof and durable execution/admission records. Closure: approved durable schema design, durable authorization and worker identity records, negative security tests, independent audit. GAP-01/B1 remains STRICTLY OPEN and separate.

## Open P2/P3 risks (DEC-0024 §9)
Reconciled against archived AUDIT-01/AUDIT-02 (DEC-0024 §9); each risk counted once under its first-report ID; none closed. AUDIT-01 P3-1 → AUDIT-02 P2-1; AUDIT-01 P3-2 (`WHEN 0` trigger accepted); AUDIT-01 BİLGİ → AUDIT-02 P2-3; AUDIT-01 P3-3 (helper accepts any ledger); AUDIT-01 P3-4 (raw `OperationalError`, auto-init path); S-2/BİLGİ → AUDIT-02 P2-2; H2-6 pre-existing auto-init effects; AUDIT-02 P3-1 (= GAP-C5.2-01), P3-2 (60 s tolerance), P3-3 (SQLite ≥ 3.37); NORM-06 not implemented; GAP-01/B1 STRICTLY OPEN.

## Production blockers
DEC-0024 §10: independent security audit; OS-separated authority; GAP-C5.2-01; audited persistent migration plan; H2-6/P2 remediation; NORM-07/NORM-12 in force; live L3 `BLOCKED_BY_AUTHORITY_DESIGN`; C6 not authorized.

## Protected working tree (out of scope; must not be staged with C5.2-B)
21 paths, SHA-256 at governance-recording start:
- `docs/m3/TRACK1_ANALYTIC_PROTOCOL.md`: `14bc89480463cec8fbb0e718ce68f920aacbe3a94bbbe425a52003f1ffc4d30d`
- `docs/m3/TRACK4_COMPARISON_PROTOCOL.md`: `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`
- `docs/m3/G_M3_4A_FREEZE_RECORD.md`: `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8`
- `experiments/m3/analyze_campaign_track1_shots.py`: `76d838e2ad648a69f8a4c5f9724e48e15c04fbefc439ea8bb4baf292a48d9abe`
- `experiments/m3/authorization.json`: `021bbb5c65ad6c68c48fbd415be2f9dd85e6c22cf11066683460dca21f7d5f28`
- `experiments/m3/benchmark_harness.py`: `e1e57dd308b8b2d5d7c82d298eaf18b1f0d173fbe159af2968506b490ef44cd6`
- `experiments/m3/campaign_analysis.json`: `3a5785adbc13c934414036fb202efd9e9aab5d8cd89f9856d83e7003c2e430e6`
- `experiments/m3/campaign_checkpoint.json`: `e77b1ac7b269ee6af5c5a1ff1901fe29df3cd5bb6b64fb13915489c25dc860ca`
- `experiments/m3/campaign_track1_shots.py`: `21af985945d914e29fc39b1576412c60d0820e72356e01396f999e8c5a6c4932`
- `experiments/m3/classical_adapters.py`: `5bbead353f4d5de408af65be0fc7682ede1a8e1ffb1b9774058a1bc928bac1a6`
- `experiments/m3/classical_solver_suite.py`: `0a5ab9e1b6ad45d3c5b5aa5e649d03a61c21a5c4a63ce3a193283cab31fe2646`
- `experiments/m3/heuristic_adapters.py`: `e9d0dc0bb4717ab56b0d960f6ae6a49dd5043a9e3fcd525982f46d1c80928d2e`
- `experiments/m3/test_benchmark_harness.py`: `27af52d72fbc1bfa8892211a6de238c79122cd8d08d8a933866062fe6ee858cf`
- `experiments/m3/test_campaign_track1_shots.py`: `30a1463baff78a0ba018f624b617bbf412c2d69cd811483f325e876aca644ea0`
- `experiments/m3/test_classical_adapters.py`: `762a382f357df18827509d956099e2bc5ce20aead182a97ee005121c34124aae`
- `experiments/m3/test_classical_solver_suite.py`: `515e716ca8775e97df0e4f4bf194844333fc428efb1ae72937b12f1525c1c1c8`
- `experiments/m3/test_heuristic_adapters.py`: `1bd2991889e5a0bd8d3140ea77d7a1dc272f237aafd1ec468504219de06a6a56`
- `experiments/task29h/budget.sqlite3`: `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8`
- `experiments/task30d/budget.sqlite3`: `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303`
- `experiments/task31d/authorization.json`: `37e49c186f0d5d921122a0beabfda4d5e8a02295f8e0c5e6857c434c9c87e301`
- `experiments/task31d/budget.sqlite3`: `f7ac7c157c71cabbf383afb4a772c2c26fc63d817bcc43f4327c646b0fdbea93`

## Pre-commit checklist (commit requires separate explicit human approval)
1. Re-verify the four audited hashes and the two archive hashes; any mismatch voids D2 ACCEPT (or the archive evidence) for that file.
2. Full code hash `FULL_MATCH` and archive source `LOCAL_SOURCE_MATCH_VERIFIED` are recorded (DEC-0024 §1, §3.1); neither is cryptographic provenance.
3. Stage only the four audited files, the five governance files (DEC-0023, DEC-0024, `PROJECT_STATE.md`, benchmark `STATE.md`, this handoff) and the two `sources/audits/` reports; stage by explicit path, never `git add -A`.
4. Confirm none of the 21 protected paths is staged and their hashes are unchanged.
5. `git diff --cached --check` clean.
6. Do not push without separate explicit human approval.
7. Out-of-scope observation (AUDIT-02 §11.6): the TRACK4 SHA in `PROJECT_STATE.md` matches the uncommitted working copy, not HEAD (`497b8f…`); this needs a separate decision.
8. Keep the TASK-07A … C5.1 canonical-record reconciliation item open until resolved.

## Next design gate
`C5_2_DURABLE_BINDING_DESIGN_GATE` — design-only (DEC-0024 §11); separately `DEC-0023_INDEPENDENT_SECURITY_AUDIT`. No code, persistent migration, L3 or C6 is authorized by this handoff.
