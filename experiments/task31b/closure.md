# Task 31B — Canonical Fixture Freeze & Closure Report

**Status:** `FROZEN_AND_VALIDATED`  
**Evidence Class:** `CLASSICAL_EXACT`  
**Date:** 2026-10-15  
**Final Verdict:** `PASS` (32/32 Fixtures Accepted, 0 Shortfall)

---

## 1. Governing Protocol & Cryptographic Integrity

- **Governing Protocol:** `experiments/task31a/preregistration.md` (Version `v1.0.0-task31a-canonical`)
- **Protocol Manifest:** `experiments/task31a/freeze_manifest.md`
- **Protocol File Digests Verified:**
  - `preregistration.md`: `617b5ccebf80793ad44eb42d806091a8b2ec987bde59360bb1021a90a15c80de` (VERIFIED)
  - `statistical_analysis_plan.md`: `d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc` (VERIFIED)
  - `fixture_design.md`: `363f99b84c362ada76a9c41628798e9834ce6b8c0745d19c8170f2e60a9f273f` (VERIFIED)
  - `resource_budget.md`: `d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f` (VERIFIED)
- **Zero QAOA / Blinding:** Zero quantum circuit generation, statevector simulation, shot sampling, or angle tuning was executed.

---

## 2. Fixture Generation and Group Outcomes

All 32 slots were resolved deterministically without relaxing parameters or searching replacement seeds:

- **Total Slots:** 32
- **Accepted Fixtures:** **32 / 32**
- **Shortfalls:** **0**
- **Group A (Ultra-Sparse, $N_{\text{feas}} = 1$):** **16 / 16** accepted (`fixture_01` to `fixture_16`).
  - All fixtures have exactly $N_{\text{feas}} = 1$ verified by external independent oracle.
  - Logical qubit counts range from $n = 7$ to $n = 13$ (all strictly $\le 18$).
  - One-hot state space sizes range from 12 to 72 combinations.
  - Maximum attempt needed in Group A was attempt 52 (Slot 3), well below the 500 attempt ceiling.
- **Group B (Moderate, $6 \le N_{\text{feas}} \le 20$):** **16 / 16** accepted (`fixture_17` to `fixture_32`).
  - Feasible schedule counts range from $N_{\text{feas}} = 6$ to $N_{\text{feas}} = 20$.
  - Logical qubit counts range from $n = 12$ to $n = 18$ (all strictly $\le 18$).
  - One-hot state space sizes range from 54 to 168 combinations.
  - Maximum attempt needed in Group B was attempt 25 (Slot 30).

---

## 3. Complete Attempt Accounting

- **Total Audit Log Records:** **464 sequential attempts** logged in `experiments/task31b/generator_audit.json`.
- **Accepted Attempts:** 32
- **Rejected Attempts:** 432
  - `REJECT_FEASIBILITY_COUNT_OUT_OF_BAND`: 223
  - `REJECT_TRIVIAL_CANDIDATE`: 118
  - `REJECT_QUBIT_BOUND_EXCEEDED`: 91
  - `REJECT_DUPLICATE_INSTANCE`: 0
  - `REJECT_COMBINATION_CEILING_EXCEEDED`: 0
  - `REJECT_QUBO_ORACLE_MISMATCH`: 0
- **Sequence Integrity:** All attempts for every slot start at $a = 0$ and proceed with step $+1$ without gaps or skips.

---

## 4. Verified Fixture Catalog

