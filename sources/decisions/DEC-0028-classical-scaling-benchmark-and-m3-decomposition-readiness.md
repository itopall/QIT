# DEC-0028 — Classical Scaling Benchmark Evidence Review and M3 Decomposition Readiness

- **Status:** `ACCEPTED / CANONICAL_EVIDENCE_RECORDED`
- **Date:** 2026-10-26 (TASK_OPT_13E review of TASK_OPT_13A–13D scaling benchmark)
- **Scope:** Review, verification, metric recalculation, and formal handoff of the classical scaling benchmark comparing OR-Tools CP-SAT and the optimized classical heuristic across 12 candidate instances ($N \in \{10, 25, 50, 100\}$).
- **Repository Base:** `ebc69aee860d9877dcd360ab80406d38dede2b51`
- **Related Documents:**
  - Benchmark Reports: [`reports/task_opt_13d/scaling_benchmark.json`](../../reports/task_opt_13d/scaling_benchmark.json), [`reports/task_opt_13d/scaling_benchmark.md`](../../reports/task_opt_13d/scaling_benchmark.md)
  - Candidate Suite Manifest: [`reports/task_opt_13a/scaling_candidates_manifest.json`](../../reports/task_opt_13a/scaling_candidates_manifest.json)
  - Preceding Decisions: [`DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md`](DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md), [`DEC-0021-m2-milestone-closure.md`](DEC-0021-m2-milestone-closure.md)
  - Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)
  - Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)

---

## 1. Evidence Verification & Integrity Audit

A comprehensive programmatic verification of [`reports/task_opt_13d/scaling_benchmark.json`](../../reports/task_opt_13d/scaling_benchmark.json) and [`reports/task_opt_13a/scaling_candidates_manifest.json`](../../reports/task_opt_13a/scaling_candidates_manifest.json) was conducted during TASK_OPT_13E:

1. **Candidate Instance Digests:** 12 of 12 candidate instance files verified with exact match across manifest recorded digest, in-file `sha256` metadata, and recomputed canonical serialization hash (`status: CANDIDATE_UNSEALED`). Zero digest discrepancies.
2. **Trial Accounting:** Exactly 120 solver trial records ($12\text{ instances} \times 2\text{ solvers} \times 5\text{ repeats} = 120$). Trial indices are unique from 1 to 120. Zero missing, duplicated, or corrupted trials.
3. **CP-SAT Optimality Proof:** 60 of 60 CP-SAT trials terminated with `solver_status == "OPTIMAL"` and achieved `proof_status == "PROVEN_OPTIMAL"`. In every trial, primal objective equaled the dual lower bound (`optimality_gap == 0.0000`).
4. **Independent Validation:** 120 of 120 trials verified by the independent allocation validator (`validator_status == "VALID"`, `is_feasible == True`, `objective_integrity_status == "MATCH"`).
5. **Pairwise Objective Equality:** In 60 out of 60 paired solver evaluations (same instance and repeat), the objective reported by the classical heuristic matched the certified optimum found by CP-SAT bit-for-bit (mean and median gap = 0.0000).
6. **Summary Recalculation:** All 12 instance summaries, aggregates by problem size ($N \in \{10, 25, 50, 100\}$), and aggregates by pressure band (LOW, MED, HIGH) in `scaling_benchmark.json` and `scaling_benchmark.md` were recomputed directly from raw trial records. Discrepancies: **0**.
7. **Resource and Timeout Accounting:** Zero timeouts (40.0s wall ceiling) and zero memory limit violations (2048 MiB address space ceiling). Subprocess peak resident set size remained stable between 135.9 MiB and 146.9 MiB.

---

## 2. Scientific Interpretation & Methodological Distinctions

### 2.1 What CP-SAT Optimality Establishes
CP-SAT uses conflict-driven clause learning (CDCL), integer propagation, cutting planes, and linear relaxations. The `OPTIMAL` status proves mathematically that no feasible allocation exists in the entire combinatorial domain ($4^N$ states) with cost lower than the returned objective. Lossless integer scaling was mathematically verified ($scale = 1$ with zero rounding), ensuring the mathematical proof applies directly to the canonical float objective.

