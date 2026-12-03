"""Issue #336: Adaptive LNS komşuluk havuzu güncel çözümden yeniden üretilebilir (opt-in).

Kapsam:
1. Varsayılan (`pool_refresh=False`) davranış origin/main ile birebir aynıdır: aynı final objective,
   aynı kabul sayısı ve aynı komşuluk dizisi; havuz başlangıç çözümünden bir kez üretilip döngülenir.
2. `pool_refresh=True`: ilk yenilemeye kadar yörünge aynıdır; kabul edilen hamleden sonra havuz güncel
   çözümden, tükenen havuz türetilmiş tohumla yeniden üretilir.
3. Yeni politika `high_cost_anchored_random`: tohumlu, deterministik, her komşulukta yüksek maliyetli bir çapa.
4. API/adapter doğrulaması ve anti-elevation (`PROVEN_OPTIMAL` yok).

Testler zamanlamaya bağlı değildir (duvar bütçesi verilmez).
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from fastapi.testclient import TestClient

from qit_solver import decomposition
from qit_solver.adapter import ADAPTIVE_LNS_STOP_STEP_BUDGET, AdaptiveLNSAdapter
from qit_solver.api import app
from qit_solver.classical_heuristic import solve_classical_heuristic
from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID
from qit_solver.decomposition import (
    ANCHORED_RANDOM_POOL_CAP,
    POOL_REFRESH_SEED_STRIDE,
    _select_high_cost_anchored_random,
    pool_refresh_seed,
    run_adaptive_decomposition_harness,
    select_neighborhoods,
)
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import PROVEN_OPTIMAL
from qit_solver.p6_s5_generator import make_cra_two_axis_problem

SOLVER_CONFIG = {"time_limit": 1.0, "num_workers": 1, "seed": 42}

# origin/main 78804ae ile üretilen parmak izi: n20 tight_constrained 101, high_cost_priority,
# adaptive_k4_k6, seed=42, budget=1200 (k=4 havuzu tükenip başa döner: 1109 farklı komşuluk).
GOLDEN_FINAL_OBJECTIVE = 647.0
GOLDEN_MOVES_ACCEPTED = 2
GOLDEN_DISTINCT = 1109
GOLDEN_SEQUENCE_SHA16 = "190e365d0ec57b67"


def _problem(n: int = 20, profile: str = "tight_constrained", instance_seed: int = 101):
    return parse_problem_dict(make_cra_two_axis_problem(num_tasks=n, profile=profile, instance_seed=instance_seed))


def _sequence_sha16(res) -> str:
    return hashlib.sha256("|".join(s.neighborhood_id for s in res.steps).encode()).hexdigest()[:16]


def _run(problem, init, **kw):
    params: dict[str, Any] = dict(mode="adaptive_k4_k6", base_policy="high_cost_priority", budget=1200, seed=42,
                                  solver_config=SOLVER_CONFIG)
    params.update(kw)
    return run_adaptive_decomposition_harness(problem, dict(init), **params)


@pytest.fixture(scope="module")
def golden_case():
    problem = _problem()
    init = dict(solve_classical_heuristic(problem).assignment)
    default_res = _run(problem, init)
    return problem, init, default_res


# --- 1. Varsayılan davranış korunur -------------------------------------------------------------


def test_default_matches_origin_main_fingerprint(golden_case):
    _, _, res = golden_case
    assert res.final_objective == GOLDEN_FINAL_OBJECTIVE
    assert res.moves_accepted == GOLDEN_MOVES_ACCEPTED
    assert len(res.steps) == 1200
    assert len({tuple(s.selected_tasks) for s in res.steps}) == GOLDEN_DISTINCT
    assert _sequence_sha16(res) == GOLDEN_SEQUENCE_SHA16
    assert res.pool_refreshes == 0


def test_explicit_off_equals_default(golden_case):
    problem, init, default_res = golden_case
    off_res = _run(problem, init, pool_refresh=False)
    assert [s.neighborhood_id for s in off_res.steps] == [s.neighborhood_id for s in default_res.steps]
    assert off_res.final_objective == default_res.final_objective
    assert off_res.final_assignment == default_res.final_assignment
    assert off_res.pool_refreshes == 0


def test_default_cycles_static_pool_from_initial_incumbent(golden_case):
    """Kabul olsa da havuz yenilenmez: k'inci kullanımdaki komşuluk = başlangıç havuzu[i % len]."""
    problem, init, res = golden_case
    pools = {
        k: select_neighborhoods(problem, init, policy="high_cost_priority", budget=1200, seed=42, neighborhood_size=k)
        for k in (4, 6)
    }
    used = {4: 0, 6: 0}
    for step in res.steps:
        k = step.neighborhood_size
        assert tuple(step.selected_tasks) == pools[k][used[k] % len(pools[k])]
        used[k] += 1
    assert used[4] > len(pools[4]), "test vakası k=4 havuzunun başa dönmesini kapsamalı"


