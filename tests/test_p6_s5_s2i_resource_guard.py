"""P6/S5/S2-i: Smoke kaynak ve süreç izolasyon muhafızı ağsız birim/mock testleri.

Tamamen ağsız, alt-süreçsiz, cgroup yazımı ve RLIMIT modifikasyonu içermeyen saf testler.
"""
from dataclasses import replace
from unittest.mock import MagicMock, patch

import pytest

from qit_solver.smoke_resource_guard import (
    CANDIDATE_SMOKE_MEMORY_MIB,
    CPU_CONTROLLER_AVAILABLE,
    CPU_CONTROLLER_UNAVAILABLE,
    DEFAULT_SMOKE_MEMORY_MIB,
    HostCapacityEvidence,
    SmokeExecutionProfile,
    SmokeResourceGuardError,
    build_candidate_smoke_profile,
    build_default_smoke_profile,
    evaluate_cgroup_delegation,
    is_kernel_cgroup_kill_supported,
    validate_two_layer_profile_synchronization,
)


def _sample_host_evidence():
    """Doğrulanmış host verilerine dayalı sentetik kanıt nesnesi."""
    return HostCapacityEvidence(
        mem_total_mib=23737,
        mem_available_mib=6278,
        swap_total_mib=7811,
        swap_used_mib=7794,
        cpu_count=20,
        cgroup_version="cgroup2fs",
        kernel_version="6.8.0-149-generic",
        memory_controller_delegated=True,
        pids_controller_delegated=True,
        cpu_controller_delegated=False,  # Unprivileged ortamda yok
        unprivileged_scope_writable=True,
    )


def test_default_profile_is_512_mib_and_not_candidate():
    profile = build_default_smoke_profile()
    assert profile.http_worker_memory_mb == DEFAULT_SMOKE_MEMORY_MIB == 512
    assert profile.uvicorn_rlimit_as_bytes == 512 * 1024 * 1024
    assert profile.http_worker_env["QIT_HTTP_SOLVER_MEMORY_MB"] == "512"
    assert profile.http_worker_env["QIT_HTTP_SOLVER_MAX_ACTIVE"] == "1"
    assert profile.is_candidate_1152_active is False
    assert profile.memory_swap_max_bytes == 0
    assert profile.process_group_cleanup_required is True
    assert profile.cpu_controller_status == CPU_CONTROLLER_UNAVAILABLE
    validate_two_layer_profile_synchronization(profile)


def test_candidate_profile_success_when_all_gates_open():
    ev = _sample_host_evidence()
    profile = build_candidate_smoke_profile(
        ev,
        operator_approved_resource_profile=True,
        operator_authorized_run=True,
        physical_memory_limit_mib=384,
        cpu_budget_seconds=10,
    )
    assert profile.is_candidate_1152_active is True
    assert profile.http_worker_memory_mb == CANDIDATE_SMOKE_MEMORY_MIB == 1152
    assert profile.uvicorn_rlimit_as_bytes == 1152 * 1024 * 1024
    assert profile.http_worker_env["QIT_HTTP_SOLVER_MEMORY_MB"] == "1152"
    assert profile.physical_memory_max_bytes == 384 * 1024 * 1024
    assert profile.memory_swap_max_bytes == 0
    assert profile.cpu_controller_status == CPU_CONTROLLER_UNAVAILABLE
    assert profile.cgroup_kill_supported is True
    validate_two_layer_profile_synchronization(profile)


def test_candidate_profile_fails_without_operator_approval():
    ev = _sample_host_evidence()
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=False,
            operator_authorized_run=True,
        )
    assert "OPERATOR_RESOURCE_PROFILE_APPROVAL_MISSING" in str(exc_info.value)


def test_candidate_profile_fails_without_run_authorization():
    ev = _sample_host_evidence()
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=False,
        )
    assert "OPERATOR_RUN_AUTHORIZATION_MISSING" in str(exc_info.value)


def test_candidate_profile_fails_when_cgroup_memory_not_delegated():
    ev = replace(_sample_host_evidence(), memory_controller_delegated=False)
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
        )
    assert "CGROUP_MEMORY_DELEGATION_REQUIRED" in str(exc_info.value)


def test_candidate_profile_fails_when_physical_memory_exceeds_host():
    ev = replace(_sample_host_evidence(), mem_total_mib=1024)
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=2048,
        )
    assert "PHYSICAL_MEMORY_EXCEEDS_HOST_CAPACITY" in str(exc_info.value)


