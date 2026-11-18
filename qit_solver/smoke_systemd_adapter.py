"""P6/S5/S2-l: Transient systemd kullanıcı servisi için inert adaptör, bounded stdio ve doğrulanmış cleanup altyapısı (NO_RUN).

Bu modül; transient systemd user service (`systemd-run --user`) yaşam döngüsü,
statik servis sözleşmesi, sınırlı ve eşzamanlı stdio modeli (bounded stdin/stdout/stderr),
katı tek JSON yanıt çerçevesi ayrıştırması, ve hiyerarşik `cgroup.events populated=0`
kanıtlı güvenli temizlik/slot yönetimini saf bellek mock ve eylemsiz (inert) backend
üzerinden modelleyen adaptör altyapısını sunar.

DEĞİŞTİRİLEMEZ GÜVENLİK SINIRLARI (Issue #216):
- NO_RUN: Gerçek systemd, D-Bus, systemctl, systemd-run veya /sys/fs/cgroup çağrısı yapılmaz;
  varsayılan backend eylemsizdir (InertSystemdOperationsBackend).
- 512 MiB RLIMIT_AS varsayılan yürütme sınırı korunur; 1152 MiB adayı kesin olarak BLOCKED durumdadır.
- CPU controller host unprivileged user scope'unda delege edilmemiştir (UNAVAILABLE); sahte cpu.max kotası
  kesinlikle iddia edilmez.
- Type=exec yalnızca execve başlangıcını gösterir; uygulamanın hazır olduğunu göstermez.
- Sınırlı stdio tavanları (1 MiB stdin, 2 MiB stdout, 64 KiB stderr) PROPOSED_CANDIDATE_UNAPPROVED durumundadır;
  otomatik varsayılan olarak kabul edilmez, testlerde açık parametre ile sınanır.
- Stderr için yalnızca son 2048 baytlık tanılama tamponu (ring buffer) onaylıdır.
- systemctl reset-failed GC garantisi DEĞİLDİR; yalnız başarısızlık durumunu sıfırlar.
- cgroup.events populated=0 hiyerarşik kanıtı yetkili ve sabit unit/cgroup yolu ile doğrulanmadan slot salınmaz.
- Temizlik doğrulanamazsa veya ilk istekte hata/timeout/aşım olursa: CLEANUP_UNVERIFIED / NO_SLOT_RELEASE / NO_RETRY.
- Mevcut üretim sunucu yoluna (Uvicorn / http_execution.py) BAĞLANMAZ.
"""
from __future__ import annotations

import abc
import asyncio
from collections import deque
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
from typing import Any, Callable, Dict, Optional, Sequence, Set, Tuple

# Sayısal ve durum sabitleri
MIB = 1024 * 1024
DEFAULT_SYSTEMD_MEMORY_MAX_BYTES = 512 * MIB
CANDIDATE_1152_MIB_BYTES = 1152 * MIB

# Yalnızca son 2048 baytlık tanılama tamponu (ring buffer) onaylıdır
STDERR_DIAGNOSTIC_BUFFER_SIZE = 2048

# Aday stream tavanları (onaysız adaylar; açık test parametresi ile test edilir, varsayılan yapılamaz)
PROPOSED_CANDIDATE_STDIN_LIMIT_BYTES = 1 * MIB
PROPOSED_CANDIDATE_STDOUT_LIMIT_BYTES = 2 * MIB
PROPOSED_CANDIDATE_STDERR_LIMIT_BYTES = 64 * 1024

CPU_CONTROLLER_UNAVAILABLE = "UNAVAILABLE"
CPU_CONTROLLER_AVAILABLE = "AVAILABLE"

# Durum dizgeleri
STATUS_CLEANUP_VERIFIED = "CLEANUP_VERIFIED"
STATUS_CLEANUP_UNVERIFIED = "CLEANUP_UNVERIFIED"
STATUS_SLOT_RELEASED = "SLOT_RELEASED"
STATUS_SLOT_BLOCKED = "SLOT_BLOCKED"
STATUS_NO_SLOT_RELEASE = "NO_SLOT_RELEASE"
STATUS_NO_RETRY = "NO_RETRY"
STATUS_CANDIDATE_1152_BLOCKED = "CANDIDATE_1152_BLOCKED"
STATUS_PROPOSED_CANDIDATE_UNAPPROVED = "PROPOSED_CANDIDATE_UNAPPROVED"

# Birim adı kuralları
UNIT_NAME_REGEX = re.compile(r"^qit-solver-[a-zA-Z0-9_-]{8,64}\.service$")

# S2L-08: Host UID=1000 tabanı bir mock test sentinelidir (MOCK_TEST_SENTINEL_UID_1000);
# evrensel sistem veya runtime garantisi değildir.
AUTHORIZED_CGROUP_BASE = "/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice"

# S2L-06: Onaylanmış son (terminal) durum çiftleri (ActiveState, SubState).
# Tamamen durmamış (activating, deactivating, reloading vb.) veya ara/uyumsuz durumlar reddedilir.
APPROVED_TERMINAL_STATES = {
    ("inactive", "dead"),
    ("failed", "failed"),
    ("failed", "dead"),
}


# =============================================================================
# İstisnalar (Exceptions Hierarchy)
# =============================================================================

class SmokeSystemdError(Exception):
    """Smoke systemd servis adaptörü temel istisnası."""


class SmokeSystemdExecutionBlockedError(SmokeSystemdError):
    """NO_RUN kapsamında gerçek systemd/D-Bus/systemctl/cgroup çağrısı engellemesi."""


class SmokeSystemdContractError(SmokeSystemdError):
    """Servis sözleşmesi kural ihlali."""


class SmokeSystemdBlockedError(SmokeSystemdError):
    """1152 MiB veya onaysız yapılandırma fail-closed engellemesi."""


class SmokeSystemdUnitValidationError(SmokeSystemdError):
    """Birim adı veya cgroup yolu doğrulama hatası (path traversal, shell metachars)."""


class SmokeSystemdNoSuchUnitError(SmokeSystemdError):
    """Birim bulunamadı veya auto-GC ile erken silindi."""


class SmokeSystemdStopUnitError(SmokeSystemdError):
    """StopUnit komutu veya D-Bus çağrısı başarısız oldu."""


class SmokeSystemdCleanupUnverifiedError(SmokeSystemdError):
    """Birim temizliği cgroup.events populated=0 ile doğrulanamadı (NO_SLOT_RELEASE)."""


class SmokeSystemdSlotBlockedError(SmokeSystemdError):
    """Slot kilitli; ilk hatadan sonra ikinci POST veya yeniden deneme engellendi."""


class SmokeSystemdStdioError(SmokeSystemdError):
    """Sınırlı stdio veri akışı hatası."""


class StdinLimitExceededError(SmokeSystemdStdioError):
    """Stdin girdi tavanı aşıldı (fail-closed 400/500)."""


class StdoutLimitExceededError(SmokeSystemdStdioError):
    """Stdout çıktı tavanı aşıldı (limit+1 bayt tespit edildi; fail-closed 500)."""


