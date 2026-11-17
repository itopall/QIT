"""P6/S5/S2-i: Smoke kaynak ve süreç izolasyon muhafızı ağsız birim/mock testleri.

Tamamen ağsız, alt-süreçsiz, cgroup yazımı ve RLIMIT modifikasyonu içermeyen saf testler.
S2I-01, S2I-02, S2I-03 ve S2I-04 düzeltmelerini doğrular.
"""
import signal
from dataclasses import replace
from unittest.mock import MagicMock, patch

import pytest

from qit_solver.smoke_resource_guard import (
    CANDIDATE_SMOKE_MEMORY_MIB,
    CPU_CONTROLLER_AVAILABLE,
    CPU_CONTROLLER_UNAVAILABLE,
    DEFAULT_SMOKE_MEMORY_MIB,
    MIB,
    HostCapacityEvidence,
    SmokeExecutionProfile,
    SmokeResourceGuardError,
    build_candidate_smoke_profile,
    build_default_smoke_profile,
    evaluate_cgroup_delegation,
    is_kernel_cgroup_kill_supported,
    validate_server_execution_guard,
    validate_two_layer_profile_synchronization,
)
from scripts.run_p6_s5_s2_two_run_smoke import (
    SmokeGateError,
    start_isolated_smoke_uvicorn_server,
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
    """Varsayılan 512 MiB baseline profili ve kanıtlanmamış kısıtların doğrulanması."""
    profile = build_default_smoke_profile()
    assert profile.http_worker_memory_mb == DEFAULT_SMOKE_MEMORY_MIB == 512
    assert profile.uvicorn_rlimit_as_bytes == 512 * 1024 * 1024
    assert profile.http_worker_env["QIT_HTTP_SOLVER_MEMORY_MB"] == "512"
    assert profile.http_worker_env["QIT_HTTP_SOLVER_MAX_ACTIVE"] == "1"
    assert profile.is_candidate_1152_active is False
    assert profile.candidate_status == "BASELINE_512_ACTIVE"
    assert profile.is_execution_authorized is False
    assert profile.full_descendant_cleanup_proven is False
    assert profile.cgroup_isolation_implemented is False
    assert profile.memory_swap_max_bytes == 0
    assert profile.process_group_cleanup_required is True
    assert profile.cpu_controller_status == CPU_CONTROLLER_UNAVAILABLE
    validate_two_layer_profile_synchronization(profile)


def test_candidate_profile_success_when_all_gates_open_is_prepared_not_active():
    """S2I-03: Tüm kapılar açıkken bile aday profil CANDIDATE_PREPARED_NOT_ACTIVE'dir."""
    ev = _sample_host_evidence()
    profile = build_candidate_smoke_profile(
        ev,
        operator_approved_resource_profile=True,
        operator_authorized_run=True,
        physical_memory_limit_mib=384,
        cpu_budget_seconds=10,
        pids_max=8,
    )
    # S2I-03: Asla aktif gösterilemez; yalnız nesne oluşmuştur
    assert profile.is_candidate_1152_active is False
    assert profile.candidate_status == "CANDIDATE_PREPARED_NOT_ACTIVE"
    assert profile.is_execution_authorized is False
    assert profile.full_descendant_cleanup_proven is False
    assert profile.cgroup_isolation_implemented is False
    assert profile.http_worker_memory_mb == CANDIDATE_SMOKE_MEMORY_MIB == 1152
    assert profile.uvicorn_rlimit_as_bytes == 1152 * 1024 * 1024
    assert profile.http_worker_env["QIT_HTTP_SOLVER_MEMORY_MB"] == "1152"
    assert profile.physical_memory_max_bytes == 384 * 1024 * 1024
    assert profile.memory_swap_max_bytes == 0
    assert profile.pids_max == 8
    assert profile.cpu_budget_seconds == 10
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
            physical_memory_limit_mib=384,
            cpu_budget_seconds=10,
            pids_max=8,
        )
    assert "OPERATOR_RESOURCE_PROFILE_APPROVAL_MISSING" in str(exc_info.value)


def test_candidate_profile_fails_without_run_authorization():
    ev = _sample_host_evidence()
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=False,
            physical_memory_limit_mib=384,
            cpu_budget_seconds=10,
            pids_max=8,
        )
    assert "OPERATOR_RUN_AUTHORIZATION_MISSING" in str(exc_info.value)


def test_candidate_profile_fails_without_explicit_limits():
    """S2I-03: Onaysız varsayılan limitler kaldırıldı; açık girdi zorunludur."""
    ev = _sample_host_evidence()
    # physical_memory_limit_mib eksik
    with pytest.raises(SmokeResourceGuardError) as exc1:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=None,
            cpu_budget_seconds=10,
            pids_max=8,
        )
    assert "PHYSICAL_MEMORY_LIMIT_REQUIRED" in str(exc1.value)

    # cpu_budget_seconds eksik
    with pytest.raises(SmokeResourceGuardError) as exc2:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=384,
            cpu_budget_seconds=None,
            pids_max=8,
        )
    assert "CPU_BUDGET_REQUIRED" in str(exc2.value)

    # pids_max eksik
    with pytest.raises(SmokeResourceGuardError) as exc3:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=384,
            cpu_budget_seconds=10,
            pids_max=None,
        )
    assert "PIDS_MAX_REQUIRED" in str(exc3.value)