# --- 2. pool_refresh=True ------------------------------------------------------------------------


def test_refresh_identical_until_first_refresh_and_regenerates(golden_case):
    problem, init, off_res = golden_case
    on_res = _run(problem, init, pool_refresh=True)
    first_accept = next(i for i, s in enumerate(off_res.steps) if s.accepted)
    prefix = first_accept + 1
    assert [s.neighborhood_id for s in on_res.steps[:prefix]] == [s.neighborhood_id for s in off_res.steps[:prefix]]
    assert on_res.pool_refreshes > 0
    # Kabulden sonra yörünge ayrışır: yenilenmiş havuz statik havuzla aynı diziyi vermez.
    assert [s.neighborhood_id for s in on_res.steps] != [s.neighborhood_id for s in off_res.steps]
    assert on_res.final_objective <= on_res.initial_objective


def test_refresh_after_accept_uses_current_incumbent(monkeypatch, golden_case):
    problem, init, _ = golden_case
    calls = []
    original = decomposition.select_neighborhoods

    def recorder(*args, **kwargs):
        pool = original(*args, **kwargs)
        calls.append({
            "k": kwargs["neighborhood_size"],
            "seed": kwargs["seed"],
            "incumbent": dict(kwargs["incumbent_assignment"]),
            "pool": pool,
        })
        return pool

    monkeypatch.setattr(decomposition, "select_neighborhoods", recorder)
    res = _run(problem, init, pool_refresh=True, budget=300)

    first_accept = next(i for i, s in enumerate(res.steps) if s.accepted)
    # İlk iki çağrı başlangıç havuzları (k=4, k=6), özgün tohumla ve başlangıç çözümüyle.
    assert [c["k"] for c in calls[:2]] == [4, 6]
    assert all(c["seed"] == 42 and c["incumbent"] == init for c in calls[:2])
    # Kabulden sonraki yenileme: iki havuz, tohum indeksi 1, güncel çözümle (başlangıçtan farklı).
    refresh = calls[2:4]
    assert [c["k"] for c in refresh] == [4, 6]
    assert all(c["seed"] == pool_refresh_seed(42, 1) == 42 + POOL_REFRESH_SEED_STRIDE for c in refresh)
    assert all(c["incumbent"] != init for c in refresh)
    # Kabulden sonraki adım k=4'e döner ve yeni havuzun ilk komşuluğunu seçer.
    next_step = res.steps[first_accept + 1]
    assert next_step.neighborhood_size == 4
    assert tuple(next_step.selected_tasks) == refresh[0]["pool"][0]


