"""Pure unit, state-machine, and negative regression tests for Issue #155 MOCK_ONLY validation.

STRICT SAFETY INVARIANT:
- Never launches a real subprocess, worker, solver, HTTP server, or TestClient.
- Never reads host `/proc`, never sends OS signals, never touches cgroup/systemd/D-Bus/Stage 1A.
"""
from __future__ import annotations

import ast
import copy
import json
from pathlib import Path

import pytest

from qit_solver import openblas_mock_validation as mv

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "qit_solver" / "openblas_mock_validation.py"
TEST_PATH = Path(__file__).resolve()

P1_OK_STDOUT = json.dumps({"status": "error", "kind": "invalid_input", "error": "empty_payload"})
P2_OK_STDOUT = json.dumps(
    {
        "status": "ok",
        "result": {
            "validation_status": "VALID",
            "selected_solver": "cp_sat",
            "objective_value": 3.0,
            "is_feasible": True,
            "objective_integrity_status": "MATCH",
        },
    }
)


def _extract_all_imports(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.add(node.module)
    return found


def _make_ok_telemetry(cell: mv.ProtocolCell, *, pid: int = 10000) -> mv.FakeRunTelemetry:
    spawn = mv.FakeProcStatSample(pid=pid, pgid=pid, starttime_ticks=50000 + pid)
    stdout = P1_OK_STDOUT if cell.target_path == mv.TARGET_P1 else P2_OK_STDOUT
    exit_code = 1 if cell.target_path == mv.TARGET_P1 else 0
    return mv.FakeRunTelemetry(
        spawn_stat=spawn,
        pre_signal_stat=spawn,
        wall_seconds=0.35,
        timed_out=False,
        watchdog_status=mv.WATCHDOG_ACTIVE,
        exit_code=exit_code,
        termination_signal=None,
        stdout_text=stdout,
        stderr_text="",
        vm_peak_kb=48000,
        vm_size_kb=48000,
        vm_rss_kb=19500,
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=(),
        residual_children_count=0,
    )


def _make_clean_8_cell_telemetry() -> dict[str, mv.FakeRunTelemetry]:
    return {
        cell.run_id: _make_ok_telemetry(cell, pid=20000 + idx)
        for idx, cell in enumerate(mv.CANONICAL_MATRIX)
    }


def _make_clean_bundle() -> tuple[dict, dict[str, tuple[str, str]]]:
    telemetry_map = _make_clean_8_cell_telemetry()
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(
        backend,
        environment=mv.build_default_mock_environment("a" * 40),
    )
    raw_io = {
        rid: (tel.stdout_text, tel.stderr_text)
        for rid, tel in telemetry_map.items()
    }
    return bundle, raw_io


# ---------------------------------------------------------------------------
# 1. Static Source Scan & Default Inertness Guards
# ---------------------------------------------------------------------------


def test_mock_validation_module_has_zero_live_execution_or_host_imports():
    imports = _extract_all_imports(MODULE_PATH)
    forbidden_prefixes = (
        "subprocess",
        "os",
        "signal",
        "resource",
        "multiprocessing",
        "ctypes",
        "socket",
        "http",
        "urllib",
        "asyncio",
        "threading",
        "shutil",
        "pathlib",
        "numpy",
        "scipy",
        "pandas",
        "ortools",
        "qiskit",
        "qit_solver.http_execution",
        "qit_solver.http_worker",
        "qit_solver.smoke_systemd_adapter",
        "qit_solver.smoke_cgroup_adapter",
        "qit_solver.p6_s5_",
    )
    offending = [
        imp
        for imp in imports
        if any(imp == pref or imp.startswith(pref + ".") or imp.startswith(pref) for pref in forbidden_prefixes)
    ]
    assert offending == [], f"Forbidden live/host imports found in mock module: {offending}"


def test_this_test_file_has_zero_live_execution_imports():
    imports = _extract_all_imports(TEST_PATH)
    forbidden = {
        "subprocess",
        "os",
        "signal",
        "resource",
        "uvicorn",
        "fastapi",
        "httpx",
        "qit_solver.http_execution",
        "qit_solver.http_worker",
        "qit_solver.cp_sat",
        "qit_solver._cp_sat_lite",
    }
    assert imports.isdisjoint(forbidden), f"Test file must stay pure/mock: {imports & forbidden}"


def test_default_backend_is_completely_inert():
    with pytest.raises(mv.InertExecutionError, match="INERT_DEFAULT_NO_EXECUTION"):
        mv.run_mock_validation_session()

    inert = mv.InertMockBackend()
    cell = mv.CANONICAL_MATRIX[0]
    tel = _make_ok_telemetry(cell)
    with pytest.raises(mv.InertExecutionError, match="INERT_DEFAULT_NO_SIGNAL"):
        inert.send_fake_signal(12345, "SIGTERM", tel)


# ---------------------------------------------------------------------------
# 2. Pure 8-Cell Data Plan Contract
# ---------------------------------------------------------------------------


def test_inert_protocol_plan_matches_8_cell_no_run_spec():
    plan = mv.build_inert_protocol_plan()
    assert plan["protocol_doc"] == "docs/openblas_dynamic_validation_protocol_NO_RUN.md"
    assert plan["protocol_status"] == "NO_RUN / PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_HUMAN_APPROVAL"
    assert plan["execution_mode"] == "MOCK_ONLY"
    assert plan["live_execution_enabled"] is False
    assert plan["stage1a_reused"] is False
    assert plan["retry_policy"] == "NO_RETRY"
    assert plan["fail_fast"] is True
    assert plan["repeats_per_cell"] == 1
    assert plan["total_cells"] == 8
    assert plan["session_max_wall_seconds"] == 120.0
    assert plan["allowed_rlimit_as_bytes"] == [134217728, 536870912]
    assert plan["allowed_parent_openblas_num_threads"] == [1, 4]
    assert plan["openblas_runtime_resolution_default"] == "NOT_RESOLVED"

    cells = plan["cells"]
    assert [c["run_id"] for c in cells] == [f"DYN-0{i}" for i in range(1, 9)]
    for c in cells[:4]:
        assert c["target_path"] == mv.TARGET_P1
        assert c["watchdog_timeout_seconds"] == 10.0
    for c in cells[4:]:
        assert c["target_path"] == mv.TARGET_P2
        assert c["watchdog_timeout_seconds"] == 15.0

    for rid in ("DYN-01", "DYN-02", "DYN-05", "DYN-06"):
        assert mv.CANONICAL_CELLS_BY_ID[rid].rlimit_as_mib == 512
        assert mv.CANONICAL_CELLS_BY_ID[rid].allowed_classifications == ("OK",)
    for rid in ("DYN-03", "DYN-04", "DYN-07", "DYN-08"):
        assert mv.CANONICAL_CELLS_BY_ID[rid].rlimit_as_mib == 128
        assert mv.CANONICAL_CELLS_BY_ID[rid].allowed_classifications == ("OK", "RESOURCE_LIMIT")


# ---------------------------------------------------------------------------
# 3. Positive Simulated Acceptance Logic (NEVER grants real runtime RESOLVED)
# ---------------------------------------------------------------------------


def test_clean_8_of_8_mock_session_passes_simulated_logic_but_never_resolves_runtime():
    bundle, raw_io = _make_clean_bundle()
    assert bundle["halted_early"] is False
    assert bundle["skipped_run_ids"] == []
    assert len(bundle["runs"]) == 8
    assert bundle["openblas_runtime_resolution"] == "NOT_RESOLVED"
    assert bundle["openblas_runtime_resolution_detail"] == "NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED"
    assert bundle["real_runtime_resolved"] is False

    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io)
    assert res.schema_valid is True
    assert res.acceptance_logic_passed is True
    assert res.verdict == mv.VERDICT_SIMULATED_ACCEPTANCE_PASS
    assert res.raw_io_verified is True
    assert res.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res.real_runtime_resolved is False
    assert res.violations == ()


