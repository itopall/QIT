"""Worker script for TASK_OPT_13D classical scaling benchmark.

Runs inside an isolated subprocess with bounded memory and execution time limits.
Receives request JSON on stdin, executes solver, measures peak memory and solver runtime,
and returns JSON result on stdout.
"""

from __future__ import annotations

import json
from pathlib import Path
import resource
import sys
import time
from typing import Any, Dict

# Ensure project root is in sys.path
_repo_root = Path(__file__).resolve().parent.parent
if str(_repo_root) not in sys.path:
    sys.path.insert(0, str(_repo_root))

from qit_solver.model import parse_problem_dict, ResourceAllocationProblem
from qit_solver.registry import create_default_registry


def run_worker() -> None:
    try:
        raw_input = sys.stdin.read()
        if not raw_input:
            print(json.dumps({"status": "ERROR", "reason": "Empty stdin input"}))
            return
        request = json.loads(raw_input)
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "reason": f"Failed to parse input JSON: {exc}"}))
        return

    instance_file = request.get("instance_file")
    solver_id = request.get("solver_id")
    solver_config = request.get("solver_config", {})

    try:
        instance_path = Path(instance_file)
        raw_instance = json.loads(instance_path.read_text(encoding="utf-8"))
        problem = parse_problem_dict(raw_instance)
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "reason": f"Failed to load problem instance: {exc}"}))
        return

    try:
        registry = create_default_registry(include_controls=True, include_cp_sat=True)
        if not registry.has(solver_id):
            print(json.dumps({"status": "UNSUPPORTED", "reason": f"Solver '{solver_id}' not found in registry"}))
            return

        adapter = registry.get(solver_id)
        capability = adapter.can_solve(problem)
        if not capability.can_solve:
            print(json.dumps({"status": "UNSUPPORTED", "reason": capability.reason}))
            return

        # Measure pure solver execution time
        t0 = time.perf_counter()
        cand = adapter.solve(problem, config=solver_config)
        solver_wall_clock = time.perf_counter() - t0

        # Memory measurement via getrusage
        # On Linux ru_maxrss is in KiB; divide by 1024 for MiB
        peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

        output = {
            "status": "SUCCESS",
            "solver_id": solver_id,
            "solver_status": cand.solver_status or "SUCCESS",
            "solver_reported_objective": cand.solver_reported_objective,
            "assignment": cand.assignment,
            "solver_runtime_seconds": solver_wall_clock,
            "peak_memory_mb": peak_rss_mb,
            "metadata": cand.metadata or {},
        }
        print(json.dumps(output, allow_nan=False))

    except Exception as exc:
        peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
        output = {
            "status": "ERROR",
            "solver_id": solver_id,
            "solver_status": "ERROR",
            "reason": f"{type(exc).__name__}: {exc}",
            "peak_memory_mb": peak_rss_mb,
        }
        print(json.dumps(output, allow_nan=False))


if __name__ == "__main__":
    run_worker()
