"""P6/S5/S2-j: Smoke-only cgroup v2 izolasyon altyapısı ve fail-closed mock testleri.

Bu test modülü tamamen ağsız, alt-süreçsiz ve mock tabanlıdır (NO_RUN):
1. Uvicorn-worker 512/1152 bellek uyumsuzluğu Popen öncesi BLOCKED.
2. Canlı 1152 aktivasyonu Popen öncesi BLOCKED.
3. Cgroup v2 delegasyon kapısı eksik (memory veya pids) ise BLOCKED.
4. Leaf yaratma, hard limit (memory.max, memory.swap.max, pids.max) yazımı,
   descendant containment (PID attach) veya cgroup.kill başarısız ise fail-closed BLOCKED.
5. Uvicorn erken çıkışı ve ayrı PGID worker temizliği kanıtlanmadığında PASS yok,
   tanılama kaydı mevcuttur.
6. İlk hata ikinci POST'u engeller (G7 kuralı): en fazla 2 POST, 0 GET /health.
7. İdempotent teardown güvencesi (çoklu çağrı güvenlidir).
8. Inert backend güvenlik sözleşmesi: NO_RUN altında gerçek /sys/fs/cgroup yazımı engellenir.
9. CPU controller delege edilmemişse cpu.max kotası ASLA yazılmaz; per-process RLIMIT_CPU
   ve duvar saati watchdog kullanılır; onaysız sayısal varsayılanlar (384 MiB, 10s, 8 pids) reddedilir.
10. Sabit golden hash'ler ve dondurulmuş kanıtlar korunur.
"""
from __future__ import annotations

import signal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from qit_solver.smoke_cgroup_adapter import (
    CPU_CONTROLLER_AVAILABLE,
    CPU_CONTROLLER_UNAVAILABLE,
    InertCgroupOperationsBackend,
    MockCgroupOperationsBackend,
    SmokeCgroupConfig,
    SmokeCgroupDelegationError,
    SmokeCgroupError,
    SmokeCgroupExecutionBlockedError,
    SmokeCgroupSetupError,
    SmokeCgroupTeardownError,
    SmokeCgroupV2Adapter,
    SmokeProcessCpuWatchdog,
)
from qit_solver.smoke_resource_guard import (
    CANDIDATE_SMOKE_MEMORY_MIB,
    DEFAULT_SMOKE_MEMORY_MIB,
    MIB,
    SmokeResourceGuardError,
    validate_server_execution_guard,
)
from scripts.run_p6_s5_s2_two_run_smoke import (
    GOLDEN_PROBLEM_SHA256,
    SmokeGateError,
    _execute,
    build_smoke_plan,
    build_smoke_problem,
    start_isolated_smoke_uvicorn_server,
)


# =============================================================================
# 1. Ortak Bellek Kapısı (validate_server_execution_guard) Tekil Doğrulama
# =============================================================================

def test_unified_guard_blocks_memory_mismatch_before_popen():
    """Uvicorn RLIMIT_AS ile Worker bellek sınırı eşleşmediğinde fail-closed engellenir."""
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        validate_server_execution_guard(rlimit_as_bytes=512 * MIB, worker_memory_mb=1152)
    assert "Bellek sınırı uyumsuzluğu" in str(exc_info.value)
    assert "512 MiB" in str(exc_info.value)
    assert "1152 MiB" in str(exc_info.value)

    with pytest.raises(SmokeResourceGuardError) as exc_info2:
        validate_server_execution_guard(rlimit_as_bytes=1152 * MIB, worker_memory_mb=512)
    assert "Bellek sınırı uyumsuzluğu" in str(exc_info2.value)


def test_unified_guard_blocks_candidate_1152_active_execution():
    """1152 MiB adayı PREPARATION_ONLY_NOT_INTEGRATED durumundadır; canlı çalıştırma BLOCKED."""
    with pytest.raises(SmokeResourceGuardError) as exc_info:
        validate_server_execution_guard(rlimit_as_bytes=1152 * MIB, worker_memory_mb=1152)
    assert "PREPARATION_ONLY_NOT_INTEGRATED" in str(exc_info.value)
    assert "512 MiB" in str(exc_info.value)


def test_unified_guard_allows_valid_512_mib():
    """Varsayılan 512 MiB sınırı hem Uvicorn hem Worker için sorunsuz onaylanır."""
    # Hata fırlatmamalıdır
    validate_server_execution_guard(rlimit_as_bytes=512 * MIB, worker_memory_mb=512)
    validate_server_execution_guard(rlimit_as_bytes=512 * MIB, worker_memory_mb=None)


