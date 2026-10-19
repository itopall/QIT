"""Unit and mock tests for Worker Level 3 (L3) Solver Mode Integration.

Governing contract: docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.6 (BC-06).
Gates: Gate G-M3-4B-EXEC, Gate G-WP7.3.

Strict Constraints & Mock-Only Boundaries (R-02):
- CP-SAT, DFS, Greedy, and Randomized Search solvers NEVER run in these tests.
- Problem JSON loading and solver execution are mocked at worker boundary.
- Tests verify routing, fail-closed authorization gating, and IPC behavior only.
- No real subprocess, cgroup, Aer, or QPU is initialized.

Verifies:
1. Dormant startup barrier contract enforced in L3 mode.
2. In-worker cgroup v2 isolation barrier enforced in L3 mode.
3. Fail-closed rejection under L3:
   - Missing token -> ERR_AUTHORIZATION_FAILED (95).
   - Bare text token -> ERR_AUTHORIZATION_FAILED (95).
   - L2 token under L3 tier -> ERR_AUTHORIZATION_FAILED (95).
   - Tampered token signature -> ERR_AUTHORIZATION_FAILED (95).
   - Mismatched manifest digest -> ERR_AUTHORIZATION_FAILED (95).
   - Out-of-scope fixture (fixture_33) -> ERR_AUTHORIZATION_FAILED (95).
   - Timeout > 30.0s -> ERR_AUTHORIZATION_FAILED (95).
   - Production mode token without authority -> ERR_AUTHORIZATION_FAILED (95, BLOCKED_BY_AUTHORITY_DESIGN).
4. Successful routing and IPC telemetry with mocked solver backend across all 4 algorithms.
5. IPC schema validity, nanosecond telemetry (C1, C4, C5), and parse_worker_ipc compliance.
6. L2 regression isolation (mocked solver).
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
import pytest

from experiments.m3.classical_adapters import (
    CandidateSchedule,
    CandidateScheduleItem,
    SolverStatus,
    ValidatedResult,
)
from experiments.m3.guarded_case_runner import parse_worker_ipc
from experiments.m3.l2_authorization import CANONICAL_L2_TOKEN_STRING
from experiments.m3.l3_authorization import (
    CANONICAL_L3_TOKEN_STRING,
    EXPECTED_GIT_HEAD,
    EXPECTED_PROTOCOL_SHA256,
    L3ReplayTracker,
    compute_l3_token_signature,
    create_test_l3_token,
)
from experiments.m3.worker import (
    ERR_AUTHORIZATION_FAILED,
    ERR_CGROUP_SELF_CHECK_FAILED,
    ERR_STARTUP_HANDSHAKE_FAILED,
    EXPECTED_MEMORY_MAX,
    EXPECTED_MEMORY_SWAP_MAX,
    MAX_IPC_PAYLOAD_BYTES,
    START_TOKEN,
    run_worker,
)

SAMPLE_MANIFEST_DIGEST: str = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
TEST_SECRET_KEY: str = "test_human_authority_key_mock_31b_track4"


@pytest.fixture(autouse=True)
def reset_replay_tracker() -> None:
    """Ensure in-memory replay tracker is fresh for every test."""
    L3ReplayTracker.reset()


@pytest.fixture
def mock_cgroup_v2_env(tmp_path: Path) -> dict[str, Path]:
    """Create a synthetic cgroup v2 structure with expected limits."""
    proc_cgroup = tmp_path / "proc_cgroup"
    cgroup_root = tmp_path / "sys_fs_cgroup"
    slice_rel = "qit_benchmark/case_solver_l3"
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


@pytest.fixture
def valid_l3_token_dict() -> dict[str, Any]:
    """Construct a valid test L3 token dictionary bound to SAMPLE_MANIFEST_DIGEST."""
    token = create_test_l3_token(
        manifest_content_digest=SAMPLE_MANIFEST_DIGEST,
        secret_key=TEST_SECRET_KEY,
    )
    return token.to_dict()


def build_mock_solver_result(
    fixture_id: str,
    algorithm: str,
    c4_ns: int = 15000000,
    c5_ns: int = 500000,
    makespan: int = 12,
) -> ValidatedResult:
    """Construct a mock ValidatedResult without running any real solver (R-02)."""
    schedule_item = CandidateScheduleItem(
        job_id="j0",
        machine_id="m0",
        start_time=0,
        completion_time=makespan,
    )
    candidate_schedule = CandidateSchedule(
        fixture_id=fixture_id,
        algorithm=algorithm,
        items=(schedule_item,),
        raw_status="FEASIBLE",
        reported_makespan=makespan,
        c4_duration_ns=c4_ns,
        c4_duration_s=c4_ns / 1_000_000_000.0,
    )
    return ValidatedResult(
        fixture_id=fixture_id,
        algorithm=algorithm,
        status=SolverStatus.SUCCESS,
        is_feasible=True,
        is_first_feasible=True,
        is_optimal_makespan_proof=False,
        schedule=candidate_schedule,
        makespan=makespan,
        oracle_errors=(),
        c4_duration_ns=c4_ns,
        c5_duration_ns=c5_ns,
        c4_duration_s=c4_ns / 1_000_000_000.0,
        c5_duration_s=c5_ns / 1_000_000_000.0,
        total_dynamic_wall_s=(c4_ns + c5_ns) / 1_000_000_000.0,
        solver_metadata={"c6_duration_ns": 0},
    )


# ==============================================================================
# 1. Dormant Barrier & cgroup Isolation in L3 Mode
# ==============================================================================


class TestL3WorkerBarriers:
    """Verify dormant barrier and cgroup isolation are strictly applied in L3 mode."""

    def test_l3_worker_blocked_on_missing_start_token(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """L3 worker terminates with ERR_STARTUP_HANDSHAKE_FAILED on EOF before START."""
        in_s = io.StringIO("")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
                argv=["--tier", "L3", "--command", "solve", "--fixture-id", "fixture_03"],
            )
        assert exc.value.code == ERR_STARTUP_HANDSHAKE_FAILED

    def test_l3_worker_cgroup_check_failure(self, tmp_path: Path) -> None:
        """L3 worker terminates with ERR_CGROUP_SELF_CHECK_FAILED if memory limit mismatch."""
        proc_cgroup = tmp_path / "proc_cgroup"
        cgroup_root = tmp_path / "sys_fs_cgroup"
        slice_rel = "qit_benchmark/case_l3_oom"
        slice_dir = cgroup_root / slice_rel
        slice_dir.mkdir(parents=True, exist_ok=True)

        proc_cgroup.write_text(f"0::{slice_rel}\n", encoding="utf-8")
        # Misconfigured memory.max
        (slice_dir / "memory.max").write_text("2147483648\n", encoding="utf-8")
        (slice_dir / "memory.swap.max").write_text(f"{EXPECTED_MEMORY_SWAP_MAX}\n", encoding="utf-8")

        in_s = io.StringIO(f"{START_TOKEN}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=proc_cgroup,
                cgroup_root=cgroup_root,
                argv=["--tier", "L3", "--command", "solve", "--fixture-id", "fixture_03"],
            )
        assert exc.value.code == ERR_CGROUP_SELF_CHECK_FAILED


# ==============================================================================
# 2. Fail-Closed L3 Authorization Gating
# ==============================================================================


class TestL3FailClosedAuthorization:
    """Verify worker terminates with code 95 on any invalid, missing, or blocked authorization."""

    def test_missing_l3_token_fails_closed(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Worker exits with ERR_AUTHORIZATION_FAILED (95) when token is omitted."""
        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_03",
            "algorithm": "greedy",
            "timeout_seconds": 10.0,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED
        assert "ERR_AUTHORIZATION_FAILED" in err_s.getvalue()

    def test_bare_text_token_fails_closed(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Bare text token string is rejected with code 95."""
        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_03",
            "algorithm": "greedy",
            "timeout_seconds": 10.0,
            "token": CANONICAL_L3_TOKEN_STRING,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED

    def test_l2_token_under_l3_tier_fails_closed(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Passing L2 token to L3 tier fails closed with code 95."""
        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_01",
            "algorithm": "greedy",
            "timeout_seconds": 5.0,
            "token": CANONICAL_L2_TOKEN_STRING,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED

    def test_tampered_signature_fails_closed(
        self, mock_cgroup_v2_env: dict[str, Path], valid_l3_token_dict: dict[str, Any]
    ) -> None:
        """Tampered signature in L3 token dictionary fails closed with code 95."""
        token_bad = dict(valid_l3_token_dict)
        token_bad["signature"] = "deadbeef" * 8

        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_03",
            "algorithm": "greedy",
            "timeout_seconds": 10.0,
            "token": token_bad,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED

    def test_mismatched_manifest_digest_fails_closed(
        self, mock_cgroup_v2_env: dict[str, Path], valid_l3_token_dict: dict[str, Any]
    ) -> None:
        """Mismatched manifest content digest fails closed with code 95."""
        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_03",
            "algorithm": "greedy",
            "timeout_seconds": 10.0,
            "token": valid_l3_token_dict,
            "manifest_content_digest": "0000111122223333444455556666777788889999aaaabbbbccccddddeeeeffff",
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED

    def test_out_of_scope_fixture_fails_closed(
        self, mock_cgroup_v2_env: dict[str, Path], valid_l3_token_dict: dict[str, Any]
    ) -> None:
        """Requesting fixture outside 1..32 fails closed with code 95."""
        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_33",
            "algorithm": "greedy",
            "timeout_seconds": 10.0,
            "token": valid_l3_token_dict,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED

    def test_timeout_exceeding_30s_fails_closed(
        self, mock_cgroup_v2_env: dict[str, Path], valid_l3_token_dict: dict[str, Any]
    ) -> None:
        """Timeout > 30.0s fails closed with code 95."""
        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_03",
            "algorithm": "greedy",
            "timeout_seconds": 31.0,
            "token": valid_l3_token_dict,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED

    def test_production_mode_token_blocked_by_authority_design(
        self, mock_cgroup_v2_env: dict[str, Path], valid_l3_token_dict: dict[str, Any]
    ) -> None:
        """Worker exits with code 95 and logs BLOCKED_BY_AUTHORITY_DESIGN in production mode (R-01)."""
        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_03",
            "algorithm": "greedy",
            "timeout_seconds": 10.0,
            "token": valid_l3_token_dict,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED
        assert "BLOCKED_BY_AUTHORITY_DESIGN" in err_s.getvalue()


# ==============================================================================
# 3. Mock-Based Successful L3 Routing & Telemetry (R-02)
# ==============================================================================


class TestL3MockedExecution:
    """Verify solver routing and IPC telemetry on L3 fixtures with fully mocked solvers (R-02).

    No real solver (CP-SAT, DFS, Greedy, Randomized Search) runs in these tests.
    """

    @pytest.mark.parametrize(
        "algo",
        ["greedy", "dfs", "cp_sat", "randomized_search"],
    )
    def test_l3_mocked_solve_routing_and_ipc(
        self,
        algo: str,
        mock_cgroup_v2_env: dict[str, Path],
        valid_l3_token_dict: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Worker routes L3 solve through mock solver and emits schema-compliant IPC (R-02)."""
        mock_result = build_mock_solver_result("fixture_03", algo)

        # 1. Mock solver backends get_solver so real solver is never called
        mock_solver_obj = MagicMock()
        mock_solver_obj.solve.return_value = mock_result
        mock_get_solver = MagicMock(return_value=mock_solver_obj)

        import experiments.m3.solver_backends as sb
        monkeypatch.setattr(sb, "get_solver", mock_get_solver)

        # 2. Mock L3 authorization gate for this routing unit test
        import experiments.m3.l3_authorization as l3_auth
        monkeypatch.setattr(l3_auth, "authorize", lambda *args, **kwargs: True)

        cmd = {
            "command": "solve",
            "tier": "L3",
            "fixture_id": "fixture_03",
            "algorithm": algo,
            "timeout_seconds": 15.0,
            "seed": 20271101,
            "token": valid_l3_token_dict,
            "manifest_content_digest": SAMPLE_MANIFEST_DIGEST,
            "case_id": f"case_l3_{algo}_03",
            "manifest_id": "manifest_l3_test",
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        out_s = io.StringIO()
        err_s = io.StringIO()

        code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
        assert code == 0

        # Verify mock solver was called exactly once
        assert mock_solver_obj.solve.call_count == 1

        # Verify stdout output
        stdout_raw = out_s.getvalue()
        assert len(stdout_raw.encode("utf-8")) <= MAX_IPC_PAYLOAD_BYTES

        # Verify through guarded_case_runner.parse_worker_ipc
        ipc_parsed = parse_worker_ipc(
            stdout_raw, case_id=cmd["case_id"], manifest_id=cmd["manifest_id"]
        )
        assert ipc_parsed["status"] == "COMPLETED"
        assert ipc_parsed["is_feasible"] == 1
        assert ipc_parsed["c4_duration_ns"] == mock_result.c4_duration_ns
        assert ipc_parsed["c5_duration_ns"] == mock_result.c5_duration_ns
        assert ipc_parsed["makespan"] == mock_result.makespan
        assert len(ipc_parsed["schedule"]) > 0

        # Verify L3 specific payload fields
        payload = json.loads(stdout_raw.strip())
        assert payload["tier"] == "L3"
        assert payload["fixture_id"] == "fixture_03"
        assert payload["algorithm"] == algo
        assert payload["c1_duration_ns"] >= 0
        # Precision formula T_dynamic = C4 + C5
        assert payload["t_dynamic_ns"] == payload["c4_duration_ns"] + payload["c5_duration_ns"]
        assert payload["is_optimal_makespan_proof"] is False

    def test_l3_mocked_solve_via_cli_args(
        self,
        mock_cgroup_v2_env: dict[str, Path],
        valid_l3_token_dict: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Worker parses CLI flags and dispatches solve with mocked solver (R-02)."""
        mock_result = build_mock_solver_result("fixture_02", "greedy")

        mock_solver_obj = MagicMock()
        mock_solver_obj.solve.return_value = mock_result
        mock_get_solver = MagicMock(return_value=mock_solver_obj)

        import experiments.m3.solver_backends as sb
        monkeypatch.setattr(sb, "get_solver", mock_get_solver)

        import experiments.m3.l3_authorization as l3_auth
        monkeypatch.setattr(l3_auth, "authorize", lambda *args, **kwargs: True)

        in_s = io.StringIO(f"{START_TOKEN}\n")
        out_s = io.StringIO()
        err_s = io.StringIO()

        argv = [
            "--command",
            "solve",
            "--tier",
            "L3",
            "--fixture-id",
            "fixture_02",
            "--algorithm",
            "greedy",
            "--timeout",
            "10.0",
            "--token",
            json.dumps(valid_l3_token_dict),
            "--manifest-content-digest",
            SAMPLE_MANIFEST_DIGEST,
            "--case-id",
            "case_l3_cli_test",
            "--manifest-id",
            "manifest_cli_test",
        ]

        code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            argv=argv,
        )
        assert code == 0
        payload = json.loads(out_s.getvalue().strip())
        assert payload["tier"] == "L3"
        assert payload["status"] == "COMPLETED"
        assert mock_solver_obj.solve.call_count == 1


# ==============================================================================
# 4. L2 Regression Check (Mocked Solvers, R-02)
# ==============================================================================


class TestL2RegressionSafety:
    """Ensure L2 mode behavior remains intact with mocked solver execution (R-02)."""

    def test_l2_default_tier_still_works_for_fixture_01(
        self,
        mock_cgroup_v2_env: dict[str, Path],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Default tier (L2) executes fixture_01 with L2 token using mock solver."""
        mock_result = build_mock_solver_result("fixture_01", "greedy")

        mock_solver_obj = MagicMock()
        mock_solver_obj.solve.return_value = mock_result
        mock_get_solver = MagicMock(return_value=mock_solver_obj)

        import experiments.m3.solver_backends as sb
        monkeypatch.setattr(sb, "get_solver", mock_get_solver)

        cmd = {
            "command": "solve",
            "fixture_id": "fixture_01",
            "algorithm": "greedy",
            "timeout_seconds": 5.0,
            "token": CANONICAL_L2_TOKEN_STRING,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        out_s = io.StringIO()
        err_s = io.StringIO()

        code = run_worker(
            stdin_stream=in_s,
            stdout_stream=out_s,
            stderr_stream=err_s,
            proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
            cgroup_root=mock_cgroup_v2_env["cgroup_root"],
        )
        assert code == 0
        payload = json.loads(out_s.getvalue().strip())
        assert payload["tier"] == "L2"
        assert payload["status"] == "COMPLETED"
        assert mock_solver_obj.solve.call_count == 1

    def test_l2_still_rejects_fixture_03(
        self, mock_cgroup_v2_env: dict[str, Path]
    ) -> None:
        """Default tier (L2) strictly denies fixture_03 even with L2 token before any solver call."""
        cmd = {
            "command": "solve",
            "fixture_id": "fixture_03",
            "algorithm": "greedy",
            "timeout_seconds": 5.0,
            "token": CANONICAL_L2_TOKEN_STRING,
        }
        in_s = io.StringIO(f"{START_TOKEN}\n{json.dumps(cmd)}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                proc_cgroup_path=mock_cgroup_v2_env["proc_cgroup"],
                cgroup_root=mock_cgroup_v2_env["cgroup_root"],
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED
