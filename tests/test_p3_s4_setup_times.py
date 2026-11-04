"""Tests for P3/S4: Sequence-Dependent Setup and Changeover Times on Parallel Machines."""

import math
import pytest
from fastapi.testclient import TestClient

from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.intake import intake, solve_intake
from qit_solver.scheduling import (
    Operation,
    ScheduledJob,
    SchedulingCandidate,
    SchedulingProblem,
    export_scheduling_csv,
    parse_scheduling_dict,
    solve_scheduling_cp_sat,
    solve_scheduling_exact,
    validate_scheduling_candidate,
)
from qit_solver.scheduling_service import scheduling_competition, solve_scheduling
from qit_solver.api import app


# ---------------------------------------------------------------------------
# 1. Asymmetric Setup (A -> B != B -> A)
# ---------------------------------------------------------------------------
def test_asymmetric_setup_times():
    """Verify solver optimizes sequence under asymmetric setup times.

    Jobs: J1 (family A), J2 (family B) on single machine M1.
    Durations: J1: 10, J2: 10.
    Setup times: A -> B: 20, B -> A: 2.
    If sequence is J1 -> J2:
      start(J1) = 0, end(J1) = 10, setup(A->B) = 20, start(J2) = 30, end(J2) = 40. Makespan = 40.
    If sequence is J2 -> J1:
      start(J2) = 0, end(J2) = 10, setup(B->A) = 2, start(J1) = 12, end(J1) = 22. Makespan = 22.
    Optimal sequence must be J2 then J1 with makespan = 22.
    """
    problem = SchedulingProblem(
        problem_id="p3_s4_asymmetric",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10}, "J2": {"M1": 10}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={
            "A": {"A": 0, "B": 20},
            "B": {"A": 2, "B": 0},
        },
    )

    # 1. CP-SAT solve
    cand_cpsat = solve_scheduling_cp_sat(problem)
    assert cand_cpsat.solver_status == "OPTIMAL"
    assert cand_cpsat.reported_makespan == 22.0

    order_cpsat = [sj.job_id for sj in sorted(cand_cpsat.scheduled_jobs, key=lambda x: x.start_time)]
    assert order_cpsat == ["J2", "J1"]

    # 2. Exact reference solve (oracle check)
    cand_exact = solve_scheduling_exact(problem)
    assert cand_exact.solver_status == "OPTIMAL"
    assert cand_exact.reported_makespan == 22.0
    order_exact = [sj.job_id for sj in sorted(cand_exact.scheduled_jobs, key=lambda x: x.start_time)]
    assert order_exact == ["J2", "J1"]

    # 3. Independent validator check
    rep = validate_scheduling_candidate(problem, cand_cpsat)
    assert rep.validation_status == "VALID"
    assert rep.recalculated_objective == 22.0
    assert rep.metrics["total_setup_time"] == 2.0


# ---------------------------------------------------------------------------
# 2. Same-Family Setup Defaults to Zero
# ---------------------------------------------------------------------------
def test_same_family_zero_setup():
    """Verify that consecutive jobs in the same family incur 0 setup time by default."""
    problem = SchedulingProblem(
        problem_id="p3_s4_same_family",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2", "J3"],
        machines=["M1"],
        processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}, "J3": {"M1": 5}},
        setup_families={"J1": "A", "J2": "A", "J3": "A"},
        setup_times={
            "A": {},  # A -> A omitted, defaults to 0
        },
    )

    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    assert cand.reported_makespan == 15.0

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"
    assert rep.recalculated_objective == 15.0
    assert rep.metrics["total_setup_time"] == 0.0