# =============================================================================
# 2. Uvicorn Sunucusu Başlatma Yolunda Bellek Uyuşmazlığı ve Popen Engeli
# =============================================================================

def test_uvicorn_server_mismatch_blocks_popen():
    """512/1152 bellek uyuşmazlığında start_isolated_smoke_uvicorn_server Popen çağırmadan engeller."""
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


def test_uvicorn_server_1152_blocks_popen():
    """1152 MiB canlı aktivasyon denemesinde Popen kesinlikle çağrılmaz."""
    with patch("subprocess.Popen") as mock_popen:
        with pytest.raises(SmokeGateError) as exc_info:
            with start_isolated_smoke_uvicorn_server(
                rlimit_as_bytes=1152 * MIB,
                worker_memory_mb=1152,
            ):
                pass
        assert not mock_popen.called
        assert "PREPARATION_ONLY_NOT_INTEGRATED" in str(exc_info.value)


# =============================================================================
# 3. Cgroup v2 Yapılandırması ve Onaysız Sayısal Kotaların Reddi
# =============================================================================

def test_cgroup_config_requires_explicit_numerical_limits():
    """384 MiB, 10s, 8 pids gibi onaysız sayısal varsayılanlar doğrudan kabul edilemez; zorunlu açık girdi."""
    parent = Path("/sys/fs/cgroup/user.slice")

    # memory_max_bytes <= 0 reddedilir
    with pytest.raises(SmokeCgroupError) as exc_info:
        SmokeCgroupConfig(
            leaf_name="test-leaf",
            parent_cgroup_path=parent,
            memory_max_bytes=0,
            pids_max=8,
        )
    assert "memory_max_bytes zorunlu açık pozitif bir tamsayı olmalıdır" in str(exc_info.value)

    # pids_max <= 0 reddedilir
    with pytest.raises(SmokeCgroupError) as exc_info2:
        SmokeCgroupConfig(
            leaf_name="test-leaf",
            parent_cgroup_path=parent,
            memory_max_bytes=512 * MIB,
            pids_max=0,
        )
    assert "pids_max zorunlu açık pozitif bir tamsayı olmalıdır" in str(exc_info2.value)


