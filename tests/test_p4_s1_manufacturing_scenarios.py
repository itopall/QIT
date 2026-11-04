"""Normative unit, integration, and API acceptance tests for P4/S1 manufacturing scenarios."""

import copy
import json
import pytest
from fastapi.testclient import TestClient

from qit_solver.api import app
from qit_solver.decision import analyze, scenario, scenario_problem, solve_and_analyze
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
import qit_solver.manufacturing_scenarios as ms
from qit_solver.scheduling import (
    Operation,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    export_scheduling_csv,
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    validate_scheduling_candidate,
    validate_scheduling_problem,
)


@pytest.fixture
def client():
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def test_manifest_and_fixtures_integrity():
    """Verify manifest lists all scenarios and files exist with valid metadata."""
    manifest = ms.get_manifest()
    assert manifest["manifest_version"] == "1.0.0"
    assert manifest["provenance"] == "SYNTHETIC_ANONYMIZED"
    assert manifest["compliance"]["no_live_factory_data"] is True
    assert manifest["compliance"]["no_erp_write_access"] is True
    assert manifest["compliance"]["quantum_advantage_claimed"] is False

    scenarios = ms.list_scenarios()
    assert len(scenarios) == 7

    matrix = ms.get_acceptance_matrix()
    assert "machine_non_overlap" in matrix["invariants"]
    assert "operation_precedence" in matrix["invariants"]
    assert "calendar_maintenance" in matrix["invariants"]
    assert "sequence_dependent_setup" in matrix["invariants"]

    for sc in scenarios:
        raw = ms.load_scenario(sc["id"])
        assert raw["problem_type"] == "parallel_machine_scheduling"
        assert raw["metadata"]["provenance"] == "SYNTHETIC_ANONYMIZED"
        assert "deterministic_seed" in raw["metadata"]


def test_scenario_a_shift_maintenance_cpsat_solution():
    """Verify Scenario A: 2 shifts, maintenance windows, and strict window adherence."""
    problem = ms.load_scenario_problem("mfg_scenario_a_shift_maintenance")
    assert len(problem.jobs) == 4
    assert len(problem.machines) == 2
    assert problem.machine_calendars is not None

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"
    assert candidate.metadata.get("is_optimal") is True
    assert candidate.metadata.get("proven_optimality_status") == "PROVEN_OPTIMAL"

    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"
    assert len(report.error_messages) == 0

    # Invariant: No job runs in maintenance windows
    m1_maintenance = problem.machine_calendars["CNC_01"]["maintenance"]
    m2_maintenance = problem.machine_calendars["CNC_02"]["maintenance"]

    for sj in candidate.scheduled_jobs:
        if sj.machine_id == "CNC_01":
            for m_start, m_end in m1_maintenance:
                assert not (sj.start_time < m_end and sj.completion_time > m_start), (
                    f"Job {sj.job_id} overlaps with maintenance [{m_start}, {m_end}] on CNC_01"
                )
        elif sj.machine_id == "CNC_02":
            for m_start, m_end in m2_maintenance:
                assert not (sj.start_time < m_end and sj.completion_time > m_start), (
                    f"Job {sj.job_id} overlaps with maintenance [{m_start}, {m_end}] on CNC_02"
                )

        # Invariant: Jobs must finish before or at horizon
        assert sj.completion_time <= problem.horizon


def test_scenario_b_multi_op_routing_cpsat_solution():
    """Verify Scenario B: Multi-operation precedence and alternative machine eligibility."""
    problem = ms.load_scenario_problem("mfg_scenario_b_multi_op_routing")
    assert problem.has_multi_operations() is True
    assert len(problem.jobs) == 2
    assert len(problem.operations) == 6

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"

    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"

    # Invariant: Precedence satisfaction
    op_ends = {sj.operation_id: sj.completion_time for sj in candidate.scheduled_jobs}
    op_starts = {sj.operation_id: sj.start_time for sj in candidate.scheduled_jobs}

    for op in problem.get_operations():
        for pred_id in op.predecessors:
            assert op_starts[op.operation_id] >= op_ends[pred_id], (
                f"Precedence violation: {op.operation_id} starts at {op_starts[op.operation_id]} "
                f"before predecessor {pred_id} ends at {op_ends[pred_id]}"
            )

    # Invariant: Machine eligibility
    for sj in candidate.scheduled_jobs:
        op = problem.operations[sj.operation_id]
        assert sj.machine_id in op.eligible(problem.machines), (
            f"Operation {sj.operation_id} scheduled on ineligible machine {sj.machine_id}"
        )