# ---------------------------------------------------------------------------
# 3. Machine-Dependent Setup Matrix
# ---------------------------------------------------------------------------
def test_machine_dependent_setup():
    """Verify different machines having different setup matrices.

    J1 (family A), J2 (family B).
    On M1: A->B is 100, B->A is 100.
    On M2: A->B is 5, B->A is 5.
    Both jobs have processing time 10 on both machines.
    If both assigned to M1: makespan = 10 + 100 + 10 = 120.
    If both assigned to M2: makespan = 10 + 5 + 10 = 25.
    If 1 on M1 and 1 on M2: makespan = 10 (parallel).
    Now force both on single machine by having only M1 and M2 with eligibility,
    or check that on M2 the setup is 5 while on M1 the setup is 100.
    """
    # Problem where both jobs are forced on M1 vs forced on M2
    prob_m1 = SchedulingProblem(
        problem_id="p3_s4_m1",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        job_eligibility={"J1": ["M1"], "J2": ["M1"]},
        processing_times={"J1": {"M1": 10}, "J2": {"M1": 10}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={
            "M1": {"A": {"A": 0, "B": 100}, "B": {"A": 100, "B": 0}},
            "M2": {"A": {"A": 0, "B": 5}, "B": {"A": 5, "B": 0}},
        },
    )
    cand_m1 = solve_scheduling_cp_sat(prob_m1)
    assert cand_m1.reported_makespan == 120.0

    prob_m2 = SchedulingProblem(
        problem_id="p3_s4_m2",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        job_eligibility={"J1": ["M2"], "J2": ["M2"]},
        processing_times={"J1": {"M2": 10}, "J2": {"M2": 10}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={
            "M1": {"A": {"A": 0, "B": 100}, "B": {"A": 100, "B": 0}},
            "M2": {"A": {"A": 0, "B": 5}, "B": {"A": 5, "B": 0}},
        },
    )
    cand_m2 = solve_scheduling_cp_sat(prob_m2)
    assert cand_m2.reported_makespan == 25.0


# ---------------------------------------------------------------------------
# 4. Initial Setup on First Operation
# ---------------------------------------------------------------------------
def test_initial_setup_on_first_operation():
    """Verify machine initial setup time is enforced for the first operation."""
    problem = SchedulingProblem(
        problem_id="p3_s4_initial_setup",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1"],
        processing_times={"J1": {"M1": 15}},
        setup_families={"J1": "A"},
        initial_setup_times={"A": 8},
    )

    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    # First job cannot start before 8; ends at 8 + 15 = 23
    assert cand.reported_makespan == 23.0
    sj = cand.scheduled_jobs[0]
    assert sj.start_time == 8.0
    assert sj.completion_time == 23.0
    assert sj.setup_time == 8.0

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"
    assert rep.recalculated_objective == 23.0
    assert rep.metrics["total_setup_time"] == 8.0


# ---------------------------------------------------------------------------
# 5. Multi-Operation Scheduling with Setup Times
# ---------------------------------------------------------------------------
def test_multi_operation_with_setup_times():
    """Verify 2 multi-operation jobs with precedence and sequence-dependent setup."""
    # Job 1 has op1_1 (fam A) then op1_2 (fam B)
    # Job 2 has op2_1 (fam B) then op2_2 (fam A)
    # Both ops of each job can run on M1
    # Setup times: A->B: 10, B->A: 2, A->A: 0, B->B: 0
    # Initial setup: A: 0, B: 0
    ops = {
        "op1_1": Operation(operation_id="op1_1", job_id="J1", processing_times={"M1": 5}, setup_family="A"),
        "op1_2": Operation(operation_id="op1_2", job_id="J1", processing_times={"M1": 5}, predecessors=("op1_1",), setup_family="B"),
        "op2_1": Operation(operation_id="op2_1", job_id="J2", processing_times={"M1": 5}, setup_family="B"),
        "op2_2": Operation(operation_id="op2_2", job_id="J2", processing_times={"M1": 5}, predecessors=("op2_1",), setup_family="A"),
    }
    problem = SchedulingProblem(
        problem_id="p3_s4_multi_op_setup",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        operations=ops,
        setup_times={
            "A": {"A": 0, "B": 10},
            "B": {"A": 2, "B": 0},
        },
    )

    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"
    assert rep.recalculated_objective == cand.reported_makespan

    # Precedence validation
    starts = {sj.operation_id: sj.start_time for sj in cand.scheduled_jobs}
    ends = {sj.operation_id: sj.completion_time for sj in cand.scheduled_jobs}
    assert starts["op1_2"] >= ends["op1_1"]
    assert starts["op2_2"] >= ends["op2_1"]


# ---------------------------------------------------------------------------
# 6. Alternative Machines: Setup Dictates Optimal Assignment
# ---------------------------------------------------------------------------
def test_alternative_machines_setup_tradeoff():
    """Verify solver chooses an alternative machine to avoid heavy setup penalty."""
    # 2 jobs: J1 (family A), J2 (family B)
    # Machines: M1 and M2
    # J1 must be on M1 (processing time 5)
    # J2 can be on M1 (processing time 5) or M2 (processing time 8)
    # On M1: setup A->B is 50. If J2 runs on M1, makespan = 5 + 50 + 5 = 60.
    # On M2: J2 has 0 setup, processing time 8. Makespan = max(5, 8) = 8.
    # Optimal choice for J2 is M2!
    problem = SchedulingProblem(
        problem_id="p3_s4_alt_machine",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1", "M2"],
        job_eligibility={"J1": ["M1"], "J2": ["M1", "M2"]},
        processing_times={"J1": {"M1": 5}, "J2": {"M1": 5, "M2": 8}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={
            "M1": {"A": {"A": 0, "B": 50}, "B": {"A": 50, "B": 0}},
            "M2": {"A": {"A": 0, "B": 0}, "B": {"A": 0, "B": 0}},
        },
    )

    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    assert cand.reported_makespan == 8.0

    j2_job = next(sj for sj in cand.scheduled_jobs if sj.job_id == "J2")
    assert j2_job.machine_id == "M2"

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"


# ---------------------------------------------------------------------------
# 7. Machine Calendar & Maintenance Window Non-Overlap
# ---------------------------------------------------------------------------
def test_calendar_maintenance_and_setup_non_overlap():
    """Verify that setup period cannot overlap machine maintenance window."""
    # M1 available [0, 40], maintenance [10, 16]
    # J1 (dur 6, fam A), J2 (dur 6, fam B)
    # Setup A->B: 5
    # If J1 runs [0, 6]:
    # Available before maintenance: [6, 10] (4 units).
    # Setup requires 5 units! So setup cannot fit before maintenance [10, 16].
    # Setup must happen after maintenance [10, 16], i.e., in [16, 21].
    # J2 can then start at 21 and finish at 27. Makespan = 27.
    problem = SchedulingProblem(
        problem_id="p3_s4_calendar",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 6}, "J2": {"M1": 6}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={"A": {"A": 0, "B": 5}, "B": {"A": 5, "B": 0}},
        machine_calendars={
            "M1": {
                "available": [[0, 40]],
                "maintenance": [[10, 16]],
            }
        },
        horizon=40,
        time_unit="minute",
    )

    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    assert cand.reported_makespan == 27.0

    sj1 = next(sj for sj in cand.scheduled_jobs if sj.job_id == "J1")
    sj2 = next(sj for sj in cand.scheduled_jobs if sj.job_id == "J2")
    assert sj1.start_time == 0
    assert sj1.completion_time == 6
    assert sj2.start_time == 21
    assert sj2.completion_time == 27
    assert sj2.setup_time == 5

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"
    assert rep.recalculated_objective == 27


# ---------------------------------------------------------------------------
# 8. Due Dates and Weighted Tardiness with Setup
# ---------------------------------------------------------------------------
def test_due_dates_and_weighted_tardiness_with_setup():
    """Verify objective min_weighted_tardiness correctly accounts for setup delays."""
    # J1 (fam A, dur 10, due 15, weight 1)
    # J2 (fam B, dur 10, due 15, weight 5)
    # M1 only.
    # Setup: A->B: 10, B->A: 10.
    # If J1 first:
    # J1: [0, 10], tardiness = 0.
    # Setup A->B: 10 -> J2 starts at 20, ends at 30.
    # J2 tardiness = 30 - 15 = 15. Weighted tardiness = 5 * 15 = 75.
    # If J2 first:
    # J2: [0, 10], tardiness = 0.
    # Setup B->A: 10 -> J1 starts at 20, ends at 30.
    # J1 tardiness = 30 - 15 = 15. Weighted tardiness = 1 * 15 = 15.
    # Optimal weighted tardiness is 15 (J2 first, J1 second).
    problem = SchedulingProblem(
        problem_id="p3_s4_wt",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10}, "J2": {"M1": 10}},
        due_dates={"J1": 15, "J2": 15},
        priority_weights={"J1": 1, "J2": 5},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={"A": {"A": 0, "B": 10}, "B": {"A": 10, "B": 0}},
    )

    cand = solve_scheduling_cp_sat(problem, config={"objective": "min_weighted_tardiness"})
    assert cand.solver_status == "OPTIMAL"
    assert cand.reported_objective == 15.0

    order = [sj.job_id for sj in sorted(cand.scheduled_jobs, key=lambda x: x.start_time)]
    assert order == ["J2", "J1"]

    rep = validate_scheduling_candidate(problem, cand, objective="min_weighted_tardiness")
    assert rep.validation_status == "VALID"
    assert rep.recalculated_objective == 15.0


