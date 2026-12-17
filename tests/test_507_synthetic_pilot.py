"""#507 realistic synthetic pilot (SP): generator, simulator, runner and analysis.

Protocol: docs/reports/507_REALISTIC_SYNTHETIC_PILOT_PROTOCOL.md (§9.1). Only the smoke seeds 9201..9203
are generated here; no calibration (5001..5012) or evaluation (5101..5148) history is generated or
solved. The campaign runner is exercised with an injected executor.
"""

from __future__ import annotations

import hashlib
import json
import os
import time

import pytest

import scripts.analyze_507_synthetic_pilot as an
import scripts.gen_507_synthetic_pilot as gen
import scripts.run_507_synthetic_pilot as run
import scripts.sim_507_rolling_horizon as sim
from qit_solver.cp_sat import is_ortools_available
from qit_solver.scheduling import ScheduledJob, SchedulingCandidate, parse_scheduling_dict

SETUP = {"F1": {"F1": 0, "F2": 10}, "F2": {"F1": 20, "F2": 0}}


def _job(jid, arrival, family, times, due, rush=False):
    return gen.Job(jid, arrival, family, dict(times), due, rush, sum(times.values()) / len(times))


def _stream(jobs, breakdowns=(), periods=1):
    return gen.ExogenousStream(
        version=gen.GENERATOR_VERSION, history_id="507|test", seed=9201, rng_seed=0,
        cell=gen.make_cell(0.80, "loose"), horizon=periods * gen.PERIOD_MINUTES, machines=("M1", "M2"),
        families=("F1", "F2"), setup=SETUP, speed={"M1": 1.0, "M2": 1.0}, arrival_rate=1.0,
        jobs=tuple(jobs), breakdowns=tuple(breakdowns))


# --- Generator (§3.3, §3.4) -----------------------------------------------------------------------


def test_seed_sets_are_disjoint_and_free_of_forbidden_seeds():
    sets = gen.SEED_SETS
    assert sets["smoke"] == (9201, 9202, 9203)
    assert sets["calibration"] == tuple(range(5001, 5013))
    assert sets["evaluation"] == tuple(range(5101, 5149))
    all_seeds = [s for seeds in sets.values() for s in seeds]
    assert len(all_seeds) == len(set(all_seeds))
    assert not set(all_seeds) & gen.FORBIDDEN_SEEDS


@pytest.mark.parametrize("seed", [1, 45, 90, 101, 106, 9001, 9003, 9101, 9103])
def test_generator_refuses_forbidden_seeds(seed):
    with pytest.raises(gen.ForbiddenSeedError):
        gen.generate_history(gen.CELLS[0], seed)


def test_cells_and_seed_to_cell_mapping():
    assert [(c.rho, c.tightness, c.c) for c in gen.CELLS] == [
        (0.80, "loose", 6.0), (0.80, "tight", 3.0), (0.90, "loose", 6.0), (0.90, "tight", 3.0)]
    calibration = [gen.cell_for_seed(s) for s in gen.CALIBRATION_SEEDS]
    evaluation = [gen.cell_for_seed(s) for s in gen.EVALUATION_SEEDS]
    assert all(calibration.count(c) == 3 for c in gen.CELLS)
    assert all(evaluation.count(c) == 12 for c in gen.CELLS)
    # K3 (c1): blocks of 12 in cell order.
    assert gen.cell_for_seed(5112) == gen.CELLS[0] and gen.cell_for_seed(5113) == gen.CELLS[1]
    assert gen.cell_for_seed(5137) == gen.CELLS[3] and gen.cell_for_seed(5148) == gen.CELLS[3]
    with pytest.raises(ValueError):
        gen.cell_for_seed(7)


def test_history_seed_follows_the_protocol_formula_and_ignores_c():
    cell = gen.make_cell(0.90, "tight")
    text = "qit-507-sp-v1|rho=0.90|tightness=tight|seed=9202"
    assert gen.history_rng_seed(cell, 9202) == int(hashlib.sha256(text.encode()).hexdigest()[:16], 16)
    assert gen.history_rng_seed(gen.make_cell(0.90, "tight", 2.5), 9202) == gen.history_rng_seed(cell, 9202)


def test_generator_is_reproducible_and_seed_sensitive():
    a = gen.generate_history(gen.cell_for_seed(9201), 9201)
    b = gen.generate_history(gen.cell_for_seed(9201), 9201)
    c = gen.generate_history(gen.cell_for_seed(9201), 9202)
    assert gen.stream_sha256(a) == gen.stream_sha256(b)
    assert gen.stream_sha256(a) != gen.stream_sha256(c)


