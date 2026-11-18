"""P6/S5/S2-l: Transient systemd servis adaptörü, bounded stdio ve fail-closed mock testleri.

Bu test modülü tamamen ağsız, alt-süreçsiz, D-Bus'sız ve saf bellek mock tabanlıdır (NO_RUN):
1. Inert backend sözleşmesi: NO_RUN altında gerçek systemd, D-Bus, systemctl ve cgroup çağrıları engellenir.
2. Statik servis sözleşmesi ve 512/1152 fail-closed kuralları: 1152 MiB adayı kesin BLOCKED.
3. Bounded stdio: limit+1 bayt, EOF, tek katı JSON çerçevesi, trailing bytes, bozuk JSON,
   stderr 2048 baytlık ring buffer, backpressure ve zaman aşımı.
4. Birim kimliği ve yaşam döngüsü: systemd-run --wait çıkış kodu aldatmacasına karşı
   ExecMainCode/ExecMainStatus/Result doğrulaması; --collect auto-GC yarış durumu;
   reset-failed'in GC garanti etmediği kanıtı.
5. Hiyerarşik cgroup.events populated=0 ile doğrulanmış temizlik: yetkisiz cgroup yolu,
   stale path, populated=1 (yaşayan torun süreçler), StopUnit başarısızlığı.
6. Kapasite ve slot yönetimi: İlk hatada ikinci POST yok (G7), en fazla 2 istek (G8),
   golden SHA korunumu.
"""
from __future__ import annotations

import asyncio
import json
import pytest

from qit_solver.smoke_systemd_adapter import (
    AUTHORIZED_CGROUP_BASE,
    CANDIDATE_1152_MIB_BYTES,
    CPU_CONTROLLER_AVAILABLE,
    CPU_CONTROLLER_UNAVAILABLE,
    DEFAULT_SYSTEMD_MEMORY_MAX_BYTES,
    PROPOSED_CANDIDATE_STDERR_LIMIT_BYTES,
    PROPOSED_CANDIDATE_STDIN_LIMIT_BYTES,
    PROPOSED_CANDIDATE_STDOUT_LIMIT_BYTES,
    STATUS_CANDIDATE_1152_BLOCKED,
    STATUS_CLEANUP_UNVERIFIED,
    STATUS_CLEANUP_VERIFIED,
    STATUS_NO_SLOT_RELEASE,
    STATUS_PROPOSED_CANDIDATE_UNAPPROVED,
    STATUS_SLOT_BLOCKED,
    STATUS_SLOT_RELEASED,
    STDERR_DIAGNOSTIC_BUFFER_SIZE,
    BoundedStdioResult,
    CgroupEventsStatus,
    CleanupVerificationReport,
    InertSystemdOperationsBackend,
    InvalidJsonResponseError,
    MockSystemdOperationsBackend,
    SmokeSystemdAdapter,
    SmokeSystemdBlockedError,
    SmokeSystemdCleanupUnverifiedError,
    SmokeSystemdContractError,
    SmokeSystemdError,
    SmokeSystemdExecutionBlockedError,
    SmokeSystemdNoSuchUnitError,
    SmokeSystemdSlotBlockedError,
    SmokeSystemdStdioError,
    SmokeSystemdStopUnitError,
    SmokeSystemdUnitValidationError,
    StderrLimitExceededError,
    StdinLimitExceededError,
    StdoutLimitExceededError,
    StdioCancellationError,
    StdioTimeoutError,
    StopUnitResult,
    SystemdOperationsBackend,
    SystemdServiceContract,
    SystemdSlotManager,
    TrailingBytesError,
    UnitProperties,
    async_read_bounded_stream,
    async_run_bounded_stdio_streams_mock,
    parse_strict_single_json_frame,
    process_bounded_stdio_mock,
    validate_cgroup_path_authority,
    validate_systemd_service_contract,
    validate_unit_name,
    verify_unit_exit_integrity,
)
from scripts.run_p6_s5_s2_two_run_smoke import GOLDEN_PROBLEM_SHA256


# =============================================================================
# 1. Inert Backend Güvenlik Testleri (InertSystemdOperationsBackend)
# =============================================================================

def test_inert_backend_blocks_all_transient_service_creations():
    """Inert backend transient servis oluşturma çağrısını NO_RUN kapsamında engeller."""
    backend = InertSystemdOperationsBackend()
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    with pytest.raises(SmokeSystemdExecutionBlockedError) as exc_info:
        backend.create_transient_service(contract, ["python3", "-m", "qit_solver"])
    assert "NO_RUN" in str(exc_info.value)
    assert "transient servis oluşturma engellenmiştir" in str(exc_info.value)


def test_inert_backend_blocks_all_dbus_queries():
    """Inert backend D-Bus birim özellik sorgularını NO_RUN kapsamında engeller."""
    backend = InertSystemdOperationsBackend()
    with pytest.raises(SmokeSystemdExecutionBlockedError) as exc_info:
        backend.query_unit_properties("qit-solver-12345678.service")
    assert "NO_RUN" in str(exc_info.value)
    assert "D-Bus" in str(exc_info.value)


def test_inert_backend_blocks_stop_unit():
    """Inert backend StopUnit D-Bus çağrısını NO_RUN kapsamında engeller."""
    backend = InertSystemdOperationsBackend()
    with pytest.raises(SmokeSystemdExecutionBlockedError) as exc_info:
        backend.stop_unit("qit-solver-12345678.service")
    assert "NO_RUN" in str(exc_info.value)
    assert "StopUnit" in str(exc_info.value)


def test_inert_backend_blocks_reset_failed():
    """Inert backend systemctl reset-failed çağrısını NO_RUN kapsamında engeller."""
    backend = InertSystemdOperationsBackend()
    with pytest.raises(SmokeSystemdExecutionBlockedError) as exc_info:
        backend.reset_failed("qit-solver-12345678.service")
    assert "NO_RUN" in str(exc_info.value)
    assert "reset-failed" in str(exc_info.value)


def test_inert_backend_blocks_cgroup_events_access():
    """Inert backend cgroup.events dosya sistemi erişimini NO_RUN kapsamında engeller."""
    backend = InertSystemdOperationsBackend()
    with pytest.raises(SmokeSystemdExecutionBlockedError) as exc_info:
        backend.check_cgroup_events("/sys/fs/cgroup/fake", "qit-solver-12345678.service")
    assert "NO_RUN" in str(exc_info.value)
    assert "cgroup" in str(exc_info.value)