def test_refresh_regenerates_exhausted_pool_with_new_seed(monkeypatch):
    """Havuz tükenince başa dönülmez; türetilmiş tohumla yeniden üretilir (kabul olmasa bile)."""
    problem = _problem()
    init = dict(solve_classical_heuristic(problem).assignment)
    original = decomposition.select_neighborhoods
    seeds = []

    def tiny_pool(*args, **kwargs):
        seeds.append(kwargs["seed"])
        return original(*args, **kwargs)[:2]

    monkeypatch.setattr(decomposition, "select_neighborhoods", tiny_pool)
    off_res = _run(problem, init, mode="fixed_k4", base_policy="high_cost_anchored_random", budget=8)
    off_distinct = {tuple(s.selected_tasks) for s in off_res.steps}
    seeds_off = list(seeds)
    seeds.clear()
    on_res = _run(problem, init, mode="fixed_k4", base_policy="high_cost_anchored_random", budget=8,
                  pool_refresh=True)
    on_distinct = {tuple(s.selected_tasks) for s in on_res.steps}

    assert seeds_off == [42]
    assert len(off_distinct) <= 2
    assert on_res.pool_refreshes >= 3
    assert seeds[0] == 42
    assert seeds[1:] == [pool_refresh_seed(42, i) for i in range(1, len(seeds))]
    assert len(on_distinct) > len(off_distinct)


def test_pool_refresh_seed_derivation():
    assert pool_refresh_seed(42, 0) == 42
    assert pool_refresh_seed(None, 0) is None
    assert pool_refresh_seed(42, 2) == 42 + 2 * POOL_REFRESH_SEED_STRIDE
    assert pool_refresh_seed(None, 1) == POOL_REFRESH_SEED_STRIDE


# --- 3. high_cost_anchored_random --------------------------------------------------------------


@pytest.mark.parametrize("k,top_k", [(4, 12), (6, 14)])
def test_anchored_random_policy_contains_high_cost_anchor(k, top_k):
    problem = _problem(n=60)
    init = dict(solve_classical_heuristic(problem).assignment)
    pool = select_neighborhoods(problem, init, policy="high_cost_anchored_random", budget=200, seed=42,
                                neighborhood_size=k)
    ranked = sorted(problem.tasks, key=lambda t: (-problem.get_cost(t, init[t]), t))
    top = set(ranked[:top_k])
    assert len(pool) == 200
    assert len(set(pool)) == len(pool)
    for nb in pool:
        assert len(nb) == k and len(set(nb)) == k and tuple(sorted(nb)) == nb
        assert top & set(nb)
    # Yalnız yüksek maliyetli görevlerle sınırlı kalmaz (high_cost_priority'den farkı).
    assert any(set(nb) - top for nb in pool)


def test_anchored_random_policy_is_seeded_and_deterministic():
    problem = _problem(n=60)
    init = dict(solve_classical_heuristic(problem).assignment)

    def pool(seed):
        return select_neighborhoods(problem, init, policy="high_cost_anchored_random", budget=50, seed=seed,
                                    neighborhood_size=4)

    assert pool(42) == pool(42)
    assert pool(42) != pool(52)
    # Mevcut deterministik politika tohumdan bağımsız kalır (değişmedi).
    hc = [select_neighborhoods(problem, init, policy="high_cost_priority", budget=50, seed=s, neighborhood_size=4)
          for s in (42, 52)]
    assert hc[0] == hc[1]


@pytest.mark.parametrize("k", [4, 6])
def test_anchored_random_pool_size_is_decoupled_from_step_budget(k):
    """PR #339 REWORK: havuz boyutu adım bütçesiyle büyümez; budget >= üst sınır ise havuz aynıdır."""
    problem = _problem()
    init = dict(solve_classical_heuristic(problem).assignment)

    def pool(budget):
        return select_neighborhoods(problem, init, policy="high_cost_anchored_random", budget=budget, seed=42,
                                    neighborhood_size=k)

    big = pool(1_000_000)
    assert len(big) == ANCHORED_RANDOM_POOL_CAP
    assert big == pool(5000) == pool(ANCHORED_RANDOM_POOL_CAP)
    # Üst sınırın altındaki bütçe hâlâ bağlayıcıdır.
    assert len(pool(50)) == 50


