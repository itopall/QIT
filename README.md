# QIT Solver MVP — Constrained Resource Allocation Foundation

QIT Solver provides an optimization platform and solver service for constrained resource allocation problems.

## Supported Problem Family

- `constrained_resource_allocation`

## Architecture

The `qit_solver` package separates:

1. **Problem Model & Parsing (`qit_solver.model`)**: Canonical dataclasses, JSON loaders, validation against malformed, duplicate, or contradictory definitions.
2. **Candidate & Independent Validator (`qit_solver.validator`)**: Independent solution evaluator that recalculates objective values, enforces capacities, checks structural completeness and eligibility, without trusting solver-reported objectives.
3. **Exact Reference Solver (`qit_solver.exact_reference`)**: Exhaustive classical solver with deterministic lexicographical tie-breaking for small reference instances.
4. **Service & Orchestration (`qit_solver.service`)**: High-level `solve()` API ensuring that candidate solutions pass independent validation before returning a structured `SolverResult`.
5. **Command-Line Interface (`qit_solver.cli`)**: CLI tool emitting structured JSON.

## Quickstart

### Running via CLI

Solve a problem JSON file:

```bash
python3 -m qit_solver solve examples/resource_allocation_sample.json
```

Output is emitted to `stdout` as structured JSON:

```json
{
  "problem_id": "example_resource_allocation_01",
  "problem_type": "constrained_resource_allocation",
  "solver_id": "exact_reference",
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
    "error_messages": []
  },
  "metadata": {
    "method": "exhaustive_enumeration",
    "tie_breaking": "lexicographical_ascending"
  }
}
```

### Python API Usage

```python
from qit_solver import load_problem_from_file, solve

problem = load_problem_from_file("examples/resource_allocation_sample.json")
result = solve(problem)

print("Feasible:", result.is_feasible)
print("Objective:", result.recalculated_objective)
print("Assignment:", result.assignment)
```

## Running Tests

```bash
python3 -m pytest tests/
```