def test_calibrating_c_changes_only_due_dates_and_rate_leaves_breakdowns():
    base = gen.generate_history(gen.make_cell(0.80, "loose"), 9201)
    other_c = gen.generate_history(gen.make_cell(0.80, "loose", 4.5), 9201)
    assert base.breakdowns == other_c.breakdowns
    assert [(j.arrival, j.family, j.processing_times, j.rush) for j in base.jobs] == \
        [(j.arrival, j.family, j.processing_times, j.rush) for j in other_c.jobs]
    assert [j.due for j in base.jobs if not j.rush] != [j.due for j in other_c.jobs if not j.rush]
    assert [j.due for j in base.jobs if j.rush] == [j.due for j in other_c.jobs if j.rush]
    faster = gen.generate_history(gen.make_cell(0.80, "loose"), 9201, rate=base.arrival_rate * 1.1)
    assert faster.breakdowns == base.breakdowns and faster.setup == base.setup


def test_stream_is_integer_rounded_once_and_well_formed():
    stream = gen.generate_history(gen.cell_for_seed(9203), 9203)
    assert stream.horizon == 10 * 4800 and stream.machines == ("M1", "M2", "M3", "M4")
    for f in stream.families:
        assert stream.setup[f][f] == 0
        for g in stream.families:
            assert type(stream.setup[f][g]) is int and (f == g or 12 <= stream.setup[f][g] <= 60)
    for j in stream.jobs:
        assert type(j.arrival) is int and type(j.due) is int and 0 <= j.arrival < stream.horizon
        assert j.processing_times and set(j.processing_times) <= set(stream.machines)
        assert all(type(p) is int and p >= 1 for p in j.processing_times.values())
        allowance = gen.RUSH_ALLOWANCE if j.rush else stream.cell.c
        assert abs(j.due - (j.arrival + allowance * j.mean_processing)) <= 1.0
    for m in stream.machines:
        downs = [b for b in stream.breakdowns if b.machine == m]
        assert all(type(b.start) is int and type(b.duration) is int and 1 <= b.duration <= 960 for b in downs)
        assert all(x.end < y.start for x, y in zip(downs, downs[1:]))
    rush = sum(j.rush for j in stream.jobs) / len(stream.jobs)
    assert 0.04 < rush < 0.18
    expected_jobs = stream.arrival_rate * stream.horizon
    assert 0.8 * expected_jobs < len(stream.jobs) < 1.2 * expected_jobs


# --- Simulator (§3.3 P11-P16, §4) -----------------------------------------------------------------


def _preempt_stream():
    jobs = [_job("J1", 0, "F1", {"M1": 100}, 1000), _job("J2", 0, "F2", {"M1": 50}, 1000)]
    return _stream(jobs, [gen.Breakdown("M1", 60, 30)])


def test_breakdown_interrupts_running_job_which_resumes_with_remaining_time():
    stream = _preempt_stream()
    hist = sim.simulate(stream, sim.edd_policy, periods=1, warmup=0, arm="EDD")
    j1, j2 = hist.realized["J1"], hist.realized["J2"]
    assert j1.pieces == [(0, 60), (90, 130)] and j1.completion == 130
    # Replan at the breakdown: M1 is blocked until J1 completes, then F1 -> F2 setup (10 min).
    assert (j2.setup, j2.start, j2.completion) == (10, 140, 190)
    triggers = [(r["t0"], r["trigger"]) for r in hist.replans[:3]]
    assert triggers == [(0, "SHIFT"), (60, "BREAKDOWN"), (480, "SHIFT")]
    assert hist.period_records[0]["on_time_rate"] == 1.0


def test_consecutive_breakdowns_leave_at_least_one_minute_after_the_repair():
    for seed in gen.SMOKE_SEEDS:
        stream = gen.generate_history(gen.cell_for_seed(seed), seed)
        for m in stream.machines:
            downs = [b for b in stream.breakdowns if b.machine == m]
            assert downs[0].start >= 1
            assert all(y.start > x.end for x, y in zip(downs, downs[1:]))


def test_simulator_refuses_a_breakdown_at_the_resume_instant():
    jobs = [_job("J1", 0, "F1", {"M1": 100}, 1000)]
    # Hand-made stream breaking the generator's gap: the second failure starts when the first repair ends,
    # exactly when J1 resumes.
    stream = _stream(jobs, [gen.Breakdown("M1", 60, 30), gen.Breakdown("M1", 90, 10)])
    with pytest.raises(sim.AuditError, match="breakdown at 90 hits the piece starting at 90"):
        sim.simulate(stream, sim.edd_policy, periods=1, warmup=0, arm="EDD")


