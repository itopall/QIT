# DEC-0031 — CP-SAT Default Solver Selection & Product Readiness

- **Status:** `ACCEPTED / CANONICAL_DECISION_RECORDED`
- **Date:** 2026-10-26 (TASK_OPT_17C Classical Solver Decision & Product Readiness)
- **Scope:** Formal adoption of Google OR-Tools CP-SAT as the evidence-supported recommended default solver for the canonical constrained resource allocation model across $N \le 1000$; empirical justification for why bounded local heuristics and large-neighborhood search (LNS) are not preferred in this regime; explicit disclosure of generalization boundaries, no demonstrated quantum advantage, and lack of full production readiness; audit of existing product architectural gaps; and specification of the next bounded implementation milestone.
- **Repository Base:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted modifications preserved)
- **Related Documents:**
  - Governing Decisions: [`DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md`](DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md), [`DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md`](DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md), [`DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md`](DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md)
  - Scaling Readiness Report: [`reports/task_opt_17a/scaling_readiness.json`](../../reports/task_opt_17a/scaling_readiness.json), [`reports/task_opt_17a/scaling_readiness.md`](../../reports/task_opt_17a/scaling_readiness.md)
  - Guarded Scaling Benchmark: [`reports/task_opt_17b/scaling_benchmark.json`](../../reports/task_opt_17b/scaling_benchmark.json), [`reports/task_opt_17b/scaling_benchmark.md`](../../reports/task_opt_17b/scaling_benchmark.md)
  - Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)
  - Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)

---

## 1. Context and Audit of Benchmark Evidence

TASK_OPT_17B evaluated 64 solver trials across 16 deterministic instances spanning 4 adversarial problem families (`cyclic_permutation_trap`, `deceptive_chasing_chain`, `four_way_exchange_cycle`, `interleaved_bottleneck_cliff`) across four problem scales ($N \in \{100, 200, 500, 1000\}$) with deterministic seed `20261201`:

1. **Independent Instance Verification:** Exactly 16 unique instances generated under guarded resource limits. Generator fast-path successfully bypassed the $O(N^4)$ dynamic-programming state counter for $N \ge 200$, relying on verified linear-time witness validation (`construct_feasibility_witness`).
2. **Deterministic Solver Trial Accounting:** Exactly 64 trials completed (16 instances $\times$ 4 solvers: `full_problem_cp_sat`, `budget_limited_classical_heuristic`, `fixed_k6_lns`, `adaptive_k4_6_lns`).
3. **16/16 CP-SAT OPTIMAL Statuses:** Full-problem CP-SAT achieved status `OPTIMAL` on 100% (16/16) of trials.
4. **Certified Objective/Bound Agreement:** Dual bound gap was certified at 0.00% across all 16 CP-SAT runs (max $|objective - certified\_bound| = 0.0$).
5. **Independent Feasibility Validation:** 100% of candidate solutions (64/64 trials across all 4 solvers) passed independent oracle verification (`check_schedule` / `validate_resource_allocation`) with zero constraint violations.
6. **$N=1000$ End-to-End Runtime:** Across all 4 adversarial families at $N=1000$, CP-SAT required a mean end-to-end wall-clock time of **263.01 ms** (mean solver runtime of **204.55 ms**; individual end-to-end times: 189.26 ms, 335.24 ms, 237.59 ms, 289.95 ms).
7. **Resource Limits & Memory Ceiling:** All trials completed within the 30.0 s per-trial timeout. Peak resident set size (RSS) reached **1152.54 MB**, safely below the 2048.0 MB kernel/supervisor ceiling (`resource_gate.passed = True`). Total campaign wall-clock time was **29.26 s**.
8. **Heuristic Budget Protection:** The 10,000 pair-evaluation limit per restart successfully prevented quadratic stalls on large scales, terminating with `pair_evaluation_budget_exhausted` on all 12 trials where $N \in \{200, 500, 1000\}$ while keeping runtimes below 2.2 s.

---

## 2. Decision: CP-SAT as Recommended Default Solver Candidate

Based on the verified empirical evidence:
- **Decision:** Google OR-Tools CP-SAT is established as the **recommended default solver candidate** for the canonical constrained resource allocation model on instances up to $N \le 1000$.
- **Scope of Recommendation:** The recommendation applies specifically to the tested constrained resource allocation family ($N$ tasks, $|R|$ resources, capacities $C_r$, optional DROP penalties, task eligibility, and linear cost matrices).

---

## 3. Justification: Why Bounded Heuristic and LNS are Not Preferred

The empirical data from TASK_OPT_16A, 17A, and 17B conclusively demonstrates that local heuristics and metaheuristic Large Neighborhood Search (LNS) are strictly dominated by full-problem CP-SAT for $N \le 1000$:

1. **Solution Quality Failure of Local Search:**
   - On adversarial instances, the classical multi-start local search heuristic suffers severe trapping in local optima. At $N=100$, mean optimality gap is **31.64%**; at $N=200$, **43.91%**; at $N=500$, **43.01%**; and at $N=1000$, **85.16%** (peaking at **186.6%** on `deceptive_chasing_chain`).
   - LNS with $k \in \{4, 6\}$ subproblems provides negligible improvement on large scales (closing $<0.8\%$ of the gap at $N=1000$) because random $k$-neighborhood extraction has vanishing probability $O((k/N)^3)$ of capturing non-local cyclic dependency structures.
2. **Runtime Inversion:**
   - At $N=1000$, CP-SAT solves the full combinatorial problem to proven optimality in **204.5 ms** (mean solver time) and **263.0 ms** (mean end-to-end time).
   - The bounded classical heuristic requires **2194.6 ms** (~10x slower than CP-SAT) while producing an 85.16% suboptimal solution.
   - Fixed $k=6$ LNS takes **234.0 ms** end-to-end and Adaptive LNS takes **214.3 ms** end-to-end, both comparable to or slightly slower than full-problem CP-SAT, while leaving $\approx 84.5\%$ gaps.