def test_128mib_resource_limit_with_complete_observed_zero_trace_passes_simulated_logic():
    telemetry_map = _make_clean_8_cell_telemetry()
    for rid in ("DYN-03", "DYN-04", "DYN-07", "DYN-08"):
        base = telemetry_map[rid]
        telemetry_map[rid] = mv.FakeRunTelemetry(
            spawn_stat=base.spawn_stat,
            pre_signal_stat=base.pre_signal_stat,
            wall_seconds=0.12,
            exit_code=1,
            stdout_text="",
            stderr_text="ImportError: failed to map segment from shared object: Cannot allocate memory",
            vm_peak_kb=None,
            vm_size_kb=None,
            vm_rss_kb=None,
            openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
            openblas_trace_complete=True,
            observed_matched_libraries=(),
            residual_children_count=0,
        )

    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("b" * 40))
    assert bundle["halted_early"] is False
    for run in bundle["runs"]:
        if run["run_id"] in ("DYN-03", "DYN-04", "DYN-07", "DYN-08"):
            assert run["classification"] == mv.CLASSIFICATION_RESOURCE_LIMIT
            assert run["vm_metrics_status"] == mv.VM_METRICS_NOT_OBSERVED
            assert run["VmPeak_kB"] is None
            assert run["openblas_maps_status"] == mv.MAPS_OBSERVED_ZERO
            assert run["openblas_maps_match_count"] == 0

    assert bundle["validation"]["verdict"] == mv.VERDICT_SIMULATED_ACCEPTANCE_PASS
    assert bundle["openblas_runtime_resolution"] == "NOT_RESOLVED"
    assert bundle["real_runtime_resolved"] is False


# ---------------------------------------------------------------------------
# 4. Pure State-Machine Lifecycle & Safety Tests (Fake Telemetry Only)
# ---------------------------------------------------------------------------


def test_pid_reuse_before_signal_sends_zero_signals_and_halts_no_retry():
    telemetry_map = _make_clean_8_cell_telemetry()
    spawn = mv.FakeProcStatSample(pid=30001, pgid=30001, starttime_ticks=1000)
    reused = mv.FakeProcStatSample(pid=30001, pgid=30001, starttime_ticks=9999)
    telemetry_map["DYN-02"] = mv.FakeRunTelemetry(
        spawn_stat=spawn,
        pre_signal_stat=reused,
        wall_seconds=10.5,
        timed_out=True,
        exit_code=None,
        residual_children_count=0,
    )

    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("c" * 40))

    assert backend.signal_calls == [], "Must NEVER send signal when PID reuse is detected"
    assert backend.executed_run_ids == ["DYN-01", "DYN-02"]
    assert bundle["halted_early"] is True
    assert bundle["skipped_run_ids"] == ["DYN-03", "DYN-04", "DYN-05", "DYN-06", "DYN-07", "DYN-08"]

    run2 = bundle["runs"][1]
    assert run2["classification"] == mv.CLASSIFICATION_UNKNOWN
    assert run2["disposition"] == mv.DISPOSITION_UNKNOWN_ALERT
    assert run2["operator_alert"] is True
    assert run2["no_next_run"] is True
    assert run2["pgid_ownership_verified"] is False
    assert "NO_SIGNAL_SENT:PID_REUSE_STARTTIME_MISMATCH" in run2["reason_codes"]
    assert bundle["validation"]["verdict"] == mv.VERDICT_NOT_RESOLVED_FAIL_CLOSED


def test_pgid_mismatch_and_proc_race_send_zero_signals_and_halt():
    for bad_stat, expected_reason in (
        (
            mv.FakeProcStatSample(pid=31001, pgid=99999, starttime_ticks=2000),
            "NO_SIGNAL_SENT:PRE_SIGNAL_PGID_MISMATCH",
        ),
        (
            mv.FakeProcStatSample(pid=31001, pgid=31001, starttime_ticks=2000, read_ok=False, proc_race_gone=True),
            "NO_SIGNAL_SENT:PRE_SIGNAL_PROC_STAT_UNREADABLE_OR_RACE",
        ),
    ):
        telemetry_map = _make_clean_8_cell_telemetry()
        spawn = mv.FakeProcStatSample(pid=31001, pgid=31001, starttime_ticks=2000)
        telemetry_map["DYN-01"] = mv.FakeRunTelemetry(
            spawn_stat=spawn,
            pre_signal_stat=bad_stat,
            wall_seconds=10.2,
            timed_out=True,
            exit_code=None,
            residual_children_count=0,
        )
        backend = mv.ScriptedFakeBackend(telemetry_map)
        bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("d" * 40))

        assert backend.signal_calls == []
        assert backend.executed_run_ids == ["DYN-01"]
        assert bundle["halted_early"] is True
        assert bundle["runs"][0]["classification"] == mv.CLASSIFICATION_UNKNOWN
        assert bundle["runs"][0]["operator_alert"] is True
        assert bundle["runs"][0]["no_next_run"] is True
        assert expected_reason in bundle["runs"][0]["reason_codes"]


def test_timeout_with_verified_ownership_sends_fake_sigterm_sigkill_and_halts_hung_killed():
    telemetry_map = _make_clean_8_cell_telemetry()
    spawn = mv.FakeProcStatSample(pid=32001, pgid=32001, starttime_ticks=3000)
    telemetry_map["DYN-03"] = mv.FakeRunTelemetry(
        spawn_stat=spawn,
        pre_signal_stat=spawn,
        wall_seconds=10.1,
        timed_out=True,
        exit_code=None,
        termination_signal="SIGKILL",
        exited_after_sigterm=False,
        residual_children_count=0,
    )
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("e" * 40))

    assert [c["signal_name"] for c in backend.signal_calls] == ["SIGTERM", "SIGKILL"]
    assert all(c["pgid"] == 32001 and c["delivered"] is True for c in backend.signal_calls)
    assert backend.executed_run_ids == ["DYN-01", "DYN-02", "DYN-03"]
    assert bundle["halted_early"] is True
    assert bundle["skipped_run_ids"] == ["DYN-04", "DYN-05", "DYN-06", "DYN-07", "DYN-08"]
    run3 = bundle["runs"][2]
    assert run3["classification"] == mv.CLASSIFICATION_HUNG_KILLED
    assert run3["no_next_run"] is True
    assert run3["pgid_ownership_verified"] is True
    assert bundle["validation"]["verdict"] == mv.VERDICT_NOT_RESOLVED_FAIL_CLOSED


def test_signal_permission_denied_marks_unknown_operator_alert_and_halts():
    for deny_term, deny_kill, expected_code in (
        (True, False, "SIGNAL_PERMISSION_DENIED_SIGTERM"),
        (False, True, "SIGNAL_PERMISSION_DENIED_SIGKILL"),
    ):
        telemetry_map = _make_clean_8_cell_telemetry()
        spawn = mv.FakeProcStatSample(pid=33001, pgid=33001, starttime_ticks=4000)
        telemetry_map["DYN-01"] = mv.FakeRunTelemetry(
            spawn_stat=spawn,
            pre_signal_stat=spawn,
            wall_seconds=10.4,
            timed_out=True,
            sigterm_permission_denied=deny_term,
            sigkill_permission_denied=deny_kill,
            exited_after_sigterm=False,
            residual_children_count=0,
        )
        backend = mv.ScriptedFakeBackend(telemetry_map)
        bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("f" * 40))
        run1 = bundle["runs"][0]
        assert run1["classification"] == mv.CLASSIFICATION_UNKNOWN
        assert run1["operator_alert"] is True
        assert run1["no_next_run"] is True
        assert expected_code in run1["reason_codes"]
        assert bundle["halted_early"] is True
        assert backend.executed_run_ids == ["DYN-01"]


@pytest.mark.parametrize("wd_status", [mv.WATCHDOG_DIED_EARLY, mv.WATCHDOG_STOPPED_EARLY])
def test_early_watchdog_death_or_stop_triggers_unknown_operator_alert_and_halts(wd_status):
    telemetry_map = _make_clean_8_cell_telemetry()
    base = telemetry_map["DYN-02"]
    telemetry_map["DYN-02"] = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.5,
        watchdog_status=wd_status,
        exit_code=0,
        stdout_text=base.stdout_text,
        residual_children_count=0,
    )
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("1" * 40))

    assert backend.executed_run_ids == ["DYN-01", "DYN-02"]
    assert bundle["halted_early"] is True
    run2 = bundle["runs"][1]
    assert run2["classification"] == mv.CLASSIFICATION_UNKNOWN
    assert run2["operator_alert"] is True
    assert run2["no_next_run"] is True
    assert f"WATCHDOG_FAILURE:{wd_status}" in run2["reason_codes"]


