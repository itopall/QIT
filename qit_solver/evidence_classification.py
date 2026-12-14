"""Dependency-light classification of independently validated solver evidence."""

from qit_solver.constants import (
    CP_SAT_SOLVER_ID, EXACT_REFERENCE_SOLVER_ID, QUANTUM_LOCAL_SOLVER_ID,
    QUANTUM_RAW_SOLVER_ID, QUANTUM_REPAIRED_SOLVER_ID, RANDOM_RAW_SOLVER_ID,
    RANDOM_REPAIRED_SOLVER_ID,
)
from qit_solver.optimality import PROVEN_OPTIMAL

def evidence_class(solver, result):
    if result.get("status") != "SUCCESS":
        return "NO_VALID_SOLUTION"
    # The worker's shared proof rule already requires exact_reference or cp_sat with certified proof; contradictory rows never upgrade.
    if result.get("proof_status") == PROVEN_OPTIMAL and solver in (EXACT_REFERENCE_SOLVER_ID, CP_SAT_SOLVER_ID):
        return "VALIDATED_PROVEN_OPTIMAL"
    if solver == CP_SAT_SOLVER_ID:
        # #430: CP-SAT returned no solution and the validated EDD/SPT warm-start plan was returned instead;
        # the plan is a rule-based (heuristic) result, never labelled as a CP-SAT search result.
        if result.get("solution_source") == "WARM_START_PLAN":
            return "VALIDATED_FEASIBLE_HEURISTIC"
        return "VALIDATED_FEASIBLE_CP_SAT"
    if solver in (QUANTUM_LOCAL_SOLVER_ID, QUANTUM_RAW_SOLVER_ID, QUANTUM_REPAIRED_SOLVER_ID):
        return "VALIDATED_FEASIBLE_LOCAL_SIMULATOR"
    if solver in (RANDOM_RAW_SOLVER_ID, RANDOM_REPAIRED_SOLVER_ID):
        return "VALIDATED_FEASIBLE_RANDOM_CONTROL"
    return "VALIDATED_FEASIBLE_HEURISTIC"
