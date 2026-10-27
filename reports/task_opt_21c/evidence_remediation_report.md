# QIT — TASK_OPT_21C: P1 Evidence Integrity & Reporting Remediation Report

**Date:** 2026-10-27  
**Milestone:** P1 Evidence Remediation  
**Baseline HEAD:** `db02b815a43f83d2d6bfbf039bfaf82418bbcfa2`  
**Execution Mode:** CONTROLLED EVIDENCE REMEDIATION / NO SOLVER MUTATION / NO COMMIT / NO PUSH  
**Status:** **READY_FOR_REVIEW**

---

## 1. Executive Summary

Task **TASK_OPT_21C** addresses and resolves the noncritical limitations and reporting ambiguities identified by the independent audit in **TASK_OPT_21B**, establishing formal integrity and transparency before Milestone P1 closure.

### Key Remediation Accomplishments
1. **Memory Measurement Correction (Workstream A):**
   - Investigated the reporting discrepancy between the narrative report (previously citing $106.84\text{ MiB}$) and the raw evidence ($354.37\text{ MiB}$).
   - Established that $106.84\text{ MiB}$ was an unverified historical draft figure from an isolated sub-process invocation. Formally retracted the draft figure and updated `reports/task_opt_21a/pilot_validation_report.md` to accurately reflect the raw JSON metric ($354.37\text{ MiB}$).
   - Explicitly clarified that `resource.getrusage().ru_maxrss` under Linux returns the cumulative process lifetime high-water mark rather than isolated per-solve memory allocation, and retracted unverified claims regarding absence of memory leaks.
   - Implemented automated consistency test (`tests/test_opt21c_evidence_integrity.py::test_memory_metric_consistency`).
2. **Evidence Retention Boundaries (Workstream B):**
   - Audited the exact evidence inventory across all 36 runs, categorizing what is retained on disk vs what is reproducible.
   - Documented that while validation summaries, objective bounds, and violation counts are retained for all 36 runs, full task-to-resource assignment dictionaries were preserved on disk specifically for the 4 representative cross-surface instances (`cross_surface_parity_results.json`) to prevent repository size bloat.
   - Defined a prospective compact evidence-retention schema for future milestones.
3. **Timeout Case Scientific Clarification (Workstream C):**
   - Re-evaluated `PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023` ($N=100, M=20$).
   - Corrected an erroneous narrative text artifact in the pilot report that cited a "$7.60$ gap remaining", aligning it with the raw evidence ($5,053.7$ gap; $5,332.8$ objective vs $279.1$ dual bound).
   - Mathematically verified the Pigeonhole Principle constraint: exactly 23 tasks require rare skills possessed only by 3 resources (`R_000`, `R_001`, `R_002`) with combined capacity 18, rigorously proving that at least 5 tasks *must* be dropped in any feasible integer solution.
   - Categorized findings strictly into `CONFIRMED`, `SUPPORTED_INFERENCE`, and `HYPOTHESIS`, removing unverified claims attributing CP-SAT's dual bound solely to continuous LP relaxation or fractional drops.
4. **Cross-Surface Parity Scope (Workstream D):**
   - Clarified in the pilot report that web parity verified the backend HTTP REST API (`POST /v1/decision/solve`), not an interactive browser DOM or visual rendering session.
5. **Preservation & Tests:**
   - 100% preservation of all 1,491 M3 files and all raw TASK_OPT_21A evidence JSON files.
   - All 6 focused integrity tests in `tests/test_opt21c_evidence_integrity.py` passed.
   - All 119 baseline regression tests passed (total 125 passed across both suites).

---

## 2. Baseline Git and Evidence Inventory

- **Repository:** `/home/vest/QIT`
- **Branch:** `main`
- **Authoritative Baseline HEAD:** `db02b815a43f83d2d6bfbf039bfaf82418bbcfa2`
- **Expected `origin/main`:** `db02b815a43f83d2d6bfbf039bfaf82418bbcfa2` (Verified identical)
- **Staging Index:** Empty (clean)
- **Working Tree:** Untracked pilot directories (`experiments/p1/`, `reports/task_opt_21a/`, `reports/task_opt_21c/`, `tests/test_opt21a_pilot.py`, `tests/test_opt21c_evidence_integrity.py`); no modified source code in `qit_solver/` or `experiments/m3/`.

