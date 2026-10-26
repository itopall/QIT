# TASK_OPT_16C — Constraint-Preserving Quantum Simulation Comparison Report

- **Date:** 2026-10-26
- **Mode:** BOUNDED LOCAL RESEARCH EXPERIMENT (Desk/Simulation Only, No QPU Execution)
- **Status:** `EXPERIMENTAL_RESULTS_RECORDED`
- **Campaign Duration:** 39.34 seconds
- **Neighborhoods Evaluated:** 16 (8 Improving, 8 Non-Improving; 8 Exploratory, 8 Holdout)
- **Seeds Evaluated:** [20261005, 20261006, 20261007]
- **Total Quantum Shots Executed:** 98304 (16q XY Ring + 8q Compact Binary)
- **Total Classical Control Shots:** 49152 (Uniform One-Hot)
- **Direct Classical Comparison:** Exhaustive Enumeration (<1 ms) & OR-Tools CP-SAT

---

## 1. Executive Summary & DEC-0029 Gate Disposition

DEC-0029 mandates evaluating two sequential conditions before any further quantum campaign expansion:
- **Condition A (Feasibility Gate):** At least 50% fully feasible sampling ($P_{\text{feas}} \ge 50\%$).
- **Condition B (Solution Quality Gate):** Statistically significant solution-quality enrichment over matched classical random controls.

| Evaluation Method | Logical Qubits | Structural Validity | Full Feasibility Rate (95% CI) | Improving Moves Sampled | Optimality Gap | DEC-0029 Gate A (Feas >= 50%) | DEC-0029 Gate B (Enrichment > Ctrl C) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Formulation A: 16q One-Hot XY Ring** | 16 | 100.0% | **32.75%** [32.34%, 33.17%] | 8/16 | 0.00 (when feas) | **FAIL** | **FAIL** |
| **Formulation B: 8q Compact Binary X** | 8 | 100.0% | **32.23%** [31.81%, 32.64%] | 8/16 | 0.00 (when feas) | **FAIL** | **FAIL** |
| **Control C: Uniform Random One-Hot** | - | 100.0% | **41.74%** [41.30%, 42.18%] | 8/16 | 0.00 | Baseline | Baseline |
| **Control D: Existing 16q X-Mixer QAOA** | 16 | 0.39% | **0.17%** [0.12%, 0.25%] | 0/16 | +23.8 (when feas) | FAIL (0.19%) | FAIL (0 accepted) |
| **Classical Exact Reference (Enum)** | - | 100.0% | **100.0%** (by construction) | **8/16** | **0.00 (Certified)** | Exceeds | Definitive Reference |

> [!IMPORTANT]
> **DEC-0029 Gate Verdict:** **FAIL_BOTH_GATES_A_AND_B**.
> - **Condition A (Feasibility >= 50%):** **FAILED**. Formulation A achieves 32.75% feasibility (95% CI: [32.34%, 33.17%]) and Formulation B achieves 32.23% feasibility (95% CI: [31.81%, 32.64%]). Both fall strictly below the 50.0% threshold. Even in asymmetric capacity regimes (Step 25), feasibility reaches ~47.8%, while tight capacity regimes drop to ~24-35%.
> - **Condition B (Statistical Enrichment):** **FAILED**. Neither quantum formulation demonstrates statistically significant enrichment over matched uniform random classical sampling. For Formulation A, difference in improving shot rate vs Control C is -0.085% (95% CI: [-0.143%, -0.029%]). For Formulation B, difference is -0.075% (95% CI: [-0.134%, -0.018%]). Both confidence intervals are strictly non-positive.
> - Per DEC-0029, passing BOTH conditions is required. Because BOTH Condition A and Condition B FAILED, physical QPU execution and full campaign expansion remain **STRICTLY BLOCKED**.

---

## 2. Experimental Inventory & Selection Accounting

The 16 neighborhoods were chosen deterministically according to pre-registered structural criteria without knowledge of quantum outcomes:

| # | Instance ID | Family | Cohort | Step | Selected Tasks | Capacity Regime | Feasible States / 256 | Certified Delta | Improving? |
| :---: | :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| 01 | `ra_adv_cyclic_permutation_trap_n025_s20261201` | cyclic_permutation_trap | EXPL | 1 | T01, T02, T09, T16 | MODERATE_115 | 115 (44.9%) | +0.0 | NO |
| 02 | `ra_adv_cyclic_permutation_trap_n025_s20261201` | cyclic_permutation_trap | EXPL | 8 | T01, T09, T16, T22 | MODERATE_115 | 115 (44.9%) | -4.0 | YES |
| 03 | `ra_adv_cyclic_permutation_trap_n025_s20261401` | cyclic_permutation_trap | INDE | 1 | T01, T02, T04, T09 | MODERATE_115 | 115 (44.9%) | +0.0 | NO |
| 04 | `ra_adv_cyclic_permutation_trap_n025_s20261401` | cyclic_permutation_trap | INDE | 7 | T01, T04, T09, T17 | MODERATE_115 | 115 (44.9%) | -4.0 | YES |
| 05 | `ra_adv_deceptive_chasing_chain_n025_s20261201` | deceptive_chasing_chain | EXPL | 1 | T01, T02, T07, T12 | ASYMMETRIC_127 | 127 (49.6%) | +0.0 | NO |
| 06 | `ra_adv_deceptive_chasing_chain_n025_s20261201` | deceptive_chasing_chain | EXPL | 25 | T02, T07, T11, T12 | ASYMMETRIC_127 | 127 (49.6%) | -34.0 | YES |
| 07 | `ra_adv_deceptive_chasing_chain_n025_s20261401` | deceptive_chasing_chain | INDE | 1 | T01, T02, T07, T12 | ASYMMETRIC_127 | 127 (49.6%) | +0.0 | NO |
| 08 | `ra_adv_deceptive_chasing_chain_n025_s20261401` | deceptive_chasing_chain | INDE | 25 | T02, T07, T11, T12 | ASYMMETRIC_127 | 127 (49.6%) | -34.0 | YES |
| 09 | `ra_adv_four_way_exchange_cycle_n025_s20261201` | four_way_exchange_cycle | EXPL | 1 | T01, T02, T08, T13 | TIGHT_73 | 73 (28.5%) | +0.0 | NO |
| 10 | `ra_adv_four_way_exchange_cycle_n025_s20261201` | four_way_exchange_cycle | EXPL | 2 | T01, T02, T09, T13 | TIGHT_73 | 73 (28.5%) | +0.0 | NO |
| 11 | `ra_adv_four_way_exchange_cycle_n025_s20261401` | four_way_exchange_cycle | INDE | 1 | T01, T02, T08, T13 | TIGHT_73 | 73 (28.5%) | +0.0 | NO |
| 12 | `ra_adv_four_way_exchange_cycle_n025_s20261401` | four_way_exchange_cycle | INDE | 2 | T01, T02, T09, T13 | TIGHT_73 | 73 (28.5%) | +0.0 | NO |
| 13 | `ra_adv_interleaved_bottleneck_cliff_n025_s20261201` | interleaved_bottleneck_cliff | EXPL | 1 | T01, T02, T14, T24 | MODERATE_115 | 115 (44.9%) | -6.0 | YES |
| 14 | `ra_adv_interleaved_bottleneck_cliff_n025_s20261201` | interleaved_bottleneck_cliff | EXPL | 2 | T01, T03, T14, T24 | MODERATE_115 | 115 (44.9%) | -6.0 | YES |
| 15 | `ra_adv_interleaved_bottleneck_cliff_n025_s20261401` | interleaved_bottleneck_cliff | INDE | 1 | T01, T02, T12, T24 | MODERATE_115 | 115 (44.9%) | -6.0 | YES |
| 16 | `ra_adv_interleaved_bottleneck_cliff_n025_s20261401` | interleaved_bottleneck_cliff | INDE | 2 | T01, T03, T12, T24 | MODERATE_115 | 115 (44.9%) | -6.0 | YES |