def test_build_problem_shifts_clock_blocks_machine_and_sets_initial_family():
    stream = _preempt_stream()
    data = sim.build_problem(stream, ["J2"], 60, {"M1": 130, "M2": 60}, {"M1": "F1", "M2": None})
    assert data["machine_calendars"]["M1"]["maintenance"] == [[0, 70]]
    assert "maintenance" not in data["machine_calendars"]["M2"]
    assert data["initial_setup_times"] == {"M1": {"F1": 0, "F2": 10}}
    assert data["due_dates"] == {"J2": 940}
    late = sim.build_problem(stream, ["J2"], 2000, {"M1": 2000, "M2": 2000}, {"M1": None, "M2": None})
    assert late["due_dates"] == {"J2": 0} and "initial_setup_times" not in late
    problem = parse_scheduling_dict(data)
    assert problem.machine_calendars is not None and problem.is_machine_dependent_initial_setup()


def test_machine_block_end_uses_running_job_and_known_repair():
    stream = _preempt_stream()
    assert sim.machine_block_end(stream, "M1", 60, 130) == 130
    assert sim.machine_block_end(stream, "M1", 70, None) == 90
    assert sim.machine_block_end(stream, "M1", 95, None) == 95
    assert sim.machine_block_end(stream, "M2", 60, None) == 60


def _realized(jid, m, setup, pieces, family):
    return sim.Realized(jid, m, setup, pieces[0][0], list(pieces), family)


@pytest.mark.parametrize("case, message", [
    ("overlap", "before J1 ends"),
    ("in_repair", "inside repair"),
    ("wrong_setup", "setup"),
    ("short", "processed"),
    ("bad_resume", "resumes"),
    ("ineligible", "ineligible"),
])
def test_audit_rejects_broken_realized_schedules(case, message):
    stream = _preempt_stream()
    good = {"J1": _realized("J1", "M1", 0, [(0, 60), (90, 130)], "F1"),
            "J2": _realized("J2", "M1", 10, [(140, 190)], "F2")}
    sim.audit_realized(stream, good, 4800)
    bad = dict(good)
    if case == "overlap":
        bad["J2"] = _realized("J2", "M1", 10, [(125, 175)], "F2")
    elif case == "in_repair":
        bad["J1"] = _realized("J1", "M1", 0, [(0, 100)], "F1")
        bad["J2"] = _realized("J2", "M1", 10, [(110, 160)], "F2")
    elif case == "wrong_setup":
        bad["J2"] = _realized("J2", "M1", 0, [(140, 190)], "F2")
    elif case == "short":
        bad["J2"] = _realized("J2", "M1", 10, [(140, 180)], "F2")
    elif case == "bad_resume":
        bad["J1"] = _realized("J1", "M1", 0, [(0, 60), (95, 135)], "F1")
    elif case == "ineligible":
        bad["J2"] = _realized("J2", "M2", 0, [(140, 190)], "F2")
    with pytest.raises(sim.AuditError, match=message):
        sim.audit_realized(stream, bad, 4800)


def test_period_cutting_and_primary_metric_by_hand():
    jobs = [
        _job("A", 0, "F1", {"M1": 100}, 5000),  # completes exactly at its due date: on time
        _job("B", 0, "F1", {"M2": 100}, 6000, rush=True),  # one minute late
        _job("C", 0, "F2", {"M1": 100}, 7000),  # never started: tardy, censored at the horizon
        _job("D", 0, "F2", {"M2": 100}, 100),  # due in the warm-up week: not counted
    ]
    stream = _stream(jobs, periods=2)
    realized = {"A": _realized("A", "M1", 0, [(4900, 5000)], "F1"),
                "B": _realized("B", "M2", 0, [(5901, 6001)], "F1"),
                "D": _realized("D", "M2", 20, [(6100, 6200)], "F2")}
    hist = sim.HistoryRecord("507|test", "EDD", 9600, 2, 1, realized, [], [])
    (rec,) = sim.period_metrics(stream, hist)
    assert rec["period_index"] == 1 and rec["due_in_period"] == 3 and rec["on_time"] == 1
    assert rec["on_time_rate"] == pytest.approx(1 / 3)
    assert rec["total_tardiness"] == 1 + 2600 and rec["max_tardiness"] == 2600 and rec["censored_tardy"] == 1
    assert (rec["rush_due"], rec["rush_on_time"]) == (1, 0)
    assert rec["wip_end"] == 1  # C is still open at 9600
    assert rec["setup_time_total"] == 20
    assert rec["utilization"] == pytest.approx(300 / (2 * 4800))
    assert rec["mean_flow_time"] == pytest.approx((5000 + 6001 + 6200) / 3)


def test_nervousness_counts_machine_or_rank_changes_of_open_jobs():
    previous = {"M1": ["A", "B", "C"], "M2": ["D"]}
    current = {"M1": ["B", "A", "E"], "M2": ["D", "C"]}
    # Common open jobs: A, B, C, D. A and B swap rank, C moves machine, D unchanged.
    assert sim.nervousness(previous, current, ["A", "B", "C", "D", "E"]) == (3, 4)
    assert sim.nervousness(None, current, ["A"]) == (0, 0)


