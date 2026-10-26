# TASK_OPT_18A: CP-SAT Operational Pipeline Integration Report

## 1. Executive Summary

In accordance with DEC-0031 and Task OPT-17C findings, Google OR-Tools CP-SAT has been integrated into QIT as the primary operational solver for the `constrained_resource_allocation` problem family across the entire application stack: solver registry, automatic selector, orchestration service, subprocess HTTP execution worker, REST API, CLI, and Web UI.

All 12 acceptance scenarios defined in the Task OPT-18A specification have passed with automated end-to-end verification.

## 2. Architecture & Pipeline Changes

### Phase 1 — Solver Registration and Selection
- **Default Registry:** [`qit_solver/registry.py`](file:///home/vest/QIT/qit_solver/registry.py#L32-L48) now registers `CPSATSolverAdapter` by default (`include_cp_sat=True`).
- **Deterministic Selector:** [`qit_solver/selector.py`](file:///home/vest/QIT/qit_solver/selector.py#L53-L85) routes auto selection to CP-SAT when problem family is `constrained_resource_allocation` and OR-Tools is installed. Fails closed with `SolverExecutionError` if OR-Tools is unavailable without silent fallback.
- **Backward Compatibility:** Preserves legacy threshold selection when `prefer_cp_sat=False`. Preserves `parallel_machine_scheduling` routing to exact reference or heuristic.

### Phase 2 — API and CLI Configuration
- **CLI Options:** [`qit_solver/cli.py`](file:///home/vest/QIT/qit_solver/cli.py#L80-L95) exposes `--cp-sat-time-limit`, `--cp-sat-workers`, and `--cp-sat-seed`. Values are parsed and bundled into a structured configuration dictionary passed to `solve()` and `solve_competition()`.
- **HTTP API (`POST /v1/solve`, `/v1/solve-intake`, `/v1/solve-draft`):** [`qit_solver/api.py`](file:///home/vest/QIT/qit_solver/api.py#L440-L480) accepts optional `cp_sat` configuration object containing `time_limit` (>0, finite numeric), `num_workers` (int >= 1), and `random_seed` (int >= 0). Unknown keys or invalid ranges are rejected with HTTP 400 (`INVALID_REQUEST`).
- **Subprocess Worker Isolation:** [`qit_solver/http_execution.py`](file:///home/vest/QIT/qit_solver/http_execution.py#L82-L115) and [`qit_solver/http_worker.py`](file:///home/vest/QIT/qit_solver/http_worker.py#L59-L80) forward the `cp_sat` payload across the isolated subprocess boundary without data loss.

### Phase 3 — Robust Solver Status Handling
- **Status Separation:** [`qit_solver/cp_sat.py`](file:///home/vest/QIT/qit_solver/cp_sat.py#L280-L430) maps solver results into discrete outcomes: `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `TIMEOUT`, and `UNKNOWN`.
- **Non-Null Assignment Guard:** [`qit_solver/service.py`](file:///home/vest/QIT/qit_solver/service.py#L110-L135) guards `validate_and_record_candidate` so that if `assignment is None` (e.g. timeout or infeasible), problem validation is skipped and no false `SolutionValidationError` is generated.
- **Structured Error Mapping:** Infeasible models raise `InfeasibleAllocationError` (HTTP 422). Timeouts raise `SolverExecutionError("SOLVER_TIMEOUT: ...")` (HTTP 504). Unresolved models raise `SolverExecutionError("SOLVER_UNKNOWN: ...")` (HTTP 422).

### Phase 4 — Certified Optimality Evidence Pipeline
- **Proof Minting:** [`qit_solver/optimality.py`](file:///home/vest/QIT/qit_solver/optimality.py#L73-L85) mints `_ExactExecutionProof` for `CPSATSolverAdapter` only when status is strictly `OPTIMAL`.
- **Proof Validation:** [`qit_solver/optimality.py`](file:///home/vest/QIT/qit_solver/optimality.py#L102-L145) certifies `PROVEN_OPTIMAL` for CP-SAT only when status is `OPTIMAL`, `metadata["is_optimal"] is True`, dual bound matches recalculated objective within tolerance, candidate provenance is `SOLVER_EXECUTION`, and digest matches.
- **Evidence Reporting:** [`qit_solver/http_worker.py`](file:///home/vest/QIT/qit_solver/http_worker.py#L42-L70) and [`qit_solver/benchmark.py`](file:///home/vest/QIT/qit_solver/benchmark.py#L444-L455) emit `VALIDATED_PROVEN_OPTIMAL` with `best_objective_bound` and zero `optimality_gap` for optimal CP-SAT; emits `VALIDATED_FEASIBLE_CP_SAT` with dual bound and certified gap for non-optimal feasible CP-SAT. Heuristic and quantum solvers never fabricate bounds.

### Phase 5 — Web UI Integration
- **Selectors:** [`qit_solver/web/index.html`](file:///home/vest/QIT/qit_solver/web/index.html#L94-L104) updated `#solver` and `#json-solver` dropdowns to include `<option value="cp_sat">CP-SAT</option>`.
- **Labels:** [`qit_solver/web/app.js`](file:///home/vest/QIT/qit_solver/web/app.js#L6) registered `cp_sat: 'CP-SAT'`.
- **Evidence Metrics:** [`qit_solver/web/json_solve.js`](file:///home/vest/QIT/qit_solver/web/json_solve.js#L8-L50) added CP-SAT to sequential comparison suite, registered `VALIDATED_FEASIBLE_CP_SAT` evidence class and limitation text, and added dual bound and optimality gap indicators.

## 3. Verification & Acceptance Results

All 12 acceptance scenarios verified via [`tests/test_opt18a_cp_sat_pipeline.py`](file:///home/vest/QIT/tests/test_opt18a_cp_sat_pipeline.py):

| # | Acceptance Scenario | Status | Verified Behavior |
|---|---------------------|--------|-------------------|
| 1 | API explicit CP-SAT solve succeeds | PASS | `POST /v1/solve` returns 200 with `solver_id="cp_sat"`, `status="OPTIMAL"`, `validation_status="VALID"` |
| 2 | API auto selection routes to CP-SAT | PASS | `POST /v1/solve` with `solver="auto"` selects `cp_sat` for resource allocation |
| 3 | CLI explicit CP-SAT solve succeeds | PASS | `python3 -m qit_solver solve --solver cp_sat` produces valid JSON solution |
| 4 | CLI CP-SAT flags reach adapter | PASS | `--cp-sat-time-limit`, `--cp-sat-workers`, `--cp-sat-seed` captured in metadata |
| 5 | Web UI includes CP-SAT in both selectors | PASS | `#solver` and `#json-solver` contain `<option value="cp_sat">` |
| 6 | Certified optimum in evidence | PASS | `proof_status` returns `PROVEN_OPTIMAL`; bound matches objective; gap is 0.0 |
| 7 | FEASIBLE is never mislabeled OPTIMAL | PASS | Feasible CP-SAT returns `status="FEASIBLE"`, `proof_status="NONE"`, gap > 0 |
| 8 | INFEASIBLE returns structured outcome | PASS | Service raises `InfeasibleAllocationError`; API returns HTTP 422 `NO_FEASIBLE_ALLOCATION` |
| 9 | UNKNOWN without assignment skips validator | PASS | Returns `SOLVER_UNKNOWN`; never raises `SolutionValidationError` |
| 10 | Invalid configuration is rejected | PASS | Rejects negative time limits, zero workers, negative seeds, and unknown keys |
| 11 | Existing solver modes continue working | PASS | `exact_reference`, `classical_heuristic`, `quantum_local`, and `compare` functional |
| 12 | Independent validation confirms assignments | PASS | Validator recalculates objective and verifies all resource capacity constraints |

### Test Suite Execution
- `tests/test_opt18a_cp_sat_pipeline.py`: 12 passed
- `tests/test_cp_sat_solver.py`: 12 passed
- `tests/test_api.py`: 15 passed
- `tests/test_classical_heuristic_and_selector.py`: 26 passed
- Total focused regression: 65 passed, 0 failed.
