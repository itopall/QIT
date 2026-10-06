"""Command-line interface for QIT Solver."""

from __future__ import annotations

import argparse
import json
import sys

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
        default="exact_reference",
        help="Solver engine ID (default: exact_reference)",
    )

    args = parser.parse_args(argv)

    if args.command != "solve":
        parser.print_help(sys.stderr)
        return 1

    try:
        problem = load_problem_from_file(args.problem_file)
        result = solve(problem, solver_id=args.solver)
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