def test_smoke_systemd_adapter_defaults_to_inert_backend():
    """SmokeSystemdAdapter parametresiz başlatıldığında eylemsiz backend kullanmalıdır."""
    adapter = SmokeSystemdAdapter()
    assert isinstance(adapter.backend, InertSystemdOperationsBackend)
    with pytest.raises(SmokeSystemdExecutionBlockedError):
        adapter.verify_and_cleanup_unit(
            "qit-solver-12345678.service",
            f"{AUTHORIZED_CGROUP_BASE}/qit-solver-12345678.service",
        )


# =============================================================================
# 2. Statik Servis Sözleşmesi ve 512/1152 Sınır Testleri
# =============================================================================

def test_validate_unit_name_accepts_canonical_names():
    """Kanonik regex şablonuna uyan birim adları kabul edilir."""
    validate_unit_name("qit-solver-12345678.service")
    validate_unit_name("qit-solver-abcdef01-2345-6789.service")
    validate_unit_name("qit-solver-test_unit_01.service")


def test_validate_unit_name_rejects_injection_and_path_traversal():
    """Kabuk meta-karakterleri veya yol geçişi içeren adlar fail-closed reddedilir."""
    invalid_names = [
        "qit-solver-12345678;rm -rf.service",
        "qit-solver-12345678`whoami`.service",
        "qit-solver-$(id).service",
        "qit-solver-12345678|cat.service",
        "../qit-solver-12345678.service",
        "qit-solver-1234/5678.service",
        "qit-solver-1234 5678.service",
        "qit-solver-1234\n5678.service",
        "bad-prefix-12345678.service",
        "qit-solver-short.service",  # 8 karakterden kısa
        "",
    ]
    for name in invalid_names:
        with pytest.raises(SmokeSystemdUnitValidationError):
            validate_unit_name(name)


def test_validate_cgroup_path_authority():
    """Cgroup yolunun yetkili dizin ve doğru birim adıyla eşleşmesi doğrulanır."""
    valid_path = f"{AUTHORIZED_CGROUP_BASE}/qit-solver-12345678.service"
    validate_cgroup_path_authority(valid_path, "qit-solver-12345678.service")

    # Mismatched unit name
    with pytest.raises(SmokeSystemdUnitValidationError) as exc1:
        validate_cgroup_path_authority(valid_path, "qit-solver-87654321.service")
    assert "eşleşmiyor" in str(exc1.value)

    # Unauthorized root/base path
    with pytest.raises(SmokeSystemdUnitValidationError) as exc2:
        validate_cgroup_path_authority(
            "/sys/fs/cgroup/system.slice/qit-solver-12345678.service",
            "qit-solver-12345678.service",
        )
    assert "yetkili taban dizin" in str(exc2.value)