class StderrLimitExceededError(SmokeSystemdStdioError):
    """Stderr toplam çıktı tavanı aşıldı."""


class InvalidJsonResponseError(SmokeSystemdStdioError):
    """Bozuk, eksik veya geçersiz JSON yanıt çerçevesi (fail-closed 500)."""


class TrailingBytesError(InvalidJsonResponseError):
    """JSON yanıt çerçevesinden sonra fazlalık baytlar tespit edildi (fail-closed 500)."""


class StdioTimeoutError(SmokeSystemdStdioError):
    """Stdio I/O işlemi zaman aşımına uğradı (fail-closed 504)."""


class StdioCancellationError(SmokeSystemdStdioError):
    """Stdio I/O işlemi iptal edildi."""


# =============================================================================
# Veri Sınıfları (Data Classes)
# =============================================================================

@dataclass(frozen=True)
class SystemdServiceContract:
    """Transient systemd kullanıcı servisi statik sözleşmesi."""
    unit_name: str
    unit_type: str = "exec"  # Type=exec yalnız execve başlangıcını gösterir; uygulama hazır DEĞİL
    memory_max_bytes: Optional[int] = None  # Fiziksel MemoryMax varsayılanı None (onaysız değer yok)
    memory_swap_max_bytes: int = 0  # Swap kesinlikle 0
    tasks_max: Optional[int] = None  # TasksMax sınırı
    limit_as_bytes: int = DEFAULT_SYSTEMD_MEMORY_MAX_BYTES  # RLIMIT_AS 512 MiB
    limit_cpu_seconds: Optional[int] = None  # Per-process CPU sınırı
    kill_mode: str = "control-group"  # KillMode=control-group (tüm torunlar)
    collect_mode: Optional[str] = None  # örn. "--collect" (auto-GC riskine yol açar)
    cpu_controller_status: str = CPU_CONTROLLER_UNAVAILABLE  # unprivileged host'ta UNAVAILABLE
    is_candidate_1152_active: bool = False  # 1152 MiB adayı kesin BLOCKED
    authorized_cgroup_path: Optional[str] = None
    is_simulation_draft: bool = True  # Yalnız simülasyon/taslak sözleşmeler geçerlidir; gerçek aktif sözleşme üretilemez
    has_human_approval_for_physical_limits: bool = False  # Fiziksel kotalar için insan onayı var mı


@dataclass
class UnitProperties:
    """Systemd biriminin anlık D-Bus özellikleri."""
    unit_name: str
    active_state: str = "active"  # "active", "inactive", "failed", "deactivating"
    sub_state: str = "running"  # "running", "dead", "failed"
    exec_main_code: Optional[str] = None  # "exited", "killed", "dumped"
    exec_main_status: Optional[int] = None  # 0, 1, 137, vb.
    result: Optional[str] = None  # "success", "exit-code", "timeout", "oom-kill", "signal"
    control_group: Optional[str] = None  # Birimin cgroup v2 yolu
    collect_applied: bool = False  # --collect bayrağı verildi mi


@dataclass
class CgroupEventsStatus:
    """cgroup.events dosya içeriği ve hiyerarşik süreç durumu."""
    cgroup_path: str
    populated: int  # 0: süreç kalmadı, 1: süreçler veya torunlar var
    frozen: int = 0  # 0: çözük, 1: dondurulmuş
    verified_unit_name: Optional[str] = None
    is_authorized_path: bool = True
    error_message: Optional[str] = None


@dataclass
class BoundedStdioResult:
    """Sınırlı stdio işleme sonucu."""
    parsed_json: Optional[Dict[str, Any]] = None
    stdout_bytes_read: int = 0
    stderr_total_bytes: int = 0
    stdin_bytes_written: int = 0
    stderr_diagnostic: bytes = field(default_factory=bytes)  # Son 2048 bayt
    is_success: bool = False
    error_code: Optional[str] = None  # "output_limit_exceeded", "solver_execution_failed", vb.
    diagnostic_message: Optional[str] = None


@dataclass(frozen=True)
class StopUnitResult:
    """StopUnit D-Bus işlemi sonucu."""
    success: bool
    unit_name: str
    job_path: Optional[str] = None
    job_completed: bool = True  # StopUnit job'unun tamamlanma kanıtı (S2L-06)
    job_result: str = "done"  # "done", "failed", "running", "cancelled" vb.
    error: Optional[str] = None


@dataclass(frozen=True)
class ResetFailedResult:
    """systemctl reset-failed komut sonucu."""
    success: bool
    unit_name: str
    is_gc_guaranteed: bool = False  # reset-failed ASLA garantili GC DEĞİLDİR


@dataclass(frozen=True)
class CleanupVerificationReport:
    """Doğrulanmış birim temizliği raporu."""
    unit_name: str
    cgroup_path: str
    status: str  # CLEANUP_VERIFIED veya CLEANUP_UNVERIFIED
    active_state: str
    cgroup_events_populated: Optional[int]
    is_authorized_path: bool
    slot_action: str  # SLOT_RELEASED veya NO_SLOT_RELEASE
    retry_allowed: bool = False  # Hata durumunda asla True olamaz
    failure_reason: Optional[str] = None


# =============================================================================
# Doğrulama Fonksiyonları (Validation Functions)
# =============================================================================

def validate_unit_name(unit_name: str) -> None:
    """Birim adını path traversal, shell injection ve biçim açısından doğrular."""
    if not unit_name or not isinstance(unit_name, str):
        raise SmokeSystemdUnitValidationError("Birim adı boş veya geçersiz tipte olamaz.")

    # Tehlikeli karakter kontrolleri
    forbidden_chars = [";", "&", "|", "`", "$", "(", ")", "{", "}", "<", ">", "\n", "\r", " ", "\t", "\\"]
    for char in forbidden_chars:
        if char in unit_name:
            raise SmokeSystemdUnitValidationError(
                f"Birim adında yasaklı kabuk meta-karakteri tespit edildi: '{char}'"
            )

    if "/" in unit_name or ".." in unit_name:
        raise SmokeSystemdUnitValidationError(
            "Birim adında dizin geçişi (path traversal) tespit edildi."
        )

    if not UNIT_NAME_REGEX.match(unit_name):
        raise SmokeSystemdUnitValidationError(
            f"Birim adı kanonik şablona uymuyor ('^qit-solver-[a-zA-Z0-9_-]{{8,64}}\\.service$'): {unit_name}"
        )


def validate_systemd_service_contract(contract: SystemdServiceContract) -> None:
    """Statik servis sözleşmesini fail-closed kurallarına göre doğrular."""
    validate_unit_name(contract.unit_name)

    # 1152 MiB adayı kesin BLOCKED
    if contract.is_candidate_1152_active:
        raise SmokeSystemdBlockedError(
            "1152 MiB adayı CANDIDATE_1152_BLOCKED durumundadır; canlı çalıştırma veya aktif profil yasaktır."
        )

    # RLIMIT_AS kontrolleri (512 MiB korunmalı, 0 veya negatif reddedilir)
    if not isinstance(contract.limit_as_bytes, int) or contract.limit_as_bytes <= 0:
        raise SmokeSystemdContractError(
            f"LimitAS pozitif bir tamsayı olmalıdır (verilen: {contract.limit_as_bytes})."
        )
    if contract.limit_as_bytes > DEFAULT_SYSTEMD_MEMORY_MAX_BYTES:
        raise SmokeSystemdBlockedError(
            f"LimitAS {contract.limit_as_bytes} bayt varsayılan 512 MiB sınırını aşıyor; fail-closed reddedildi."
        )

    # Fiziksel MemoryMax sayısal kontrolleri (onaysız değer yok)
    if contract.memory_max_bytes is not None:
        if not isinstance(contract.memory_max_bytes, int) or contract.memory_max_bytes <= 0:
            raise SmokeSystemdContractError(
                f"MemoryMax pozitif bir tamsayı olmalıdır (verilen: {contract.memory_max_bytes})."
            )
        if contract.memory_max_bytes >= CANDIDATE_1152_MIB_BYTES:
            raise SmokeSystemdBlockedError(
                f"Bellek sınırı {contract.memory_max_bytes} bayt 1152 MiB tavanındadır; fail-closed reddedildi."
            )
        if not contract.has_human_approval_for_physical_limits and not contract.is_simulation_draft:
            raise SmokeSystemdBlockedError(
                "Fiziksel MemoryMax kotası açık insan onayı olmadan aktif sözleşmede kullanılamaz."
            )

    # TasksMax sayısal kontrolleri
    if contract.tasks_max is not None:
        if not isinstance(contract.tasks_max, int) or contract.tasks_max <= 0:
            raise SmokeSystemdContractError(
                f"TasksMax pozitif bir tamsayı olmalıdır (verilen: {contract.tasks_max})."
            )
        if not contract.has_human_approval_for_physical_limits and not contract.is_simulation_draft:
            raise SmokeSystemdBlockedError(
                "TasksMax kotası açık insan onayı olmadan aktif sözleşmede kullanılamaz."
            )

    # LimitCPU sayısal kontrolleri
    if contract.limit_cpu_seconds is not None:
        if not isinstance(contract.limit_cpu_seconds, int) or contract.limit_cpu_seconds <= 0:
            raise SmokeSystemdContractError(
                f"LimitCPU pozitif bir tamsayı olmalıdır (verilen: {contract.limit_cpu_seconds})."
            )
        if not contract.has_human_approval_for_physical_limits and not contract.is_simulation_draft:
            raise SmokeSystemdBlockedError(
                "LimitCPU kotası açık insan onayı olmadan aktif sözleşmede kullanılamaz."
            )

    # Swap kısıtlaması (swap thrashing önleme)
    if contract.memory_swap_max_bytes != 0:
        raise SmokeSystemdContractError(
            f"MemorySwapMax 0 olmalıdır (mevcut: {contract.memory_swap_max_bytes}); swap fail-closed yasaktır."
        )

    # KillMode kontrolü
    if contract.kill_mode != "control-group":
        raise SmokeSystemdContractError(
            f"KillMode 'control-group' olmalıdır (mevcut: '{contract.kill_mode}'); tüm torunlar sonlandırılmalıdır."
        )

    # CPU Controller kontrolü
    if contract.cpu_controller_status not in (CPU_CONTROLLER_UNAVAILABLE, CPU_CONTROLLER_AVAILABLE):
        raise SmokeSystemdContractError(
            f"cpu_controller_status geçersiz ('{contract.cpu_controller_status}'); "
            f"yalnız '{CPU_CONTROLLER_UNAVAILABLE}' veya '{CPU_CONTROLLER_AVAILABLE}' olabilir."
        )
    if contract.cpu_controller_status == CPU_CONTROLLER_AVAILABLE:
        raise SmokeSystemdContractError(
            "Host unprivileged ortamda CPU controller delege edilmemiştir; "
            "cpu_controller_status AVAILABLE olarak iddia edilemez."
        )

    # Type=exec sözleşme uyarısı / kontrolü
    if contract.unit_type != "exec":
        raise SmokeSystemdContractError(
            f"Transient servis tipi 'exec' olmalıdır (mevcut: '{contract.unit_type}')."
        )

    # S2L-08: Simülasyon taslağı zorunluluğu — Canlı/aktif sözleşme kategorik olarak BLOCKED
    # has_human_approval_for_physical_limits bayrağı yalnızca mock testlerinde bir test sentinelidir;
    # gerçek sistem veya insan yetkilendirmesi kanıtı sayılamaz.
    if not contract.is_simulation_draft:
        raise SmokeSystemdBlockedError(
            "Fiziksel kota/TasksMax/LimitCPU açık insan onayı yoksa gerçek aktif sözleşme üretilemez; "
            "NO_RUN kapsamında gerçek veya aktif systemd servis sözleşmesi oluşturma kategorik olarak BLOCKED durumundadır; "
            "yalnızca simülasyon taslak durumu (is_simulation_draft=True) kabul edilir. "
            "has_human_approval_for_physical_limits bayrağı bir mock test sentinelidir, "
            "gerçek çalışma zamanı veya insan izni kanıtı sayılamaz."
        )

    # Yetkili cgroup yolu kontrolü
    if contract.authorized_cgroup_path:
        validate_cgroup_path_authority(contract.authorized_cgroup_path, contract.unit_name)


def validate_cgroup_path_authority(
    cgroup_path: str,
    expected_unit_name: str,
    authorized_base: Optional[str] = None,
) -> None:
    """Cgroup yolunun yetkili taban dizin altında ve doğru birim adıyla tam eşleştiğini doğrular.

    S2L-02 Güvenlik Kuralları:
    - Sadece startswith/endswith değil, katı segment ve parent analizi yapılır.
    - Yol kesinlikle normalize, mutlak olmalı; dizin geçişi (..), göreli (.) veya çift bölü (//) içermemelidir.
    - Araya ek dizinler eklenmesi veya 'app.slice-malicious' gibi prefix sahteciliği fail-closed reddedilir.
    - Beklenen ebeveyn dizini (parent boundary) authorized_base ile birebir aynı olmalıdır.
    - Beklenen dosya adı (p.name) expected_unit_name ile birebir aynı olmalıdır.
    - UID=1000 cgroup tabanı bir mock/test parametresi olup evrensel çekirdek garantisi değildir;
      gerçek ortamda symlink ve TOCTOU riskleri NO_RUN kapsamında doğrulanmamış (unverified) kalır.
    """
    if not cgroup_path or not isinstance(cgroup_path, str):
        raise SmokeSystemdUnitValidationError("Cgroup yolu boş veya geçersiz tipte.")

    # Tehlikeli / geçersiz karakter kontrolleri
    forbidden = ["\0", "\n", "\r", " ", "\t", "\\"]
    for ch in forbidden:
        if ch in cgroup_path:
            raise SmokeSystemdUnitValidationError(f"Cgroup yolunda geçersiz karakter tespit edildi: {ch!r}")

    if not cgroup_path.startswith("/"):
        raise SmokeSystemdUnitValidationError(f"Cgroup yolu mutlak (absolute) olmalıdır: {cgroup_path}")

    # Normalizasyon kontrolleri
    norm = os.path.normpath(cgroup_path)
    if cgroup_path != norm or "//" in cgroup_path or (len(cgroup_path) > 1 and cgroup_path.endswith("/")):
        raise SmokeSystemdUnitValidationError(
            f"Cgroup yolu normalize edilmemiş, göreli veya geçersiz segmentler içeriyor: {cgroup_path}"
        )

    base = authorized_base if authorized_base is not None else AUTHORIZED_CGROUP_BASE
    if not base or not isinstance(base, str) or not base.startswith("/"):
        raise SmokeSystemdUnitValidationError(f"Yetkili taban cgroup yolu mutlak olmalıdır: {base}")
    norm_base = os.path.normpath(base)

    p = Path(cgroup_path)
    for part in p.parts:
        if part in (".", ".."):
            raise SmokeSystemdUnitValidationError(
                f"Cgroup yolunda göreli veya geçiş (..) segmenti tespit edildi: {cgroup_path}"
            )

    # Katı tekil ebeveyn (parent boundary) kontrolü
    if str(p.parent) != norm_base:
        raise SmokeSystemdUnitValidationError(
            f"Cgroup üst dizini yetkili taban dizin ile birebir eşleşmiyor "
            f"(beklenen ebeveyn: '{norm_base}', tespit edilen ebeveyn: '{p.parent}'): {cgroup_path}"
        )

    # Katı dosya adı eşleşmesi
    if p.name != expected_unit_name:
        raise SmokeSystemdUnitValidationError(
            f"Cgroup yolu birim adıyla eşleşmiyor (beklenen: '{expected_unit_name}', alınan: '{p.name}'): {cgroup_path}"
        )

    # Tam beklenen yol eşitliği
    expected_full_path = f"{norm_base}/{expected_unit_name}"
    if cgroup_path != expected_full_path:
        raise SmokeSystemdUnitValidationError(
            f"Cgroup tam yolu beklenen yetkili yol ile eşleşmiyor: beklenen '{expected_full_path}', alınan '{cgroup_path}'"
        )


def verify_unit_exit_integrity(properties: UnitProperties, client_exit_code: int) -> Tuple[bool, str]:
    """systemd-run istemci çıkış kodu ile birim iç durumunun eşleşmesini doğrular."""
    # Sadece istemci çıkış kodu 0 olması yeterli değildir!
    # ExecMainCode == "exited", ExecMainStatus == 0 ve Result == "success" olmalıdır.
    if client_exit_code != 0:
        return False, f"İstemci çıkış kodu sıfır dışı: {client_exit_code}"

    if properties.exec_main_code != "exited":
        return False, f"ExecMainCode 'exited' değil: '{properties.exec_main_code}'"

    if properties.exec_main_status != 0:
        return False, f"ExecMainStatus sıfır değil: {properties.exec_main_status}"

    if properties.result != "success":
        return False, f"Birim Result değeri 'success' değil: '{properties.result}'"

    return True, "EXIT_SUCCESS_VERIFIED"


# =============================================================================
# Sınırlı Stdio Ayrıştırıcısı (Bounded Stdio Processor)
# =============================================================================

def parse_strict_single_json_frame(stdout_bytes: bytes) -> Dict[str, Any]:
    """Stdout tamponundan tam olarak tek bir geçerli JSON yanıt çerçevesi ayrıştırır.

    Fazlalık baytlar (trailing bytes) veya geçersiz JSON durumunda fail-closed hata üretir.
    """
    try:
        text = stdout_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidJsonResponseError(f"Stdout UTF-8 olarak çözülemedi: {exc}") from exc

    stripped = text.strip()
    if not stripped:
        raise InvalidJsonResponseError("Stdout boş; geçerli bir JSON yanıt çerçevesi bulunamadı.")

    decoder = json.JSONDecoder()
    try:
        obj, end_idx = decoder.raw_decode(stripped)
    except json.JSONDecodeError as exc:
        raise InvalidJsonResponseError(f"Geçersiz veya bozuk JSON yanıt çerçevesi: {exc}") from exc

    trailing = stripped[end_idx:].strip()
    if trailing:
        preview = trailing[:64]
        raise TrailingBytesError(
            f"JSON yanıt çerçevesinden sonra fazlalık baytlar tespit edildi: {preview!r}"
        )

    if not isinstance(obj, dict):
        raise InvalidJsonResponseError(
            f"JSON çerçevesi sözlük (dict) tipinde olmalıdır (alınan tip: {type(obj).__name__})."
        )

    return obj


async def async_read_bounded_stream(
    reader: asyncio.StreamReader,
    limit_bytes: int,
    diagnostic_buffer_size: int = STDERR_DIAGNOSTIC_BUFFER_SIZE,
    is_stderr: bool = False,
    chunk_size: int = 4096,
) -> Tuple[bytes, bytes, int]:
    """Asyncio StreamReader üzerinden sınırlı bayt okur.

    Döndürür: (total_bytes_read, diagnostic_bytes, total_count)
    """
    if limit_bytes is None or not isinstance(limit_bytes, int) or limit_bytes <= 0:
        raise SmokeSystemdStdioError(
            "Stream okuma sınırı (limit_bytes) zorunludur ve pozitif bir tamsayı olmalıdır; "
            "sınırsız (None) canlı akış kabul edilemez."
        )

    total_bytes = bytearray()
    diagnostic_ring: deque[int] = deque(maxlen=diagnostic_buffer_size)
    total_count = 0

    while True:
        chunk = await reader.read(chunk_size)
        if not chunk:
            break

        total_count += len(chunk)
        if total_count > limit_bytes:
            if is_stderr:
                diagnostic_ring.extend(chunk)
                raise StderrLimitExceededError(
                    f"Stderr çıktı sınırı ({limit_bytes} bayt) aşıldı ({total_count} bayt)."
                )
            else:
                # Stdout limit+1 aşımı: anında kes
                raise StdoutLimitExceededError(
                    f"Stdout çıktı sınırı ({limit_bytes} bayt) aşıldı (limit+1 bayt tespit edildi: {total_count})."
                )

        if is_stderr:
            diagnostic_ring.extend(chunk)
        else:
            total_bytes.extend(chunk)

    diag_bytes = bytes(diagnostic_ring) if is_stderr else bytes()
    return bytes(total_bytes), diag_bytes, total_count


