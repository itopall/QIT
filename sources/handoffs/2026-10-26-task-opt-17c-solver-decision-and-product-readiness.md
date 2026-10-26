# Handoff: TASK_OPT_17C — Classical Solver Decision & Product Readiness

- **Date:** 2026-10-26
- **Source Task:** `TASK_OPT_17C: CLASSICAL SOLVER DECISION & PRODUCT READINESS`
- **Preceding Tasks:** `TASK_OPT_17A` (Scaling Readiness Report), `TASK_OPT_17B` (Guarded Scaling Benchmark Campaign), `DEC-0030` (Quantum Research Closure)
- **Governing Decisions:** `DEC-0030` (Quantum branch closed/parked), `DEC-0031` (CP-SAT default solver candidate & product readiness audit)
- **Git Baseline:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted worktree preserved)
- **Status:** `REVIEW_ACCEPTED / DECISION_RECORDED / PRODUCT_GAPS_IDENTIFIED`

---

## 1. Summary of Benchmark Audit (TASK_OPT_17B)

An independent audit of the guarded scaling benchmark campaign (`reports/task_opt_17b/scaling_benchmark.json` and `.md`) confirms all criteria without discrepancy:
- **16 Deterministic Instances:** 4 adversarial families (`cyclic_permutation_trap`, `deceptive_chasing_chain`, `four_way_exchange_cycle`, `interleaved_bottleneck_cliff`) across 4 scales ($N \in \{100, 200, 500, 1000\}$), seed `20261201`.
- **64 Solver Trials:** 16 instances $\times$ 4 solvers (`full_problem_cp_sat`, `budget_limited_classical_heuristic`, `fixed_k6_lns`, `adaptive_k4_6_lns`).
- **16/16 CP-SAT OPTIMAL Statuses:** CP-SAT reached status `OPTIMAL` on 100% of runs.
- **Certified Objective/Bound Agreement:** Dual bound gap was 0.00% across all 16 CP-SAT runs (max $|objective - certified\_bound| = 0.0$).
- **Independent Feasibility Validation:** 64/64 trials passed independent oracle validation (`is_feasible == True`).
- **$N=1000$ Mean End-to-End Time of 263 ms:** CP-SAT mean solver runtime was **204.55 ms**; mean end-to-end runtime was **263.01 ms** (189.26 ms, 335.24 ms, 237.59 ms, 289.95 ms).
- **Resource Limits & Memory Ceiling:** Peak resident memory was **1152.54 MB** (ceiling: 2048.0 MB); per-trial timeout: 30.0 s; total campaign duration: 29.26 s (`resource_gate.passed = True`).
- **Generator Fast-Path & Heuristic Budget:** Fast-path bypassed the $O(N^4)$ DP state counter for $N \ge 200$; heuristic 10,000 pair-evaluation budget triggered on all 12 trials where $N \ge 200$ (`pair_evaluation_budget_exhausted`), eliminating runaway CPU stalls while demonstrating solution degradation (mean gap 85.16% at $N=1000$).

---

## 2. Canonical Decision Record (DEC-0031)

1. **Recommended Default Solver:** Google OR-Tools CP-SAT is formally established as the recommended default solver candidate for the canonical constrained resource allocation model on instances up to $N \le 1000$.
2. **Dominance Over Heuristic and LNS:** Full-problem CP-SAT is strictly superior in both solution quality (0.00% gap vs 85.16% for heuristic and 84.5% for LNS at $N=1000$) and runtime (204.5 ms solver time vs 2194.6 ms for heuristic and 121–141 ms for LNS without optimality proof).
3. **Generalization Limits:** Recommendation applies strictly to the tested bipartite constrained resource allocation topology. It does NOT automatically extend to scheduling with release times, precedence, or machine calendars.
4. **Explicit Disclaimers:**
   - **No Demonstrated Quantum Advantage (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**: Quantum techniques have shown zero advantage across all benchmarks.
   - **No Claim of Production Readiness (`NO_PRODUCTION_READINESS_CLAIM`)**: Architectural integration gaps remain before production deployment.
5. **Research Solvers Retained:** `exact_reference`, `classical_heuristic`, `quantum_local`, and controls remain available for benchmarking and research without polluting operational defaults.

---

## 3. Product Readiness Gap Analysis

Seven concrete product integration gaps were identified with file:line evidence:
1. **Solver Selection & Configuration:** `qit_solver/registry.py:61-71`, `selector.py:50-86`, `cli.py:49-83`. CP-SAT is opt-in, missing from `select_solver()` auto-routing, and CLI lacks CP-SAT parameter flags. (Severity: HIGH)
2. **Input Schema & API Validation:** `qit_solver/api.py:572-578, 1089, 1109`. Envelope rejects extra keys; cannot configure CP-SAT via HTTP. (Severity: MEDIUM)
3. **Infeasible, Timeout & Error Responses:** `qit_solver/service.py:539-551`, `cp_sat.py:353-385`. Empty candidate assignment on UNKNOWN timeout causes `SolutionValidationError` (422) instead of a timeout response. (Severity: HIGH)
4. **Objective & Certified-Bound Reporting:** `qit_solver/optimality.py:73-80, 128-132`, `benchmark.py:448-454`, `http_worker.py:34-39`. `proof_status` strictly rejects non-exact_reference solvers; CP-SAT OPTIMAL is downgraded to `VALIDATED_FEASIBLE_HEURISTIC`. (Severity: HIGH)
5. **End-to-End Integration Tests:** Zero integration tests for CP-SAT in `tests/test_api.py`, `test_api_evidence.py`, `test_mvp06_json_web.py`, `test_web.py`, or CLI. (Severity: HIGH)
6. **Observability & Resource Limits:** `qit_solver/cp_sat.py:194-198`, `http_execution.py:82-145`. CP-SAT internal memory parameters unconfigured; detailed timing telemetry omitted from standard API responses. (Severity: MEDIUM)
7. **User-Facing Results & Explanations:** `qit_solver/web/index.html:94, 104`, `web/app.js:6`, `web/json_solve.js:8`. CP-SAT absent from UI dropdowns, labels, and explanation text. (Severity: MEDIUM)

---

## 4. Next Implementation Milestone

- **Task Identifier:** `TASK_OPT_18A: CP-SAT OPERATIONAL PIPELINE INTEGRATION & VERIFICATION`
- **Objective:** Deliver a working, testable CP-SAT integration across CLI, API, independent validation, certified-bound reporting, and Web UI.
- **Priority:** Prioritize an end-to-end working operational workflow over further benchmark research.