def test_contract_blocks_1152_mib_active_candidate():
    """1152 MiB adayı is_candidate_1152_active=True durumunda kesin BLOCKED fırlatır."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        is_candidate_1152_active=True,
    )
    with pytest.raises(SmokeSystemdBlockedError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "1152 MiB adayı CANDIDATE_1152_BLOCKED" in str(exc_info.value)


def test_contract_blocks_1152_mib_memory_limit():
    """Bellek tavanı 1152 MiB olduğunda fail-closed reddedilir."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        memory_max_bytes=CANDIDATE_1152_MIB_BYTES,
    )
    with pytest.raises(SmokeSystemdBlockedError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "1152 MiB tavanındadır" in str(exc_info.value)


def test_contract_blocks_as_limit_exceeding_512_mib():
    """LimitAS 512 MiB üzerine çıktığında fail-closed reddedilir."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        limit_as_bytes=600 * 1024 * 1024,
    )
    with pytest.raises(SmokeSystemdBlockedError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "varsayılan 512 MiB sınırını aşıyor" in str(exc_info.value)


def test_contract_enforces_zero_swap():
    """MemorySwapMax != 0 olduğunda sözleşme ihlali fırlatılır."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        memory_swap_max_bytes=100 * 1024 * 1024,
    )
    with pytest.raises(SmokeSystemdContractError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "MemorySwapMax 0 olmalıdır" in str(exc_info.value)


def test_contract_enforces_control_group_kill_mode():
    """KillMode 'control-group' dışındaysa (örn. 'process') sözleşme ihlali fırlatılır."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        kill_mode="process",
    )
    with pytest.raises(SmokeSystemdContractError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "KillMode 'control-group' olmalıdır" in str(exc_info.value)


def test_contract_blocks_false_cpu_controller_claim():
    """Host unprivileged ortamda CPU controller AVAILABLE gösterilemez."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        cpu_controller_status=CPU_CONTROLLER_AVAILABLE,
    )
    with pytest.raises(SmokeSystemdContractError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "CPU controller delege edilmemiştir" in str(exc_info.value)


def test_contract_enforces_type_exec():
    """Birim tipi 'exec' dışında ise reddedilir."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        unit_type="simple",
    )
    with pytest.raises(SmokeSystemdContractError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "Transient servis tipi 'exec' olmalıdır" in str(exc_info.value)


# =============================================================================
# 3. Sınırlı Stdio (Bounded Stdio) Testleri
# =============================================================================

def test_parse_strict_single_json_frame_success():
    """Geçerli tek JSON çerçevesi başarıyla çözülür."""
    payload = json.dumps({"status": "optimal", "objective": 12.5}).encode("utf-8")
    parsed = parse_strict_single_json_frame(payload)
    assert parsed["status"] == "optimal"
    assert parsed["objective"] == 12.5


def test_parse_strict_single_json_frame_trailing_bytes():
    """JSON yanıtı sonrasında artık baytlar veya loglar varsa TrailingBytesError fırlatılır."""
    valid_json = json.dumps({"status": "optimal"}).encode("utf-8")
    dirty_payload = valid_json + b"\nEXTRA_LOG_LINE: completed"
    with pytest.raises(TrailingBytesError) as exc_info:
        parse_strict_single_json_frame(dirty_payload)
    assert "fazlalık baytlar tespit edildi" in str(exc_info.value)


def test_parse_strict_single_json_frame_multiple_frames():
    """Birden fazla JSON nesnesi arka arkaya geldiğinde TrailingBytesError fırlatılır."""
    two_frames = b'{"status": "ok"}{"status": "second"}'
    with pytest.raises(TrailingBytesError) as exc_info:
        parse_strict_single_json_frame(two_frames)
    assert "fazlalık baytlar tespit edildi" in str(exc_info.value)


def test_parse_strict_single_json_frame_malformed_json():
    """Bozuk veya yarım kalmış JSON fail-closed InvalidJsonResponseError fırlatılır."""
    malformed = b'{"status": "optimal", "objective": '
    with pytest.raises(InvalidJsonResponseError) as exc_info:
        parse_strict_single_json_frame(malformed)
    assert "Geçersiz veya bozuk JSON" in str(exc_info.value)


def test_parse_strict_single_json_frame_empty_or_whitespace():
    """Boş veya yalnızca boşluk içeren stdout fail-closed reddedilir."""
    with pytest.raises(InvalidJsonResponseError):
        parse_strict_single_json_frame(b"")
    with pytest.raises(InvalidJsonResponseError):
        parse_strict_single_json_frame(b"   \n  \t  ")


def test_parse_strict_single_json_frame_non_dict():
    """JSON çıktısı sözlük dışında (örn. liste veya skalar) ise reddedilir."""
    with pytest.raises(InvalidJsonResponseError) as exc_info:
        parse_strict_single_json_frame(b"[1, 2, 3]")
    assert "sözlük (dict) tipinde olmalıdır" in str(exc_info.value)


def test_process_bounded_stdio_stdout_limit_plus_one_overflow():
    """Stdout tavanı aşıldığında (limit+1) derhal StdoutLimitExceededError fırlatılır."""
    limit = 100
    data = b"x" * (limit + 1)
    with pytest.raises(StdoutLimitExceededError) as exc_info:
        process_bounded_stdio_mock(
            stdout_data=data,
            stderr_data=b"",
            stdout_limit_bytes=limit,
            stderr_limit_bytes=1000,
        )
    assert "Stdout çıktı sınırı (100 bayt) aşıldı" in str(exc_info.value)


def test_process_bounded_stdio_stderr_diagnostic_ring_buffer():
    """Stderr 2048 baytı aştığında toplam hacim korunur, ring buffer son 2048 baytı saklar."""
    prefix = b"P" * 10000
    suffix = b"DIAGNOSTIC_MARKER_MEMORY_ERROR"
    total_data = prefix + suffix  # 10030 bayt
    result = process_bounded_stdio_mock(
        stdout_data=json.dumps({"status": "ok"}).encode("utf-8"),
        stderr_data=total_data,
        stdout_limit_bytes=20000,
        stderr_limit_bytes=None,  # toplam tavan yok, tanı ring buffer doğrulaması
        allow_unbounded=True,
        diagnostic_buffer_size=STDERR_DIAGNOSTIC_BUFFER_SIZE,
    )
    assert result.stderr_total_bytes == len(total_data)
    assert len(result.stderr_diagnostic) == STDERR_DIAGNOSTIC_BUFFER_SIZE
    assert b"DIAGNOSTIC_MARKER_MEMORY_ERROR" in result.stderr_diagnostic
    # İlk kısımlar deque'den atılmış olmalı
    assert result.stderr_diagnostic.startswith(b"P")


def test_process_bounded_stdio_stderr_limit_exceeded():
    """Stderr toplam tavanı aşıldığında StderrLimitExceededError fırlatılır."""
    limit = 1000
    data = b"E" * (limit + 50)
    with pytest.raises(StderrLimitExceededError) as exc_info:
        process_bounded_stdio_mock(
            stdout_data=json.dumps({"status": "ok"}).encode("utf-8"),
            stderr_data=data,
            stdout_limit_bytes=20000,
            stderr_limit_bytes=limit,
        )
    assert "Stderr çıktı sınırı (1000 bayt) aşıldı" in str(exc_info.value)


def test_process_bounded_stdio_timeout_and_cancel():
    """Zaman aşımı veya iptal simülasyonunda ilgili fail-closed hatalar üretilir."""
    with pytest.raises(StdioTimeoutError):
        process_bounded_stdio_mock(
            stdout_data=b"{}",
            stderr_data=b"",
            stdout_limit_bytes=1000,
            stderr_limit_bytes=1000,
            simulate_timeout=True,
        )

    with pytest.raises(StdioCancellationError):
        process_bounded_stdio_mock(
            stdout_data=b"{}",
            stderr_data=b"",
            stdout_limit_bytes=1000,
            stderr_limit_bytes=1000,
            simulate_cancel=True,
        )


def test_async_read_bounded_stream_limit_enforcement():
    """async_read_bounded_stream async reader üzerinden limit kontrolünü doğrular."""
    async def _run():
        reader = asyncio.StreamReader()
        reader.feed_data(b"Hello World Long Stream Data")
        reader.feed_eof()

        # Limit = 10 bayt; feed_data 28 bayt olduğunda aşım fırlatılmalıdır
        with pytest.raises(StdoutLimitExceededError) as exc_info:
            await async_read_bounded_stream(reader, limit_bytes=10, is_stderr=False)
        assert "Stdout çıktı sınırı" in str(exc_info.value)

    asyncio.run(_run())


# =============================================================================
# 4. Birim Kimliği, Yaşam Döngüsü ve systemd-run --wait Testleri
# =============================================================================

def test_verify_unit_exit_integrity_client_exit_code_deception():
    """İstemci çıkış kodu 0 olsa dahi Result veya ExecMainStatus başarısızsa FAIL olmalıdır."""
    # Senaryo 1: client code = 0, fakat Result = "oom-kill"
    props_oom = UnitProperties(
        unit_name="qit-solver-12345678.service",
        active_state="inactive",
        sub_state="dead",
        exec_main_code="killed",
        exec_main_status=137,
        result="oom-kill",
    )
    ok, reason = verify_unit_exit_integrity(props_oom, client_exit_code=0)
    assert not ok
    assert "ExecMainCode 'exited' değil" in reason

    # Senaryo 2: client code = 0, exec_main_code = "exited", fakat exec_main_status = 1
    props_err = UnitProperties(
        unit_name="qit-solver-12345678.service",
        active_state="inactive",
        sub_state="dead",
        exec_main_code="exited",
        exec_main_status=1,
        result="exit-code",
    )
    ok, reason = verify_unit_exit_integrity(props_err, client_exit_code=0)
    assert not ok
    assert "ExecMainStatus sıfır değil" in reason

    # Senaryo 3: Tüm kontroller başarılı
    props_ok = UnitProperties(
        unit_name="qit-solver-12345678.service",
        active_state="inactive",
        sub_state="dead",
        exec_main_code="exited",
        exec_main_status=0,
        result="success",
    )
    ok, reason = verify_unit_exit_integrity(props_ok, client_exit_code=0)
    assert ok
    assert reason == "EXIT_SUCCESS_VERIFIED"


def test_collect_mode_auto_gc_race_leads_to_cleanup_unverified():
    """--collect aktifken birimin erkenden kaybolması (auto-GC yarışı) CLEANUP_UNVERIFIED üretir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        collect_mode="--collect",
    )
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    # Süreç bitti ve --collect nedeniyle systemd birimi anında sildi (auto-GC)
    backend.simulate_process_exit(unit_name, trigger_auto_gc=True)

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "auto-GC race" in str(report.failure_reason)