@pytest.mark.parametrize("residual_val", [1, None])
def test_residual_child_or_indeterminate_scan_triggers_unknown_operator_alert_and_halts(residual_val):
    telemetry_map = _make_clean_8_cell_telemetry()
    base = telemetry_map["DYN-04"]
    telemetry_map["DYN-04"] = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.3,
        exit_code=1,
        stdout_text=P1_OK_STDOUT,
        residual_children_count=residual_val,
    )
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("2" * 40))

    assert backend.executed_run_ids == ["DYN-01", "DYN-02", "DYN-03", "DYN-04"]
    assert bundle["halted_early"] is True
    assert bundle["skipped_run_ids"] == ["DYN-05", "DYN-06", "DYN-07", "DYN-08"]
    run4 = bundle["runs"][3]
    assert run4["classification"] == mv.CLASSIFICATION_UNKNOWN
    assert run4["operator_alert"] is True
    assert run4["no_next_run"] is True
    assert run4["residual_children_count"] is residual_val


def test_observed_match_openblas_halts_session_immediately_no_retry():
    telemetry_map = _make_clean_8_cell_telemetry()
    base = telemetry_map["DYN-05"]
    telemetry_map["DYN-05"] = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.8,
        exit_code=0,
        stdout_text=P2_OK_STDOUT,
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=("libscipy_openblas64_-99b71e71.so",),
        residual_children_count=0,
    )
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("3" * 40))

    assert backend.executed_run_ids == ["DYN-01", "DYN-02", "DYN-03", "DYN-04", "DYN-05"]
    assert bundle["halted_early"] is True
    assert bundle["skipped_run_ids"] == ["DYN-06", "DYN-07", "DYN-08"]
    run5 = bundle["runs"][4]
    assert run5["openblas_maps_status"] == mv.MAPS_OBSERVED_MATCH
    assert run5["openblas_maps_match_count"] == 1
    assert run5["no_next_run"] is True
    assert bundle["validation"]["verdict"] == mv.VERDICT_NOT_RESOLVED_FAIL_CLOSED
    assert bundle["openblas_runtime_resolution"] == "NOT_RESOLVED"


# ---------------------------------------------------------------------------
# 5. Mandatory Negative Regression Tests for Fail-Closed Evidence Validator
# ---------------------------------------------------------------------------


def test_negative_7_of_8_runs_missing_dyn08_fails_closed():
    bundle, _ = _make_clean_bundle()
    bundle["runs"] = bundle["runs"][:7]
    res = mv.validate_evidence_bundle(bundle)
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_NOT_RESOLVED_FAIL_CLOSED
    assert "INCOMPLETE_MATRIX_MISSING_RUNS:DYN-08" in res.acceptance_violations
    assert res.openblas_runtime_resolution == "NOT_RESOLVED"


def test_negative_duplicate_run_id_rejected_fail_closed():
    bundle, _ = _make_clean_bundle()
    bundle["runs"][7] = copy.deepcopy(bundle["runs"][0])
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-01:DUPLICATE_RUN_ID" in res.schema_violations
    assert "INCOMPLETE_MATRIX_MISSING_RUNS:DYN-08" in res.acceptance_violations


def test_negative_p1_p2_target_mismatch_rejected_fail_closed():
    bundle, _ = _make_clean_bundle()
    bundle["runs"][0]["target_path"] = mv.TARGET_P2
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-01:TARGET_PATH_MISMATCH" in res.schema_violations


@pytest.mark.parametrize("bad_mib", [96, 256, 1152])
def test_negative_rlimit_as_outside_128_or_512_rejected_fail_closed(bad_mib):
    bundle, _ = _make_clean_bundle()
    bundle["runs"][2]["rlimit_as_bytes"] = bad_mib * 1024 * 1024
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-03:RLIMIT_AS_INVALID_OR_MISMATCH" in res.schema_violations


@pytest.mark.parametrize("bad_threads", [0, 2, 8])
def test_negative_invalid_parent_threads_rejected_fail_closed(bad_threads):
    bundle, _ = _make_clean_bundle()
    bundle["runs"][1]["parent_openblas_num_threads"] = bad_threads
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-02:PARENT_THREADS_INVALID_OR_MISMATCH" in res.schema_violations


def test_negative_hung_killed_and_unknown_never_pass_acceptance():
    bundle_hung, _ = _make_clean_bundle()
    bundle_hung["runs"][4]["classification"] = mv.CLASSIFICATION_HUNG_KILLED
    bundle_hung["runs"][4]["no_next_run"] = True
    res_hung = mv.validate_evidence_bundle(bundle_hung)
    assert res_hung.acceptance_logic_passed is False
    assert "DYN-05:RUN_HUNG_KILLED" in res_hung.acceptance_violations

    bundle_unk, _ = _make_clean_bundle()
    bundle_unk["runs"][5]["classification"] = mv.CLASSIFICATION_UNKNOWN
    bundle_unk["runs"][5]["operator_alert"] = True
    bundle_unk["runs"][5]["no_next_run"] = True
    res_unk = mv.validate_evidence_bundle(bundle_unk)
    assert res_unk.acceptance_logic_passed is False
    assert "DYN-06:RUN_CLASSIFICATION_UNKNOWN" in res_unk.acceptance_violations


