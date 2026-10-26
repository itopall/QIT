# TASK_OPT_18B: Operational Acceptance Report

- **Task:** `TASK_OPT_18B: OPERATIONAL ACCEPTANCE`
- **Mode:** `LOCAL END-TO-END ACCEPTANCE`
- **Evaluator:** Independent Acceptance Agent
- **Baseline Commit:** `ebc69aee860d9877dcd360ab80406d38dede2b51` (uncommitted worktree from TASK_OPT_18A preserved)
- **Date:** 2026-10-26
- **Status:** `ACCEPTED` (Rework verified under TASK_OPT_18C: 94/94 PASS, real browser smoke PASS, UI explanation inconsistency resolved)

---

## 1. Executive Summary

In accordance with DEC-0031 and the TASK_OPT_18A integration report, an independent end-to-end operational acceptance audit was performed on the existing CP-SAT-backed QIT application.

The core CP-SAT solver operates as a user-facing optimization system:
- **CLI Workflow:** Fully operational. CP-SAT solves constrained resource allocation instances to proven optimum ($14.0$, dual bound $14.0$, gap $0.0$), with deterministic repeatability (10/10 runs identical) and correct auto-selection routing.
- **HTTP API Workflow:** Fully operational in an isolated subprocess execution model. Returns HTTP 200 with certified `PROVEN_OPTIMAL` proof metadata for explicit and auto selection; returns HTTP 422 `NO_FEASIBLE_ALLOCATION` for combinatorially infeasible problems; returns HTTP 400 `INVALID_REQUEST` for invalid parameters.
- **Web Application Workflow:** Fully verified via real headless browser automation (Google Chrome under Playwright). Section 05 JSON solving, dual bound and gap display, certified proof rendering, auto-routing, and Turkish error notices were confirmed live.

However, full acceptance cannot be granted (`RESULT: REWORK`) due to:
1. **Regression Test Failures (2/94 failed):** `tests/test_web.py:44` hardcodes `selected_solver in ('exact_reference', 'classical_heuristic')` and fails because auto-selection now selects `cp_sat`. `tests/test_mvp06_json_web.py:121` asserts `3/3` comparison status, which fails because the comparison panel now evaluates 4 solvers including CP-SAT.
2. **Web UI Inconsistency (`qit_solver/web/app.js:90`):** `solverExplanation(a)` lacks a `cp_sat` case and defaults to claiming the result is a heuristic without optimality proof, contradicting the card's `Optimallik: Bu model için optimal` badge in the Section 03/04 interactive form.

---

## 2. Acceptance Scenario 1: Command-Line Interface (CLI)

### Command Execution
```bash
python3 -m qit_solver solve examples/resource_allocation_sample.json \
  --solver cp_sat --cp-sat-workers 1 --cp-sat-seed 42
```

### Command Output
```json
{
  "problem_id": "example_resource_allocation_01",
  "problem_type": "constrained_resource_allocation",
  "solver_id": "cp_sat",
  "solver_status": "OPTIMAL",
  "assignment": {
    "TaskA": "Worker1",
    "TaskB": "Worker1",
    "TaskC": "Worker2",
    "TaskD": "DROP"
  },
  "solver_reported_objective": 14.0,
  "recalculated_objective": 14.0,
  "is_feasible": true,
  "resource_usage": {
    "Worker1": 2,
    "Worker2": 1
  },
  "validation_status": "VALID",
  "objective_integrity_status": "MATCH",
  "is_objective_consistent": true,
  "validation_report": {
    "is_structurally_valid": true,
    "is_feasible": true,
    "recalculated_objective": 14.0,
    "resource_usage": {
      "Worker1": 2,
      "Worker2": 1
    },
    "capacity_violations": {
      "Worker1": 0,
      "Worker2": 0
    },
    "total_capacity_violations": 0,
    "validation_status": "VALID",
    "objective_integrity_status": "MATCH",
    "is_objective_consistent": true,
    "error_messages": []
  },
  "metadata": {
    "solver_id": "cp_sat",
    "solver_status": "OPTIMAL",
    "validated_objective": 14.0,
    "best_objective_bound": 14.0,
    "optimality_gap": 0.0,
    "wall_clock_runtime": 0.002355,
    "time_limit": 30.0,
    "deterministic_seed": 42,
    "worker_count": 1,
    "proven_optimality_status": "PROVEN_OPTIMAL",
    "is_optimal": true,
    "integer_scaling_factor": 1,
    "requested_solver": "cp_sat",
    "selected_solver": "cp_sat",
    "selection_reason": "Explicitly requested solver 'cp_sat'."
  },
  "objective_name": "total_cost",
  "objective_value": 14.0
}
```

### Verification Evidence
- **Valid Solution:** `TaskA -> Worker1`, `TaskB -> Worker1`, `TaskC -> Worker2`, `TaskD -> DROP`. Capacity violations: $0$.
- **Correct Objective:** `solver_reported_objective = 14.0`, `recalculated_objective = 14.0`, status: `MATCH`.
- **Solver Identification:** `solver_id = "cp_sat"`, `selected_solver = "cp_sat"`.
- **Certified Optimum Evidence:** `proven_optimality_status = "PROVEN_OPTIMAL"`, `best_objective_bound = 14.0`, `optimality_gap = 0.0`, `is_optimal = true`.
- **Deterministic Repeatability:** 10 consecutive CLI invocations with seed 42 yielded bit-for-bit identical solution dictionaries (`all_equal = True`).
- **Auto Solver Selection:** `python3 -m qit_solver solve examples/resource_allocation_sample.json --solver auto` selected `cp_sat` with reason: `"CP-SAT is the recommended default solver for constrained resource allocation. Estimated search space: 54."`
- **Parameter Forwarding:** Flags `--cp-sat-time-limit 12.5 --cp-sat-workers 2 --cp-sat-seed 99999` confirmed reaching adapter metadata.

---

## 3. Acceptance Scenario 2: HTTP REST API

The application was launched on an isolated loopback port (`http://127.0.0.1:60423`) with single-worker Uvicorn.

### Test Matrix and Observed Results

| Case | Endpoint & Payload | HTTP Code | Status Mapping | Proof & Validation Metadata | Outcome |
|---|---|---|---|---|---|
| **Explicit CP-SAT** | `POST /v1/solve` (`solver="cp_sat"`, `include_evidence=True`, `cp_sat={"time_limit": 5.0, "num_workers": 1, "random_seed": 42}`) | 200 | `solver_status="OPTIMAL"` | `validation_status="VALID"`, `proof_status="PROVEN_OPTIMAL"`, `best_objective_bound=14.0`, `optimality_gap=0.0`, `evidence_class="VALIDATED_PROVEN_OPTIMAL"` | **PASS** |
| **Auto Selection** | `POST /v1/solve` (`solver="auto"`, `include_evidence=True`) | 200 | `selected_solver="cp_sat"`, `solver_status="OPTIMAL"` | `validation_status="VALID"`, `proof_status="PROVEN_OPTIMAL"`, `best_objective_bound=14.0` | **PASS** |
| **Infeasible Problem** | `POST /v1/solve` (2 tasks eligible only for R1, R1 capacity 1, DROP disabled) | 422 | `error.code="NO_FEASIBLE_ALLOCATION"` | `"Tam arama uygulanabilir kaynak tahsisi bulamadı."` (No candidate validation error masked) | **PASS** |
| **Invalid Config: Negative Time Limit** | `POST /v1/solve` (`cp_sat={"time_limit": -5.0}`) | 400 | `error.code="INVALID_REQUEST"` | `"time_limit must be a positive finite number"` | **PASS** |
| **Invalid Config: Zero Workers** | `POST /v1/solve` (`cp_sat={"num_workers": 0}`) | 400 | `error.code="INVALID_REQUEST"` | `"num_workers must be an integer >= 1"` | **PASS** |
| **Invalid Config: Unknown Key** | `POST /v1/solve` (`cp_sat={"unknown_param": 123}`) | 400 | `error.code="INVALID_REQUEST"` | `"Malformed CP-SAT configuration: unknown or invalid keys ['unknown_param']"` | **PASS** |
| **Invalid Config: Incompatible Solver** | `POST /v1/solve` (`solver="classical_heuristic"`, `cp_sat={"num_workers": 1}`) | 400 | `error.code="INVALID_REQUEST"` | `"cp_sat settings require solver cp_sat or auto"` | **PASS** |