def test_reset_failed_does_not_guarantee_gc():
    """systemctl reset-failed komutunun is_gc_guaranteed=False olduğu kanıtlanır."""
    backend = MockSystemdOperationsBackend()
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])

    res = backend.reset_failed(unit_name)
    assert res.success is True
    assert res.is_gc_guaranteed is False  # reset-failed GC garanti etmez!


# =============================================================================
# 5. Fail-Closed Temizlik (cgroup.events populated=0) ve Slot Yönetimi Testleri
# =============================================================================

def test_cleanup_unverified_when_nested_descendants_alive():
    """ActiveState=inactive olsa dahi cgroup.events populated=1 ise temizlik reddedilir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    # Süreç çıktı ama torun süreçler hayatta (populated=1)
    backend.simulate_process_exit(
        unit_name,
        exec_main_code="exited",
        exec_main_status=0,
        result="success",
        populated=1,
    )

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "populated != 0" in str(report.failure_reason)


def test_cleanup_unverified_on_mismatched_or_stale_cgroup_path():
    """Yanlış veya başka bir birime ait cgroup yolu verildiğinde CLEANUP_UNVERIFIED döner."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])

    # Farklı birim son eki taşıyan bayat yol
    stale_path = f"{AUTHORIZED_CGROUP_BASE}/qit-solver-99999999.service"
    with pytest.raises(SmokeSystemdUnitValidationError) as exc_info:
        adapter.verify_and_cleanup_unit(unit_name, stale_path)
    assert "eşleşmiyor" in str(exc_info.value)


def test_cleanup_unverified_on_stop_unit_failure():
    """StopUnit D-Bus çağrısı başarısız olduğunda slot salınmaz (NO_SLOT_RELEASE)."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.stop_failures.add(unit_name)

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "StopUnit failed" in str(report.failure_reason)


def test_cleanup_verified_success_releases_slot():
    """populated=0, doğru yetkili cgroup yolu ve başarılı StopUnit sonrası slot salınır."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    # Süreç tamamen sonlandı; torun kalmadı (populated=0)
    backend.simulate_process_exit(unit_name, populated=0)

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_VERIFIED
    assert report.slot_action == STATUS_SLOT_RELEASED
    assert report.cgroup_events_populated == 0
    assert report.failure_reason is None


def test_slot_manager_first_failure_blocks_second_post_g7():
    """İlk solve isteğinde temizlik veya çalışma hatası olursa ikinci POST engellenir (G7 kuralı)."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    slot_mgr = SystemdSlotManager(adapter=adapter, max_requests=2)

    # 1. İstek slotu alır
    slot_mgr.acquire_slot()

    # Birim oluşturulur
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    # 1. İstekte temizlik başarısız olur (populated=1)
    backend.simulate_process_exit(unit_name, populated=1)
    with pytest.raises(SmokeSystemdCleanupUnverifiedError):
        slot_mgr.release_slot_verified(unit_name, cgroup_path)

    assert slot_mgr.slot_blocked is True

    # 2. İstek denenir -> G7 fail-closed engellemesi
    with pytest.raises(SmokeSystemdSlotBlockedError) as exc_info:
        slot_mgr.acquire_slot()
    assert "Slot kilitli (SLOT_BLOCKED)" in str(exc_info.value)
    assert "ikinci istek engellendi (G7 kuralı)" in str(exc_info.value)


def test_slot_manager_enforces_max_two_requests_budget_g8():
    """İki istek başarıyla tamamlansa dahi üçüncü istek G8 uyarınca engellenir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    slot_mgr = SystemdSlotManager(adapter=adapter, max_requests=2)

    # İstek 1
    slot_mgr.acquire_slot()
    c1 = SystemdServiceContract(unit_name="qit-solver-11111111.service")
    u1 = backend.create_transient_service(c1, ["python3"])
    p1 = f"{AUTHORIZED_CGROUP_BASE}/{u1}"
    backend.simulate_process_exit(u1, populated=0)
    slot_mgr.release_slot_verified(u1, p1)

    # İstek 2
    slot_mgr.acquire_slot()
    c2 = SystemdServiceContract(unit_name="qit-solver-22222222.service")
    u2 = backend.create_transient_service(c2, ["python3"])
    p2 = f"{AUTHORIZED_CGROUP_BASE}/{u2}"
    backend.simulate_process_exit(u2, populated=0)
    slot_mgr.release_slot_verified(u2, p2)

    # İstek 3 -> Bütçe aşımı (G8)
    with pytest.raises(SmokeSystemdSlotBlockedError) as exc_info:
        slot_mgr.acquire_slot()
    assert "Maksimum istek bütçesi (2) aşıldı (G8 kuralı)" in str(exc_info.value)


def test_golden_problem_sha_integrity():
    """G5 golden problem SHA-256 bütünlüğü değişmez ve korunur."""
    assert GOLDEN_PROBLEM_SHA256 == "db9d68444ca2c202d05b9aa93c4008a4fbc822f16cbb885a4a437a27d75269a1"


# =============================================================================
# 7. S2L-01 Negatif Testleri: Eksik Unit Kimliği, Kötü Stop Cevabı, Durum Denetimleri
# =============================================================================

def test_cleanup_unverified_on_stop_unit_wrong_unit_name():
    """S2L-01: StopUnit cevabında yanlış servis kimliği döndüğünde temizlik başarısız sayılır."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    # Yanlış unit_name içeren StopUnit yanıtı
    backend.stop_responses[unit_name] = StopUnitResult(
        success=True,
        unit_name="qit-solver-wrong999.service",
        job_path="/org/freedesktop/systemd1/job/1",
    )

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "StopUnit returned mismatched unit_name" in str(report.failure_reason)


def test_cleanup_unverified_on_stop_unit_success_false():
    """S2L-01: StopUnit success=False döndürdüğünde slot salınamaz."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.stop_responses[unit_name] = StopUnitResult(
        success=False,
        unit_name=unit_name,
        job_path="/org/freedesktop/systemd1/job/1",
        error="D-Bus Method Error",
    )

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "StopUnit returned success=False" in str(report.failure_reason)


def test_cleanup_unverified_on_stop_unit_missing_or_invalid_job_path():
    """S2L-01: StopUnit job_path boş veya geçersizse fail-closed reddedilir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.stop_responses[unit_name] = StopUnitResult(
        success=True,
        unit_name=unit_name,
        job_path="",  # boş geçersiz yol
    )

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "job path missing or invalid" in str(report.failure_reason)


def test_cleanup_unverified_when_unit_vanishes_after_stop():
    """S2L-01: StopUnit sonrası birim erkenden kaybolursa (vanished) FAIL-CLOSED CLEANUP_UNVERIFIED döner."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    # StopUnit çağrısı başarılı ancak hemen sonrasında D-Bus üzerinde birim kayboluyor
    backend.vanish_after_stop.add(unit_name)

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.active_state == "vanished"
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "Unit vanished / disappeared" in str(report.failure_reason)


