# M3 WP7 M7A — Evidence Index (P-2 / P-5)

- **Date:** 2026-10-23 (task M7A-T3-R5)
- **Type:** Evidence index. This is **not** an audit report and contains no new review verdict.
- **Repository base:** HEAD `1a7e3673f974b061547aaf2f871ca1d4378199a3`
- **Decision:** [`../decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md`](../decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md) (`LIMITED_ACCEPTANCE_APPROVED / PURE_VERIFIERS_ONLY / PRODUCTION_NOT_AUTHORIZED`)

## 1. Evidence Classes Used

| Class | Meaning |
| :--- | :--- |
| `FRESH_SYNTHETIC_TEST_RESULT` | A new synthetic test execution on the hashed content (R4). Shows that the tests pass; not an independent review. |
| `PENDING_EVIDENCE` | Referenced historical evidence that is not archived in the repository. Nothing is inferred from it. |
| `LOCAL_HASH_MATCH` | SHA-256 recomputed from the working tree during R5 and equal to the expected value. Not cryptographic provenance. |

## 2. Code Identity (`LOCAL_HASH_MATCH`, 5/5, all files untracked)

| File | SHA-256 |
| :--- | :--- |
| `experiments/m3/m7_errors.py` | `e06d5a4a87038409090035b34482874026631cfb005ddbec6daf569f2d8f36fb` |
| `experiments/m3/m7_credential_verifier.py` | `b8d6e0e468427169808c29422263793a5d8d4071c02f0a58558f31a0fc948e06` |
| `experiments/m3/test_m7_credential_verifier.py` | `cb7f372fadc06fd0e0fbaf5c04053a229db0f6060015b09475abef76ff835eae` |
| `experiments/m3/m7_cgroup_path_verifier.py` | `d164e36397a344cbd7895b2ff18903557690037c4bc5f16931c8a672db6c7cc6` |
| `experiments/m3/test_m7_cgroup_path_verifier.py` | `326a3b9220e76f6daf57171632c05ad4454cc37b437a428f20f36f6cd6c3fe5f` |

## 3. Evidence Items

| ID | Item | Class | Location / source | Notes |
| :--- | :--- | :--- | :--- | :--- |
| E-M7A-01 | M7A-T1 (P-2) original GATE-2 report and test log | `PENDING_EVIDENCE` / `ACCEPTED_GAP` | Not in repository | The P-2 test module references an R1 GATE-2 rework (F-1–F-3, D-1, D-2); the report itself is not archived; formally accepted as an evidence gap. |
| E-M7A-02 | M7A-T2 (P-5) original GATE-2 report and test log | `PENDING_EVIDENCE` / `ACCEPTED_GAP` | Not in repository | As above; formally accepted as an evidence gap. |
| E-M7A-03 | R4 synthetic run, P-2: **231 PASS** | `FRESH_SYNTHETIC_TEST_RESULT` | Operator-reported in the R5 task | Python 3.10.12, pytest 6.2.5. Raw output not archived; not re-run in R5. |
| E-M7A-04 | R4 synthetic run, P-5: **240 PASS** | `FRESH_SYNTHETIC_TEST_RESULT` | Operator-reported in the R5 task | As above. |
| E-M7A-05 | R4 combined: **471 PASS** | `FRESH_SYNTHETIC_TEST_RESULT` | Operator-reported in the R5 task | 231 + 240 = 471 (arithmetically consistent). |
| E-M7A-06 | Code hashes in §2 | `LOCAL_HASH_MATCH` | R5 pre-check | Recomputed again after the R5 edits; unchanged. |
| E-M7A-07 | R2 recommendations on canonical integration | `PENDING_EVIDENCE` | Not in repository | R5 followed the R5 task text. |
| E-M7A-08 | Controlled local test reproduction (QIT-M7A-EVIDENCE-01, 2026-10-25): P-2 231 PASS, P-5 240 PASS, combined 471 PASS (0.40s) | `REPRODUCED_SYNTHETIC_TEST_RESULT` | Task QIT-M7A-EVIDENCE-01 | Python 3.10.12, pytest 6.2.5. Exit code 0, 0 FAIL, 0 SKIP. Independently reproduced in read-only run. |

## 4. Separation Rules

- E-M7A-03–05 must not be cited as GATE-2 evidence or as an independent (security) audit.
- E-M7A-01/02 remain `PENDING_EVIDENCE` until the original texts are archived verbatim with their own hashes.
- No item here is evidence of identity binding (`NOT_ESTABLISHED`), real cgroup membership (`UNVERIFIED`), separate-UID isolation, or any physical/real-process execution.
- All tests are synthetic: fixed texts or injected readers; the default `/proc` reader of P-2 is not exercised.
