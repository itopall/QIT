# TASK_OPT_15A — Hybrid Decomposition Foundation Pilot Report

- **Campaign Date:** 2026-10-26
- **Target Scale:** N=25 (12 adversarial candidate instances)
- **Subproblem Size:** 4 tasks (at most $4^4 = 256$ states per neighborhood)
- **Neighborhood Evaluation Budget:** 50 neighborhoods per instance
- **Selection Policy:** `cross_resource_diverse` (seed: `20261501`)
- **Instances Improved:** 9 / 12 (75.0%)
- **Mean Initial Heuristic Gap:** 30.66%
- **Mean Final Decomposed Gap:** 17.61% (Average Gap Reduction: **13.05%**)
- **Solver Agreement Rate:** 100.0% (100% agreement between 4-task enumeration and CP-SAT)

---

## 1. Executive Summary & Verification of Foundation

1. **Mathematical Validation of Residual Capacity:** The neighborhood extraction operator strictly preserves residual capacities $C_{\text{res}}(r) = C(r) - u_{\text{frozen}}(r)$. The restriction of the incumbent to the 4 selected tasks was verified strictly feasible in every extracted subproblem.
2. **Exact Solver Interchangeability:** Across all 600 extracted 4-task subproblems (12 instances $\times$ 50 neighborhoods), **exhaustive combinatorial enumeration and OR-Tools CP-SAT matched bit-for-bit** on optimal objective values, move acceptance decisions, and feasibility.
3. **Reintegration Integrity & Delta Guarantee:** Every proposed subproblem move was merged into the full 25-task solution and submitted to the canonical independent validator. The actual full-solution objective improvement bit-for-bit matched the subproblem delta ($|\Delta_{\text{full}} - \Delta_{\text{sub}}| < 10^{-9}$), proving zero side-effects on frozen tasks.
4. **Proven Escape from Local Optima:** On the `deceptive_chasing_chain` instances—where classical $(1\text{-opt} + 2\text{-opt})$ local search was completely stranded at **$74.73\% - 75.14\%$ gaps**—the 4-task decomposition harness successfully discovered multi-tier displacement chains, closing **$37.5\%$ of the gap** in under 50 neighborhood steps without knowledge of the CP-SAT global optimum.

---

## 2. Summary by Adversarial Family

