"""#430: scheduling CP-SAT defaults to 2 workers (calendar models stay at 1) and fits the RLIMIT_AS cap.

On large sequence-dependent setup instances one worker cannot leave the dispatching plan within the
time limit; 2 workers do. 4 and 8 workers abort under the 512 MiB address-space cap, so 2 is the
ceiling that is proven to fit. An explicit ``num_workers`` always wins.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from qit_solver import _cp_sat_lite as lite
from qit_solver.constants import DEFAULT_CP_SAT_WORKERS, DEFAULT_SCHEDULING_CP_SAT_WORKERS
from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat

pytestmark = pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")

ROOT = Path(__file__).resolve().parent.parent


def _recorded_workers(monkeypatch, problem, config):
    seen = []

    class Recorder(lite.CpSolver):
        def Solve(self, model, *args, **kwargs):
            seen.append(self.parameters.num_workers)
            return super().Solve(model, *args, **kwargs)

    monkeypatch.setattr(lite, "CpSolver", Recorder)
    solve_scheduling_cp_sat(parse_scheduling_dict(problem), config)
    return seen


def _simple(calendar: bool):
    data = {
        "problem_id": "workers",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2"],
        "machines": ["M1"],
        "processing_times": {"J1": {"M1": 5}, "J2": {"M1": 5}},
    }
    if calendar:
        data["machine_calendars"] = {"M1": {"available": [[0, 100]]}}
        data["horizon"] = 100
        data["time_unit"] = "minute"
    return data


def test_constants_pin_the_documented_defaults():
    assert DEFAULT_SCHEDULING_CP_SAT_WORKERS == 2
    assert DEFAULT_CP_SAT_WORKERS == 1


def test_default_is_two_workers_without_calendars_and_one_with_calendars(monkeypatch):
    assert _recorded_workers(monkeypatch, _simple(False), {"time_limit": 2.0}) == [2]
    assert _recorded_workers(monkeypatch, _simple(True), {"time_limit": 2.0}) == [1]


def test_explicit_num_workers_wins(monkeypatch):
    assert _recorded_workers(monkeypatch, _simple(False), {"time_limit": 2.0, "num_workers": 1}) == [1]


_CHILD = r"""
import json, resource, sys
limit = int(sys.argv[2]) * 1024 * 1024
resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
sys.path.insert(0, sys.argv[1])
from qit_solver.scheduling import parse_scheduling_dict, solve_scheduling_cp_sat, validate_scheduling_candidate
p = parse_scheduling_dict(json.loads(sys.stdin.read()))
c = solve_scheduling_cp_sat(p, {"objective": "min_tardy_jobs", "time_limit": 4.0})
r = validate_scheduling_candidate(p, c, "min_tardy_jobs")
print(json.dumps({"valid": r.validation_status, "status": c.metadata["solver_status"],
                  "source": c.metadata["solution_source"]}))
"""


@pytest.mark.parametrize("limit_mib,source", [(1024, "CP_SAT_SEARCH"), (512, "WARM_START_PLAN")])
def test_default_workers_solve_a_large_setup_instance_under_the_address_space_cap(limit_mib, source):
    # 1 GiB is the production cap since #451: CP-SAT searches. Under 512 MiB the #430 model size
    # guard returns the warm-start plan instead of risking an uncatchable abort (#448).
    sys.path.insert(0, str(ROOT / "tests"))
    from test_430_cp_sat_dispatching_warm_start import _setup_instance

    problem = _setup_instance(n=100, m=6, seed=430)
    done = subprocess.run(
        [sys.executable, "-E", "-B", "-c", _CHILD, str(ROOT), str(limit_mib)],
        input=json.dumps(problem), capture_output=True, text=True, timeout=120,
    )
    assert done.returncode == 0, done.stderr[-400:]
    out = json.loads(done.stdout.strip().splitlines()[-1])
    assert out["valid"] == "VALID" and out["status"] in ("OPTIMAL", "FEASIBLE")
    assert out["source"] == source