def test_candidate_profile_fails_when_unprivileged_scope_not_writable():
    """S2I-03: Unprivileged scope yazılamıyorsa fail-closed ret."""
    ev = replace(_sample_host_evidence(), unprivileged_scope_writable=False)
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=384,
            cpu_budget_seconds=10,
            pids_max=8,
        )
    assert "UNPRIVILEGED_SCOPE_WRITABLE_REQUIRED" in str(exc_info.value)


def test_candidate_profile_fails_when_cgroup_kill_not_supported():
    """S2I-03: Çekirdek cgroup.kill desteklemiyorsa (< 5.14) fail-closed ret."""
    ev = replace(_sample_host_evidence(), kernel_version="5.13.0-generic")
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=384,
            cpu_budget_seconds=10,
            pids_max=8,
        )
    assert "CGROUP_KILL_SUPPORT_REQUIRED" in str(exc_info.value)


def test_candidate_profile_fails_when_physical_memory_exceeds_available_ram():
    """S2I-03: Fiziksel sınır mevcut boştaki RAM'i aşıyorsa fail-closed ret."""
    ev = replace(_sample_host_evidence(), mem_available_mib=256)
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=384,
            cpu_budget_seconds=10,
            pids_max=8,
        )
    assert "PHYSICAL_MEMORY_EXCEEDS_AVAILABLE_RAM" in str(exc_info.value)


def test_candidate_profile_fails_when_cgroup_memory_not_delegated():
    ev = replace(_sample_host_evidence(), memory_controller_delegated=False)
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=384,
            cpu_budget_seconds=10,
            pids_max=8,
        )
    assert "CGROUP_MEMORY_DELEGATION_REQUIRED" in str(exc_info.value)


def test_candidate_profile_fails_when_physical_memory_exceeds_host():
    ev = replace(_sample_host_evidence(), mem_total_mib=1024, mem_available_mib=1024)
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        build_candidate_smoke_profile(
            ev,
            operator_approved_resource_profile=True,
            operator_authorized_run=True,
            physical_memory_limit_mib=2048,
            cpu_budget_seconds=10,
            pids_max=8,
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


def test_validate_two_layer_profile_rejects_active_candidate():
    """S2I-03: is_candidate_1152_active=True olan profil senkronizasyonda reddedilir."""
    invalid_candidate = SmokeExecutionProfile(
        uvicorn_rlimit_as_bytes=1152 * 1024 * 1024,
        http_worker_memory_mb=1152,
        http_worker_env={"QIT_HTTP_SOLVER_MEMORY_MB": "1152"},
        physical_memory_max_bytes=384 * 1024 * 1024,
        memory_swap_max_bytes=0,
        pids_max=8,
        cpu_budget_seconds=10,
        cpu_controller_status=CPU_CONTROLLER_UNAVAILABLE,
        wall_clock_watchdog_seconds=15.0,
        process_group_cleanup_required=True,
        cgroup_kill_supported=True,
        is_candidate_1152_active=True,  # Yanıltıcı aktif etiketi
        profile_label="INVALID_ACTIVE_CANDIDATE",
    )
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        validate_two_layer_profile_synchronization(invalid_candidate)
    assert "is_candidate_1152_active False olmalıdır" in str(exc_info.value)


def test_validate_server_execution_guard_rejects_mismatched_and_1152():
    """S2I-01: validate_server_execution_guard uyumsuzluk ve 1152 girişimi için hata fırlatır."""
    with pytest.raises(SmokeResourceGuardError) as exc1:
        validate_server_execution_guard(512 * MIB, 1152)
    assert "Bellek sınırı uyumsuzluğu" in str(exc1.value)

    with pytest.raises(SmokeResourceGuardError) as exc2:
        validate_server_execution_guard(1152 * MIB, 1152)
    assert "PREPARATION_ONLY_NOT_INTEGRATED" in str(exc2.value)


# =============================================================================
# S2I-01 & S2I-02 & S2I-04: Uvicorn Server Mock Testleri
# =============================================================================

def test_uvicorn_server_rejects_mismatched_memory_before_popen():
    """S2I-01: rlimit_as_bytes=512MiB, worker_memory_mb=1152 => Popen hiç çağrılmaz."""
    with patch("subprocess.Popen") as mock_popen:
        with pytest.raises(SmokeGateError) as exc_info:
            with start_isolated_smoke_uvicorn_server(
                rlimit_as_bytes=512 * MIB,
                worker_memory_mb=1152,
            ):
                pass
        assert not mock_popen.called
        assert "S2I-01 fail-closed" in str(exc_info.value)
        assert "Bellek sınırı uyumsuzluğu" in str(exc_info.value)


def test_uvicorn_server_rejects_candidate_1152_before_popen():
    """S2I-01: 1152 MiB adayı PREPARATION_ONLY_NOT_INTEGRATED durumundadır; Popen çağrılmaz."""
    with patch("subprocess.Popen") as mock_popen:
        with pytest.raises(SmokeGateError) as exc_info:
            with start_isolated_smoke_uvicorn_server(
                rlimit_as_bytes=1152 * MIB,
                worker_memory_mb=1152,
            ):
                pass
        assert not mock_popen.called
        assert "S2I-01 fail-closed" in str(exc_info.value)
        assert "PREPARATION_ONLY_NOT_INTEGRATED" in str(exc_info.value)


def test_uvicorn_server_starts_new_session_and_cleans_group():
    """S2I-02: start_new_session=True ve grup sonlandırması (SIGTERM + SIGKILL) mock testi."""
    fake_proc = MagicMock()
    fake_proc.pid = 99999
    is_stopped = False

    def mock_poll():
        return 0 if is_stopped else None

    fake_proc.poll.side_effect = mock_poll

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
            worker_memory_mb=512,  # Varsayılan korumalı sınır
        ) as base_url:
            assert base_url == "http://127.0.0.1:8088"

        _, kwargs = mock_popen.call_args
        assert kwargs.get("start_new_session") is True
        env = kwargs.get("env", {})
        assert env.get("QIT_HTTP_SOLVER_MEMORY_MB") == "512"
        assert env.get("QIT_HTTP_SOLVER_MAX_ACTIVE") == "1"

        # finally bloğunda SIGTERM ve SIGKILL çağrıldı mı?
        assert mock_killpg.called
        mock_killpg.assert_any_call(99999, signal.SIGTERM)
        mock_killpg.assert_any_call(99999, signal.SIGKILL)


