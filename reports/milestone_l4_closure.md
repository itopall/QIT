# Milestone L4 Canonical Closure Report

- **Milestone:** Milestone L4 — Classical Industrial Optimization & Exact-Heuristic Synergy
- **Status:** `CLOSED_ACCEPTED / OPERATIONAL_ACCEPTANCE_GRANTED`
- **Evaluation Date:** 2026-10-27
- **Evaluator:** Antigravity Audit & Verification Agent
- **Baseline Git Commit:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted worktree modifications preserved)
- **Governing Decisions:** `DEC-0030`, `DEC-0031`, `DEC-0032`
- **Preceding Tasks:** `TASK_OPT_16A–16D`, `TASK_OPT_17A–17C`, `TASK_OPT_18A–18C`

---

## 1. Executive Summary

Milestone L4 was initiated under `DEC-0030` following the empirical and analytical closure of the quantum subproblem research branch (`DEC-0029`). The primary objective was to transition QIT from unpromising NISQ quantum subproblem routines to a reliable, scalable classical industrial optimization pipeline centered on Google OR-Tools CP-SAT, supported by independent mathematical verification.

Through the completion of `TASK_OPT_17A–17C` (guarded scaling benchmarks) and `TASK_OPT_18A–18C` (operational pipeline integration, operational acceptance audit, and targeted rework), Milestone L4 has achieved full operational acceptance. Google OR-Tools CP-SAT is established and verified as the recommended default operational solver for bipartite constrained resource allocation problems up to $N \le 1000$ tasks across the CLI, HTTP REST API, and Web UI.

**Scientific & Readiness Notice:**
- Quantum Advantage Claim: Strictly **NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**.
- Production Readiness Claim: Strictly **NONE (`NO_PRODUCTION_READINESS_CLAIM`)**. Acceptance is verified for local, single-user operation on Linux workstation environments.

---

## 2. Delivered Capabilities