def test_cgroup_config_enforces_zero_swap():
    """Swap thrashing riskini önlemek için memory.swap.max kesinlikle 0 olmalıdır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    with pytest.raises(SmokeCgroupError) as exc_info:
        SmokeCgroupConfig(
            leaf_name="test-leaf",
            parent_cgroup_path=parent,
            memory_max_bytes=512 * MIB,
            pids_max=8,
            memory_swap_max_bytes=1024,  # Sıfır dışı değer yasak
        )
    assert "memory.swap.max kesinlikle 0 olmalıdır" in str(exc_info.value)


# =============================================================================
# 4. Cgroup v2 Delegasyon ve Eksik Denetleyici Kapıları
# =============================================================================

def test_cgroup_delegation_missing_memory_is_blocked():
    """Memory controller delege edilmemişse setup() fail-closed SmokeCgroupSetupError fırlatır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="test-leaf",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    # Yalnızca pids delege edilmiş, memory eksik
    backend = MockCgroupOperationsBackend(delegated_controllers=["pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with pytest.raises(SmokeCgroupSetupError) as exc_info:
        adapter.setup()
    assert "'memory' denetleyicisi" in str(exc_info.value)
    assert "delege edilmemiştir" in str(exc_info.value)


def test_cgroup_delegation_missing_pids_is_blocked():
    """Pids controller delege edilmemişse setup() fail-closed SmokeCgroupSetupError fırlatır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="test-leaf",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    # Yalnızca memory delege edilmiş, pids eksik
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with pytest.raises(SmokeCgroupSetupError) as exc_info:
        adapter.setup()
    assert "'pids' denetleyicisi" in str(exc_info.value)
    assert "delege edilmemiştir" in str(exc_info.value)


def test_cgroup_delegation_cpu_unavailable_never_claims_cpu_max():
    """CPU controller delege edilmediğinde UNAVAILABLE döner; cpu.max dosyasına yazılmaz."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="test-leaf",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    # Host kanıtı: memory ve pids var, cpu yok
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    leaf = adapter.setup()
    assert leaf == parent / "test-leaf"

    # Yazılan dosyaları incele
    written = {p.name: v for p, v in backend.written_files.items()}
    assert written["memory.max"] == str(512 * MIB)
    assert written["memory.swap.max"] == "0"
    assert written["pids.max"] == "8"
    # cpu.max kesinlikle YAZILMAMIŞTIR
    assert "cpu.max" not in written


# =============================================================================
# 5. Cgroup v2 Yaşam Döngüsü: Leaf Oluşturma, PID Attach, Kill ve İdempotent Teardown
# =============================================================================

def test_cgroup_leaf_creation_and_pid_attach_success():
    """Başarılı cgroup yaşam döngüsü: dizin yaratılır, sınırlar yazılır, PID eklenir, torun temizliği sağlanır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-123",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    # 1. Setup
    leaf = adapter.setup()
    assert leaf in backend.created_dirs
    assert adapter.is_setup is True

    # 2. Attach PID (descendant containment)
    adapter.attach_pid(12345)
    assert adapter.attached_pids == [12345]
    procs = backend.read_procs(leaf)
    assert 12345 in procs

    # 3. Kill
    adapter.kill()
    assert leaf in backend.killed_cgroups

    # 4. Teardown
    adapter.teardown()
    assert adapter.is_torn_down is True
    assert leaf in backend.removed_dirs

    # 5. İdempotent Teardown: Tekrar çağrıldığında çökmemeli
    adapter.teardown()
    assert adapter.is_torn_down is True


def test_cgroup_setup_failure_triggers_fail_closed_teardown():
    """Hard limit yazımı başarısız olursa setup() fail-closed teardown çağırır ve hata fırlatır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-fail",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    # pids.max dosyasına yazarken hata simüle et
    backend = MockCgroupOperationsBackend(
        delegated_controllers=["memory", "pids"],
        fail_on_write_file="pids.max",
    )
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with pytest.raises(SmokeCgroupSetupError) as exc_info:
        adapter.setup()
    assert "Yaprak cgroup v2 kurulumu başarısız oldu" in str(exc_info.value)
    # Fail-closed gereği teardown çağrılmış ve yaprak dizin temizlenmiştir
    assert adapter.leaf_path in backend.removed_dirs


def test_cgroup_attach_failure_triggers_fail_closed_teardown():
    """PID ekleme başarısız olursa attach_pid() teardown çağırır ve SmokeCgroupSetupError fırlatır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-attach-fail",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(
        delegated_controllers=["memory", "pids"],
        fail_on_attach=True,
    )
    adapter = SmokeCgroupV2Adapter(config, backend=backend)
    adapter.setup()

    with pytest.raises(SmokeCgroupSetupError) as exc_info:
        adapter.attach_pid(9999)
    assert "PID 9999 yaprak cgroup'a eklenemedi" in str(exc_info.value)
    assert adapter.leaf_path in backend.removed_dirs


def test_cgroup_kill_failure_raises_teardown_error():
    """cgroup.kill çağrısı başarısız olduğunda SmokeCgroupTeardownError fırlatılır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-kill-fail",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(
        delegated_controllers=["memory", "pids"],
        fail_on_kill=True,
    )
    adapter = SmokeCgroupV2Adapter(config, backend=backend)
    adapter.setup()

    with pytest.raises(SmokeCgroupTeardownError) as exc_info:
        adapter.kill()
    assert "cgroup.kill yürütmesi başarısız" in str(exc_info.value)


# =============================================================================
# 6. NO_RUN Güvenlik Sözleşmesi (Inert Backend)
# =============================================================================

def test_inert_backend_blocks_all_real_cgroup_writes():
    """Varsayılan InertCgroupOperationsBackend NO_RUN gereği gerçek dosya işlemlerini kesinlikle engeller."""
    backend = InertCgroupOperationsBackend()
    path = Path("/sys/fs/cgroup/user.slice/test")

    with pytest.raises(SmokeCgroupExecutionBlockedError):
        backend.create_cgroup_dir(path)

    with pytest.raises(SmokeCgroupExecutionBlockedError):
        backend.write_control_file(path / "memory.max", "536870912")

    with pytest.raises(SmokeCgroupExecutionBlockedError):
        backend.kill_cgroup(path)

    with pytest.raises(SmokeCgroupExecutionBlockedError):
        backend.remove_cgroup_dir(path)


# =============================================================================
# 7. CPU Watchdog ve RLIMIT_CPU Modeli (Requirement 3)
# =============================================================================

def test_smoke_process_cpu_watchdog_model():
    """Unprivileged ortamda CPU controller UNAVAILABLE olduğunda watchdog modeli doğrulanır."""
    watchdog = SmokeProcessCpuWatchdog(
        cpu_budget_seconds=10,
        wall_clock_timeout_seconds=15.0,
    )
    assert watchdog.cpu_budget_seconds == 10
    assert watchdog.wall_clock_timeout_seconds == 15.0
    assert watchdog.cpu_controller_status == CPU_CONTROLLER_UNAVAILABLE

    # Sahte CPU delegasyonu veya pozitif olmayan değer reddedilir
    with pytest.raises(SmokeCgroupError):
        SmokeProcessCpuWatchdog(cpu_budget_seconds=-1, wall_clock_timeout_seconds=15.0)

    with pytest.raises(SmokeCgroupError):
        SmokeProcessCpuWatchdog(
            cpu_budget_seconds=10,
            wall_clock_timeout_seconds=15.0,
            cpu_controller_status=CPU_CONTROLLER_AVAILABLE,  # Unprivileged ortamda sahte AVAILABLE reddedilir
        )


# =============================================================================
# 8. Uvicorn Sunucusu ve Cgroup Adaptörü Entegrasyonu (Dependency Injection)
# =============================================================================

def test_uvicorn_server_with_cgroup_adapter_dependency_injection():
    """Uvicorn sunucusu bağımlılık enjeksiyonu ile verilen cgroup adaptörünü yönetir."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-server-cgroup",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    fake_proc = MagicMock()
    fake_proc.pid = 44444
    is_stopped = False

    def mock_poll():
        return 0 if is_stopped else None

    fake_proc.poll.side_effect = mock_poll

    def mock_killpg_action(pid, sig):
        nonlocal is_stopped
        is_stopped = True

    with patch("subprocess.Popen", return_value=fake_proc) as mock_popen, \
         patch("os.killpg", side_effect=mock_killpg_action), \
         patch("socket.socket") as mock_sock:

        mock_sock.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 8092)

        with start_isolated_smoke_uvicorn_server(
            port=8092,
            startup_timeout_sec=0.2,
            tcp_probe_fn=lambda *a: True,
            cgroup_adapter=adapter,
        ) as base_url:
            assert base_url == "http://127.0.0.1:8092"
            # Cgroup leaf kurulmuş ve PID eklenmiş olmalıdır
            assert adapter.is_setup is True
            assert 44444 in adapter.attached_pids

        # Sunucu kapandığında cgroup teardown edilmiş olmalıdır
        assert adapter.is_torn_down is True


def test_uvicorn_server_cgroup_setup_failure_aborts_before_popen():
    """Cgroup adaptörünün setup() aşamasında başarısız olması durumunda Popen kesinlikle çağrılmaz."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-failing-cgroup",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    # Delegasyon hatası simülasyonu
    backend = MockCgroupOperationsBackend(delegated_controllers=[])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with patch("subprocess.Popen") as mock_popen:
        with pytest.raises(SmokeCgroupSetupError):
            with start_isolated_smoke_uvicorn_server(
                cgroup_adapter=adapter,
            ):
                pass
        assert not mock_popen.called


# =============================================================================
# 9. İstek Bütçesi ve İlk Hata Sonrası İkinci POST Engeli (G7 Kuralı)
# =============================================================================

def test_first_error_aborts_second_post():
    """İlk koşu başarısız olduğunda (G7) ikinci koşu kesinlikle gönderilmez (BLOCKED).

    Bu sayede toplam solve istek sayısı <= 2 korunur ve 0 GET /health gönderilir.
    """
    plan = build_smoke_plan()
    problem = build_smoke_problem()
    import json
    golden_bytes = json.dumps(problem, sort_keys=True).encode()

    call_count = 0

    def mock_failing_post(base_url, payload, timeout):
        nonlocal call_count
        call_count += 1
        # İlk koşu (CP-SAT) 500 hatası ile başarısız olsun
        return 500, {"error": "Simulated failure"}, 10.0, False, "HTTP_500"

    records = _execute(
        plan=plan,
        problem=problem,
        golden_bytes=golden_bytes,
        base_url="http://127.0.0.1:8080",
        post=mock_failing_post,
        is_mock=True,
    )

    # İlk istek gönderildi
    assert call_count == 1
    assert len(records) == 2

    # Koşu 1: FAIL
    assert records[0]["smoke_result"] == "FAIL"

    # Koşu 2: İlk hata nedeniyle BLOCKED (ikinci solve POST isteği ASLA gönderilmedi)
    assert records[1]["smoke_result"] == "NOT_RUN"
    assert records[1]["result_class"] == "BLOCKED_BY_PREVIOUS_FAILURE"
    assert records[1]["evidence_class"] == "NOT_RUN"


def test_golden_problem_digest_and_immutable_evidence_preserved():
    """Problem SHA-256 golden hash'i ve immutable sözleşme değişmemiştir."""
    problem = build_smoke_problem()
    assert problem["sha256"] == GOLDEN_PROBLEM_SHA256
    assert problem["problem_id"] == "cra_n20_balanced_inst101"
