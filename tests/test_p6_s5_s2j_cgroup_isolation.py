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
    SmokeCgroupAtomicIsolationError,
    SmokeCgroupConfig,
    SmokeCgroupDelegationError,
    SmokeCgroupError,
    SmokeCgroupExecutionBlockedError,
    SmokeCgroupPathValidationError,
    SmokeCgroupSetupError,
    SmokeCgroupTeardownError,
    SmokeCgroupV2Adapter,
    SmokeProcessCpuWatchdog,
    simulate_cgroup_server_lifecycle,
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
# 8. Cgroup Adaptörü Simülasyon Ömrü ve Uvicorn Sunucusu Güvenlik Kapısı (S2J-06)
# =============================================================================

def test_uvicorn_server_blocks_cgroup_adapter_fail_closed_even_with_mock_backend():
    """S2J-06: start_isolated_smoke_uvicorn_server mock backend verilse dahi cgroup_adapter'ı reddeder; Popen çağrılmaz."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-server-cgroup-mock-blocked",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with patch("subprocess.Popen") as mock_popen:
        with pytest.raises(SmokeCgroupExecutionBlockedError) as exc_info:
            with start_isolated_smoke_uvicorn_server(
                port=8092,
                cgroup_adapter=adapter,
            ):
                pass

        # Popen kesinlikle ÇAĞRILMAMIŞTIR; gerçek alt-süreç başlatılması engellenmiştir
        assert not mock_popen.called
        assert "S2J-06" in str(exc_info.value)
        assert "gerçek sunucu başlatma yolunda" in str(exc_info.value)


def test_simulate_cgroup_server_lifecycle_pure_mock():
    """S2J-06: Saf bellek-içi simülasyon yardımcısı ile cgroup ömür döngüsü (setup -> attach -> teardown) doğrulanır."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-server-cgroup-sim",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with simulate_cgroup_server_lifecycle(adapter, simulated_pid=44444) as state:
        assert state["simulated_pid"] == 44444
        assert adapter.is_setup is True
        assert 44444 in adapter.attached_pids
        assert 44444 in backend.read_procs(adapter.leaf_path)

    # Simülasyon bittiğinde teardown tamamlanmış ve dizin kaldırılmış olmalıdır
    assert adapter.is_torn_down is True
    assert adapter.leaf_path in backend.removed_dirs


def test_simulate_cgroup_server_lifecycle_setup_failure_aborts():
    """Cgroup adaptörünün setup() aşamasında başarısız olması durumunda simülasyon hata fırlatır."""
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

    with pytest.raises(SmokeCgroupSetupError):
        with simulate_cgroup_server_lifecycle(adapter):
            pass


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


# =============================================================================
# 10. S2J-01 & S2J-05: Teardown Hata Yönetimi, Yaşayan Süreç Koruması ve İdempotent Retry
# =============================================================================

def test_teardown_kill_failure_does_not_remove_cgroup_dir_and_preserves_retry():
    """S2J-05: cgroup.kill hatasında remove_cgroup_dir çağrılmaz, leaf dizini korunur ve retry mümkündür."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-td-kill-fail",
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
    adapter.attach_pid(12345)

    # kill başarısız olunca SmokeCgroupTeardownError fırlatılmalı
    with pytest.raises(SmokeCgroupTeardownError) as exc_info:
        adapter.teardown()

    assert "Yaprak cgroup temizliği başarısız" in str(exc_info.value)
    assert "cgroup.kill başarısız oldu" in str(exc_info.value)
    # S2J-05: kill başarısızsa ASLA remove çağrılmaz, dizin silinmez
    assert adapter.leaf_path not in backend.removed_dirs
    assert adapter.is_torn_down is False
    # Yaşayan süreç cgroup içinde kalmaya devam etmelidir
    assert 12345 in backend.procs_map[adapter.leaf_path]

    # Hata giderildiğinde idempotent retry çağrısı başarılı olmalıdır
    backend.fail_on_kill = False
    adapter.teardown()
    assert adapter.is_torn_down is True
    assert adapter.leaf_path in backend.removed_dirs
    assert adapter.leaf_path not in backend.procs_map


def test_teardown_populated_leaf_with_surviving_pids_blocks_rmdir():
    """S2J-05: kill sonrası yaprakta yaşayan PID varsa (populated leaf) remove_cgroup_dir çağrılmaz."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-td-surviving",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)
    adapter.setup()
    adapter.attach_pid(77777)

    # kill simülasyonunu atlatmış yaşayan süreç simüle et
    backend.kill_cgroup = lambda path: None  # kill çalıştı ama süreç temizlenmedi

    with pytest.raises(SmokeCgroupTeardownError) as exc_info:
        adapter.teardown()

    assert "yaşayan süreçler var" in str(exc_info.value)
    assert "77777" in str(exc_info.value)
    assert adapter.leaf_path not in backend.removed_dirs
    assert adapter.is_torn_down is False