1. **CP-SAT Core Solver Adapter (`qit_solver/cp_sat.py`):**
   - Exact integer scaling and formulation of bipartite constrained resource allocation with capacity limits, task eligibility restrictions, linear cost minimization, and optional DROP penalties.
   - Status mapping to canonical states: `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `TIMEOUT`, and `UNKNOWN`.
   - Dual bound reporting and optimality gap calculation.

2. **Automated Solver Selection (`qit_solver/selector.py`, `qit_solver/registry.py`):**
   - Registry defaults to `include_cp_sat=True`.
   - Automatic solver selection (`solver="auto"`) routes `constrained_resource_allocation` problems to `cp_sat` when Google OR-Tools is installed.
   - Clean, deterministic fail-closed behavior if OR-Tools is unavailable without silent degradation.
   - Backward compatibility preserved for `parallel_machine_scheduling` (routed to `exact_reference` or `classical_heuristic`).

3. **Multi-Interface Parameter Forwarding (`qit_solver/cli.py`, `qit_solver/api.py`, `qit_solver/http_execution.py`):**
   - CLI flags `--cp-sat-time-limit`, `--cp-sat-workers`, and `--cp-sat-seed` parsed and forwarded to solver adapter.
   - HTTP REST API (`/v1/solve`, `/v1/solve-intake`, `/v1/solve-draft`) accepts structured `cp_sat` configuration envelope.
   - Subprocess execution isolation preserves configuration across process boundaries without data loss.

4. **Cryptographic Proof Certification & Independent Validation (`qit_solver/optimality.py`, `qit_solver/validation.py`):**
   - Minting of `_ExactExecutionProof` strictly gated on CP-SAT `OPTIMAL` status and verified dual-bound matching.
   - Independent classical validator (`validate_resource_allocation` / `check_schedule`) verifies capacity constraints and recalculates objective independently of solver reporting.
   - Strict classification: optimal CP-SAT yields `VALIDATED_PROVEN_OPTIMAL`; non-optimal feasible yields `VALIDATED_FEASIBLE_CP_SAT`. Tampered objectives or assignments are rejected.

5. **Robust Error Handling (`qit_solver/service.py`, `qit_solver/api.py`):**
   - Combinatorial infeasibility surfaces as HTTP 422 `NO_FEASIBLE_ALLOCATION`.
   - Solver timeouts surface as HTTP 504 `SOLVER_TIMEOUT`.
   - Unresolved models surface as HTTP 422 `SOLVER_UNKNOWN`.
   - Non-null assignment guards prevent false `SolutionValidationError` on empty solver candidates.

6. **Web User Interface (`qit_solver/web/`):**
   - Section 03/04 and Section 05 dropdown selectors include `CP-SAT`.
   - Section 05 Sequential Solver Comparison evaluates 4 solvers (`cp_sat`, `exact_reference`, `classical_heuristic`, `quantum_local`).
   - Turkish explanatory feedback accurately reflects certified optimality status (`"CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı."`).

7. **Research Baseline Solver Preservation:**
   - `exact_reference` (exhaustive enumeration), `classical_heuristic` (multi-start local search), and `quantum_local` (statevector simulator) remain fully operational and preserved for scientific benchmarking and regression baseline testing.

---

## 3. Acceptance Evidence

The operational acceptance of Milestone L4 is established through the following empirical and automated evidence:

1. **Guarded Scaling Benchmark (`TASK_OPT_17B`):**
   - **Coverage:** 16 instances spanning 4 adversarial problem families (`cyclic_permutation_trap`, `deceptive_chasing_chain`, `four_way_exchange_cycle`, `interleaved_bottleneck_cliff`) across 4 scales ($N \in \{100, 200, 500, 1000\}$).
   - **Optimality:** 16/16 instances solved to certified mathematical optimality (`OPTIMAL`, dual bound gap = 0.00%).
   - **Runtime:** At $N=1000$, CP-SAT achieved a mean solver runtime of **204.55 ms** and mean end-to-end wall time of **263.01 ms** (vs. 2194.6 ms for bounded heuristic and 214–234 ms for LNS with ~85% gaps).
   - **Resource Safety:** 64/64 trials completed within 30.0 s timeout; peak RSS reached 1152.5 MB (below 2048.0 MB ceiling).

2. **Full Operational Regression Suite (`TASK_OPT_18C`):**
   - **Result:** **94/94 PASS** (0 failed, 1 deprecation warning) in 45.58 s.
   - **Suite Composition:**
     - `tests/test_opt18a_cp_sat_pipeline.py`: 12/12 PASS (acceptance scenarios 1–12).
     - `tests/test_cp_sat_solver.py`: 12/12 PASS (unit, boundary, and validation tests).
     - `tests/test_api.py`: 15/15 PASS (REST API endpoints, validation, and error policies).
     - `tests/test_classical_heuristic_and_selector.py`: 26/26 PASS (selector routing and heuristic logic).
     - `tests/test_mvp06_json_web.py`: 13/13 PASS (web panel, comparison status, loopback checks).
     - `tests/test_web.py`: 7/7 PASS (page rendering, solve flows, browser automation).
     - `tests/test_api_evidence.py`: 9/9 PASS (proof certification, bound integrity, tampering rejection).

3. **Real Browser Smoke Test (`TASK_OPT_18B/18C`):**
   - Headless Google Chrome executed Section 03/04 interactive solve with CP-SAT.
   - Verified that the UI card displays `CP-SAT`, `Bu model için optimal`, and `CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı.` without contradictory heuristic disclaimers.
   - Verified Section 05 4-solver comparison panel reports `"Karşılaştırma tamamlandı: 4/4 çözücü doğrulanmış sonuç verdi."`.

4. **CLI Smoke Tests (`TASK_OPT_18B`):**
   - Explicit solve on `examples/resource_allocation_sample.json` yielded proven optimum 14.0 with gap 0.0.
   - Parameter passing flags (`--cp-sat-time-limit 12.5`, `--cp-sat-workers 2`, `--cp-sat-seed 99999`) verified reaching adapter metadata.

5. **Deterministic Repeatability (`tests/test_cp_sat_solver.py:84-95`):**
   - 10/10 repeated solves with identical deterministic seed produced bit-for-bit identical assignments, objectives, and validation reports.

---

## 4. Known Limitations

1. **Problem Topology Boundary:**
   - CP-SAT integration is currently restricted to bipartite constrained resource allocation.
   - Parallel machine scheduling, precedence constraints, sequence-dependent setup times, and multi-skill matrices are not modeled in the CP-SAT adapter.

2. **Problem Scale Boundary ($N \le 1000$):**
   - Verified up to $N=1000$ tasks (4,000 variables, 1,003 constraints). Behavior on $N > 1000$ or instances with millions of non-zero cost coefficients has not been benchmarked.

3. **Execution Concurrency Boundary:**
   - System is architected and tested for single-process local execution (single Uvicorn worker on `127.0.0.1`, `num_workers=1` default in CP-SAT). Multi-worker concurrent scheduling and distributed queuing are not implemented.

4. **Resource Isolation Limits:**
   - Memory and CPU limits are enforced via process-level timeouts and application guards, not via OS cgroups or container resource controllers.

5. **No Quantum Advantage:**
   - Quantum methods provide zero speedup or quality enhancement over classical solvers on these problems (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`).

---

## 5. Deferred Work

1. **Real-World Constraint Modeling:** Multi-attribute skills, worker availability shifts, and min/max capacity balancing.
2. **Scheduling Generalization:** Precedence graphs and disjunctive machine scheduling under CP-SAT (`AddNoOverlap`).
3. **Data Ingestion & Integration:** Enterprise CSV/XLSX mapping wizards, error localization in dirty datasets, and database connectors.
4. **Interactive Schedule Management:** Visual Gantt charts, assignment heatmaps, and manual override with real-time re-optimization.
5. **Production Deployment Hardening:** Multi-worker deployment, cgroup v2 container sandboxing, and telemetry exporters.

---

## 6. Reproducibility

All claims in this report are independently verifiable from the repository:
1. **Regression Suite:**
   ```bash
   python3 -m pytest tests/test_opt18a_cp_sat_pipeline.py \
                     tests/test_cp_sat_solver.py \
                     tests/test_api.py \
                     tests/test_classical_heuristic_and_selector.py \
                     tests/test_mvp06_json_web.py \
                     tests/test_web.py \
                     tests/test_api_evidence.py -v
   ```
2. **CLI Verification:**
   ```bash
   python3 -m qit_solver solve examples/resource_allocation_sample.json --solver cp_sat --cp-sat-workers 1 --cp-sat-seed 42
   ```
3. **Raw Scaling Benchmark Data:**
   - `reports/task_opt_17b/scaling_benchmark.json`
   - `reports/task_opt_17b/scaling_benchmark.md`

---

## 7. Operational Acceptance Status

**Status:** `OPERATIONAL_ACCEPTANCE_GRANTED`

Milestone L4 is formally **CLOSED**. The repository is stabilized and ready for the next product milestone. General production readiness is explicitly disclaimed.
