"""Integration tests for the multi-solver benchmark harness and exact sample budget enforcement (TASK_OPT_10A)."""

import json
from pathlib import Path
import pytest

from qit_solver.benchmark import (
    CANONICAL_SCALING_MATRIX_SLOTS,
    BENCHMARK_SOLVER_MODES,
    evidence_class,
    load_canonical_scaling_matrix,
    resolve_stochastic_sample_budget,
    run_scaling_benchmark,
    _run_worker,
)
from qit_solver.constants import (
    CLASSICAL_HEURISTIC_SOLVER_ID,
    EXACT_REFERENCE_SOLVER_ID,
    QUANTUM_LOCAL_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID,
    QUANTUM_REPAIRED_SOLVER_ID,
    RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)
from qit_solver.exceptions import SolverExecutionError
from qit_solver.model import parse_problem_dict
from qit_solver.quantum_search import quantum_candidate
from qit_solver.service import solve


def test_scaling_matrix_catalog_loading():
    """Verify loading canonical scaling matrix slots from sealed catalog."""
    matrix = load_canonical_scaling_matrix()
    assert len(matrix) == 5
    for slot in CANONICAL_SCALING_MATRIX_SLOTS:
        assert slot in matrix
        inst = matrix[slot]
        assert inst["slot_id"] == slot
        assert inst["logical_qubit_count"] in (12, 16)
        assert inst["exact_optimum_objective"] is not None
        prob = parse_problem_dict(inst)
        assert prob.problem_type == "constrained_resource_allocation"

    with pytest.raises(KeyError, match="NON_EXISTENT_SLOT"):
        load_canonical_scaling_matrix(slots=["NON_EXISTENT_SLOT"])


def test_all_six_benchmark_modes_execute(tmp_path: Path):
    """Verify all six benchmark modes execute on a canonical fixture with exact budget matching."""
    payload, json_path, md_path = run_scaling_benchmark(
        output=tmp_path / "scaling_test",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=list(BENCHMARK_SOLVER_MODES),
        seed=20261008,
        repeats=1,
        shots=40,
        timeout=10.0,
        total=60.0,
    )
    assert json_path.exists()
    assert md_path.exists()
    assert payload["mode"] == "canonical_scaling_matrix"

    summaries = {s["solver"]: s for s in payload["summary"]}
    assert len(summaries) == 6
    for mode in BENCHMARK_SOLVER_MODES:
        assert mode in summaries

    # Check evidence classes
    assert summaries[EXACT_REFERENCE_SOLVER_ID]["evidence_class"] == "VALIDATED_PROVEN_OPTIMAL"
    assert summaries[CLASSICAL_HEURISTIC_SOLVER_ID]["evidence_class"] == "VALIDATED_FEASIBLE_HEURISTIC"
    assert summaries[QUANTUM_REPAIRED_SOLVER_ID]["evidence_class"] == "VALIDATED_FEASIBLE_LOCAL_SIMULATOR"
    assert summaries[RANDOM_REPAIRED_SOLVER_ID]["evidence_class"] == "VALIDATED_FEASIBLE_RANDOM_CONTROL"

    # Check budget match status
    for s in payload["summary"]:
        if s["solver"] in (QUANTUM_RAW_SOLVER_ID, QUANTUM_REPAIRED_SOLVER_ID, RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID):
            assert s["budget_match_status"] == "MATCH"
            assert s["actual_total_shots"] == 40
            assert s["requested_total_shots"] == 40


def test_reproducible_stochastic_runs(tmp_path: Path):
    """Verify stochastic runs produce identical bitstrings and objectives with identical seeds."""
    p1, _, _ = run_scaling_benchmark(
        output=tmp_path / "run1",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID],
        seed=12345,
        repeats=1,
        shots=40,
    )
    p2, _, _ = run_scaling_benchmark(
        output=tmp_path / "run2",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID],
        seed=12345,
        repeats=1,
        shots=40,
    )
    for r1, r2 in zip(p1["records"], p2["records"]):
        assert r1["solver"] == r2["solver"]
        assert r1["objective"] == r2["objective"]
        assert r1["signature"] == r2["signature"]