# ---------------------------------------------------------------------------
# 9. Horizon Exceeded Due to Setup Times
# ---------------------------------------------------------------------------
def test_horizon_exceeded_due_to_setup():
    """Verify that a problem feasible without setup becomes infeasible when setup causes horizon overflow."""
    # J1 (dur 10), J2 (dur 10) on M1. Total duration = 20.
    # Horizon = 25.
    # Without setup: 20 <= 25 (FEASIBLE).
    # With setup of 10: 10 + 10 + 10 = 30 > 25 (INFEASIBLE / NO_FEASIBLE_SCHEDULE).
    problem = SchedulingProblem(
        problem_id="p3_s4_horizon_exceeded",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10}, "J2": {"M1": 10}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={"A": {"A": 0, "B": 10}, "B": {"A": 10, "B": 0}},
        machine_calendars={"M1": {"available": [[0, 25]]}},
        horizon=25,
        time_unit="minute",
    )

    with pytest.raises(SolverExecutionError, match="NO_FEASIBLE_SCHEDULE"):
        solve_scheduling_cp_sat(problem)


# ---------------------------------------------------------------------------
# 10. Fail-Closed Input Validation: Corrupt Matrix & Missing Families
# ---------------------------------------------------------------------------
def test_validation_negative_setup_time():
    """Negative setup time must be rejected with ProblemValidationError."""
    with pytest.raises(ProblemValidationError, match="finite and non-negative"):
        SchedulingProblem(
            problem_id="p_neg_setup",
            problem_type="parallel_machine_scheduling",
            jobs=["J1", "J2"],
            machines=["M1"],
            processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}},
            setup_families={"J1": "A", "J2": "B"},
            setup_times={"A": {"B": -5}, "B": {"A": 5}},
        )


