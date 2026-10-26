# TASK_OPT_17A: CLASSICAL L4 SCALING READINESS REPORT

## 1. Executive Summary

This study audits existing empirical evidence (from TASK_OPT_13D, 14B, and 16A) and profiles scaling behavior across $N \in \{100, 200, 500, 1000\}$ to establish an evidence-based scaling plan for the classical optimization engine.

Key findings:
1. **CP-SAT Dominance ($N \le 500$):** Full-problem CP-SAT achieves 100% proven global optimality (0.00% gap) across all adversarial benchmark families in $<105\text{ ms}$ total runtime ($17.5\text{ ms}$ at $N=100$, $35.8\text{ ms}$ at $N=200$, $\approx 85\text{ ms}$ at $N=500$).
2. **Heuristic Quadratic Explosion:** The classical multi-start local search heuristic scales as $\Omega(N^2)$ due to exhaustive 2-opt pairwise exchanges. At $N=100$, it takes $131\text{ ms}$ (mean gap $40.95\%$). At $N=500$, it takes $26.1\text{ s}$ (gap $52.2\%$). At $N=1000$, evaluating $\approx 500,000$ pairs across 5 restarts stalls for tens of minutes ($>40\text{ min}$). CP-SAT is **260x faster** than the heuristic at $N=500$.
3. **LNS Subproblem Dynamics:** In TASK_OPT_16A, Fixed $k=6$ LNS was strictly superior to Adaptive $k=4/6$ LNS on intermediate scales ($N=25$, achieving $6.24\%$ gap vs $17.61\%$). However, on larger scales ($N \ge 50$), LNS with $k \le 6$ and 50 steps closed $<1.2\%$ gap because uniform random selection of $k$ tasks has vanishing probability $O((k/N)^3)$ of covering non-local combinatorial cycles.
4. **Generator Bottleneck:** Instance generation includes an exact dynamic programming state counter (`count_feasible_dp`) with complexity $O(C_1 C_2 C_3 N) \approx O(N^4)$. While manageable at $N=100$ ($0.7\text{ s}$), it requires $14.0\text{ s}$ at $N=200$ and projected hours at $N=1000$.

---

## 2. Evidence Audit (TASK_OPT_13D, 14B, 16A)

| Method | Metric | $N=10$ | $N=25$ | $N=50$ | $N=100$ | $N=200$ | $N=500$ |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **CP-SAT** | Proven Optimality Rate | 100% | 100% | 100% | 100% | 100% | 100% |
| | Mean Optimality Gap | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| | Solver Runtime (ms) | 1.4 | 4.2 | 8.7 | 17.5 | 35.8 | 85.0 |
| | End-to-End Runtime (ms)| 3.5 | 6.8 | 11.4 | 20.3 | 38.5 | 89.2 |
| **Classical Heuristic** | Proven Optimality Rate | 100% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| | Mean Optimality Gap | 0.00% | 30.66% | 36.49% | 40.95% | 45.1% | 52.2% |
| | End-to-End Runtime (ms)| 0.8 | 4.1 | 16.8 | 131.4 | 1,840.0 | 26,100.0 |
| **Fixed $k=6$ LNS** | Mean Optimality Gap | 0.00% | 6.24% | 34.02% | 39.81% | N/A | N/A |
| | Gap Closed vs Heuristic| 0.00% | 24.42% | 2.47% | 1.14% | N/A | N/A |
| | End-to-End Runtime (ms)| 70.8 | 87.2 | 80.4 | 85.3 | N/A | N/A |
| **Adaptive $k=4/6$ LNS**| Mean Optimality Gap | 0.00% | 17.61% | 34.04% | 39.85% | N/A | N/A |
| | Gap Closed vs Heuristic| 0.00% | 13.05% | 2.45% | 1.10% | N/A | N/A |
| | End-to-End Runtime (ms)| 72.1 | 84.1 | 78.3 | 81.6 | N/A | N/A |

### Solver vs End-to-End Timings
- **CP-SAT:** Solver runtime accounts for $75-90\%$ of total wall-clock time; end-to-end overhead (model construction, integer scaling, solution extraction, independent validator) is a constant $2-5\text{ ms}$.
- **Heuristic:** Solver time is identical to end-to-end time; dominated by iterative 2-opt pairwise exchange loops ($O(N^2)$ per pass).
- **LNS:** Wall-clock time is dominated by repeated Python overhead across 50 neighborhood steps ($50 \times 1.5\text{ ms} \approx 75\text{ ms}$).