def test_negative_not_observed_and_missing_trace_under_resource_limit_never_count_as_zero():
    # Missing trace under 128 MiB RESOURCE_LIMIT must stay NOT_OBSERVED (null), never 0, and stays NOT_RESOLVED.
    telemetry_map = _make_clean_8_cell_telemetry()
    base = telemetry_map["DYN-07"]
    telemetry_map["DYN-07"] = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.09,
        exit_code=1,
        stdout_text="",
        stderr_text="MemoryError: ENOMEM during startup",
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=False,
        observed_matched_libraries=(),
        residual_children_count=0,
    )
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("4" * 40))

    run7 = bundle["runs"][6]
    assert run7["classification"] == mv.CLASSIFICATION_RESOURCE_LIMIT
    assert run7["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert run7["openblas_maps_match_count"] is None
    assert run7["matched_libraries"] is None
    assert bundle["validation"]["acceptance_logic_passed"] is False
    assert "DYN-07:OPENBLAS_TRACE_NOT_OBSERVED" in bundle["validation"]["acceptance_violations"]
    assert bundle["openblas_runtime_resolution"] == "NOT_RESOLVED"

    # Trying to coerce NOT_OBSERVED or incomplete trace to 0 must fail-closed as REJECTED_FAIL_CLOSED.
    coerced = copy.deepcopy(bundle)
    coerced["runs"][6]["openblas_maps_match_count"] = 0
    res_coerced = mv.validate_evidence_bundle(coerced)
    assert res_coerced.schema_valid is False
    assert res_coerced.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-07:NOT_OBSERVED_COERCED_TO_NON_NULL_COUNT" in res_coerced.schema_violations

    forged_zero = copy.deepcopy(bundle)
    forged_zero["runs"][6]["openblas_maps_status"] = mv.MAPS_OBSERVED_ZERO
    forged_zero["runs"][6]["openblas_maps_match_count"] = 0
    forged_zero["runs"][6]["matched_libraries"] = []
    forged_zero["runs"][6]["openblas_trace_complete"] = False
    res_forged = mv.validate_evidence_bundle(forged_zero)
    assert res_forged.schema_valid is False
    assert res_forged.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-07:INCOMPLETE_TRACE_MUST_BE_NOT_OBSERVED" in res_forged.schema_violations


def test_negative_untraceable_library_identity_and_trace_source_rejected_fail_closed():
    bundle_src, _ = _make_clean_bundle()
    bundle_src["runs"][0]["openblas_trace_source"] = "guessed_static_ast"
    res_src = mv.validate_evidence_bundle(bundle_src)
    assert res_src.schema_valid is False
    assert "DYN-01:UNTRACEABLE_OPENBLAS_TRACE_SOURCE" in res_src.schema_violations

    bundle_lib, _ = _make_clean_bundle()
    bundle_lib["runs"][0]["openblas_maps_status"] = mv.MAPS_OBSERVED_MATCH
    bundle_lib["runs"][0]["openblas_maps_match_count"] = 1
    bundle_lib["runs"][0]["matched_libraries"] = ["unknown"]
    res_lib = mv.validate_evidence_bundle(bundle_lib)
    assert res_lib.schema_valid is False
    assert "DYN-01:UNTRACEABLE_LIBRARY_IDENTITY" in res_lib.schema_violations


def test_negative_residual_child_unverified_pgid_and_watchdog_loss_rejected_fail_closed():
    # Residual child hidden inside an OK run -> schema + acceptance violation
    b_res, _ = _make_clean_bundle()
    b_res["runs"][3]["residual_children_count"] = 2
    r_res = mv.validate_evidence_bundle(b_res)
    assert r_res.schema_valid is False
    assert "DYN-04:RESIDUAL_CHILDREN_PRESENT:2" in r_res.acceptance_violations
    assert "DYN-04:RESIDUAL_CHILDREN_MUST_BE_UNKNOWN_ALERT" in r_res.schema_violations

    # Unverified PGID with delivered signal -> schema + acceptance violation
    b_pgid, _ = _make_clean_bundle()
    b_pgid["runs"][2]["pgid_ownership_verified"] = False
    b_pgid["runs"][2]["signal_actions"] = [{"signal_name": "SIGKILL", "pgid": 20002, "delivered": True}]
    r_pgid = mv.validate_evidence_bundle(b_pgid)
    assert r_pgid.schema_valid is False
    assert "DYN-03:PGID_OWNERSHIP_UNVERIFIED" in r_pgid.acceptance_violations
    assert "DYN-03:SIGNAL_DELIVERED_WITHOUT_OWNERSHIP" in r_pgid.schema_violations

    # Early watchdog loss masked as OK -> schema + acceptance violation
    b_wd, _ = _make_clean_bundle()
    b_wd["runs"][1]["watchdog_status"] = mv.WATCHDOG_DIED_EARLY
    r_wd = mv.validate_evidence_bundle(b_wd)
    assert r_wd.schema_valid is False
    assert "DYN-02:WATCHDOG_LOST_EARLY:DIED_EARLY" in r_wd.acceptance_violations
    assert "DYN-02:WATCHDOG_LOSS_MUST_BE_UNKNOWN_ALERT" in r_wd.schema_violations


def test_negative_wrong_sha256_hash_malformed_and_content_mismatch_rejected():
    bundle, raw_io = _make_clean_bundle()
    bundle["runs"][0]["stdout_sha256"] = "not-a-valid-sha256"
    res_bad_fmt = mv.validate_evidence_bundle(bundle)
    assert res_bad_fmt.schema_valid is False
    assert "DYN-01:INVALID_STDOUT_SHA256" in res_bad_fmt.schema_violations

    bundle2, raw_io2 = _make_clean_bundle()
    bundle2["runs"][0]["stderr_sha256"] = "0" * 64  # valid hex format, wrong digest for ""
    res_mismatch = mv.validate_evidence_bundle(bundle2, raw_io_by_run_id=raw_io2)
    assert res_mismatch.schema_valid is False
    assert "DYN-01:STDERR_SHA256_MISMATCH" in res_mismatch.schema_violations


@pytest.mark.parametrize(
    "tamper_key,tamper_val,expected_violation",
    [
        ("execution_mode", "REAL_PRIMARY", "FAKE_OR_UNVERIFIED_EXECUTION_MODE"),
        ("human_approval_granted", True, "FAKE_HUMAN_APPROVAL_IN_MOCK_BUNDLE"),
        ("human_approval_token", "forged-token-123", "FAKE_HUMAN_APPROVAL_IN_MOCK_BUNDLE"),
        ("openblas_runtime_resolution", "RESOLVED", "MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED"),
        ("claimed_runtime_resolution", "RESOLVED", "MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED"),
        ("real_runtime_resolved", True, "MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED"),
        ("stage1a_reused", True, "STAGE1A_REUSE_FORBIDDEN"),
        ("retry_policy", "RETRY_3", "INVALID_RETRY_POLICY_MUST_BE_NO_RETRY"),
    ],
)
def test_negative_fake_approval_or_resolved_claim_rejected_fail_closed(
    tamper_key, tamper_val, expected_violation
):
    bundle, _ = _make_clean_bundle()
    bundle[tamper_key] = tamper_val
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert expected_violation in res.schema_violations
    assert res.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res.real_runtime_resolved is False


# ---------------------------------------------------------------------------
# 6. REWORK Regression Tests: Contradictory RESOURCE_LIMIT & Raw IO Integrity
# ---------------------------------------------------------------------------


def test_128mib_worker_resource_limit_json_contract_with_exit_zero_is_consistent():
    telemetry_map = _make_clean_8_cell_telemetry()
    base = telemetry_map["DYN-07"]
    telemetry_map["DYN-07"] = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.15,
        exit_code=0,
        termination_signal=None,
        stdout_text=json.dumps({"status": "error", "kind": "resource_limit"}),
        stderr_text="",
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=(),
        residual_children_count=0,
    )
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("5" * 40))

    assert bundle["halted_early"] is False
    run7 = bundle["runs"][6]
    assert run7["classification"] == mv.CLASSIFICATION_RESOURCE_LIMIT
    assert run7["disposition"] == mv.DISPOSITION_RESOURCE_LIMIT
    assert run7["stdout_json_status"] == "error"
    assert run7["stdout_json_kind"] == "resource_limit"
    assert "WORKER_RESOURCE_LIMIT_JSON_OK" in run7["reason_codes"]
    assert bundle["validation"]["verdict"] == mv.VERDICT_SIMULATED_ACCEPTANCE_PASS
    assert bundle["validation"]["raw_io_verified"] is True
    assert bundle["openblas_runtime_resolution"] == "NOT_RESOLVED"
    assert bundle["real_runtime_resolved"] is False


def test_negative_contradictory_resource_limit_exit_zero_success_json_triggers_unknown_alert_and_halts():
    # Contradiction on 128 MiB cell: exit=0 + success JSON + stderr 'ENOMEM' must NEVER pass.
    telemetry_map = _make_clean_8_cell_telemetry()
    base = telemetry_map["DYN-07"]
    telemetry_map["DYN-07"] = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.2,
        exit_code=0,
        termination_signal=None,
        stdout_text=P2_OK_STDOUT,
        stderr_text="OSError: [Errno 12] ENOMEM during transient probe",
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=(),
        residual_children_count=0,
    )
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("6" * 40))

    assert bundle["halted_early"] is True
    assert bundle["skipped_run_ids"] == ["DYN-08"]
    run7 = bundle["runs"][6]
    assert run7["classification"] == mv.CLASSIFICATION_UNKNOWN
    assert run7["disposition"] == mv.DISPOSITION_UNKNOWN_ALERT
    assert run7["operator_alert"] is True
    assert run7["no_next_run"] is True
    assert "CONTRADICTORY_RESOURCE_LIMIT_EVIDENCE:SUCCESS_JSON_CONTRADICTS_RESOURCE_LIMIT" in run7["reason_codes"]
    assert bundle["validation"]["acceptance_logic_passed"] is False
    assert bundle["validation"]["verdict"] == mv.VERDICT_NOT_RESOLVED_FAIL_CLOSED
    assert bundle["openblas_runtime_resolution"] == "NOT_RESOLVED"
    assert bundle["real_runtime_resolved"] is False


@pytest.mark.parametrize(
    "exit_code,sig,stdout_text,stderr_text,expected_reason",
    [
        (0, None, "", "MemoryError: ENOMEM", "EXIT_ZERO_WITHOUT_RESOURCE_LIMIT_JSON"),
        (1, None, P2_OK_STDOUT, "MemoryError", "SUCCESS_JSON_CONTRADICTS_RESOURCE_LIMIT"),
        (0, None, P1_OK_STDOUT, "ENOMEM", "NON_RESOURCE_LIMIT_JSON_CONTRADICTS_RESOURCE_LIMIT"),
        (
            0,
            "SIGKILL",
            json.dumps({"status": "error", "kind": "resource_limit"}),
            "ENOMEM",
            "CONTRADICTORY_EXIT_ZERO_WITH_SIGNAL",
        ),
        (None, None, "", "ENOMEM", "MISSING_EXIT_CODE_AND_SIGNAL"),
        (
            0,
            None,
            json.dumps({"status": "ok", "kind": "resource_limit"}),
            "",
            "SUCCESS_JSON_CONTRADICTS_RESOURCE_LIMIT",
        ),
    ],
)
def test_negative_contradictory_resource_limit_variants_classify_unknown_alert(
    exit_code, sig, stdout_text, stderr_text, expected_reason
):
    cell = mv.CANONICAL_CELLS_BY_ID["DYN-07"]
    base = _make_ok_telemetry(cell, pid=41001)
    tel = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.18,
        exit_code=exit_code,
        termination_signal=sig,
        stdout_text=stdout_text,
        stderr_text=stderr_text,
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=(),
        residual_children_count=0,
    )
    backend = mv.ScriptedFakeBackend({"DYN-07": tel})
    record = mv.evaluate_simulated_run(cell, tel, backend)
    assert record["classification"] == mv.CLASSIFICATION_UNKNOWN
    assert record["disposition"] == mv.DISPOSITION_UNKNOWN_ALERT
    assert record["operator_alert"] is True
    assert record["no_next_run"] is True
    assert f"CONTRADICTORY_RESOURCE_LIMIT_EVIDENCE:{expected_reason}" in record["reason_codes"]