def test_validation_nan_or_inf_setup_time():
    """NaN or Inf setup time must be rejected with ProblemValidationError."""
    with pytest.raises(ProblemValidationError, match="finite and non-negative"):
        SchedulingProblem(
            problem_id="p_nan_setup",
            problem_type="parallel_machine_scheduling",
            jobs=["J1", "J2"],
            machines=["M1"],
            processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}},
            setup_families={"J1": "A", "J2": "B"},
            setup_times={"A": {"B": float("nan")}, "B": {"A": 5}},
        )


def test_validation_missing_transition_between_distinct_families():
    """Missing transition between distinct families must fail-closed with ProblemValidationError."""
    with pytest.raises(ProblemValidationError, match="Missing setup time transition"):
        SchedulingProblem(
            problem_id="p_missing_trans",
            problem_type="parallel_machine_scheduling",
            jobs=["J1", "J2"],
            machines=["M1"],
            processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}},
            setup_families={"J1": "A", "J2": "B"},
            setup_times={"A": {"B": 5}},  # B -> A is missing!
        )


def test_validation_missing_family_for_job():
    """When setup times are defined, missing family for a job must fail-closed."""
    with pytest.raises(ProblemValidationError, match="Missing or invalid setup family"):
        SchedulingProblem(
            problem_id="p_missing_fam",
            problem_type="parallel_machine_scheduling",
            jobs=["J1", "J2"],
            machines=["M1"],
            processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}},
            setup_families={"J1": "A"},  # J2 has no family!
            setup_times={"A": {"B": 5}, "B": {"A": 5}},
        )


def test_validation_conflicting_aliases():
    """Conflicting setup aliases must be rejected by parse_scheduling_dict."""
    with pytest.raises(ProblemValidationError, match="Conflicting values for setup_times"):
        parse_scheduling_dict({
            "problem_id": "p_conflict",
            "problem_type": "parallel_machine_scheduling",
            "jobs": ["J1", "J2"],
            "machines": ["M1"],
            "processing_times": {"J1": {"M1": 5}, "J2": {"M1": 5}},
            "setup_families": {"J1": "A", "J2": "B"},
            "setup_times": {"A": {"B": 5}, "B": {"A": 5}},
            "changeover_times": {"A": {"B": 10}, "B": {"A": 10}},  # Disagrees!
        })


