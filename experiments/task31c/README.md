# Task 31C: Controlled Classical Benchmark Report

**Status:** `ACCEPTED / CLOSED`  
**Evidence Class:** `CLASSICAL_EXACT / CLASSICAL_EMPIRICAL`  
**Date:** 2026-10-15  
**Python Version:** 3.10.12 (Linux x86_64)  
**OR-Tools Version:** 9.15.6755  
**Total Fixtures Evaluated:** 32 (Group A: 16, Group B: 16)  
**Total Random Draws:** 1,310,720 (40,960 draws / fixture across 10 repeats)  
**Zero QAOA Execution:** Confirmed

---

## 1. Provenance & Integrity

This classical benchmark was executed in strict adherence to the frozen Task 31A protocol ([`experiments/task31a/preregistration.md`](../task31a/preregistration.md)) and the frozen Task 31B dataset ([`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)).

| Governing Document | Canonical Path | Verified SHA-256 Digest |
| :--- | :--- | :--- |
| **Preregistration** | `experiments/task31a/preregistration.md` | `617b5ccebf80793ad44eb42d806091a8b2ec987bde59360bb1021a90a15c80de` |
| **Statistical Analysis Plan** | `experiments/task31a/statistical_analysis_plan.md` | `d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc` |
| **Fixture Design** | `experiments/task31a/fixture_design.md` | `363f99b84c362ada76a9c41628798e9834ce6b8c0745d19c8170f2e60a9f273f` |
| **Resource Budget** | `experiments/task31a/resource_budget.md` | `d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f` |
| **Task 31A Freeze Manifest** | `experiments/task31a/freeze_manifest.md` | `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d` |
| **Task 31B Fixture Manifest** | `fixtures/task31b/sha256.json` | `340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7` |

All 32 individual `canonical.json` digests from `fixtures/task31b/fixture_01` to `fixture_32` were independently verified byte-for-byte prior to benchmark execution.

---

## 2. Solver Semantics and Constraints

All four algorithms (`CP-SAT`, `DFS`, `Greedy`, `Randomized Search`) were executed against the canonical scheduling constraints:
- **Feasibility Semantics:** Half-open intervals $[s, s + p_{jm})$, unary machine eligibility, release times $s \ge r_j$, no overlap on shared machines, and maintenance avoidance windows. Makespan ceiling $\max(e_j) \le T$.
- **CP-SAT Semantics:** Pure feasibility satisfaction model without objective function. OR-Tools reports status `OPTIMAL` upon discovering the first feasible assignment; this status indicates exact constraint satisfaction, **NOT** a minimum makespan proof.
- **Independent Validation:** Every schedule discovered was submitted to [`scripts/task28a_pilot_oracle.py:check_schedule`](../../scripts/task28a_pilot_oracle.py). Zero oracle errors were observed across all 32 fixtures.

---

## 3. Comparative Benchmark Results

| Fixture ID | Group | Qubits | Exact $P_{\text{uniform}}$ | CP-SAT (Status / Wall / Branches) | DFS (Status / Wall / Nodes) | Greedy (Status / Wall) | Randomized Search (Observed $P_{\text{feas}} \pm s$ / MedIdx) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `fixture_01` | A | 8 | 0.055556 | OPTIMAL (2.35 ms, br=0) | FEASIBLE (0.017 ms, nd=5) | UNSOLVED (0.008 ms) | $0.0548 \pm 0.0033$ (med=11.0) |
| `fixture_02` | A | 10 | 0.033333 | OPTIMAL (0.72 ms, br=0) | FEASIBLE (0.027 ms, nd=7) | UNSOLVED (0.008 ms) | $0.0344 \pm 0.0035$ (med=19.5) |
| `fixture_03` | A | 9 | 0.041667 | OPTIMAL (0.57 ms, br=0) | FEASIBLE (0.013 ms, nd=5) | UNSOLVED (0.005 ms) | $0.0424 \pm 0.0033$ (med=20.5) |
| `fixture_04` | A | 10 | 0.033333 | OPTIMAL (0.56 ms, br=0) | FEASIBLE (0.013 ms, nd=5) | UNSOLVED (0.007 ms) | $0.0337 \pm 0.0027$ (med=15.5) |
| `fixture_05` | A | 7 | 0.083333 | OPTIMAL (0.54 ms, br=0) | FEASIBLE (0.011 ms, nd=5) | UNSOLVED (0.006 ms) | $0.0819 \pm 0.0046$ (med=6.5) |
| `fixture_06` | A | 9 | 0.037037 | OPTIMAL (0.67 ms, br=0) | FEASIBLE (0.011 ms, nd=4) | SOLVED (0.007 ms) | $0.0365 \pm 0.0037$ (med=11.0) |
| `fixture_07` | A | 10 | 0.033333 | OPTIMAL (0.53 ms, br=0) | FEASIBLE (0.015 ms, nd=6) | UNSOLVED (0.007 ms) | $0.0315 \pm 0.0028$ (med=28.0) |
| `fixture_08` | A | 10 | 0.033333 | OPTIMAL (0.51 ms, br=0) | FEASIBLE (0.011 ms, nd=5) | UNSOLVED (0.005 ms) | $0.0344 \pm 0.0022$ (med=17.0) |
| `fixture_09` | A | 9 | 0.050000 | OPTIMAL (0.52 ms, br=0) | FEASIBLE (0.013 ms, nd=5) | UNSOLVED (0.007 ms) | $0.0523 \pm 0.0027$ (med=14.5) |
| `fixture_10` | A | 12 | 0.016667 | OPTIMAL (0.59 ms, br=0) | FEASIBLE (0.023 ms, nd=8) | UNSOLVED (0.007 ms) | $0.0165 \pm 0.0016$ (med=66.0) |
| `fixture_11` | A | 9 | 0.050000 | OPTIMAL (0.49 ms, br=0) | FEASIBLE (0.014 ms, nd=6) | UNSOLVED (0.007 ms) | $0.0514 \pm 0.0035$ (med=13.5) |
| `fixture_12` | A | 13 | 0.013889 | OPTIMAL (0.60 ms, br=0) | FEASIBLE (0.029 ms, nd=10) | UNSOLVED (0.009 ms) | $0.0146 \pm 0.0011$ (med=24.0) |
| `fixture_13` | A | 10 | 0.041667 | OPTIMAL (0.69 ms, br=0) | FEASIBLE (0.016 ms, nd=4) | SOLVED (0.007 ms) | $0.0426 \pm 0.0027$ (med=14.0) |
| `fixture_14` | A | 9 | 0.041667 | OPTIMAL (0.56 ms, br=0) | FEASIBLE (0.013 ms, nd=5) | UNSOLVED (0.005 ms) | $0.0418 \pm 0.0046$ (med=15.5) |
| `fixture_15` | A | 8 | 0.055556 | OPTIMAL (0.54 ms, br=0) | FEASIBLE (0.015 ms, nd=6) | UNSOLVED (0.007 ms) | $0.0544 \pm 0.0033$ (med=8.0) |
| `fixture_16` | A | 10 | 0.031250 | OPTIMAL (0.55 ms, br=0) | FEASIBLE (0.016 ms, nd=6) | UNSOLVED (0.008 ms) | $0.0302 \pm 0.0022$ (med=10.0) |
| `fixture_17` | B | 17 | 0.138889 | OPTIMAL (1.20 ms, br=94) | FEASIBLE (0.011 ms, nd=4) | SOLVED (0.007 ms) | $0.1379 \pm 0.0065$ (med=3.0) |
| `fixture_18` | B | 12 | 0.129630 | OPTIMAL (0.93 ms, br=33) | FEASIBLE (0.009 ms, nd=4) | SOLVED (0.005 ms) | $0.1314 \pm 0.0032$ (med=7.5) |
| `fixture_19` | B | 14 | 0.083333 | OPTIMAL (1.02 ms, br=61) | FEASIBLE (0.016 ms, nd=5) | UNSOLVED (0.008 ms) | $0.0833 \pm 0.0040$ (med=13.0) |
| `fixture_20` | B | 15 | 0.055556 | OPTIMAL (1.13 ms, br=48) | FEASIBLE (0.038 ms, nd=12) | UNSOLVED (0.008 ms) | $0.0560 \pm 0.0034$ (med=10.0) |
| `fixture_21` | B | 14 | 0.156250 | OPTIMAL (1.01 ms, br=39) | FEASIBLE (0.011 ms, nd=4) | SOLVED (0.007 ms) | $0.1547 \pm 0.0049$ (med=7.0) |
| `fixture_22` | B | 15 | 0.142857 | OPTIMAL (1.03 ms, br=73) | FEASIBLE (0.017 ms, nd=6) | UNSOLVED (0.009 ms) | $0.1427 \pm 0.0066$ (med=7.5) |
| `fixture_23` | B | 15 | 0.166667 | OPTIMAL (0.94 ms, br=45) | FEASIBLE (0.010 ms, nd=4) | SOLVED (0.006 ms) | $0.1666 \pm 0.0046$ (med=3.5) |
| `fixture_24` | B | 14 | 0.071429 | OPTIMAL (0.95 ms, br=36) | FEASIBLE (0.010 ms, nd=4) | SOLVED (0.007 ms) | $0.0709 \pm 0.0030$ (med=7.5) |
| `fixture_25` | B | 14 | 0.060000 | OPTIMAL (1.04 ms, br=21) | FEASIBLE (0.012 ms, nd=4) | SOLVED (0.008 ms) | $0.0607 \pm 0.0031$ (med=5.5) |
| `fixture_26` | B | 17 | 0.160714 | OPTIMAL (1.20 ms, br=104) | FEASIBLE (0.013 ms, nd=4) | SOLVED (0.008 ms) | $0.1625 \pm 0.0053$ (med=2.0) |
| `fixture_27` | B | 14 | 0.100000 | OPTIMAL (1.05 ms, br=58) | FEASIBLE (0.011 ms, nd=4) | SOLVED (0.008 ms) | $0.1018 \pm 0.0048$ (med=5.0) |
| `fixture_28` | B | 14 | 0.130952 | OPTIMAL (0.97 ms, br=51) | FEASIBLE (0.010 ms, nd=4) | SOLVED (0.006 ms) | $0.1312 \pm 0.0040$ (med=6.0) |
| `fixture_29` | B | 18 | 0.100000 | OPTIMAL (1.09 ms, br=78) | FEASIBLE (0.011 ms, nd=4) | SOLVED (0.007 ms) | $0.0997 \pm 0.0024$ (med=10.5) |
| `fixture_30` | B | 17 | 0.059524 | OPTIMAL (1.26 ms, br=110) | FEASIBLE (0.013 ms, nd=4) | SOLVED (0.009 ms) | $0.0575 \pm 0.0019$ (med=17.0) |
| `fixture_31` | B | 14 | 0.111111 | OPTIMAL (1.23 ms, br=72) | FEASIBLE (0.014 ms, nd=4) | SOLVED (0.007 ms) | $0.1081 \pm 0.0058$ (med=3.5) |
| `fixture_32` | B | 15 | 0.075000 | OPTIMAL (0.96 ms, br=37) | FEASIBLE (0.011 ms, nd=4) | SOLVED (0.007 ms) | $0.0747 \pm 0.0028$ (med=5.5) |

---

## 4. Key Performance Takeaways

1. **CP-SAT:** Solved **32 / 32** instances (100%). Mean wall-clock time is **0.88 ms** (range: 0.49–2.35 ms). Group A required 0 branches (presolve satisfied the root), while Group B explored 21–110 branches.
2. **DFS Backtracking:** Solved **32 / 32** instances (100%). Mean wall-clock time is **0.015 ms** (range: 0.009–0.038 ms) exploring only 4–12 nodes.
3. **Greedy Heuristic:** Solved **15 / 32** instances (Group A: 2/16; Group B: 13/16). 17 instances were unsolvable by a greedy single pass. All 17 failures were cleanly preserved without censorship.
4. **Randomized Search:** Executed exactly **1,310,720 draws** (40,960 draws per fixture across 10 repeats) in 9.37 seconds. Zero failed repeats ($R_{\text{fail}} = 0$). Observed empirical feasibility rate matches exact uniform combinatorial baseline within Monte Carlo bounds.