def test_negative_validator_rejects_contradictory_resource_limit_exit_status_signal():
    # A. Forged RESOURCE_LIMIT over an OK exit=0 + status="ok" run
    b_ok, _ = _make_clean_bundle()
    b_ok["runs"][6]["classification"] = mv.CLASSIFICATION_RESOURCE_LIMIT
    b_ok["runs"][6]["disposition"] = mv.DISPOSITION_RESOURCE_LIMIT
    r_ok = mv.validate_evidence_bundle(b_ok)
    assert r_ok.schema_valid is False
    assert r_ok.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-07:RESOURCE_LIMIT_WITH_SUCCESS_JSON_STATUS" in r_ok.schema_violations
    assert "DYN-07:RESOURCE_LIMIT_EXIT_ZERO_CONTRADICTION" in r_ok.schema_violations

    # B. Forged RESOURCE_LIMIT with exit=0 and no resource_limit JSON contract
    b_empty, _ = _make_clean_bundle()
    b_empty["runs"][6]["classification"] = mv.CLASSIFICATION_RESOURCE_LIMIT
    b_empty["runs"][6]["disposition"] = mv.DISPOSITION_RESOURCE_LIMIT
    b_empty["runs"][6]["exit_code"] = 0
    b_empty["runs"][6]["signal"] = None
    b_empty["runs"][6]["stdout_json_status"] = None
    b_empty["runs"][6]["stdout_json_kind"] = None
    r_empty = mv.validate_evidence_bundle(b_empty)
    assert r_empty.schema_valid is False
    assert r_empty.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-07:RESOURCE_LIMIT_EXIT_ZERO_CONTRADICTION" in r_empty.schema_violations

    # C. Forged RESOURCE_LIMIT with exit=0 AND signal present
    b_sig, _ = _make_clean_bundle()
    b_sig["runs"][6]["classification"] = mv.CLASSIFICATION_RESOURCE_LIMIT
    b_sig["runs"][6]["disposition"] = mv.DISPOSITION_RESOURCE_LIMIT
    b_sig["runs"][6]["exit_code"] = 0
    b_sig["runs"][6]["signal"] = "SIGABRT"
    b_sig["runs"][6]["stdout_json_status"] = "error"
    b_sig["runs"][6]["stdout_json_kind"] = "resource_limit"
    r_sig = mv.validate_evidence_bundle(b_sig)
    assert r_sig.schema_valid is False
    assert r_sig.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-07:CONTRADICTORY_EXIT_ZERO_WITH_SIGNAL" in r_sig.schema_violations

    # D. Forged RESOURCE_LIMIT with neither exit_code nor signal
    b_none, _ = _make_clean_bundle()
    b_none["runs"][6]["classification"] = mv.CLASSIFICATION_RESOURCE_LIMIT
    b_none["runs"][6]["disposition"] = mv.DISPOSITION_RESOURCE_LIMIT
    b_none["runs"][6]["exit_code"] = None
    b_none["runs"][6]["signal"] = None
    b_none["runs"][6]["stdout_json_status"] = None
    b_none["runs"][6]["stdout_json_kind"] = None
    r_none = mv.validate_evidence_bundle(b_none)
    assert r_none.schema_valid is False
    assert r_none.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-07:RESOURCE_LIMIT_MISSING_EXIT_AND_SIGNAL" in r_none.schema_violations

    # E. Forged RESOURCE_LIMIT with raw_io proving success JSON + ENOMEM
    b_raw, raw_io = _make_clean_bundle()
    b_raw["runs"][6]["classification"] = mv.CLASSIFICATION_RESOURCE_LIMIT
    b_raw["runs"][6]["disposition"] = mv.DISPOSITION_RESOURCE_LIMIT
    b_raw["runs"][6]["exit_code"] = 1
    b_raw["runs"][6]["stdout_json_status"] = None
    b_raw["runs"][6]["stdout_json_kind"] = None
    raw_io["DYN-07"] = (P2_OK_STDOUT, "ENOMEM")
    b_raw["runs"][6]["stdout_sha256"] = mv.sha256_text(P2_OK_STDOUT)
    b_raw["runs"][6]["stderr_sha256"] = mv.sha256_text("ENOMEM")
    r_raw = mv.validate_evidence_bundle(b_raw, raw_io_by_run_id=raw_io)
    assert r_raw.schema_valid is False
    assert r_raw.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert r_raw.raw_io_verified is False
    assert (
        "DYN-07:RAW_IO_CONTRADICTS_RESOURCE_LIMIT:SUCCESS_JSON_CONTRADICTS_RESOURCE_LIMIT"
        in r_raw.schema_violations
    )


def test_negative_raw_io_missing_single_or_all_runs_rejected_fail_closed():
    bundle, raw_io = _make_clean_bundle()

    # Missing a single run's raw IO must NOT be silently skipped.
    partial_raw_io = dict(raw_io)
    del partial_raw_io["DYN-08"]
    res_partial = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=partial_raw_io)
    assert res_partial.schema_valid is False
    assert res_partial.acceptance_logic_passed is False
    assert res_partial.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert res_partial.raw_io_verified is False
    assert "DYN-08:MISSING_RAW_IO_PAIR" in res_partial.schema_violations

    # Empty raw_io mapping must reject all 8 runs.
    res_empty = mv.validate_evidence_bundle(bundle, raw_io_by_run_id={})
    assert res_empty.schema_valid is False
    assert res_empty.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert res_empty.raw_io_verified is False
    for rid in mv.CANONICAL_CELLS_BY_ID:
        assert f"{rid}:MISSING_RAW_IO_PAIR" in res_empty.schema_violations


@pytest.mark.parametrize(
    "bad_mapping",
    ["not-a-mapping", ["DYN-01"], 123],
)
def test_negative_raw_io_invalid_mapping_type_rejected_fail_closed(bad_mapping):
    bundle, _ = _make_clean_bundle()
    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=bad_mapping)
    assert res.schema_valid is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert res.raw_io_verified is False
    assert "INVALID_RAW_IO_MAPPING_TYPE" in res.schema_violations


@pytest.mark.parametrize(
    "bad_pair",
    [
        None,
        "ab",  # 2-char str must NOT unpack as (stdout, stderr)
        ("only_one",),
        ("out", "err", "extra"),
        ("out", b"bytes_err"),
        (123, "err"),
        {"stdout": "", "stderr": ""},
    ],
)
def test_negative_raw_io_invalid_pair_type_rejected_fail_closed(bad_pair):
    bundle, raw_io = _make_clean_bundle()
    bad_raw_io = dict(raw_io)
    bad_raw_io["DYN-03"] = bad_pair  # type: ignore[assignment]
    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=bad_raw_io)
    assert res.schema_valid is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert res.raw_io_verified is False
    assert "DYN-03:INVALID_RAW_IO_PAIR_TYPE" in res.schema_violations


def test_omitted_raw_io_marks_raw_io_verified_false_and_never_resolves_runtime():
    bundle, raw_io = _make_clean_bundle()
    res_no_raw = mv.validate_evidence_bundle(bundle)
    assert res_no_raw.schema_valid is True
    assert res_no_raw.acceptance_logic_passed is True
    assert res_no_raw.verdict == mv.VERDICT_SIMULATED_ACCEPTANCE_PASS
    assert res_no_raw.raw_io_verified is False
    assert res_no_raw.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res_no_raw.real_runtime_resolved is False

    res_with_raw = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io)
    assert res_with_raw.schema_valid is True
    assert res_with_raw.acceptance_logic_passed is True
    assert res_with_raw.verdict == mv.VERDICT_SIMULATED_ACCEPTANCE_PASS
    assert res_with_raw.raw_io_verified is True
    assert res_with_raw.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res_with_raw.real_runtime_resolved is False


