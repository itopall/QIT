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
P2_OK_STDOUT = json.dumps({"status": "ok", "validation_status": "VALID", "solver": "cp_sat", "objective": 3.0})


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