# ---------------------------------------------------------------------------
# 11. Independent Validator Rejects Injected Setup Violation
# ---------------------------------------------------------------------------
def test_independent_validator_rejects_injected_setup_violation():
    """Independent validator must detect and reject candidate where setup gap is violated."""
    problem = SchedulingProblem(
        problem_id="p_validator_check",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10}, "J2": {"M1": 10}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={"A": {"A": 0, "B": 15}, "B": {"A": 15, "B": 0}},
    )

    # Valid candidate with proper gap of 15
    valid_cand = SchedulingCandidate(
        scheduled_jobs=[
            ScheduledJob("J1", "M1", 0.0, 10.0),
            ScheduledJob("J2", "M1", 25.0, 35.0),
        ],
        solver_id="injected_test",
        reported_makespan=35.0,
    )
    rep_valid = validate_scheduling_candidate(problem, valid_cand)
    assert rep_valid.validation_status == "VALID"
    assert rep_valid.is_feasible is True

    # Injected invalid candidate: gap between J1 and J2 is only 5 instead of 15!
    invalid_cand = SchedulingCandidate(
        scheduled_jobs=[
            ScheduledJob("J1", "M1", 0.0, 10.0),
            ScheduledJob("J2", "M1", 15.0, 25.0),  # Gap is 5, but setup is 15!
        ],
        solver_id="injected_fake",
        reported_makespan=25.0,
    )
    rep_invalid = validate_scheduling_candidate(problem, invalid_cand)
    assert rep_invalid.validation_status == "INVALID"
    assert rep_invalid.is_feasible is False
    assert any("Setup time violation" in err for err in rep_invalid.error_messages)


# ---------------------------------------------------------------------------
# 12. Anti-Elevation & Proof Integrity
# ---------------------------------------------------------------------------
def test_anti_elevation_and_competition_integrity():
    """Verify competition pipeline maintains anti-elevation and execution proof integrity."""
    problem = SchedulingProblem(
        problem_id="p_competition",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 5}, "J2": {"M1": 5}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={"A": {"A": 0, "B": 4}, "B": {"A": 4, "B": 0}},
    )

    # Run auto competition
    result = solve_scheduling(problem, solver_id="auto")
    assert result.validation_status == "VALID"
    assert result.selected_solver == "exact_reference"
    assert result.objective_value == 14.0

    # Injected candidate claiming PROVEN_OPTIMAL without valid proof
    fake_cand = SchedulingCandidate(
        scheduled_jobs=[
            ScheduledJob("J1", "M1", 0.0, 5.0),
            ScheduledJob("J2", "M1", 9.0, 14.0),
        ],
        solver_id="fake_solver",
        solver_status="OPTIMAL",
        reported_makespan=14.0,
    )
    res_injected = scheduling_competition(problem, candidate_pool_injected=[fake_cand])
    # Anti-elevation: injected candidate cannot generate execution proof
    assert res_injected.winner_execution_proof is None


# ---------------------------------------------------------------------------
# 13. Backward Compatibility: P3/S1-S3 Problems Unchanged
# ---------------------------------------------------------------------------
def test_backward_compatibility_omitted_setup_fields():
    """Verify problems without setup fields run identically to P3/S1-S3."""
    prob_p3_s1 = SchedulingProblem(
        problem_id="p3_s1_classic",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2", "J3"],
        machines=["M1", "M2"],
        processing_times={
            "J1": {"M1": 10, "M2": 12},
            "J2": {"M1": 8, "M2": 8},
            "J3": {"M1": 15, "M2": 10},
        },
    )
    assert prob_p3_s1.has_setup_times() is False
    assert prob_p3_s1.setup_times is None
    assert prob_p3_s1.setup_families is None

    cand = solve_scheduling_cp_sat(prob_p3_s1)
    assert cand.solver_status == "OPTIMAL"
    assert cand.reported_makespan == 18.0

    rep = validate_scheduling_candidate(prob_p3_s1, cand)
    assert rep.validation_status == "VALID"
    assert "total_setup_time" not in rep.metrics

    # CSV export schema check
    csv_out = export_scheduling_csv(prob_p3_s1, cand)
    assert '"machine_id","job_id","start_time","completion_time","duration","time_unit","status"' in csv_out


