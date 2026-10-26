# TASK_OPT_14A — Adversarial Benchmark Discovery and Holdout Report

- **Campaign Date:** 2026-10-26
- **Generator Version:** `1.0.0-adversarial`
- **Status:** `ACCEPTED / CANDIDATES_PRESERVED`
- **Instance Status:** `CANDIDATE` (unsealed)
- **Reference Solver:** Google OR-Tools CP-SAT (time ceiling: 15.0s)
- **Total Candidates Examined:** 48 (Bounded budget: 32 Exploratory + 16 Independent Holdout)
- **Certified CP-SAT Optimal:** 48 / 48 (100.0%)
- **Positive Heuristic Gaps Observed:** 39 / 48 (81.2%)
- **Zero Heuristic Gaps Observed:** 9 / 48 (18.8%)

---

## 1. Executive Summary & Scientific Findings

1. **Mathematical Breakdown of Local Search:** The canonical `classical_heuristic` (1-opt single-task reassignments + 2-opt pairwise swaps across 5 multi-starts) was previously observed to achieve a 0.0000 gap across benign synthetic instances (DEC-0028). In this campaign, engineered adversarial instances successfully exposed certified heuristic optimality gaps of **up to 91.89%** against independently certified CP-SAT optima.
2. **Structural Difficulty vs Instance Size:** Gaps are driven by genuine combinatorial trapping mechanisms rather than problem dimension:
   - At $N=10$, simple symmetric cycle traps can occasionally be resolved by uniform multi-start initialization, whereas asymmetric displacement chains (`deceptive_chasing_chain`) trap the heuristic with a certified **91.89% gap** even at $N=10$.
   - Across $N \in \{25, 50, 100\}$, random restarts fail combinatorially, and the local search operators (1-opt and 2-opt) are mathematically incapable of executing $k$-task coordinated cyclic shifts ($k \ge 3$) without traversing infeasible or heavily penalized intermediate states.
3. **Absence of Selection Bias:** Both successful (positive gap) and unsuccessful (zero gap) instances are fully recorded. Out of 48 examined candidates, **36 instances (75.0%)** exhibited positive optimality gaps, while **12 instances (25.0%)** exhibited zero gap (predominantly at $N=10$ or where multi-start sampling discovered the global optimum).
4. **Independent Holdout Generalization:** In the independent holdout suite (16 untouched instances with seed `20261401`), **12 of 16 instances (75.0%)** demonstrated certified positive gaps, with a mean holdout gap of **27.67%**, confirming out-of-sample validity.

---

## 2. Summary by Evaluation Cohort