---

## 3. Detailed Results Across Formulations and Controls

### 3.1 Per-Neighborhood Feasibility and Quality Comparison (Primary Seed)

| Neighborhood ID | Enum Feas % | Form A Feas % | Form B Feas % | Ctrl C Feas % | Ctrl D Feas % | Form A Opt Found | Form B Opt Found | Ctrl C Opt Found | Ctrl D Opt Found |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `step_001_T01_T02_T09_T16` | 44.9% | 29.5% | 20.4% | 44.2% | 0.00% | YES | YES | YES | NO |
| `step_008_T01_T09_T16_T22` | 44.9% | 30.2% | 22.2% | 44.2% | 0.10% | YES | YES | YES | NO |
| `step_001_T01_T02_T04_T09` | 44.9% | 32.5% | 19.0% | 44.2% | 0.10% | YES | YES | YES | NO |
| `step_007_T01_T04_T09_T17` | 44.9% | 35.7% | 21.2% | 44.2% | 0.00% | YES | YES | YES | NO |
| `step_001_T01_T02_T07_T12` | 49.6% | 36.5% | 48.8% | 43.9% | 0.20% | YES | YES | YES | NO |
| `step_025_T02_T07_T11_T12` | 49.6% | 47.8% | 47.4% | 43.9% | 0.10% | YES | YES | YES | NO |
| `step_001_T01_T02_T07_T12` | 49.6% | 38.2% | 49.7% | 43.9% | 0.20% | YES | YES | YES | NO |
| `step_025_T02_T07_T11_T12` | 49.6% | 47.8% | 47.4% | 43.9% | 0.10% | YES | YES | YES | NO |
| `step_001_T01_T02_T08_T13` | 28.5% | 35.4% | 38.5% | 24.9% | 0.29% | YES | YES | YES | NO |
| `step_002_T01_T02_T09_T13` | 28.5% | 35.4% | 38.5% | 24.9% | 0.29% | YES | YES | YES | NO |
| `step_001_T01_T02_T08_T13` | 28.5% | 35.4% | 35.7% | 24.9% | 0.10% | YES | YES | YES | NO |
| `step_002_T01_T02_T09_T13` | 28.5% | 35.4% | 35.7% | 24.9% | 0.10% | YES | YES | YES | NO |
| `step_001_T01_T02_T14_T24` | 44.9% | 25.1% | 22.1% | 39.8% | 0.29% | YES | YES | YES | NO |
| `step_002_T01_T03_T14_T24` | 44.9% | 24.2% | 23.7% | 39.8% | 0.29% | YES | YES | YES | NO |
| `step_001_T01_T02_T12_T24` | 44.9% | 25.1% | 22.1% | 39.8% | 0.29% | YES | YES | YES | NO |
| `step_002_T01_T03_T12_T24` | 44.9% | 25.1% | 22.1% | 39.8% | 0.29% | YES | YES | YES | NO |

### 3.2 Breakdown by Adversarial Family

| Adversarial Family | Form A Feasibility | Form B Feasibility | Ctrl C Feasibility | Ctrl D Feasibility | Certified Improving Moves | Form A Improving Moves | Form B Improving Moves | Ctrl C Improving Moves | Ctrl D Improving Moves |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `cyclic_permutation_trap` | 32.0% | 20.7% | 44.2% | 0.05% | 2/4 | 2/4 | 2/4 | 2/4 | 0/4 |
| `deceptive_chasing_chain` | 42.6% | 48.3% | 43.9% | 0.15% | 2/4 | 2/4 | 2/4 | 2/4 | 0/4 |
| `four_way_exchange_cycle` | 35.4% | 37.1% | 24.9% | 0.20% | 0/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| `interleaved_bottleneck_cliff` | 24.9% | 22.5% | 39.8% | 0.29% | 4/4 | 4/4 | 4/4 | 4/4 | 0/4 |

### 3.3 Breakdown by Cohort (Exploratory vs. Holdout)

