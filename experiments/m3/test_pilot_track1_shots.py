"""Simulation-Free Unit Tests for Milestone M3 Task 1B Pilot Infrastructure.

CRITICAL CONSTRAINTS:
- ZERO Aer quantum circuit simulations executed.
- ZERO statevectors allocated or evolved.
- ZERO real shots sampled.
- Fully offline, deterministic, and resource-bounded tests.
"""

from __future__ import annotations

import math
import os
import signal
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from experiments.m3.pilot_resource_guard import (
    DEFAULT_MAX_RSS_BYTES,
    CampaignWatchdog,
    CgroupV2Manager,
    MemoryLimitExceededError,
    ResourceMonitorError,
    TimeoutError,
    WatchdogTimeoutError,
    WorkerTerminatedError,
    get_process_rss_bytes,
    inspect_cgroup_environment,
    kill_process_group,
    run_guarded_computation,
)
from experiments.m3.pilot_track1_shots import (
    ALLOWED_FIXTURES,
    ALLOWED_REPEAT,
    ALLOWED_SHOT_BUDGETS,
    EXPECTED_QUBITS,
    EXPECTED_SLOTS,
    FROZEN_BETA,
    FROZEN_GAMMA,
    FROZEN_P,
    MAX_RUNS,
    MAX_TOTAL_SHOTS,
    TASK31D_EXPECTED_SHA256,
    PilotIntegrityError,
    PilotSecurityError,
    account_shot_counts,
    build_cost_circuit,
    build_initial_w_state_circuit,
    build_mixer_circuit,
    build_qaoa_circuit,
    compute_pilot_seed,
    compute_wilson_score_interval,
    decode_mask_to_schedule,
    edges_for,
    execute_aer_shot_run,
    generate_pilot_plan,
    get_canonical_seed_table,
    ising,
    ising_energy,
    load_pilot_fixture,
    mask_to_qiskit_bitstring,
    qiskit_bitstring_to_mask,
    run_pilot,
    validate_pilot_plan,
    verify_input_integrity,
    verify_ising_qubo_equivalence,
    verify_schedule_with_oracle,
)


# --- 1. Allowlist and Budget Boundary Tests ---

def test_allowlist_allowed_fixtures():
    """Verify strictly authorized fixtures in allowlist."""
    assert ALLOWED_FIXTURES == ("fixture_05", "fixture_18", "fixture_29")
    assert ALLOWED_SHOT_BUDGETS == (256, 4096)
    assert ALLOWED_REPEAT == 0
    assert MAX_RUNS == 6
    assert MAX_TOTAL_SHOTS == 13056


def test_allowlist_rejection_unauthorized_fixture():
    """Verify rejection of fixtures outside the allowlist."""
    plan = generate_pilot_plan()
    plan["runs"][0]["fixture_id"] = "fixture_01"  # Unauthorized fixture
    with pytest.raises(PilotSecurityError, match="not in allowlist"):
        validate_pilot_plan(plan)


def test_allowlist_rejection_unauthorized_shot_budget():
    """Verify rejection of shot budgets outside {256, 4096}."""
    with pytest.raises(PilotSecurityError, match="Shot budget 1024 not in allowlist"):
        compute_pilot_seed(slot=5, K=1024, r=0)

    plan = generate_pilot_plan()
    plan["runs"][0]["shot_budget_K"] = 1024
    with pytest.raises(PilotSecurityError, match="Shot budget 1024 not in allowlist"):
        validate_pilot_plan(plan)


def test_allowlist_rejection_unauthorized_repeat():
    """Verify rejection of repeat index r != 0."""
    with pytest.raises(PilotSecurityError, match="Repeat index 1 != 0"):
        compute_pilot_seed(slot=5, K=256, r=1)

    plan = generate_pilot_plan()
    plan["runs"][0]["repeat_r"] = 1
    with pytest.raises(PilotSecurityError, match="Repeat 1 != 0"):
        validate_pilot_plan(plan)


