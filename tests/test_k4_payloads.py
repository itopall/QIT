"""#372 (K4) temsilî yük üreteci testleri (scripts/gen_k4_payloads.py).

Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md §0 D3, §10 (DRAFT — NOT SEALED).
Ağ ve sunucu yok; çözücü yalnız yerel duman testinde, varsayılan `auto` ile çağrılır.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import scripts.gen_k4_payloads as gen
from qit_solver.business.import_files import MAX_ROWS
from qit_solver.model import parse_problem_dict
from qit_solver.validator import validate_candidate_solution

REPO = Path(__file__).resolve().parents[1]
PAYLOAD_DIR = REPO / "fixtures" / "k4" / "payloads"
REQUEST_BODY_LIMIT = 2 * 1024 * 1024  # qit_solver/api.py: "JSON body exceeds the 2 MiB limit"


def test_preregistered_seeds_and_sizes() -> None:
    assert gen.GENERATOR_VERSION == "qit-k4-payload-v1"
    assert gen.SEEDS == (1, 2, 3, 4, 5)
    assert (gen.SCHED_JOBS, gen.SCHED_MACHINES) == (50, 5)
    assert (gen.ALLOC_TASKS, gen.ALLOC_RESOURCES) == (50, 10)
    names = list(gen.build_all())
    assert names == [f"K4_SCHED_50x5_SEED_{s}.json" for s in gen.SEEDS] + \
        [f"K4_ALLOC_50x10_SEED_{s}.json" for s in gen.SEEDS]


def test_same_seed_same_bytes() -> None:
    assert gen.build_all() == gen.build_all()
    for s in gen.SEEDS:
        assert gen.serialize(gen.generate_scheduling(s)) == gen.serialize(gen.generate_scheduling(s))
        assert gen.generate_allocation(s) == gen.generate_allocation(s)


def test_different_seeds_differ() -> None:
    bodies = list(gen.build_all().values())
    assert len(set(bodies)) == len(bodies)


def test_committed_fixtures_match_generator(capsys: pytest.CaptureFixture[str]) -> None:
    assert gen.main(["--check", str(PAYLOAD_DIR)]) == 0
    assert len(capsys.readouterr().out.strip().splitlines()) == 2 * len(gen.SEEDS)


def test_check_detects_tampering(tmp_path: Path) -> None:
    assert gen.main(["--out", str(tmp_path)]) == 0
    victim = tmp_path / "K4_ALLOC_50x10_SEED_3.json"
    victim.write_bytes(victim.read_bytes().replace(b"500.0", b"501.0", 1))
    assert gen.main(["--check", str(tmp_path)]) == 1
    victim.unlink()
    assert gen.main(["--check", str(tmp_path)]) == 1
    gen.main(["--out", str(tmp_path)])
    (tmp_path / "K4_EXTRA.json").write_text("{}")
    assert gen.main(["--check", str(tmp_path)]) == 1


@pytest.mark.parametrize("seed", gen.SEEDS)
def test_scheduling_schema_and_size(seed: int) -> None:
    raw = gen.serialize(gen.generate_scheduling(seed))
    data = json.loads(raw)
    problem = parse_problem_dict(data)
    assert problem.problem_type == "parallel_machine_scheduling"
    assert len(problem.jobs) == 50 and len(problem.machines) == 5
    assert len(problem.jobs) <= MAX_ROWS and len(problem.machines) <= MAX_ROWS
    assert len(raw) < REQUEST_BODY_LIMIT
    assert data["metadata"]["synthetic"] is True


@pytest.mark.parametrize("seed", gen.SEEDS)
def test_allocation_schema_size_and_witness(seed: int) -> None:
    data, witness = gen.generate_allocation(seed)
    raw = gen.serialize(data)
    problem = parse_problem_dict(json.loads(raw))
    assert problem.problem_type == "constrained_resource_allocation"
    assert len(problem.tasks) == 50 and len(problem.resources) == 10
    assert len(problem.tasks) <= MAX_ROWS and len(problem.resources) <= MAX_ROWS
    assert len(raw) < REQUEST_BODY_LIMIT
    report = validate_candidate_solution(problem, witness)
    assert report.is_feasible and report.validation_status == "VALID"


def test_local_solve_smoke_valid() -> None:
    from qit_solver.scheduling_service import solve_scheduling
    from qit_solver.service import solve

    sched = parse_problem_dict(json.loads((PAYLOAD_DIR / "K4_SCHED_50x5_SEED_1.json").read_bytes()))
    alloc = parse_problem_dict(json.loads((PAYLOAD_DIR / "K4_ALLOC_50x10_SEED_1.json").read_bytes()))
    assert solve_scheduling(sched, "auto").validation_status == "VALID"
    assert solve(alloc).validation_status == "VALID"