# ---------------------------------------------------------------------------
# 7. B1 / B2 / B3 Closure Regression Tests (Pure / MOCK_ONLY)
# ---------------------------------------------------------------------------


def test_b1_p2_request_envelope_matches_http_worker_canonical_schema():
    spec = mv.get_p2_cpsat_minimal_problem_spec()
    ok, reason = mv.validate_p2_request_envelope(spec)
    assert ok is True
    assert reason == "P2_REQUEST_ENVELOPE_OK"
    assert spec["kind"] == "solve"
    assert spec["solver"] == "cp_sat"
    assert spec["cp_sat"]["time_limit"] == 2.0
    problem = spec["problem"]
    assert problem["problem_type"] == "constrained_resource_allocation"
    assert problem["tasks"] == ["T1", "T2"]
    assert problem["resources"] == ["R1", "R2"]
    assert problem["capacities"] == {"R1": 1, "R2": 1}
    assert problem["cost_matrix"] == {"T1": {"R1": 1.0, "R2": 5.0}, "T2": {"R1": 4.0, "R2": 2.0}}
    assert problem["drop_enabled"] is False

    # Mutated/invalid envelope must fail closed
    bad_spec = copy.deepcopy(spec)
    bad_spec["problem"]["drop_enabled"] = True
    ok_bad, reason_bad = mv.validate_p2_request_envelope(bad_spec)
    assert ok_bad is False
    assert reason_bad == "P2_SPEC_DROP_MUST_BE_FALSE"


@pytest.mark.parametrize(
    "bad_p2_stdout,expected_reason",
    [
        (
            json.dumps({"status": "ok", "validation_status": "VALID"}),
            "P2_EXPECTED_NESTED_RESULT_OBJECT",
        ),
        (
            json.dumps({"status": "ok", "result": {"validation_status": "INVALID"}}),
            "P2_EXPECTED_NESTED_RESULT_VALID",
        ),
        (
            json.dumps({"status": "ok", "result": {"validation_status": "VALID", "is_feasible": False}}),
            "P2_RESULT_NOT_FEASIBLE",
        ),
        (
            json.dumps(
                {
                    "status": "ok",
                    "result": {
                        "validation_status": "VALID",
                        "objective_integrity_status": "MISMATCH",
                    },
                }
            ),
            "P2_RESULT_OBJECTIVE_INTEGRITY_MISMATCH",
        ),
        (
            json.dumps({"status": "error", "result": {"validation_status": "VALID"}}),
            "P2_EXPECTED_STATUS_OK",
        ),
    ],
)
def test_b1_p2_stdout_rejects_flat_legacy_and_contradictory_nested_payloads(
    bad_p2_stdout, expected_reason
):
    ok, reason = mv.validate_target_stdout_json(mv.TARGET_P2, bad_p2_stdout)
    assert ok is False
    assert reason == expected_reason


@pytest.mark.parametrize(
    "stderr_msg,exit_code",
    [
        ("cannot allocate memory for thread-local data: ABORT", 127),
        ("Fatal Python error: init_interp_main: out of memory", 1),
        ("terminate called after throwing an instance of 'std::bad_alloc'", 134),
        ("ImportError: libfoo.so: failed to map segment from shared object", 1),
    ],
)
def test_b1_case_insensitive_resource_limit_markers_aligned_with_http_execution(
    stderr_msg, exit_code
):
    cell = mv.CANONICAL_CELLS_BY_ID["DYN-07"]
    base = _make_ok_telemetry(cell, pid=51001)
    tel = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.11,
        exit_code=exit_code,
        stdout_text="",
        stderr_text=stderr_msg,
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=(),
        residual_children_count=0,
    )
    record = mv.evaluate_simulated_run(cell, tel, mv.ScriptedFakeBackend({"DYN-07": tel}))
    assert record["classification"] == mv.CLASSIFICATION_RESOURCE_LIMIT
    assert record["disposition"] == mv.DISPOSITION_RESOURCE_LIMIT


@pytest.mark.parametrize(
    "benign_warning",
    [
        "WARNING: transient probe mentioned ENOMEM in comment",
        "UserWarning: documentation references MemoryError under low RAM",
        "INFO: skipping out of memory simulation branch",
        "DEBUG: checking std::bad_alloc handler registration",
    ],
)
def test_b1_benign_warning_lines_do_not_produce_false_positive_resource_limit(benign_warning):
    assert mv.has_explicit_resource_limit_evidence("", benign_warning) is False
    cell = mv.CANONICAL_CELLS_BY_ID["DYN-07"]
    base = _make_ok_telemetry(cell, pid=51002)
    tel = mv.FakeRunTelemetry(
        spawn_stat=base.spawn_stat,
        pre_signal_stat=base.pre_signal_stat,
        wall_seconds=0.14,
        exit_code=1,
        stdout_text="",
        stderr_text=benign_warning,
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=(),
        residual_children_count=0,
    )
    record = mv.evaluate_simulated_run(cell, tel, mv.ScriptedFakeBackend({"DYN-07": tel}))
    assert record["classification"] == mv.CLASSIFICATION_UNKNOWN
    assert record["operator_alert"] is True
    assert record["no_next_run"] is True