def test_budget_rejection_excessive_runs():
    """Verify rejection if runs exceed MAX_RUNS=6."""
    plan = generate_pilot_plan()
    extra_run = dict(plan["runs"][0])
    extra_run["run_id"] = "run_07"
    plan["runs"].append(extra_run)
    with pytest.raises(PilotSecurityError, match="exceeds run ceiling"):
        validate_pilot_plan(plan)


def test_budget_rejection_excessive_shots():
    """Verify rejection if total shots exceed MAX_TOTAL_SHOTS=13056."""
    plan = generate_pilot_plan()
    # Modify one budget so sum > 13056, but keep K valid individually by doubling runs
    # Or setting K to valid K but sum > 13056
    plan["runs"].append(dict(plan["runs"][-1]))
    with pytest.raises(PilotSecurityError):
        validate_pilot_plan(plan)


# --- 2. Seed Derivation and Uniqueness Tests ---

def test_seed_derivation_and_uniqueness():
    """Verify deterministic seed derivation and absolute uniqueness across 6 runs."""
    plan = generate_pilot_plan()
    assert len(plan["runs"]) == 6
    assert plan["total_runs"] == 6
    assert plan["total_shots"] == 13056

    expected_seeds = {
        ("fixture_05", 256): 20311815,
        ("fixture_05", 4096): 20312215,
        ("fixture_18", 256): 20441815,
        ("fixture_18", 4096): 20442215,
        ("fixture_29", 256): 20551815,
        ("fixture_29", 4096): 20552215,
    }

    seeds = []
    for r in plan["runs"]:
        key = (r["fixture_id"], r["shot_budget_K"])
        assert key in expected_seeds
        assert r["seed"] == expected_seeds[key]
        seeds.append(r["seed"])

    # All 6 seeds must be strictly unique
    assert len(set(seeds)) == 6


def test_canonical_seed_table_helper():
    """Verify get_canonical_seed_table helper matches expected table."""
    table = get_canonical_seed_table()
    assert len(table) == 6
    assert table[("fixture_05", 256)] == 20311815
    assert table[("fixture_29", 4096)] == 20552215


# --- 3. Input Integrity and Fixture Loading Tests ---

def test_input_integrity_success():
    """Verify that canonical inputs pass byte-for-byte SHA-256 verification."""
    result = verify_input_integrity()
    assert result["task31d_results_sha256"] == TASK31D_EXPECTED_SHA256
    assert len(result["fixtures_verified"]) == 3
    for fix_id in ALLOWED_FIXTURES:
        assert fix_id in result["fixtures_verified"]


def test_input_integrity_tampered_task31d():
    """Verify fail-closed rejection if Task 31D results SHA-256 is tampered."""
    with patch("experiments.m3.pilot_track1_shots.TASK31D_EXPECTED_SHA256", "0" * 64):
        with pytest.raises(PilotIntegrityError, match="Task 31D results SHA-256 mismatch"):
            verify_input_integrity()


def test_load_pilot_fixtures():
    """Verify loading canonical fixtures and checking qubit counts."""
    for fix_id, expected_q in EXPECTED_QUBITS.items():
        payload = load_pilot_fixture(fix_id)
        assert payload["metadata"]["n_qubits"] == expected_q
        assert payload["metadata"]["slot"] == EXPECTED_SLOTS[fix_id]
        assert "problem" in payload
        assert "threshold_T" in payload


def test_load_pilot_fixture_unauthorized():
    """Verify that attempting to load a non-pilot fixture fails closed."""
    with pytest.raises(PilotSecurityError, match="not in pilot allowlist"):
        load_pilot_fixture("fixture_01")


# --- 4. Bit Order and Classical Representation Tests ---

