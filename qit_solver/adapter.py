"""Solver adapter abstraction and concrete adapters for QIT Solver."""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Any, Dict, Optional

from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.constants import (
    ADAPTIVE_LNS_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    CP_SAT_SOLVER_ID,
    DEFAULT_ADAPTIVE_LNS_BUDGET,
    DEFAULT_ADAPTIVE_LNS_MODE,
    DEFAULT_ADAPTIVE_LNS_POLICY,
    DEFAULT_ADAPTIVE_LNS_SEED,
    DEFAULT_ADAPTIVE_LNS_TIME_LIMIT,
    DEFAULT_QUANTUM_MAX_QUBITS,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)
from qit_solver.cp_sat import is_ortools_available, solve_cp_sat
from qit_solver.exact_reference import solve_exact_reference
from qit_solver.exceptions import InfeasibleAllocationError, SolverExecutionError
from qit_solver.model import ResourceAllocationProblem
from qit_solver.scheduling import (EXACT_SAFETY_BOUND, SchedulingProblem,
                                   estimate_exact_complexity, solve_scheduling_exact,
                                   solve_scheduling_heuristic, solve_scheduling_cp_sat)
from qit_solver.validator import CandidateAssignment


def _get_quantum_candidate() -> Any:
    """Lazily load quantum_candidate only when QuantumLocalAdapter.solve runs."""
    fn = globals().get("quantum_candidate")
    if fn is None:
        from qit_solver.quantum_search import quantum_candidate as _quantum_candidate
        return _quantum_candidate
    return fn


def _get_random_candidate() -> Any:
    """Lazily load random_candidate only when RandomRaw/RandomRepairedAdapter.solve runs."""
    fn = globals().get("random_candidate")
    if fn is None:
        from qit_solver.random_search import random_candidate as _random_candidate
        return _random_candidate
    return fn


def __getattr__(name: str) -> Any:
    if name == "quantum_candidate":
        return _get_quantum_candidate()
    if name == "random_candidate":
        return _get_random_candidate()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")



@dataclass(frozen=True)
class SolverCapability:
    """Capability descriptor and problem feasibility check."""

    can_solve: bool
    reason: Optional[str] = None


class SolverAdapter(abc.ABC):
    """Common solver adapter contract for QIT solvers."""

    @property
    @abc.abstractmethod
    def solver_id(self) -> str:
        """Stable solver identifier."""

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation",)

    @abc.abstractmethod
    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        """Capability and structural feasibility check for a problem."""

    @abc.abstractmethod
    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        """Execute solver and return candidate assignment with solver provenance."""


class ExactReferenceAdapter(SolverAdapter):
    """Adapter wrapping the exact classical reference solver."""

    @property
    def solver_id(self) -> str:
        return EXACT_REFERENCE_SOLVER_ID

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation", "parallel_machine_scheduling")

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type not in self.supported_problem_families:
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for exact solver.",
            )
        if problem.problem_type == "parallel_machine_scheduling":
            if getattr(problem, "has_multi_operations", lambda: False)():
                return SolverCapability(False, "Exact reference does not support multi-operation scheduling; use cp_sat")
            if estimate_exact_complexity(problem) > EXACT_SAFETY_BOUND:
                return SolverCapability(False, f"Scheduling exact safety bound {EXACT_SAFETY_BOUND} exceeded")
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        if problem.problem_type == "parallel_machine_scheduling":
            cfg = config or {}
            obj = cfg.get("objective", "makespan")
            return solve_scheduling_exact(problem, objective=obj)
        candidate = solve_exact_reference(problem)
        # Ensure solver provenance is explicit and immutable
        return CandidateAssignment(
            assignment=candidate.assignment,
            solver_reported_objective=candidate.solver_reported_objective,
            solver_id=self.solver_id,
            solver_status=candidate.solver_status or "OPTIMAL",
            metadata=candidate.metadata,
        )