### 2.2 Why Heuristic Objective Equality Does Not Certify Optimality
The classical heuristic is an incomplete local search method. Although it attained 0.0000 gap across all 12 candidate instances, this objective equality is an empirical observation on this specific test distribution. An incomplete heuristic cannot certify that unvisited search subspaces do not contain an improving candidate. Mathematical optimality requires the dual bounds and exhaustive proof supplied by exact solvers like CP-SAT.

### 2.3 Constraint Pressure Crossover Dynamics
A distinct runtime crossover was empirically observed:
- **Low Pressure ($N=100$, 382 variables, large quotas):** The feasible space is vast. The heuristic discovers the optimum via greedy/local moves in 84.5 ms. Conversely, CP-SAT must exhaustively search and prune the broader search tree before certifying that no alternative combination of 382 boolean variables can achieve a lower cost, taking 1221.4 ms.
- **Medium & High Pressure ($N=100$, 383–386 variables, tight quotas):** Feasible states represent a tiny fraction of the combinatorial space ($<5\%$). CP-SAT's boolean constraint propagation and conflict analysis prune the search tree with extreme rapidity, certifying the global optimum in just 14.5–16.2 ms. Meanwhile, the heuristic spends 332–381 ms exploring 1-opt and 2-opt permutations across $O(N^2)$ task pairs. Under tight constraint pressure, **CP-SAT is 20x to 26x faster** than the local search heuristic.

### 2.4 Limitations of the 12-Instance Candidate Suite
The current suite comprises 12 candidate instances with synthetic, uniformly distributed costs. This benign landscape facilitates rapid convergence for greedy multi-start heuristics. The suite remains marked `CANDIDATE_UNSEALED` and must not be considered representative of adversarial, multimodal, or highly constrained industrial scheduling landscapes.

### 2.5 Solver Time vs. Subprocess Wall Time
Pure solver execution runtime (0.6 ms to 1221 ms) was strictly distinguished from process startup and runtime initialization overhead (~480–550 ms). Container and Python VM startup must never be conflated with algorithmic scaling exponents.

### 2.6 Absence of Demonstrated Quantum Advantage
Simulated gate-level quantum algorithms (e.g. QAOA at $p=1$) cannot handle $N \ge 10$ directly due to exponential statevector simulation costs and the verified $\le 16$ logical variable limit. Meanwhile, classical CP-SAT certifies global optima for up to 386 variables in milliseconds. Across all problem scales evaluated in QIT, there is **zero demonstrated quantum advantage**.

---

## 3. Comparison of Next Milestone Research Directions

| Criterion | Direction A: Adversarial Classical Benchmark Design | Direction B: Hybrid Quantum Decomposition Research |
| :--- | :--- | :--- |
| **Objective** | Generate deceptive, adversarial instances (correlated costs, capacity cliffs) that break greedy heuristics and induce $>10\%$ optimality gaps. | Implement a bounded 2-neighborhood subproblem decomposition harness for $N=25$ instances, testing quantum vs classical subproblem solves. |
| **Prerequisites** | Candidate generator extension with correlated cost models; no quantum dependency. | Established classical baseline (satisfied by TASK_OPT_13D); decomposition operator; strict overhead tracking. |
| **Scientific Value** | High classical value; identifies specific structural conditions where heuristics fail and advanced solvers are required. | High hybrid/quantum value; tests the core QIT hypothesis of whether small quantum subproblems can improve large classical solutions. |
| **Feasibility & Bounds** | Immediate; fully bounded; verifiable using existing CP-SAT validator. | Feasible only with strict classical-only control baselines and rigorous accounting of decomposition overhead. |

### Recommendation
**Direction A as a prerequisite, followed immediately by Direction B.**  
Because the classical heuristic achieved a 0.0000 gap on the current unsealed candidate suite, deploying decomposition on these instances would provide no room for quantum or classical subproblem improvement (incumbents are already globally optimal). Designing adversarial instances where classical heuristics plateau in local minima is the necessary scientific prerequisite for testing whether hybrid quantum decomposition can deliver genuine improvement.

---

## 4. Verdict and Canonical Status

The evidence from TASK_OPT_13A–13D is verified as **CONSISTENT, COMPLETE, AND METHODOLOGICALLY RIGOROUS**. Milestone M3 classical scaling baseline is accepted and recorded.