### Audited Artifact Inventory
| Artifact Path | Format | Status | Role |
|:---|:---:|:---:|:---|
| `reports/task_opt_21a/pilot_validation_report.md` | Markdown | **REMEDIATED** | Authoritative narrative report for TASK_OPT_21A. |
| `reports/task_opt_21a/pilot_results.json` | JSON | **PRESERVED** | Consolidated machine-readable results (SHA-256: `60b086a3...`). |
| `experiments/p1/task_opt_21a/primary_runs_results.json` | JSON | **PRESERVED** | Raw 36-run execution records (SHA-256: `63fcac89...`). |
| `experiments/p1/task_opt_21a/cross_surface_parity_results.json` | JSON | **PRESERVED** | 5-surface parity data with assignments (SHA-256: `559cd59b...`). |
| `experiments/p1/task_opt_21a/adversarial_results.json` | JSON | **PRESERVED** | 10 adversarial case outputs (SHA-256: `0a148850...`). |
| `experiments/p1/task_opt_21a/summary_metrics.json` | JSON | **PRESERVED** | Summary metrics and percentiles (SHA-256: `169ca3ff...`). |
| `experiments/p1/task_opt_21a/instances/pilot_manifest.json` | JSON | **PRESERVED** | 36 instance digests and metrics (SHA-256: `3214b49d...`). |
| `experiments/p1/task_opt_21a/instances/*.json` | JSON (36 files) | **PRESERVED** | Canonical problem inputs. |
| `tests/test_opt21a_pilot.py` | Python test | **PRESERVED** | Automated pilot regression test (SHA-256: `49be2166...`). |
| `tests/test_opt21c_evidence_integrity.py` | Python test | **CREATED** | Automated evidence integrity and consistency test suite. |

---

## 3. Memory Discrepancy Investigation and Correction

### 3.1 Investigation Findings
- **Raw Evidence:** In `pilot_results.json` and `primary_runs_results.json`, the field `peak_rss_mb` evaluates to `354.37 MiB` for every one of the 36 runs.
- **Implementation Inspection (`experiments/p1/task_opt_21a/runner.py:46-50`):**
  ```python
  def get_peak_memory_mb() -> float:
      rusage = resource.getrusage(resource.RUSAGE_SELF)
      return round(rusage.ru_maxrss / 1024.0, 2)
  ```
- **Discrepancy Origin:**
  - On Linux systems, `resource.getrusage(resource.RUSAGE_SELF).ru_maxrss` returns the maximum resident set size attained by the calling process since invocation, measured in kilobytes.
  - When `runner.py` launched, imported Python modules, OR-Tools C++ bindings (`_pywrapcp`), and the FastAPI/Starlette test framework, the process RSS immediately established a high-water mark of $354.37\text{ MiB}$.
  - Because `ru_maxrss` is monotonically non-decreasing, querying it after each solve repeatedly returned the process high-water mark ($354.37\text{ MiB}$).
  - The figure $106.84\text{ MiB}$ previously cited in `pilot_validation_report.md` Section 8 was an unverified historical draft figure from an early lightweight prototype executed in an isolated sub-process without the web API stack.
- **Narrative Claim Flaw:**
  - Citing a flat $106.84\text{ MiB}$ or flat $354.37\text{ MiB}$ as "demonstrating zero memory leakage across consecutive solves" was methodologically invalid because a process-level high-water mark cannot decrease and masks any inter-solve heap fluctuations.

### 3.2 Report Correction
In `reports/task_opt_21a/pilot_validation_report.md` Section 8, the text was amended:
- Retracted the unverified figure ($106.84\text{ MiB}$) and formally cited the raw recorded high-water mark ($354.37\text{ MiB}$).
- Clarified the measurement scope of `ru_maxrss`.
- Retracted unverified claims of "zero memory leakage".

---

## 4. Historical Evidence-Retention Matrix

TASK_OPT_21B correctly identified that full task assignment mappings $\{t \mapsto o\}$ were not written to disk for all 36 runs. The table below documents the exact retention state:

| Category | Retained on Disk? | Storage Location | Reproducibility & Audit Scope |
|:---|:---:|:---|:---|
| **Problem Input Definitions** | **YES (100%)** | `instances/PILOT_*.json` (36 files) | Bit-for-bit identical input payloads preserved on disk. |
| **Input SHA-256 Digests** | **YES (100%)** | `instances/pilot_manifest.json` & `pilot_results.json` | Re-verifiable by hashing `.json` files on disk. |
| **Constructive Feasibility Witnesses** | **YES (100%)** | `generator.py` + `instances/pilot_manifest.json` | Deterministically reproducible via seeds; validation metrics recorded on disk. |
| **Solver Status & Runtimes** | **YES (100%)** | `primary_runs_results.json:[*]` | Explicit `solver_status`, `solver_runtime_ms`, and `e2e_runtime_ms` recorded. |
| **Objective Values & Best Bounds** | **YES (100%)** | `primary_runs_results.json:[*]` | `objective_value`, `best_objective_bound`, and `optimality_gap` recorded. |
| **Validation Reports & Counters** | **YES (100%)** | `primary_runs_results.json:[*]` | `validation_status`, `objective_integrity`, violations counters (`skill`, `capacity`, `workload`). |
| **Exact Task Assignments (4 runs)** | **YES** | `cross_surface_parity_results.json` | Full $\{t \mapsto o\}$ mappings retained and verified identical across 5 surfaces. |
| **Exact Task Assignments (32 runs)** | **NO** | *Omitted from JSON to avoid repo bloat* | Not stored on disk; fully reconstructable by executing solver with recorded seeds. |
| **Execution Proof Object** | **NO** | *Process-local by design* | In-memory `_ExactExecutionProof` audited at runtime; cannot be serialized per `DEC-0025`. |

### Prospective Evidence-Retention Schema (Recommended for Milestone P2+)
For future benchmarking campaigns requiring permanent assignment retention without excessive storage overhead:
```json
{
  "run_id": "PILOT_LARGE_S1_BALANCED_SEED_20261021",
  "input_sha256": "a3e3cb8972828b846e4d7756f4d6d37119f394c8e7e16d4e565fcf72ea8c5d94",
  "solver_configuration": {
    "solver_id": "cp_sat",
    "time_limit": 30.0,
    "random_seed": 20261015,
    "num_workers": 1
  },
  "solver_status": "OPTIMAL",
  "objective_value": 5711.2,
  "best_objective_bound": 5711.2,
  "optimality_gap": 0.0,
  "assignment_sha256": "4b8f... (SHA-256 of canonical sorted items)",
  "assignment_compressed_b64": "eJzt1... (Optional zlib-compressed JSON)",
  "validation_report": {
    "status": "VALID",
    "capacity_violations": 0,
    "workload_violations": 0,
    "skill_violations": 0
  },
  "proof_status": "PROVEN_OPTIMAL"
}
```

---

## 5. Timeout Facts and Recalculated Numerical Checks

**Instance:** `PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023`  
**JSON File:** `experiments/p1/task_opt_21a/instances/PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023.json`  
**SHA-256:** `e84ecc810c0dbad1622a9ffa7429f559681e53163dfb8a15e85e8ccc39b9926d`

### 5.1 Verified Numerical Facts
- Tasks: $N = 100$. Resources: $M = 20$.
- Time limit: $30.0$ seconds.
- Solver termination status: `FEASIBLE` (Status 2).
- Solver-only runtime: $30,010.23\text{ ms}$. End-to-end runtime: $30,010.57\text{ ms}$.
- Recalculated objective: $5,332.8$.
- Best dual bound reported by CP-SAT: $279.1$.
- Duality gap:
  $$\text{Absolute Gap} = 5332.8 - 279.1 = \mathbf{5053.7}$$
  $$\text{Relative Gap (to bound)} = \frac{5053.7}{279.1} \approx \mathbf{1810.7\%}$$
  $$\text{Relative Gap (to objective)} = \frac{5053.7}{5332.8} \approx \mathbf{94.77\%}$$
- Tasks assigned: $93$. Tasks dropped: $7$.
- Drop penalty cost: $7 \times 500.0 = 3,500.0$. Assignment cost: $1,832.8$. Total: $5,332.8$.

### 5.2 Independent Pigeonhole Principle Evaluation
A claim was made in TASK_OPT_21B that 23 rare-skill tasks competed for 18 capacity, mandating at least 5 drops. This was independently evaluated from raw JSON:
1. **Rare Skills:** `security` and `cloud_arch`.
2. **Rare Resources:** Exactly 3 resources possess rare skills:
   - `R_000`: `['cloud_arch', 'data_engineering', 'frontend', 'qa_automation']`, capacity = 6.
   - `R_001`: `['cloud_arch', 'data_engineering', 'database', 'devops']`, capacity = 6.
   - `R_002`: `['backend', 'database', 'qa_automation', 'security']`, capacity = 6.
   - Total capacity of rare-skilled resources: $6 + 6 + 6 = \mathbf{18}$.
