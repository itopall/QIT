"""Canonical problem definitions and JSON parsing/validation for QIT Solver."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from qit_solver.exceptions import ProblemValidationError

SUPPORTED_PROBLEM_FAMILIES = ("constrained_resource_allocation", "parallel_machine_scheduling")
DEFAULT_DROP_OPTION = "DROP"


def is_finite_number(val: Any) -> bool:
    """Return True if val is a finite real number (int or float, excluding bool, NaN, Inf)."""
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


@dataclass(frozen=True)
class ResourceAllocationProblem:
    """Canonical representation of a Constrained Resource Allocation problem."""

    problem_id: str
    problem_type: str
    tasks: List[str]
    resources: List[str]
    capacities: Dict[str, int]
    cost_matrix: Dict[str, Dict[str, float]]
    drop_enabled: bool = True
    drop_option: str = DEFAULT_DROP_OPTION
    drop_penalties: Optional[Dict[str, float]] = None
    task_eligibility: Optional[Dict[str, List[str]]] = None
    metadata: Optional[Dict[str, Any]] = None

    def __post_init__(self) -> None:
        """Validate problem invariants upon construction."""
        validate_resource_allocation_problem(self)

    @property
    def num_tasks(self) -> int:
        return len(self.tasks)

    @property
    def num_resources(self) -> int:
        return len(self.resources)

    @property
    def all_options(self) -> List[str]:
        """All possible assignment targets (resources + drop_option if drop_enabled)."""
        if self.drop_enabled:
            return list(self.resources) + [self.drop_option]
        return list(self.resources)

    def get_eligible_options(self, task: str) -> List[str]:
        """Return the allowed assignment options for a task."""
        if self.task_eligibility is not None and task in self.task_eligibility:
            return list(self.task_eligibility[task])
        return self.all_options

    def get_cost(self, task: str, option: str) -> float:
        """Return the assignment cost or drop penalty for (task, option)."""
        if self.drop_enabled and option == self.drop_option:
            if self.drop_penalties is not None and task in self.drop_penalties:
                return float(self.drop_penalties[task])
            if task in self.cost_matrix and option in self.cost_matrix[task]:
                return float(self.cost_matrix[task][option])
            raise ProblemValidationError(
                f"No drop penalty or cost specified for task '{task}' and drop option '{option}'"
            )

        if task not in self.cost_matrix or option not in self.cost_matrix[task]:
            raise ProblemValidationError(
                f"Missing cost for task '{task}' and resource '{option}'"
            )
        return float(self.cost_matrix[task][option])

    def to_dict(self) -> Dict[str, Any]:
        """Serialize problem to canonical dictionary."""
        d: Dict[str, Any] = {
            "problem_id": self.problem_id,
            "problem_type": self.problem_type,
            "tasks": list(self.tasks),
            "resources": list(self.resources),
            "capacities": dict(self.capacities),
            "cost_matrix": {t: dict(opts) for t, opts in self.cost_matrix.items()},
            "drop_enabled": self.drop_enabled,
            "drop_option": self.drop_option,
        }
        if self.drop_penalties is not None:
            d["drop_penalties"] = dict(self.drop_penalties)
        if self.task_eligibility is not None:
            d["task_eligibility"] = {t: list(opts) for t, opts in self.task_eligibility.items()}
        if self.metadata is not None:
            d["metadata"] = dict(self.metadata)
        return d


def validate_resource_allocation_problem(problem: ResourceAllocationProblem) -> None:
    """Explicitly validate a ResourceAllocationProblem instance."""
    # 1. problem_id
    if not isinstance(problem.problem_id, str) or not problem.problem_id.strip():
        raise ProblemValidationError("problem_id must be a non-empty string.")

    # 2. problem_type
    if problem.problem_type != "constrained_resource_allocation":
        raise ProblemValidationError(
            f"Unsupported problem_type '{problem.problem_type}'. Supported: {SUPPORTED_PROBLEM_FAMILIES}"
        )

    # 3. tasks
    if not isinstance(problem.tasks, (list, tuple)) or len(problem.tasks) == 0:
        raise ProblemValidationError("tasks must be a non-empty list.")
    task_set: Set[str] = set()
    for t in problem.tasks:
        if not isinstance(t, str) or not t.strip():
            raise ProblemValidationError(f"Invalid task ID '{t}'. Must be non-empty string.")
        if t in task_set:
            raise ProblemValidationError(f"Duplicate task ID detected: '{t}'.")
        task_set.add(t)

    # 4. resources
    if not isinstance(problem.resources, (list, tuple)) or len(problem.resources) == 0:
        raise ProblemValidationError("resources must be a non-empty list.")
    resource_set: Set[str] = set()
    for r in problem.resources:
        if not isinstance(r, str) or not r.strip():
            raise ProblemValidationError(f"Invalid resource ID '{r}'. Must be non-empty string.")
        if r in resource_set:
            raise ProblemValidationError(f"Duplicate resource ID detected: '{r}'.")
        resource_set.add(r)

    # 5. drop configuration
    if not isinstance(problem.drop_enabled, bool):
        raise ProblemValidationError(
            f"'drop_enabled' must be a boolean, got {type(problem.drop_enabled).__name__}: {problem.drop_enabled!r}."
        )
    if problem.drop_enabled:
        if not isinstance(problem.drop_option, str) or not problem.drop_option.strip():
            raise ProblemValidationError("drop_option must be a non-empty string.")
        if problem.drop_option in resource_set:
            raise ProblemValidationError(
                f"drop_option '{problem.drop_option}' collides with an existing real resource ID."
            )

    all_options_set = set(resource_set)
    if problem.drop_enabled:
        all_options_set.add(problem.drop_option)

    # 6. capacities
    if not isinstance(problem.capacities, dict):
        raise ProblemValidationError("capacities must be a dictionary.")
    for r in problem.resources:
        if r not in problem.capacities:
            raise ProblemValidationError(f"Missing capacity for resource '{r}'.")
        cap = problem.capacities[r]
        if not isinstance(cap, int) or isinstance(cap, bool):
            raise ProblemValidationError(f"Capacity for resource '{r}' must be an integer, got {type(cap)}.")
        if cap < 0:
            raise ProblemValidationError(f"Capacity for resource '{r}' cannot be negative: {cap}.")
    for r in problem.capacities:
        if r not in resource_set:
            raise ProblemValidationError(f"Unknown resource '{r}' in capacities.")

    # 7. task eligibility (if present)
    if problem.task_eligibility is not None:
        if not isinstance(problem.task_eligibility, dict):
            raise ProblemValidationError("task_eligibility must be a dictionary.")
        for t, allowed in problem.task_eligibility.items():
            if t not in task_set:
                raise ProblemValidationError(f"Unknown task '{t}' in task_eligibility.")
            if not isinstance(allowed, (list, tuple)) or len(allowed) == 0:
                raise ProblemValidationError(f"Eligibility list for task '{t}' must be non-empty.")
            seen_opts: Set[str] = set()
            for opt in allowed:
                if not isinstance(opt, str) or opt not in all_options_set:
                    raise ProblemValidationError(
                        f"Unknown option '{opt}' in eligibility list for task '{t}'."
                    )
                if opt in seen_opts:
                    raise ProblemValidationError(
                        f"Duplicate option '{opt}' in eligibility list for task '{t}'."
                    )
                seen_opts.add(opt)

    # If DROP is disabled, check if total capacity is sufficient for all tasks or eligibility is strictly impossible
    if not problem.drop_enabled:
        total_cap = sum(problem.capacities[r] for r in problem.resources)
        if total_cap < len(problem.tasks):
            raise ProblemValidationError(
                f"Impossible problem: total capacity {total_cap} is less than {len(problem.tasks)} tasks and DROP is disabled."
            )

    # 8. cost matrix and drop penalties
    if not isinstance(problem.cost_matrix, dict):
        raise ProblemValidationError("cost_matrix must be a dictionary.")

    for t, task_costs in problem.cost_matrix.items():
        if not isinstance(task_costs, dict):
            raise ProblemValidationError(f"cost_matrix[{t}] must be a dictionary.")
        for opt, cost_val in task_costs.items():
            if not is_finite_number(cost_val):
                raise ProblemValidationError(
                    f"Cost for task '{t}', option '{opt}' must be a finite numeric value, got {cost_val!r}."
                )

    for t in problem.tasks:
        if t not in problem.cost_matrix:
            raise ProblemValidationError(f"Missing cost_matrix entry for task '{t}'.")
        task_costs = problem.cost_matrix[t]

        # Determine what options this task can take
        allowed_opts = (
            problem.task_eligibility[t]
            if problem.task_eligibility and t in problem.task_eligibility
            else list(all_options_set)
        )

        for opt in allowed_opts:
            if opt == problem.drop_option and problem.drop_enabled:
                # Check if drop penalty is in drop_penalties or cost_matrix
                has_penalty = (problem.drop_penalties is not None and t in problem.drop_penalties)
                has_cost = (opt in task_costs)
                if not has_penalty and not has_cost:
                    raise ProblemValidationError(
                        f"Missing drop penalty/cost for task '{t}'."
                    )
            else:
                if opt not in task_costs:
                    raise ProblemValidationError(
                        f"Missing cost for task '{t}' and option '{opt}'."
                    )

    # Validate drop_penalties structure if provided
    if problem.drop_penalties is not None:
        if not isinstance(problem.drop_penalties, dict):
            raise ProblemValidationError("drop_penalties must be a dictionary.")
        for t, penalty in problem.drop_penalties.items():
            if t not in task_set:
                raise ProblemValidationError(f"Unknown task '{t}' in drop_penalties.")
            if not is_finite_number(penalty):
                raise ProblemValidationError(
                    f"Drop penalty for task '{t}' must be a finite numeric value, got {penalty!r}."
                )


def _parse_resource_allocation_dict(data: Mapping[str, Any]) -> ResourceAllocationProblem:
    """Parse a problem dictionary into a ResourceAllocationProblem.

    Supports both standard schema and M2 benchmark instance schema.
    """
    if not isinstance(data, dict):
        raise ProblemValidationError("Problem definition must be a dictionary.")

    # Check for M2 instance schema vs standard schema
    # In M2: "problem_family": "constrained_resource_allocation", "assignment_cost_matrix": {...}, etc.
    problem_type = data.get("problem_type") or data.get("problem_family")
    if not problem_type:
        raise ProblemValidationError("Missing 'problem_type' or 'problem_family' in problem data.")

    problem_id = data.get("problem_id") or data.get("accepted_instance_id") or data.get("instance_id")
    if not problem_id:
        raise ProblemValidationError("Missing 'problem_id' in problem data.")

    # Extract tasks
    tasks: List[str]
    if "tasks" in data:
        raw_tasks = data["tasks"]
        if not isinstance(raw_tasks, list):
            raise ProblemValidationError("'tasks' must be a list.")
        tasks = [str(t) for t in raw_tasks]
    elif "num_tasks" in data:
        n = data["num_tasks"]
        if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
            raise ProblemValidationError(f"num_tasks must be a positive integer, got {n}.")
        tasks = [str(i) for i in range(n)]
    else:
        # Check keys in cost matrix
        matrix = data.get("cost_matrix") or data.get("assignment_cost_matrix")
        if isinstance(matrix, dict):
            tasks = list(matrix.keys())
        else:
            raise ProblemValidationError("Unable to determine tasks: neither 'tasks' nor 'cost_matrix' provided.")

    # Resources & Drop option
    drop_option = data.get("drop_option", DEFAULT_DROP_OPTION)
    if "drop_enabled" in data:
        raw_drop_enabled = data["drop_enabled"]
        if not isinstance(raw_drop_enabled, bool):
            raise ProblemValidationError(
                f"'drop_enabled' must be a boolean, got {type(raw_drop_enabled).__name__}: {raw_drop_enabled!r}."
            )
        drop_enabled = raw_drop_enabled
    else:
        drop_enabled = True

    resources: List[str]
    if "resources" in data:
        raw_res = data["resources"]
        if not isinstance(raw_res, list):
            raise ProblemValidationError("'resources' must be a list.")
        resources = [str(r) for r in raw_res]
    elif "capacities" in data and isinstance(data["capacities"], dict):
        resources = [str(r) for r in data["capacities"].keys() if r != drop_option]
    elif "options" in data and isinstance(data["options"], list):
        resources = [str(o) for o in data["options"] if o != drop_option]
    else:
        raise ProblemValidationError("Unable to determine resources: neither 'resources' nor 'capacities' provided.")

    # Capacities
    capacities_raw = data.get("capacities")
    if not isinstance(capacities_raw, dict):
        raise ProblemValidationError("Missing 'capacities' dictionary.")
    capacities = {str(r): val for r, val in capacities_raw.items() if r != drop_option}

    # Cost matrix
    cost_matrix_raw = data.get("cost_matrix") or data.get("assignment_cost_matrix")
    if not isinstance(cost_matrix_raw, dict):
        raise ProblemValidationError("Missing 'cost_matrix' or 'assignment_cost_matrix'.")
    cost_matrix = {}
    for t, opts in cost_matrix_raw.items():
        if not isinstance(opts, dict):
            raise ProblemValidationError(f"cost_matrix[{t}] must be a dictionary.")
        row: Dict[str, float] = {}
        for opt, val in opts.items():
            if not is_finite_number(val):
                raise ProblemValidationError(
                    f"Cost for task '{t}', option '{opt}' must be a finite numeric value, got {val!r}."
                )
            row[str(opt)] = float(val)
        cost_matrix[str(t)] = row

    # Drop penalties
    drop_penalties_raw = data.get("drop_penalties")
    drop_penalties: Optional[Dict[str, float]] = None
    if drop_penalties_raw is not None:
        if not isinstance(drop_penalties_raw, dict):
            raise ProblemValidationError("'drop_penalties' must be a dictionary.")
        drop_penalties = {}
        for t, val in drop_penalties_raw.items():
            if not is_finite_number(val):
                raise ProblemValidationError(
                    f"Drop penalty for task '{t}' must be a finite numeric value, got {val!r}."
                )
            drop_penalties[str(t)] = float(val)

    # Task eligibility
    task_eligibility_raw = data.get("task_eligibility")
    task_eligibility: Optional[Dict[str, List[str]]] = None
    if task_eligibility_raw is not None:
        if isinstance(task_eligibility_raw, dict):
            task_eligibility = {str(t): [str(opt) for opt in opts] for t, opts in task_eligibility_raw.items()}
        else:
            raise ProblemValidationError("'task_eligibility' must be a dictionary.")

    metadata = data.get("metadata")
    if metadata is not None and not isinstance(metadata, dict):
        raise ProblemValidationError("'metadata' must be a dictionary.")

    return ResourceAllocationProblem(
        problem_id=str(problem_id),
        problem_type=str(problem_type),
        tasks=tasks,
        resources=resources,
        capacities=capacities,
        cost_matrix=cost_matrix,
        drop_enabled=drop_enabled,
        drop_option=str(drop_option),
        drop_penalties=drop_penalties,
        task_eligibility=task_eligibility,
        metadata=metadata,
    )


def parse_problem_dict(data: Mapping[str, Any]):
    """The single input dispatch boundary for supported problem families."""
    if not isinstance(data, dict):
        raise ProblemValidationError("Problem definition must be a dictionary.")
    family = data.get("problem_type", data.get("problem_family"))
    if family == "parallel_machine_scheduling":
        from qit_solver.scheduling import parse_scheduling_dict
        return parse_scheduling_dict(data)
    if family == "constrained_resource_allocation":
        from qit_solver.scheduling import is_calendar_intent_key
        calendar_fields = [key for key in data if is_calendar_intent_key(key) or key in ("horizon", "time_unit")]
        if calendar_fields:
            raise ProblemValidationError(f"Calendar fields are unsupported for constrained_resource_allocation: {calendar_fields}")
        return _parse_resource_allocation_dict(data)
    raise ProblemValidationError(f"Unsupported problem_type {family!r}. Supported: {SUPPORTED_PROBLEM_FAMILIES}")


def load_problem_from_json(json_content: str):
    """Parse problem from a JSON string."""
    try:
        data = json.loads(json_content)
    except json.JSONDecodeError as exc:
        raise ProblemValidationError(f"Invalid JSON string: {exc}") from exc
    return parse_problem_dict(data)


def load_problem_from_file(file_path: str) -> ResourceAllocationProblem:
    """Read and parse problem from a JSON file path."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise ProblemValidationError(f"Invalid JSON in file '{file_path}': {exc}") from exc
    except OSError as exc:
        raise ProblemValidationError(f"Failed to read file '{file_path}': {exc}") from exc
    return parse_problem_dict(data)
