"""Static and pure-function guards; never launch a worker or solver."""
import ast
from pathlib import Path

from qit_solver.constants import CP_SAT_SOLVER_ID, EXACT_REFERENCE_SOLVER_ID, QUANTUM_LOCAL_SOLVER_ID
from qit_solver.evidence_classification import evidence_class

ROOT = Path(__file__).resolve().parents[1]


def _module_imports(path):
    tree = ast.parse((ROOT / path).read_text())
    return {
        node.module
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module
    }


def test_worker_does_not_import_benchmark_or_numerical_stack():
    imports = _module_imports('qit_solver/http_worker.py')
    assert 'qit_solver.evidence_classification' in imports
    assert not imports.intersection({'qit_solver.benchmark', 'qit_solver.lower_bound',
                                     'numpy', 'scipy', 'pandas', 'ortools.sat.python.cp_model'})


def test_evidence_classifier_has_no_benchmark_or_numerical_imports():
    imports = _module_imports('qit_solver/evidence_classification.py')
    assert imports == {'qit_solver.constants', 'qit_solver.optimality'}


def test_evidence_classification_rejects_unproven_and_invalid_results():
    assert evidence_class(EXACT_REFERENCE_SOLVER_ID, {'status': 'ERROR', 'proof_status': 'PROVEN_OPTIMAL'}) == 'NO_VALID_SOLUTION'
    assert evidence_class(CP_SAT_SOLVER_ID, {'status': 'SUCCESS', 'proof_status': 'NONE'}) == 'VALIDATED_FEASIBLE_CP_SAT'
    assert evidence_class(QUANTUM_LOCAL_SOLVER_ID, {'status': 'SUCCESS', 'proof_status': 'NONE'}) == 'VALIDATED_FEASIBLE_LOCAL_SIMULATOR'
    assert evidence_class(EXACT_REFERENCE_SOLVER_ID, {'status': 'SUCCESS', 'proof_status': 'PROVEN_OPTIMAL'}) == 'VALIDATED_PROVEN_OPTIMAL'