def test_equal_sample_budget_accounting(tmp_path: Path):
    """Verify quantum and random stochastic controls execute exactly the requested total shot counts."""
    shots = 40
    payload, _, _ = run_scaling_benchmark(
        output=tmp_path / "budget_test",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[QUANTUM_REPAIRED_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID],
        seed=42,
        repeats=1,
        shots=shots,
    )
    for r in payload["records"]:
        assert r["requested_total_shots"] == shots
        assert r["actual_total_shots"] == shots
        assert r["budget_match_status"] == "MATCH"


def test_budget_1024_across_4_configurations():
    """Verify 1024 total shots across canonical 4-configuration QAOA parameter search."""
    shots_per_cfg, num_configs, req_total = resolve_stochastic_sample_budget(
        solver_id=QUANTUM_RAW_SOLVER_ID,
        requested_total_shots=1024,
    )
    assert req_total == 1024
    assert num_configs == 4
    assert shots_per_cfg == 256
    assert shots_per_cfg * num_configs == 1024

    # Execute through worker on N3 fixture
    matrix = load_canonical_scaling_matrix()
    req = {
        "problem": matrix["SLOT-EVAL-N3-LOW-01"],
        "solver": QUANTUM_RAW_SOLVER_ID,
        "seed": 42,
        "shots": 1024,
    }
    res = _run_worker(req, limit=15.0, memory_mb=768)
    assert res["requested_total_shots"] == 1024
    assert res["actual_total_shots"] == 1024
    assert res["parameter_configuration_count"] == 4
    assert res["shots_per_configuration"] == 256
    assert res["budget_match_status"] == "MATCH"


def test_budget_1024_fixed_strategy():
    """Verify 1024 total shots in fixed QAOA strategy allocates all 1024 shots to single configuration."""
    shots_per_cfg, num_configs, req_total = resolve_stochastic_sample_budget(
        solver_id=QUANTUM_RAW_SOLVER_ID,
        requested_total_shots=1024,
        quantum_config={"quantum_strategy": "fixed"},
    )
    assert req_total == 1024
    assert num_configs == 1
    assert shots_per_cfg == 1024

    matrix = load_canonical_scaling_matrix()
    req = {
        "problem": matrix["SLOT-EVAL-N3-LOW-01"],
        "solver": QUANTUM_RAW_SOLVER_ID,
        "seed": 42,
        "shots": 1024,
        "quantum_strategy": "fixed",
    }
    res = _run_worker(req, limit=15.0, memory_mb=768)
    assert res["requested_total_shots"] == 1024
    assert res["actual_total_shots"] == 1024
    assert res["parameter_configuration_count"] == 1
    assert res["shots_per_configuration"] == 1024
    assert res["budget_match_status"] == "MATCH"


def test_budget_1024_random_samples():
    """Verify 1024 total shots in random sampling allocates full 1024 samples."""
    shots_per_cfg, num_configs, req_total = resolve_stochastic_sample_budget(
        solver_id=RANDOM_RAW_SOLVER_ID,
        requested_total_shots=1024,
    )
    assert req_total == 1024
    assert num_configs == 1
    assert shots_per_cfg == 1024

    matrix = load_canonical_scaling_matrix()
    req = {
        "problem": matrix["SLOT-EVAL-N3-LOW-01"],
        "solver": RANDOM_RAW_SOLVER_ID,
        "seed": 42,
        "shots": 1024,
    }
    res = _run_worker(req, limit=15.0, memory_mb=768)
    assert res["requested_total_shots"] == 1024
    assert res["actual_total_shots"] == 1024
    assert res["parameter_configuration_count"] == 1
    assert res["shots_per_configuration"] == 1024
    assert res["budget_match_status"] == "MATCH"


def test_non_divisible_sample_budget():
    """Verify non-divisible sample budget fails explicitly with clear error."""
    # 1025 cannot be divided across 4 configurations
    with pytest.raises(SolverExecutionError, match="cannot be evenly distributed across 4 parameter configurations without remainder"):
        resolve_stochastic_sample_budget(
            solver_id=QUANTUM_RAW_SOLVER_ID,
            requested_total_shots=1025,
        )

    # 1001 cannot be divided across 4 configurations
    with pytest.raises(SolverExecutionError, match="without remainder"):
        resolve_stochastic_sample_budget(
            solver_id=QUANTUM_RAW_SOLVER_ID,
            requested_total_shots=1001,
        )

    # run_scaling_benchmark rejects it at pre-flight
    with pytest.raises(SolverExecutionError, match="cannot be evenly distributed"):
        run_scaling_benchmark(
            slots=["SLOT-EVAL-N3-LOW-01"],
            solvers=[QUANTUM_RAW_SOLVER_ID],
            shots=1025,
        )