# ---------------------------------------------------------------------------
# 14. Oracle Comparison: CP-SAT vs Exact Reference on Small Instances
# ---------------------------------------------------------------------------
def test_oracle_cpsat_vs_exact_reference():
    """Exhaustive comparison between CP-SAT and exact reference on 3-job asymmetric setup instance."""
    # 3 jobs on 1 machine: 6 permutations
    # Setup matrix:
    #   A->B: 12, A->C: 3
    #   B->A: 4,  B->C: 15
    #   C->A: 8,  C->B: 2
    # Initial setup: A: 1, B: 5, C: 2
    problem = SchedulingProblem(
        problem_id="p3_s4_oracle",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2", "J3"],
        machines=["M1"],
        processing_times={"J1": {"M1": 5}, "J2": {"M1": 7}, "J3": {"M1": 6}},
        setup_families={"J1": "A", "J2": "B", "J3": "C"},
        initial_setup_times={"A": 1, "B": 5, "C": 2},
        setup_times={
            "A": {"A": 0, "B": 12, "C": 3},
            "B": {"A": 4, "B": 0, "C": 15},
            "C": {"A": 8, "B": 2, "C": 0},
        },
    )

    cand_exact = solve_scheduling_exact(problem)
    cand_cpsat = solve_scheduling_cp_sat(problem)

    assert cand_exact.solver_status == "OPTIMAL"
    assert cand_cpsat.solver_status == "OPTIMAL"

    # Both solvers must agree on the exact optimal makespan!
    assert cand_exact.reported_makespan == cand_cpsat.reported_makespan
    assert cand_exact.reported_makespan == 24.0

    rep_exact = validate_scheduling_candidate(problem, cand_exact)
    rep_cpsat = validate_scheduling_candidate(problem, cand_cpsat)

    assert rep_exact.validation_status == "VALID"
    assert rep_cpsat.validation_status == "VALID"
    assert rep_exact.recalculated_objective == rep_cpsat.recalculated_objective


# ---------------------------------------------------------------------------
# 15. Intake Normalization and HTTP API Integration
# ---------------------------------------------------------------------------
def test_intake_and_http_api_with_setup_times():
    """Verify structured intake and FastAPI /v1/solve handle setup times end-to-end."""
    payload = {
        "problem_id": "api_setup_prob",
        "problem_type": "parallel_machine_scheduling",
        "objective": "makespan",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 10}, "J2": {"M1": 10}},
        "changeover_times": {  # Alias for setup_times
            "A": {"A": 0, "B": 8},
            "B": {"A": 2, "B": 0},
        },
        "job_families": {"J1": "A", "J2": "B"},  # Alias for setup_families
        "initial_setup": {"A": 1, "B": 1},  # Alias for initial_setup_times
    }

    # 1. Intake
    intake_res = intake(payload)
    assert intake_res.status == "READY"
    assert intake_res.canonical_problem.has_setup_times() is True

    # 2. Solve intake
    solve_res = solve_intake(payload, solver_id="cp_sat")
    assert solve_res.validation_status == "VALID"
    assert solve_res.objective_value == 23.0

    # 3. HTTP API
    client = TestClient(app, base_url="http://127.0.0.1")
    response = client.post("/v1/solve", json={"problem": payload}, headers={"host": "127.0.0.1"})
    assert response.status_code == 200
    data = response.json()
    assert data["validation_status"] == "VALID"
    assert data["objective_value"] == 23.0
    assert len(data["solution"]) == 2

    # 4. HTTP API /v1/solve-intake
    resp_intake = client.post("/v1/solve-intake", json={"problem": payload}, headers={"host": "127.0.0.1"})
    assert resp_intake.status_code == 200
    data_intake = resp_intake.json()
    assert data_intake["validation_status"] == "VALID"
    assert data_intake["objective_value"] == 23.0