3. **Absence of Dual Bounds in Heuristics:**
   - Neither the classical heuristic nor LNS produces a dual objective bound; they cannot verify whether a solution is optimal or how far it deviates from mathematical optimality.

---

## 4. Limits of Generalization

The empirical superiority of CP-SAT is demonstrated under specific experimental conditions and must not be over-generalized:
1. **Model Topology:** Evaluated on bipartite matching resource allocation with capacity constraints, DROP options, and additive linear objectives. It does NOT automatically generalize to scheduling with release times, precedence graphs, machine calendars, sequence-dependent setup times, or quadratic/non-linear objectives.
2. **Instance Scale Boundary ($N \le 1000$):** Verified up to $N=1000$ tasks (4,000 boolean variables, 1,003 constraints). Behavior beyond $N > 1000$ or on instances with hundreds of non-linear resources remains unverified.
3. **Single-Worker Baseline:** Tested under single-worker deterministic execution (`num_workers=1`). Multi-threaded CP-SAT performance and search non-determinism have not been characterized.

---

## 5. Explicit Disclaimers

1. **No Demonstrated Quantum Advantage (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`):**
   Across the entire research program (M1, M2, M3, and TASK_OPT_08 through 17B), quantum methods (QAOA, XY-mixers, compact binary encodings) have produced zero evidence of quantum speedup, solution quality advantage, or scaling superiority over classical solvers on these combinatorial optimization problems.
2. **No Claim of Production Readiness:**
   Establishing CP-SAT as the recommended default solver candidate does NOT constitute a certification of end-to-end product readiness. As detailed in Section 7, significant architectural gaps exist in the current product integration.

---

## 6. Retention of Optional Research Solvers

Optional research solvers (such as `exact_reference` exhaustive enumeration, `classical_heuristic`, `quantum_local` simulator, and random controls) shall remain available in the codebase for benchmarking, testing, and exploratory research:
- Operational default settings shall route to CP-SAT for supported problem models without altering existing research or legacy benchmark baselines.
- Research modules must remain cleanly isolated from the operational user workflow.

---

## 7. Product Readiness Gap Analysis

An inspection of the repository codebase reveals seven concrete architectural gaps before CP-SAT can be considered operationally ready:

1. **Solver Selection & Configuration (`qit_solver/registry.py:61-71`, `selector.py:50-86`, `cli.py:49-83`):**
   - *Evidence:* `create_default_registry()` defaults `include_cp_sat=False`. `select_solver()` only chooses between `exact_reference` and `classical_heuristic`. CLI `solve` exposes flags for quantum parameters but zero flags for CP-SAT (`--cp-sat-time-limit`, `--cp-sat-workers`, `--cp-sat-seed`).
   - *Severity:* HIGH.
2. **Input Schema & API Validation (`qit_solver/api.py:572-578, 1089, 1109`):**
   - *Evidence:* `/v1/solve` rejects unrecognized envelope keys; CP-SAT configuration cannot be passed via the HTTP API.
   - *Severity:* MEDIUM.
3. **Infeasible, Timeout & Error Handling (`qit_solver/service.py:539-551`, `cp_sat.py:353-385`):**
   - *Evidence:* On CP-SAT timeout (`UNKNOWN` status), an empty assignment is emitted, causing `validate_and_record_candidate` to fail validation. `service.py:541` then raises `SolutionValidationError` instead of reporting a timeout, masking an operational search cutoff as candidate corruption.
   - *Severity:* HIGH.
4. **Objective & Certified-Bound Reporting (`qit_solver/optimality.py:73-80, 128-132`, `benchmark.py:448-454`, `http_worker.py:34-39`):**
   - *Evidence:* `_mint_exact_execution_proof` and `proof_status` strictly reject any solver other than `exact_reference`. CP-SAT `OPTIMAL` results are downgraded to `VALIDATED_FEASIBLE_HEURISTIC`, stripping certified dual bounds.
   - *Severity:* HIGH.
5. **End-to-End Integration Tests (`tests/`):**
   - *Evidence:* Zero tests exist for CP-SAT in `test_api.py`, `test_api_evidence.py`, `test_mvp06_json_web.py`, `test_web.py`, or CLI test fixtures.
   - *Severity:* HIGH.
6. **Observability & Resource Telemetry (`qit_solver/cp_sat.py:194-198`, `http_execution.py:82-145`):**
   - *Evidence:* Memory limits are not passed to CP-SAT solver parameters; high-resolution telemetry from TASK_OPT_17B (`solver_only_time_seconds`, `peak_rss_mb`) is omitted from production API responses.
   - *Severity:* MEDIUM.
7. **User-Facing Results & UI Integration (`qit_solver/web/index.html:94, 104`, `web/app.js:6`, `web/json_solve.js:8`):**
   - *Evidence:* CP-SAT is completely absent from web UI dropdown selectors, labels, and comparison tables.
   - *Severity:* MEDIUM.

---

## 8. Next Implementation Milestone

The next implementation task shall be:
- **Task Identifier:** `TASK_OPT_18A: CP-SAT OPERATIONAL PIPELINE INTEGRATION & VERIFICATION`
- **Objective:** Deliver a working, end-to-end testable CP-SAT integration that resolves gaps in solver selection, configuration, timeout handling, certified-bound reporting, and CLI/API interfaces.
- **Priority:** Prioritize delivering an end-to-end working operational workflow over further scaling research.