def test_budget_smaller_than_configuration_count():
    """Verify budget smaller than configuration count fails explicitly."""
    with pytest.raises(SolverExecutionError, match="smaller than parameter configuration count"):
        resolve_stochastic_sample_budget(
            solver_id=QUANTUM_RAW_SOLVER_ID,
            requested_total_shots=2,
        )


def test_custom_parameter_grid_sizes():
    """Verify custom parameter grid sizes correctly calculate configuration count and divisibility."""
    # Custom 3-configuration grid: gamma=(0.1, 0.2, 0.3), beta=(0.5,) -> 3 configs
    custom_cfg = {"gamma_grid": (0.1, 0.2, 0.3), "beta_grid": (0.5,)}

    # 1024 is not divisible by 3 (1024 % 3 == 1)
    with pytest.raises(SolverExecutionError, match="cannot be evenly distributed across 3 parameter configurations"):
        resolve_stochastic_sample_budget(
            solver_id=QUANTUM_RAW_SOLVER_ID,
            requested_total_shots=1024,
            quantum_config=custom_cfg,
        )

    # 999 is divisible by 3 (999 // 3 == 333)
    shots_per_cfg, num_configs, req_total = resolve_stochastic_sample_budget(
        solver_id=QUANTUM_RAW_SOLVER_ID,
        requested_total_shots=999,
        quantum_config=custom_cfg,
    )
    assert req_total == 999
    assert num_configs == 3
    assert shots_per_cfg == 333


def test_quantum_raw_vs_repaired_parity(tmp_path: Path):
    """Verify quantum_raw and quantum_repaired execute with identical sample budget allocation."""
    p, _, _ = run_scaling_benchmark(
        output=tmp_path / "parity_q",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[QUANTUM_RAW_SOLVER_ID, QUANTUM_REPAIRED_SOLVER_ID],
        seed=20261001,
        repeats=1,
        shots=40,
    )
    raw = next(r for r in p["records"] if r["solver"] == QUANTUM_RAW_SOLVER_ID)
    rep = next(r for r in p["records"] if r["solver"] == QUANTUM_REPAIRED_SOLVER_ID)
    assert raw["requested_total_shots"] == rep["requested_total_shots"] == 40
    assert raw["actual_total_shots"] == rep["actual_total_shots"] == 40
    assert raw["shots_per_configuration"] == rep["shots_per_configuration"] == 10
    assert raw["parameter_configuration_count"] == rep["parameter_configuration_count"] == 4
    assert raw["budget_match_status"] == rep["budget_match_status"] == "MATCH"


def test_random_raw_vs_repaired_parity(tmp_path: Path):
    """Verify random_raw and random_repaired execute with identical sample budget allocation."""
    p, _, _ = run_scaling_benchmark(
        output=tmp_path / "parity_r",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID],
        seed=20261001,
        repeats=1,
        shots=100,
    )
    raw = next(r for r in p["records"] if r["solver"] == RANDOM_RAW_SOLVER_ID)
    rep = next(r for r in p["records"] if r["solver"] == RANDOM_REPAIRED_SOLVER_ID)
    assert raw["requested_total_shots"] == rep["requested_total_shots"] == 100
    assert raw["actual_total_shots"] == rep["actual_total_shots"] == 100
    assert raw["shots_per_configuration"] == rep["shots_per_configuration"] == 100
    assert raw["parameter_configuration_count"] == rep["parameter_configuration_count"] == 1
    assert raw["budget_match_status"] == rep["budget_match_status"] == "MATCH"


def test_independent_validation_gate(tmp_path: Path):
    """Verify independent validation is enforced on all benchmark results."""
    payload, _, _ = run_scaling_benchmark(
        output=tmp_path / "validation_test",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[EXACT_REFERENCE_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID],
        seed=42,
        repeats=1,
        shots=40,
    )
    for r in payload["records"]:
        if r["status"] == "SUCCESS":
            assert r["validator_status"] == "VALID"
            assert r["feasible"] is True
            assert r["objective"] is not None