def test_full_smoke_history_rule_arms_share_the_stream_and_pass_the_audit():
    stream = gen.generate_history(gen.cell_for_seed(9201), 9201)
    records = {}
    for arm, policy in (("EDD", sim.edd_policy), ("SPT", sim.spt_policy), ("BEST_RULE", sim.best_rule_policy)):
        hist = sim.simulate(stream, policy, arm=arm)  # audit_realized runs inside
        assert [r["period_index"] for r in hist.period_records] == list(range(2, 10))
        assert hist.counts["qit_solve_failures"] == 0
        records[arm] = hist.period_records
    due = [[r["due_in_period"] for r in recs] for recs in records.values()]
    assert due[0] == due[1] == due[2] and all(d > 0 for d in due[0])


def test_best_rule_takes_fewer_tardy_jobs_then_edd_on_ties():
    stream = _preempt_stream()
    data = sim.build_problem(stream, ["J1", "J2"], 0, {"M1": 0, "M2": 0}, {"M1": None, "M2": None})
    _, info = sim.best_rule_policy(parse_scheduling_dict(data))
    assert info == {"rule": "EDD", "solution_source": "BEST_RULE:EDD"}


def test_failed_qit_plan_falls_back_to_edd_and_baseline_failure_ends_the_arm():
    stream = _preempt_stream()

    def broken(problem):
        raise sim.PolicyFailure("SUBPROCESS_TIMEOUT")

    def invalid(problem):
        return SchedulingCandidate([ScheduledJob("J1", "M2", 0, 1)], "x", objective_name="min_tardy_jobs"), {}

    for policy in (broken, invalid):
        hist = sim.simulate(stream, policy, periods=1, warmup=0, arm="QIT", fallback=sim.edd_policy)
        failed = [r for r in hist.replans if r["status"] == sim.STATUS_QIT_SOLVE_FAILURE]
        assert failed and hist.counts["qit_solve_failures"] == len(failed)
        assert all(r["fallback"] == "EDD" for r in failed)
        assert hist.realized["J1"].pieces == [(0, 60), (90, 130)]
    with pytest.raises(sim.ArmFailure):
        sim.simulate(stream, broken, periods=1, warmup=0, arm="EDD")


@pytest.mark.skipif(not is_ortools_available(), reason="OR-Tools not installed")
def test_qit_solves_the_calendar_model_with_warm_start_on_a_smoke_state():
    stream = gen.generate_history(gen.cell_for_seed(9202), 9202, periods=2)
    hist = sim.simulate(stream, sim.make_qit_policy(time_limit=2.0), periods=1, warmup=0, arm="QIT",
                        fallback=sim.edd_policy)
    solved = [r for r in hist.replans if r["status"] != sim.STATUS_EMPTY]
    assert solved and hist.counts["qit_solve_failures"] == 0
    assert {r["warm_start_status"] for r in solved} == {"APPLIED"}
    assert {r["solution_source"] for r in solved} <= {"CP_SAT_SEARCH", "WARM_START_PLAN"}


# --- Runner (§4, §6, §8) --------------------------------------------------------------------------

SHA = {"qit_solver/scheduling.py": "a" * 64, "qit_solver/dispatching.py": "b" * 64}
SEALED = "- **Durum:** `SEALED` (mühür).\n" + "\n".join(SHA.values())
CLEAN = {"head": "abc", "dirty": False}
K7_LINK = "https://github.com/itopall/QIT/pull/1#issuecomment-1"  # valid form, fake; never with the real protocol


def test_runner_constants_match_the_protocol():
    assert run.ARMS == ("EDD", "SPT", "BEST_RULE", "QIT")
    assert run.CP_SAT_TIME_LIMIT == 10.0 and run.CP_SAT_WORKERS == 1
    assert run.RLIMIT_AS_BYTES == 512 * 1024 * 1024
    assert str(run.LOCK_PATH) == "/home/vest/.cache/qit-bench.lock"
    assert [(c[0], c[1], c[2]) for c in an.COMPARISONS] == [
        ("C1", "QIT", "EDD"), ("C2", "QIT", "SPT"), ("C3", "QIT", "BEST_RULE")]


def _unsealed(text):
    """The real protocol with its status line turned back to NOT_SEALED."""
    lines = text.splitlines()
    i = next(n for n, line in enumerate(lines) if line.startswith("- **Durum:**"))
    lines[i] = "- **Durum:** `DRAFT / NOT_SEALED`."
    return "\n".join(lines)