### Process Lifecycle
- Server was terminated via `SIGTERM`.
- Port was cleanly released; socket connection attempts immediately failed with `ConnectionRefusedError`. Zero orphan processes.

---

## 4. Acceptance Scenario 3: Real Web Application Workflow

The web workflow was executed and verified using **Playwright** driving **Google Chrome (headless)** (`/usr/bin/google-chrome`) against a live local server instance.

### Verification Steps and Observed State

1. **Selector Population:**
   - Evaluated DOM selectors `#solver option` and `#json-solver option`.
   - Verified both select elements contain `<option value="cp_sat">CP-SAT</option>`.
2. **JSON Example Loading and Solve:**
   - Selected example `ra` (`#json-example`) and clicked `#json-load`.
   - Textarea `#json-problem` populated with canonical 4-task, 2-worker resource allocation problem.
   - Selected `#json-solver` = `cp_sat` and clicked `#json-solve`.
   - Wait condition `document.getElementById("json-status").textContent.includes("tamamlandı")` resolved in $3.1\text{ ms}$ solver time.
   - Rendered metrics in `#json-result dl.result-metrics`:
     - **Doğrulama:** `VALID`
     - **Uygulanabilirlik:** `Uygulanabilir`
     - **Kullanılan Çözücü:** `CP-SAT`
     - **Toplam Maliyet:** `14`
     - **Optimallik:** `Kanıtlanmış optimum`
     - **En İyi Sınır (Dual Bound):** `14`
     - **Optimumluk Farkı (Gap):** `0`
     - **Kanıt Sınıfı:** `VALIDATED_PROVEN_OPTIMAL`
   - Rendered assignment table:
     - `TaskA` $\to$ `Worker1`
     - `TaskB` $\to$ `Worker1`
     - `TaskC` $\to$ `Worker2`
     - `TaskD` $\to$ `DROP`
3. **Auto Selection in Web Interface:**
   - Selected `#json-solver` = `auto` and clicked `#json-solve`.
   - Result correctly displayed `Kullanılan Çözücü: CP-SAT` and `Optimallik: Kanıtlanmış optimum`.
4. **Web Error Handling:**
   - Infeasible problem input: `#json-status` toggled `.error` class and rendered `"Uygulanabilir kaynak tahsisi yok (NO_FEASIBLE_ALLOCATION): Tam arama uygulanabilir kaynak tahsisi bulamadı."` `#json-result` rendered `<p class="message error">`.
   - Malformed JSON input (`{broken json`): `#json-status` rendered `"Geçersiz JSON: Expected property name or '}' in JSON..."`.
5. **Interactive Form Workflow (Section 03/04):**
   - Clicked `#example` (loaded 3 tasks, 2 resources).
   - Clicked `#validate` $\to$ `#work-status` reported `"Çözmeye hazır. Modeli inceleyip Çöz düğmesine basın."`
   - Opened `#solver-details` and selected `#solver` = `cp_sat`.
   - Clicked `#solve` $\to$ `#work-status` reported `"Çözüm tamamlandı: doğrulandı."`
   - Result card rendered `Kullanılan Çözücü: CP-SAT`, `Toplam Maliyet: 4`, `Optimallik: Bu model için optimal`.
   - **Observed Inconsistency:** Beneath the metrics, `#result` rendered explanation text from `app.js:90`:
     `"Klasik Sezgisel: QIT hızlı bir klasik arama yöntemi kullandı. Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır."`
     This directly contradicts the optimal status badge and requires remediation.

---

## 5. Acceptance Scenario 4: Resource, Network, and Regression Checks

### 1. Integration Test Suite Execution
Executed focused integration suite:
```bash
python3 -m pytest tests/test_opt18a_cp_sat_pipeline.py \
                  tests/test_cp_sat_solver.py \
                  tests/test_api.py \
                  tests/test_classical_heuristic_and_selector.py \
                  tests/test_mvp06_json_web.py \
                  tests/test_web.py \
                  tests/test_api_evidence.py -v
```