3. **Other Resources:** The remaining 17 resources possess disjoint skill subsets that contain neither `security` nor `cloud_arch`.
4. **Rare Task Demand:** Exactly 23 tasks in `required_skills` require either `security` (8 tasks) or `cloud_arch` (15 tasks).
5. **Eligibility Set:** Because skill satisfaction requires $S_{\text{req}}(t) \subseteq S_{\text{avail}}(r)$, none of these 23 tasks can be legally assigned to any of the 17 non-rare resources.
6. **Mathematical Conclusion:** By the Pigeonhole Principle on task-count capacity, at most 18 of these 23 tasks can be placed on real resources. Therefore, in **any feasible integer solution**, at least $23 - 18 = \mathbf{5}$ tasks must be assigned to `DROP`, imposing a minimum integer drop penalty contribution of $\ge 5 \times 500.0 = \mathbf{2,500.0}$.
7. The solver successfully assigned $93$ tasks and dropped $7$ tasks, respecting all constraints with zero violations.

---

## 6. Confirmed Findings versus Hypotheses

To preserve scientific rigor, claims regarding the timeout mechanism are classified into three strict evidentiary tiers:

### Tier 1: CONFIRMED
- The solver terminated with `FEASIBLE` upon reaching the 30.0s time limit (`max_time_in_seconds = 30.0`).
- The solution is valid and feasible with 0 capacity, workload, or skill violations.
- The dual bound reported by CP-SAT was $279.1$, while the best integer objective found was $5,332.8$.
- Proof status was correctly downgraded to `NONE` (never upgraded to optimal).
- At least 5 tasks are mathematically required to be dropped due to the Pigeonhole constraint on rare skill capacity.

### Tier 2: SUPPORTED_INFERENCE
- The massive gap ($5,053.7$) between the best integer solution and the dual bound indicates that CP-SAT's dual bounding mechanisms were loose on this specific instance.
- Dual bounds in integer optimization often struggle when high fixed penalties ($500.0$) interact with discrete knapsack constraints ($\sum w(t) \cdot x(t, r) \ge 5$).

### Tier 3: HYPOTHESIS
- *Hypothesis A:* The low dual bound of $279.1$ was caused specifically by a continuous LP relaxation assigning fractional values to drop variables.
- *Hypothesis B:* Presolve failed to deduce the 5-drop minimum due to dense skill-overlap graph structure.
- *Status:* Both hypotheses are plausible but cannot be confirmed without CP-SAT search logging (`solver.parameters.log_search_progress = True`), which was disabled during the deterministic pilot.

---

## 7. Cross-Surface Parity Scope Clarification

In `reports/task_opt_21a/pilot_validation_report.md` Section 7 and Section 11, the scope of cross-surface parity was explicitly clarified:

| Surface | Exact Execution Call | Status | Scope Boundary |
|:---|:---|:---:|:---|
| **Direct Solver** | `qit_solver.cp_sat.solve_cp_sat()` | **PARITY CONFIRMED** | Direct engine execution. |
| **Service Layer** | `qit_solver.service.solve(solver_id="cp_sat")` | **PARITY CONFIRMED** | Service orchestration, validator, proof minting. |
| **CLI** | `python3 -m qit_solver solve <file>` | **PARITY CONFIRMED** | Terminal CLI entry point and JSON output. |
| **REST API** | `client.post('/v1/solve')` | **PARITY CONFIRMED** | HTTP boundary, request envelope, evidence. |
| **Web Decision** | `client.post('/v1/decision/solve')` | **PARITY CONFIRMED** | **Backend API endpoint only.** Tested with loopback boundary protection (`base_url="http://127.0.0.1"`). **Did NOT test browser DOM, visual rendering, or interactive user sessions.** |

---

## 8. Regression and Focused Test Results

### 8.1 Focused Evidence Integrity Suite
Executed `tests/test_opt21c_evidence_integrity.py`:
- `test_pilot_results_and_manifest_hash_integrity`: **PASSED** (36/36 instance hashes match manifest).
- `test_memory_metric_consistency`: **PASSED** (354.37 MiB raw value verified; report consistency verified).
- `test_summary_metrics_aggregate_consistency`: **PASSED** (Exact recalculation of percentiles, rates, counts).
- `test_timeout_case_recalculated_gap_and_pigeonhole`: **PASSED** (Gap $5,053.7$; Pigeonhole $\ge 5$ drops verified).
- `test_evidence_retention_inventory_boundaries`: **PASSED** (Parity assignments verified; boundaries checked).
- `test_cross_surface_parity_scope_documented`: **PASSED** (Web backend scope verified).