# ---------------------------------------------------------------------------
# 16. ChatGPT REWORK: Working Window Boundaries & Calendar Non-Overlap Tests
# ---------------------------------------------------------------------------
def test_calendar_window_boundary_setup_start():
    """Verify setup does not underflow or precede the start of an available window.

    Machine M1 is only available in [10, 50].
    Job J1 has duration 10 and initial setup 5.
    If solver starts J1 at 10, setup would be [5, 10], which is outside the available window!
    Solver must start J1 at >= 10 + 5 = 15, so setup [10, 15] is inside [10, 50].
    """
    problem = SchedulingProblem(
        problem_id="p3_s4_rework_boundary",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10}},
        setup_families={"J1": "A"},
        initial_setup_times={"A": 5},
        machine_calendars={"M1": {"available": [[10, 50]]}},
        horizon=50,
        time_unit="minute",
    )
    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    sj = cand.scheduled_jobs[0]
    assert sj.start_time >= 15
    assert sj.setup_time == 5
    assert sj.start_time - sj.setup_time >= 10

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"


def test_calendar_gap_between_windows_setup():
    """Verify setup does not fall into non-working gaps between available windows.

    Machine M1 has available windows [0, 15] and [25, 60] (gap [15, 25]).
    J1 (dur 10, fam A), J2 (dur 10, fam B).
    Setup A->B: 5.
    J1 executes in window 0 [0, 10].
    J2 is assigned to window 1. If J2 starts at 25, setup is [20, 25] which is in the gap!
    Solver must place setup inside window 1, so J2 must start at >= 25 + 5 = 30.
    """
    problem = SchedulingProblem(
        problem_id="p3_s4_rework_gap",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10}, "J2": {"M1": 10}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={"A": {"A": 0, "B": 5}, "B": {"A": 5, "B": 0}},
        machine_calendars={"M1": {"available": [[0, 15], [25, 60]]}},
        horizon=60,
        time_unit="minute",
    )
    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    sj1 = next(sj for sj in cand.scheduled_jobs if sj.job_id == "J1")
    sj2 = next(sj for sj in cand.scheduled_jobs if sj.job_id == "J2")
    assert sj1.start_time == 0
    assert sj1.completion_time == 10
    assert sj2.start_time >= 30
    assert sj2.setup_time == 5
    assert sj2.start_time - sj2.setup_time >= 25

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"


def test_calendar_window_too_small_for_setup_and_duration():
    """Verify solver rejects a window that fits duration alone but cannot fit setup + duration.

    Machine M1 has window 0 [0, 12] and window 1 [20, 50].
    Job J1 has duration 10 and initial setup 5 (total 15 > 12).
    Window 0 cannot fit 15, so solver must assign J1 to window 1.
    """
    problem = SchedulingProblem(
        problem_id="p3_s4_rework_window_size",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1"],
        processing_times={"J1": {"M1": 10}},
        setup_families={"J1": "A"},
        initial_setup_times={"A": 5},
        machine_calendars={"M1": {"available": [[0, 12], [20, 50]]}},
        horizon=50,
        time_unit="minute",
    )
    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    sj = cand.scheduled_jobs[0]
    assert sj.start_time >= 25
    assert sj.setup_time == 5
    assert sj.start_time - sj.setup_time >= 20

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"


def test_calendar_maintenance_intersection_with_successor_setup():
    """Verify successor setup does not intersect maintenance even when job starts after maintenance.

    M1: available [0, 60], maintenance [15, 25]. Windows: [0, 15] and [25, 60].
    J1 (dur 12, fam A), J2 (dur 10, fam B). Setup A->B: 8.
    J1 runs [0, 12] in window 0.
    J2 runs in window 1. If J2 started at 28, setup would be [20, 28], intersecting [15, 25].
    Solver must start J2 at >= 25 + 8 = 33, so setup is [25, 33] (free of maintenance).
    """
    problem = SchedulingProblem(
        problem_id="p3_s4_rework_maint_succ",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 12}, "J2": {"M1": 10}},
        setup_families={"J1": "A", "J2": "B"},
        setup_times={"A": {"A": 0, "B": 8}, "B": {"A": 8, "B": 0}},
        machine_calendars={
            "M1": {
                "available": [[0, 60]],
                "maintenance": [[15, 25]],
            }
        },
        horizon=60,
        time_unit="minute",
    )
    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    sj2 = next(sj for sj in cand.scheduled_jobs if sj.job_id == "J2")
    assert sj2.start_time >= 33
    assert sj2.setup_time == 8
    assert sj2.start_time - sj2.setup_time >= 25

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"