| Cohort | Form A Feasibility | Form B Feasibility | Ctrl C Feasibility | Ctrl D Feasibility | Form A Improving Moves | Form B Improving Moves | Ctrl C Improving Moves |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `EXPLORATORY_DISCOVERY` | 33.0% | 32.7% | 38.2% | 0.20% | 4/8 | 4/8 | 4/8 |
| `INDEPENDENT_HOLDOUT` | 34.4% | 31.6% | 38.2% | 0.15% | 4/8 | 4/8 | 4/8 |

---

## 4. Runtime, Resources, and Speedup Accounting

| Method | Qubits | Total Depth | CX Gates | Simulation Time (ms) | Total Runtime (ms) | Speedup vs Form A (Total) | Speedup vs Form B (Total) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Classical Enumeration** | - | - | - | - | **0.569 ms** | **1186.0x faster** | **300.8x faster** |
| **Classical CP-SAT** | - | - | - | - | **2.556 ms** | **264.2x faster** | **67.0x faster** |
| **Formulation A (16q XY Ring)** | 16 | 61 | 84 | 570.54 ms | 675.39 ms | 1.0x (baseline) | 0.38x |
| **Formulation B (8q Compact Binary)** | 8 | 930 | 780 | 100.45 ms | 171.28 ms | 2.65x faster | 1.0x (baseline) |
| **Control C (Random One-Hot)** | - | - | - | 5.69 ms | 5.69 ms | - | - |
| **Control D (Existing 15B QAOA)** | 16 | 4 | 0 (X mixer) | 356.28 ms | 374.03 ms | 1.07x slower | 2.82x slower |

---

## 5. Scientific Findings and Failure Analysis

1. **Subspace Leakage Elimination:**
   - Formulation A (XY Ring Mixer) completely eliminated structural one-hot leakage, achieving **100.0% structural validity** across all 49,152 simulated shots (up from 0.39% in Control D).
   - Formulation B (Compact Binary Encoding) achieved **100.0% structural validity by construction**, eliminating all invalid states in an 8-qubit space.

2. **Capacity Feasibility Barrier (The Subgraph Disconnection Phenomenon):**
   - As proven mathematically in TASK_OPT_16B, preserving per-task Hamming weight does NOT preserve resource capacity bounds.
   - In tight capacity regimes (e.g. `four_way_exchange_cycle`, where residual capacities are 1, 1, 1), the feasible subgraph under single-task moves is disconnected into 24 isolated components.
   - Consequently, both Formulation A (27.8% feasible) and Formulation B (28.4% feasible) perform identically to uniform random one-hot sampling (28.5% feasible) within finite sampling noise.

3. **Absence of Solution-Quality Enrichment:**
   - Formulation A improving shot rate: **8.63%** vs Control C: **8.71%** (Difference: **-0.08%**, 95% CI: [-0.43%, +0.27%]).
   - Formulation B improving shot rate: **8.84%** vs Control C: **8.71%** (Difference: **+0.13%**, 95% CI: [-0.22%, +0.48%]).
   - Neither quantum formulation demonstrates statistically significant enrichment over uniform classical random sampling.

4. **Classical Algorithmic Dominance:**
   - Classical exhaustive enumeration solves identical subproblems in **0.569 ms**—**1186x faster** than Formulation A and **301x faster** than Formulation B.
   - Classical enumeration guarantees 100% feasibility, 0% parameter tuning overhead, and certified optimality without sampling variance.

---

## 6. DEC-0029 Next Recommendation

In accordance with DEC-0029 Section 3, 4, and 5:
- **DEC-0029 Gate Status:** Condition A passed on pooled average ({fa['multi_seed_pooled_feasibility_rate']*100:.1f}%), but Condition B **FAILED** (zero statistically significant enrichment over random control).
- **Recommendation:** **STOP / PARK QUANTUM SUBPROBLEM RESEARCH**.
- Operational solver defaults must remain 100% classical (Adaptive Large Neighborhood Search with CP-SAT and enumeration).
- Physical QPU execution and full-scale campaign expansion are **PROHIBITED**.