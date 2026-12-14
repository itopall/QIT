"""#372 (K4 yerel ön prova R1): HTTP yolunda CP-SAT varsayılan süre sınırı alt süreç zaman aşımıyla çakışmaz.

Önceki davranış: istemci ``time_limit`` vermediğinde CP-SAT 30 s kütüphane varsayılanıyla çalışıyordu;
``QIT_HTTP_SOLVER_TIMEOUT_SECONDS`` varsayılanı da 30 s olduğundan 120x8 ``/v1/decision/solve`` + ``cp_sat``
30,04 s'de ``ExecutionFailure("timeout")`` (HTTP 504) ile bitiyor ve CP-SAT'ın bulduğu çözüm kayboluyordu.
Deterministik testler süreyi enjekte eder; gerçek alt süreçli uç test ``wallclock`` ile işaretlidir.
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import sys

import pytest

import qit_solver.decision as decision_module
import qit_solver.http_execution as execution_module
import qit_solver.http_worker as worker
from qit_solver.constants import DEFAULT_CP_SAT_TIME_LIMIT
from qit_solver.http_execution import (
    HTTP_SOLVER_TIME_RESERVE_SECONDS,
    MAX_TIMEOUT_LIMIT_SECONDS,
    ExecutionFailure,
    capacity,
    default_cp_sat_time_limit,
    execute,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
LARGE = ROOT / "fixtures" / "pilot_uat" / "pilot_large_feasible_120x8.json"


def _problem() -> dict:
    return json.loads(LARGE.read_text(encoding="utf-8"))


def _setup_problem(n_jobs: int = 40) -> dict:
    """120x8'in ilk işleri + 3 hazırlık ailesi: zamanlama compare planı bu problemde CP-SAT koşar (#471 B1)."""
    src = _problem()
    jobs = src["jobs"][:n_jobs]
    fams = ["FA", "FB", "FC"]
    return {
        "problem_id": f"k4_372_setup_{n_jobs}x8", "problem_type": "parallel_machine_scheduling", "version": "1.0.0",
        "jobs": jobs, "machines": src["machines"],
        "processing_times": {j: src["processing_times"][j] for j in jobs},
        "setup_families": {j: fams[i % 3] for i, j in enumerate(jobs)},
        "initial_setup_times": {"FA": 5.0, "FB": 8.0, "FC": 11.0},
        "setup_times": {a: {b: float(3 + 2 * abs(i - k)) for k, b in enumerate(fams) if b != a}
                        for i, a in enumerate(fams)},
    }


def test_default_budget_at_shipped_timeout_leaves_reserve():
    # Gönderilen varsayılan: yürütme 30 s → tek çözüm 25 s, senaryo (iki ardışık çözüm) 12,5 s.
    assert default_cp_sat_time_limit(30.0, 1) == 25.0
    assert default_cp_sat_time_limit(30.0, 2) == 12.5
    # Kısa sürelerde sürenin yarısı pay olarak kalır; uzun sürelerde kütüphane varsayılanı aşılmaz.
    assert default_cp_sat_time_limit(4.0, 1) == 2.0
    assert default_cp_sat_time_limit(MAX_TIMEOUT_LIMIT_SECONDS, 1) == DEFAULT_CP_SAT_TIME_LIMIT


@pytest.mark.parametrize("timeout", [0.05, 1.0, 5.0, 10.0, 20.0, 30.0, 35.0, MAX_TIMEOUT_LIMIT_SECONDS])
@pytest.mark.parametrize("solves", [1, 2])
def test_total_solver_budget_never_reaches_execution_timeout(timeout, solves):
    total = default_cp_sat_time_limit(timeout, solves) * solves
    assert total <= timeout - min(HTTP_SOLVER_TIME_RESERVE_SECONDS, timeout / 2.0) + 1e-9
    assert total < timeout


@pytest.mark.parametrize("timeout, solves", [(0.0, 1), (-1.0, 1), (30.0, 0)])
def test_invalid_budget_inputs_are_rejected(timeout, solves):
    with pytest.raises(ValueError):
        default_cp_sat_time_limit(timeout, solves)


def test_worker_config_respects_client_time_limit_and_lns_and_direct_calls():
    base = {"solver": "cp_sat", "timeout_seconds": 30.0}
    assert worker._cp_sat_config(dict(base), 1) == {"time_limit": 25.0}
    assert worker._cp_sat_config(dict(base, cp_sat={"num_workers": 1}), 1) == {"num_workers": 1, "time_limit": 25.0}
    # İstemcinin verdiği süre (tavanı API denetler) olduğu gibi kalır.
    assert worker._cp_sat_config(dict(base, cp_sat={"time_limit": 8}), 1) == {"time_limit": 8}
    # Adaptive LNS, CP-SAT ayarına geri düştüğü için mühürlü duvar bütçesi (#335) değişmez.
    for lns in worker.ADAPTIVE_LNS_EVIDENCE_SOLVERS:
        assert worker._cp_sat_config(dict(base, solver=lns), 1) is None
    # timeout_seconds taşımayan doğrudan çağrılar eski davranışı korur.
    assert worker._cp_sat_config({"solver": "cp_sat"}, 1) is None