def test_mock_backend_remove_cgroup_dir_raises_ebusy_if_procs_remain():
    """S2J-05: MockCgroupOperationsBackend gerçek Linux çekirdek EBUSY davranışını simüle eder."""
    backend = MockCgroupOperationsBackend()
    leaf = Path("/sys/fs/cgroup/user.slice/test-ebusy")
    backend.create_cgroup_dir(leaf)
    backend.write_control_file(leaf / "cgroup.procs", "9999")

    with pytest.raises(OSError) as exc_info:
        backend.remove_cgroup_dir(leaf)
    assert "EBUSY" in str(exc_info.value)
    assert "9999" in str(exc_info.value)


def test_teardown_remove_dir_failure_raises_and_preserves_retry_state():
    """remove_cgroup_dir hatasında hata gizlenmez, is_torn_down False kalır ve retry mümkündür."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-td-rm-fail",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(
        delegated_controllers=["memory", "pids"],
        fail_on_remove=True,
    )
    adapter = SmokeCgroupV2Adapter(config, backend=backend)
    adapter.setup()

    with pytest.raises(SmokeCgroupTeardownError) as exc_info:
        adapter.teardown()
    assert "Yaprak cgroup temizliği başarısız oldu" in str(exc_info.value)
    assert "remove_dir:" in str(exc_info.value)
    assert adapter.is_torn_down is False

    # Hata giderildiğinde retry başarılı olmalı
    backend.fail_on_remove = False
    adapter.teardown()
    assert adapter.is_torn_down is True
    assert adapter.leaf_path in backend.removed_dirs


# =============================================================================
# 11. S2J-02 & S2J-06: Atomik İzolasyon Eksikliği ve Gerçek Başlatma Yolu Koruması
# =============================================================================

def test_real_or_inert_cgroup_adapter_blocked_by_execution_guard():
    """Gerçek veya eylemsiz cgroup backend'i atomik izolasyon yokluğu ve S2J-06 gereği Popen öncesi engellenir."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-inert",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = InertCgroupOperationsBackend()
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with patch("subprocess.Popen") as mock_popen:
        with pytest.raises(SmokeCgroupExecutionBlockedError) as exc_info:
            with start_isolated_smoke_uvicorn_server(
                port=8094,
                cgroup_adapter=adapter,
            ):
                pass
        # Popen kesinlikle ÇAĞRILMAMIŞTIR
        assert not mock_popen.called
        assert "S2J-06" in str(exc_info.value)


def test_adapter_supports_atomic_pre_exec_isolation_property():
    """Adaptörün supports_atomic_pre_exec_isolation özelliği False olmalıdır (post-Popen kısıtı)."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-prop",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend()
    adapter = SmokeCgroupV2Adapter(config, backend=backend)
    assert adapter.supports_atomic_pre_exec_isolation is False


# =============================================================================
# 12. S2J-03: Setup Sonrası Hatalarda Simülasyon Temizliği ve Hata Görünürlüğü
# =============================================================================

def test_simulate_cgroup_server_lifecycle_bind_failure_triggers_teardown():
    """Socket bind hatası oluştuğunda setup edilmiş cgroup yaprağı dış try/finally ile temizlenir."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-bind-fail",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with pytest.raises(OSError) as exc_info:
        with simulate_cgroup_server_lifecycle(
            adapter,
            simulate_bind_failure=True,
        ):
            pass

    assert "Simulated socket bind failure" in str(exc_info.value)
    # Kurulmuş olan cgroup yaprağı teardown edildi
    assert adapter.leaf_path in backend.removed_dirs
    assert adapter.is_torn_down is True