def test_b2_ld_debug_trace_bundle_checks_pid_suffix_child_pids_truncation_and_completeness():
    # 1. Clean worker trace with calling fini: -> OBSERVED_ZERO
    clean = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": (
                "     20001:\tfind library=libc.so.6 [0]; searching\n"
                "     20001:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "     20001:\ttransferring control: /usr/bin/python3\n"
                "     20001:\tcalling fini: /usr/bin/python3 [0]\n"
            )
        },
    )
    assert clean["openblas_maps_status"] == mv.MAPS_OBSERVED_ZERO
    assert clean["openblas_maps_match_count"] == 0
    assert clean["openblas_trace_complete"] is True
    assert clean["completeness_event"] == mv.LD_DEBUG_COMPLETENESS_EVENT_NORMAL

    # 2. Clean worker + child PID that loads OpenBLAS -> OBSERVED_MATCH
    child_match = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": "20001:\tcalling init: libc.so.6\n20001:\tcalling fini: python3\n",
            "ld_debug.log.20002": (
                "20002:\tfind library=libscipy_openblas64_-56d6093b.so [0]\n"
                "20002:\tcalling fini: python3\n"
            ),
        },
    )
    assert child_match["openblas_maps_status"] == mv.MAPS_OBSERVED_MATCH
    assert child_match["openblas_maps_match_count"] == 1
    assert "libscipy_openblas64_-56d6093b.so" in child_match["matched_libraries"]

    # 3. Missing calling fini: on normal run -> NOT_OBSERVED (never 0)
    no_fini = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {"ld_debug.log.20001": "20001:\ttransferring control: /usr/bin/python3\n"},
        allow_early_enomem_completion=False,
    )
    assert no_fini["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert no_fini["openblas_maps_match_count"] is None
    assert no_fini["openblas_trace_complete"] is False

    # 4. Oversized or truncated trace -> NOT_OBSERVED
    oversized = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {"ld_debug.log.20001": "20001:\tcalling fini: python3\n" + ("x" * 200)},
        max_bytes=64,
    )
    assert oversized["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert oversized["openblas_maps_match_count"] is None
    assert oversized["trace_truncated"] is True

    # 5. Early 128 MiB ENOMEM with binder init + failed to map segment (untruncated) -> OBSERVED_ZERO
    early_ok = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": (
                "20001:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "20001:\tfile=libortools.so.9; failed to map segment from shared object\n"
            )
        },
        allow_early_enomem_completion=True,
    )
    assert early_ok["openblas_maps_status"] == mv.MAPS_OBSERVED_ZERO
    assert early_ok["openblas_trace_complete"] is True
    assert early_ok["completeness_event"] == mv.LD_DEBUG_COMPLETENESS_EVENT_EARLY_ENOMEM

    # 6. Missing worker.<pid> file -> NOT_OBSERVED
    missing_worker = mv.evaluate_ld_debug_trace_bundle(20001, {"ld_debug.log": "calling fini:\n"})
    assert missing_worker["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert missing_worker["openblas_maps_match_count"] is None


def test_b3_parse_proc_stat_line_handles_spaces_and_parentheses_in_comm():
    # Field 1=pid, 2=(comm), 3=state, 4=ppid, 5=pgid, ..., 22=starttime
    fields_after_comm = ["S", "1000", "24567"] + ["0"] * 16 + ["987654321", "0"]
    stat_line = f"24567 (python3 (qit worker)) {' '.join(fields_after_comm)}"
    sample = mv.parse_proc_stat_line(stat_line)
    assert sample.read_ok is True
    assert sample.pid == 24567
    assert sample.pgid == 24567
    assert sample.starttime_ticks == 987654321

    bad = mv.parse_proc_stat_line("malformed-stat-line")
    assert bad.read_ok is False


@pytest.mark.parametrize(
    "missing_flag,expected_reason",
    [
        ("pdeathsig_configured", "PDEATHSIG_NOT_CONFIGURED"),
        ("proc_stat_read_before_reap", "PROC_STAT_READ_AFTER_REAP_UNSAFE"),
    ],
)
def test_b3_missing_pdeathsig_or_post_reap_proc_stat_fails_closed(missing_flag, expected_reason):
    telemetry_map = _make_clean_8_cell_telemetry()
    base = telemetry_map["DYN-01"]
    kwargs = {
        "spawn_stat": base.spawn_stat,
        "pre_signal_stat": base.pre_signal_stat,
        "wall_seconds": 0.2,
        "exit_code": 1,
        "stdout_text": P1_OK_STDOUT,
        missing_flag: False,
    }
    telemetry_map["DYN-01"] = mv.FakeRunTelemetry(**kwargs)
    backend = mv.ScriptedFakeBackend(telemetry_map)
    bundle = mv.run_mock_validation_session(backend, environment=mv.build_default_mock_environment("7" * 40))

    assert bundle["halted_early"] is True
    assert backend.executed_run_ids == ["DYN-01"]
    run1 = bundle["runs"][0]
    assert run1["classification"] == mv.CLASSIFICATION_UNKNOWN
    assert run1["operator_alert"] is True
    assert run1["no_next_run"] is True
    assert expected_reason in run1["reason_codes"]


def test_b3_bounded_stderr_tail_redacts_paths_usernames_and_secrets_and_validator_blocks_leaks():
    raw_stderr = (
        "Traceback (most recent call last):\n"
        '  File "/home/alice/QIT/qit_solver/http_worker.py", line 10\n'
        '  File "/Users/bob/project/run.py", line 2\n'
        "  Path C:\\Users\\carol\\secret\\file.txt\n"
        "  Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.supersecretpayload\n"
        "  OPENAI_API_KEY=sk-testSecretKey1234567890\n"
        "  GH_TOKEN=ghp_1234567890abcdef123456\n"
        "  password=mySuperSecretPassword123 username=alice\n"
    )
    redacted = mv.bounded_stderr_tail(raw_stderr)
    assert len(redacted.encode("utf-8")) <= mv.STDERR_TAIL_MAX_BYTES
    assert "/home/alice" not in redacted
    assert "/Users/bob" not in redacted
    assert "C:\\Users\\carol" not in redacted
    assert "supersecretpayload" not in redacted
    assert "sk-testSecretKey1234567890" not in redacted
    assert "ghp_1234567890abcdef123456" not in redacted
    assert "mySuperSecretPassword123" not in redacted
    assert "username=alice" not in redacted
    assert "<REDACTED_USER>" in redacted
    assert "<REDACTED_TOKEN>" in redacted
    assert "<REDACTED_SECRET>" in redacted
    assert "<REDACTED>" in redacted
    assert mv.has_unredacted_sensitive_data(redacted) is False

    # Validator MUST reject unredacted sensitive data if tampered into stderr_tail_redacted
    bundle, _ = _make_clean_bundle()
    bundle["runs"][0]["stderr_tail_redacted"] = 'File "/home/alice/QIT/worker.py", token=ghp_1234567890abcdef'
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-01:STDERR_TAIL_UNREDACTED_SENSITIVE_DATA" in res.schema_violations


# ---------------------------------------------------------------------------
# 8. PR #279 REWORK Negative Tests: Child Trace Completeness & Mandatory B3 Provenance
# ---------------------------------------------------------------------------


def test_b2_negative_worker_early_enomem_cannot_mask_incomplete_child_trace():
    # Worker has early ENOMEM binder evidence, but child trace lacks `calling fini:`
    # and lacks its own independent ENOMEM evidence (with zero OpenBLAS lines).
    # Must fail closed to NOT_OBSERVED — NEVER OBSERVED_ZERO.
    res = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": (
                "20001:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "20001:\tfile=libortools.so.9; failed to map segment from shared object\n"
            ),
            "ld_debug.log.20002": (
                "20002:\tfind library=libc.so.6 [0]; searching\n"
                "20002:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
            ),
        },
        allow_early_enomem_completion=True,
    )
    assert res["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert res["openblas_maps_status"] != mv.MAPS_OBSERVED_ZERO
    assert res["openblas_maps_match_count"] is None
    assert res["matched_libraries"] is None
    assert res["openblas_trace_complete"] is False
    assert res["completeness_event"] is None

    # Worker has normal `calling fini:`, but child trace is still incomplete -> NOT_OBSERVED
    # even when allow_early_enomem_completion=True.
    res_worker_fini_child_incomplete = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": (
                "20001:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "20001:\tcalling fini: /usr/bin/python3 [0]\n"
            ),
            "ld_debug.log.20002": "20002:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n",
        },
        allow_early_enomem_completion=True,
    )
    assert res_worker_fini_child_incomplete["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert res_worker_fini_child_incomplete["openblas_maps_match_count"] is None
    assert res_worker_fini_child_incomplete["openblas_trace_complete"] is False

    # Control: when child ALSO has independent objective completeness (`calling fini:` or
    # its own binder ENOMEM), early ENOMEM completion succeeds cleanly as OBSERVED_ZERO.
    res_child_fini = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": (
                "20001:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "20001:\tfile=libortools.so.9; failed to map segment from shared object\n"
            ),
            "ld_debug.log.20002": (
                "20002:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "20002:\tcalling fini: /usr/bin/python3 [0]\n"
            ),
        },
        allow_early_enomem_completion=True,
    )
    assert res_child_fini["openblas_maps_status"] == mv.MAPS_OBSERVED_ZERO
    assert res_child_fini["openblas_maps_match_count"] == 0
    assert res_child_fini["openblas_trace_complete"] is True
    assert res_child_fini["completeness_event"] == mv.LD_DEBUG_COMPLETENESS_EVENT_EARLY_ENOMEM


@pytest.mark.parametrize(
    "deleted_key,expected_schema_violation,expected_acceptance_violation",
    [
        (
            "pdeathsig_configured",
            "DYN-01:MISSING_PDEATHSIG_CONFIGURED",
            "DYN-01:PDEATHSIG_NOT_CONFIGURED",
        ),
        (
            "proc_stat_read_before_reap",
            "DYN-01:MISSING_PROC_STAT_READ_BEFORE_REAP",
            "DYN-01:PROC_STAT_READ_AFTER_REAP_UNSAFE",
        ),
    ],
)
def test_b3_negative_deleted_mandatory_provenance_field_rejected_fail_closed(
    deleted_key, expected_schema_violation, expected_acceptance_violation
):
    bundle, raw_io = _make_clean_bundle()
    del bundle["runs"][0][deleted_key]

    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io)
    assert res.schema_valid is False
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert expected_schema_violation in res.schema_violations
    assert expected_acceptance_violation in res.acceptance_violations
    assert res.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res.real_runtime_resolved is False


def test_b3_negative_legacy_bundle_missing_both_provenance_keys_in_all_cells_rejected_fail_closed():
    bundle, raw_io = _make_clean_bundle()
    for run in bundle["runs"]:
        del run["pdeathsig_configured"]
        del run["proc_stat_read_before_reap"]

    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io)
    assert res.schema_valid is False
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    for rid in mv.CANONICAL_CELLS_BY_ID:
        assert f"{rid}:MISSING_PDEATHSIG_CONFIGURED" in res.schema_violations
        assert f"{rid}:MISSING_PROC_STAT_READ_BEFORE_REAP" in res.schema_violations


