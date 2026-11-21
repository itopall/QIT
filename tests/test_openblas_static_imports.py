"""Static and pure-function guards; never launch a worker or solver."""
import ast
from pathlib import Path

import pytest

from qit_solver import benchmark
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


@pytest.mark.parametrize('solver,status,proof,expected', [
    ('exact_reference', 'ERROR', 'PROVEN_OPTIMAL', 'NO_VALID_SOLUTION'),
    ('cp_sat', 'TIMEOUT', 'PROVEN_OPTIMAL', 'NO_VALID_SOLUTION'),
    ('classical_heuristic', 'UNSUPPORTED', 'NONE', 'NO_VALID_SOLUTION'),
    ('exact_reference', 'SUCCESS', 'PROVEN_OPTIMAL', 'VALIDATED_PROVEN_OPTIMAL'),
    ('cp_sat', 'SUCCESS', 'PROVEN_OPTIMAL', 'VALIDATED_PROVEN_OPTIMAL'),
    ('exact_reference', 'SUCCESS', 'NONE', 'VALIDATED_FEASIBLE_HEURISTIC'),
    ('cp_sat', 'SUCCESS', 'NONE', 'VALIDATED_FEASIBLE_CP_SAT'),
    ('classical_heuristic', 'SUCCESS', 'PROVEN_OPTIMAL', 'VALIDATED_FEASIBLE_HEURISTIC'),
    ('quantum_local', 'SUCCESS', 'NONE', 'VALIDATED_FEASIBLE_LOCAL_SIMULATOR'),
    ('quantum_raw', 'SUCCESS', 'PROVEN_OPTIMAL', 'VALIDATED_FEASIBLE_LOCAL_SIMULATOR'),
    ('quantum_repaired', 'SUCCESS', 'NONE', 'VALIDATED_FEASIBLE_LOCAL_SIMULATOR'),
    ('random_raw', 'SUCCESS', 'NONE', 'VALIDATED_FEASIBLE_RANDOM_CONTROL'),
    ('random_repaired', 'SUCCESS', 'PROVEN_OPTIMAL', 'VALIDATED_FEASIBLE_RANDOM_CONTROL'),
    ('unknown_solver', 'SUCCESS', 'NONE', 'VALIDATED_FEASIBLE_HEURISTIC'),
])
def test_evidence_class_preserves_benchmark_api(solver, status, proof, expected):
    result = {'status': status, 'proof_status': proof}
    assert benchmark.evidence_class is evidence_class
    assert benchmark.evidence_class(solver, result) == expected