def test_qiskit_bitstring_to_mask_synthetic():
    """Verify Qiskit bitstring to integer mask conversion on small synthetic instances."""
    # 3-qubit examples:
    # "001" -> q0=1, q1=0, q2=0 -> mask = 1 (1 << 0)
    assert qiskit_bitstring_to_mask("001") == 1
    # "010" -> q0=0, q1=1, q2=0 -> mask = 2 (1 << 1)
    assert qiskit_bitstring_to_mask("010") == 2
    # "100" -> q0=0, q1=0, q2=1 -> mask = 4 (1 << 2)
    assert qiskit_bitstring_to_mask("100") == 4
    # "101" -> q0=1, q1=0, q2=1 -> mask = 5 (1 + 4)
    assert qiskit_bitstring_to_mask("101") == 5

    # Roundtrip check
    for n in (3, 7, 12, 18):
        for m in (0, 1, (1 << (n - 1)), (1 << n) - 1):
            bs = mask_to_qiskit_bitstring(m, n)
            assert len(bs) == n
            assert qiskit_bitstring_to_mask(bs) == m


def test_decode_mask_to_schedule_synthetic():
    """Verify decoding integer mask to schedule solution with synthetic candidates."""
    jobs = ["J1", "J2"]
    # Variable candidates:
    # 0: (J1, M1, 0, 2)
    # 1: (J1, M1, 2, 4)
    # 2: (J2, M1, 2, 5)
    # 3: (J2, M2, 0, 3)
    variables = [
        ("J1", "M1", 0, 2),
        ("J1", "M1", 2, 4),
        ("J2", "M1", 2, 5),
        ("J2", "M2", 0, 3),
    ]

    # Valid one-hot: choose var 0 (J1) and var 3 (J2) -> mask = (1<<0) | (1<<3) = 1 | 8 = 9
    valid_mask = (1 << 0) | (1 << 3)
    sched = decode_mask_to_schedule(valid_mask, variables, jobs)
    assert sched is not None
    assert len(sched) == 2
    assert sched[0]["job_id"] == "J1" and sched[0]["start_time"] == 0
    assert sched[1]["job_id"] == "J2" and sched[1]["machine_id"] == "M2"

    # Leakage: two candidates chosen for J1 -> mask = (1<<0) | (1<<1) | (1<<3) = 11
    invalid_mask = (1 << 0) | (1 << 1) | (1 << 3)
    assert decode_mask_to_schedule(invalid_mask, variables, jobs) is None

    # Leakage: zero candidates chosen for J2 -> mask = (1<<0) = 1
    missing_mask = 1 << 0
    assert decode_mask_to_schedule(missing_mask, variables, jobs) is None


def test_oracle_schedule_verification_synthetic():
    """Verify independent oracle feasibility check on synthetic schedule."""
    problem = {
        "jobs": ["J1", "J2"],
        "machines": ["M1", "M2"],
        "horizon": 10,
        "processing_times": {"J1": {"M1": 2, "M2": 2}, "J2": {"M1": 3, "M2": 3}},
        "release_times": {"J1": 0, "J2": 0},
        "job_eligibility": {"J1": ["M1"], "J2": ["M1", "M2"]},
        "machine_calendars": {
            "M1": {"available": [(0, 10)], "maintenance": []},
            "M2": {"available": [(0, 10)], "maintenance": []},
        },
    }

    # Feasible: J1 on M1 [0, 2], J2 on M2 [0, 3] -> no overlap
    feasible_sched = [
        {"job_id": "J1", "machine_id": "M1", "start_time": 0, "completion_time": 2},
        {"job_id": "J2", "machine_id": "M2", "start_time": 0, "completion_time": 3},
    ]
    is_feas, errs = verify_schedule_with_oracle(problem, feasible_sched)
    assert is_feas is True
    assert len(errs) == 0

    # Infeasible: both on M1 [0, 2] and [1, 4] -> overlap
    infeasible_sched = [
        {"job_id": "J1", "machine_id": "M1", "start_time": 0, "completion_time": 2},
        {"job_id": "J2", "machine_id": "M1", "start_time": 1, "completion_time": 4},
    ]
    is_feas, errs = verify_schedule_with_oracle(problem, infeasible_sched)
    assert is_feas is False
    assert len(errs) > 0


