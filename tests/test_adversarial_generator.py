"""Unit and regression tests for TASK_OPT_14A Adversarial Generator and Benchmark Evidence."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import pytest

from qit_solver.adversarial_generator import (
    ADVERSARIAL_GENERATOR_VERSION,
    SUPPORTED_ADVERSARIAL_FAMILIES,
    generate_adversarial_instance,
)
from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.cp_sat import solve_cp_sat
from qit_solver.model import (
    ResourceAllocationProblem,
    parse_problem_dict,
    validate_resource_allocation_problem,
)
from qit_solver.validator import validate_candidate_solution

REPO_ROOT = Path(__file__).resolve().parent.parent
TASK_14A_DIR = REPO_ROOT / "reports" / "task_opt_14a"
CANDIDATES_DIR = TASK_14A_DIR / "candidates"
MANIFEST_PATH = TASK_14A_DIR / "adversarial_manifest.json"
REPORT_PATH = TASK_14A_DIR / "adversarial_discovery_report.json"
TASK_13A_MANIFEST = REPO_ROOT / "reports" / "task_opt_13a" / "scaling_candidates_manifest.json"


def test_adversarial_generator_supported_families() -> None:
    """Verify supported adversarial families and parameter validation."""
    assert len(SUPPORTED_ADVERSARIAL_FAMILIES) == 4
    assert "cyclic_permutation_trap" in SUPPORTED_ADVERSARIAL_FAMILIES
    assert "deceptive_chasing_chain" in SUPPORTED_ADVERSARIAL_FAMILIES
    assert "four_way_exchange_cycle" in SUPPORTED_ADVERSARIAL_FAMILIES
    assert "interleaved_bottleneck_cliff" in SUPPORTED_ADVERSARIAL_FAMILIES

    with pytest.raises(ValueError, match="Unsupported adversarial family"):
        generate_adversarial_instance("unknown_family", 10, 20261201)

    with pytest.raises(ValueError, match="Task count n must be an integer >= 4"):
        generate_adversarial_instance("cyclic_permutation_trap", 3, 20261201)


def test_adversarial_generation_reproducibility() -> None:
    """Verify deterministic generation yields identical payloads and hashes given same seed."""
    for fam in SUPPORTED_ADVERSARIAL_FAMILIES:
        p1 = generate_adversarial_instance(fam, 10, 20261201)
        p2 = generate_adversarial_instance(fam, 10, 20261201)
        assert p1["sha256"] == p2["sha256"]
        assert json.dumps(p1, sort_keys=True) == json.dumps(p2, sort_keys=True)


def test_adversarial_digest_integrity() -> None:
    """Verify that all 48 candidate JSON files on disk match their recorded SHA-256 digest."""
    assert CANDIDATES_DIR.exists(), "Candidates directory does not exist"
    candidate_files = list(CANDIDATES_DIR.glob("*.json"))
    assert len(candidate_files) == 48, f"Expected 48 candidate files, found {len(candidate_files)}"

    for fpath in candidate_files:
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        recorded_sha = data["sha256"]
        payload_copy = {k: v for k, v in data.items() if k != "sha256"}
        computed_sha = hashlib.sha256(json.dumps(payload_copy, sort_keys=True).encode("utf-8")).hexdigest()
        assert recorded_sha == computed_sha, f"Digest mismatch on {fpath.name}"


def test_adversarial_schema_compatibility() -> None:
    """Verify schema validation and canonical ResourceAllocationProblem instantiation."""
    for fam in SUPPORTED_ADVERSARIAL_FAMILIES:
        payload = generate_adversarial_instance(fam, 25, 20261201)
        assert payload["status"] == "CANDIDATE"
        assert payload["problem_type"] == "constrained_resource_allocation"
        assert payload["resources"] == ["R1", "R2", "R3"]
        assert "DROP" in payload["options"]
        assert len(payload["tasks"]) == 25

        problem = parse_problem_dict(payload)
        validate_resource_allocation_problem(problem)
        assert problem.num_tasks == 25
        assert problem.num_resources == 3


def test_adversarial_independent_feasibility() -> None:
    """Verify independent feasibility validation on feasibility witnesses."""
    for fam in SUPPORTED_ADVERSARIAL_FAMILIES:
        payload = generate_adversarial_instance(fam, 10, 20261201)
        problem = parse_problem_dict(payload)
        witness_dict = payload["feasibility_witness"]
        from qit_solver.validator import CandidateAssignment
        witness = CandidateAssignment(
            assignment=witness_dict["assignment"],
            solver_reported_objective=witness_dict["objective"],
            solver_id="feasibility_witness",
            solver_status="FEASIBLE_WITNESS",
        )
        report = validate_candidate_solution(problem, witness)
        assert report.is_feasible
        assert report.is_structurally_valid
        assert report.validation_status == "VALID"


def test_adversarial_objective_consistency_and_gaps() -> None:
    """Verify that heuristic and CP-SAT produce valid solutions and non-zero gaps on key instances."""
    # Test Family 2 (deceptive_chasing_chain) on N=25
    payload = generate_adversarial_instance("deceptive_chasing_chain", 25, 20261201)
    problem = parse_problem_dict(payload)

    h_res = solve_classical_heuristic(problem)
    h_val = validate_candidate_solution(problem, h_res)
    assert h_val.is_feasible
    assert h_val.validation_status == "VALID"

    cp_res = solve_cp_sat(problem, config={"time_limit": 10.0, "num_workers": 1})
    cp_val = validate_candidate_solution(problem, cp_res)
    assert cp_val.is_feasible
    assert cp_val.validation_status == "VALID"
    assert cp_res.metadata["proven_optimality_status"] == "PROVEN_OPTIMAL"

    gap = (h_val.recalculated_objective - cp_val.recalculated_objective) / cp_val.recalculated_objective
    assert gap > 0.50, f"Expected >50% gap on deceptive_chasing_chain N=25, got {gap*100:.2f}%"


def test_adversarial_bounded_discovery_accounting() -> None:
    """Verify manifest and discovery report integrity and completeness."""
    assert MANIFEST_PATH.exists()
    assert REPORT_PATH.exists()

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest["total_candidates"] == 48
    assert len(manifest["candidates"]) == 48

    inst_ids = [c["instance_id"] for c in manifest["candidates"]]
    assert len(set(inst_ids)) == 48, "Duplicate instance IDs detected in manifest"

    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        report = json.load(f)
    assert report["metadata"]["total_candidates_examined"] == 48
    assert len(report["trials"]) == 48

    # Verify 100% CP-SAT proven optimality across all 48 instances
    assert report["summary"]["proven_optimal_count"] == 48
    assert report["summary"]["unproven_count"] == 0

    # Verify both positive and zero gap instances are preserved (avoiding selection bias)
    assert report["summary"]["positive_gap_count"] > 30
    assert report["summary"]["zero_gap_count"] > 0


def test_existing_task_opt_13a_candidates_unmodified() -> None:
    """Verify that TASK_OPT_13A candidate fixtures and manifest remain 100% untouched."""
    assert TASK_13A_MANIFEST.exists()
    with open(TASK_13A_MANIFEST, "r", encoding="utf-8") as f:
        manifest_13a = json.load(f)

    for item in manifest_13a["instances"]:
        cand_path = REPO_ROOT / item["file"]
        assert cand_path.exists(), f"Missing 13A candidate {cand_path}"
        with open(cand_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        payload_copy = {k: v for k, v in data.items() if k != "sha256"}
        computed = hashlib.sha256(json.dumps(payload_copy, sort_keys=True).encode("utf-8")).hexdigest()
        assert computed == item["sha256"]
        assert data["sha256"] == item["sha256"]