def test_optimality_gap_calculations(tmp_path: Path):
    """Verify objective gap calculations against catalog exact optimum."""
    payload, _, _ = run_scaling_benchmark(
        output=tmp_path / "gap_test",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID],
        seed=42,
        repeats=1,
    )
    for r in payload["records"]:
        assert r["exact_optimum"] == 17
        assert r["optimality_gap_abs"] == 0.0
        assert r["optimality_gap_rel"] == 0.0
        assert r["gap_status"] in ("COMPUTED", "ZERO_WITHIN_TOLERANCE")


def test_provenance_integrity(tmp_path: Path):
    """Verify provenance integrity between raw and repaired modes."""
    payload, _, _ = run_scaling_benchmark(
        output=tmp_path / "prov_test",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[QUANTUM_REPAIRED_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID],
        seed=42,
        repeats=1,
        shots=40,
    )
    for r in payload["records"]:
        if r["solver"] == QUANTUM_REPAIRED_SOLVER_ID and r["status"] == "SUCCESS":
            assert r["provenance"] in ("RAW_QUANTUM_FEASIBLE", "CLASSICAL_REPAIRED")
        elif r["solver"] == RANDOM_REPAIRED_SOLVER_ID and r["status"] == "SUCCESS":
            assert r["provenance"] in ("RAW_RANDOM_FEASIBLE", "RANDOM_REPAIRED")


def test_missing_unsupported_metrics_policy(tmp_path: Path):
    """Verify unsupported metrics are None / null and never invented."""
    payload, _, _ = run_scaling_benchmark(
        output=tmp_path / "metrics_test",
        slots=["SLOT-EVAL-N3-LOW-01"],
        solvers=[EXACT_REFERENCE_SOLVER_ID, CLASSICAL_HEURISTIC_SOLVER_ID],
        seed=42,
        repeats=1,
    )
    for r in payload["records"]:
        assert r["quantum_simulation_time"] is None
        assert r["random_sampling_time"] is None
        assert r["classical_repair_time"] is None
        assert r["raw_feasible_shots"] is None
        assert r["budget_match_status"] == "NOT_APPLICABLE"


def test_qubit_limit_enforcement(tmp_path: Path):
    """Verify that instances exceeding 16 qubits are marked UNSUPPORTED for quantum/random solvers."""
    catalog = json.loads(Path("sources/QIT_M2_INSTANCES.json").read_text(encoding="utf-8"))
    large_inst = catalog["instances"]["SLOT-EVAL-N5-LOW-01"]  # 20 qubits
    assert large_inst["logical_qubit_count"] == 20

    custom_catalog_path = tmp_path / "large_catalog.json"
    custom_catalog_path.write_text(json.dumps({
        "instances": {"SLOT-LARGE": large_inst}
    }))

    payload, _, _ = run_scaling_benchmark(
        output=tmp_path / "large_out",
        slots=["SLOT-LARGE"],
        solvers=[EXACT_REFERENCE_SOLVER_ID, QUANTUM_RAW_SOLVER_ID, RANDOM_RAW_SOLVER_ID],
        catalog_path=custom_catalog_path,
        repeats=1,
        shots=20,
    )
    records = {r["solver"]: r for r in payload["records"]}
    assert records[QUANTUM_RAW_SOLVER_ID]["status"] == "UNSUPPORTED"
    assert "exceeding" in records[QUANTUM_RAW_SOLVER_ID]["reason"]
    assert records[RANDOM_RAW_SOLVER_ID]["status"] == "UNSUPPORTED"
    assert "exceeding" in records[RANDOM_RAW_SOLVER_ID]["reason"]


def test_no_production_solver_behavior_changes():
    """Verify that direct solver calls outside benchmark runner maintain production semantics."""
    matrix = load_canonical_scaling_matrix()
    prob = parse_problem_dict(matrix["SLOT-EVAL-N3-LOW-01"])

    # Direct solve call passes shots directly to quantum_candidate without benchmark normalization
    res = solve(prob, solver_id="quantum_local", quantum_config={"shots": 100, "seed": 42})
    assert res.metadata["shots_per_configuration"] == 100
    assert res.metadata["total_shots"] == 400
    assert res.metadata["parameter_configurations_evaluated"] == 4

    # Direct quantum_candidate call
    cand = quantum_candidate(prob, {"shots": 50, "seed": 42})
    assert cand.metadata["shots_per_configuration"] == 50
    assert cand.metadata["total_shots"] == 200
