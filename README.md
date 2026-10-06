# QIT Solver MVP — Constrained Resource Allocation Engine

QIT Solver provides a production-oriented optimization platform and solver service for constrained resource allocation problems.

## Supported Problem Family

- `constrained_resource_allocation`

## Architecture

The `qit_solver` package separates:

1. **Problem Model & Parsing (`qit_solver.model`)**: Canonical dataclasses, JSON loaders, validation against malformed, duplicate, or contradictory definitions.
2. **Candidate & Independent Validator (`qit_solver.validator`)**: Independent solution evaluator that recalculates objective values, enforces capacities, checks structural completeness and eligibility, without trusting solver-reported objectives. All solvers are subject to this identical validation boundary.
3. **Exact Reference Solver (`qit_solver.exact_reference`)**: Exhaustive classical solver with deterministic lexicographical tie-breaking for small reference instances where guaranteed global optimum is safe to compute.
4. **Classical Heuristic Solver (`qit_solver.classical_heuristic`)**: Scalable classical solver employing deterministic multi-start local search with bounded evaluation budgets, adaptive penalties, 1-opt local moves, and 2-opt swaps. Operates completely independently of the exact optimum.
5. **Deterministic Solver Selector (`qit_solver.selector`)**: Explainable selection policy computing safe search-space estimates `product(len(eligible_options_for_task))`. Small instances (below threshold) route to `exact_reference`; larger instances route to `classical_heuristic`.
6. **Service & Orchestration (`qit_solver.service`)**: High-level `solve()` API with automatic solver selection (`solver_id="auto"`), exact safety guards preventing accidental massive enumeration, and mandatory independent validation.
7. **Command-Line Interface (`qit_solver.cli`)**: CLI tool supporting auto selection, explicit overrides (`--solver`), safety threshold tuning, and deliberate opt-in for exact enumeration (`--allow-unsafe-exact`).

## Quickstart

### Running via CLI

Solve a problem JSON file using default automatic selection:

```bash
python3 -m qit_solver solve examples/resource_allocation_sample.json
```

Explicitly override solver selection:

```bash
# Force classical heuristic
python3 -m qit_solver solve examples/resource_allocation_sample.json --solver classical_heuristic

# Force exact reference solver
python3 -m qit_solver solve examples/resource_allocation_sample.json --solver exact_reference
```

If an instance exceeds the exact solver safety guard (default 50,000 combinations), accidental exhaustive enumeration is blocked. To force execution:

```bash
python3 -m qit_solver solve large_problem.json --solver exact_reference --allow-unsafe-exact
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
    "objective_integrity_status": "MATCH",
    "is_objective_consistent": true,
    "error_messages": []
  },
  "objective_integrity_status": "MATCH",
  "is_objective_consistent": true,
  "metadata": {
    "method": "exhaustive_enumeration",
    "tie_breaking": "lexicographical_ascending",
    "requested_solver": "auto",
    "selected_solver": "exact_reference",
    "estimated_exact_search_space": 36,
    "exact_selection_threshold": 10000,
    "selection_reason": "Estimated exact search space (36) is within configured threshold (10000). Using exact_reference for global optimality."
  }
}
```

### Python API Usage

```python
from qit_solver import load_problem_from_file, solve

problem = load_problem_from_file("examples/resource_allocation_sample.json")

# Default: automatic solver selection and independent validation
result = solve(problem)

print("Selected solver:", result.metadata["selected_solver"])
print("Feasible:", result.is_feasible)
print("Objective:", result.recalculated_objective)
print("Assignment:", result.assignment)
```

## Running Tests

```bash
python3 -m pytest tests/
```