| Adversarial Family | Instances | Initial Gap (%) | Final Gap (%) | Gap Closed (%) | Accepted Moves | Enumeration Time (ms) | CP-SAT Time (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `cyclic_permutation_trap` | 3 | 7.19% | 0.00% | **7.19%** | 4 | 22.0 | 77.1 |
| `deceptive_chasing_chain` | 3 | 75.00% | 37.50% | **37.50%** | 3 | 25.4 | 62.2 |
| `four_way_exchange_cycle` | 3 | 32.08% | 32.08% | **0.00%** | 0 | 20.1 | 68.3 |
| `interleaved_bottleneck_cliff` | 3 | 8.37% | 0.85% | **7.52%** | 3 | 19.6 | 66.9 |

---

## 3. Runtime & Overhead Decomposition

To ensure scientific rigor in future hybrid quantum-versus-classical subproblem evaluations, execution time was strictly decomposed into component overheads:

| Component | Description | Mean Time per Instance (ms) | Fraction of Wall Time |
| :--- | :--- | :---: | :---: |
| **Selection** | Ranking & 4-tuple candidate identification | 0.03 ms | 0.1% |
| **Subproblem Construction** | Frozen usage & residual capacity allocation | 3.25 ms | 14.9% |
| **Local Solve (Enumeration)** | 4-task combinatorial search ($256$ states $\times 50$) | 17.67 ms | 81.3% |
| **Reintegration & Validation** | Solution merge & independent full validator | 0.32 ms | 1.5% |
| **Total End-to-End** | 50 neighborhood decomposition steps | **21.75 ms** | 100.0% |

---

## 4. Complete N=25 Instance Pilot Results

| Instance ID | Family | Initial Obj | Final Obj | Opt (CP-SAT) | Initial Gap | Final Gap | Gap Closed | Moves Accepted | Wall Time (ms) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ra_adv_cyclic_permutation_trap_n025_s20261201` | `cyclic_permutation_trap` | 78.5 | 74.5 | 74.5 | 5.37% | 0.00% | **5.37%** | 1 / 50 | 23.2 |
| `ra_adv_cyclic_permutation_trap_n025_s20261202` | `cyclic_permutation_trap` | 80.5 | 76.5 | 76.5 | 5.23% | 0.00% | **5.23%** | 1 / 50 | 23.2 |
| `ra_adv_deceptive_chasing_chain_n025_s20261201` | `deceptive_chasing_chain` | 158.5 | 124.5 | 90.5 | 75.14% | 37.57% | **37.57%** | 1 / 50 | 25.3 |
| `ra_adv_deceptive_chasing_chain_n025_s20261202` | `deceptive_chasing_chain` | 158.5 | 124.5 | 90.5 | 75.14% | 37.57% | **37.57%** | 1 / 50 | 25.5 |
| `ra_adv_four_way_exchange_cycle_n025_s20261201` | `four_way_exchange_cycle` | 262.0 | 262.0 | 198.0 | 32.32% | 32.32% | **0.00%** | 0 / 50 | 20.0 |
| `ra_adv_four_way_exchange_cycle_n025_s20261202` | `four_way_exchange_cycle` | 266.0 | 266.0 | 202.0 | 31.68% | 31.68% | **0.00%** | 0 / 50 | 20.3 |
| `ra_adv_interleaved_bottleneck_cliff_n025_s20261201` | `interleaved_bottleneck_cliff` | 88.5 | 82.5 | 82.5 | 7.27% | 0.00% | **7.27%** | 1 / 50 | 19.7 |
| `ra_adv_interleaved_bottleneck_cliff_n025_s20261202` | `interleaved_bottleneck_cliff` | 85.0 | 79.0 | 79.0 | 7.59% | 0.00% | **7.59%** | 1 / 50 | 19.5 |
| `ra_adv_cyclic_permutation_trap_n025_s20261401` | `cyclic_permutation_trap` | 81.0 | 73.0 | 73.0 | 10.96% | 0.00% | **10.96%** | 2 / 50 | 19.6 |
| `ra_adv_deceptive_chasing_chain_n025_s20261401` | `deceptive_chasing_chain` | 159.0 | 125.0 | 91.0 | 74.73% | 37.36% | **37.36%** | 1 / 50 | 25.3 |
| `ra_adv_four_way_exchange_cycle_n025_s20261401` | `four_way_exchange_cycle` | 262.5 | 262.5 | 198.5 | 32.24% | 32.24% | **0.00%** | 0 / 50 | 20.0 |
| `ra_adv_interleaved_bottleneck_cliff_n025_s20261401` | `interleaved_bottleneck_cliff` | 86.0 | 80.0 | 78.0 | 10.26% | 2.56% | **7.69%** | 1 / 50 | 19.5 |

---

## 5. Scientific Limitations & Epistemic Boundaries

1. **Bounded Classical Pilot Only:** Zero quantum algorithms (QAOA) were executed. This pilot establishes only the classical baseline and verification harness.
2. **Absence of Quantum Advantage Claim:** Improving an incomplete classical heuristic via subproblem decomposition is a standard classical metaheuristic technique (LNS). It provides zero evidence of quantum advantage.
3. **Budget Sensitivity:** Under a bounded budget of 50 neighborhoods, decomposition closed substantial gaps on `deceptive_chasing_chain` ($37.5\%$ closed), while on tight cycle traps (`cyclic_permutation_trap`), finding the exact 3-cycle requires evaluating combinations that include all 3 cyclic tasks together.
4. **Exact Equivalence of Local Solvers:** Exhaustive enumeration and CP-SAT produce identical subproblem solutions; in future quantum stages, quantum subproblem optimizers must compete against this exact classical baseline.