def process_bounded_stdio_mock(
    *,
    stdout_data: bytes,
    stderr_data: bytes,
    stdin_data: Optional[bytes] = None,
    stdout_limit_bytes: Optional[int] = None,
    stderr_limit_bytes: Optional[int] = None,
    stdin_limit_bytes: Optional[int] = None,
    diagnostic_buffer_size: int = STDERR_DIAGNOSTIC_BUFFER_SIZE,
    simulate_timeout: bool = False,
    simulate_cancel: bool = False,
    allow_unbounded: bool = False,
) -> BoundedStdioResult:
    """Saf bellek üzerinden sınırlı stdio okuma/yazma simülasyonu.

    Mock testlerinde alt-süreç veya soket açmadan deterministik test sağlar.
    Bu mock fonksiyonu mantıksal sınır doğrulama aracıdır; çekirdek düzeyinde tepe RAM garantisi sunmaz.
    """
    if simulate_cancel:
        raise StdioCancellationError("Stdio I/O operasyonu iptal edildi.")

    if simulate_timeout:
        raise StdioTimeoutError("Stdio I/O operasyonu zaman aşımına uğradı (5s bütçesi aşıldı).")

    # Canlı akışta None kabul edilmez (S2L-03 fail-closed)
    if not allow_unbounded:
        if stdout_limit_bytes is None or not isinstance(stdout_limit_bytes, int) or stdout_limit_bytes <= 0:
            raise SmokeSystemdStdioError(
                "stdout_limit_bytes zorunludur ve pozitif tamsayı olmalıdır; sınırsız (None) canlı akış kabul edilemez."
            )
        if stderr_limit_bytes is None or not isinstance(stderr_limit_bytes, int) or stderr_limit_bytes <= 0:
            raise SmokeSystemdStdioError(
                "stderr_limit_bytes zorunludur ve pozitif tamsayı olmalıdır; sınırsız (None) canlı akış kabul edilemez."
            )

    # Stdin limit ve sayaç kontrolü
    stdin_written = 0
    if stdin_data is not None:
        if not isinstance(stdin_data, (bytes, bytearray)):
            raise SmokeSystemdStdioError("stdin_data bayt veya bytearray formatında olmalıdır.")
        stdin_written = len(stdin_data)
        if stdin_limit_bytes is not None:
            if not isinstance(stdin_limit_bytes, int) or stdin_limit_bytes <= 0:
                raise SmokeSystemdStdioError("stdin_limit_bytes pozitif bir tamsayı olmalıdır.")
            if stdin_written > stdin_limit_bytes:
                raise StdinLimitExceededError(
                    f"Stdin girdi sınırı ({stdin_limit_bytes} bayt) aşıldı ({stdin_written} bayt)."
                )

    # Stderr işleme: son 2048 baytlık ring buffer
    stderr_ring: deque[int] = deque(maxlen=diagnostic_buffer_size)
    stderr_ring.extend(stderr_data)
    diagnostic_bytes = bytes(stderr_ring)
    total_stderr = len(stderr_data)

    if stderr_limit_bytes is not None and total_stderr > stderr_limit_bytes:
        raise StderrLimitExceededError(
            f"Stderr çıktı sınırı ({stderr_limit_bytes} bayt) aşıldı ({total_stderr} bayt)."
        )

    # Stdout limit kontrolü (limit + 1 kontrolü)
    total_stdout = len(stdout_data)
    if stdout_limit_bytes is not None and total_stdout > stdout_limit_bytes:
        raise StdoutLimitExceededError(
            f"Stdout çıktı sınırı ({stdout_limit_bytes} bayt) aşıldı (tespit: {total_stdout} bayt)."
        )

    # Katı tek JSON çerçevesi kontrolü
    parsed = parse_strict_single_json_frame(stdout_data)

    return BoundedStdioResult(
        parsed_json=parsed,
        stdout_bytes_read=total_stdout,
        stderr_total_bytes=total_stderr,
        stdin_bytes_written=stdin_written,
        stderr_diagnostic=diagnostic_bytes,
        is_success=True,
    )


async def async_run_bounded_stdio_streams_mock(
    *,
    stdin_data: Optional[bytes] = None,
    stdout_chunks: Sequence[bytes],
    stderr_chunks: Sequence[bytes],
    stdout_limit_bytes: int,
    stderr_limit_bytes: int,
    stdin_limit_bytes: Optional[int] = None,
    diagnostic_buffer_size: int = STDERR_DIAGNOSTIC_BUFFER_SIZE,
    simulate_timeout: bool = False,
    simulate_cancel: bool = False,
    timeout_seconds: float = 5.0,
    cleanup_hook: Optional[Callable[[], Any]] = None,
    cleanup_on_success: bool = False,
) -> BoundedStdioResult:
    """Asyncio StreamReader üzerinden eşzamanlı çift akış okuma, stdin doğrulama, JSON ayrıştırma ve fail-closed temizlik.

    S2L-07 Güvenlik ve Emniyet Tasarımı:
    - Tüm akış (stdin doğrulama, çift akış okuma, timeout deadline, JSON ayrıştırma ve iptal akışı)
      TEK bir try/except BaseException / finally fail-closed bloğu altındadır.
    - JSON hatası (InvalidJsonResponseError, TrailingBytesError), stdout/stderr/stdin limit aşımı,
      zaman aşımı (asyncio.TimeoutError) veya iptal (asyncio.CancelledError - BaseException)
      durumlarında cleanup_hook KESİNLİKLE tetiklenir.
    - Cleanup hook çağrısı başarısız olursa veya istisna fırlatırsa derhal
      SmokeSystemdCleanupUnverifiedError (NO_SLOT_RELEASE) üretilir.
    - Başarılı yürütmede cleanup_on_success=True ise temizlik hook'u çağrılarak
      kaynakların deterministik GC/temizliği sağlanır.
    - Bu mock fonksiyonu mantıksal stdio akışlarını modeller; StreamReader.feed_data tüm parçaları
      belleğe beslediğinden Linux çekirdeği tepe RAM (peak RAM) tüketim kanıtı DEĞİLDİR.
    """
    execution_success = False
    try:
        if simulate_cancel:
            raise asyncio.CancelledError("Stdio I/O işlemi iptal edildi.")

        if simulate_timeout:
            raise asyncio.TimeoutError()

        # 1. Stdin doğrulaması
        stdin_written = 0
        if stdin_data is not None:
            if not isinstance(stdin_data, (bytes, bytearray)):
                raise SmokeSystemdStdioError("stdin_data bayt formatında olmalıdır.")
            stdin_written = len(stdin_data)
            if stdin_limit_bytes is not None:
                if not isinstance(stdin_limit_bytes, int) or stdin_limit_bytes <= 0:
                    raise SmokeSystemdStdioError("stdin_limit_bytes pozitif bir tamsayı olmalıdır.")
                if stdin_written > stdin_limit_bytes:
                    raise StdinLimitExceededError(
                        f"Stdin girdi sınırı ({stdin_limit_bytes} bayt) aşıldı ({stdin_written} bayt)."
                    )

        stdout_reader = asyncio.StreamReader()
        stderr_reader = asyncio.StreamReader()

        for ch in stdout_chunks:
            stdout_reader.feed_data(ch)
        stdout_reader.feed_eof()

        for ch in stderr_chunks:
            stderr_reader.feed_data(ch)
        stderr_reader.feed_eof()

        # 2. Eşzamanlı okuma ve gerçek wait_for / timeout deadline
        gather_coro = asyncio.gather(
            async_read_bounded_stream(
                stdout_reader,
                limit_bytes=stdout_limit_bytes,
                is_stderr=False,
            ),
            async_read_bounded_stream(
                stderr_reader,
                limit_bytes=stderr_limit_bytes,
                diagnostic_buffer_size=diagnostic_buffer_size,
                is_stderr=True,
            ),
        )

        (stdout_bytes, _, total_stdout), (_, diag_bytes, total_stderr) = await asyncio.wait_for(
            gather_coro,
            timeout=timeout_seconds,
        )

        # 3. Katı tek JSON çerçevesi doğrulaması (try bloğu içinde!)
        parsed = parse_strict_single_json_frame(stdout_bytes)

        execution_success = True
        return BoundedStdioResult(
            parsed_json=parsed,
            stdout_bytes_read=total_stdout,
            stderr_total_bytes=total_stderr,
            stdin_bytes_written=stdin_written,
            stderr_diagnostic=diag_bytes,
            is_success=True,
        )

    except BaseException as exc:
        # Hata durumunda cleanup hook fail-closed çağrılır
        if cleanup_hook is not None:
            try:
                cleanup_hook()
            except Exception as hook_exc:
                raise SmokeSystemdCleanupUnverifiedError(
                    f"Cleanup hook failed during error/cancellation handling: {hook_exc}"
                ) from hook_exc

        if isinstance(exc, asyncio.TimeoutError):
            raise StdioTimeoutError(
                f"Stdio I/O operasyonu zaman aşımına uğradı ({timeout_seconds}s bütçesi aşıldı)."
            ) from exc
        if isinstance(exc, asyncio.CancelledError):
            raise StdioCancellationError("Stdio I/O işlemi iptal edildi.") from exc
        raise

    finally:
        # Başarılı akış sonrası yapılandırılmış temizlik politikası
        if execution_success and cleanup_on_success and cleanup_hook is not None:
            try:
                cleanup_hook()
            except Exception as hook_exc:
                raise SmokeSystemdCleanupUnverifiedError(
                    f"Cleanup hook failed after successful execution: {hook_exc}"
                ) from hook_exc