class ClassicalHeuristicAdapter(SolverAdapter):
    """Adapter wrapping the classical heuristic solver."""

    @property
    def solver_id(self) -> str:
        return CLASSICAL_HEURISTIC_SOLVER_ID

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation", "parallel_machine_scheduling")

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type not in self.supported_problem_families:
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for heuristic solver.",
            )
        if problem.problem_type == "parallel_machine_scheduling":
            if getattr(problem, "has_multi_operations", lambda: False)():
                return SolverCapability(False, "Classical heuristic does not support multi-operation scheduling; use cp_sat")
            if getattr(problem, "has_setup_times", lambda: False)():
                return SolverCapability(False, "Classical heuristic does not support sequence-dependent setup times; use cp_sat")
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        if problem.problem_type == "parallel_machine_scheduling":
            return solve_scheduling_heuristic(problem)
        cfg = config or {}
        max_restarts = cfg.get("max_restarts", 5)
        max_iterations = cfg.get("max_iterations_per_restart", 500)
        seeds = cfg.get("seeds", None)
        max_pair_evals = cfg.get("max_pair_evaluations_per_restart", None)

        candidate = solve_classical_heuristic(
            problem,
            max_restarts=max_restarts,
            max_iterations_per_restart=max_iterations,
            seeds=seeds,
            max_pair_evaluations_per_restart=max_pair_evals,
        )
        # Ensure solver provenance is explicit and immutable
        return CandidateAssignment(
            assignment=candidate.assignment,
            solver_reported_objective=candidate.solver_reported_objective,
            solver_id=self.solver_id,
            solver_status=candidate.solver_status or "SUCCESS",
            metadata=candidate.metadata,
        )


class QuantumLocalAdapter(SolverAdapter):
    """Adapter wrapping the local quantum simulator pipeline.

    Passes through:
    canonical problem -> binary optimization encoding -> local simulation/sampling -> canonical decoding.

    Does NOT call exact reference, classical heuristic, or known optimum.
    """

    def __init__(
        self,
        max_qubits: int = DEFAULT_QUANTUM_MAX_QUBITS,
        solver_id: str = QUANTUM_LOCAL_SOLVER_ID,
        enable_repair: Optional[bool] = None,
    ) -> None:
        self._max_qubits = max_qubits
        self._solver_id = solver_id
        self._enable_repair = enable_repair

    @property
    def solver_id(self) -> str:
        return self._solver_id

    @property
    def max_qubits(self) -> int:
        return self._max_qubits

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type != "constrained_resource_allocation":
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for quantum solver.",
            )

        # Estimate number of logical variables
        total_vars = sum(len(problem.get_eligible_options(t)) for t in problem.tasks)
        if total_vars > self._max_qubits:
            return SolverCapability(
                can_solve=False,
                reason=(
                    f"Problem requires {total_vars} logical qubits/variables, exceeding quantum-local "
                    f"capability limit of {self._max_qubits} qubits."
                ),
            )

        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        cap = self.can_solve(problem)
        if not cap.can_solve:
            return CandidateAssignment(
                assignment={},
                solver_reported_objective=None,
                solver_id=self.solver_id,
                solver_status="INCAPABLE",
                metadata={"error": cap.reason},
            )

        cfg = dict(config or {})
        if self._enable_repair is not None:
            cfg.setdefault("enable_classical_repair", self._enable_repair)
        result = _get_quantum_candidate()(problem, cfg)
        if result.solver_id != self._solver_id:
            return CandidateAssignment(
                assignment=result.assignment,
                solver_reported_objective=result.solver_reported_objective,
                solver_id=self._solver_id,
                solver_status=result.solver_status,
                metadata=result.metadata,
            )
        return result


class RandomRawAdapter(SolverAdapter):
    """Adapter wrapping the uniform random sampling control solver (raw / without repair)."""

    def __init__(self, max_qubits: int = DEFAULT_QUANTUM_MAX_QUBITS) -> None:
        self._max_qubits = max_qubits

    @property
    def solver_id(self) -> str:
        return RANDOM_RAW_SOLVER_ID

    @property
    def max_qubits(self) -> int:
        return self._max_qubits

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type != "constrained_resource_allocation":
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for random sampling solver.",
            )

        total_vars = sum(len(problem.get_eligible_options(t)) for t in problem.tasks)
        if total_vars > self._max_qubits:
            return SolverCapability(
                can_solve=False,
                reason=(
                    f"Problem requires {total_vars} logical variables, exceeding capability limit of {self._max_qubits}."
                ),
            )

        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        cap = self.can_solve(problem)
        if not cap.can_solve:
            return CandidateAssignment(
                assignment={},
                solver_reported_objective=None,
                solver_id=self.solver_id,
                solver_status="INCAPABLE",
                metadata={"error": cap.reason},
            )

        cfg = dict(config or {})
        cfg.setdefault("enable_classical_repair", False)
        return _get_random_candidate()(problem, config=cfg, solver_id=self.solver_id)