**Results:** 92 PASSED, 2 FAILED (44.53 s).
- `tests/test_opt18a_cp_sat_pipeline.py`: 12/12 PASSED
- `tests/test_cp_sat_solver.py`: 12/12 PASSED
- `tests/test_api.py`: 15/15 PASSED
- `tests/test_classical_heuristic_and_selector.py`: 26/26 PASSED
- `tests/test_api_evidence.py`: 20/20 PASSED
- `tests/test_mvp06_json_web.py`: 9/10 PASSED, 1 FAILED
  - **Failure:** Line 121: `assert 'Karşılaştırma tamamlandı: 3/3' in page.locator('#json-status').inner_text()`
  - **Reason:** Comparison suite now evaluates 4 solvers (including CP-SAT), returning `"Karşılaştırma tamamlandı: 4/4 çözücü doğrulanmış sonuç verdi."`
- `tests/test_web.py`: 4/5 PASSED, 1 FAILED
  - **Failure:** Line 44: `assert result['selected_solver'] in ('exact_reference','classical_heuristic')`
  - **Reason:** Legacy test assertion only allowed `'exact_reference'` or `'classical_heuristic'`. With CP-SAT integrated as default for `constrained_resource_allocation`, `selected_solver` is now `'cp_sat'`.

### 2. Network Isolation Check
- Monitored connections via `netstat -tlpn` and socket inspection.
- All HTTP calls strictly bound to loopback `127.0.0.1`. Zero outbound external socket attempts.

### 3. Process Cleanup Check
- Executed `ps aux | grep -E "uvicorn|test_browser|pytest|http_worker"`.
- Zero residual background processes found.

### 4. Fixture Integrity Check
- Checked `git status fixtures/`. Working tree is 100% clean and untouched.

### 5. Dirty Worktree Preservation
- Checked `git status --porcelain`.
- The uncommitted modifications from TASK_OPT_18A across 26 files and untracked artifacts were preserved without loss or alteration.

---

## 6. Remaining Product Gaps

1. **Web UI Explanation Logic (`qit_solver/web/app.js:90`):**
   ```javascript
   function solverExplanation(a) {
     if (a.solver === 'exact_reference') return ...;
     if (a.solver === 'quantum_local') return ...;
     return 'Klasik Sezgisel: QIT hızlı bir klasik arama yöntemi kullandı. Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır.';
   }
   ```
   *Impact:* CP-SAT solutions in the interactive form display misleading text claiming the solution was produced by a heuristic without optimality proof.
   *Fix:* Add explicit `if (a.solver === 'cp_sat')` handling that references proven optimality when `a.optimality_status === 'PROVEN_MODEL_OPTIMUM'`.

2. **Legacy Test Assertion Drift (`tests/test_web.py:44`):**
   ```python
   assert result['selected_solver'] in ('exact_reference', 'classical_heuristic')
   ```
   *Impact:* Fails under default CP-SAT selection.
   *Fix:* Update to `('exact_reference', 'classical_heuristic', 'cp_sat')` (matching `test_api.py:86`).

3. **Legacy Comparison Test Count Drift (`tests/test_mvp06_json_web.py:121`):**
   ```python
   assert 'Karşılaştırma tamamlandı: 3/3' in page.locator('#json-status').inner_text()
   ```
   *Impact:* Fails because CP-SAT was added to `COMPARED`, making the total count 4.
   *Fix:* Update assertion to expect `4/4`.

4. **UI Details Collapse Default (`qit_solver/web/index.html:94`):**
   - `<details id="solver-details">` is collapsed by default. While accessible, users must expand it to change solvers manually.

---

## 7. Recommendation

Scope **TASK_OPT_18C (Targeted Acceptance Rework)** to apply the 3 minimal synchronization fixes identified above:
1. `qit_solver/web/app.js`: Add CP-SAT explanation branch.
2. `tests/test_web.py`: Include `cp_sat` in valid selected solvers.
3. `tests/test_mvp06_json_web.py`: Update comparison count to 4.

Upon applying these fixes, re-run the full 94-test regression suite to certify 94/94 PASS and finalize Milestone L4 closure.

---

## 8. TASK_OPT_18C: Targeted Rework Verification & Acceptance Closure

- **Date:** 2026-10-27
- **Mode:** Targeted Acceptance Rework
- **Status:** `ACCEPTANCE_GRANTED / VERIFIED_PASS`

### 1. Verification of Applied Fixes