def test_uvicorn_server_cleans_group_on_early_leader_death():
    """S2I-02: Ana lider erken çıksa bile (poll() != None), süreç grubuna killpg gönderilir."""
    fake_proc = MagicMock()
    fake_proc.pid = 88888
    # Lider çoktan çökmüş / çıkmış
    fake_proc.poll.return_value = 1

    with patch("subprocess.Popen", return_value=fake_proc), \
         patch("os.killpg") as mock_killpg, \
         patch("socket.socket") as mock_sock:

        mock_sock.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 8089)

        def mock_tcp_probe(h, p, to):
            return False  # Erken çökme nedeniyle TCP açılmadı

        with start_isolated_smoke_uvicorn_server(
            port=8089,
            startup_timeout_sec=0.2,
            tcp_probe_fn=mock_tcp_probe,
        ) as base_url:
            assert base_url is None

        # Lider ölmüş olmasına rağmen süreç grubunda kalan yetimler için killpg çağrılmalıdır
        assert mock_killpg.called
        mock_killpg.assert_any_call(88888, signal.SIGTERM)
        mock_killpg.assert_any_call(88888, signal.SIGKILL)


def test_uvicorn_server_killpg_handles_process_lookup_error():
    """S2I-02: os.killpg ProcessLookupError verirse sessizce ve güvenle atlatılır."""
    fake_proc = MagicMock()
    fake_proc.pid = 77777
    fake_proc.poll.return_value = None

    with patch("subprocess.Popen", return_value=fake_proc), \
         patch("os.killpg", side_effect=ProcessLookupError("No such process")), \
         patch("socket.socket") as mock_sock:

        mock_sock.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 8090)

        # ProcessLookupError fırlatılmadan temiz çıkış gerçekleşir
        with start_isolated_smoke_uvicorn_server(
            port=8090,
            startup_timeout_sec=0.2,
            tcp_probe_fn=lambda *a: True,
        ) as base_url:
            assert base_url == "http://127.0.0.1:8090"


def test_uvicorn_server_killpg_fallback_to_terminate_on_generic_error():
    """S2I-02: os.killpg genel bir hata verirse doğrudan proc.terminate() ve kill() denenir."""
    fake_proc = MagicMock()
    fake_proc.pid = 66666
    fake_proc.poll.return_value = None

    with patch("subprocess.Popen", return_value=fake_proc), \
         patch("os.killpg", side_effect=PermissionError("Operation not permitted")), \
         patch("socket.socket") as mock_sock:

        mock_sock.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 8091)

        with start_isolated_smoke_uvicorn_server(
            port=8091,
            startup_timeout_sec=0.2,
            tcp_probe_fn=lambda *a: True,
        ) as base_url:
            assert base_url == "http://127.0.0.1:8091"

        assert fake_proc.terminate.called
        assert fake_proc.kill.called
