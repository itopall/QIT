# DEC-0030 — Quantum Subproblem Research Closure & Classical Optimization Readiness

- **Status:** `ACCEPTED / CANONICAL_DECISION_RECORDED`
- **Date:** 2026-10-26 (TASK_OPT_16D Quantum Research Closure)
- **Scope:** Formal evaluation and disposition of the DEC-0029 quantum subproblem research branch following empirical results from TASK_OPT_16A through TASK_OPT_16C; mathematical closure of constraint-preserving quantum formulations; architecture decision prioritizing classical exact and LNS optimization.
- **Repository Base:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted modifications preserved)
- **Related Documents:**
  - Governing Decision: [`DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md`](DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md)
  - Preceding Decisions: [`DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md`](DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md), [`DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md`](DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md)
  - Adaptive LNS Report: [`reports/task_opt_16a/adaptive_lns_benchmark.json`](../../reports/task_opt_16a/adaptive_lns_benchmark.json), [`reports/task_opt_16a/adaptive_lns_benchmark.md`](../../reports/task_opt_16a/adaptive_lns_benchmark.md)
  - Mixer Feasibility Study: [`reports/task_opt_16b/analytical_checks.json`](../../reports/task_opt_16b/analytical_checks.json), [`reports/task_opt_16b/mixer_feasibility_study.md`](../../reports/task_opt_16b/mixer_feasibility_study.md)
  - Simulation Comparison Report: [`reports/task_opt_16c/simulation_comparison.json`](../../reports/task_opt_16c/simulation_comparison.json), [`reports/task_opt_16c/simulation_comparison.md`](../../reports/task_opt_16c/simulation_comparison.md)
  - Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)
  - Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)

---

## 1. Context and Audit of TASK_OPT_16C Evidence

In accordance with DEC-0029 Section 3 and 4, a strict gate barrier was established requiring that any further quantum subproblem research or physical QPU execution must demonstrate:
- **Condition A:** Sample feasibility rate $P_{\text{feas}} \ge 50\%$.
- **Condition B:** Improving proposal rate strictly exceeding matched classical random controls with statistical significance.

TASK_OPT_16C implemented and evaluated two constraint-preserving formulations against matched classical random controls across 16 representative 4-task neighborhoods (spanning 4 adversarial families, 3 capacity regimes, exploratory and holdout cohorts, with 8 certified improving and 8 non-improving neighborhoods) evaluated across 3 deterministic seeds ($20261005, 20261006, 20261007$):

1. **Formulation A (16-Qubit One-Hot with Per-Task XY Ring Mixer):**
   - Structural one-hot validity: **100.0%** ($49,152 / 49,152$ shots).
   - Full capacity feasibility: **32.75%** (95% Wilson Score CI: $[32.34\%, 33.17\%]$).
   - Improving move sampling rate: **0.163%** ($80 / 49,152$ shots).
   - Condition A ($P_{\text{feas}} \ge 50\%$): **FAILED** ($32.75\% < 50.0\%$).
   - Condition B (Enrichment vs Control C): **FAILED** (Risk difference vs Control C: $-0.085\%$, 95% CI: $[-0.143\%, -0.029\%]$).

2. **Formulation B (8-Qubit Compact Binary with Transverse X Mixer):**
   - Structural validity: **100.0%** by construction (bijective mapping of $2^8 = 256$ basis states to 256 assignments).
   - Full capacity feasibility: **32.23%** (95% Wilson Score CI: $[31.81\%, 32.64\%]$).
   - Improving move sampling rate: **0.173%** ($85 / 49,152$ shots).
   - Condition A ($P_{\text{feas}} \ge 50\%$): **FAILED** ($32.23\% < 50.0\%$).
   - Condition B (Enrichment vs Control C): **FAILED** (Risk difference vs Control C: $-0.075\%$, 95% CI: $[-0.134\%, -0.018\%]$).

3. **Control C (Matched Uniform Random One-Hot Assignments):**
   - Structural validity: **100.0%**.
   - Full capacity feasibility: **41.74%** (95% Wilson Score CI: $[41.30\%, 42.18\%]$).
   - Improving move sampling rate: **0.248%** ($122 / 49,152$ shots).
   - Control C sampled feasible and improving moves at a strictly higher rate than both quantum formulations.

4. **Control D (Existing 16-Qubit X-Mixer QAOA from TASK_OPT_15B):**
   - Structural validity: **0.39%** ($64 / 16,384$ shots).
   - Full capacity feasibility: **0.17%** ($28 / 16,384$ shots; 95% CI: $[0.12\%, 0.25\%]$).
   - Improving moves found: **0/16**.

5. **Classical References (Exhaustive Enumeration & CP-SAT):**
   - Exhaustive enumeration mean runtime: **0.569 ms** (**1,186x faster** than Formulation A, **301x faster** than Formulation B).
   - Full-problem CP-SAT: certifies **0.00% gap** (100% PROVEN_OPTIMAL) on all 48 adversarial instances in mean solver runtime of **9.75 ms** (TASK_OPT_14B).

---

## 2. Technical Audit of Metric Reporting Discrepancy

An apparent runtime difference between TASK_OPT_15B's reported QAOA total mean runtime (**366.5 ms**) and an early draft text figure (**458.7 ms**) cited in TASK_OPT_16C was investigated:
- **Verified Fact 1:** Across the entire 99-subproblem suite in TASK_OPT_15B, QAOA raw depth-1 total runtime averaged **366.48 ms** (simulation: **348.67 ms**).
- **Verified Fact 2:** For the specific 16 pilot neighborhoods evaluated in TASK_OPT_16C, the exact mean total runtime recorded in the raw TASK_OPT_15B dataset is **374.03 ms** (simulation: **356.28 ms**). All 16 records in `simulation_comparison.json` match bit-for-bit with the raw 15B records.
- **Verified Fact 3:** The "458.7 ms" figure was a draft template typo in static markdown draft text prior to dynamic data binding, not an empirical measurement.
- **Epistemic Resolution:** Authoritative metrics are strictly derived from the immutable raw JSON evidence: 366.48 ms (99-instance population) and 374.03 ms (16-instance pilot sample). No unsupported metrics are adopted.

---

## 3. Scientific Findings & Physical Mechanism of Failure

1. **Subspace Leakage vs. Capacity Infeasibility:**
   Eliminating one-hot structural leakage (via per-task XY mixers or compact binary encoding) successfully removes the 99.6% invalid state penalty. However, it does not solve capacity infeasibility. Under tight capacity constraints, the feasible subspace is fragmented. For single-task excitation-preserving mixers, transitioning between feasible permutations requires traversing infeasible intermediate states.

2. **Absence of Optimization Signal:**
   At depth $p=1$, phase separation under soft penalties does not concentrate amplitude into capacity-feasible or cost-improving states. Uniform random classical sampling across the one-hot space achieves higher feasible and improving rates than QAOA, because QAOA phase rotations slightly disperse the wavepacket toward unpenalized boundary states.

3. **Scope and Limits of the Negative Result:**
   This empirical result conclusively disproves the hypothesis that depth-1 XY-mixer or compact binary QAOA outperforms classical random sampling on small combinatorial subproblems. It does **not** establish a general mathematical impossibility for higher depths ($p \ge 2$), multi-task exchange mixers, or fault-tolerant quantum algorithms, but establishes that NISQ-compatible subproblem QAOA cannot compete with classical subproblem routines.

---

## 4. Classical Architecture Decision (TASK_OPT_16A Synthesis)

TASK_OPT_16A evaluated classical large-neighborhood search across all 48 adversarial instances with 7,200 subproblem evaluations:
- **Original Heuristic:** Mean gap = **30.34%**.
- **Fixed $k=4$ LNS:** Mean gap = **20.50%** (Closed **9.84%** gap; 28 moves accepted).
- **Fixed $k=6$ LNS:** Mean gap = **17.93%** (Closed **12.41%** gap; 33 moves accepted).
- **Adaptive $k \in \{4, 6\}$ LNS:** Mean gap = **20.36%** (Closed **9.99%** gap; 32 moves accepted).
- **Full-Problem CP-SAT:** Mean gap = **0.00%** (**100% PROVEN_OPTIMAL**, 9.75 ms mean runtime).

**Key Architectural Distinction:**
Fixed $k=6$ LNS strictly outperforms Adaptive $k \in \{4, 6\}$ LNS on both total gap closed (12.41% vs 9.99%) and total accepted improving moves (33 vs 32), with negligible runtime difference (86.2 ms vs 77.7 ms wall time). The adaptive mechanism was hindered by starting at $k=4$, delaying exploration of 6-task combinatorial swaps required to break 4-way exchange cycles.

---

## 5. Formal Milestone Decision & Operational Mandate

1. **Formal Closure of DEC-0029 Quantum Subproblem Branch:**
   Both DEC-0029 conditions have **FAILED**. The quantum subproblem optimization research branch is formally **CLOSED AND PARKED**.
   - No physical QPU execution is authorized.
   - No expanded quantum shot simulation campaigns are authorized.
   - Quantum subproblem solvers shall remain disabled by default in operational solvers.

2. **Adoption of Classical Optimization Milestone (Milestone L4):**
   QIT shall transition to **Milestone L4: Classical Industrial Optimization & Exact-Heuristic Synergy**.
   - **Operational Default:** Google OR-Tools CP-SAT is confirmed as the gold-standard exact solver for instances up to $N \le 100$ tasks, providing provable global optimality in milliseconds.
   - **Metaheuristic Default:** Fixed $k=6$ Large Neighborhood Search (with CP-SAT subproblem solving) is selected as the canonical decomposition metaheuristic for large-scale instances beyond pure exact horizons ($N > 200$).
   - **Research Boundary:** Quantum simulation is preserved solely as an offline reference benchmark, strictly separated from production workflows.