# --- 5. Shot Accounting and Statistics Tests ---

def test_account_shot_counts_synthetic():
    """Verify complete shot accounting and conservation."""
    problem = {
        "jobs": ["J1", "J2"],
        "machines": ["M1", "M2"],
        "horizon": 10,
        "processing_times": {"J1": {"M1": 2}, "J2": {"M2": 3}},
        "release_times": {"J1": 0, "J2": 0},
        "job_eligibility": {"J1": ["M1"], "J2": ["M2"]},
        "machine_calendars": {
            "M1": {"available": [(0, 10)], "maintenance": []},
            "M2": {"available": [(0, 10)], "maintenance": []},
        },
    }
    # 2 qubits: q0 for J1, q1 for J2
    variables = [
        ("J1", "M1", 0, 2),  # bit 0
        ("J2", "M2", 0, 3),  # bit 1
    ]
    feasible_masks = {3}  # binary '11' = 3
    onehot_masks = {3}

    counts = {
        "11": 200,  # Feasible
        "01": 30,   # Leakage (J2 not chosen)
        "10": 26,   # Leakage (J1 not chosen)
    }
    total = 256
    accounting = account_shot_counts(counts, variables, problem, feasible_masks, total)

    assert accounting["total_shots"] == 256
    assert accounting["feasible_shots"] == 200
    assert accounting["infeasible_onehot_shots"] == 0
    assert accounting["leakage_shots"] == 56
    assert math.isclose(accounting["empirical_p_feasible"], 200 / 256)
    assert accounting["wilson_ci_95"][0] < accounting["empirical_p_feasible"] < accounting["wilson_ci_95"][1]


def test_wilson_score_interval_bounds():
    """Verify Wilson interval properties."""
    low, high = compute_wilson_score_interval(0, 256)
    assert low == 0.0
    assert 0.0 < high < 0.05

    low, high = compute_wilson_score_interval(256, 256)
    assert 0.95 < low < 1.0
    assert math.isclose(high, 1.0) or high == 1.0


# --- 6. Dry-Run Behavior and Simulation Prohibition Tests ---

def test_dry_run_default():
    """Verify that default execution is dry-run with zero simulation calls."""
    res = run_pilot()
    assert res["verdict"] == "READY"
    assert res["execution_mode"] == "DRY_RUN"
    assert res["simulation_authorized"] is False
    assert res["status"] == "SIMULATION_NOT_AUTHORIZED"
    assert res["shots_executed"] == 0
    assert res["runs_executed"] == 0
    assert "integrity_verification" in res
    assert "pilot_plan" in res
    assert len(res["pilot_plan"]["runs"]) == 6


def test_simulation_execution_strictly_unauthorized():
    """Verify that attempting to execute real simulation raises PilotSecurityError."""
    with pytest.raises(PilotSecurityError, match="Simulation execution is strictly UNAUTHORIZED"):
        run_pilot(dry_run=False, execute=True, authorize_simulation=True)


# --- 7. Subprocess Isolation and Resource Guard Tests ---

def test_resource_guard_clean_child():
    """Verify guarded computation on a clean, well-behaved mock function."""
    def simple_add(a: int, b: int) -> int:
        return a + b

    # enforce_cgroup=False for unit testing in unprivileged subprocess
    res = run_guarded_computation(simple_add, args=(40, 2), timeout_sec=2.0, enforce_cgroup=False)
    assert res["result"] == 42
    assert res["terminal_status"] == "COMPLETED"
    assert res["wall_time_sec"] > 0.0


def test_resource_guard_timeout_enforcement():
    """Verify that a hanging child is terminated with SIGKILL and raises TimeoutError."""
    def hanging_task():
        while True:
            time.sleep(0.5)

    start = time.monotonic()
    with pytest.raises(TimeoutError, match="Per-run wall-clock timeout exceeded") as exc_info:
        run_guarded_computation(hanging_task, timeout_sec=0.1, enforce_cgroup=False)
    assert exc_info.value.terminal_status == "TIMEOUT"
    elapsed = time.monotonic() - start
    assert elapsed < 1.0, f"Child took too long to terminate: {elapsed}s"