# =============================================================================
# Sistem Operasyonları Protokolü ve Backend Sınıfları
# =============================================================================

class SystemdOperationsBackend(abc.ABC):
    """Systemd ve cgroup v2 altyapı operasyonları soyut arayüzü."""

    @abc.abstractmethod
    def create_transient_service(
        self,
        contract: SystemdServiceContract,
        cmd: Sequence[str],
    ) -> str:
        """Transient servis oluşturur ve birim adını döndürür."""

    @abc.abstractmethod
    def query_unit_properties(self, unit_name: str) -> UnitProperties:
        """Birim D-Bus özelliklerini sorgular."""

    @abc.abstractmethod
    def stop_unit(self, unit_name: str, mode: str = "fail") -> StopUnitResult:
        """StopUnit çağrısı yapar."""

    @abc.abstractmethod
    def reset_failed(self, unit_name: str) -> ResetFailedResult:
        """systemctl reset-failed çağrısı yapar."""

    @abc.abstractmethod
    def check_cgroup_events(
        self,
        cgroup_path: str,
        expected_unit_name: str,
    ) -> CgroupEventsStatus:
        """Hiyerarşik cgroup.events dosyasını okur ve doğrular."""


class InertSystemdOperationsBackend(SystemdOperationsBackend):
    """NO_RUN güvenlik sözleşmesi uyarınca tüm gerçek sistem çağrılarını engelleyen eylemsiz backend."""

    def create_transient_service(
        self,
        contract: SystemdServiceContract,
        cmd: Sequence[str],
    ) -> str:
        raise SmokeSystemdExecutionBlockedError(
            "NO_RUN: Gerçek systemd-run veya transient servis oluşturma engellenmiştir."
        )

    def query_unit_properties(self, unit_name: str) -> UnitProperties:
        raise SmokeSystemdExecutionBlockedError(
            "NO_RUN: Gerçek D-Bus org.freedesktop.systemd1 sorgusu engellenmiştir."
        )

    def stop_unit(self, unit_name: str, mode: str = "fail") -> StopUnitResult:
        raise SmokeSystemdExecutionBlockedError(
            "NO_RUN: Gerçek systemctl/StopUnit çağrısı engellenmiştir."
        )

    def reset_failed(self, unit_name: str) -> ResetFailedResult:
        raise SmokeSystemdExecutionBlockedError(
            "NO_RUN: Gerçek systemctl reset-failed çağrısı engellenmiştir."
        )

    def check_cgroup_events(
        self,
        cgroup_path: str,
        expected_unit_name: str,
    ) -> CgroupEventsStatus:
        raise SmokeSystemdExecutionBlockedError(
            "NO_RUN: Gerçek /sys/fs/cgroup dosya sistemi erişimi engellenmiştir."
        )


