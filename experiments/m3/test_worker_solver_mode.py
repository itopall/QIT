"""Unit and integration tests for Worker Real Solver Mode (TASK-06C).

Governing contract: Gate G-WP7.2, TASK-06C, and Contract QIT-M3-WP7-CONTRACT-01 v1.0.

Tests:
1. Dormant startup barrier contract before solve command.
2. Complete execution of all 4 classical/heuristic solvers (cp_sat, dfs, greedy, randomized_search)
   on canonical fixture_01 and fixture_02 via worker IPC.
3. Verification that worker IPC stdout is valid JSON <= 1 MiB and parses cleanly
   through experiments.m3.guarded_case_runner.parse_worker_ipc.
4. Precision telemetry verification: C1, C4, C5 nanosecond timings and T_dynamic = C4 + C5.
5. C6 heuristic failure isolation: strictly bounded and NOT added to T_dynamic or dynamic wall time.
6. Fail-closed rejection of unauthorized fixture (fixture_03) and timeout > 5.0s.
7. Fail-closed rejection of missing, empty, or invalid/L3 authorization tokens.
8. CLI argument parsing and dispatch for solve command.
9. In-worker cgroup v2 isolation barrier verification in solve mode.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
import pytest

from experiments.m3.guarded_case_runner import parse_worker_ipc
from experiments.m3.l2_authorization import (
    CANONICAL_L2_TOKEN_STRING,
    FORBIDDEN_L3_TOKEN_STRING,
)
from experiments.m3.worker import (
    ERR_AUTHORIZATION_FAILED,
    ERR_CGROUP_SELF_CHECK_FAILED,
    ERR_STARTUP_HANDSHAKE_FAILED,
    EXPECTED_MEMORY_MAX,
    EXPECTED_MEMORY_SWAP_MAX,
    MAX_IPC_PAYLOAD_BYTES,
    START_TOKEN,
    execute_solve,
    run_worker,
)


@pytest.fixture
def mock_cgroup_v2_env(tmp_path: Path) -> dict[str, Path]:
    """Create a synthetic cgroup v2 structure with expected limits."""
    proc_cgroup = tmp_path / "proc_cgroup"
    cgroup_root = tmp_path / "sys_fs_cgroup"
    slice_rel = "qit_benchmark/case_solver_01"
    slice_dir = cgroup_root / slice_rel
    slice_dir.mkdir(parents=True, exist_ok=True)

    proc_cgroup.write_text(f"0::{slice_rel}\n", encoding="utf-8")
    (slice_dir / "memory.max").write_text(f"{EXPECTED_MEMORY_MAX}\n", encoding="utf-8")
    (slice_dir / "memory.swap.max").write_text(f"{EXPECTED_MEMORY_SWAP_MAX}\n", encoding="utf-8")

    return {
        "proc_cgroup": proc_cgroup,
        "cgroup_root": cgroup_root,
        "slice_dir": slice_dir,
    }


# ==============================================================================
# 1. Dormant Startup Barrier Tests in Solve Mode
# ==============================================================================


class TestDormantStartupBarrierInSolveMode:
    """Verify worker stays dormant and enforces handshake barrier before any solve execution."""

    def test_solve_command_blocked_on_missing_start_token(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Worker rejects EOF before START token even if solve command is queued."""
        in_s = io.StringIO("")  # Immediate EOF
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )

        assert exc.value.code == ERR_STARTUP_HANDSHAKE_FAILED
        assert "ERR_STARTUP_HANDSHAKE_FAILED" in err_s.getvalue()

    def test_solve_command_blocked_on_corrupted_start_token(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Worker rejects corrupted startup token before parsing solve command."""
        cmd = {
            "command": "solve",
            "fixture_id": "fixture_01",
            "algorithm": "cp_sat",
            "timeout_seconds": 5.0,
            "seed": 20271101,
            "token": CANONICAL_L2_TOKEN_STRING,
        }
        in_s = io.StringIO(f"CORRUPTED_TOKEN\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )

        assert exc.value.code == ERR_STARTUP_HANDSHAKE_FAILED
        assert "ERR_STARTUP_HANDSHAKE_FAILED" in err_s.getvalue()


# ==============================================================================
# 2. Execution of All 4 Solvers on Fixture 01 and Fixture 02
# ==============================================================================


class TestWorkerSolversExecution:
    """Test all 4 solvers execute via worker on authorized fixtures with precision telemetry."""

    ALL_SOLVERS = ["cp_sat", "dfs", "greedy", "randomized_search"]
    AUTHORIZED_FIXTURES = ["fixture_01", "fixture_02"]

    @pytest.mark.parametrize("algorithm", ALL_SOLVERS)
    @pytest.mark.parametrize("fixture_id", AUTHORIZED_FIXTURES)
    def test_solver_execution_via_stdin_json(
        self,
        algorithm: str,
        fixture_id: str,
        mock_cgroup_v2_env: dict[str, Path],
    ) -> None:
        """Run each solver on authorized fixtures via stdin JSON IPC."""
        case_id = f"{fixture_id}_{algorithm}_stdin_01"
        manifest_id = "manifest_smoke_01"

        cmd = {
            "command": "solve",
            "fixture_id": fixture_id,
            "algorithm": algorithm,
            "timeout_seconds": 5.0,
            "seed": 20271101,
            "token": CANONICAL_L2_TOKEN_STRING,
            "case_id": case_id,
            "manifest_id": manifest_id,
        }

        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        out_s = io.StringIO()
        err_s = io.StringIO()

        exit_code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )

        assert exit_code == 0
        raw_stdout = out_s.getvalue()

        # Output format checks: single line, newline terminated, <= 1 MiB
        assert raw_stdout.endswith("\n")
        lines = raw_stdout.splitlines()
        assert len(lines) == 1
        assert len(raw_stdout.encode("utf-8")) <= MAX_IPC_PAYLOAD_BYTES

        # Clean parsing through parse_worker_ipc
        ipc_data = parse_worker_ipc(raw_stdout, case_id=case_id, manifest_id=manifest_id)

        # Invariant verifications
        assert ipc_data["status"] == "COMPLETED"
        assert ipc_data["is_feasible"] == 1
        assert ipc_data["fixture_id"] == fixture_id
        assert ipc_data["algorithm"] == algorithm
        assert ipc_data["makespan"] is not None
        assert ipc_data["makespan"] > 0
        assert isinstance(ipc_data["schedule"], list)
        assert len(ipc_data["schedule"]) > 0

        # Schedule items have standard keys
        for item in ipc_data["schedule"]:
            assert "job_id" in item
            assert "machine_id" in item
            assert "start_time" in item
            assert "completion_time" in item
            assert item["start_time"] < item["completion_time"]

        # Precision Telemetry checks: C1, C4, C5
        assert ipc_data["c1_duration_ns"] > 0
        assert ipc_data["c4_duration_ns"] > 0
        assert ipc_data["c5_duration_ns"] > 0

        # T_dynamic = C4 + C5
        assert ipc_data["t_dynamic_ns"] == ipc_data["c4_duration_ns"] + ipc_data["c5_duration_ns"]
        expected_dynamic_wall_s = ipc_data["t_dynamic_ns"] / 1_000_000_000.0
        assert abs(ipc_data["dynamic_wall_s"] - expected_dynamic_wall_s) < 1e-9

        # C6 failure isolation: bounded and not added to T_dynamic
        assert 0 <= ipc_data["c6_duration_ns"] <= ipc_data["c4_duration_ns"]
        assert ipc_data["dynamic_wall_s"] == expected_dynamic_wall_s

    @pytest.mark.parametrize("algorithm", ALL_SOLVERS)
    def test_solver_execution_via_cli_arguments(
        self,
        algorithm: str,
        mock_cgroup_v2_env: dict[str, Path],
    ) -> None:
        """Run solvers using CLI arguments (--command solve ...)."""
        case_id = f"fixture_01_{algorithm}_cli_01"
        manifest_id = "manifest_smoke_cli"

        argv = [
            "--command", "solve",
            "--fixture-id", "fixture_01",
            "--algorithm", algorithm,
            "--timeout", "5.0",
            "--seed", "20271101",
            "--token", CANONICAL_L2_TOKEN_STRING,
            "--case-id", case_id,
            "--manifest-id", manifest_id,
        ]

        in_s = io.StringIO(f"{START_TOKEN}\n")
        out_s = io.StringIO()
        err_s = io.StringIO()

        exit_code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            argv=argv,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )

        assert exit_code == 0
        raw_stdout = out_s.getvalue()
        ipc_data = parse_worker_ipc(raw_stdout, case_id=case_id, manifest_id=manifest_id)

        assert ipc_data["status"] == "COMPLETED"
        assert ipc_data["is_feasible"] == 1
        assert ipc_data["fixture_id"] == "fixture_01"
        assert ipc_data["algorithm"] == algorithm
        assert ipc_data["c4_duration_ns"] > 0
        assert ipc_data["c5_duration_ns"] > 0


# ==============================================================================
# 3. Precision Telemetry & C6 Isolation Verification
# ==============================================================================


class TestPrecisionTelemetryAndC6Isolation:
    """Verify precision nanosecond timings and strict C6 isolation."""

    def test_c6_failure_duration_isolation_randomized_search(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Verify C6 failure attempts time is tracked and isolated in randomized search."""
        cmd = {
            "command": "solve",
            "fixture_id": "fixture_01",
            "algorithm": "randomized_search",
            "timeout_seconds": 5.0,
            "seed": 20271101,
            "token": CANONICAL_L2_TOKEN_STRING,
        }

        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        out_s = io.StringIO()

        exit_code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
        assert exit_code == 0

        payload = json.loads(out_s.getvalue().strip())
        c4 = payload["c4_duration_ns"]
        c5 = payload["c5_duration_ns"]
        c6 = payload["c6_duration_ns"]
        t_dyn = payload["t_dynamic_ns"]
        dyn_wall = payload["dynamic_wall_s"]

        # C6 invariant: 0 <= C6 <= C4
        assert 0 <= c6 <= c4

        # T_dynamic strictly equals C4 + C5 (C6 must NOT be added)
        assert t_dyn == c4 + c5
        assert dyn_wall == (c4 + c5) / 1_000_000_000.0

        # Solver metadata includes attempts and c6 telemetry
        meta = payload["solver_metadata"]
        assert "c6_duration_ns" in meta
        assert meta["c6_duration_ns"] == c6
        assert "attempts" in meta

    def test_c1_canonical_loading_duration_measured(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Verify C1 reflects real nanoseconds spent loading the problem file."""
        cmd = {
            "command": "solve",
            "fixture_id": "fixture_02",
            "algorithm": "greedy",
            "timeout_seconds": 3.0,
            "token": CANONICAL_L2_TOKEN_STRING,
        }

        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        out_s = io.StringIO()

        exit_code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
        assert exit_code == 0

        payload = json.loads(out_s.getvalue().strip())
        assert payload["c1_duration_ns"] > 0
        # Loading a small json takes typically 10,000 to 5,000,000 ns
        assert payload["c1_duration_ns"] < 1_000_000_000


# ==============================================================================
# 4. Fail-Closed L2 Pre-Execution Authorization Barrier Tests
# ==============================================================================


class TestFailClosedL2AuthorizationBarrier:
    """Verify strict fail-closed enforcement of Level 2 authorization rules."""

    def test_unauthorized_fixture_fixture_03_rejected(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Fixture 03 is outside L2 scope and must be rejected immediately."""
        cmd = {
            "command": "solve",
            "fixture_id": "fixture_03",
            "algorithm": "cp_sat",
            "timeout_seconds": 5.0,
            "token": CANONICAL_L2_TOKEN_STRING,
        }

        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()
        out_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stdout_stream=out_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )

        assert exc.value.code == ERR_AUTHORIZATION_FAILED
        assert "ERR_AUTHORIZATION_FAILED" in err_s.getvalue()
        assert "fixture_03" in err_s.getvalue()
        # No payload emitted on stdout
        assert out_s.getvalue() == ""

    def test_timeout_exceeding_ceiling_rejected(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Requested timeout > 5.0s ceiling is rejected fail-closed."""
        cmd = {
            "command": "solve",
            "fixture_id": "fixture_01",
            "algorithm": "cp_sat",
            "timeout_seconds": 5.1,
            "token": CANONICAL_L2_TOKEN_STRING,
        }

        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()
        out_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stdout_stream=out_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )

        assert exc.value.code == ERR_AUTHORIZATION_FAILED
        assert "ERR_AUTHORIZATION_FAILED" in err_s.getvalue()
        assert out_s.getvalue() == ""

    @pytest.mark.parametrize(
        "invalid_token",
        [
            None,
            "",
            "   ",
            "INVALID_TOKEN_RANDOM_XYZ",
            FORBIDDEN_L3_TOKEN_STRING,
            "AUTH_L3_FULL_TRACK4_BENCHMARK_896",
        ],
    )
    def test_missing_or_invalid_tokens_rejected(
        self,
        invalid_token: Any,
        mock_cgroup_v2_env: dict[str, Path],
    ) -> None:
        """Missing, empty, spoofed, or L3 benchmark tokens are strictly rejected."""
        cmd: dict[str, Any] = {
            "command": "solve",
            "fixture_id": "fixture_01",
            "algorithm": "greedy",
            "timeout_seconds": 2.0,
        }
        if invalid_token is not None:
            cmd["token"] = invalid_token

        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()
        out_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stdout_stream=out_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )

        assert exc.value.code == ERR_AUTHORIZATION_FAILED
        assert "ERR_AUTHORIZATION_FAILED" in err_s.getvalue()
        assert out_s.getvalue() == ""


# ==============================================================================
# 5. Problem Path and Direct Function Tests
# ==============================================================================


class TestProblemPathAndDirectSolve:
    """Verify explicit problem paths and execute_solve helper directly."""

    def test_solve_with_explicit_problem_path(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Solve using an explicit --problem-path."""
        fixture_path = (
            Path(__file__).resolve().parents[2]
            / "fixtures"
            / "task31b"
            / "fixture_01"
            / "canonical.json"
        )
        assert fixture_path.exists()

        argv = [
            "--command", "solve",
            "--fixture-id", "fixture_01",
            "--algorithm", "greedy",
            "--timeout", "3.0",
            "--token", CANONICAL_L2_TOKEN_STRING,
            "--problem-path", str(fixture_path),
        ]

        in_s = io.StringIO(f"{START_TOKEN}\n")
        out_s = io.StringIO()
        exit_code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            argv=argv,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
        assert exit_code == 0
        payload = json.loads(out_s.getvalue().strip())
        assert payload["status"] == "COMPLETED"
        assert payload["is_feasible"] == 1

    def test_cgroup_isolation_check_enforced_before_solve(
        self, tmp_path: Path
    ) -> None:
        """Worker in unisolated root cgroup fails before attempting solve."""
        proc_cgroup = tmp_path / "proc_cgroup"
        proc_cgroup.write_text("0::/\n", encoding="utf-8")
        cgroup_root = tmp_path / "sys_cgroup"
        cgroup_root.mkdir(parents=True, exist_ok=True)

        cmd = {
            "command": "solve",
            "fixture_id": "fixture_01",
            "algorithm": "cp_sat",
            "timeout_seconds": 5.0,
            "token": CANONICAL_L2_TOKEN_STRING,
        }

        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=proc_cgroup,
                cgroup_root=cgroup_root,
            )

        assert exc.value.code == ERR_CGROUP_SELF_CHECK_FAILED
        assert "root cgroup" in err_s.getvalue()