def test_resource_guard_watchdog_enforcement():
    """Verify campaign watchdog triggers when total cumulative time is exceeded."""
    watchdog = CampaignWatchdog(total_watchdog_sec=0.1)
    watchdog.start()
    time.sleep(0.12)  # Exhaust watchdog

    def quick_task():
        return "done"

    with pytest.raises(WatchdogTimeoutError, match="Campaign watchdog ceiling exceeded"):
        run_guarded_computation(quick_task, watchdog=watchdog, timeout_sec=2.0, enforce_cgroup=False)


def test_resource_guard_cgroup_rejection_when_required():
    """Verify that enforce_cgroup=True fails closed if cgroup is unavailable."""
    mgr = CgroupV2Manager(cgroup_root=Path("/non_existent_path_12345"))
    with pytest.raises(ResourceMonitorError, match="Cgroup v2 hard limit guard cannot be applied"):
        run_guarded_computation(lambda: None, enforce_cgroup=True, cgroup_manager=mgr)


def test_cgroup_environment_read_only():
    """Verify inspect_cgroup_environment executes read-only inspection."""
    env = inspect_cgroup_environment()
    assert isinstance(env, dict)
    assert "kernel_release" in env
    assert "delegation_status" in env
    assert env["delegation_status"] in ("DELEGATION_AVAILABLE", "DELEGATION_UNAVAILABLE")


def test_process_rss_reading():
    """Verify get_process_rss_bytes reads from /proc/self/statm without raising."""
    rss = get_process_rss_bytes(os.getpid())
    assert isinstance(rss, int)
    assert rss >= 0


def test_kill_process_group_safety():
    """Verify kill_process_group safely handles nonexistent PID without exception."""
    kill_process_group(9999999)  # Nonexistent PID


# --- 8. QAOA Circuit Synthesis & Mathematical Equivalence Tests ---

def test_ising_qubo_algebraic_equivalence_fixture05():
    """Verify exact algebraic equality between QUBO and Ising models across all 128 states of fixture_05."""
    payload = load_pilot_fixture("fixture_05")
    max_dev = verify_ising_qubo_equivalence(payload["problem"], payload["threshold_T"])
    assert max_dev < 1e-12
    assert max_dev == 0.0


def test_ising_qubo_algebraic_equivalence_synthetic():
    """Verify algebraic conversion from QUBO to Ising on a synthetic 3-variable problem."""
    # Synthetic model with linear and quadratic terms
    model = {
        "variables": [("J1", "M1", 0, 1), ("J1", "M2", 1, 2), ("J2", "M1", 1, 2)],
        "constant": 2,
        "linear": [-1, -1, -1],
        "quadratic": {(0, 1): 2, (0, 2): 1},
    }
    offset, h, couplings = ising(model)

    # Check energy equality for all 8 masks
    for mask in range(8):
        # Direct QUBO energy
        val = model["constant"]
        for i, c in enumerate(model["linear"]):
            if (mask >> i) & 1:
                val += c
        for (i, j), q in model["quadratic"].items():
            if ((mask >> i) & 1) and ((mask >> j) & 1):
                val += q

        # Ising energy
        is_val = ising_energy(mask, offset, h, couplings)
        assert abs(val - is_val) < 1e-12


def test_circuit_synthesis_fixture05():
    """Verify static QuantumCircuit structure for fixture_05 (7 qubits)."""
    payload = load_pilot_fixture("fixture_05")
    circuit, meta = build_qaoa_circuit(payload["problem"], payload["threshold_T"])

    assert circuit.num_qubits == 7
    assert meta["n_qubits"] == 7
    assert len(meta["mixer_groups"]) == len(payload["problem"]["jobs"])
    assert len(meta["mixer_edges"]) > 0

    ops = circuit.count_ops()
    assert ops["measure"] == 7
    assert ops["cx"] > 0
    assert ops["rz"] > 0
    assert ops["rxx"] > 0
    assert ops["ryy"] > 0
    assert meta["depth"] > 0