1. **Fix 1 — CP-SAT Explanation Logic (`qit_solver/web/app.js:90`):**
   - Added explicit `if (a.solver === 'cp_sat')` branch to `solverExplanation(a)`.
   - When `a.optimality_status === 'PROVEN_MODEL_OPTIMUM'`, returns: `"CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı."`
   - When not proven, returns: `"CP-SAT: Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır."`
   - Preserves `exact_reference`, `quantum_local`, and `classical_heuristic` explanations.
   - Live headless browser smoke test verified: Section 03/04 result renders `"CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı."` and matches `"Optimallik: Bu model için optimal"`. Misleading heuristic claim completely eliminated.

2. **Fix 2 — Auto-Selection Test Regression (`tests/test_web.py:44-55`):**
   - Replaced outdated assertion that assumed auto-selection must pick `exact_reference` or `classical_heuristic`.
   - Asserted that `constrained_resource_allocation` selects `cp_sat` when OR-Tools is available:
     ```python
     if family == 'constrained_resource_allocation':
         if is_ortools_available():
             assert result['selected_solver'] == 'cp_sat'
         else:
             assert result['selected_solver'] in ('exact_reference', 'classical_heuristic')
     ```
   - For `parallel_machine_scheduling`, asserted `selected_solver in ('exact_reference', 'classical_heuristic')`.
   - Focused unit test: `tests/test_web.py` 2/2 PASS.

3. **Fix 3 — Solver Comparison Test Regression (`tests/test_mvp06_json_web.py:118-125`):**
   - Updated comparison assertions to verify current four-solver set (`COMPARED = ['cp_sat', 'exact_reference', 'classical_heuristic', 'quantum_local']`).
   - Verified all 4 expected solver IDs dispatched in requests: `[s['solver'] for s in solves[-4:]] == ['cp_sat', 'exact_reference', 'classical_heuristic', 'quantum_local']`.
   - Verified 4 completed results rendered: `rows.count() == 4` with `all('VALID' in row for row in rows.all_inner_texts())`.
   - Verified rendered comparison table headers and labels (`CP-SAT`, `Kesin Çözüm`, `Klasik Sezgisel`, `Deneysel Kuantum`).
   - Verified displayed comparison count: `"Karşılaştırma tamamlandı: 4/4 çözücü doğrulanmış sonuç verdi."`.
   - Focused unit test: `tests/test_mvp06_json_web.py` PASS.

### 2. Full Regression Suite Results

Executed full TASK_OPT_18B regression selection:
```bash
python3 -m pytest tests/test_opt18a_cp_sat_pipeline.py \
                  tests/test_cp_sat_solver.py \
                  tests/test_api.py \
                  tests/test_classical_heuristic_and_selector.py \
                  tests/test_mvp06_json_web.py \
                  tests/test_web.py \
                  tests/test_api_evidence.py -v
```
**Results:** **94 PASSED, 0 FAILED** (72.98 s, 1 deprecation warning).
- `tests/test_opt18a_cp_sat_pipeline.py`: 12/12 PASSED
- `tests/test_cp_sat_solver.py`: 12/12 PASSED
- `tests/test_api.py`: 15/15 PASSED
- `tests/test_classical_heuristic_and_selector.py`: 26/26 PASSED
- `tests/test_mvp06_json_web.py`: 10/10 PASSED
- `tests/test_web.py`: 5/5 PASSED
- `tests/test_api_evidence.py`: 20/20 PASSED

### 3. Smoke Test Verification
- **Real Browser Smoke Test:** Headless Google Chrome executed Section 03/04 interactive solve with CP-SAT. Verified card displays `CP-SAT`, `Bu model için optimal`, and `CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı.`.
- **CLI Smoke Tests:** 3/3 PASS (Explicit solve: 14.0 proven optimum; Auto-selection: selects `cp_sat`; Flags `--cp-sat-time-limit 12.5 --cp-sat-workers 2 --cp-sat-seed 99999` correctly forwarded).
- **API Smoke Tests:** 6/6 PASS (Explicit CP-SAT 200 with `PROVEN_OPTIMAL` and certified bound; Auto selection 200 with `cp_sat`; Infeasible 422 `NO_FEASIBLE_ALLOCATION`; Invalid parameter validation 400 `INVALID_REQUEST`).

### 4. Acceptance Status
Operational acceptance is **GRANTED / ACCEPTED**.