class MockSystemdOperationsBackend(SystemdOperationsBackend):
    """Saf bellek içinde çalışan mock systemd backend'i."""

    def __init__(self, authorized_base: str = AUTHORIZED_CGROUP_BASE) -> None:
        self.authorized_base = authorized_base
        self.units: Dict[str, UnitProperties] = {}
        self.cgroup_events: Dict[str, CgroupEventsStatus] = {}
        self.stop_failures: Set[str] = set()
        self.auto_gc_units: Set[str] = set()
        self.unreachable_cgroups: Set[str] = set()
        self.stop_responses: Dict[str, StopUnitResult] = {}
        self.vanish_after_stop: Set[str] = set()
        self.remain_active_after_stop: Set[str] = set()
        self.intermediate_state_units: Dict[str, Tuple[str, str]] = {}

    def create_transient_service(
        self,
        contract: SystemdServiceContract,
        cmd: Sequence[str],
    ) -> str:
        validate_systemd_service_contract(contract)

        cgroup_path = contract.authorized_cgroup_path or f"{self.authorized_base}/{contract.unit_name}"
        props = UnitProperties(
            unit_name=contract.unit_name,
            active_state="active",
            sub_state="running",
            exec_main_code=None,
            exec_main_status=None,
            result=None,
            control_group=cgroup_path,
            collect_applied=(contract.collect_mode == "--collect"),
        )
        self.units[contract.unit_name] = props

        # Başlangıçta süreç çalışıyor; populated=1
        self.cgroup_events[cgroup_path] = CgroupEventsStatus(
            cgroup_path=cgroup_path,
            populated=1,
            frozen=0,
            verified_unit_name=contract.unit_name,
            is_authorized_path=True,
        )
        return contract.unit_name

    def query_unit_properties(self, unit_name: str) -> UnitProperties:
        if unit_name in self.auto_gc_units or unit_name not in self.units:
            raise SmokeSystemdNoSuchUnitError(f"NoSuchUnit: '{unit_name}' systemd üzerinde bulunamadı.")
        return self.units[unit_name]

    def stop_unit(self, unit_name: str, mode: str = "fail") -> StopUnitResult:
        if unit_name in self.stop_failures:
            raise SmokeSystemdStopUnitError(f"StopUnit D-Bus işlemi başarısız oldu: {unit_name}")

        if unit_name not in self.units and unit_name in self.auto_gc_units:
            raise SmokeSystemdNoSuchUnitError(f"NoSuchUnit: '{unit_name}' bulunamadığı için durdurulamadı.")

        if unit_name in self.stop_responses:
            res = self.stop_responses[unit_name]
            if unit_name in self.vanish_after_stop:
                self.units.pop(unit_name, None)
            return res

        if unit_name in self.units:
            props = self.units[unit_name]
            if unit_name in self.remain_active_after_stop:
                props.active_state = "active"
                props.sub_state = "running"
            elif unit_name in self.intermediate_state_units:
                props.active_state, props.sub_state = self.intermediate_state_units[unit_name]
            else:
                props.active_state = "inactive"
                props.sub_state = "dead"
            if unit_name in self.vanish_after_stop:
                del self.units[unit_name]
            return StopUnitResult(
                success=True,
                unit_name=unit_name,
                job_path=f"/org/freedesktop/systemd1/job/{unit_name}",
                job_completed=True,
                job_result="done",
            )

        raise SmokeSystemdNoSuchUnitError(f"NoSuchUnit: '{unit_name}' mevcut değil.")

    def reset_failed(self, unit_name: str) -> ResetFailedResult:
        # systemctl reset-failed birimi silmez / GC yapmaz!
        if unit_name in self.units:
            if self.units[unit_name].active_state == "failed":
                self.units[unit_name].active_state = "inactive"
        return ResetFailedResult(success=True, unit_name=unit_name, is_gc_guaranteed=False)

    def check_cgroup_events(
        self,
        cgroup_path: str,
        expected_unit_name: str,
    ) -> CgroupEventsStatus:
        if cgroup_path in self.unreachable_cgroups:
            return CgroupEventsStatus(
                cgroup_path=cgroup_path,
                populated=1,
                is_authorized_path=False,
                error_message="CGROUP_EVENTS_UNREACHABLE",
            )

        # Yetkili yol kontrolü
        try:
            validate_cgroup_path_authority(cgroup_path, expected_unit_name, authorized_base=self.authorized_base)
        except SmokeSystemdUnitValidationError as exc:
            return CgroupEventsStatus(
                cgroup_path=cgroup_path,
                populated=1,
                is_authorized_path=False,
                error_message=str(exc),
            )

        if cgroup_path not in self.cgroup_events:
            return CgroupEventsStatus(
                cgroup_path=cgroup_path,
                populated=1,
                is_authorized_path=False,
                error_message="CGROUP_PATH_NOT_FOUND",
            )

        return self.cgroup_events[cgroup_path]

    # --- Mock Yardımcı Metotları ---

    def simulate_process_exit(
        self,
        unit_name: str,
        *,
        exec_main_code: str = "exited",
        exec_main_status: int = 0,
        result: str = "success",
        populated: int = 0,
        trigger_auto_gc: bool = False,
    ) -> None:
        """Sürecin tamamlanmasını ve cgroup populated durumunu simüle eder."""
        if unit_name in self.units:
            props = self.units[unit_name]
            props.exec_main_code = exec_main_code
            props.exec_main_status = exec_main_status
            props.result = result
            if props.control_group and props.control_group in self.cgroup_events:
                self.cgroup_events[props.control_group].populated = populated

            if trigger_auto_gc and props.collect_applied:
                self.auto_gc_units.add(unit_name)
                del self.units[unit_name]


# =============================================================================
# Adaptör ve Güvenli Temizlik Yöneticisi (SmokeSystemdAdapter)
# =============================================================================

class SmokeSystemdAdapter:
    """Transient systemd servis adaptörü ve doğrulanmış temizlik orkestratörü."""

    def __init__(
        self,
        backend: Optional[SystemdOperationsBackend] = None,
        authorized_base: Optional[str] = None,
    ) -> None:
        self.backend = backend if backend is not None else InertSystemdOperationsBackend()
        self.authorized_base = authorized_base

    def verify_and_cleanup_unit(
        self,
        unit_name: str,
        cgroup_path: str,
    ) -> CleanupVerificationReport:
        """Birim sonlandırma ve hiyerarşik cgroup.events temizliğini doğrular.

        Hiyerarşik cgroup.events populated=0 doğrulanmadıkça slot salınamaz.
        """
        validate_unit_name(unit_name)
        validate_cgroup_path_authority(cgroup_path, unit_name, authorized_base=self.authorized_base)

        # 1. Ön-denetim: Unit kimliği ve ControlGroup snapshot doğrulaması
        try:
            props_pre = self.backend.query_unit_properties(unit_name)
        except SmokeSystemdExecutionBlockedError:
            raise
        except SmokeSystemdNoSuchUnitError:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"Unit '{unit_name}' disappeared / auto-GC race before StopUnit (fail-closed)",
            )
        except SmokeSystemdError as exc:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"Pre-cleanup query failed: {exc}",
            )

        if props_pre.unit_name != unit_name:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_pre.active_state,
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"Unit identity mismatch before stop: expected '{unit_name}', got '{props_pre.unit_name}'",
            )

        if not props_pre.control_group or props_pre.control_group != cgroup_path:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_pre.active_state,
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=(
                    f"Unit ControlGroup snapshot mismatch or empty: "
                    f"expected '{cgroup_path}', got '{props_pre.control_group}'"
                ),
            )

        # 2. StopUnit çağrısı
        try:
            stop_res = self.backend.stop_unit(unit_name)
        except SmokeSystemdExecutionBlockedError:
            raise
        except SmokeSystemdNoSuchUnitError:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason="Unit disappeared / auto-GC race before verified StopUnit",
            )
        except SmokeSystemdStopUnitError as exc:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"StopUnit failed: {exc}",
            )

        # StopUnitResult kontrolleri (S2L-01: Yanlış servis kimliği veya başarısızlık engeli)
        if not stop_res.success:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"StopUnit returned success=False for '{unit_name}' (error: {stop_res.error})",
            )

        if stop_res.unit_name != unit_name:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=(
                    f"StopUnit returned mismatched unit_name: "
                    f"expected '{unit_name}', got '{stop_res.unit_name}'"
                ),
            )

        if not stop_res.job_path or not isinstance(stop_res.job_path, str) or not stop_res.job_path.startswith("/"):
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"StopUnit job path missing or invalid: '{stop_res.job_path}'",
            )

        # S2L-06: StopUnit job'unun tamamlandığı (job_completed ve job_result=="done") doğrulanmalıdır
        if not stop_res.job_completed or stop_res.job_result != "done":
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="unknown",
                cgroup_events_populated=None,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=(
                    f"StopUnit job is not verified as completed: "
                    f"job_completed={stop_res.job_completed}, job_result='{stop_res.job_result}'"
                ),
            )

        # 3. Son-denetim: Post-stop unit durum kontrolü
        try:
            props_post = self.backend.query_unit_properties(unit_name)
        except SmokeSystemdExecutionBlockedError:
            raise
        except SmokeSystemdNoSuchUnitError:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state="vanished",
                cgroup_events_populated=None,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason="Unit vanished / disappeared before verified state confirmation (fail-closed)",
            )

        if props_post.unit_name != unit_name:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_post.active_state,
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"Post-stop unit identity mismatch: expected '{unit_name}', got '{props_post.unit_name}'",
            )

        if props_post.control_group != cgroup_path:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_post.active_state,
                cgroup_events_populated=None,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=(
                    f"Post-stop ControlGroup mismatch: "
                    f"expected '{cgroup_path}', got '{props_post.control_group}'"
                ),
            )

        # S2L-06: Servis tamamen durmadan slot salınamaz.
        # Onaylanmış son (terminal) durum çiftleri haricindeki tüm ara veya uyumsuz durumlar
        # (activating, deactivating, reloading, dead/running uyumsuzlukları vb.) reddedilir.
        current_state_pair = (props_post.active_state, props_post.sub_state)
        if current_state_pair not in APPROVED_TERMINAL_STATES:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_post.active_state,
                cgroup_events_populated=None,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=(
                    f"Unit is not in an approved terminal state (still active/running after stop or intermediate): "
                    f"active_state='{props_post.active_state}', sub_state='{props_post.sub_state}' "
                    f"(expected one of {sorted(APPROVED_TERMINAL_STATES)})"
                ),
            )

        # 4. Hiyerarşik cgroup.events populated=0 kontrolü
        events = self.backend.check_cgroup_events(cgroup_path, unit_name)

        if not events.is_authorized_path:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_post.active_state,
                cgroup_events_populated=events.populated,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"Unauthorized or mismatched cgroup path: {events.error_message}",
            )

        if events.error_message is not None:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_post.active_state,
                cgroup_events_populated=events.populated,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"cgroup.events read error: {events.error_message}",
            )

        if events.verified_unit_name and events.verified_unit_name != unit_name:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_post.active_state,
                cgroup_events_populated=events.populated,
                is_authorized_path=False,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason=f"cgroup.events verified_unit_name mismatch: expected '{unit_name}', got '{events.verified_unit_name}'",
            )

        if events.populated != 0:
            return CleanupVerificationReport(
                unit_name=unit_name,
                cgroup_path=cgroup_path,
                status=STATUS_CLEANUP_UNVERIFIED,
                active_state=props_post.active_state,
                cgroup_events_populated=events.populated,
                is_authorized_path=True,
                slot_action=STATUS_NO_SLOT_RELEASE,
                retry_allowed=False,
                failure_reason="cgroup.events populated != 0 (nested descendant processes still alive)",
            )

        # 5. Başarılı temizlik kanıtlandı
        return CleanupVerificationReport(
            unit_name=unit_name,
            cgroup_path=cgroup_path,
            status=STATUS_CLEANUP_VERIFIED,
            active_state=props_post.active_state,
            cgroup_events_populated=0,
            is_authorized_path=True,
            slot_action=STATUS_SLOT_RELEASED,
            retry_allowed=False,  # retry hiçbir senaryoda yapılmaz (G7)
            failure_reason=None,
        )