def test_cleanup_unverified_when_unit_still_active_after_stop():
    """S2L-01: StopUnit sonrasında birim hâlâ active/running ise CLEANUP_UNVERIFIED döner."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.remain_active_after_stop.add(unit_name)

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "still active/running after stop" in str(report.failure_reason)


def test_cleanup_unverified_on_initial_cgroup_snapshot_mismatch():
    """S2L-01: İlk sorguda birimin control_group snapshot'ı boş veya uyuşmazsa slot salınamaz."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    # Birim özellikleri manipüle edilsin (başka cgroup yolu)
    backend.units[unit_name].control_group = f"{AUTHORIZED_CGROUP_BASE}/other.service"

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "ControlGroup snapshot mismatch" in str(report.failure_reason)


# =============================================================================
# 8. S2L-02 Negatif Testleri: Katı Yol Doğrulama, Prefix Sahteciliği ve Normalizasyon
# =============================================================================

def test_validate_cgroup_path_authority_rejects_prefix_forgery():
    """S2L-02: 'app.slice-malicious' gibi yetkisiz prefix sahtecilikleri reddedilir."""
    forgery_path = f"{AUTHORIZED_CGROUP_BASE}-malicious/qit-solver-12345678.service"
    with pytest.raises(SmokeSystemdUnitValidationError) as exc_info:
        validate_cgroup_path_authority(forgery_path, "qit-solver-12345678.service")
    assert "yetkili taban dizin ile birebir eşleşmiyor" in str(exc_info.value)


def test_validate_cgroup_path_authority_rejects_extra_subdirectories():
    """S2L-02: Yetkili dizin ile birim adı arasına eklenmiş alt dizinler reddedilir."""
    extra_path = f"{AUTHORIZED_CGROUP_BASE}/nested/sub/qit-solver-12345678.service"
    with pytest.raises(SmokeSystemdUnitValidationError) as exc_info:
        validate_cgroup_path_authority(extra_path, "qit-solver-12345678.service")
    assert "yetkili taban dizin ile birebir eşleşmiyor" in str(exc_info.value)


def test_validate_cgroup_path_authority_rejects_traversal_and_unnormalized_paths():
    """S2L-02: Dizin geçişi (..), göreli (.) ve çift bölü içeren yollar fail-closed reddedilir."""
    invalid_paths = [
        f"{AUTHORIZED_CGROUP_BASE}/../app.slice/qit-solver-12345678.service",
        f"{AUTHORIZED_CGROUP_BASE}/./qit-solver-12345678.service",
        f"{AUTHORIZED_CGROUP_BASE}//qit-solver-12345678.service",
        f"{AUTHORIZED_CGROUP_BASE}/qit-solver-12345678.service/",
        f"relative/{AUTHORIZED_CGROUP_BASE}/qit-solver-12345678.service",
    ]
    for path in invalid_paths:
        with pytest.raises(SmokeSystemdUnitValidationError):
            validate_cgroup_path_authority(path, "qit-solver-12345678.service")


def test_validate_cgroup_path_authority_configurable_root():
    """S2L-02: UID=1000 bağımlılığı yerine yapılandırılabilir yetkili taban kökü desteklenir."""
    custom_base = "/sys/fs/cgroup/user.slice/user-2000.slice/user@2000.service/app.slice"
    valid_path = f"{custom_base}/qit-solver-12345678.service"

    # Doğru taban ile başarılı
    validate_cgroup_path_authority(
        valid_path,
        "qit-solver-12345678.service",
        authorized_base=custom_base,
    )

    # Taban uyuşmazlığı durumunda ret
    with pytest.raises(SmokeSystemdUnitValidationError):
        validate_cgroup_path_authority(
            valid_path,
            "qit-solver-12345678.service",
            authorized_base=AUTHORIZED_CGROUP_BASE,
        )


# =============================================================================
# 9. S2L-03 Negatif Testleri: Sınırlı Stdio, Stdin Limitleri ve Çift Akış Okuyucu
# =============================================================================

def test_async_read_bounded_stream_rejects_none_or_non_positive_limit():
    """S2L-03: async_read_bounded_stream limit_bytes=None veya <= 0 durumunda fail-closed reddeder."""
    async def _test():
        reader = asyncio.StreamReader()
        reader.feed_data(b"abc")
        reader.feed_eof()

        with pytest.raises(SmokeSystemdStdioError) as exc1:
            await async_read_bounded_stream(reader, limit_bytes=None)
        assert "zorunludur ve pozitif bir tamsayı olmalıdır" in str(exc1.value)

        with pytest.raises(SmokeSystemdStdioError) as exc2:
            await async_read_bounded_stream(reader, limit_bytes=0)
        assert "zorunludur ve pozitif bir tamsayı olmalıdır" in str(exc2.value)

        with pytest.raises(SmokeSystemdStdioError) as exc3:
            await async_read_bounded_stream(reader, limit_bytes=-10)
        assert "zorunludur ve pozitif bir tamsayı olmalıdır" in str(exc3.value)

    asyncio.run(_test())


def test_process_bounded_stdio_mock_requires_explicit_limits():
    """S2L-03: process_bounded_stdio_mock sınırları None verildiğinde fail-closed reddeder."""
    with pytest.raises(SmokeSystemdStdioError) as exc1:
        process_bounded_stdio_mock(
            stdout_data=b'{"status": "ok"}',
            stderr_data=b"",
            stdout_limit_bytes=None,
            stderr_limit_bytes=1000,
        )
    assert "stdout_limit_bytes zorunludur" in str(exc1.value)

    with pytest.raises(SmokeSystemdStdioError) as exc2:
        process_bounded_stdio_mock(
            stdout_data=b'{"status": "ok"}',
            stderr_data=b"",
            stdout_limit_bytes=1000,
            stderr_limit_bytes=None,
        )
    assert "stderr_limit_bytes zorunludur" in str(exc2.value)


