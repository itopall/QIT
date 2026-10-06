"""Command-line interface for QIT Solver."""

from __future__ import annotations

import argparse
import json
import sys

from qit_solver.constants import (
    AUTO_SOLVER_ID,
    CLASSICAL_HEURISTIC_SOLVER_ID,
    DEFAULT_EXACT_SAFETY_GUARD,
    DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
    EXACT_REFERENCE_SOLVER_ID,
)
from qit_solver.exceptions import QITSolverError
from qit_solver.model import load_problem_from_file
from qit_solver.service import solve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m qit_solver",
        description="QIT Solver - Constrained Resource Allocation and Optimization Engine",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    solve_parser = subparsers.add_parser("solve", help="Solve a resource allocation problem JSON")
    solve_parser.add_argument("problem_file", help="Path to problem JSON file")
    solve_parser.add_argument(
        "--solver",
        default=AUTO_SOLVER_ID,
        choices=[AUTO_SOLVER_ID, EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID],
        help=f"Solver engine ID (default: {AUTO_SOLVER_ID})",
    )
    solve_parser.add_argument(
        "--threshold",
        type=int,
        default=DEFAULT_EXACT_SEARCH_SPACE_LIMIT,
        help=f"Search-space size threshold for automatic selection (default: {DEFAULT_EXACT_SEARCH_SPACE_LIMIT})",
    )
    solve_parser.add_argument(
        "--safety-guard",
        type=int,
        default=DEFAULT_EXACT_SAFETY_GUARD,
        help=f"Exact solver safety guard limit (default: {DEFAULT_EXACT_SAFETY_GUARD})",
    )
    solve_parser.add_argument(
        "--allow-unsafe-exact",
        action="store_true",
        help="Explicitly permit exact reference solver execution even when safety guard is exceeded",
    )

    args = parser.parse_args(argv)

    if args.command != "solve":
        parser.print_help(sys.stderr)
        return 1

    try:
        problem = load_problem_from_file(args.problem_file)
        result = solve(
            problem,
            solver_id=args.solver,
            threshold=args.threshold,
            safety_guard=args.safety_guard,
            allow_unsafe_exact=args.allow_unsafe_exact,
        )
        # Emit structured JSON to stdout
        print(json.dumps(result.to_dict(), indent=2))
        return 0
    except QITSolverError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
