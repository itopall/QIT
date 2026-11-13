"""P5/S2-c (Issue #166): LNS / kuantum destek denetimi, sınır ve negatif testleri (çözücü ÇALIŞTIRILMAZ)."""
import json

import pytest

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ra_benchmark as ra
from qit_solver import p5_support as sup
from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance

NS, NA, OK = pb.NOT_SUPPORTED, pb.NOT_APPLICABLE, sup.SUPPORTED


def _ra(n, band="LOW", seed=42):
    return parse_problem_dict(generate_scaling_instance(n, band, seed))


class _P:
    """Seçenek sayısı ayarlanabilir sahte RA problemi (sınır testleri için)."""
    problem_type = "constrained_resource_allocation"

    def __init__(self, n_tasks, opts_per_task):
        self.tasks = [f"t{i}" for i in range(n_tasks)]
        self._o = opts_per_task

    def get_eligible_options(self, t):
        return [f"o{i}" for i in range(self._o)]


@pytest.fixture(scope="module")
def sched():
    return parse_problem_dict(json.load(open("examples/parallel_machine_scheduling_sample.json")))


# ---- quantum_local ------------------------------------------------------------------
@pytest.mark.parametrize("tasks,opts,exp", [(4, 4, OK), (8, 2, OK), (4, 5, NS), (17, 1, NS), (16, 1, OK)])
def test_quantum_local_qubit_boundary(tasks, opts, exp):
    d = sup.check_extended_support("quantum_local", _P(tasks, opts))
    assert d.decision == exp and d.qubits == tasks * opts


def test_quantum_local_real_instances():
    assert sup.check_extended_support("quantum_local", _ra(4, "LOW")).decision == OK
    assert sup.check_extended_support("quantum_local", _ra(6, "MED")).decision in (OK, NS)


# ---- LNS ----------------------------------------------------------------------------
def test_lns_n4_k4_not_applicable():
    for solver in ("adaptive_lns", "lns_qaoa"):
        d = sup.check_extended_support(solver, _ra(4, "LOW"), subproblem_tasks=4, subproblem_qubits=8, shots=256)
        assert d.decision == NA and "k=4" in d.reason


def test_lns_n_gt_k_supported_and_neighborhood_param():
    assert sup.check_extended_support("adaptive_lns", _P(5, 2)).decision == OK
    assert sup.check_extended_support("adaptive_lns", _P(5, 2), neighborhood_size=5).decision == NA


# ---- lns_qaoa sınırları ---------------------------------------------------------------
def _q(**kw):
    base = dict(subproblem_tasks=4, subproblem_qubits=16, shots=1024)
    base.update(kw)
    return sup.check_extended_support("lns_qaoa", _P(8, 4), **base)


def test_lns_qaoa_at_limits_supported():
    d = _q()
    assert d.decision == OK and d.qubits == 16


@pytest.mark.parametrize("kw,frag", [
    ({"subproblem_tasks": 5}, "görev"), ({"subproblem_qubits": 17}, "qubit"), ({"shots": 1025}, "shot"),
])
def test_lns_qaoa_over_limit(kw, frag):
    d = _q(**kw)
    assert d.decision == NS and frag in d.reason


def test_lns_qaoa_adaptive_rejected():
    d = _q(adaptive=True)
    assert d.decision == NS and "adaptif" in d.reason


@pytest.mark.parametrize("kw", [{"subproblem_tasks": 0}, {"shots": 0}, {"subproblem_qubits": -1},
                                {"shots": True}, {"shots": 10.5}, {"subproblem_tasks": None}])
def test_lns_qaoa_invalid_or_missing_params(kw):
    assert _q(**kw).decision == NS


# ---- çizelgeleme / negatif -----------------------------------------------------------
@pytest.mark.parametrize("solver", sup.EXTENDED_SOLVERS)
def test_scheduling_not_supported(solver, sched):
    d = sup.check_extended_support(solver, sched, subproblem_tasks=4, subproblem_qubits=8, shots=100)
    assert d.decision == NS and "çizelgeleme" in d.reason


def test_unknown_solver_and_unknown_family():
    assert sup.check_extended_support("quantum_raw", _P(2, 2)).decision == NS
    p = _P(2, 2)
    p.problem_type = "other"
    assert sup.check_extended_support("quantum_local", p).decision == NS


def test_support_check_does_not_run_solvers(monkeypatch):
    import qit_solver.adapter as ad
    def boom(*a, **k):
        raise AssertionError("çözücü çağrılmamalı")
    monkeypatch.setattr(ad.CPSATSolverAdapter, "solve", boom)
    sup.check_extended_support("quantum_local", _ra(4))
    sup.check_extended_support("adaptive_lns", _ra(6, "MED"))


def test_ra_runner_support_unchanged():
    p = _ra(4)
    for s in ("quantum_local", "adaptive_lns", "lns_qaoa"):
        assert "desteklenmeyen" in ra.check_ra_solver_support(s, p)
    assert set(ra.RA_SOLVERS) == {"cp_sat", "classical_heuristic", "exact_reference"}


def test_support_table_decisions_valid():
    assert all(row[2] in sup.DECISIONS for row in sup.SUPPORT_TABLE)
    assert {r[0] for r in sup.SUPPORT_TABLE} >= {"quantum_local", "adaptive_lns", "lns_qaoa"}


# ---- bütçe türleri ve yapılandırılmış adım bütçesi -------------------------------------
def test_step_budget_detail_structured():
    d = ra.step_budget_detail("classical_heuristic")
    assert d == {"max_restarts": 5, "max_iterations_per_restart": 500, "max_total_steps": 2500}
    assert ra.step_budget_detail("cp_sat") == NA and ra.step_budget_detail("exact_reference") == NA


def test_budget_kinds_not_mixed_in_records():
    cfg = ra.RAInstanceConfig("x", "small", 4, "LOW", 42)
    for solver, kind, secs, detail in (("cp_sat", "seconds", 0.5, NA), ("classical_heuristic", "steps", NA, True),
                                       ("exact_reference", "none", NA, NA)):
        rec = ra.build_ra_unsupported_record(cfg, solver, 1, 0.5, "t")
        assert (rec.budget_kind, rec.budget_seconds) == (kind, secs)
        assert (rec.budget_detail != NA) == (detail is True)


def test_budget_detail_s1_csv_compat():
    import dataclasses
    assert "budget_detail" not in pb.CSV_COLUMNS_S2 and "budget_detail" not in pb.CSV_COLUMNS
    assert "budget_detail" not in {f.name for f in dataclasses.fields(pb.RunRecord)}
    rec = ra.build_ra_unsupported_record(ra.RAInstanceConfig("x", "small", 4, "LOW", 42), "classical_heuristic", 1, 0.5, "t")
    assert rec.to_dict()["budget_detail"]["max_total_steps"] == 2500