**Result:** **6 / 6 PASSED** in 0.04s.

### 8.2 Baseline Regression Suite
Executed:
```bash
python3 -m pytest \
  tests/test_opt18a_cp_sat_pipeline.py \
  tests/test_cp_sat_solver.py \
  tests/test_api.py \
  tests/test_classical_heuristic_and_selector.py \
  tests/test_mvp06_json_web.py \
  tests/test_web.py \
  tests/test_api_evidence.py \
  tests/test_opt20a_skills_and_workload.py \
  tests/test_opt21a_pilot.py \
  tests/test_opt21c_evidence_integrity.py -q
```
**Result:** **125 passed, 1 warning** in 43.15s. Zero regressions.

---

## 9. Raw Evidence SHA-256 Verification

To guarantee that remediation did not alter any raw experimental records:

| File | Baseline SHA-256 | Current SHA-256 | Status |
|:---|:---:|:---:|:---:|
| `pilot_results.json` | `60b086a33c5444b8a252b74400455f81fb85f676785d988d448b6528c004e1e4` | `60b086a3...` | **BYTE-FOR-BYTE IDENTICAL** |
| `primary_runs_results.json` | `63fcac899d86176553e9c44efb3ee31c521594d5b74e6e6a9532a89304cda481` | `63fcac89...` | **BYTE-FOR-BYTE IDENTICAL** |
| `cross_surface_parity_results.json` | `559cd59b6c53872c75c072d18a70e7320c33cfabe193015b1f341bca4bfa25fc` | `559cd59b...` | **BYTE-FOR-BYTE IDENTICAL** |
| `adversarial_results.json` | `0a14885099c7fc909981574bab8e99fb257c8be44e9623d8c1e5b75b8308cd9c` | `0a148850...` | **BYTE-FOR-BYTE IDENTICAL** |
| `summary_metrics.json` | `169ca3ff9cdfa70a81e9e4e303639f4a1b3b0f655d4ac796aa25eb34334ee864` | `169ca3ff...` | **BYTE-FOR-BYTE IDENTICAL** |
| `pilot_manifest.json` | `3214b49d413c9ad1887326621accadb4aec52bf8811c41f68750555a40797b45` | `3214b49d...` | **BYTE-FOR-BYTE IDENTICAL** |
| `tests/test_opt21a_pilot.py` | `49be2166f36977a4206fb7f3217f9368abcf79d92d52bea6b1014514a4096048` | `49be2166...` | **BYTE-FOR-BYTE IDENTICAL** |

---

## 10. M3 Research Artifact Preservation

All 1,491 tracked M3 files were audited before and after execution:
- Total baseline M3 files: **1,491**
- Missing files: **0**
- SHA-256 hash mismatches: **0**
- Preservation rate: **100% byte-for-byte identical**

Git status verification:
- Git HEAD: `db02b815a43f83d2d6bfbf039bfaf82418bbcfa2` (unchanged).
- Staging index: empty (clean).
- Zero commits, pushes, or deployments created.

---

## 11. Remaining Limitations

1. **Non-Isolated Process Memory Measurement:**
   `resource.getrusage().ru_maxrss` remains a process-lifetime high-water mark. Fine-grained per-instance RSS profiling will require subprocess-isolated memory tracking in future benchmark tasks.
2. **Selective Assignment Retention:**
   Historical assignments are retained on disk for 4 cross-surface instances; full tables for the other 32 instances require deterministic solver reproduction.
3. **Solver Search Telemetry:**
   Detailed branching, presolve, and cut engine logs were not retained, leaving the exact algorithmic cause of the loose dual bound in `PILOT_SMALL_S4_MIXED_STRESS_SEED_20261023` as a supported inference rather than an isolated fact.

---

## 12. P1 Closure-Readiness Recommendation

With all narrative contradictions resolved, memory metrics corrected, Pigeonhole bounds rigorously verified, evidence retention boundaries transparently documented, and automated consistency tests established:

**Milestone P1 is officially READY_FOR_REVIEW for formal closure.**

**Recommended Next Step:**
- Proceed to **TASK_OPT_21D: Formal Milestone P1 Closure and Roadmap Transition**, updating canonical project state documentation (`PROJECT_STATE.md`) and preparing the charter for Milestone P2.
