# Handoff: TASK_OPT_11 — M3 Scaling Benchmark Evidence Review and Handoff

- **Date:** 2026-10-26
- **Source Task:** `TASK_OPT_11: M3 EVIDENCE REVIEW AND HANDOFF`
- **Preceding Task:** `TASK_OPT_10: CANONICAL SCALING BENCHMARK EXECUTION`
- **Git Baseline:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted worktree preserved)
- **Status:** `REVIEW_ACCEPTED / EVIDENCE_FROZEN`

---

## 1. Summary of Completed Review

The multi-solver scaling benchmark campaign ([`reports/task_opt_10/scaling_benchmark.json`](../../reports/task_opt_10/scaling_benchmark.json)) was audited and verified:
- 150/150 trials verified across 5 sealed instances (`sources/QIT_M2_INSTANCES.json`) and 6 solver modes.
- Exact budget equality confirmed: 100% of stochastic runs executed with `actual_total_shots == 1024` and `budget_match_status == "MATCH"`.
- Independent validation: 100% of returned candidates verified by the independent allocation validator (`validator_status == "VALID"`).
- Metric recalculation: 30/30 summary entries and the markdown table in `scaling_benchmark.md` were recomputed directly from raw trial records with 0 discrepancies.
- Provenance separation: Raw quantum and classical repaired results were strictly tracked; classical repair candidates were never attributed to quantum state preparation.

---

## 2. Key Scientific Findings

1. **No Demonstrated Quantum Advantage:** In ideal local statevector simulation ($p=1$, 12–16 qubits), QAOA exhibited no advantage over uniform Bernoulli random sampling in feasible density or solution quality.
2. **Repair Dominance:** The 100% success rate and zero optimality gap of repaired QAOA was replicated identically by uniform random sampling with identical repair (`random_repaired`), proving that solution quality is driven by the classical repair operator.
3. **Classical Heuristic Performance:** Deterministic classical greedy heuristic found optimal solutions (0.0% gap) across all 5 evaluation instances in $\sim 0.0021\text{ s}$ ($\sim 65\times$ faster than raw QAOA, $\sim 120\times$ faster than repaired QAOA).

---

## 3. Recommended Next Milestone

Prioritize practical resource-allocation scalability:
- Problem scales: $N \in \{10, 25, 50, 100\}$ tasks ($40$ to $400$ variables).
- Classical optimization suite: CP-SAT, exact MIP, deterministic greedy, and randomized local search.
- Metrics: Feasibility, optimality gap to certified lower bounds, runtime, and memory consumption.
- Quantum isolation: Quantum simulation experiments remain in an isolated exploratory track bounded to $\le 16$ qubits.

---

## 4. Governing Documents
- Decision: [`sources/decisions/DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md`](../decisions/DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md)
- Canonical State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)
- Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)