def test_process_bounded_stdio_mock_stdin_bounds_and_counter():
    """S2L-03: Stdin veri boyutu ve sayaç kontrolü doğrulanır."""
    # Stdin limit aşımı
    with pytest.raises(StdinLimitExceededError) as exc_info:
        process_bounded_stdio_mock(
            stdout_data=b'{"status": "ok"}',
            stderr_data=b"",
            stdin_data=b"x" * 200,
            stdout_limit_bytes=1000,
            stderr_limit_bytes=1000,
            stdin_limit_bytes=100,
        )
    assert "Stdin girdi sınırı (100 bayt) aşıldı (200 bayt)" in str(exc_info.value)

    # Stdin geçerli boyut
    res = process_bounded_stdio_mock(
        stdout_data=b'{"status": "ok"}',
        stderr_data=b"",
        stdin_data=b"valid payload",
        stdout_limit_bytes=1000,
        stderr_limit_bytes=1000,
        stdin_limit_bytes=100,
    )
    assert res.is_success is True
    assert res.stdin_bytes_written == len(b"valid payload")


def test_async_run_bounded_stdio_streams_mock_dual_streaming_and_cleanup_hook():
    """S2L-03: Eşzamanlı çift akış okuma, EOF ve timeout/cancel durumunda cleanup hook çağrısı."""
    cleanup_called = False

    def hook():
        nonlocal cleanup_called
        cleanup_called = True

    async def _test():
        nonlocal cleanup_called
        # Senaryo 1: Başarılı çift akış
        out_chunks = [b'{"status": ', b'"success", ', b'"val": 42}']
        err_chunks = [b"info: init\n", b"info: completed\n"]
        res = await async_run_bounded_stdio_streams_mock(
            stdin_data=b"run",
            stdout_chunks=out_chunks,
            stderr_chunks=err_chunks,
            stdout_limit_bytes=1024,
            stderr_limit_bytes=1024,
            stdin_limit_bytes=512,
            cleanup_hook=hook,
        )
        assert res.is_success is True
        assert res.parsed_json == {"status": "success", "val": 42}
        assert not cleanup_called

        # Senaryo 2: Stdout limit+1 aşımında cleanup hook çağrılır
        cleanup_called = False
        with pytest.raises(StdoutLimitExceededError):
            await async_run_bounded_stdio_streams_mock(
                stdout_chunks=[b"a" * 50, b"b" * 60],
                stderr_chunks=[b""],
                stdout_limit_bytes=100,
                stderr_limit_bytes=1000,
                cleanup_hook=hook,
            )
        assert cleanup_called is True

        # Senaryo 3: Cancel simülasyonunda cleanup hook çağrılır
        cleanup_called = False
        with pytest.raises(StdioCancellationError):
            await async_run_bounded_stdio_streams_mock(
                stdout_chunks=[b"{}"],
                stderr_chunks=[b""],
                stdout_limit_bytes=1000,
                stderr_limit_bytes=1000,
                simulate_cancel=True,
                cleanup_hook=hook,
            )
        assert cleanup_called is True

    asyncio.run(_test())


# =============================================================================
# 10. S2L-04 Negatif Testleri: Slot Yönetimi, Eşzamanlı İstek Engeli ve G7/G8 Tutarlılığı
# =============================================================================

def test_slot_manager_rejects_max_requests_greater_than_two():
    """S2L-04: SystemdSlotManager max_requests > 2 verildiğinde fail-closed reddeder."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    with pytest.raises(SmokeSystemdContractError) as exc_info:
        SystemdSlotManager(adapter=adapter, max_requests=3)
    assert "max_requests en fazla 2 olabilir" in str(exc_info.value)

    with pytest.raises(SmokeSystemdContractError):
        SystemdSlotManager(adapter=adapter, max_requests=0)


def test_slot_manager_blocks_concurrent_acquire_without_release():
    """S2L-04: İlk istek tamamlanmadan (release yapılmadan) ikinci isteğe KESİNLİKLE izin verilmez."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    slot_mgr = SystemdSlotManager(adapter=adapter, max_requests=2)

    # 1. İstek slot alır
    slot_mgr.acquire_slot(unit_name="qit-solver-11111111.service")
    assert slot_mgr.active_slot is True

    # İlk istek salınmadan 2. istek alınmaya çalışılır -> engellenir!
    with pytest.raises(SmokeSystemdSlotBlockedError) as exc_info:
        slot_mgr.acquire_slot(unit_name="qit-solver-22222222.service")
    assert "Aktif bir istek zaten yürütülüyor" in str(exc_info.value)


def test_slot_manager_exception_in_cleanup_blocks_slot_and_prevents_retry():
    """S2L-04: Temizlik sırasında istisna oluşursa slot BLOKE edilir ve yeniden deneme engellenir (G7)."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    slot_mgr = SystemdSlotManager(adapter=adapter, max_requests=2)

    slot_mgr.acquire_slot(unit_name="qit-solver-12345678.service")

    # Geçersiz cgroup yolu ile istisna üret
    with pytest.raises(SmokeSystemdCleanupUnverifiedError) as exc_info:
        slot_mgr.release_slot_verified("qit-solver-12345678.service", "/invalid/cgroup/path")
    assert "Temizlik sırasında istisna oluştu" in str(exc_info.value)
    assert slot_mgr.slot_blocked is True
    assert slot_mgr.active_slot is False

    # Sonraki istek kesinlikle engellenir (G7 kuralı)
    with pytest.raises(SmokeSystemdSlotBlockedError):
        slot_mgr.acquire_slot()


def test_slot_manager_active_unit_name_mismatch_blocks_slot():
    """S2L-04: Aktif slot başka bir birim adıyla salınmaya çalışılırsa fail-closed slot bloke olur."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    slot_mgr = SystemdSlotManager(adapter=adapter, max_requests=2)

    slot_mgr.acquire_slot(unit_name="qit-solver-11111111.service")

    with pytest.raises(SmokeSystemdCleanupUnverifiedError) as exc_info:
        slot_mgr.release_slot_verified(
            "qit-solver-22222222.service",
            f"{AUTHORIZED_CGROUP_BASE}/qit-solver-22222222.service",
        )
    assert "Aktif slot birim kimliği uyuşmazlığı" in str(exc_info.value)
    assert slot_mgr.slot_blocked is True


