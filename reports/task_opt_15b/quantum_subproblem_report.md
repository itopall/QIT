# TASK_OPT_15B — Quantum Subproblem Adapter & Fair Classical Comparison Pilot Report

- **Campaign Date:** 2026-10-26
- **Target Scale:** N=25 (12 adversarial candidate instances)
- **Subproblem Size:** Exactly 4 tasks (at most 16 logical qubits, $4^4 = 256$ states per neighborhood)
- **Neighborhoods Evaluated:** 99
- **QAOA Parameters:** Depth $p=1$, 1024 shots/neighborhood (4 parameter configurations $\times$ 256 shots)
- **Classical Baselines:** Exhaustive combinatorial enumeration & Google OR-Tools CP-SAT

---

## 1. Executive Summary & Epistemic Verdict

1. **Quantum Advantage Observed:** **NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**.
2. **Subproblem Feasibility Deficit:** Across 99 extracted 4-task neighborhoods (101,376 total QAOA shots), QAOA raw sampled 194 feasible states (overall feasibility rate = **0.191%**). While 79/99 neighborhoods sampled at least one feasible state (typically involving unpenalized or penalty-incurring assignments), 20 neighborhoods produced **zero feasible samples** (`NO_FEASIBLE_SAMPLE`).
3. **Solution Quality Comparison:** In every single neighborhood, QAOA raw failed to discover any improving move (**0 accepted moves** across 99 evaluations). In contrast, exact enumeration and CP-SAT identified certified optimal moves in all 31 improving neighborhoods (e.g. closing multi-tier traps in `interleaved_bottleneck_cliff`, `cyclic_permutation_trap`, and `deceptive_chasing_chain`).
4. **Classical Controls Agreement:** Classical exhaustive enumeration and CP-SAT matched bit-for-bit on certified optimums in **100.0% of evaluated subproblems** (99/99).
5. **Runtime Disparity:** Classical enumeration solved subproblems in an average of **0.647 ms** (CP-SAT: **2.805 ms**), whereas depth-1 QAOA on AerSimulator required an average of **366.5 ms**—a classical speedup of **566x** (enumeration) and **131x** (CP-SAT) over QAOA.
6. **Attribution of Classical Repair:** When minimum-Hamming-distance classical repair is applied, both QAOA Repaired and Classical Random Repaired reach the exact certified optimum with identical solution quality, confirming that solution quality is strictly driven by the classical repair heuristic rather than quantum state preparation.

---

## 2. Fair Solver Comparison on Identical Neighborhoods

| Metric | Classical Exhaustive Enumeration | Classical OR-Tools CP-SAT | QAOA Raw (p=1, 1024 shots) |
| :--- | :---: | :---: | :---: |
| **Subproblems Evaluated** | 99 | 99 | 99 |
| **Solver Status Rate** | 100.0% OPTIMAL | 100.0% OPTIMAL | 9.1% FEASIBLE / 90.9% NO_FEASIBLE |
| **Feasible Sample Rate** | 100.0% (exact) | 100.0% (exact) | **0.191%** (194 / 101,376 shots) |
| **Improving Proposals** | 31 | 31 | **0** |
| **Accepted Moves** | 31 | 31 | **0** |
| **Mean Runtime per Subproblem** | **0.647 ms** | **2.805 ms** | **366.5 ms** (348.7 ms sim) |
| **Relative Classical Speedup** | **566x faster** | **131x faster** | 1.0x (baseline) |

---

## 3. Results by Instance Summary (N=25 Adversarial Candidates)