class RandomRepairedAdapter(SolverAdapter):
    """Adapter wrapping the uniform random sampling control solver with classical repair."""

    def __init__(self, max_qubits: int = DEFAULT_QUANTUM_MAX_QUBITS) -> None:
        self._max_qubits = max_qubits

    @property
    def solver_id(self) -> str:
        return RANDOM_REPAIRED_SOLVER_ID

    @property
    def max_qubits(self) -> int:
        return self._max_qubits

    def can_solve(self, problem: ResourceAllocationProblem) -> SolverCapability:
        if problem.problem_type != "constrained_resource_allocation":
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for random sampling solver.",
            )

        total_vars = sum(len(problem.get_eligible_options(t)) for t in problem.tasks)
        if total_vars > self._max_qubits:
            return SolverCapability(
                can_solve=False,
                reason=(
                    f"Problem requires {total_vars} logical variables, exceeding capability limit of {self._max_qubits}."
                ),
            )

        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        cap = self.can_solve(problem)
        if not cap.can_solve:
            return CandidateAssignment(
                assignment={},
                solver_reported_objective=None,
                solver_id=self.solver_id,
                solver_status="INCAPABLE",
                metadata={"error": cap.reason},
            )

        cfg = dict(config or {})
        cfg.setdefault("enable_classical_repair", True)
        return _get_random_candidate()(problem, config=cfg, solver_id=self.solver_id)


class CPSATSolverAdapter(SolverAdapter):
    """Adapter wrapping Google OR-Tools CP-SAT for constrained resource allocation and scheduling."""

    @property
    def solver_id(self) -> str:
        return CP_SAT_SOLVER_ID

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation", "parallel_machine_scheduling")

    def can_solve(self, problem: Any) -> SolverCapability:
        if problem.problem_type not in self.supported_problem_families:
            return SolverCapability(
                can_solve=False,
                reason=f"Unsupported problem type '{problem.problem_type}' for CP-SAT solver.",
            )
        if not is_ortools_available():
            return SolverCapability(
                can_solve=False,
                reason="Google OR-Tools (ortools) is not installed or unavailable.",
            )
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: Any,
        config: Optional[Dict[str, Any]] = None,
    ) -> Any:
        cap = self.can_solve(problem)
        if not cap.can_solve:
            if getattr(problem, "problem_type", None) == "parallel_machine_scheduling":
                raise SolverExecutionError(cap.reason or "CP-SAT cannot solve scheduling problem")
            return CandidateAssignment(
                assignment=None,
                solver_reported_objective=None,
                solver_id=self.solver_id,
                solver_status="INCAPABLE",
                metadata={"error": cap.reason},
            )
        if problem.problem_type == "parallel_machine_scheduling":
            return solve_scheduling_cp_sat(problem, config=config)
        return solve_cp_sat(problem, config=config)


ADAPTIVE_LNS_STOP_STEP_BUDGET = "STEP_BUDGET"
ADAPTIVE_LNS_STOP_WALL_BUDGET = "WALL_BUDGET"
ADAPTIVE_LNS_STOP_CONSERVATIVE_GUARD = "CONSERVATIVE_GUARD"


def adaptive_lns_stop_reason(result: Any) -> str:
    """Derive why an adaptive LNS campaign stopped from its result flags.

    STEP_BUDGET means the step budget ran out before the wall budget (issue #330);
    CONSERVATIVE_GUARD means the next step was predicted not to fit in the remaining wall budget.
    Inconsistent or missing flags raise instead of guessing.
    """
    step = bool(getattr(result, "step_budget_exhausted", False))
    wall = bool(getattr(result, "stopped_by_wall_budget", False))
    guard = bool(getattr(result, "stopped_by_conservative_guard", False))
    if step and not wall and not guard:
        return ADAPTIVE_LNS_STOP_STEP_BUDGET
    if wall and not step:
        return ADAPTIVE_LNS_STOP_CONSERVATIVE_GUARD if guard else ADAPTIVE_LNS_STOP_WALL_BUDGET
    raise ValueError(
        f"Inconsistent adaptive LNS stop flags: step_budget_exhausted={step}, "
        f"stopped_by_wall_budget={wall}, stopped_by_conservative_guard={guard}"
    )