def test_circuit_synthesis_fixture18_and_29():
    """Verify static QuantumCircuit structure for fixture_18 (12q) and fixture_29 (18q)."""
    for fix_id, exp_q in [("fixture_18", 12), ("fixture_29", 18)]:
        payload = load_pilot_fixture(fix_id)
        circuit, meta = build_qaoa_circuit(payload["problem"], payload["threshold_T"])
        assert circuit.num_qubits == exp_q
        assert meta["n_qubits"] == exp_q
        assert circuit.count_ops()["measure"] == exp_q


def test_circuit_synthesis_parameters_enforcement():
    """Verify that non-canonical parameters are rejected fail-closed."""
    payload = load_pilot_fixture("fixture_05")
    prob = payload["problem"]
    t = payload["threshold_T"]

    with pytest.raises(PilotSecurityError, match="Depth p=2 != FROZEN_P=1"):
        build_qaoa_circuit(prob, t, p=2)

    with pytest.raises(PilotSecurityError, match="Gamma"):
        build_qaoa_circuit(prob, t, gamma=1.0)

    with pytest.raises(PilotSecurityError, match="Beta"):
        build_qaoa_circuit(prob, t, beta=1.0)


def test_circuit_gate_order():
    """Verify static gate ordering: W-state prep -> Cost -> Mixer -> Measurement."""
    payload = load_pilot_fixture("fixture_05")
    circuit, _ = build_qaoa_circuit(payload["problem"], payload["threshold_T"])

    op_names = [inst.operation.name for inst in circuit.data]
    assert "measure" in op_names
    # Measurements must be at the very end
    measure_indices = [i for i, name in enumerate(op_names) if name == "measure"]
    non_measure_indices = [i for i, name in enumerate(op_names) if name != "measure" and name != "barrier"]
    assert max(non_measure_indices) < min(measure_indices)

    # RXX/RYY mixer gates must follow RZ/CX cost gates
    last_cost_idx = max(i for i, name in enumerate(op_names) if name in ("rz", "cx"))
    first_mixer_idx = min(i for i, name in enumerate(op_names) if name in ("rxx", "ryy"))
    assert last_cost_idx < first_mixer_idx


def test_real_fixture05_oracle_and_shot_accounting():
    """Verify oracle feasibility and shot accounting on real canonical fixture_05 data."""
    from experiments.task29b.offline import candidates, oracle

    payload = load_pilot_fixture("fixture_05")
    prob = payload["problem"]
    t = payload["threshold_T"]
    cand_list = candidates(prob, t)
    indep = oracle(prob, t, cand_list)
    feasible_masks = indep["feasible_masks"]
    assert len(feasible_masks) == 1  # Group A has exactly 1 feasible state

    witness_mask = list(feasible_masks)[0]
    witness_bs = mask_to_qiskit_bitstring(witness_mask, len(cand_list))

    # Construct synthetic counts with 200 feasible, 56 leakage
    counts = {
        witness_bs: 200,
        mask_to_qiskit_bitstring(0, len(cand_list)): 56,  # All zeros = one-hot leakage
    }
    accounting = account_shot_counts(
        counts=counts,
        variables=cand_list,
        problem=prob,
        feasible_masks=feasible_masks,
        total_shots=256,
    )

    assert accounting["total_shots"] == 256
    assert accounting["feasible_shots"] == 200
    assert accounting["leakage_shots"] == 56
    assert accounting["infeasible_onehot_shots"] == 0
    assert math.isclose(accounting["empirical_p_feasible"], 200 / 256)


