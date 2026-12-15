"""#460: eski ve küçültülmüş rota + hazırlık modellerinin aynı optimumu verdiğini denetler.

Eski model, verilen `scheduling.py` dosyasından (ör. ``git show <taban>:qit_solver/scheduling.py``)
ayrı bir modül olarak yüklenir; yeni model depodaki koddur. Her örnek iki modelle 1 iş parçacığı ve
30 s ile çözülür; ikisi de optimum kanıtlarsa amaç değerleri karşılaştırılır. Örnekler testlerdeki
küçük rastgele üreticilerden gelir (yalnız sentetik). Bu betik bir iyileşme iddiasını desteklemez.

Kullanım:
    git show origin/main:qit_solver/scheduling.py > /abs/tmp/scheduling_old.py
    /usr/bin/python3 -E -B /abs/scripts/check_460_model_equivalence.py /abs/tmp/scheduling_old.py
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (REPO_ROOT, REPO_ROOT / "tests"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from qit_solver import scheduling as new  # noqa: E402
from test_430_calendar_multi_operation_warm_start import _calendar_route_instance  # noqa: E402
from test_460_route_setup_model_shrink import _instance  # noqa: E402


def _load_old(path: Path) -> Any:
    spec = importlib.util.spec_from_file_location("qit_solver.scheduling_old", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["qit_solver.scheduling_old"] = module
    spec.loader.exec_module(module)
    return module


def _cases() -> List[Tuple[str, dict, str]]:
    cases = []
    for seed in range(100, 130):
        for calendar in (False, True):
            for machine_dependent in (False, True):
                objective = "makespan" if seed % 2 else "min_total_tardiness"
                cases.append(("n5_m3", _instance(seed, calendar, machine_dependent, n=5, m=3), objective))
    for seed in range(200, 210):
        data = _calendar_route_instance(seed, n=6, m=3, setups=True)
        cases.append(("cal_route_n6_m3", data, "min_total_tardiness"))
        plain = {k: v for k, v in data.items() if k not in ("machine_calendars", "horizon", "time_unit")}
        cases.append(("route_n6_m3", plain, "min_total_tardiness"))
    return cases


def main(argv: List[str]) -> int:
    old = _load_old(Path(argv[1]))
    cases = _cases()
    both = mismatch = 0
    for name, data, objective in cases:
        results = []
        for module in (old, new):
            p = module.parse_scheduling_dict(data)
            candidate = module.solve_scheduling_cp_sat(p, {"objective": objective, "time_limit": 30.0, "num_workers": 1})
            assert module.validate_scheduling_candidate(p, candidate, objective).validation_status == "VALID"
            results.append((candidate.metadata["is_optimal"], candidate.reported_objective))
        if results[0][0] and results[1][0]:
            both += 1
            if abs(results[0][1] - results[1][1]) > 1e-9:
                mismatch += 1
                print("UYUŞMAZLIK", name, data["problem_id"], objective, results)
        else:
            print("İKİSİ DE OPTİMUM DEĞİL", name, data["problem_id"], results)
    print(json.dumps({"cases": len(cases), "both_optimal": both, "mismatch": mismatch}))
    return 1 if mismatch else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
