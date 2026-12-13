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
