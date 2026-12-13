"""#448 ölçüm betiği: ızgara boyutu ve kayıt alanları (çözücü koşturmaz)."""
import json

from scripts import measure_448_bad_alloc as m


def test_default_grid_is_480_cases():
    specs = m.build_specs([0, 512, 768, 1024], [1, 2], [True, False], list(m.SEEDS))
    assert len(specs) == 3 * 10 * 4 * 2 * 2 == 480
    assert {s["tf"] for s in specs} == set(m.TARDINESS_FACTORS)


def test_sweep_record_has_expected_fields():
    path = m.REPO_ROOT / "reports" / "448_bad_alloc" / "sweep.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 480
    for key in ("tf", "seed", "limit_mib", "workers", "warm", "returncode", "crashed", "timed_out"):
        assert all(key in r for r in rows)
    # Sınırsız koşular çökmez ve VmPeak kaydeder.
    unlimited = [r for r in rows if r["limit_mib"] == 0]
    assert unlimited and all(not r["crashed"] and r.get("vm_peak_kb") for r in unlimited)


def test_http_solver_default_rlimit_is_1_gib(monkeypatch):
    """#448: 2 iş parçacıklı CP-SAT ~605 MiB sanal adres ister; 512 MiB'de çöker. Varsayılan 1 GiB."""
    from qit_solver.http_execution import ExecutionConfig

    monkeypatch.delenv("QIT_HTTP_SOLVER_MEMORY_MB", raising=False)
    assert ExecutionConfig.from_environment().memory_mb == 1024


import pytest  # noqa: E402


@pytest.mark.wallclock
def test_known_crashing_instance_survives_under_1_gib():
    """#448 yeniden üretimi: tohum 22, tf 0,2, soğuk, 2 iş parçacığı 512 MiB'de bad_alloc veriyordu (sweep.jsonl)."""
    spec = {"tf": 0.2, "seed": 22, "limit_mib": 1024, "workers": 2, "warm": False, "time_limit": 10.0}
    record = m.run_case(spec)
    assert not record["crashed"], record
    assert record["vm_peak_kb"] < 1024 * 1024