def test_execute_aer_shot_run_unauthorized_rejection():
    """Verify that execute_aer_shot_run fails closed with PilotSecurityError."""
    payload = load_pilot_fixture("fixture_05")
    run_cfg = {
        "run_id": "run_01",
        "fixture_id": "fixture_05",
        "shot_budget_K": 256,
        "repeat_r": 0,
        "seed": 20311815,
    }
    # Unconditionally rejected under Gate G-M3-1B-PILOT
    with pytest.raises(PilotSecurityError, match="Aer shot execution is strictly UNAUTHORIZED"):
        execute_aer_shot_run(
            run_cfg,
            payload["problem"],
            payload["threshold_T"],
            feasible_masks={1},
            capability_token="dummy_token",
            enforce_authorization_lock=True,
        )


# --- 9. Resource Guard Telemetry and Crash Signal Tests ---

def test_resource_guard_crash_signal_sigsegv_telemetry():
    """Verify SIGSEGV telemetry; allow 10s for host core/apport processing."""
    def segfault_worker():
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, 2)
        except Exception:
            pass
        os.kill(os.getpid(), signal.SIGSEGV)

    with pytest.raises(WorkerTerminatedError) as exc_info:
        run_guarded_computation(segfault_worker, timeout_sec=10.0, enforce_cgroup=False)
    assert exc_info.value.terminal_status == "WORKER_CRASHED_SIGSEGV"
    assert "SIGSEGV" in str(exc_info.value)


def test_resource_guard_crash_signal_sigbus_telemetry():
    """Verify SIGBUS telemetry; allow 10s for host core/apport processing."""
    def sigbus_worker():
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, 2)
        except Exception:
            pass
        os.kill(os.getpid(), signal.SIGBUS)

    with pytest.raises(WorkerTerminatedError) as exc_info:
        run_guarded_computation(sigbus_worker, timeout_sec=10.0, enforce_cgroup=False)
    assert exc_info.value.terminal_status == "WORKER_CRASHED_SIGBUS"
    assert "SIGBUS" in str(exc_info.value)


def test_resource_guard_nonzero_exit_telemetry():
    """Verify that a worker exiting abnormally with non-zero exit code is detected."""
    def exit_worker():
        os._exit(42)

    with pytest.raises(WorkerTerminatedError) as exc_info:
        run_guarded_computation(exit_worker, timeout_sec=2.0, enforce_cgroup=False)
    assert "code 42" in str(exc_info.value)
    assert exc_info.value.terminal_status == "WORKER_TERMINATED"


@pytest.mark.parametrize(
    ("termination", "expected"),
    [(signal.SIGSEGV, "WORKER_CRASHED_SIGSEGV"),
     (signal.SIGBUS, "WORKER_CRASHED_SIGBUS"),
     (42, "WORKER_TERMINATED")],
)
def test_resource_guard_reaps_completed_child_before_timeout(monkeypatch, termination, expected):
    """An observed, completed child wins even if the next poll sees an expired clock."""
    import experiments.m3.pilot_resource_guard as guard

    original_monotonic = guard.time.monotonic
    completed = False

    def completed_before_next_poll(readers, writers, errors, timeout):
        nonlocal completed
        if not completed:
            # WNOWAIT observes a real kernel exit without consuming its status.
            # The supervisor must still reap and classify that same child.
            os.waitid(os.P_PID, active_pid[0], os.WEXITED | os.WNOWAIT)
            completed = True
            return [], [], []
        return original_select(readers, writers, errors, timeout)

    original_select = guard.select.select
    original_fork = guard.os.fork
    active_pid = []

    def tracked_fork():
        pid = original_fork()
        if pid:
            active_pid.append(pid)
        return pid

    monkeypatch.setattr(guard.os, "fork", tracked_fork)
    monkeypatch.setattr(guard.select, "select", completed_before_next_poll)
    monkeypatch.setattr(guard.time, "monotonic", lambda: original_monotonic() + (100 if completed else 0))

    def exit_worker():
        if termination == 42:
            os._exit(42)
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, 2)
        os.kill(os.getpid(), termination)

    with pytest.raises(WorkerTerminatedError) as exc_info:
        run_guarded_computation(exit_worker, timeout_sec=10.0, enforce_cgroup=False)
    assert completed
    assert exc_info.value.terminal_status == expected