def test_slot_manager_cannot_release_when_no_active_slot():
    """S2L-04: Aktif slot yokken release çağrısı yapılırsa hata verilir ve slot kilitlenir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    slot_mgr = SystemdSlotManager(adapter=adapter, max_requests=2)

    with pytest.raises(SmokeSystemdSlotBlockedError) as exc_info:
        slot_mgr.release_slot_verified(
            "qit-solver-11111111.service",
            f"{AUTHORIZED_CGROUP_BASE}/qit-solver-11111111.service",
        )
    assert "Salınacak aktif slot bulunmuyor" in str(exc_info.value)


# =============================================================================
# 11. S2L-05 Negatif Testleri: Sözleşme Sayısal Kontrolleri ve İnsan Onayı Ayrımı
# =============================================================================

def test_contract_rejects_zero_or_negative_limit_as():
    """S2L-05: LimitAS için 0 veya negatif değerler fail-closed reddedilir."""
    for bad_limit in [0, -1, -500]:
        contract = SystemdServiceContract(
            unit_name="qit-solver-12345678.service",
            limit_as_bytes=bad_limit,
        )
        with pytest.raises(SmokeSystemdContractError) as exc_info:
            validate_systemd_service_contract(contract)
        assert "LimitAS pozitif bir tamsayı olmalıdır" in str(exc_info.value)


def test_contract_rejects_zero_or_negative_memory_max():
    """S2L-05: MemoryMax için 0 veya negatif değerler fail-closed reddedilir."""
    for bad_mem in [0, -1, -100 * 1024 * 1024]:
        contract = SystemdServiceContract(
            unit_name="qit-solver-12345678.service",
            memory_max_bytes=bad_mem,
        )
        with pytest.raises(SmokeSystemdContractError) as exc_info:
            validate_systemd_service_contract(contract)
        assert "MemoryMax pozitif bir tamsayı olmalıdır" in str(exc_info.value)


def test_contract_rejects_zero_or_negative_tasks_max_and_cpu():
    """S2L-05: TasksMax ve LimitCPU pozitif tamsayı olmalıdır."""
    c_tasks = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        tasks_max=0,
    )
    with pytest.raises(SmokeSystemdContractError) as exc1:
        validate_systemd_service_contract(c_tasks)
    assert "TasksMax pozitif bir tamsayı olmalıdır" in str(exc1.value)

    c_cpu = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        limit_cpu_seconds=-5,
    )
    with pytest.raises(SmokeSystemdContractError) as exc2:
        validate_systemd_service_contract(c_cpu)
    assert "LimitCPU pozitif bir tamsayı olmalıdır" in str(exc2.value)


def test_contract_rejects_invalid_cpu_controller_status():
    """S2L-05: cpu_controller_status anlamsız üçüncü bir durum kabul etmez."""
    for invalid_status in ["ENABLED", "PARTIAL", "TRUE", "unknown", ""]:
        contract = SystemdServiceContract(
            unit_name="qit-solver-12345678.service",
            cpu_controller_status=invalid_status,
        )
        with pytest.raises(SmokeSystemdContractError) as exc_info:
            validate_systemd_service_contract(contract)
        assert "cpu_controller_status geçersiz" in str(exc_info.value)


def test_contract_blocks_active_contract_without_human_approval():
    """S2L-05: İnsan onayı olmaksızın gerçek aktif sözleşme üretilemez (yalnız is_simulation_draft=True)."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        is_simulation_draft=False,
        has_human_approval_for_physical_limits=False,
    )
    with pytest.raises(SmokeSystemdBlockedError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "Fiziksel kota/TasksMax/LimitCPU açık insan onayı yoksa gerçek aktif sözleşme üretilemez" in str(exc_info.value)


def test_contract_memory_max_defaults_to_none_and_keeps_512_limit_as():
    """S2L-05: memory_max_bytes varsayılan olarak None kalmalı; 512 MiB RLIMIT_AS korunmalıdır."""
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    assert contract.memory_max_bytes is None  # Onaysız fiziksel kota varsayılan atanmaz
    assert contract.limit_as_bytes == DEFAULT_SYSTEMD_MEMORY_MAX_BYTES  # 512 MiB RLIMIT_AS korunur
    validate_systemd_service_contract(contract)


# =============================================================================
# 12. S2L-06 Negatif Testleri: Ara Birim Durumları ve StopUnit Job Sonucu Denetimleri
# =============================================================================

def test_cleanup_unverified_on_stop_unit_job_pending_or_running():
    """S2L-06: StopUnit job'u tamamlanmamışsa (pending/running) slot salınamaz."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.stop_responses[unit_name] = StopUnitResult(
        success=True,
        unit_name=unit_name,
        job_path="/org/freedesktop/systemd1/job/1",
        job_completed=False,
        job_result="running",
    )

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "StopUnit job is not verified as completed" in str(report.failure_reason)


def test_cleanup_unverified_on_stop_unit_job_failed():
    """S2L-06: StopUnit job_result != 'done' (örn. failed) ise temizlik reddedilir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.stop_responses[unit_name] = StopUnitResult(
        success=True,
        unit_name=unit_name,
        job_path="/org/freedesktop/systemd1/job/1",
        job_completed=True,
        job_result="failed",
    )

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "StopUnit job is not verified as completed" in str(report.failure_reason)


def test_cleanup_unverified_on_deactivating_intermediate_state():
    """S2L-06: Birim 'deactivating' ara durumundaysa servis tamamen durmamıştır; slot salınamaz."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.intermediate_state_units[unit_name] = ("deactivating", "stop-sigterm")

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "Unit is not in an approved terminal state" in str(report.failure_reason)


def test_cleanup_unverified_on_activating_intermediate_state():
    """S2L-06: Birim 'activating' durumundaysa onaylanmamış durum kabul edilir; slot salınamaz."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.intermediate_state_units[unit_name] = ("activating", "start-pre")

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE
    assert "Unit is not in an approved terminal state" in str(report.failure_reason)


def test_cleanup_unverified_on_reloading_intermediate_state():
    """S2L-06: Birim 'reloading' durumundaysa temizlik onaylanamaz."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.intermediate_state_units[unit_name] = ("reloading", "reload")

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE


def test_cleanup_unverified_on_mismatched_substate():
    """S2L-06: ActiveState 'inactive' fakat SubState 'running' gibi uyumsuz çiftler reddedilir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.intermediate_state_units[unit_name] = ("inactive", "running")

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE


def test_cleanup_unverified_on_unknown_active_and_sub_state():
    """S2L-06: Bilinmeyen veya tanımlanmamış durum çiftleri fail-closed reddedilir."""
    backend = MockSystemdOperationsBackend()
    adapter = SmokeSystemdAdapter(backend=backend)
    contract = SystemdServiceContract(unit_name="qit-solver-12345678.service")
    unit_name = backend.create_transient_service(contract, ["python3"])
    cgroup_path = f"{AUTHORIZED_CGROUP_BASE}/{unit_name}"

    backend.intermediate_state_units[unit_name] = ("unknown", "unknown")

    report = adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
    assert report.status == STATUS_CLEANUP_UNVERIFIED
    assert report.slot_action == STATUS_NO_SLOT_RELEASE


# =============================================================================
# 13. S2L-07 Negatif Testleri: Async Stdio Hata / Cancellation Temizlik Güvenceleri
# =============================================================================

def test_async_run_bounded_stdio_cleanup_on_invalid_json():
    """S2L-07: Stdout bozuk JSON ürettiğinde tek try/finally bloğu altında cleanup hook tetiklenir."""
    cleanup_called = False

    def hook():
        nonlocal cleanup_called
        cleanup_called = True

    async def _test():
        with pytest.raises(InvalidJsonResponseError):
            await async_run_bounded_stdio_streams_mock(
                stdout_chunks=[b"not valid json at all"],
                stderr_chunks=[b""],
                stdout_limit_bytes=1000,
                stderr_limit_bytes=1000,
                cleanup_hook=hook,
            )

    asyncio.run(_test())
    assert cleanup_called is True


def test_async_run_bounded_stdio_cleanup_on_trailing_bytes():
    """S2L-07: Stdout trailing bytes ürettiğinde cleanup hook tetiklenir."""
    cleanup_called = False

    def hook():
        nonlocal cleanup_called
        cleanup_called = True

    async def _test():
        with pytest.raises(TrailingBytesError):
            await async_run_bounded_stdio_streams_mock(
                stdout_chunks=[b'{"status": "ok"} EXTRA_TRAILING_DATA'],
                stderr_chunks=[b""],
                stdout_limit_bytes=1000,
                stderr_limit_bytes=1000,
                cleanup_hook=hook,
            )

    asyncio.run(_test())
    assert cleanup_called is True


def test_async_run_bounded_stdio_cleanup_on_stderr_oversize():
    """S2L-07: Stderr tavanı aşıldığında cleanup hook tetiklenir."""
    cleanup_called = False

    def hook():
        nonlocal cleanup_called
        cleanup_called = True

    async def _test():
        with pytest.raises(StderrLimitExceededError):
            await async_run_bounded_stdio_streams_mock(
                stdout_chunks=[b'{"status": "ok"}'],
                stderr_chunks=[b"e" * 200],
                stdout_limit_bytes=1000,
                stderr_limit_bytes=50,
                cleanup_hook=hook,
            )

    asyncio.run(_test())
    assert cleanup_called is True


def test_async_run_bounded_stdio_cleanup_on_stdin_oversize():
    """S2L-07: Stdin boyutu tavanı aştığında tek blok altında cleanup hook tetiklenir."""
    cleanup_called = False

    def hook():
        nonlocal cleanup_called
        cleanup_called = True

    async def _test():
        with pytest.raises(StdinLimitExceededError):
            await async_run_bounded_stdio_streams_mock(
                stdin_data=b"s" * 300,
                stdout_chunks=[b'{"status": "ok"}'],
                stderr_chunks=[b""],
                stdout_limit_bytes=1000,
                stderr_limit_bytes=1000,
                stdin_limit_bytes=100,
                cleanup_hook=hook,
            )

    asyncio.run(_test())
    assert cleanup_called is True


def test_async_run_bounded_stdio_cleanup_on_real_cancelled_error():
    """S2L-07: Gerçek asyncio.CancelledError (BaseException) durumunda cleanup hook tetiklenir."""
    cleanup_called = False

    def hook():
        nonlocal cleanup_called
        cleanup_called = True

    async def _test():
        async def cancel_me():
            await async_run_bounded_stdio_streams_mock(
                stdout_chunks=[b'{"status": "ok"}'],
                stderr_chunks=[b""],
                stdout_limit_bytes=1000,
                stderr_limit_bytes=1000,
                simulate_cancel=True,
                cleanup_hook=hook,
            )

        with pytest.raises(StdioCancellationError):
            await cancel_me()

    asyncio.run(_test())
    assert cleanup_called is True


def test_async_run_bounded_stdio_cleanup_hook_failure_raises_unverified():
    """S2L-07: Cleanup hook'un kendisi hata fırlatırsa SmokeSystemdCleanupUnverifiedError üretilir."""
    def bad_hook():
        raise RuntimeError("cgroup write or DBus failure during cleanup")

    async def _test():
        with pytest.raises(SmokeSystemdCleanupUnverifiedError) as exc_info:
            await async_run_bounded_stdio_streams_mock(
                stdout_chunks=[b"invalid json"],
                stderr_chunks=[b""],
                stdout_limit_bytes=1000,
                stderr_limit_bytes=1000,
                cleanup_hook=bad_hook,
            )
        assert "Cleanup hook failed during error/cancellation handling" in str(exc_info.value)

    asyncio.run(_test())


def test_async_run_bounded_stdio_cleanup_policy_on_success():
    """S2L-07: Başarılı tamamlanmada cleanup_on_success=True ise temizlik hook'u çağrılır."""
    cleanup_called = False

    def hook():
        nonlocal cleanup_called
        cleanup_called = True

    async def _test():
        res = await async_run_bounded_stdio_streams_mock(
            stdout_chunks=[b'{"status": "ok"}'],
            stderr_chunks=[b""],
            stdout_limit_bytes=1000,
            stderr_limit_bytes=1000,
            cleanup_hook=hook,
            cleanup_on_success=True,
        )
        assert res.is_success is True

    asyncio.run(_test())
    assert cleanup_called is True


# =============================================================================
# 14. S2L-08 Negatif Testleri: Mock Sentinel ve Onay Açıklığı
# =============================================================================

def test_contract_blocks_active_even_with_human_approval_sentinel():
    """S2L-08: has_human_approval bayrağı bir mock sentinelidir; is_simulation_draft=False durumunda kategorik olarak BLOCKED kalır."""
    contract = SystemdServiceContract(
        unit_name="qit-solver-12345678.service",
        is_simulation_draft=False,
        has_human_approval_for_physical_limits=True,  # mock bayrağı ile canlıya izin verilmez
    )
    with pytest.raises(SmokeSystemdBlockedError) as exc_info:
        validate_systemd_service_contract(contract)
    assert "has_human_approval_for_physical_limits bayrağı bir mock test sentinelidir" in str(exc_info.value)
    assert "kategorik olarak BLOCKED" in str(exc_info.value)


def test_process_bounded_stdio_allow_unbounded_is_mock_only():
    """S2L-08: allow_unbounded=True bir mock test sentinelidir; allow_unbounded=False iken sınır zorunludur."""
    # allow_unbounded=False sınır zorunlu
    with pytest.raises(SmokeSystemdStdioError):
        process_bounded_stdio_mock(
            stdout_data=b'{"status": "ok"}',
            stderr_data=b"",
            stdout_limit_bytes=None,
            stderr_limit_bytes=None,
            allow_unbounded=False,
        )

    # allow_unbounded=True yalnız izole mock test amaçlı çalışır
    res = process_bounded_stdio_mock(
        stdout_data=b'{"status": "ok"}',
        stderr_data=b"",
        stdout_limit_bytes=None,
        stderr_limit_bytes=None,
        allow_unbounded=True,
    )
    assert res.is_success is True