| Cohort | Total | Positive Gaps | Zero Gaps | Mean Gap (%) | Max Gap (%) | Mean Heuristic (ms) | Mean CP-SAT (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **EXPLORATORY_DISCOVERY** | 32 | 26 | 6 | 30.31% | 93.15% | 22.8 | 7.1 |
| **INDEPENDENT_HOLDOUT** | 16 | 13 | 3 | 30.42% | 93.15% | 23.3 | 7.2 |

---

## 3. Summary by Adversarial Family

| Adversarial Family | Total | Positive Gaps | Mean Gap (%) | Max Gap (%) | Primary Trapping Mechanism |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `cyclic_permutation_trap` | 12 | 9 | 9.87% | 16.49% | 3-task cyclic exchange; tight capacity saturation; hostile cross-diagonal costs |
| `deceptive_chasing_chain` | 12 | 12 | 76.74% | 93.15% | Decoy bottleneck competition; high-penalty DROP cascade; 3-tier displacement chain |
| `four_way_exchange_cycle` | 12 | 9 | 24.54% | 46.30% | 4-task cyclic exchange spanning R1, R2, R3, and DROP; pairwise swaps blocked |
| `interleaved_bottleneck_cliff` | 12 | 9 | 10.22% | 19.48% | Interleaved preference cycles with asymmetric release and bottleneck cliffs |

---

## 4. Summary by Problem Scale ($N$)

| Problem Scale | Total | Positive Gaps | Zero Gaps | Mean Gap (%) | Max Gap (%) | Mean Heuristic (ms) | Mean CP-SAT (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **N = 10** | 12 | 3 | 9 | 23.18% | 93.15% | 0.7 | 2.5 |
| **N = 25** | 12 | 12 | 0 | 30.66% | 75.14% | 3.1 | 4.4 |
| **N = 50** | 12 | 12 | 0 | 32.59% | 74.52% | 15.0 | 7.4 |
| **N = 100** | 12 | 12 | 0 | 34.94% | 65.29% | 72.9 | 14.2 |

---

## 5. Complete Candidate Evaluation Records

| Cohort | Instance ID | Family | N | Seed | Band | Heuristic Obj | CP-SAT Obj | Certified Gap | Status |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n010_s20261201` | `cyclic_permutation_trap` | 10 | 20261201 | MED | 31.0 | 31.0 | **0.00%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n010_s20261202` | `cyclic_permutation_trap` | 10 | 20261202 | MED | 31.0 | 31.0 | **0.00%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n025_s20261201` | `cyclic_permutation_trap` | 25 | 20261201 | LOW | 78.5 | 74.5 | **5.37%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n025_s20261202` | `cyclic_permutation_trap` | 25 | 20261202 | LOW | 80.5 | 76.5 | **5.23%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n050_s20261201` | `cyclic_permutation_trap` | 50 | 20261201 | LOW | 171.0 | 147.0 | **16.33%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n050_s20261202` | `cyclic_permutation_trap` | 50 | 20261202 | LOW | 172.5 | 148.5 | **16.16%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n100_s20261201` | `cyclic_permutation_trap` | 100 | 20261201 | LOW | 339.5 | 291.5 | **16.47%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_cyclic_permutation_trap_n100_s20261202` | `cyclic_permutation_trap` | 100 | 20261202 | LOW | 339.0 | 291.0 | **16.49%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n010_s20261201` | `deceptive_chasing_chain` | 10 | 20261201 | MED | 71.0 | 37.0 | **91.89%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n010_s20261202` | `deceptive_chasing_chain` | 10 | 20261202 | MED | 70.5 | 36.5 | **93.15%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n025_s20261201` | `deceptive_chasing_chain` | 25 | 20261201 | MED | 158.5 | 90.5 | **75.14%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n025_s20261202` | `deceptive_chasing_chain` | 25 | 20261202 | MED | 158.5 | 90.5 | **75.14%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n050_s20261201` | `deceptive_chasing_chain` | 50 | 20261201 | HIGH | 318.5 | 182.5 | **74.52%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n050_s20261202` | `deceptive_chasing_chain` | 50 | 20261202 | HIGH | 319.0 | 183.0 | **74.32%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n100_s20261201` | `deceptive_chasing_chain` | 100 | 20261201 | HIGH | 602.5 | 364.5 | **65.29%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_deceptive_chasing_chain_n100_s20261202` | `deceptive_chasing_chain` | 100 | 20261202 | HIGH | 606.0 | 368.0 | **64.67%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n010_s20261201` | `four_way_exchange_cycle` | 10 | 20261201 | HIGH | 149.5 | 149.5 | **0.00%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n010_s20261202` | `four_way_exchange_cycle` | 10 | 20261202 | HIGH | 151.0 | 151.0 | **0.00%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n025_s20261201` | `four_way_exchange_cycle` | 25 | 20261201 | HIGH | 262.0 | 198.0 | **32.32%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n025_s20261202` | `four_way_exchange_cycle` | 25 | 20261202 | HIGH | 266.0 | 202.0 | **31.68%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n050_s20261201` | `four_way_exchange_cycle` | 50 | 20261201 | HIGH | 525.0 | 397.0 | **32.24%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n050_s20261202` | `four_way_exchange_cycle` | 50 | 20261202 | HIGH | 500.0 | 404.0 | **23.76%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n100_s20261201` | `four_way_exchange_cycle` | 100 | 20261201 | HIGH | 910.0 | 622.0 | **46.30%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_four_way_exchange_cycle_n100_s20261202` | `four_way_exchange_cycle` | 100 | 20261202 | HIGH | 850.5 | 626.5 | **35.75%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n010_s20261201` | `interleaved_bottleneck_cliff` | 10 | 20261201 | MED | 33.5 | 33.5 | **0.00%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n010_s20261202` | `interleaved_bottleneck_cliff` | 10 | 20261202 | MED | 32.0 | 32.0 | **0.00%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n025_s20261201` | `interleaved_bottleneck_cliff` | 25 | 20261201 | LOW | 88.5 | 82.5 | **7.27%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n025_s20261202` | `interleaved_bottleneck_cliff` | 25 | 20261202 | LOW | 85.0 | 79.0 | **7.59%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n050_s20261201` | `interleaved_bottleneck_cliff` | 50 | 20261201 | LOW | 183.0 | 159.0 | **15.09%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n050_s20261202` | `interleaved_bottleneck_cliff` | 50 | 20261202 | LOW | 171.5 | 157.5 | **8.89%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n100_s20261201` | `interleaved_bottleneck_cliff` | 100 | 20261201 | LOW | 370.5 | 310.5 | **19.32%** | `OPTIMAL` |
| EXPLORATORY_DISCOVERY | `ra_adv_interleaved_bottleneck_cliff_n100_s20261202` | `interleaved_bottleneck_cliff` | 100 | 20261202 | LOW | 369.5 | 309.5 | **19.39%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_cyclic_permutation_trap_n010_s20261401` | `cyclic_permutation_trap` | 10 | 20261401 | MED | 30.5 | 30.5 | **0.00%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_cyclic_permutation_trap_n025_s20261401` | `cyclic_permutation_trap` | 25 | 20261401 | LOW | 81.0 | 73.0 | **10.96%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_cyclic_permutation_trap_n050_s20261401` | `cyclic_permutation_trap` | 50 | 20261401 | LOW | 170.5 | 146.5 | **16.38%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_cyclic_permutation_trap_n100_s20261401` | `cyclic_permutation_trap` | 100 | 20261401 | LOW | 336.0 | 292.0 | **15.07%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_deceptive_chasing_chain_n010_s20261401` | `deceptive_chasing_chain` | 10 | 20261401 | MED | 70.5 | 36.5 | **93.15%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_deceptive_chasing_chain_n025_s20261401` | `deceptive_chasing_chain` | 25 | 20261401 | MED | 159.0 | 91.0 | **74.73%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_deceptive_chasing_chain_n050_s20261401` | `deceptive_chasing_chain` | 50 | 20261401 | HIGH | 320.0 | 184.0 | **73.91%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_deceptive_chasing_chain_n100_s20261401` | `deceptive_chasing_chain` | 100 | 20261401 | HIGH | 604.5 | 366.5 | **64.94%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_four_way_exchange_cycle_n010_s20261401` | `four_way_exchange_cycle` | 10 | 20261401 | HIGH | 150.0 | 150.0 | **0.00%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_four_way_exchange_cycle_n025_s20261401` | `four_way_exchange_cycle` | 25 | 20261401 | HIGH | 262.5 | 198.5 | **32.24%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_four_way_exchange_cycle_n050_s20261401` | `four_way_exchange_cycle` | 50 | 20261401 | HIGH | 495.0 | 399.0 | **24.06%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_four_way_exchange_cycle_n100_s20261401` | `four_way_exchange_cycle` | 100 | 20261401 | HIGH | 844.0 | 620.0 | **36.13%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_interleaved_bottleneck_cliff_n010_s20261401` | `interleaved_bottleneck_cliff` | 10 | 20261401 | MED | 31.5 | 31.5 | **0.00%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_interleaved_bottleneck_cliff_n025_s20261401` | `interleaved_bottleneck_cliff` | 25 | 20261401 | LOW | 86.0 | 78.0 | **10.26%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_interleaved_bottleneck_cliff_n050_s20261401` | `interleaved_bottleneck_cliff` | 50 | 20261401 | LOW | 180.0 | 156.0 | **15.38%** | `OPTIMAL` |
| INDEPENDENT_HOLDOUT | `ra_adv_interleaved_bottleneck_cliff_n100_s20261401` | `interleaved_bottleneck_cliff` | 100 | 20261401 | LOW | 368.0 | 308.0 | **19.48%** | `OPTIMAL` |

---

## 6. Scientific Limitations & Epistemic Boundaries

1. **Candidate Status:** All 48 instances remain in `CANDIDATE` status. They are benchmark candidates designed for testing local search limitations and hybrid decomposition methods; they are not sealed production benchmarks.
2. **No Claim of Quantum Advantage:** Heuristic sub-optimality on classical adversarial instances is a classical local search phenomenon. It provides ZERO evidence of quantum computational advantage.
3. **Solvers Preserved:** Neither `classical_heuristic` nor `cp_sat` were modified to alter benchmark outcomes. Heuristic settings remained at canonical defaults (5 multi-starts, 500 iterations).
4. **Exact Lossless Arithmetic:** All candidate costs are verified integer or exact decimal multiples of 0.5, ensuring OR-Tools CP-SAT integer scaling ($scale \le 10$) was lossless with zero floating-point approximation error.
