# Handoff: TASK_OPT_16D — Quantum Research Closure & Classical Optimization Readiness

- **Date:** 2026-10-26
- **Source Task:** `TASK_OPT_16D: QUANTUM RESEARCH CLOSURE`
- **Preceding Tasks:** `TASK_OPT_16A` (Adaptive Classical LNS), `TASK_OPT_16B` (Constraint-Preserving Mixer Feasibility Study), `TASK_OPT_16C` (Constraint-Preserving Quantum Simulation Comparison), `DEC-0029` (Hybrid Decomposition Synthesis)
- **Governing Decisions:** `DEC-0029` (status: closed/parked), `DEC-0030` (Milestone L4 established)
- **Git Baseline:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted worktree preserved)
- **Status:** `REVIEW_ACCEPTED / QUANTUM_BRANCH_CLOSED / MILESTONE_L4_ESTABLISHED`

---

## 1. Summary of Evidence Verification (TASK_OPT_16C)

An independent quantitative audit of the TASK_OPT_16C experimental campaign ([`reports/task_opt_16c/simulation_comparison.json`](../../reports/task_opt_16c/simulation_comparison.json)) confirms:
- **16 Pre-registered Neighborhoods Evaluated:** Spanning 4 adversarial families (`cyclic_permutation_trap`, `deceptive_chasing_chain`, `four_way_exchange_cycle`, `interleaved_bottleneck_cliff`), 3 resource-capacity regimes (tight, moderate, asymmetric), exploratory and holdout cohorts, and balanced 8 improving vs. 8 non-improving moves.
- **Shot Accounting & Multi-Seed Verification:** 1024 shots per trial (4 parameter configs $\times$ 256 shots, $\gamma \in \{0.2, 0.7\}, \beta \in \{0.4, 0.8\}$) evaluated across 3 deterministic seeds ($20261005, 20261006, 20261007$).
  - Formulation A (16q XY Ring Mixer): 49,152 quantum shots.
  - Formulation B (8q Compact Binary X Mixer): 49,152 quantum shots.
  - Control C (Uniform Random One-Hot): 49,152 shots.
  - Control D (TASK_OPT_15B QAOA): 16,384 shots referenced.
  - Total shots evaluated: 163,840 shots. Zero classical repair applied.
- **Structural Validity:**
  - Formulation A: **100.0%** ($49,152 / 49,152$ shots; 0 invalid states).
  - Formulation B: **100.0%** ($49,152 / 49,152$ shots; 100% by bijection).
  - Control C: **100.0%** ($49,152 / 49,152$ shots).
  - Control D: **0.39%** ($64 / 16,384$ shots).
- **Capacity Feasibility (Pooled 3 Seeds with 95% Wilson Score CI):**
  - Formulation A: **32.75%** [32.34%, 33.17%]
  - Formulation B: **32.23%** [31.81%, 32.64%]
  - Control C: **41.74%** [41.30%, 42.18%]
  - Control D: **0.17%** [0.12%, 0.25%]
- **Improving Move Sample Rate (Pooled 3 Seeds):**
  - Formulation A: **0.163%** ($80 / 49,152$ shots)
  - Formulation B: **0.173%** ($85 / 49,152$ shots)
  - Control C: **0.248%** ($122 / 49,152$ shots)
  - Control D: **0.000%** ($0 / 16,384$ shots)
- **DEC-0029 Decision Gate:**
  - Condition A (Feasibility $\ge 50\%$): **FAILED** (Form A: 32.75%, Form B: 32.23%).
  - Condition B (Statistical Solution Quality Enrichment): **FAILED** (Difference in improving shot rate vs Control C is -0.085% for Form A and -0.075% for Form B; strictly non-positive).
  - Gate Verdict: **FAIL_BOTH_GATES_A_AND_B**.

---

## 2. Investigation of Metric Reporting Discrepancy

- **Observation:** The TASK_OPT_16D prompt noted an apparent discrepancy between TASK_OPT_15B's reported QAOA total mean runtime (366.5 ms) and an early draft text figure (458.7 ms) cited in TASK_OPT_16C.
- **Audit Findings:**
  1. In TASK_OPT_15B across the entire 99-subproblem suite, QAOA raw depth-1 total runtime averaged **366.48 ms** (simulation: **348.67 ms**).
  2. For the 16 representative pilot neighborhoods evaluated in TASK_OPT_16C, the exact mean total runtime in the raw 15B data is **374.03 ms** (simulation: **356.28 ms**). Every one of the 16 neighborhood records in `simulation_comparison.json` matches bit-for-bit with `quantum_subproblem_report.json` ($0.0\text{ ms}$ error).
  3. The "458.7 ms" figure was a draft template typo in early markdown draft text prior to dynamic data binding, not an empirical measurement.
  4. The authoritative metrics from the raw JSON files are verified: 366.48 ms (99-instance population) and 374.03 ms (16-instance sample).

---

## 3. Classical Architecture Findings (TASK_OPT_16A)

TASK_OPT_16A evaluated classical large-neighborhood search across all 48 adversarial candidates:
- **Original Heuristic:** Mean gap = **30.34%** (fast at ~2 ms, but trapped in adversarial energy barriers).
- **Fixed $k=4$ LNS:** Mean gap = **20.50%** (Closed **9.84%** gap; 28 moves accepted).
- **Fixed $k=6$ LNS:** Mean gap = **17.93%** (Closed **12.41%** gap; 33 moves accepted). On $N=25$, reduced gap to **6.24%** (closed 24.42%).
- **Adaptive $k \in \{4, 6\}$ LNS:** Mean gap = **20.36%** (Closed **9.99%** gap; 32 moves accepted).
- **Full-Problem OR-Tools CP-SAT:** Certified **0.00% gap** (100% PROVEN_OPTIMAL) on all 48 instances across all scales ($N \in \{10, 25, 50, 100\}$) in mean solver runtime of **9.75 ms** (median 8.90 ms, max 27.82 ms).

**Key Architectural Distinction:**
Fixed $k=6$ LNS strictly outperforms Adaptive $k=4/6$ LNS on both total gap closed (12.41% vs 9.99%) and total accepted improving moves (33 vs 32), with negligible runtime difference (86.2 ms vs 77.7 ms wall time). The adaptive mechanism was hindered by starting at $k=4$, delaying exploration of 6-task combinatorial swaps required to break 4-way exchange cycles.

---

## 4. Milestone Decision & Next Steps

1. **Formal Closure of DEC-0029 Research Branch:**
   Under DEC-0030, the quantum subproblem optimization branch is formally **CLOSED AND PARKED**. No physical QPU execution or expanded shot campaigns are authorized.
2. **Transition to Milestone L4:**
   QIT adopts **Milestone L4: Classical Industrial Optimization & Exact-Heuristic Synergy**:
   - Primary Exact Operational Solver: Google OR-Tools CP-SAT ($N \le 100$).
   - Metaheuristic Default for Large Scales: Fixed $k=6$ Large Neighborhood Search ($N > 200$).
3. **Next Implementation Gate:** `CLASSICAL_OPTIMIZATION_L4_SCOPING_GATE`.