def test_real_protocol_is_sealed_with_the_current_solver_and_sp_hashes():
    # §8.2 adım 5: the runner recognises the merged protocol as sealed. Reads the real document; solves nothing.
    text = run.PROTOCOL_PATH.read_text(encoding="utf-8")
    status = next(line for line in text.splitlines() if line.startswith("- **Durum:**"))
    assert "SEALED" in status and "NOT_SEALED" not in status
    assert run.protocol_seal_status(text, run.file_hashes(run.SOLVER_FILES)) == (True, "SEALED")
    # The seal record also fixes the SP code; a later change to these files is a deviation (§6).
    for name, digest in run.file_hashes(run.SP_FILES).items():
        assert digest in text, f"SHA-256 of {name} not in the seal record"
    sealed, why = run.protocol_seal_status(_unsealed(text), run.file_hashes(run.SOLVER_FILES))
    assert not sealed and "not sealed" in why
    other_solver = dict(run.file_hashes(run.SOLVER_FILES), **{"qit_solver/scheduling.py": "f" * 64})
    assert run.protocol_seal_status(text, other_solver)[0] is False


def test_sealed_real_protocol_still_needs_k7_and_a_clean_tree():
    # The seal alone never opens the evaluation seeds: no K7 link or a dirty tree still refuses them.
    seeds = list(gen.EVALUATION_SEEDS)
    text = run.PROTOCOL_PATH.read_text(encoding="utf-8")
    sha = run.file_hashes(run.SOLVER_FILES)
    with pytest.raises(run.StartCheckError, match="K7"):
        run.start_check("evaluation", seeds, protocol_text=text, k7_approval=None, git=CLEAN, solver_sha=sha)
    with pytest.raises(run.StartCheckError, match="K7"):
        run.start_check("evaluation", seeds, protocol_text=text, k7_approval="", git=CLEAN, solver_sha=sha)
    with pytest.raises(run.StartCheckError, match="K7"):
        run.start_check("evaluation", seeds, protocol_text=text, k7_approval="x", git=CLEAN, solver_sha=sha)
    with pytest.raises(run.StartCheckError, match="clean"):
        run.start_check("evaluation", seeds, protocol_text=text, k7_approval=None,
                        git={"head": "abc", "dirty": True}, solver_sha=sha)
    with pytest.raises(run.StartCheckError, match="before the seal"):
        run.start_check("evaluation", seeds, protocol_text=_unsealed(text), k7_approval=K7_LINK, git=CLEAN,
                        solver_sha=sha)


def test_start_check_refuses_evaluation_seeds_before_the_seal():
    seeds = list(gen.EVALUATION_SEEDS)
    with pytest.raises(run.StartCheckError, match="before the seal"):
        run.start_check("evaluation", seeds, protocol_text=SEALED.replace("a" * 64, ""), k7_approval=K7_LINK,
                        git=CLEAN, solver_sha=SHA)
    with pytest.raises(run.StartCheckError, match="K7"):
        run.start_check("evaluation", seeds, protocol_text=SEALED, k7_approval=None, git=CLEAN, solver_sha=SHA)
    with pytest.raises(run.StartCheckError, match="clean"):
        run.start_check("evaluation", seeds, protocol_text=SEALED, k7_approval=K7_LINK,
                        git={"head": "abc", "dirty": True}, solver_sha=SHA)
    ok = run.start_check("evaluation", seeds, protocol_text=SEALED, k7_approval=K7_LINK, git=CLEAN, solver_sha=SHA)
    assert ok["seal"] == "SEALED" and ok["k7_approval"] == K7_LINK


def test_start_check_accepts_only_a_comment_link_as_k7_approval():
    # Synthetic sealed text only: a valid-form link with the real protocol could start the counted run.
    seeds = list(gen.EVALUATION_SEEDS)
    kw = dict(protocol_text=SEALED, git=CLEAN, solver_sha=SHA)
    bad = ["x", "", " ", "https://github.com/itopall/QIT/pull/510",
           "https://github.com/itopall/QIT/pull/510#issuecomment-",
           "https://github.com/other/QIT/pull/510#issuecomment-7801184347",
           "http://github.com/itopall/QIT/pull/510#issuecomment-7801184347",
           "https://github.com/itopall/QIT/pull/510#issuecomment-7801184347 extra",
           "https://github.com/itopall/QIT/pull/510#issuecomment-7801184347\n"]
    for value in bad:
        with pytest.raises(run.StartCheckError, match="K7"):
            run.start_check("evaluation", seeds, k7_approval=value, **kw)
    for value in (K7_LINK, "https://github.com/itopall/QIT/issues/507#issuecomment-42"):
        assert run.start_check("evaluation", seeds, k7_approval=value, **kw)["k7_approval"] == value