| Fixture ID | Slot / Group | Attempt / Seed | Horizon / T | Qubits ($n$) | $N_{\text{onehot}}$ | $N_{\text{feas}}$ | Canonical SHA-256 | Oracle / QUBO |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: |
| `fixture_01` | S01 / A | a32 / 20524509 | H=8, T=5 | 8 | 18 | 1 | `f708e9997fb93c2f9d1b09b55580a6712396328328122d26f74a00dc743b8fa3` | PASS (0 FP, 0 FN) |
| `fixture_02` | S02 / A | a12 / 20386129 | H=9, T=6 | 10 | 30 | 1 | `50fce983591365fc060d40e9d1bf7ee0362c4a938682a884fe06f52e55e0984d` | PASS (0 FP, 0 FN) |
| `fixture_03` | S03 / A | a52 / 20722889 | H=8, T=6 | 9 | 24 | 1 | `d3753c4188e72b32f9ae4a919426f4fce9e223bf7371d9d9368d407ff388e3a2` | PASS (0 FP, 0 FN) |
| `fixture_04` | S04 / A | a42 / 20663699 | H=10, T=9 | 10 | 30 | 1 | `bc93cffa754546f7d0c3eb1bcba427bf656a81d7729f63e6e87f17b3f9ae2361` | PASS (0 FP, 0 FN) |
| `fixture_05` | S05 / A | a41 / 20675780 | H=7, T=4 | 7 | 12 | 1 | `8ee3e69d9e0bf2372d8296eb4c0274e1e0750fcfa110fc6e6863ae47df735a29` | PASS (0 FP, 0 FN) |
| `fixture_06` | S06 / A | a29 / 20600752 | H=7, T=6 | 9 | 27 | 1 | `e4af67eb00c9a96e6834bfa2cb0a3a9ec15e96f1d07ecff0ebf7b1db90ef0d19` | PASS (0 FP, 0 FN) |
| `fixture_07` | S07 / A | a32 / 20644509 | H=9, T=6 | 10 | 30 | 1 | `04c9cb3b783418cc018d9cc936b2f4f227572791775ef63cc15cebfe35e1d84f` | PASS (0 FP, 0 FN) |
| `fixture_08` | S08 / A | a21 / 20577400 | H=9, T=7 | 10 | 30 | 1 | `373e55835bc5985a9bc0402b4d9c4ecf352125bb7cc4e0747444b0e50efdf751` | PASS (0 FP, 0 FN) |
| `fixture_09` | S09 / A | a05 / 20470696 | H=7, T=4 | 9 | 20 | 1 | `2e4faf151fd16d7a4628e92a8b9e6cfc9893d168e3c15aa3fca0d4943f2a8909` | PASS (0 FP, 0 FN) |
| `fixture_10` | S10 / A | a27 / 20664914 | H=9, T=7 | 12 | 60 | 1 | `b0b1d76dfbe587febe358d8392f41bb454247e1262d5ee5222ef45b41097fa60` | PASS (0 FP, 0 FN) |
| `fixture_11` | S11 / A | a01 / 20479020 | H=7, T=6 | 9 | 20 | 1 | `5ee4de64529565706598c47d79b63a948e9ccdf1440d463b2f2d90fc925eb957` | PASS (0 FP, 0 FN) |
| `fixture_12` | S12 / A | a04 / 20522777 | H=10, T=7 | 13 | 72 | 1 | `dc6c1bf16a90a48b94155cbef0a4176483569804e13da7eead35ce675c94eb1e` | PASS (0 FP, 0 FN) |
| `fixture_13` | S13 / A | a03 / 20534858 | H=10, T=7 | 10 | 24 | 1 | `20a8a6e815340c63fa5c9b4e5bbad09c3132e18e382d512a832360f78c8948ea` | PASS (0 FP, 0 FN) |
| `fixture_14` | S14 / A | a43 / 20871618 | H=7, T=6 | 9 | 24 | 1 | `84aebcecdb39aae043fa69352e89b2ce3bc74d8122a16d56d15a5198dfceee88` | PASS (0 FP, 0 FN) |
| `fixture_15` | S15 / A | a03 / 20574858 | H=8, T=5 | 8 | 18 | 1 | `4d74f17138050778c187be88719bc253164a78129e6c1e54c0b467aa24a91eb8` | PASS (0 FP, 0 FN) |
| `fixture_16` | S16 / A | a04 / 20602777 | H=7, T=4 | 10 | 32 | 1 | `75b5980c8baa2b8d01116669936cf17f7396a84d4ae4e4ecbcaee41e1ea54041` | PASS (0 FP, 0 FN) |
| `fixture_17` | S17 / B | a03 / 20614858 | H=9, T=6 | 17 | 144 | 20 | `b5902425e3d349b99df3d85885f810149020aa5a5e3f1a0da16928e1d52db6a2` | PASS (0 FP, 0 FN) |
| `fixture_18` | S18 / B | a16 / 20737805 | H=8, T=7 | 12 | 54 | 7 | `d4c0973126cce67399fcb62194f48ff1ff194ea74c2fa0b9432608493d6ec8c7` | PASS (0 FP, 0 FN) |
| `fixture_19` | S19 / B | a10 / 20710291 | H=9, T=7 | 14 | 84 | 7 | `44f0b297b60dcad554fa6aa82bfca1904791e840003c20c02bf64c24385dd2cb` | PASS (0 FP, 0 FN) |
| `fixture_20` | S20 / B | a01 / 20659020 | H=8, T=7 | 15 | 108 | 6 | `f17fbc91966c8bd3565017df854e41e5218d8441f77d341dd8481ff77f80ddb0` | PASS (0 FP, 0 FN) |
| `fixture_21` | S21 / B | a06 / 20718615 | H=9, T=8 | 14 | 64 | 10 | `7ea800a8b8d7e624df5025a17ea1b5853b4975db24cb4d14b434ee8a58a98402` | PASS (0 FP, 0 FN) |
| `fixture_22` | S22 / B | a01 / 20699020 | H=8, T=5 | 15 | 112 | 16 | `422c81c96db579c2a3e0f43886f347df2da7001407eb443a41b272fdfbb60fe5` | PASS (0 FP, 0 FN) |
| `fixture_23` | S23 / B | a11 / 20798210 | H=10, T=8 | 15 | 60 | 10 | `06a20150aa784a3770387b38c227ebf279f5793080c58e5e665ba19cae66b3e9` | PASS (0 FP, 0 FN) |
| `fixture_24` | S24 / B | a03 / 20754858 | H=9, T=8 | 14 | 84 | 6 | `1f50e9a6c536a87a718d72df3b9d5c805a8f4c2810a957973ceb7b629e46a788` | PASS (0 FP, 0 FN) |
| `fixture_25` | S25 / B | a00 / 20751101 | H=8, T=7 | 14 | 100 | 6 | `493f7fd7d2a0798e3b5e406f52f35e9858ec0e27164ff5801b67e3df29c2936a` | PASS (0 FP, 0 FN) |
| `fixture_26` | S26 / B | a00 / 20771101 | H=8, T=6 | 17 | 112 | 18 | `7dcca13f30e6a91dd7ef2555aa737e5c5ea49bf21b06634fe7ba12001e74f17a` | PASS (0 FP, 0 FN) |
| `fixture_27` | S27 / B | a01 / 20799020 | H=10, T=8 | 14 | 70 | 7 | `0f60cfe3d62b6d9f3408a28f731175c50efc42c943bc6f01bfd922332152eb9b` | PASS (0 FP, 0 FN) |
| `fixture_28` | S28 / B | a01 / 20819020 | H=9, T=7 | 14 | 84 | 11 | `4938410327dddcaaf9d0c2e910242252c1613ebc36149a46c1032824cf9659f1` | PASS (0 FP, 0 FN) |
| `fixture_29` | S29 / B | a03 / 20854858 | H=7, T=6 | 18 | 150 | 15 | `80410bd3bf6d1b51e06ff4e0b0e514f76cc37946808796120e2ef5b6d5140d7c` | PASS (0 FP, 0 FN) |
| `fixture_30` | S30 / B | a25 / 21049076 | H=8, T=7 | 17 | 168 | 10 | `2a6bd08fb5614f0088b39f375f422204c3ee646e72b4c10a4ceb52c03c51ea05` | PASS (0 FP, 0 FN) |
| `fixture_31` | S31 / B | a00 / 20871101 | H=8, T=5 | 14 | 90 | 10 | `2fa0e926011b1959779dfdfb414f603c407c91d8a571f547161b5c4f346ecf32` | PASS (0 FP, 0 FN) |
| `fixture_32` | S32 / B | a00 / 20891101 | H=8, T=7 | 15 | 80 | 6 | `267df6f3ee23e441bc2cbb242eb08778bf5f939308bb6b2e2d8e484bf534d0b1` | PASS (0 FP, 0 FN) |

---

## 5. Next Gate Constraint

- **Task 31B Status:** `ACCEPTED / CLOSED — FIXTURE DATASET FROZEN`.
- **Downstream Authorization:** Task 31C (Controlled Classical Benchmark) is **NOT AUTHORIZED**. Execution requires formal human review and approval.
