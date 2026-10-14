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
| `fixture_01` | S01 / A | a32 / 20524509 | H=8, T=5 | 8 | 18 | 1 | `f708e9997fb93c2f761f977101bc0f165643149bacdfe76ed8b5cc52c961f4c2` | PASS (0 FP, 0 FN) |
| `fixture_02` | S02 / A | a12 / 20386129 | H=9, T=6 | 10 | 30 | 1 | `50fce983591365fcb1ccba924d04abb282ec759694a0518f358c7ce06210d17c` | PASS (0 FP, 0 FN) |
| `fixture_03` | S03 / A | a52 / 20722889 | H=8, T=6 | 9 | 24 | 1 | `d3753c4188e72b32bfe2298cf84931b5aa012513b82367f98c9adc9b8e5785e3` | PASS (0 FP, 0 FN) |
| `fixture_04` | S04 / A | a42 / 20663699 | H=10, T=9 | 10 | 30 | 1 | `bc93cffa754546f78a29e86713cb7df405e64b78c2d6d4279e6b98cab975906f` | PASS (0 FP, 0 FN) |
| `fixture_05` | S05 / A | a41 / 20675780 | H=7, T=4 | 7 | 12 | 1 | `8ee3e69d9e0bf2373f6e18ffe666d0af6ab1c3bad4bccb81e32bade58ccfe41b` | PASS (0 FP, 0 FN) |
| `fixture_06` | S06 / A | a29 / 20600752 | H=7, T=6 | 9 | 27 | 1 | `e4af67eb00c9a96ed09bbd2e4f08b914b220492e5675c2e1ba805846d0d072e7` | PASS (0 FP, 0 FN) |
| `fixture_07` | S07 / A | a32 / 20644509 | H=9, T=6 | 10 | 30 | 1 | `04c9cb3b783418cc98c142142003cb94c630e116035566eb4181eef58d3ca3e6` | PASS (0 FP, 0 FN) |
| `fixture_08` | S08 / A | a21 / 20577400 | H=9, T=7 | 10 | 30 | 1 | `373e55835bc5985a74ee929c52a2b128aa25fe46bb86408839f71e1ff47188fe` | PASS (0 FP, 0 FN) |
| `fixture_09` | S09 / A | a05 / 20470696 | H=7, T=4 | 9 | 20 | 1 | `2e4faf151fd16d7a643ae59e8abd3a32f60427ad8fe60303376692b6fec6eeae` | PASS (0 FP, 0 FN) |
| `fixture_10` | S10 / A | a27 / 20664914 | H=9, T=7 | 12 | 60 | 1 | `b0b1d76dfbe587fed7c5b237b4f7ddbd503c4309a5ff081f862b7b0cfcce58a3` | PASS (0 FP, 0 FN) |
| `fixture_11` | S11 / A | a01 / 20479020 | H=7, T=6 | 9 | 20 | 1 | `5ee4de6452956570f7c5a2066d76d4cfafe3320070e31f7e44746e6ab463051a` | PASS (0 FP, 0 FN) |
| `fixture_12` | S12 / A | a04 / 20522777 | H=10, T=7 | 13 | 72 | 1 | `dc6c1bf16a90a48b745c65de8a694190f43ebf622ce330f165e1bacb056e9c33` | PASS (0 FP, 0 FN) |
| `fixture_13` | S13 / A | a03 / 20534858 | H=10, T=7 | 10 | 24 | 1 | `20a8a6e815340c63206729753a8ecf90c680a8b9e2040373b86ddcc0f09acd36` | PASS (0 FP, 0 FN) |
| `fixture_14` | S14 / A | a43 / 20871618 | H=7, T=6 | 9 | 24 | 1 | `84aebcecdb39aae0b2d8589e156bc5a6d7735132f5b6360eae8ce37b5d8ce35b` | PASS (0 FP, 0 FN) |
| `fixture_15` | S15 / A | a03 / 20574858 | H=8, T=5 | 8 | 18 | 1 | `4d74f171380507786148091e55f54046012748423ec5a67add7c120fde4efb52` | PASS (0 FP, 0 FN) |
| `fixture_16` | S16 / A | a04 / 20602777 | H=7, T=4 | 10 | 32 | 1 | `75b5980c8baa2b8d996f27062f63aa6f1bca67220606dd5d67de2457394113cb` | PASS (0 FP, 0 FN) |
| `fixture_17` | S17 / B | a03 / 20614858 | H=9, T=6 | 17 | 144 | 20 | `b5902425e3d349b9659ef4b163f1c81cb0b5155f873fd2c88a2e201d733b242d` | PASS (0 FP, 0 FN) |
| `fixture_18` | S18 / B | a16 / 20737805 | H=8, T=7 | 12 | 54 | 7 | `d4c0973126cce673dbc4120f9bea9cf4888b924f558d587959f8652893418c2b` | PASS (0 FP, 0 FN) |
| `fixture_19` | S19 / B | a10 / 20710291 | H=9, T=7 | 14 | 84 | 7 | `44f0b297b60dcad5fb10f700e8906b2bb249a708620ccabca2b2f2151283e89f` | PASS (0 FP, 0 FN) |
| `fixture_20` | S20 / B | a01 / 20659020 | H=8, T=7 | 15 | 108 | 6 | `f17fbc91966c8bd387677ae116600000f14593607c5e3350bcf296e690d366f6` | PASS (0 FP, 0 FN) |
| `fixture_21` | S21 / B | a06 / 20718615 | H=9, T=8 | 14 | 64 | 10 | `7ea800a8b8d7e6247592c7376bd6dde5ce80e276a24fa013ac79f66bf00d2026` | PASS (0 FP, 0 FN) |
| `fixture_22` | S22 / B | a01 / 20699020 | H=8, T=5 | 15 | 112 | 16 | `422c81c96db579c2adbabf27769562b463115cd856ed8a5358b9bd767889eaef` | PASS (0 FP, 0 FN) |
| `fixture_23` | S23 / B | a11 / 20798210 | H=10, T=8 | 15 | 60 | 10 | `06a20150aa784a37d5be3a42a8bfa3821ad09771eb36a418d18c0a004de990fc` | PASS (0 FP, 0 FN) |
| `fixture_24` | S24 / B | a03 / 20754858 | H=9, T=8 | 14 | 84 | 6 | `1f50e9a6c536a87a3f991f7e3c271b82e0b1045ac9bec5f8f7438deccee0745a` | PASS (0 FP, 0 FN) |
| `fixture_25` | S25 / B | a00 / 20751101 | H=8, T=7 | 14 | 100 | 6 | `493f7fd7d2a0798e1392cf654626903a925f4eac202c76c03f21e48249eae19d` | PASS (0 FP, 0 FN) |
| `fixture_26` | S26 / B | a00 / 20771101 | H=8, T=6 | 17 | 112 | 18 | `7dcca13f30e6a91de1c3ea071d80030d86b7cca4a0dbb41772bb81940830668b` | PASS (0 FP, 0 FN) |
| `fixture_27` | S27 / B | a01 / 20799020 | H=10, T=8 | 14 | 70 | 7 | `0f60cfe3d62b6d9f7e6b34d07962737dcdff64a3094c1b6e684627fd621e8fcc` | PASS (0 FP, 0 FN) |
| `fixture_28` | S28 / B | a01 / 20819020 | H=9, T=7 | 14 | 84 | 11 | `4938410327dddcaa377894b6a1c33794cea1fe00f218d9e3e1c2fc7069a8b71b` | PASS (0 FP, 0 FN) |
| `fixture_29` | S29 / B | a03 / 20854858 | H=7, T=6 | 18 | 150 | 15 | `80410bd3bf6d1b517af45853729aac8989358e784b8c69ccb402d198635abe85` | PASS (0 FP, 0 FN) |
| `fixture_30` | S30 / B | a25 / 21049076 | H=8, T=7 | 17 | 168 | 10 | `2a6bd08fb5614f00fcfff11574785658f24f85ac15adb1ce8bbe209ae37ed6d6` | PASS (0 FP, 0 FN) |
| `fixture_31` | S31 / B | a00 / 20871101 | H=8, T=5 | 14 | 90 | 10 | `2fa0e926011b19592315d9a7e966c489b390466e96691492032edc7dbadf5d4e` | PASS (0 FP, 0 FN) |
| `fixture_32` | S32 / B | a00 / 20891101 | H=8, T=7 | 15 | 80 | 6 | `267df6f3ee23e441ecb4d2acdf8fb14c1746e0bfbe6be35db28b33ded6ddb4da` | PASS (0 FP, 0 FN) |

---

## 5. Next Gate Constraint

- **Task 31B Status:** `ACCEPTED / CLOSED — FIXTURE DATASET FROZEN`.
- **Downstream Authorization:** Task 31C (Controlled Classical Benchmark) is **NOT AUTHORIZED**. Execution requires formal human review and approval.
