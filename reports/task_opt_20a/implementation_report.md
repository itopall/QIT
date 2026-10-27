# QIT — TASK_OPT_20A: Milestone P1 Implementation Report
## Skill Compatibility & Workload Bounds for CP-SAT

**Date:** 2026-10-27  
**Milestone:** P1  
**Baseline HEAD:** `7307237b4f69f1ceb9d4a122b83c80faed084005`  
**Status:** IMPLEMENTED & VERIFIED (READY_FOR_REVIEW)  

---

## 1. Executive Summary

Milestone P1 introduces two capabilities to the production CP-SAT resource allocation solver while strictly preserving backwards compatibility with Milestone L4:

1. **Skill Compatibility (`required_skills` / `available_skills`):**
   - Each task can require a set of skills ($S_{\text{req}}(t)$).
   - Each resource provides a set of skills ($S_{\text{avail}}(r)$).
   - A task $t$ can only be assigned to resource $r$ if $S_{\text{req}}(t) \subseteq S_{\text{avail}}(r)$.
   - The uncapacitated `DROP` option requires no skills and is exempt from skill checks.

2. **Workload Bounds (`task_workload` / `min_workload` / `max_workload`):**
   - Each task generates an integer workload $w(t)$ (defaulting to 1 if unspecified).
   - Each real resource can have integer bounds: $\text{min\_workload}(r) \le \sum_{t} w(t) \cdot x(t, r) \le \text{max\_workload}(r)$.
   - `DROP` option is exempt from workload bounds and dropped tasks do not contribute to any resource's workload.
   - Resource capacity (task count limit) and workload bounds (weighted sum limits) are enforced as dual independent constraints.

3. **Verification & Proof Integrity:**
   - Independent validator (`validate_candidate_solution`) independently re-evaluates skill compatibility and workload bounds without trusting solver output.
   - Proof minting (`proof_status`) strictly guarantees that `VALIDATED_PROVEN_OPTIMAL` is never minted if independent validation fails.
   - 100% pass on 20/20 new P1 test matrix cases (`T01`–`T20`).
   - 100% pass on all 94/94 baseline L4 regression tests (total 114 passed).

---

## 2. Schema and Model Extensions

### 2.1 Problem Definition (`qit_solver/model.py`)
Extended `ResourceAllocationProblem` dataclass with optional fields:
- `required_skills: Optional[Dict[str, List[str]]] = None`
- `available_skills: Optional[Dict[str, List[str]]] = None`
- `task_workload: Optional[Dict[str, int]] = None`
- `min_workload: Optional[Dict[str, int]] = None`
- `max_workload: Optional[Dict[str, int]] = None`

### 2.2 Invariant & Validation Rules
- **Non-negativity:** Workload values and bounds must be non-negative integers (`w >= 0`, integer type, not boolean).
- **Skill Types:** Skills must be sequences of non-empty strings. Empty skill lists `[]` are permitted and signify unconstrained compatibility.
- **Deduplication:** Repeated skill entries (e.g. `['python', 'python']`) are cleanly deduplicated preserving uniqueness.
- **Bound Consistency:** If both `min_workload` and `max_workload` are defined for a resource, $\text{min\_workload}(r) \le \text{max\_workload}(r)$ is enforced; violation raises `ProblemValidationError` (HTTP 400).
- **Aliases:** Parser accepts canonical and common aliases (`task_skills`, `resource_skills`, `skills`, `workload`, `workloads`, `task_workloads`, `min_workloads`, `max_workloads`).

---

## 3. CP-SAT Mathematical Formulation