# =============================================================================
# Kapasite ve Slot Yöneticisi (Fail-Closed Slot Manager)
# =============================================================================

class SystemdSlotManager:
    """İki-koşuluk smoke bütçesi (G7/G8) ve fail-closed slot yöneticisi.

    Kurallar:
    - En fazla 2 istek (G8). max_requests > 2 kesinlikle reddedilir.
    - Tek aktif slot: İlk istek tamamlanıp doğrulanmış temizlik (release_slot_verified)
      yapılmadan ikinci istek KESİNLİKLE alınamaz.
    - İlk istekte herhangi bir hata (timeout, aşım, crash, temizlik başarısızlığı) olursa
      ikinci POST KESİNLİKLE engellenir (G7).
    - 0 GET /health (sağlık yoklaması yok).
    - Slot ancak kanıtlı cleanup sonrasında salınır.
    """

    def __init__(self, adapter: SmokeSystemdAdapter, max_requests: int = 2) -> None:
        if max_requests > 2:
            raise SmokeSystemdContractError(
                f"G8 kuralı uyarınca max_requests en fazla 2 olabilir (verilen: {max_requests})."
            )
        if max_requests < 1:
            raise SmokeSystemdContractError("max_requests en az 1 olmalıdır.")

        self.adapter = adapter
        self.max_requests = max_requests
        self.request_count = 0
        self.active_slot: bool = False
        self.active_unit_name: Optional[str] = None
        self.slot_blocked = False
        self.last_failure_reason: Optional[str] = None

    def acquire_slot(self, unit_name: Optional[str] = None) -> None:
        """Yeni bir çözüm isteği için slot talep eder."""
        if self.slot_blocked:
            raise SmokeSystemdSlotBlockedError(
                f"Slot kilitli (SLOT_BLOCKED): Önceki istek hatası nedeniyle ikinci istek engellendi (G7 kuralı). "
                f"Gerekçe: {self.last_failure_reason}"
            )

        if self.active_slot:
            raise SmokeSystemdSlotBlockedError(
                "Aktif bir istek zaten yürütülüyor; önceki istek tamamlanıp doğrulanmış temizlik "
                "yapılmadan yeni slot alınamaz."
            )

        if self.request_count >= self.max_requests:
            raise SmokeSystemdSlotBlockedError(
                f"Maksimum istek bütçesi ({self.max_requests}) aşıldı (G8 kuralı)."
            )

        self.request_count += 1
        self.active_slot = True
        self.active_unit_name = unit_name

    def release_slot_verified(self, unit_name: str, cgroup_path: str) -> CleanupVerificationReport:
        """Birim temizliğini doğrular; temizlik başarısız olursa slotu kilitler."""
        if not self.active_slot:
            self.slot_blocked = True
            self.last_failure_reason = "Salınacak aktif slot bulunmuyor."
            raise SmokeSystemdSlotBlockedError(self.last_failure_reason)

        if self.active_unit_name is not None and self.active_unit_name != unit_name:
            self.slot_blocked = True
            self.active_slot = False
            self.last_failure_reason = (
                f"Aktif slot birim kimliği uyuşmazlığı: beklenen '{self.active_unit_name}', alınan '{unit_name}'"
            )
            raise SmokeSystemdCleanupUnverifiedError(self.last_failure_reason)

        try:
            report = self.adapter.verify_and_cleanup_unit(unit_name, cgroup_path)
        except Exception as exc:
            self.slot_blocked = True
            self.active_slot = False
            self.last_failure_reason = f"Temizlik sırasında istisna oluştu: {exc}"
            raise SmokeSystemdCleanupUnverifiedError(self.last_failure_reason) from exc

        if report.status != STATUS_CLEANUP_VERIFIED:
            self.slot_blocked = True
            self.active_slot = False
            self.last_failure_reason = f"Temizlik kanıtlanamadı: {report.failure_reason}"
            raise SmokeSystemdCleanupUnverifiedError(
                f"Temizlik kanıtlanamadığı için slot kilitlendi: {report.failure_reason}"
            )

        self.active_slot = False
        self.active_unit_name = None
        return report

    def mark_failure_and_block_slot(self, reason: str) -> None:
        """Hata durumunda slotu derhal kilitler (ilk hatada ikinci POST yok)."""
        self.slot_blocked = True
        self.active_slot = False
        self.last_failure_reason = reason
