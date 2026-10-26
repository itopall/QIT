"""Tests for the scalable resource-allocation instance generator (TASK_OPT_13A)."""

import json
import time
from pathlib import Path

import pytest

from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import (
    ALL_CANONICAL_OPTIONS,
    CANONICAL_RESOURCES,
    classify_pressure_band,
    count_feasible_dp,
    count_feasible_multinomial,
    generate_scaling_instance,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution
from sources.implementations.instance_generator.generator import (
    compute_exact_feasible_fraction as m2_compute_feasible_fraction,
)


def test_deterministic_reproducibility():
    """Identical seed and configuration produce bit-identical instance and identical SHA-256."""
    inst1 = generate_scaling_instance(n=10, target_pressure_band="MED", seed=20261102)
    inst2 = generate_scaling_instance(n=10, target_pressure_band="MED", seed=20261102)

    assert inst1["sha256"] == inst2["sha256"]
    assert json.dumps(inst1, sort_keys=True) == json.dumps(inst2, sort_keys=True)

    # Different seeds produce distinct instances
    inst3 = generate_scaling_instance(n=10, target_pressure_band="MED", seed=20261199)
    assert inst1["sha256"] != inst3["sha256"]


def test_stable_digest_verification():
    """SHA-256 digest in instance payload accurately hashes the serialized instance content."""
    inst = generate_scaling_instance(n=25, target_pressure_band="LOW", seed=20261104)
    recorded_sha = inst["sha256"]

    # Re-serialize without the sha256 field to verify digest provenance
    payload_copy = dict(inst)
    del payload_copy["sha256"]
    import hashlib
    computed_sha = hashlib.sha256(json.dumps(payload_copy, sort_keys=True).encode("utf-8")).hexdigest()
    assert recorded_sha == computed_sha


def test_independent_feasibility_validation():
    """Every generated instance must pass canonical schema validation and independent validator."""
    for n, band in [(10, "LOW"), (25, "MED"), (50, "HIGH"), (100, "LOW")]:
        inst = generate_scaling_instance(n=n, target_pressure_band=band, seed=20261100 + n)
        problem = parse_problem_dict(inst)

        # Check problem model invariants
        assert problem.num_tasks == n
        assert len(problem.resources) == 3
        assert problem.drop_enabled is True

        # Check feasibility witness validation
        witness_data = inst["feasibility_witness"]["assignment"]
        cand = CandidateAssignment(assignment=witness_data, solver_id="feasibility_witness")
        report = validate_candidate_solution(problem, cand)

        assert report.is_structurally_valid is True
        assert report.is_feasible is True
        assert report.validation_status == "VALID"
        assert report.total_capacity_violations == 0
        assert report.recalculated_objective == inst["feasibility_witness"]["objective"]


def test_correct_pressure_classification():
    """Exact combinatorial feasible fraction strictly satisfies canonical pressure thresholds."""
    for band in ["LOW", "MED", "HIGH"]:
        inst = generate_scaling_instance(n=25, target_pressure_band=band, seed=20261200)
        phi_f = inst["exact_feasible_fraction"]
        actual_band = inst["pressure_band"]

        assert actual_band == band
        if band == "LOW":
            assert phi_f > 0.60
        elif band == "MED":
            assert 0.30 < phi_f <= 0.60
        elif band == "HIGH":
            assert phi_f <= 0.30


def test_n100_bounded_execution():
    """N = 100 instance generation executes in bounded polynomial time (< 2.0s)."""
    t0 = time.perf_counter()
    inst = generate_scaling_instance(n=100, target_pressure_band="MED", seed=20261111)
    elapsed = time.perf_counter() - t0

    assert inst["num_tasks"] == 100
    assert inst["num_variables"] >= 300
    assert inst["pressure_band"] == "MED"
    assert elapsed < 2.0, f"Generation took {elapsed:.2f}s, expected < 2.0s"


def test_no_exponential_enumeration_on_large_instances():
    """Dynamic programming feasible counter runs in sub-second polynomial time for N=100."""
    tasks = [f"T{i:03d}" for i in range(100)]
    capacities = {"R1": 25, "R2": 25, "R3": 25}
    eligibility = {t: list(ALL_CANONICAL_OPTIONS) for t in tasks}

    t0 = time.perf_counter()
    count = count_feasible_dp(tasks, capacities, eligibility)
    elapsed = time.perf_counter() - t0

    assert count > 0
    assert elapsed < 1.0, f"DP counting took {elapsed:.2f}s, expected < 1.0s"


def test_small_instance_backward_compatibility():
    """Polynomial multinomial count matches exact exhaustive enumeration on small instances."""
    for n, caps in [(3, (1, 1, 1)), (4, (2, 1, 1)), (4, (1, 1, 1)), (4, (2, 2, 2))]:
        m2_phi, m2_cnt, m2_tot = m2_compute_feasible_fraction(n, caps)
        poly_cnt = count_feasible_multinomial(n, *caps)
        poly_tot = 4**n
        poly_phi = poly_cnt / poly_tot

        assert poly_cnt == m2_cnt
        assert poly_tot == m2_tot
        assert abs(poly_phi - m2_phi) < 1e-12


def test_invalid_input_handling():
    """Generator rejects invalid task counts, pressure bands, and non-integer inputs."""
    with pytest.raises(ValueError, match="Task count n must be a positive integer"):
        generate_scaling_instance(n=0, target_pressure_band="LOW", seed=20261101)

    with pytest.raises(ValueError, match="Task count n must be a positive integer"):
        generate_scaling_instance(n=-5, target_pressure_band="LOW", seed=20261101)

    with pytest.raises(ValueError, match="Unsupported pressure band"):
        generate_scaling_instance(n=10, target_pressure_band="INVALID_BAND", seed=20261101)


def test_candidate_manifest_integrity():
    """Manifest file exists and all 12 candidate instances match their recorded digests."""
    manifest_path = Path("reports/task_opt_13a/scaling_candidates_manifest.json")
    assert manifest_path.exists(), "Manifest file missing"

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["total_instances"] == 12
    assert data["status"] == "CANDIDATE_UNSEALED"

    for entry in data["instances"]:
        inst_file = Path(entry["file"])
        assert inst_file.exists(), f"Instance file {inst_file} missing"
        inst_content = json.loads(inst_file.read_text(encoding="utf-8"))
        assert inst_content["sha256"] == entry["sha256"]
        assert inst_content["num_tasks"] == entry["num_tasks"]
        assert inst_content["pressure_band"] == entry["actual_pressure_band"]
        assert inst_content["status"] == "CANDIDATE"