# ---------------------------------------------------------------------------
# 17. ChatGPT REWORK: Fractional Setup Times Lossless Preservation
# ---------------------------------------------------------------------------
def test_fractional_setup_times_lossless_preservation():
    """Verify non-integer fractional setup and changeover times are preserved losslessly.

    Tests that compute_exact_integer_scaling preserves fractional values like 0.25, 1.5, 2.75,
    without truncation to integer in the calendar-less path, and that independent validator
    strictly confirms validity.
    """
    problem = SchedulingProblem(
        problem_id="p3_s4_rework_fractional",
        problem_type="parallel_machine_scheduling",
        jobs=["J1", "J2"],
        machines=["M1"],
        processing_times={"J1": {"M1": 2.5}, "J2": {"M1": 3.75}},
        setup_families={"J1": "A", "J2": "B"},
        initial_setup_times={"A": 1.25, "B": 0.5},
        setup_times={
            "A": {"A": 0.0, "B": 2.25},
            "B": {"A": 1.5, "B": 0.0},
        },
    )

    # 1. Exact reference solve
    cand_exact = solve_scheduling_exact(problem)
    assert cand_exact.solver_status == "OPTIMAL"
    rep_exact = validate_scheduling_candidate(problem, cand_exact)
    assert rep_exact.validation_status == "VALID"

    # 2. CP-SAT solve
    cand_cpsat = solve_scheduling_cp_sat(problem)
    assert cand_cpsat.solver_status == "OPTIMAL"
    rep_cpsat = validate_scheduling_candidate(problem, cand_cpsat)
    assert rep_cpsat.validation_status == "VALID"

    # 3. Both must agree on exact makespan
    assert math.isclose(cand_exact.reported_makespan, cand_cpsat.reported_makespan, rel_tol=1e-9)

    # 4. Verify fractional setup times are preserved in ScheduledJob
    for sj in cand_cpsat.scheduled_jobs:
        assert isinstance(sj.setup_time, float)
        assert sj.setup_time in (1.25, 0.5, 2.25, 1.5)
        # Check start and completion are fractional as expected
        assert not float(sj.start_time).is_integer() or sj.start_time == 0.0 or not float(sj.completion_time).is_integer()

    # Sequence should be J2 (init 0.5 + 3.75 = 4.25) -> J1 (setup 1.5 + 2.5 = 8.25)
    # vs J1 (init 1.25 + 2.5 = 3.75) -> J2 (setup 2.25 + 3.75 = 9.75).
    # Optimal sequence is J2 -> J1 with makespan 8.25!
    assert math.isclose(cand_cpsat.reported_makespan, 8.25, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# 18. ChatGPT REWORK: Alternative Machine Selection with Setups & Calendars
# ---------------------------------------------------------------------------
def test_alternative_machine_selection_with_setup_and_calendars():
    """Verify solver chooses alternative machine when one machine is blocked by setup + maintenance.

    M1 has maintenance [5, 25] and initial setup 5 (cannot start until 30).
    M2 has no maintenance, available [0, 50], initial setup 1 (starts at 1).
    J1 (dur 10) should choose M2 to achieve much lower makespan (11 on M2 vs 40 on M1).
    """
    problem = SchedulingProblem(
        problem_id="p3_s4_rework_alt_machine",
        problem_type="parallel_machine_scheduling",
        jobs=["J1"],
        machines=["M1", "M2"],
        processing_times={"J1": {"M1": 10, "M2": 10}},
        setup_families={"J1": "A"},
        initial_setup_times={"M1": {"A": 5}, "M2": {"A": 1}},
        machine_calendars={
            "M1": {
                "available": [[0, 50]],
                "maintenance": [[5, 25]],
            },
            "M2": {
                "available": [[0, 50]],
            },
        },
        horizon=50,
        time_unit="minute",
    )
    cand = solve_scheduling_cp_sat(problem)
    assert cand.solver_status == "OPTIMAL"
    sj = cand.scheduled_jobs[0]
    assert sj.machine_id == "M2"
    assert sj.start_time == 1
    assert sj.completion_time == 11
    assert sj.setup_time == 1

    rep = validate_scheduling_candidate(problem, cand)
    assert rep.validation_status == "VALID"