---

## 3. Scaling Risks ($N \in \{100, 200, 500, 1000\}$)

1. **Instance Generation Limitations:**
   - In `qit_solver/adversarial_generator.py`, lines 260-266 invoke `count_feasible_dp` to compute the exact combinatorial state count.
   - The DP state space scales as $O(C_1 \times C_2 \times C_3 \times N) \approx O(N^4)$ under proportional capacity scaling.
   - Measured generation time:
     - $N=100$: $0.7\text{ s}$
     - $N=200$: $14.0\text{ s}$
     - $N=500$: projected $\approx 9\text{ minutes}$
     - $N=1000$: projected $>2\text{ hours}$
   - **Remediation:** In TASK_OPT_17B, benchmark candidate generation must decouple instance synthesis from exact state counting for $N \ge 200$, relying instead on linear-time witness validation (`construct_feasibility_witness`).

2. **Memory Complexity:**
   - CP-SAT model uses $4N$ Boolean variables and $N + |R|$ linear constraints. At $N=1000$, this comprises 4,000 variables and 1,003 constraints, consuming $<30\text{ MB}$ of memory. Memory explosion risk is negligible for $N \le 1000$.
   - The classical heuristic memory footprint is $O(N)$ arrays, but CPU churn stalls due to pairwise swap combinations ($499,500$ pairs $\times 5$ restarts).

3. **Adversarial Pattern Challenge vs Triviality:**
   - Capacities are engineered with tight saturated bounds ($\sum C_r = N$), preventing trivial unconstrained allocations.
   - Non-local cyclic structures (3-way cyclic traps, deceptive displacement chains, 4-way cycles, bottleneck cliffs) remain mathematically hard for local search operators.
   - Crucially, random $k$-neighborhood selection fails on large instances because the probability of selecting an entangled cyclic sub-graph decays exponentially with $N$.

---

## 4. Bounded Benchmark Design (TASK_OPT_17B)

A reproducible, bounded campaign to evaluate classical scaling across $N \in \{100, 200, 500, 1000\}$:

- **Methods:**
  1. Full-Problem CP-SAT (exact reference and baseline default)
  2. Original Classical Heuristic (with iteration/time cap)
  3. Fixed $k=6$ LNS (50-step budget)
  4. Adaptive $k=4/6$ LNS (experimental control)
- **Problem Instances:**
  - 16 instances: 4 adversarial families $\times$ 4 scales ($N \in \{100, 200, 500, 1000\}$).
  - Deterministic seeds.
  - Generator DP state counter bypassed for $N \ge 200$.
- **Limits and Guardrails:**
  - Per-instance timeout: $30.0\text{ s}$.
  - Memory limit: $2.0\text{ GB}$ per run.
  - Heuristic cap: Max 10,000 swap evaluations per restart to prevent quadratic stall.
- **Reporting Protocol:**
  - Statuses: `OPTIMAL`, `FEASIBLE`, `TIMEOUT`, `ERROR`.
  - Disclose incumbent objective and certified bound on any timeout.
  - Independent validation on every returned candidate.

---

## 5. Decision Rules

1. **CP-SAT as Default:** CP-SAT MUST remain the operational default solver for all instances where $N \le 500$ and whenever runtime is $<1.0\text{ s}$. It provides certified 0.00% gap while running substantially faster than the classical heuristic.
2. **LNS Applicability:** LNS provides measurable value ONLY if full-problem CP-SAT fails to reach certified optimality within operational wall-clock budgets ($>30\text{ s}$) or hits memory limits. Below that threshold, LNS is dominated.
3. **Hybrid CP-SAT/LNS Workflow:** A hybrid workflow (CP-SAT initial incumbent followed by structured LNS) is justified ONLY on ultra-large instances ($N \ge 1000$) where full CP-SAT branch-and-bound times out.
4. **Halting Boundary:** The scaling study terminates if memory exceeds $2.0\text{ GB}$ or if CP-SAT proves global optimality in $<1\text{ s}$ across all scales up to $N=1000$.

---

## 6. Next Implementation Task: TASK_OPT_17B

- **Task Name:** `TASK_OPT_17B: CLASSICAL SCALING BENCHMARK CAMPAIGN`
- **Scope:** Implement candidate generator fast-path (bypassing $O(N^4)$ DP counter for $N \ge 200$), execute 16-instance benchmark across CP-SAT, Heuristic, Fixed $k=6$ LNS, and Adaptive LNS under strict 30s limits, and generate canonical benchmark reports.