@pytest.mark.parametrize(
    "field_name,bad_value,expected_schema_violation",
    [
        ("pdeathsig_configured", None, "DYN-02:INVALID_PDEATHSIG_CONFIGURED_TYPE"),
        ("pdeathsig_configured", "true", "DYN-02:INVALID_PDEATHSIG_CONFIGURED_TYPE"),
        ("pdeathsig_configured", 1, "DYN-02:INVALID_PDEATHSIG_CONFIGURED_TYPE"),
        ("pdeathsig_configured", False, "DYN-02:PDEATHSIG_MISSING_MUST_BE_UNKNOWN_ALERT"),
        ("proc_stat_read_before_reap", None, "DYN-02:INVALID_PROC_STAT_READ_BEFORE_REAP_TYPE"),
        ("proc_stat_read_before_reap", "true", "DYN-02:INVALID_PROC_STAT_READ_BEFORE_REAP_TYPE"),
        ("proc_stat_read_before_reap", 1, "DYN-02:INVALID_PROC_STAT_READ_BEFORE_REAP_TYPE"),
        ("proc_stat_read_before_reap", False, "DYN-02:PROC_STAT_REAP_RACE_MUST_BE_UNKNOWN_ALERT"),
    ],
)
def test_b3_negative_invalid_type_or_masked_false_provenance_fields_rejected_fail_closed(
    field_name, bad_value, expected_schema_violation
):
    bundle, _ = _make_clean_bundle()
    bundle["runs"][1][field_name] = bad_value
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert expected_schema_violation in res.schema_violations


# ---------------------------------------------------------------------------
# 9. Audit #7086943899 / Rework #7101319759: B2 Unexpected Filenames & B3 Schema/Redaction
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "unexpected_name",
    [
        "ld_debug.log",
        "ld_debug.log.",
        "ld_debug.log.abc",
        "ld_debug.log.20002.tmp",
        "ld_debug.log.0",
        "ld_debug.log.01",
        "ld_debug.log_extra",
    ],
)
def test_b2_negative_unexpected_ld_debug_filename_or_non_numeric_suffix_fails_closed(unexpected_name):
    res = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": (
                "20001:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "20001:\tcalling fini: /usr/bin/python3 [0]\n"
            ),
            unexpected_name: "20002:\tfind library=libscipy_openblas64_.so [0]\n",
        },
    )
    assert res["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert res["openblas_maps_status"] != mv.MAPS_OBSERVED_ZERO
    assert res["openblas_maps_match_count"] is None
    assert res["matched_libraries"] is None
    assert res["openblas_trace_complete"] is False
    assert res["completeness_event"] is None
    assert unexpected_name in res["unexpected_trace_files"]


def test_b2_cumulative_16mib_ceiling_applies_across_worker_and_child_pid_files():
    worker_content = "20001:\tcalling fini: python3\n" + ("a" * 20)
    child_content = "20002:\tcalling fini: python3\n" + ("b" * 20)
    assert len(worker_content.encode("utf-8")) <= 64
    assert len(child_content.encode("utf-8")) <= 64
    assert len(worker_content.encode("utf-8")) + len(child_content.encode("utf-8")) > 64

    res = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": worker_content,
            "ld_debug.log.20002": child_content,
        },
        max_bytes=64,
    )
    assert res["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED
    assert res["openblas_maps_match_count"] is None
    assert res["matched_libraries"] is None
    assert res["openblas_trace_complete"] is False
    assert res["trace_truncated"] is True


def test_b2_early_enomem_succeeds_only_when_both_worker_and_child_have_independent_enomem():
    res = mv.evaluate_ld_debug_trace_bundle(
        20001,
        {
            "ld_debug.log.20001": (
                "20001:\tcalling init: /lib/x86_64-linux-gnu/libc.so.6\n"
                "20001:\tfile=libortools.so.9; failed to map segment from shared object\n"
            ),
            "ld_debug.log.20002": (
                "20002:\tfind library=libc.so.6 [0]; searching\n"
                "20002:\tcannot allocate memory\n"
            ),
        },
        allow_early_enomem_completion=True,
    )
    assert res["openblas_maps_status"] == mv.MAPS_OBSERVED_ZERO
    assert res["openblas_maps_match_count"] == 0
    assert res["openblas_trace_complete"] is True
    assert res["completeness_event"] == mv.LD_DEBUG_COMPLETENESS_EVENT_EARLY_ENOMEM
    assert res["unexpected_trace_files"] == []


def test_b3_positive_malloc_arena_max_int_2_present_in_all_clean_cells():
    bundle, raw_io = _make_clean_bundle()
    assert len(bundle["runs"]) == 8
    for run in bundle["runs"]:
        assert type(run["malloc_arena_max"]) is int
        assert run["malloc_arena_max"] == 2
    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io)
    assert res.schema_valid is True
    assert res.acceptance_logic_passed is True
    assert res.verdict == mv.VERDICT_SIMULATED_ACCEPTANCE_PASS
    assert res.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res.real_runtime_resolved is False


def test_b3_negative_missing_malloc_arena_max_rejected_fail_closed():
    bundle, raw_io = _make_clean_bundle()
    del bundle["runs"][0]["malloc_arena_max"]
    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io)
    assert res.schema_valid is False
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-01:MISSING_MALLOC_ARENA_MAX" in res.schema_violations
    assert res.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res.real_runtime_resolved is False

    # Missing in all DYN-01..08 cells -> every cell flagged
    bundle_all, raw_io_all = _make_clean_bundle()
    for run in bundle_all["runs"]:
        del run["malloc_arena_max"]
    res_all = mv.validate_evidence_bundle(bundle_all, raw_io_by_run_id=raw_io_all)
    assert res_all.schema_valid is False
    assert res_all.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    for rid in mv.CANONICAL_CELLS_BY_ID:
        assert f"{rid}:MISSING_MALLOC_ARENA_MAX" in res_all.schema_violations


@pytest.mark.parametrize("bad_value", [None, True, False, 0, 1, 3, "2", 2.0])
def test_b3_negative_invalid_malloc_arena_max_values_rejected_fail_closed(bad_value):
    bundle, raw_io = _make_clean_bundle()
    bundle["runs"][2]["malloc_arena_max"] = bad_value
    res = mv.validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io)
    assert res.schema_valid is False
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-03:INVALID_MALLOC_ARENA_MAX" in res.schema_violations
    assert res.openblas_runtime_resolution == "NOT_RESOLVED"
    assert res.real_runtime_resolved is False


def test_b3_positive_redacted_root_path_and_user_username_accepted():
    raw = (
        'File "/root/.ssh/id_rsa", line 1\n'
        "context user=alice username=bob user: carol username=\"dave\"\n"
    )
    redacted = mv.bounded_stderr_tail(raw)
    assert "/root/.ssh/id_rsa" not in redacted
    assert "alice" not in redacted
    assert "bob" not in redacted
    assert "carol" not in redacted
    assert "dave" not in redacted
    assert "/root/<REDACTED_PATH>" in redacted
    assert "user=<REDACTED>" in redacted
    assert "username=<REDACTED>" in redacted
    assert mv.has_unredacted_sensitive_data(redacted) is False

    bundle, _ = _make_clean_bundle()
    bundle["runs"][0]["stderr_tail_redacted"] = redacted
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is True
    assert res.verdict == mv.VERDICT_SIMULATED_ACCEPTANCE_PASS


@pytest.mark.parametrize(
    "unredacted_tail",
    [
        'File "/root/.ssh/id_rsa", line 1',
        "path=/root/private/key.pem",
        "auth failed for user=alice",
        "auth failed for username=bob",
        "context user: carol",
        'context username="dave"',
        "USER=admin",
        "USERNAME=root_operator",
    ],
)
def test_b3_negative_unredacted_root_path_or_user_username_rejected_fail_closed(unredacted_tail):
    assert mv.has_unredacted_sensitive_data(unredacted_tail) is True
    bundle, _ = _make_clean_bundle()
    bundle["runs"][0]["stderr_tail_redacted"] = unredacted_tail
    res = mv.validate_evidence_bundle(bundle)
    assert res.schema_valid is False
    assert res.acceptance_logic_passed is False
    assert res.verdict == mv.VERDICT_REJECTED_FAIL_CLOSED
    assert "DYN-01:STDERR_TAIL_UNREDACTED_SENSITIVE_DATA" in res.schema_violations
