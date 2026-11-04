"""Deterministic and synthetic manufacturing scenarios library loader and acceptance matrix (P4/S1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from qit_solver.exceptions import ProblemValidationError
from qit_solver.scheduling import SchedulingProblem, parse_scheduling_dict, validate_scheduling_problem

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures" / "manufacturing_scenarios"
MANIFEST_PATH = FIXTURES_DIR / "manifest.json"


def get_fixtures_dir() -> Path:
    """Return the absolute path to the manufacturing scenarios fixtures directory."""
    return FIXTURES_DIR


def get_manifest() -> Dict[str, Any]:
    """Load and return the scenario manifest dictionary."""
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Manufacturing scenarios manifest not found at: {MANIFEST_PATH}")
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def list_scenarios() -> List[Dict[str, Any]]:
    """Return list of all registered manufacturing scenarios from manifest."""
    return get_manifest().get("scenarios", [])


def load_scenario(scenario_id: str) -> Dict[str, Any]:
    """Load the raw JSON dictionary for a given scenario ID."""
    manifest = get_manifest()
    entry = next((s for s in manifest.get("scenarios", []) if s["id"] == scenario_id), None)
    if entry is None:
        available = [s["id"] for s in manifest.get("scenarios", [])]
        raise KeyError(f"Scenario {scenario_id!r} not found in manifest. Available: {available}")
    scenario_file = FIXTURES_DIR / entry["file"]
    if not scenario_file.exists():
        raise FileNotFoundError(f"Scenario file not found: {scenario_file}")
    with open(scenario_file, "r", encoding="utf-8") as f:
        return json.load(f)


def load_scenario_problem(scenario_id: str) -> SchedulingProblem:
    """Load and parse scenario into canonical SchedulingProblem instance.
    
    Raises ProblemValidationError if the scenario contains invalid problem syntax.
    """
    data = load_scenario(scenario_id)
    problem = parse_scheduling_dict(data)
    validate_scheduling_problem(problem)
    return problem


def get_acceptance_matrix() -> Dict[str, Any]:
    """Return the normative invariant and acceptance matrix for manufacturing scenarios."""
    return {
        "schema_version": "1.0.0",
        "provenance": "SYNTHETIC_ANONYMIZED",
        "invariants": {
            "machine_non_overlap": "No two jobs or operations may be processed on the same machine simultaneously.",
            "operation_precedence": "For any predecessor-successor pair, successor start time must be >= predecessor completion time.",
            "calendar_maintenance": "No job may overlap with maintenance windows; all jobs must fit inside available shift windows <= horizon.",
            "sequence_dependent_setup": "Transitions between different families require asymmetric setup times; initial setups precede first jobs.",
            "due_dates_and_tardiness": "Job tardiness is max(0, completion - due_date); weighted tardiness is sum(weight * tardiness).",
            "proof_and_optimality": "PROVEN_MODEL_OPTIMUM is minted only for OPTIMAL CP-SAT status; FEASIBLE is strictly NOT_PROVEN.",
            "baseline_immutability": "Scenario evaluation and What-If perturbations must not mutate baseline problem state.",
            "fail_closed_validation": "Invalid schemas, missing setup transitions, or precedence cycles must raise ProblemValidationError."
        },
        "scenarios": {s["id"]: s for s in list_scenarios()}
    }