def test_anchored_random_pool_stops_at_reachable_neighborhoods():
    """Erişilebilir farklı komşuluk sayısı üst sınırdan küçükse deneme döngüsü orada kesilir."""
    problem = _problem()
    init = dict(solve_classical_heuristic(problem).assignment)
    tasks = list(problem.tasks)[:8]  # 8 görevin hepsi çapa havuzunda: C(8, 4) = 70 farklı komşuluk
    pool = _select_high_cost_anchored_random(problem, init, tasks, budget=1_000_000, seed=42, neighborhood_size=4,
                                             top_k=12)
    assert len(pool) == len(set(pool)) == 70


@pytest.mark.parametrize("pool_refresh", [False, True])
def test_anchored_random_with_huge_step_budget_respects_short_time_limit(pool_refresh):
    """PR #339 REWORK: budget=1 000 000 ve kısa time_limit ile arama adım değerlendirir ve süre bütçesinde durur.

    Önceki sürümde havuz üretimi budget*20 denemeye kadar dönüyor, ilk adımdan önce süre bütçesini tüketiyordu.
    """
    adapter = AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_MATCHED_SOLVER_ID)
    md = adapter.solve(
        _problem(),
        config={"budget": 1_000_000, "time_limit": 2.0, "mode": "adaptive_k4_k6",
                "policy": "high_cost_anchored_random", "seed": 42, "pool_refresh": pool_refresh},
    ).metadata
    assert md["steps_evaluated"] >= 1
    assert md["stop_reason"] != ADAPTIVE_LNS_STOP_STEP_BUDGET
    assert md["step_budget_exhausted"] is False
    # Cömert sınır: zamanlama ölçümü değil, havuz üretiminin süre bütçesini aşmadığının kaba kontrolü.
    assert md["total_wall_clock_seconds"] < 2.0 + 8.0


# --- 4. Adapter / API --------------------------------------------------------------------------


def test_adapter_reports_pool_refresh_and_stays_feasible():
    adapter = AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_MATCHED_SOLVER_ID)
    problem = _problem()
    cfg = {"budget": 20, "time_limit": 30.0, "mode": "adaptive_k4_k6", "policy": "high_cost_anchored_random",
           "seed": 42}
    off = adapter.solve(problem, config=dict(cfg))
    on = adapter.solve(problem, config={**cfg, "pool_refresh": True})
    assert off.metadata["pool_refresh"] is False
    assert off.metadata["pool_refreshes"] == 0
    assert on.metadata["pool_refresh"] is True
    # Her kabul bir yenileme doğurur; tükenme yenilemeleri bunun üstüne eklenir.
    assert on.metadata["pool_refreshes"] >= on.metadata["moves_accepted"]
    assert on.solver_status == off.solver_status == "FEASIBLE"


def test_adapter_rejects_non_boolean_pool_refresh():
    adapter = AdaptiveLNSAdapter(solver_id=ADAPTIVE_LNS_MATCHED_SOLVER_ID)
    with pytest.raises(ValueError, match="pool_refresh"):
        adapter.solve(_problem(), config={"budget": 3, "pool_refresh": "yes"})


@pytest.mark.parametrize("bad", [1, 0, "true", None, [True]])
def test_api_rejects_non_boolean_pool_refresh(bad):
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    payload = {
        "problem": make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101),
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "adaptive_lns": {"budget": 3, "pool_refresh": bad},
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 400, resp.text
    body = resp.json()
    assert body["error"]["code"] == "INVALID_REQUEST"
    assert "adaptive_lns.pool_refresh" in body["error"]["message"]


def test_api_accepts_pool_refresh_with_anchored_policy_without_elevation():
    client = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    payload = {
        "problem": make_cra_two_axis_problem(num_tasks=20, profile="tight_constrained", instance_seed=101),
        "solver": ADAPTIVE_LNS_MATCHED_SOLVER_ID,
        "include_evidence": True,
        "adaptive_lns": {"budget": 20, "time_limit": 30.0, "policy": "high_cost_anchored_random", "seed": 42,
                         "pool_refresh": True},
    }
    resp = client.post("/v1/solve", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["validation_status"] == "VALID"
    assert body["solver_status"] == "FEASIBLE"
    assert body["evidence"]["proof_status"] != PROVEN_OPTIMAL