def test_evaluate_cgroup_delegation():
    res = evaluate_cgroup_delegation(
        memory_delegated=True,
        pids_delegated=True,
        cpu_delegated=False,
    )
    assert res["memory_delegated"] is True
    assert res["pids_delegated"] is True
    assert res["cpu_delegated"] is False
    assert res["cpu_controller_status"] == CPU_CONTROLLER_UNAVAILABLE
    assert res["can_enforce_cgroup_cpu"] is False


def test_kernel_cgroup_kill_detection():
    assert is_kernel_cgroup_kill_supported("6.8.0-149-generic") is True
    assert is_kernel_cgroup_kill_supported("5.15.0-89-generic") is True
    assert is_kernel_cgroup_kill_supported("5.14.0") is True
    assert is_kernel_cgroup_kill_supported("5.13.19") is False
    assert is_kernel_cgroup_kill_supported("4.19.0-6-amd64") is False
    assert is_kernel_cgroup_kill_supported("invalid-version") is False


def test_validate_two_layer_profile_detects_layer_mismatch():
    invalid_profile = SmokeExecutionProfile(
        uvicorn_rlimit_as_bytes=1152 * 1024 * 1024,
        http_worker_memory_mb=512,  # Uyuşmazlık!
        http_worker_env={"QIT_HTTP_SOLVER_MEMORY_MB": "512"},
        physical_memory_max_bytes=None,
        memory_swap_max_bytes=0,
        pids_max=8,
        cpu_budget_seconds=None,
        cpu_controller_status=CPU_CONTROLLER_UNAVAILABLE,
        wall_clock_watchdog_seconds=15.0,
        process_group_cleanup_required=True,
        cgroup_kill_supported=True,
        is_candidate_1152_active=False,
        profile_label="INVALID_TEST",
    )
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        validate_two_layer_profile_synchronization(invalid_profile)
    assert "İki katman uyumsuzluğu" in str(exc_info.value)


def test_validate_two_layer_profile_requires_swap_zero():
    invalid_swap_profile = SmokeExecutionProfile(
        uvicorn_rlimit_as_bytes=512 * 1024 * 1024,
        http_worker_memory_mb=512,
        http_worker_env={"QIT_HTTP_SOLVER_MEMORY_MB": "512"},
        physical_memory_max_bytes=None,
        memory_swap_max_bytes=100 * 1024 * 1024,  # Swap > 0 yasak
        pids_max=8,
        cpu_budget_seconds=None,
        cpu_controller_status=CPU_CONTROLLER_UNAVAILABLE,
        wall_clock_watchdog_seconds=15.0,
        process_group_cleanup_required=True,
        cgroup_kill_supported=True,
        is_candidate_1152_active=False,
        profile_label="INVALID_SWAP",
    )
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        validate_two_layer_profile_synchronization(invalid_swap_profile)
    assert "Swap kısıtlaması" in str(exc_info.value)


def test_uvicorn_server_starts_new_session_and_cleans_group():
    """start_isolated_smoke_uvicorn_server'ın start_new_session=True ve killpg kullandığının mock testi."""
    import signal
    from scripts.run_p6_s5_s2_two_run_smoke import start_isolated_smoke_uvicorn_server

    fake_proc = MagicMock()
    # İlk döngülerde çalışıyor (None), terminate sonrası kapanmış (0) dönüyor
    is_stopped = False

    def mock_poll():
        return 0 if is_stopped else None

    fake_proc.poll.side_effect = mock_poll
    fake_proc.pid = 99999

    def mock_killpg_action(pid, sig):
        nonlocal is_stopped
        is_stopped = True

    with patch("subprocess.Popen", return_value=fake_proc) as mock_popen, \
         patch("os.killpg", side_effect=mock_killpg_action) as mock_killpg, \
         patch("socket.socket") as mock_sock:
        
        mock_sock.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 8088)

        def mock_tcp_probe(h, p, to):
            return True

        with start_isolated_smoke_uvicorn_server(
            port=8088,
            startup_timeout_sec=0.5,
            tcp_probe_fn=mock_tcp_probe,
            worker_memory_mb=1152,
        ) as base_url:
            assert base_url == "http://127.0.0.1:8088"

        # Popen argümanlarında start_new_session=True kontrolü
        _, kwargs = mock_popen.call_args
        assert kwargs.get("start_new_session") is True
        env = kwargs.get("env", {})
        assert env.get("QIT_HTTP_SOLVER_MEMORY_MB") == "1152"
        assert env.get("QIT_HTTP_SOLVER_MAX_ACTIVE") == "1"

        # finally bloğunda os.killpg çağrıldı mı?
        assert mock_killpg.called
        mock_killpg.assert_any_call(99999, signal.SIGTERM)