def test_start_check_refuses_forbidden_and_misplaced_seeds():
    kw = dict(protocol_text=None, k7_approval=None, git=CLEAN, solver_sha=SHA)
    with pytest.raises(run.StartCheckError, match="forbidden"):
        run.start_check("smoke", [9201, 9001], **kw)
    with pytest.raises(run.StartCheckError, match="not in the calibration set"):
        run.start_check("calibration", [5001, 5101], **kw)
    assert run.start_check("calibration", list(gen.CALIBRATION_SEEDS), **kw)["seal"] == "NOT_REQUIRED"


def test_main_refuses_evaluation_before_the_seal_and_changed_calibration(tmp_path):
    # Never pass --k7-approval with the real (sealed) protocol here: on a clean tree that would start the counted run.
    unsealed = tmp_path / "unsealed_protocol.md"
    unsealed.write_text(_unsealed(run.PROTOCOL_PATH.read_text(encoding="utf-8")), encoding="utf-8")
    assert run.main(["--seed-set", "evaluation", "--out-dir", str(tmp_path), "--k7-approval", K7_LINK,
                     "--protocol", str(unsealed)]) == 2
    assert run.main(["--seed-set", "evaluation", "--out-dir", str(tmp_path)]) == 2
    assert not (tmp_path / "runs.jsonl").exists() and not (tmp_path / "manifest.jsonl").exists()
    with pytest.raises(SystemExit):
        run.main(["--seed-set", "calibration", "--out-dir", str(tmp_path), "--time-limit", "2"])


def test_run_in_fork_returns_result_and_reports_failures():
    value, rss = run.run_in_fork(lambda: {"x": 42}, timeout=30)
    assert value == {"x": 42} and rss > 0
    with pytest.raises(sim.PolicyFailure, match="ValueError: boom"):
        run.run_in_fork(lambda: (_ for _ in ()).throw(ValueError("boom")), timeout=30)
    with pytest.raises(sim.PolicyFailure, match="SUBPROCESS_EXIT_7"):
        run.run_in_fork(lambda: os._exit(7), timeout=30)
    started = time.monotonic()
    with pytest.raises(sim.PolicyFailure, match="SUBPROCESS_TIMEOUT"):
        run.run_in_fork(lambda: time.sleep(30), timeout=0.5)
    assert time.monotonic() - started < 10


def _fake_executor(fail_arms=()):
    calls = []

    def executor(spec):
        calls.append((spec["history_id"], spec["arm"]))
        if spec["arm"] in fail_arms:
            return {"lines": [{"kind": "period", "x": 1}], "returncode": -9, "timed_out": False, "stderr_tail": "killed"}
        lines = [{"kind": "period", "history_id": spec["history_id"], "arm": spec["arm"], "period_index": 2},
                 {"kind": "replan", "history_id": spec["history_id"], "arm": spec["arm"], "t0": 0},
                 {"kind": "summary", "status": "OK", "stream_sha256": "s", "counts": {"replans": 1}}]
        return {"lines": lines, "returncode": 0, "timed_out": False, "stderr_tail": ""}

    return executor, calls


def test_campaign_appends_resumes_and_never_reruns_failures(tmp_path):
    specs = run.iter_specs([9201, 9202], ["EDD", "QIT"], 10.0)
    executor, calls = _fake_executor(fail_arms=("QIT",))
    counts = run.run_campaign(specs[:3], tmp_path, executor=executor, log=lambda _: None)
    assert counts == {"skipped_already_done": 0, "run": 3}
    counts = run.run_campaign(specs, tmp_path, executor=executor, log=lambda _: None)
    assert counts == {"skipped_already_done": 3, "run": 1} and len(calls) == 4
    runs = [json.loads(x) for x in (tmp_path / "runs.jsonl").read_text().splitlines()]
    assert [r["status"] for r in runs] == ["OK", "CHILD_EXIT_-9", "OK", "CHILD_EXIT_-9"]
    periods = [json.loads(x) for x in (tmp_path / "periods.jsonl").read_text().splitlines()]
    ok_uids = {r["run_uid"] for r in runs if r["status"] == "OK"}
    assert len(periods) == 2 and {p["run_uid"] for p in periods} == ok_uids
    assert len((tmp_path / "replans.jsonl").read_text().splitlines()) == 2


# --- Analysis (§5, §6) ----------------------------------------------------------------------------


