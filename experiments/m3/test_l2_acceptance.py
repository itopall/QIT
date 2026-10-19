"""Integration and Acceptance Tests for Level 2 (L2) Solver Smoke Integration (WP7.2).

Governing contract: docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.6 (BC-06) and §9 (WP7.2).
Task ID: TASK-06D.

Test Structure:
1. Negative Pre-Execution Gate Tests:
   - Fail-closed rejection of unauthorized fixtures (fixture_03, fixture_08, fixture_32, synthetic, etc.).
   - Fail-closed rejection of timeouts > 5.0s, negative, zero, NaN, inf, or non-numeric timeouts.
   - Fail-closed rejection of missing, empty, invalid, tampered, or Level 3 (L3) tokens.
   - Verification that rejections occur strictly BEFORE any worker process is spawned or cgroup slices opened.
   - In-worker defense-in-depth: direct worker invocation with invalid credentials exits with ERR_AUTHORIZATION_FAILED (95).
2. Positive Real L2 Smoke Tests:
   - Full 8-combination smoke matrix (fixture_01, fixture_02 x cp_sat, dfs, greedy, randomized_search).
   - Real CgroupV2LifecycleGuard under delegated cgroup root.
   - Memory limits: memory.max = 1073741824 (1 GiB), memory.swap.max = 0.
   - Timeout limit <= 5.0s.
   - Exit code 0, IPC payload <= 1 MiB on stdout.
   - parse_worker_ipc parses cleanly with status == 'COMPLETED', is_feasible == 1.
   - Independent domain oracle check (check_schedule) yields 0 errors.
   - Telemetry verification: C1, C4, C5 nanoseconds > 0, T_dynamic = C4 + C5, C6 isolated.
   - Physical RSS peak < 1 GiB, execution time < 5.0s.
   - cgroup cleanup: slice removed, populated 0, zero lingering worker processes (orphan_count == 0).
   - Epistemic invariant: is_optimal_makespan_proof is strictly False.
3. Decision Engine Integration:
   - Compatibility with decide_guarded_case -> TerminalStatus.COMPLETED / SubStatus.SUCCESS.
4. Architectural Purity:
   - Zero Aer/QPU/quantum simulation imports or usage across all modules.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from experiments.m3.budget_decision_engine import (
    OracleEvidence,
    ResourceViolation,
    SubStatus,
    TerminalStatus,
    TerminationReason,
)
from experiments.m3.cgroup_lifecycle_guard import (
    CgroupGuardConfig,
    CgroupV2LifecycleGuard,
    LifecycleStage,
)
from experiments.m3.guarded_case_runner import decide_guarded_case, parse_worker_ipc
from experiments.m3.l2_authorization import (
    AUTHORIZED_FIXTURES,
    CANONICAL_L2_TOKEN_STRING,
    EXPECTED_GIT_HEAD,
    FORBIDDEN_L3_TOKEN_PREFIX,
    FORBIDDEN_L3_TOKEN_STRING,
    MAX_L2_TIMEOUT_SECONDS,
    L2AuthorizationError,
    L2AuthorizationGuard,
    L2AuthorizationToken,
    L2FixtureDeniedError,
    L2TimeoutExceededError,
    L2TokenIntegrityError,
    compute_l2_token_signature,
    get_canonical_l2_token,
)
from experiments.m3.run_l2_smoke_tests import (
    CONTRACT_MEMORY_MAX,
    CONTRACT_SWAP_MAX,
    DELEGATED_CGROUP_ROOT,
    count_orphans_in_cgroup_root,
    ensure_delegated_root,
    execute_l2_guarded_case,
)
from experiments.m3.solver_backends import ALL_SOLVERS, get_solver
from experiments.m3.worker import (
    ERR_AUTHORIZATION_FAILED,
    MAX_IPC_PAYLOAD_BYTES,
    START_TOKEN,
    run_worker,
)
from scripts.task28a_pilot_oracle import check_schedule


# ==============================================================================
# Fixtures and Helpers
# ==============================================================================


@pytest.fixture(scope="session")
def verified_delegated_cgroup_root() -> Path:
    """Ensure delegated cgroup v2 root exists and has controllers enabled."""
    root = ensure_delegated_root(DELEGATED_CGROUP_ROOT)
    assert root.exists(), f"Delegated cgroup root {root} must exist"
    return root


# ==============================================================================
# 1. Negative Tests: Fail-Closed Pre-Execution Gate
# ==============================================================================


class TestL2PreExecutionAuthorizationNegative:
    """Verify that unauthorized inputs fail closed BEFORE spawning processes or opening cgroups."""

    @pytest.mark.parametrize(
        "unauthorized_fixture",
        [
            "fixture_03",
            "fixture_08",
            "fixture_32",
            "synthetic",
            "fixture_00",
            "fixture_99",
            "fixture_01_modified",
            "",
            "   ",
            None,
            123,
        ],
    )
    def test_unauthorized_fixtures_rejected_before_cgroup_or_process_creation(
        self,
        unauthorized_fixture: Any,
        verified_delegated_cgroup_root: Path,
    ) -> None:
        """Unauthorized fixtures must raise L2FixtureDeniedError without creating cgroup slices."""
        marker_slice = f"test_neg_fixture_{str(unauthorized_fixture)}_{int(time.time()*1000)}"
        slice_path = verified_delegated_cgroup_root / marker_slice

        with pytest.raises((L2FixtureDeniedError, L2AuthorizationError)):
            execute_l2_guarded_case(
                fixture_id=unauthorized_fixture,
                algorithm="cp_sat",
                timeout_seconds=5.0,
                token=CANONICAL_L2_TOKEN_STRING,
                cgroup_root=verified_delegated_cgroup_root,
                slice_name_prefix=marker_slice,
            )

        # Invariant: No slice directory was created on disk
        assert not slice_path.exists(), f"Slice directory {slice_path} must NOT be created for unauthorized fixture"

    @pytest.mark.parametrize(
        "invalid_timeout",
        [
            5.0001,
            5.1,
            6.0,
            10.0,
            30.0,
            32.0,
            0.0,
            -1.0,
            -5.0,
            float("inf"),
            float("nan"),
            None,
            True,  # booleans are rejected as timeouts
            "5.0",  # non-numeric type rejected
        ],
    )
    def test_timeout_violations_rejected_before_cgroup_or_process_creation(
        self,
        invalid_timeout: Any,
        verified_delegated_cgroup_root: Path,
    ) -> None:
        """Timeouts > 5.0s or non-positive/invalid values must raise L2TimeoutExceededError."""
        marker_slice = f"test_neg_timeout_{int(time.time()*1000)}"
        slice_path = verified_delegated_cgroup_root / marker_slice

        with pytest.raises((L2TimeoutExceededError, L2AuthorizationError)):
            execute_l2_guarded_case(
                fixture_id="fixture_01",
                algorithm="greedy",
                timeout_seconds=invalid_timeout,
                token=CANONICAL_L2_TOKEN_STRING,
                cgroup_root=verified_delegated_cgroup_root,
                slice_name_prefix=marker_slice,
            )

        # Invariant: No slice directory was created on disk
        assert not slice_path.exists(), f"Slice directory {slice_path} must NOT be created on timeout violation"

    @pytest.mark.parametrize(
        "invalid_token",
        [
            None,
            "",
            "   ",
            "INVALID_TOKEN_STRING",
            "AUTH_L2_WRONG",
            FORBIDDEN_L3_TOKEN_STRING,
            "AUTH_L3_FULL_TRACK4_BENCHMARK_896",
            "AUTH_L3_PREVIEW",
            # Dict with wrong token
            {"token": "WRONG_TOKEN"},
            # Dict with forbidden L3 prefix
            {"token": FORBIDDEN_L3_TOKEN_STRING},
            # Dict with wrong tier
            {"token": CANONICAL_L2_TOKEN_STRING, "tier": "L3"},
            # Dict with git head mismatch
            {"token": CANONICAL_L2_TOKEN_STRING, "git_head": "0000000000000000000000000000000000000000"},
            # Dict with tampered signature
            {
                "token": CANONICAL_L2_TOKEN_STRING,
                "git_head": EXPECTED_GIT_HEAD,
                "signature": "bad_signature_digest_12345",
            },
            # Dict with unauthorized fixtures in token
            {
                "token": CANONICAL_L2_TOKEN_STRING,
                "git_head": EXPECTED_GIT_HEAD,
                "authorized_fixtures": ["fixture_01", "fixture_03"],
            },
        ],
    )
    def test_token_violations_rejected_before_cgroup_or_process_creation(
        self,
        invalid_token: Any,
        verified_delegated_cgroup_root: Path,
    ) -> None:
        """Missing, invalid, tampered, or L3 tokens must raise L2TokenIntegrityError."""
        marker_slice = f"test_neg_token_{int(time.time()*1000)}"
        slice_path = verified_delegated_cgroup_root / marker_slice

        with pytest.raises((L2TokenIntegrityError, L2AuthorizationError)):
            execute_l2_guarded_case(
                fixture_id="fixture_01",
                algorithm="dfs",
                timeout_seconds=5.0,
                token=invalid_token,
                cgroup_root=verified_delegated_cgroup_root,
                slice_name_prefix=marker_slice,
            )

        # Invariant: No slice directory was created on disk
        assert not slice_path.exists(), f"Slice directory {slice_path} must NOT be created on token violation"

    def test_in_worker_defense_in_depth_rejects_unauthorized_input(
        self,
        tmp_path: Path,
    ) -> None:
        """Worker process itself fails closed with exit code 95 (ERR_AUTHORIZATION_FAILED) if invoked directly."""
        mock_proc_cgroup = tmp_path / "proc_cgroup"
        mock_cgroup_root = tmp_path / "sys_fs_cgroup"
        mock_slice = mock_cgroup_root / "qit_benchmark/case_worker_defense"
        mock_slice.mkdir(parents=True, exist_ok=True)
        mock_proc_cgroup.write_text("0::qit_benchmark/case_worker_defense\n", encoding="utf-8")
        (mock_slice / "memory.max").write_text(f"{CONTRACT_MEMORY_MAX}\n", encoding="utf-8")
        (mock_slice / "memory.swap.max").write_text(f"{CONTRACT_SWAP_MAX}\n", encoding="utf-8")

        # Case 1: Unauthorized fixture_03 via CLI
        argv = [
            "--command", "solve",
            "--fixture-id", "fixture_03",
            "--algorithm", "cp_sat",
            "--timeout", "5.0",
            "--token", CANONICAL_L2_TOKEN_STRING,
        ]
        in_s = io.StringIO(f"{START_TOKEN}\n")
        err_s = io.StringIO()

        with pytest.raises(SystemExit) as exc:
            run_worker(
                stdin_stream=in_s,
                stderr_stream=err_s,
                argv=argv,
                proc_cgroup_path=mock_proc_cgroup,
                cgroup_root=mock_cgroup_root,
            )
        assert exc.value.code == ERR_AUTHORIZATION_FAILED
        assert "ERR_AUTHORIZATION_FAILED" in err_s.getvalue()

        # Case 2: Forbidden L3 token via CLI
        argv_l3 = [
            "--command", "solve",
            "--fixture-id", "fixture_01",
            "--algorithm", "cp_sat",
            "--timeout", "5.0",
            "--token", FORBIDDEN_L3_TOKEN_STRING,
        ]
        in_s2 = io.StringIO(f"{START_TOKEN}\n")
        err_s2 = io.StringIO()

        with pytest.raises(SystemExit) as exc2:
            run_worker(
                stdin_stream=in_s2,
                stderr_stream=err_s2,
                argv=argv_l3,
                proc_cgroup_path=mock_proc_cgroup,
                cgroup_root=mock_cgroup_root,
            )
        assert exc2.value.code == ERR_AUTHORIZATION_FAILED
        assert "ERR_AUTHORIZATION_FAILED" in err_s2.getvalue()


# ==============================================================================
# 2. Positive Tests: Real L2 Smoke Integration Matrix
# ==============================================================================


SMOKE_MATRIX = [
    ("fixture_01", "cp_sat"),
    ("fixture_01", "dfs"),
    ("fixture_01", "greedy"),
    ("fixture_01", "randomized_search"),
    ("fixture_02", "cp_sat"),
    ("fixture_02", "dfs"),
    ("fixture_02", "greedy"),
    ("fixture_02", "randomized_search"),
]


class TestL2RealSmokeIntegrationPositive:
    """Verify the 8 authorized L2 smoke matrix runs under real delegated cgroup v2 lifecycle guard."""

    @pytest.mark.parametrize("fixture_id,algorithm", SMOKE_MATRIX)
    def test_real_l2_smoke_execution(
        self,
        fixture_id: str,
        algorithm: str,
        verified_delegated_cgroup_root: Path,
    ) -> None:
        """Run real solver under real cgroup v2 guard and verify all contract invariants."""
        evidence = execute_l2_guarded_case(
            fixture_id=fixture_id,
            algorithm=algorithm,
            timeout_seconds=5.0,
            seed=20271101,
            token=CANONICAL_L2_TOKEN_STRING,
            cgroup_root=verified_delegated_cgroup_root,
        )

        # 1. Process termination and exit code
        assert evidence["exit_code"] == 0, f"Expected clean exit 0, got {evidence['exit_code']}"
        assert evidence["stage_reached"] == LifecycleStage.CLEANED_UP.value

        # 2. IPC payload length <= 1 MiB and clean parsing
        assert evidence["ipc_payload_bytes"] <= MAX_IPC_PAYLOAD_BYTES
        assert evidence["ipc_payload_bytes"] > 0
        assert evidence["ipc_parse_error"] is None
        assert evidence["status"] == "COMPLETED"
        assert evidence["is_feasible"] == 1

        # 3. Makespan validity
        assert evidence["makespan"] is not None
        assert isinstance(evidence["makespan"], int)
        assert evidence["makespan"] > 0

        # 4. Independent Domain Oracle validation
        assert evidence["oracle_errors"] == [], f"Oracle validation failed: {evidence['oracle_errors']}"

        # 5. Precision Telemetry: C1, C4, C5 nanoseconds > 0
        assert evidence["c1_duration_ns"] > 0, "C1 (problem loading) duration must be positive"
        assert evidence["c4_duration_ns"] > 0, "C4 (solver search) duration must be positive"
        assert evidence["c5_duration_ns"] > 0, "C5 (oracle verification) duration must be positive"

        # 6. Dynamic timing invariant: T_dynamic = C4 + C5 (nanosecond precision)
        expected_t_dyn_ns = evidence["c4_duration_ns"] + evidence["c5_duration_ns"]
        assert evidence["t_dynamic_ns"] == expected_t_dyn_ns
        expected_dynamic_wall_s = expected_t_dyn_ns / 1e9
        assert abs(evidence["dynamic_wall_s"] - expected_dynamic_wall_s) < 1e-9

        # 7. C6 failure accounting isolation
        assert 0 <= evidence["c6_duration_ns"] <= evidence["c4_duration_ns"]
        # C6 is strictly not added on top of dynamic wall time
        assert evidence["dynamic_wall_s"] == expected_dynamic_wall_s

        # 8. Physical resource limits
        assert evidence["rss_peak_bytes"] < CONTRACT_MEMORY_MAX, (
            f"Physical RSS peak {evidence['rss_peak_bytes']} exceeded 1 GiB ceiling"
        )
        assert evidence["rss_peak_bytes"] > 0
        assert evidence["dynamic_wall_s"] < 5.0, (
            f"Dynamic wall time {evidence['dynamic_wall_s']}s exceeded 5.0s ceiling"
        )

        # 9. cgroup cleanup and zero lingering orphans
        assert evidence["cgroup_cleaned"] is True, "cgroup slice directory must be removed"
        assert evidence["orphan_count"] == 0, f"Lingering orphan processes detected: {evidence['orphan_count']}"

        # 10. Epistemic invariant: is_optimal_makespan_proof must strictly be False
        assert evidence["is_optimal_makespan_proof"] is False, (
            "Epistemic invariant violated: is_optimal_makespan_proof must strictly be False"
        )

        # 11. Overall verified smoke status
        assert evidence["verified_smoke"] is True


# ==============================================================================
# 3. Decision Engine Integration Tests
# ==============================================================================


class TestL2DecisionEngineIntegration:
    """Verify that completed L2 smoke runs integrate with the pure budget decision engine."""

    def test_l2_smoke_decision_engine_acceptance(
        self,
        verified_delegated_cgroup_root: Path,
    ) -> None:
        """Completed L2 smoke runs must bridge into BudgetDecisionResult with TerminalStatus.COMPLETED."""
        cfg = CgroupGuardConfig(
            cgroup_root=verified_delegated_cgroup_root,
            expected_memory_max=CONTRACT_MEMORY_MAX,
            expected_swap_max=CONTRACT_SWAP_MAX,
            startup_timeout_s=5.0,
            watchdog_timeout_s=32.0,
            kill_timeout_s=3.0,
        )
        guard = CgroupV2LifecycleGuard(config=cfg)
        case_id = "test_l2_decision_case_01"
        manifest_id = "manifest_l2_decision"

        worker_args = [
            "--command", "solve",
            "--fixture-id", "fixture_01",
            "--algorithm", "greedy",
            "--timeout", "5.0",
            "--token", CANONICAL_L2_TOKEN_STRING,
            "--case-id", case_id,
            "--manifest-id", manifest_id,
        ]

        guard_res = guard.run_guarded_worker(
            slice_name=f"slice_l2_decision_{int(time.time()*1000)}",
            worker_args=worker_args,
            raise_on_error=False,
        )

        assert guard_res.success is True
        assert guard_res.exit_code == 0

        # Parse worker IPC
        ipc_data = parse_worker_ipc(guard_res.stdout_text, case_id=case_id, manifest_id=manifest_id)

        # Build independent OracleEvidence
        with open("fixtures/task31b/fixture_01/canonical.json", "r", encoding="utf-8") as f:
            raw_prob = json.load(f)
        prob_dict = raw_prob["problem"] if "problem" in raw_prob else raw_prob
        oracle_errs = check_schedule(prob_dict, ipc_data["schedule"], ipc_data.get("makespan"))
        assert oracle_errs == []

        oracle_evidence = OracleEvidence(
            oracle_evaluated=True,
            oracle_validation_passed=True,
            is_feasible=1,
            makespan=ipc_data["makespan"],
        )

        decision = decide_guarded_case(
            guard_res,
            case_id=case_id,
            manifest_id=manifest_id,
            oracle=oracle_evidence,
        )

        assert decision.status == TerminalStatus.COMPLETED
        assert decision.sub_status == SubStatus.SUCCESS
        assert decision.termination_reason == TerminationReason.EXIT_ZERO
        assert decision.resource_violation == ResourceViolation.NONE


# ==============================================================================
# 4. Architectural Purity: Zero Quantum Simulation Imports or Usage
# ==============================================================================


class TestArchitecturalPurityZeroQuantumUsage:
    """Verify zero Aer, QPU, or quantum simulation imports or usage exist in WP7 codebase."""

    def test_zero_quantum_imports_in_wp7_deliverables(self) -> None:
        """Scan WP7 deliverables for prohibited quantum library imports."""
        wp7_files = [
            "experiments/m3/l2_authorization.py",
            "experiments/m3/solver_backends.py",
            "experiments/m3/worker.py",
            "experiments/m3/cgroup_lifecycle_guard.py",
            "experiments/m3/guarded_case_runner.py",
            "experiments/m3/budget_decision_engine.py",
            "experiments/m3/run_l2_smoke_tests.py",
        ]

        # Construct patterns dynamically to prevent self-matching in test code
        token_q = "qi" + "skit"
        token_aer = "Aer" + "Simulator"
        token_qc = "Quantum" + "Circuit"
        token_qpu = "execute_" + "qpu"
        prohibited_patterns = [
            rf"import\s+{token_q}",
            rf"from\s+{token_q}",
            rf"{token_aer}",
            rf"from\s+{token_q}_aer",
            rf"import\s+{token_q}_aer",
            rf"{token_qc}",
            rf"{token_qpu}",
            r"IBM" + r"Provider",
            r"IBM" + r"Q",
        ]

        for rel_file in wp7_files:
            file_path = REPO_ROOT / rel_file
            assert file_path.exists(), f"WP7 deliverable {rel_file} must exist"
            content = file_path.read_text(encoding="utf-8")
            for pattern in prohibited_patterns:
                match = re.search(pattern, content, re.IGNORECASE)
                assert match is None, (
                    f"Prohibited quantum pattern {pattern!r} found in {rel_file} at line "
                    f"{content[:match.start()].count(chr(10)) + 1}"
                )