def test_scenario_c_asymmetric_setup_cpsat_solution():
    """Verify Scenario C: Asymmetric sequence-dependent setup and initial setup times."""
    problem = ms.load_scenario_problem("mfg_scenario_c_asymmetric_setup")
    assert problem.has_setup_times() is True
    assert problem.setup_families is not None
    assert problem.initial_setup_times is not None

    candidate = solve_scheduling_cp_sat(problem)
    assert candidate.solver_status == "OPTIMAL"

    report = validate_scheduling_candidate(problem, candidate)
    assert report.validation_status == "VALID"

    # Invariant: Setup intervals are correctly verified
    for m in problem.machines:
        m_jobs = [sj for sj in candidate.scheduled_jobs if sj.machine_id == m]
        m_jobs.sort(key=lambda x: (x.start_time, x.completion_time))
        for idx, sj in enumerate(m_jobs):
            fam = problem.get_family(sj.job_id)
            if idx == 0:
                expected_init = problem.get_initial_setup(m, fam)
                assert sj.setup_time == expected_init
                assert sj.start_time >= expected_init
            else:
                prev_fam = problem.get_family(m_jobs[idx - 1].job_id)
                expected_setup = problem.get_setup_time(m, prev_fam, fam)
                assert sj.setup_time == expected_setup
                assert sj.start_time >= m_jobs[idx - 1].completion_time + expected_setup


def test_scenario_d_due_dates_weighted_tardiness_solution():
    """Verify Scenario D: Min weighted tardiness objective calculation and trade-off."""
    problem = ms.load_scenario_problem("mfg_scenario_d_due_dates_priority")
    assert problem.due_dates is not None
    assert problem.priority_weights is not None

    # Solve for min_weighted_tardiness
    cand_wt = solve_scheduling_cp_sat(problem, config={"objective": "min_weighted_tardiness"})
    assert cand_wt.solver_status == "OPTIMAL"
    assert cand_wt.objective_name == "min_weighted_tardiness"

    report_wt = validate_scheduling_candidate(problem, cand_wt, objective="min_weighted_tardiness")
    assert report_wt.validation_status == "VALID"
    assert report_wt.recalculated_objective == cand_wt.reported_objective

    # VIP order should have 0 tardiness due to high priority weight (10.0)
    vip_job = next(sj for sj in cand_wt.scheduled_jobs if sj.job_id == "ORDER_VIP_01")
    assert vip_job.completion_time <= problem.due_dates["ORDER_VIP_01"]

    # Solve for min_makespan to observe trade-off
    cand_ms = solve_scheduling_cp_sat(problem, config={"objective": "makespan"})
    assert cand_ms.solver_status == "OPTIMAL"
    report_ms = validate_scheduling_candidate(problem, cand_ms, objective="makespan")
    assert report_ms.validation_status == "VALID"


def test_scenario_e_infeasible_tight_horizon_fail_closed():
    """Verify Scenario E: Tight horizon and maintenance window results in INFEASIBLE fail-closed."""
    problem = ms.load_scenario_problem("mfg_scenario_e_infeasible_tight_horizon")
    problem_copy = copy.deepcopy(problem)

    with pytest.raises(SolverExecutionError) as exc_info:
        solve_scheduling_cp_sat(problem)

    assert "NO_FEASIBLE_SCHEDULE" in str(exc_info.value)
    # Baseline immutability
    assert problem == problem_copy


def test_scenario_f_invalid_precedence_cycle_rejected():
    """Verify Scenario F: Precedence cycle is immediately detected and rejected by input validator."""
    raw = ms.load_scenario("mfg_scenario_f_invalid_precedence_cycle")

    with pytest.raises(ProblemValidationError) as exc_info:
        parse_scheduling_dict(raw)

    assert "Precedence cycle detected" in str(exc_info.value)
    assert "OP_1" in str(exc_info.value)
    assert "OP_2" in str(exc_info.value)


def test_scenario_g_invalid_setup_transition_rejected():
    """Verify Scenario G: Missing setup matrix transition is rejected fail-closed."""
    raw = ms.load_scenario("mfg_scenario_g_invalid_setup_transition")

    with pytest.raises(ProblemValidationError) as exc_info:
        parse_scheduling_dict(raw)

    assert "Missing setup time transition" in str(exc_info.value)


def test_api_intake_and_solve_scenarios(client):
    """Verify API endpoints /v1/solve handle representative and negative scenarios."""
    # Scenario A via API
    raw_a = ms.load_scenario("mfg_scenario_a_shift_maintenance")
    resp_a = client.post("/v1/solve", json={"problem": raw_a, "solver": "cp_sat"})
    assert resp_a.status_code == 200
    data_a = resp_a.json()
    assert data_a["validation_status"] == "VALID"
    assert data_a["selected_solver"] == "cp_sat"

    # Scenario D via API with objective
    raw_d = ms.load_scenario("mfg_scenario_d_due_dates_priority")
    resp_d = client.post("/v1/solve", json={"problem": raw_d, "solver": "cp_sat", "objective": "min_weighted_tardiness"})
    assert resp_d.status_code == 200
    data_d = resp_d.json()
    assert data_d["validation_status"] == "VALID"
    assert data_d["objective_name"] == "min_weighted_tardiness"

    # Scenario F (precedence cycle) via API returns 400 with INVALID_PROBLEM
    raw_f = ms.load_scenario("mfg_scenario_f_invalid_precedence_cycle")
    resp_f = client.post("/v1/solve", json={"problem": raw_f, "solver": "cp_sat"})
    assert resp_f.status_code == 400
    assert resp_f.json()["error"]["code"] == "INVALID_PROBLEM"


def test_gantt_decision_analysis_and_whatif_immutability(client):
    """Verify Gantt analysis, What-If perturbation, and baseline immutability."""
    problem = ms.load_scenario_problem("mfg_scenario_a_shift_maintenance")
    baseline_result = solve_and_analyze(problem, solver_id="cp_sat")

    analysis = baseline_result["analysis"]
    assert analysis["validation_status"] == "VALID"
    assert "metrics" in analysis
    assert len(analysis["metrics"]["machines"]) == 2

    # Check maintenance windows in metrics
    cnc1_metrics = next(m for m in analysis["metrics"]["machines"] if m["machine"] == "CNC_01")
    assert cnc1_metrics["maintenance_windows"] == [[240, 300]]

    # Run What-If: make machine CNC_02 unavailable
    op_whatif = {"type": "machine_unavailable", "machine": "CNC_02"}
    sc_result = scenario(problem, op_whatif, solver_id="cp_sat")

    # Invariant: Baseline immutability
    assert problem.machines == ["CNC_01", "CNC_02"]
    # What-If evaluated and verified
    assert "scenario" in sc_result
    assert sc_result["scenario"] is not None
    sc_prob = sc_result["scenario_problem"]
    sc_analysis = sc_result["scenario"]["analysis"]
    sc_solution = sc_result["scenario"]["result"]["solution"]
    impact = sc_result["impact"]

    # Invariant 1: Problem reduced strictly to remaining machine CNC_01
    assert sc_prob["machines"] == ["CNC_01"]
    assert all(job["machine_id"] == "CNC_01" for job in sc_solution)

    # Invariant 2: Independent validation passed on perturbed problem
    assert sc_analysis["validation_status"] == "VALID"
    assert impact["status_after"] == "VALID"
    assert impact["feasible"] is True

    # Invariant 3: Capacity degradation increases makespan compared to baseline (260 -> 630 min)
    assert sc_analysis["objective_value"] > baseline_result["analysis"]["objective_value"]
    assert impact["direction"] == "worsened"
    assert impact["delta"] == 370
    assert impact["objective_before"] == 260
    assert impact["objective_after"] == 630

    # Invariant 4: No job overlaps CNC_01 maintenance [240, 300] or non-shift period [480, 540]
    for job in sc_solution:
        st, ct = job["start_time"], job["completion_time"]
        assert not (st < 300 and ct > 240), f"Overlap with maintenance: {job}"
        assert not (st < 540 and ct > 480), f"Overlap with shift break: {job}"

    # Invariant 5: Total workload (120+110+150+90 = 470 min) on CNC_01 fills shift 1 (420 min net)
    # and spills 50 min into shift 2 ([540, 630]), proving deterministic exact makespan == 630
    assert sc_analysis["objective_value"] == 630

    # Export CSV check
    candidate = solve_scheduling_cp_sat(problem)
    csv_out = export_scheduling_csv(problem, candidate)
    assert csv_out.startswith("\ufeff")
    assert '"machine_id","job_id","start_time","completion_time"' in csv_out
    assert '"CNC_01"' in csv_out
    assert '"JOB_BRACKET"' in csv_out
