# Handoff: TASK_OPT_18C — Targeted Acceptance Rework & Operational Acceptance Closure

- **Date:** 2026-10-27
- **Source Task:** `TASK_OPT_18C: TARGETED ACCEPTANCE REWORK`
- **Preceding Tasks:** `TASK_OPT_18A` (CP-SAT Operational Pipeline Integration & Verification), `TASK_OPT_18B` (Operational Acceptance Audit)
- **Governing Decisions:** `DEC-0031` (CP-SAT Default Solver Selection & Product Readiness)
- **Git Baseline:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted modifications preserved)
- **Status:** `ACCEPTANCE_GRANTED / VERIFIED_PASS / 94_OF_94_TESTS_PASSING`

---

## 1. Summary of Completed Rework

TASK_OPT_18C resolved all three confirmed acceptance defects from TASK_OPT_18B without expanding scope:

1. **Fix 1 — CP-SAT Explanation Logic (`qit_solver/web/app.js:90`):**
   - Added explicit `cp_sat` branch to `solverExplanation(a)`.
   - Certified `PROVEN_MODEL_OPTIMUM` returns: `"CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı."`
   - Unproven/feasible returns: `"CP-SAT: Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır."`
   - Preserves `exact_reference`, `quantum_local`, and `classical_heuristic` branches.
   - Real browser smoke test confirmed that Section 03/04 displays `"CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı."`, aligning with the `"Optimallik: Bu model için optimal"` badge and eliminating the contradictory heuristic text.

2. **Fix 2 — Auto-Selection Regression (`tests/test_web.py:44-55`):**
   - Replaced legacy assertion expecting only `exact_reference` or `classical_heuristic`.
   - Asserted that for `constrained_resource_allocation`, auto-selection picks `cp_sat` when OR-Tools is available:
     ```python
     if family == 'constrained_resource_allocation':
         if is_ortools_available():
             assert result['selected_solver'] == 'cp_sat'
         else:
             assert result['selected_solver'] in ('exact_reference', 'classical_heuristic')
     ```
   - For `parallel_machine_scheduling`, asserted `selected_solver in ('exact_reference', 'classical_heuristic')`.

3. **Fix 3 — Solver Comparison Regression (`tests/test_mvp06_json_web.py:118-125`):**
   - Updated comparison assertions to verify current four-solver suite (`COMPARED = ['cp_sat', 'exact_reference', 'classical_heuristic', 'quantum_local']`).
   - Verified all 4 solver IDs dispatched: `[s['solver'] for s in solves[-4:]] == ['cp_sat', 'exact_reference', 'classical_heuristic', 'quantum_local']`.
   - Verified 4 completed results rendered: `rows.count() == 4` with `all('VALID' in row for row in rows.all_inner_texts())`.
   - Verified displayed comparison count: `"Karşılaştırma tamamlandı: 4/4 çözücü doğrulanmış sonuç verdi."`.

---

## 2. Regression & Verification Evidence

1. **Full Regression Suite (94/94 PASS):**
   - Command:
     ```bash
     python3 -m pytest tests/test_opt18a_cp_sat_pipeline.py \
                       tests/test_cp_sat_solver.py \
                       tests/test_api.py \
                       tests/test_classical_heuristic_and_selector.py \
                       tests/test_mvp06_json_web.py \
                       tests/test_web.py \
                       tests/test_api_evidence.py -v
     ```
   - Outcome: **94 PASSED, 0 FAILED** in 72.98 s.

2. **Real Browser Smoke Test:**
   - Headless Google Chrome executed Section 03/04 interactive solve with CP-SAT.
   - Verified card displays `CP-SAT`, `Bu model için optimal`, and `CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı.`.

3. **CLI Smoke Tests:**
   - Explicit CP-SAT solve: `14.0` proven optimum, dual bound `14.0`, gap `0.0`.
   - Auto-selection solve: automatically selects `cp_sat`.
   - Parameter forwarding: flags `--cp-sat-time-limit 12.5 --cp-sat-workers 2 --cp-sat-seed 99999` confirmed reaching adapter metadata.

4. **API Smoke Tests:**
   - 6/6 test cases verified: explicit CP-SAT (200 with certified bound), auto selection (200 with `cp_sat`), combinatorial infeasibility (422 `NO_FEASIBLE_ALLOCATION`), and input parameter validation (400 `INVALID_REQUEST`).

---

## 3. Limits & Scientific Disclaimers

1. **No Demonstrated Quantum Advantage (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`):**
   Across the research program, CP-SAT and classical enumeration provide superior scaling and optimality proofs without quantum speedup.
2. **Model Boundary:**
   CP-SAT is the operational default candidate strictly for bipartite constrained resource allocation ($N \le 1000$). Parallel machine scheduling remains handled by `exact_reference` and `classical_heuristic`.
3. **No Production Deployment Claim:**
   Operational acceptance applies to local execution (single worker, localhost, Linux). Full enterprise production deployment remains out of scope.

---

## 4. Next Recommended Gate

`MILESTONE_L4_CLOSURE_OR_NEXT_ROADMAP_GATE`: Transition to formal Milestone L4 review and evaluate future extensions (e.g., multi-worker execution, production deployment hardening, or advanced scheduling constraints).