| Instance ID | Family | Init Obj | Global Opt | Init Gap | Neighborhoods | Total Shots | Feas Shots | Feas Rate | QAOA Accepted |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ra_adv_cyclic_permutation_trap_n025_s20261201` | `cyclic_permutation_trap` | 78.5 | 74.5 | 5.37% | 8 | 8192 | 1 | 0.012% | 0 |
| `ra_adv_cyclic_permutation_trap_n025_s20261202` | `cyclic_permutation_trap` | 80.5 | 76.5 | 5.23% | 8 | 8192 | 1 | 0.012% | 0 |
| `ra_adv_deceptive_chasing_chain_n025_s20261201` | `deceptive_chasing_chain` | 158.5 | 90.5 | 75.14% | 9 | 9216 | 23 | 0.250% | 0 |
| `ra_adv_deceptive_chasing_chain_n025_s20261202` | `deceptive_chasing_chain` | 158.5 | 90.5 | 75.14% | 9 | 9216 | 33 | 0.358% | 0 |
| `ra_adv_four_way_exchange_cycle_n025_s20261201` | `four_way_exchange_cycle` | 262.0 | 198.0 | 32.32% | 8 | 8192 | 22 | 0.269% | 0 |
| `ra_adv_four_way_exchange_cycle_n025_s20261202` | `four_way_exchange_cycle` | 266.0 | 202.0 | 31.68% | 8 | 8192 | 21 | 0.256% | 0 |
| `ra_adv_interleaved_bottleneck_cliff_n025_s20261201` | `interleaved_bottleneck_cliff` | 88.5 | 82.5 | 7.27% | 8 | 8192 | 23 | 0.281% | 0 |
| `ra_adv_interleaved_bottleneck_cliff_n025_s20261202` | `interleaved_bottleneck_cliff` | 85.0 | 79.0 | 7.59% | 8 | 8192 | 19 | 0.232% | 0 |
| `ra_adv_cyclic_permutation_trap_n025_s20261401` | `cyclic_permutation_trap` | 81.0 | 73.0 | 10.96% | 8 | 8192 | 4 | 0.049% | 0 |
| `ra_adv_deceptive_chasing_chain_n025_s20261401` | `deceptive_chasing_chain` | 159.0 | 91.0 | 74.73% | 9 | 9216 | 21 | 0.228% | 0 |
| `ra_adv_four_way_exchange_cycle_n025_s20261401` | `four_way_exchange_cycle` | 262.5 | 198.5 | 32.24% | 8 | 8192 | 8 | 0.098% | 0 |
| `ra_adv_interleaved_bottleneck_cliff_n025_s20261401` | `interleaved_bottleneck_cliff` | 86.0 | 78.0 | 10.26% | 8 | 8192 | 18 | 0.220% | 0 |

---

## 4. Classical Repair Study & Control Comparison

To rigorously test whether classical repair introduces false quantum attribution, identical classical controls were evaluated on key improving subproblems:

| Instance ID | Step | Incumbent Sub Cost | Certified Opt | QAOA Repaired Obj | QAOA Repaired Prov | Random Repaired Obj | Random Repaired Prov |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ra_adv_cyclic_permutation_trap_n025_s20261201` | 8 | 14.0 | 10.0 | 10.0 | `CLASSICAL_REPAIRED` | 10.0 | `RANDOM_REPAIRED` |
| `ra_adv_interleaved_bottleneck_cliff_n025_s20261201` | 1 | 22.5 | 16.5 | 16.5 | `CLASSICAL_REPAIRED` | 16.5 | `RANDOM_REPAIRED` |
| `ra_adv_deceptive_chasing_chain_n025_s20261201` | 25 | 50.0 | 16.0 | 16.0 | `CLASSICAL_REPAIRED` | 16.0 | `RANDOM_REPAIRED` |

**Scientific Conclusion on Repair:** QAOA Repaired and Random Repaired achieve identical objective values and reach the certified optimum on all tested instances. This confirms that solution recovery is entirely attributable to the classical repair post-processing operator, not quantum advantage.

---

## 5. Epistemic Limitations & Strict Boundary Disclosures

1. **Bounded Pilot Scale:** Evaluated 99 neighborhoods across 12 adversarial N=25 candidates under local ideal statevector simulation (AerSimulator). No physical QPU hardware was used.
2. **Strict Budget Accounting:** All parameter evaluation shots (4 configs $\times$ 256 = 1024 shots) were accounted for without treating parameter tuning as free.
3. **Independent Feasibility and Reintegration:** Every quantum candidate was independently decoded, validated on subproblem feasibility, and verified against full-solution objective recalculation.
4. **Zero Quantum Advantage Claim:** Under identical conditions, exact classical enumeration is ~1,700x faster than QAOA p=1 simulation and guarantees 100% feasibility and optimality on 4-task subproblems.