def _capture(monkeypatch, name):
    seen = {}

    def fake(problem, *args, **kwargs):
        seen["kwargs"] = kwargs
        return {"result": {}, "baseline": {"result": {}}, "scenario": None}

    monkeypatch.setattr(decision_module, name, fake)
    monkeypatch.setattr(worker, "_verify", lambda problem, data: None)
    return seen


def test_decision_solve_and_scenario_pass_bounded_cp_sat_config(monkeypatch):
    request = {"problem": _problem(), "solver": "cp_sat", "timeout_seconds": 30.0}
    seen = _capture(monkeypatch, "solve_and_analyze")
    worker.run(dict(request, kind="decision_solve"))
    assert seen["kwargs"] == {"cp_sat_config": {"time_limit": 25.0}}

    seen = _capture(monkeypatch, "scenario")
    worker.run(dict(request, kind="decision_scenario", operation={"type": "machine_unavailable", "machine": "M1"}))
    assert seen["kwargs"] == {"cp_sat_config": {"time_limit": 12.5}}


def test_decision_compare_passes_bounded_cp_sat_config(monkeypatch):
    seen = {}

    def fake(problem, **kwargs):
        seen["kwargs"] = kwargs
        return {"winner_solver": "cp_sat", "best_valid_objective": 1.0}

    monkeypatch.setattr(decision_module, "compare_solvers", fake)
    worker.run({"kind": "decision_compare", "problem": _setup_problem(), "solver": "auto", "timeout_seconds": 30.0})
    assert seen["kwargs"] == {"cp_sat_config": {"time_limit": 25.0}}


def test_compare_solvers_forwards_cp_sat_config_to_the_competition(monkeypatch):
    from qit_solver.model import parse_problem_dict
    seen = {}
    real_solve = decision_module.solve

    def spy(problem, **kwargs):
        seen["kwargs"] = kwargs
        return real_solve(problem, **kwargs)

    monkeypatch.setattr(decision_module, "solve", spy)
    data = decision_module.compare_solvers(parse_problem_dict(_setup_problem(8)), cp_sat_config={"time_limit": 1.0})
    assert seen["kwargs"] == {"solver_id": "compare", "cp_sat_config": {"time_limit": 1.0}}
    assert "cp_sat" in {row["solver"] for row in data["rows"]}


def test_execute_sends_its_timeout_to_the_worker(monkeypatch):
    original_exec = asyncio.create_subprocess_exec

    async def echo(*args, **kwargs):
        code = ("import json, sys; r = json.load(sys.stdin); "
                "sys.stdout.write(json.dumps({'status': 'ok', 'result': {'timeout_seconds': r['timeout_seconds']}}))")
        return await original_exec(sys.executable, "-c", code, **kwargs)

    monkeypatch.setattr(execution_module.asyncio, "create_subprocess_exec", echo)
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "12.5")
    result = asyncio.run(execute("decision_solve", {"problem_id": "x"}, solver="cp_sat"))
    assert result == {"timeout_seconds": 12.5}
    assert capacity.active == 0


@pytest.mark.wallclock
@pytest.mark.skipif(sys.platform != "linux", reason="HTTP solver subprocess is Linux-only")
def test_real_decision_solve_cp_sat_120x8_returns_within_short_timeout(monkeypatch):
    """Gerçek alt süreç: 4 s yürütme süresinde 120x8 CP-SAT 2 s ile biter; önceki 30 s varsayılanla 504'tü."""
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "4")
    try:
        data = asyncio.run(execute("decision_solve", _problem(), solver="cp_sat"))
    except ExecutionFailure as exc:  # pragma: no cover - failure path is the regression
        pytest.fail(f"decision_solve ended with ExecutionFailure({exc.kind!r})")
    assert data["result"]["selected_solver"] == "cp_sat"
    assert data["result"]["metadata"]["time_limit"] == 2.0
    assert capacity.active == 0


@pytest.mark.wallclock
@pytest.mark.skipif(sys.platform != "linux", reason="HTTP solver subprocess is Linux-only")
def test_real_decision_compare_with_setup_times_returns_within_short_timeout(monkeypatch):
    """#471 B1: hazırlık süreli 40x8 compare planı CP-SAT koşar; önceki 30 s varsayılanla 6 s'de zaman aşımıydı."""
    monkeypatch.setenv("QIT_HTTP_SOLVER_TIMEOUT_SECONDS", "6")
    try:
        data = asyncio.run(execute("decision_compare", _setup_problem()))
    except ExecutionFailure as exc:  # pragma: no cover - failure path is the regression
        pytest.fail(f"decision_compare ended with ExecutionFailure({exc.kind!r})")
    assert any(row["solver"] == "cp_sat" and row["valid"] for row in data["rows"])
    assert capacity.active == 0