def test_quantile_holm_and_p_value_by_hand():
    assert an.quantile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert an.quantile([1.0, 2.0, 3.0, 4.0], 0.0) == 1.0 and an.quantile([1.0, 2.0, 3.0, 4.0], 1.0) == 4.0
    # Holm: 0.01 <= 0.05/3, 0.02 <= 0.05/2, 0.06 > 0.05.
    assert an.holm({"C1": 0.02, "C2": 0.01, "C3": 0.06}) == {"C1": True, "C2": True, "C3": False}
    # Step-down stops at the first non-rejection even if a later p would pass its own level.
    assert an.holm({"C1": 0.02, "C2": 0.03, "C3": 0.04}) == {"C1": False, "C2": False, "C3": False}
    assert an.bootstrap_p_value([-1.0, 1.0, 2.0, 3.0]) == 0.5
    assert an.bootstrap_p_value([1.0, 2.0]) == 0.0


def test_cluster_bootstrap_resamples_whole_histories_within_cells():
    assert an.pooled_mean([[1.0, 3.0], [2.0]]) == 2.0
    strata = {"a": [[10.0, 10.0]], "b": [[0.0]]}  # one history per cell: no variation
    dist = an.cluster_bootstrap(strata, resamples=50, seed=507)
    assert len(dist) == 50 and set(dist) == {20.0 / 3.0}
    two = {"a": [[0.0, 0.0], [6.0]]}
    dist = an.cluster_bootstrap(two, resamples=2000, seed=507)
    assert set(dist) <= {0.0, 6.0, 2.0}
    assert dist == an.cluster_bootstrap(two, resamples=2000, seed=507)
    assert 0.2 < sum(1 for x in dist if x == 2.0) / len(dist) < 0.8


def test_mde_formula():
    z = 2.3939797998185104 + 0.8416212335729143  # z_{1-0.05/6} + z_{0.80}
    assert an.PLANNED_HISTORIES == 48
    assert an.mde(10.0) == pytest.approx(z * 10.0 / 48 ** 0.5)


def _period(h, cell, arm, w, rate, due=10):
    return {"history_id": h, "cell": {"rho": cell.rho, "tightness": cell.tightness, "c": cell.c}, "arm": arm,
            "period_index": w, "due_in_period": due, "on_time": round(rate * due), "on_time_rate": rate,
            "rush_due": 0, "rush_on_time": 0, "run_uid": f"{h}|{arm}"}


def _dataset(qit_gain, histories=4, failures=0, failed_base=()):  # failed_base: (history, arm) pairs
    runs, periods = [], []
    for k in range(histories):
        cell = gen.CELLS[k % 4]
        h = f"h{k}"
        for arm in an.ARMS:
            status = "CHILD_EXIT_1" if (h, arm) in failed_base else "OK"
            counts = {"replans": 100, "qit_solve_failures": failures if arm == "QIT" else 0}
            runs.append({"history_id": h, "arm": arm, "status": status, "run_uid": f"{h}|{arm}", "counts": counts})
            if status != "OK":
                continue
            for w in range(2, 4):
                base = 0.5 + 0.01 * k + 0.02 * w
                periods.append(_period(h, cell, arm, w, base + (qit_gain if arm == "QIT" else 0.0)))
    return {"runs": runs, "periods": periods, "replans": []}


def test_primary_analysis_verdicts_and_inconclusive_rules():
    result = an.primary(_dataset(0.10), resamples=200)
    for name in ("C1", "C2", "C3"):
        c = result["comparisons"][name]
        assert c["mean_pp"] == pytest.approx(10.0) and c["verdict"] == "QIT_HIGHER"
        assert c["magnitude"] == "ABOVE_PRACTICAL_THRESHOLD" and c["periods"] == 8
    assert result["claims"] == {"H1": {"verdict": "SUPPORTED", "comparisons": ["C1", "C2"]},
                                "H2": {"verdict": "SUPPORTED"}}
    assert an.primary(_dataset(-0.10), resamples=200)["comparisons"]["C1"]["verdict"] == "QIT_LOWER"
    assert an.primary(_dataset(-0.10), resamples=200)["claims"]["H1"]["verdict"] == "NOT_SUPPORTED"
    # §6: QIT_SOLVE_FAILURE share above 1% makes C1-C3 inconclusive.
    bad = an.primary(_dataset(0.10, failures=2), resamples=200)
    assert {c["verdict"] for c in bad["comparisons"].values()} == {"INCONCLUSIVE"}
    assert bad["claims"]["H1"]["verdict"] == "INCONCLUSIVE"
    # §6: two failed SPT histories out of 48 planned exceed 2.5% and make C2 inconclusive only.
    two = an.primary(_dataset(0.10, failed_base={("h0", "SPT"), ("h1", "SPT")}), resamples=200)
    assert two["comparisons"]["C2"]["verdict"] == "INCONCLUSIVE"
    assert two["comparisons"]["C1"]["verdict"] == "QIT_HIGHER"
    assert len(two["comparisons"]["C2"]["excluded_histories"]) == 2


def test_failed_qit_histories_above_the_limit_make_all_comparisons_inconclusive():
    one = an.primary(_dataset(0.10, failed_base={("h0", "QIT")}), resamples=200)
    assert one["failed_qit_histories"] == ["h0"]
    assert {c["verdict"] for c in one["comparisons"].values()} == {"QIT_HIGHER"}
    assert all(c["histories"] == 3 for c in one["comparisons"].values())
    two = an.primary(_dataset(0.10, failed_base={("h0", "QIT"), ("h1", "QIT")}), resamples=200)
    assert {c["verdict"] for c in two["comparisons"].values()} == {"INCONCLUSIVE"}
    assert all("QIT histories failed" in c["inconclusive_reasons"][0] for c in two["comparisons"].values())
    assert two["claims"]["H1"]["verdict"] == two["claims"]["H2"]["verdict"] == "INCONCLUSIVE"


def test_empty_periods_are_excluded_and_counted():
    data = _dataset(0.10)
    for p in data["periods"]:
        if p["history_id"] == "h0" and p["period_index"] == 2:
            p["due_in_period"], p["on_time_rate"] = 0, None
    c1 = an.primary(data, resamples=50)["comparisons"]["C1"]
    assert c1["empty_periods_excluded"] == 1 and c1["periods"] == 7


def test_analysis_reads_only_lines_of_ok_runs(tmp_path):
    data = _dataset(0.10)
    stale = dict(data["periods"][0], run_uid="stale", on_time_rate=0.0)
    (tmp_path / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in data["runs"]))
    (tmp_path / "periods.jsonl").write_text("".join(json.dumps(p) + "\n" for p in data["periods"] + [stale]))
    loaded = an.load(tmp_path)
    assert len(loaded["periods"]) == len(data["periods"])
    result = an.analyze(tmp_path, resamples=50)
    assert result["primary"]["comparisons"]["C1"]["mean_pp"] == pytest.approx(10.0)
    assert result["secondary"]["metrics"]["QIT"]["on_time_rate"]["mean"] > 0


def test_utilization_incl_setup_secondary_metric():
    """P2 / §5.4: realized use with setup = processing share + setup minutes / (m x 4800); secondary only."""
    rec = {"utilization": 0.75, "setup_time_total": 960}
    assert an._metric(rec, "utilization_incl_setup") == pytest.approx(0.75 + 960 / (4 * 4800))
    assert an._metric(rec, "utilization") == pytest.approx(0.75)
    assert an._metric({"utilization": None, "setup_time_total": 5}, "utilization_incl_setup") is None
    assert "utilization_incl_setup" in an.SECONDARY_METRICS


def test_added_evaluation_seeds_do_not_overlap_forbidden_or_calibration_seeds():
    """K3 (c1), PR #510: 5141..5148 are new evaluation seeds; none is forbidden or a calibration seed."""
    added = set(range(5141, 5149))
    assert added <= set(gen.EVALUATION_SEEDS)
    assert not added & gen.FORBIDDEN_SEEDS
    assert not added & set(gen.CALIBRATION_SEEDS)
    assert not added & set(gen.SMOKE_SEEDS)
    for seed in sorted(added):
        gen.check_seed(seed)  # not refused; no history is generated


def test_two_failed_histories_of_48_exceed_the_limit_one_does_not():
    """§6 with 48 planned histories: 1/48 = 2.08% stays inside 2.5%, 2/48 = 4.2% exceeds it."""
    assert 1 / an.PLANNED_HISTORIES <= an.QIT_HISTORY_EXCLUSION_LIMIT < 2 / an.PLANNED_HISTORIES
    assert 1 / an.PLANNED_HISTORIES <= an.BASELINE_EXCLUSION_LIMIT < 2 / an.PLANNED_HISTORIES


def test_wip_trend_slope_by_cell_and_arm():
    """P15 / §5.4: weekly open-job slope per history, averaged per cell x arm (descriptive)."""
    assert an.wip_slope({2: {"wip_end": 4}, 3: {"wip_end": 6}, 4: {"wip_end": 8}}) == pytest.approx(2.0)
    assert an.wip_slope({2: {"wip_end": 5}}) is None
    cell = gen.CELLS[2]
    periods = []
    for h, step in (("h0", 1.0), ("h1", 3.0)):
        for w in range(2, 6):
            rec = _period(h, cell, "QIT", w, 0.8)
            rec["wip_end"] = 10 + step * (w - 2)
            periods.append(rec)
    out = an.wip_trend({"periods": periods}, resamples=200)
    row = out["rho=0.90|tightness=loose"]["QIT"]
    assert row["mean_slope_per_week"] == pytest.approx(2.0) and row["histories"] == 2
    assert 1.0 <= row["ci95"][0] <= row["ci95"][1] <= 3.0