In `qit_solver/cp_sat.py`:
- **Decision Variables:** $x(t, o) \in \{0, 1\}$ defined only for $o \in \text{eligible}(t)$ such that `is_skill_compatible(t, o)` holds. Incompatible (task, resource) pairs are excluded from variable creation.
- **Immediate Infeasibility:** If any task has no eligible and skill-compatible options, the model is flagged immediately infeasible ($0 == 1$).
- **Assignment Constraint:** $\sum_{o \in \text{eligible}(t) \land \text{compatible}(t, o)} x(t, o) = 1, \quad \forall t \in \text{tasks}$.
- **Capacity Constraint:** $\sum_{t} x(t, r) \le \text{capacity}(r), \quad \forall r \in \text{resources}$.
- **Workload Constraints:**
  $$\text{min\_workload}(r) \le \sum_{t : (t, r) \in x} w(t) \cdot x(t, r) \le \text{max\_workload}(r), \quad \forall r \in \text{resources}$$
- **Objective:** $\min \sum_{t, o} c(t, o) \cdot x(t, o)$ with exact rational scaling.

---

## 4. Independent Validation and Optimality Proofs

In `qit_solver/validator.py`:
- `ValidationReport` tracks `resource_workload`, `workload_violations`, and `total_workload_violations`.
- `validate_candidate_solution`:
  - Validates $S_{\text{req}}(t) \subseteq S_{\text{avail}}(r)$ for each assigned real resource.
  - Aggregates actual workload on each resource excluding dropped tasks.
  - Validates $\text{min\_workload}(r) \le \text{load}(r) \le \text{max\_workload}(r)$.
  - Any violation marks `is_feasible = False` and `validation_status = "INFEASIBLE"`.

In `qit_solver/optimality.py`:
- `optimality_scope(problem)` dynamically includes `"skill_compatibility"` and `"workload_bounds"` in `enforced_constraints` whenever defined on the problem.
- `proof_status` confirms independent validation is `VALID` and objective matches before granting `PROVEN_OPTIMAL`.

---

## 5. Test Matrix Verification (`tests/test_opt20a_skills_and_workload.py`)

| ID | Description | Result |
|:---|:---|:---:|
| **T01** | Backward compatibility with baseline L4 (no new fields) | **PASS** |
| **T02** | Basic skill compatibility match | **PASS** |
| **T03** | Unskilled resource rejection (routing to alternative or DROP) | **PASS** |
| **T04** | Multi-skill subset requirement check | **PASS** |
| **T05** | Empty skill lists (freely compatible) | **PASS** |
| **T06** | Duplicate skills deduplication | **PASS** |
| **T07** | Invalid skill types rejected with `ProblemValidationError` (400) | **PASS** |
| **T08** | Max workload bound compliance | **PASS** |
| **T09** | Min workload bound compliance | **PASS** |
| **T10** | `min_workload > max_workload` validation rejection (400) | **PASS** |
| **T11** | Negative workload and float rejection (400) | **PASS** |
| **T12** | Impossible min workload leads to `InfeasibleAllocationError` (422) | **PASS** |
| **T13** | Dropped tasks excluded from resource workload | **PASS** |
| **T14** | Capacity and workload dual independent enforcement | **PASS** |
| **T15** | CLI execution via `python3 -m qit_solver solve` | **PASS** |
| **T16** | REST API `/v1/solve` execution with new fields | **PASS** |
| **T17** | Web JSON solve/compare contract with evidence and optimality scope | **PASS** |
| **T18** | Independent validator directly catches skill and workload violations | **PASS** |
| **T19** | `VALIDATED_PROVEN_OPTIMAL` is never minted on invalid solutions | **PASS** |
| **T20** | Deterministic repeatability with seed | **PASS** |

---

## 6. Regression Testing Summary

- Baseline L4 Suite (`test_opt18a_cp_sat_pipeline.py`, `test_cp_sat_solver.py`, `test_api.py`, `test_classical_heuristic_and_selector.py`, `test_mvp06_json_web.py`, `test_web.py`, `test_api_evidence.py`): **94 / 94 PASS**
- Milestone P1 Suite (`test_opt20a_skills_and_workload.py`): **20 / 20 PASS**
- **Total:** **114 / 114 PASS** (0 failures, 1 deprecation warning from httpx).
- Working tree preserves all Milestone M3 files and git history without commit or push.
