"""P6/S5/S2-i: Smoke Kaynak ve Süreç İzolasyon Muhafızı (NO_RUN).

Bu modül, Uvicorn ve HTTP worker katmanları arasındaki sanal bellek (RLIMIT_AS) uyumunu,
cgroup v2 izolasyon gereksinimlerini, CPU per-process sınırlarını ve süreç ağacı temizliği
kontratını ağsız ve güvenli biçimde doğrular.

PREPARATION_ONLY_NOT_INTEGRATED:
- Varsayılan yürütme sınırı 512 MiB'dir ve korunur.
- 1152 MiB adayı CANDIDATE_PREPARED_NOT_ACTIVE durumundadır; yalnızca tam operatör onayı,
  fiziksel bellek/CPU/pids açık sayısal kotaları ve delege edilmiş cgroup kanıtıyla hazırlanabilir.
- Canlı sistemde veya Uvicorn sunucu yolunda doğrudan 1152 MiB etkinleştirilmez (NO_RUN / NO_CONFIG_CHANGE).
- cgroup isolation not implemented: Bu aşamada yaprak cgroup yazımı yapılmaz.
- full descendant cleanup not proven: HTTP worker ayrı PGID açabildiğinden tam torun temizliği kanıtlanmamıştır.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from qit_solver.smoke_cgroup_adapter import (
    CgroupOperationsBackend,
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

MIB = 1024 * 1024
DEFAULT_SMOKE_MEMORY_MIB = 512
CANDIDATE_SMOKE_MEMORY_MIB = 1152
DEFAULT_SOLVER_MAX_ACTIVE = 1

# Host incelemesinde unprivileged kullanıcı için CPU controller delege edilmemiştir.
CPU_CONTROLLER_UNAVAILABLE = "UNAVAILABLE"
CPU_CONTROLLER_AVAILABLE = "AVAILABLE"


class SmokeResourceGuardError(Exception):
    """Kaynak ön-kapı veya güvenlik kontratı ihlali."""


@dataclass(frozen=True)
class HostCapacityEvidence:
    """Ubuntu hostundan salt-okunur elde edilen sistem kanıtı."""
    mem_total_mib: int
    mem_available_mib: int
    swap_total_mib: int
    swap_used_mib: int
    cpu_count: int
    cgroup_version: str  # örn. "cgroup2fs"
    kernel_version: str  # örn. "6.8.0-149-generic"
    memory_controller_delegated: bool
    pids_controller_delegated: bool
    cpu_controller_delegated: bool
    unprivileged_scope_writable: bool


@dataclass(frozen=True)
class SmokeExecutionProfile:
    """İki katman için senkronize kaynak yürütme profili."""
    uvicorn_rlimit_as_bytes: int
    http_worker_memory_mb: int
    http_worker_env: Dict[str, str]
    physical_memory_max_bytes: Optional[int]
    memory_swap_max_bytes: int
    pids_max: int
    cpu_budget_seconds: Optional[int]
    cpu_controller_status: str
    wall_clock_watchdog_seconds: float
    process_group_cleanup_required: bool
    cgroup_kill_supported: bool
    is_candidate_1152_active: bool
    profile_label: str
    candidate_status: str = "BASELINE_512_ACTIVE"
    is_execution_authorized: bool = False
    full_descendant_cleanup_proven: bool = False
    cgroup_isolation_implemented: bool = False


def evaluate_cgroup_delegation(
    memory_delegated: bool,
    pids_delegated: bool,
    cpu_delegated: bool,
) -> Dict[str, Any]:
    """Cgroup denetleyicilerinin delegasyon ve kullanılabilirlik durumunu değerlendirir."""
    cpu_status = CPU_CONTROLLER_AVAILABLE if cpu_delegated else CPU_CONTROLLER_UNAVAILABLE
    return {
        "memory_delegated": bool(memory_delegated),
        "pids_delegated": bool(pids_delegated),
        "cpu_delegated": bool(cpu_delegated),
        "cpu_controller_status": cpu_status,
        "can_enforce_cgroup_memory": bool(memory_delegated),
        "can_enforce_cgroup_pids": bool(pids_delegated),
        "can_enforce_cgroup_cpu": bool(cpu_delegated),
    }


def is_kernel_cgroup_kill_supported(kernel_version_str: str) -> bool:
    """Linux çekirdeğinin cgroup.kill (>= 5.14) destekleyip desteklemediğini kontrol eder."""
    try:
        parts = kernel_version_str.split("-")[0].split(".")
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
        return (major > 5) or (major == 5 and minor >= 14)
    except Exception:
        return False


def build_default_smoke_profile(
    *,
    wall_watchdog_seconds: float = 15.0,
    kernel_version: str = "6.8.0-149-generic",
) -> SmokeExecutionProfile:
    """Mevcut varsayılan 512 MiB korumalı smoke profilini döndürür."""
    as_bytes = DEFAULT_SMOKE_MEMORY_MIB * MIB
    return SmokeExecutionProfile(
        uvicorn_rlimit_as_bytes=as_bytes,
        http_worker_memory_mb=DEFAULT_SMOKE_MEMORY_MIB,
        http_worker_env={
            "QIT_HTTP_SOLVER_MEMORY_MB": str(DEFAULT_SMOKE_MEMORY_MIB),
            "QIT_HTTP_SOLVER_MAX_ACTIVE": str(DEFAULT_SOLVER_MAX_ACTIVE),
        },
        physical_memory_max_bytes=None,
        memory_swap_max_bytes=0,
        pids_max=8,
        cpu_budget_seconds=None,
        cpu_controller_status=CPU_CONTROLLER_UNAVAILABLE,
        wall_clock_watchdog_seconds=wall_watchdog_seconds,
        process_group_cleanup_required=True,
        cgroup_kill_supported=is_kernel_cgroup_kill_supported(kernel_version),
        is_candidate_1152_active=False,
        profile_label="BASELINE_512_MIB_DEFAULT",
        candidate_status="BASELINE_512_ACTIVE",
        is_execution_authorized=False,
        full_descendant_cleanup_proven=False,
        cgroup_isolation_implemented=False,
    )


def build_candidate_smoke_profile(
    evidence: HostCapacityEvidence,
    *,
    operator_approved_resource_profile: bool,
    operator_authorized_run: bool,
    target_as_mib: int = CANDIDATE_SMOKE_MEMORY_MIB,
    physical_memory_limit_mib: Optional[int] = None,  # S2I-03: Zorunlu açık girdi (onaysız varsayılan yok)
    cpu_budget_seconds: Optional[int] = None,          # S2I-03: Zorunlu açık girdi (onaysız varsayılan yok)
    pids_max: Optional[int] = None,                   # S2I-03: Zorunlu açık girdi (onaysız varsayılan yok)
    wall_watchdog_seconds: float = 15.0,
) -> SmokeExecutionProfile:
    """1152 MiB aday profilini YALNIZCA tüm ön-kapılar ve kanıtlar geçerliyse üretir.

    Fail-closed mantığı: Herhangi bir operatör onayı, delege edilmemiş bellek veya
    kapasite aşımı durumunda sessizce geri çekilmez; açıkça SmokeResourceGuardError fırlatır.

    S2I-03: Profil hazırlansa bile nesne CANDIDATE_PREPARED_NOT_ACTIVE olarak etiketlenir,
    is_candidate_1152_active=False ve is_execution_authorized=False korunur;
    canlı cgroup/AS/CPU etkinleşmez.
    """
    blockers: List[str] = []

    if not operator_approved_resource_profile:
        blockers.append("OPERATOR_RESOURCE_PROFILE_APPROVAL_MISSING")

    if not operator_authorized_run:
        blockers.append("OPERATOR_RUN_AUTHORIZATION_MISSING")

    if target_as_mib != CANDIDATE_SMOKE_MEMORY_MIB:
        blockers.append("TARGET_AS_MIB_MUST_MATCH_1152_CANDIDATE")

    if evidence.cgroup_version != "cgroup2fs":
        blockers.append("CGROUP_V2_REQUIRED")

    if not evidence.memory_controller_delegated:
        blockers.append("CGROUP_MEMORY_DELEGATION_REQUIRED")

    if not evidence.pids_controller_delegated:
        blockers.append("CGROUP_PIDS_DELEGATION_REQUIRED")

    if not evidence.unprivileged_scope_writable:
        blockers.append("UNPRIVILEGED_SCOPE_WRITABLE_REQUIRED")

    if not is_kernel_cgroup_kill_supported(evidence.kernel_version):
        blockers.append("CGROUP_KILL_SUPPORT_REQUIRED")

    # S2I-03: Zorunlu açık girdi denetimleri (onaysız kotalar varsayılan yapılamaz)
    if physical_memory_limit_mib is None or physical_memory_limit_mib <= 0:
        blockers.append("PHYSICAL_MEMORY_LIMIT_REQUIRED")
    elif physical_memory_limit_mib >= evidence.mem_total_mib:
        blockers.append("PHYSICAL_MEMORY_EXCEEDS_HOST_CAPACITY")
    elif physical_memory_limit_mib > evidence.mem_available_mib:
        blockers.append("PHYSICAL_MEMORY_EXCEEDS_AVAILABLE_RAM")

    if cpu_budget_seconds is None or cpu_budget_seconds <= 0:
        blockers.append("CPU_BUDGET_REQUIRED")

    if pids_max is None or pids_max <= 0:
        blockers.append("PIDS_MAX_REQUIRED")

    if blockers:
        raise SmokeResourceGuardError(
            f"1152 MiB aday profili fail-closed reddedildi: {', '.join(blockers)}"
        )

    # CPU controller unprivileged ortamda yoksa UNAVAILABLE olarak bildirilir;
    # asla sahte bir cpu.max kotası iddia edilmez.
    cpu_status = (
        CPU_CONTROLLER_AVAILABLE
        if evidence.cpu_controller_delegated
        else CPU_CONTROLLER_UNAVAILABLE
    )

    as_bytes = target_as_mib * MIB
    phys_bytes = (
        physical_memory_limit_mib * MIB if physical_memory_limit_mib else None
    )

    return SmokeExecutionProfile(
        uvicorn_rlimit_as_bytes=as_bytes,
        http_worker_memory_mb=target_as_mib,
        http_worker_env={
            "QIT_HTTP_SOLVER_MEMORY_MB": str(target_as_mib),
            "QIT_HTTP_SOLVER_MAX_ACTIVE": str(DEFAULT_SOLVER_MAX_ACTIVE),
        },
        physical_memory_max_bytes=phys_bytes,
        memory_swap_max_bytes=0,  # Swap kesinlikle 0 olmalı (swap thrashing önleme)
        pids_max=pids_max,
        cpu_budget_seconds=cpu_budget_seconds,
        cpu_controller_status=cpu_status,
        wall_clock_watchdog_seconds=wall_watchdog_seconds,
        process_group_cleanup_required=True,
        cgroup_kill_supported=is_kernel_cgroup_kill_supported(evidence.kernel_version),
        is_candidate_1152_active=False,  # S2I-03: Yalnızca hazırlandı; cgroup/AS aktif değil
        profile_label="CANDIDATE_1152_MIB_PREPARED_NOT_ACTIVE",
        candidate_status="CANDIDATE_PREPARED_NOT_ACTIVE",
        is_execution_authorized=False,   # Birinci PR sözleşmesi: yürütme izni DEĞİLDİR
        full_descendant_cleanup_proven=False,
        cgroup_isolation_implemented=False,
    )


def validate_two_layer_profile_synchronization(profile: SmokeExecutionProfile) -> None:
    """Uvicorn ve HTTP worker katmanlarının kaynak sınırlarının tam uyumlu olduğunu doğrular."""
    uvicorn_mib = profile.uvicorn_rlimit_as_bytes // MIB
    worker_mib = profile.http_worker_memory_mb
    env_mib_str = profile.http_worker_env.get("QIT_HTTP_SOLVER_MEMORY_MB")

    if uvicorn_mib != worker_mib:
        raise SmokeResourceGuardError(
            f"İki katman uyumsuzluğu: Uvicorn ({uvicorn_mib} MiB) != Worker ({worker_mib} MiB)"
        )

    if env_mib_str != str(worker_mib):
        raise SmokeResourceGuardError(
            f"Ortam değişkeni uyumsuzluğu: QIT_HTTP_SOLVER_MEMORY_MB ({env_mib_str}) != {worker_mib}"
        )

    if not profile.process_group_cleanup_required:
        raise SmokeResourceGuardError("Süreç grubu temizliği (killpg) zorunludur")

    if profile.memory_swap_max_bytes != 0:
        raise SmokeResourceGuardError("Swap kısıtlaması (memory.swap.max = 0) zorunludur")

    # S2I-03: Aday profil asla aktif gösterilemez
    if profile.is_candidate_1152_active:
        raise SmokeResourceGuardError(
            "1152 MiB aday profili doğrudan aktif gösterilemez; is_candidate_1152_active False olmalıdır."
        )


def validate_server_execution_guard(
    rlimit_as_bytes: int,
    worker_memory_mb: Optional[int],
) -> None:
    """Sunucu başlatma yolunda bellek sınırlarının fail-closed denetimi (S2I-01).

    #205 pilot modeli: `rlimit_as_bytes`, çözücü worker alt-sürecine
    (`QIT_HTTP_SOLVER_MEMORY_MB`) uygulanacak RLIMIT_AS değeridir; Uvicorn sürecine
    RLIMIT_AS uygulanmaz. `worker_memory_mb` verilirse bu değerle birebir eşleşmelidir.

    Eşleşmeyen sınırlar veya 1152 canlı aktivasyon girişimi işlem başlatılmadan
    reddedilir; Popen asla çağrılmaz.
    """
    expected_mb = rlimit_as_bytes // MIB
    actual_mb = worker_memory_mb if worker_memory_mb is not None else expected_mb

    if actual_mb != expected_mb:
        raise SmokeResourceGuardError(
            f"Bellek sınırı uyumsuzluğu: worker RLIMIT_AS ({expected_mb} MiB) "
            f"ile QIT_HTTP_SOLVER_MEMORY_MB ({actual_mb} MiB) eşleşmiyor; işlem başlatılmadan reddedildi."
        )

    if actual_mb != DEFAULT_SMOKE_MEMORY_MIB or rlimit_as_bytes != (DEFAULT_SMOKE_MEMORY_MIB * MIB):
        raise SmokeResourceGuardError(
            f"1152 MiB aday profili PREPARATION_ONLY_NOT_INTEGRATED durumundadır; "
            f"mevcut {DEFAULT_SMOKE_MEMORY_MIB} MiB çalışma sınırı aşılamaz ({actual_mb} MiB talep edildi). "
            "İşlem başlatılmadan fail-closed reddedildi."
        )