class AdaptiveLNSAdapter(SolverAdapter):
    """Adapter wrapping Google OR-Tools CP-SAT powered Adaptive LNS (Matched)."""

    def __init__(self, solver_id: str = ADAPTIVE_LNS_SOLVER_ID) -> None:
        self._solver_id = solver_id

    @property
    def solver_id(self) -> str:
        return self._solver_id

    @property
    def supported_problem_families(self) -> tuple[str, ...]:
        return ("constrained_resource_allocation",)

    def can_solve(self, problem: Any) -> SolverCapability:
        problem_type = getattr(problem, "problem_type", None)
        if problem_type != "constrained_resource_allocation":
            return SolverCapability(
                can_solve=False,
                reason=(
                    f"Unsupported problem type '{problem_type}' for Adaptive LNS. "
                    f"Adaptive LNS supports constrained_resource_allocation only; "
                    f"parallel_machine_scheduling is not supported."
                ),
            )
        tasks = getattr(problem, "tasks", None) or ()
        if len(tasks) <= 4:
            return SolverCapability(
                can_solve=False,
                reason=(
                    f"Adaptive LNS requires n_tasks > 4 (k=4 neighborhood decomposition); "
                    f"problem has {len(tasks)} tasks. For smaller instances, use cp_sat or exact_reference."
                ),
            )
        return SolverCapability(can_solve=True)

    def solve(
        self,
        problem: ResourceAllocationProblem,
        config: Optional[Dict[str, Any]] = None,
    ) -> CandidateAssignment:
        cap = self.can_solve(problem)
        if not cap.can_solve:
            return CandidateAssignment(
                assignment=None,
                solver_reported_objective=None,
                solver_id=self.solver_id,
                solver_status="INCAPABLE",
                metadata={"error": cap.reason},
            )

        cfg = dict(config or {})
        mode = cfg.get("mode", DEFAULT_ADAPTIVE_LNS_MODE)
        # The API accepts both `policy` and `base_policy`; `policy` used to be ignored silently (issue #330).
        if "policy" in cfg and "base_policy" in cfg and cfg["policy"] != cfg["base_policy"]:
            raise ValueError(
                f"Conflicting Adaptive LNS policy keys: policy={cfg['policy']!r}, base_policy={cfg['base_policy']!r}"
            )
        base_policy = cfg.get("base_policy", cfg.get("policy", DEFAULT_ADAPTIVE_LNS_POLICY))
        seed = cfg.get("seed", cfg.get("random_seed", DEFAULT_ADAPTIVE_LNS_SEED))
        wall_budget = cfg.get("time_limit", DEFAULT_ADAPTIVE_LNS_TIME_LIMIT)
        if wall_budget is not None:
            wall_budget = float(wall_budget)
        budget = cfg.get("budget", cfg.get("steps", DEFAULT_ADAPTIVE_LNS_BUDGET))
        # Issue #336: opt-in; off keeps the original static neighborhood pool.
        pool_refresh = cfg.get("pool_refresh", False)
        if type(pool_refresh) is not bool:
            raise ValueError(f"Adaptive LNS pool_refresh must be a boolean, got {pool_refresh!r}")
        subsolver_time_limit = min(1.0, wall_budget if wall_budget is not None else 1.0)

        # Initial incumbent: try solve_classical_heuristic; if infeasible/empty and drop_enabled, try all_drop
        try:
            init = solve_classical_heuristic(problem)
        except InfeasibleAllocationError:
            init = None

        if init is None or not init.assignment or init.solver_status not in ("SUCCESS", "FEASIBLE", "OPTIMAL"):
            if getattr(problem, "drop_enabled", False):
                from qit_solver.p5_s4b_pilot import construct_weak_initial_solution
                init = construct_weak_initial_solution(problem, strategy="all_drop")
            else:
                raise InfeasibleAllocationError("Adaptive LNS could not find an initial feasible solution.")

        from qit_solver.decomposition import run_adaptive_decomposition_harness
        res = run_adaptive_decomposition_harness(
            problem,
            dict(init.assignment),
            mode=mode,
            base_policy=base_policy,
            budget=budget,
            seed=seed,
            solver_type="cp_sat",
            solver_config={"time_limit": subsolver_time_limit, "num_workers": 1, "seed": seed},
            wall_budget=wall_budget,
            conservative_step_guard=True,
            pool_refresh=pool_refresh,
        )

        return CandidateAssignment(
            assignment=dict(res.final_assignment),
            solver_reported_objective=res.final_objective,
            solver_id=self.solver_id,
            solver_status="FEASIBLE",
            metadata={
                "initial_objective": res.initial_objective,
                "final_objective": res.final_objective,
                "total_improvement": res.total_improvement,
                "steps_evaluated": len(res.steps),
                "moves_accepted": res.moves_accepted,
                "moves_rejected": res.moves_rejected,
                "stopped_by_wall_budget": res.stopped_by_wall_budget,
                "stopped_by_conservative_guard": res.stopped_by_conservative_guard,
                "step_budget_exhausted": res.step_budget_exhausted,
                "stop_reason": adaptive_lns_stop_reason(res),
                "step_budget": budget,
                "wall_budget_seconds": wall_budget,
                "total_wall_clock_seconds": res.total_wall_clock_seconds,
                "mode": mode,
                "base_policy": base_policy,
                "seed": seed,
                "pool_refresh": pool_refresh,
                "pool_refreshes": res.pool_refreshes,
            },
        )
