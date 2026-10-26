# Handoff: TASK_OPT_13E — Scaling Benchmark Evidence Review and M3 Handoff

- **Date:** 2026-10-26
- **Source Task:** `TASK_OPT_13E: SCALING EVIDENCE REVIEW AND M3 HANDOFF`
- **Preceding Tasks:** `TASK_OPT_13A` (Instance Generation), `TASK_OPT_13B` (CP-SAT Solver), `TASK_OPT_13C` (Heuristic Optimization), `TASK_OPT_13D` (Scaling Benchmark)
- **Git Baseline:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted worktree preserved)
- **Status:** `REVIEW_ACCEPTED / EVIDENCE_VERIFIED`

---

## 1. Summary of Evidence Verification

The classical scaling benchmark campaign ([`reports/task_opt_13d/scaling_benchmark.json`](../../reports/task_opt_13d/scaling_benchmark.json) and [`reports/task_opt_13d/scaling_benchmark.md`](../../reports/task_opt_13d/scaling_benchmark.md)) was audited and independently verified:
- **12/12 Candidate Digests:** 100% verified against [`reports/task_opt_13a/scaling_candidates_manifest.json`](../../reports/task_opt_13a/scaling_candidates_manifest.json) (status: `CANDIDATE_UNSEALED`).
- **120/120 Trials Completed:** Zero missing, corrupted, or duplicated trials across 12 instances, 2 solvers, and 5 repeats.
- **60/60 CP-SAT Proofs:** 100% of CP-SAT runs achieved `OPTIMAL` status with zero duality gap against best objective bounds.
- **60/60 Heuristic Feasible:** 100% of classical heuristic runs produced valid feasible allocations with 0 constraint violations.
- **Pairwise Objective Match:** In 60/60 paired runs, the heuristic objective matched the certified CP-SAT optimum bit-for-bit (mean and median gap = 0.0000).
- **Metric Recalculation:** Recomputation of medians, runtimes, ratios, and gap calculations produced 0 discrepancies.
- **Resource Enforcement:** Subprocess execution was bounded by 40.0s wall timeout and 2048 MiB address space limit with zero violations.

---

## 2. Key Scientific Findings

1. **CP-SAT Mathematical Certification:** OR-Tools CP-SAT provides an authoritative classical reference, proving global optimality on up to 386 variables ($N=100$) in milliseconds to 1.2 seconds.
2. **Constraint Pressure Scaling Crossover:** Under tight constraint pressure (HIGH), CP-SAT prunes search spaces rapidly and outperforms the heuristic by **26.4x** at $N=100$ (14.5 ms vs 381.4 ms). In unconstrained spaces (LOW), the heuristic finds optimal solutions in 84.5 ms, while CP-SAT spends 1.22 seconds completing branch-and-bound proofs.
3. **Absence of Quantum Advantage:** Gate-level simulated quantum approaches are constrained to $\le 16$ qubits, while classical exact solvers solve up to 386 variables in milliseconds. There is **zero demonstrated quantum advantage**.
4. **Adversarial Benchmark Need:** Synthetic uniformly generated instances permit greedy heuristics to discover optimal configurations without getting trapped in local minima. Deceptive/adversarial instances are required to expose meaningful heuristic gaps before decomposition can be evaluated.

---

## 3. Recommended Next Task

**Bounded Adversarial Instance Generation and Decomposition Scoping:**
1. Extend the scaling generator to produce structured, adversarial instances (correlated cost matrices, tightly coupled bottleneck resources) that induce $>5\%$ optimality gaps in classical local search.
2. Scope a bounded hybrid decomposition harness ($N=25$ decomposing to 4-task subproblems) that strictly measures neighborhood selection overhead against monolithic classical baselines.

---

## 4. Governing Documents

- Decision Record: [`sources/decisions/DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md`](../decisions/DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md)
- Canonical Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)
- Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)