def test_simulate_cgroup_server_lifecycle_spawn_failure_triggers_teardown():
    """Spawn hatasında simülasyon çıkışında cgroup teardown edilir."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-leaf-tmp-fail",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(delegated_controllers=["memory", "pids"])
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with pytest.raises(OSError) as exc_info:
        with simulate_cgroup_server_lifecycle(
            adapter,
            simulate_spawn_failure=True,
        ):
            pass

    assert "Simulated subprocess spawn failure" in str(exc_info.value)
    assert adapter.leaf_path in backend.removed_dirs
    assert adapter.is_torn_down is True


def test_simulate_cgroup_server_lifecycle_surfaces_teardown_error():
    """Simülasyon kapanışında cgroup teardown hatası olursa fail-closed yükseltilir."""
    parent = Path("/sys/fs/cgroup/user.slice")
    config = SmokeCgroupConfig(
        leaf_name="smoke-server-td-fail",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    backend = MockCgroupOperationsBackend(
        delegated_controllers=["memory", "pids"],
        fail_on_remove=True,
    )
    adapter = SmokeCgroupV2Adapter(config, backend=backend)

    with pytest.raises(SmokeCgroupTeardownError) as exc_info:
        with simulate_cgroup_server_lifecycle(adapter):
            pass

    assert "Yaprak cgroup temizliği başarısız oldu" in str(exc_info.value)
    assert "remove_dir:" in str(exc_info.value)
    assert adapter.is_torn_down is False


# =============================================================================
# 13. S2J-04: Cgroup Dizin Yolu Doğrulama ve Sentetik Mock Sınıflandırması
# =============================================================================

def test_cgroup_config_validates_leaf_name_path_traversal_and_separators():
    """leaf_name dizin kaçışı ('..', '/', '\\') veya geçersiz karakter içerdiğinde SmokeCgroupPathValidationError fırlatır."""
    parent = Path("/sys/fs/cgroup/user.slice")

    # Path traversal (..)
    with pytest.raises(SmokeCgroupPathValidationError) as exc1:
        SmokeCgroupConfig(
            leaf_name="../escape",
            parent_cgroup_path=parent,
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "geçersiz karakterler veya path traversal" in str(exc1.value)

    # Mutlak yol
    with pytest.raises(SmokeCgroupPathValidationError) as exc2:
        SmokeCgroupConfig(
            leaf_name="/sys/fs/cgroup/escape",
            parent_cgroup_path=parent,
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "geçersiz karakterler veya path traversal" in str(exc2.value)

    # Alt dizin ayracı
    with pytest.raises(SmokeCgroupPathValidationError) as exc3:
        SmokeCgroupConfig(
            leaf_name="sub/leaf",
            parent_cgroup_path=parent,
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "geçersiz karakterler veya path traversal" in str(exc3.value)

    # '.' veya '..'
    with pytest.raises(SmokeCgroupPathValidationError) as exc4:
        SmokeCgroupConfig(
            leaf_name=".",
            parent_cgroup_path=parent,
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "geçersiz karakterler veya path traversal" in str(exc4.value)

    # Geçersiz karakterler (boşluk)
    with pytest.raises(SmokeCgroupPathValidationError) as exc5:
        SmokeCgroupConfig(
            leaf_name="invalid leaf name",
            parent_cgroup_path=parent,
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "geçersiz format" in str(exc5.value)

    # Geçerli leaf name sorunsuz çalışmalı
    cfg = SmokeCgroupConfig(
        leaf_name="smoke-leaf_01.slice",
        parent_cgroup_path=parent,
        memory_max_bytes=512 * MIB,
        pids_max=8,
    )
    assert cfg.leaf_name == "smoke-leaf_01.slice"


def test_cgroup_config_validates_parent_cgroup_path():
    """parent_cgroup_path göreli (relative) veya '..' içerdiğinde SmokeCgroupPathValidationError fırlatır."""
    # Göreli yol
    with pytest.raises(SmokeCgroupPathValidationError) as exc1:
        SmokeCgroupConfig(
            leaf_name="valid-leaf",
            parent_cgroup_path=Path("relative/path"),
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "mutlak (absolute) bir yol olmalıdır" in str(exc1.value)

    # '..' içeren yol
    with pytest.raises(SmokeCgroupPathValidationError) as exc2:
        SmokeCgroupConfig(
            leaf_name="valid-leaf",
            parent_cgroup_path=Path("/sys/fs/../cgroup"),
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "'..' içeremez" in str(exc2.value)

    # Path nesnesi olmayan girdi
    with pytest.raises(SmokeCgroupPathValidationError) as exc3:
        SmokeCgroupConfig(
            leaf_name="valid-leaf",
            parent_cgroup_path="/sys/fs/cgroup",  # type: ignore
            memory_max_bytes=512 * MIB,
            pids_max=8,
        )
    assert "bir Path nesnesi olmalıdır" in str(exc3.value)


def test_mock_backend_classified_as_synthetic_simulation():
    """Mock backend açıkça simülasyon olarak sınıflandırılmalı ve inert backend ile ayrılmalıdır."""
    mock_b = MockCgroupOperationsBackend()
    assert mock_b.is_simulation is True
    assert mock_b.is_mock is True

    inert_b = InertCgroupOperationsBackend()
    assert inert_b.is_simulation is False
    assert inert_b.is_mock is False
