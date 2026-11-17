"""P6/S5/S2-h: YALNIZ statik kaynak adayı ön-kapısı (NO_RUN).

Bu modül hiçbir süreç, soket, dosya, cgroup veya RLIMIT değiştirmez.
1152 MiB yalnız öneri adayıdır; main smoke yürütücüsündeki 512 MiB korunur.
Buradaki PASS bir çalıştırma izni veya gerçek kapasite ölçümü DEĞİLDİR.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

MIB = 1024 * 1024
CURRENT_SMOKE_AS_MIB = 512
CANDIDATE_AS_MIB = 1152
SMOKE_MAX_SOLVE_POSTS = 2
SMOKE_HEALTH_GETS = 0
SMOKE_SOLVER_BUDGET_SECONDS = 5.0
SMOKE_STARTUP_TIMEOUT_SECONDS = 6.0
SMOKE_SOCKET_TIMEOUT_SECONDS = 15.0
SMOKE_ALLOWED_HOST = "127.0.0.1"

# Beşeri risk kararı olmadan sayısal fiziksel/CPU kotaları etkinleştirilmez.
@dataclass(frozen=True)
class ResourceEvidence:
    """Dışarıdan sağlanan doğrulanmış envanter; ölçüm yapmaz."""
    host_memory_capacity_mib: Optional[int] = None
    host_cpu_count: Optional[int] = None
    memory_controller_delegated: Optional[bool] = None
    pids_controller_delegated: Optional[bool] = None
    cpu_controller_delegated: Optional[bool] = None
    physical_memory_limit_mib: Optional[int] = None
    cpu_budget_seconds: Optional[int] = None
    process_group_cleanup_verified: bool = False
    cgroup_descendant_containment_verified: bool = False
    operator_approved_resource_profile: bool = False


@dataclass(frozen=True)
class PreflightDecision:
    status: str
    blockers: Tuple[str, ...]
    candidate_uvicorn_as_mib: int
    candidate_http_worker_as_mib: int
    baseline_smoke_as_mib: int
    physical_memory_limit_mib: Optional[int]
    cpu_budget_seconds: Optional[int]
    scope: str = "STATIC_DESIGN_REVIEW_ONLY_NO_RUN"

    @property
    def is_execution_authorized(self) -> bool:
        """Bu tasarım denetimi hiçbir zaman gerçek koşu yetkisi vermez."""
        return False


def assess_resource_candidate(
    evidence: ResourceEvidence,
    *,
    uvicorn_as_mib: int = CANDIDATE_AS_MIB,
    http_worker_as_mib: int = CANDIDATE_AS_MIB,
    host: str = SMOKE_ALLOWED_HOST,
    max_posts: int = SMOKE_MAX_SOLVE_POSTS,
    health_gets: int = SMOKE_HEALTH_GETS,
    solver_seconds: float = SMOKE_SOLVER_BUDGET_SECONDS,
    startup_seconds: float = SMOKE_STARTUP_TIMEOUT_SECONDS,
    socket_seconds: float = SMOKE_SOCKET_TIMEOUT_SECONDS,
) -> PreflightDecision:
    """Salt aritmetik ve kanıt-kapısı değerlendirmesi: side-effect YOK.

    Yalnız aday profilin tutarlılığını değerlendirir. Kanıt alanları operatör
    tarafından ayrıca doğrulanmalıdır. PASS bile G0-G8 / gerçek koşu izni değildir.
    """
    blocked: list[str] = []
    if uvicorn_as_mib != CANDIDATE_AS_MIB or http_worker_as_mib != CANDIDATE_AS_MIB:
        blocked.append("AS_LIMITS_MUST_MATCH_APPROVED_CANDIDATE_ON_BOTH_LEVELS")
    if host != SMOKE_ALLOWED_HOST:
        blocked.append("HOST_MUST_BE_LITERAL_LOOPBACK")
    if max_posts != 2 or health_gets != 0:
        blocked.append("HTTP_SCOPE_VIOLATION")
    if (solver_seconds, startup_seconds, socket_seconds) != (5.0, 6.0, 15.0):
        blocked.append("TIME_BUDGET_CHANGED")
    if not evidence.operator_approved_resource_profile:
        blocked.append("RESOURCE_PROFILE_NOT_APPROVED")
    if evidence.host_memory_capacity_mib is None or evidence.host_memory_capacity_mib <= 0:
        blocked.append("HOST_MEMORY_NOT_VERIFIED")
    if evidence.host_cpu_count is None or evidence.host_cpu_count <= 0:
        blocked.append("HOST_CPU_NOT_VERIFIED")
    if evidence.memory_controller_delegated is not True:
        blocked.append("CGROUP_MEMORY_DELEGATION_UNVERIFIED")
    if evidence.pids_controller_delegated is not True:
        blocked.append("CGROUP_PIDS_DELEGATION_UNVERIFIED")
    if evidence.physical_memory_limit_mib is None or evidence.physical_memory_limit_mib <= 0:
        blocked.append("PHYSICAL_MEMORY_LIMIT_NOT_APPROVED")
    elif evidence.host_memory_capacity_mib is not None and evidence.host_memory_capacity_mib > 0:
        if evidence.physical_memory_limit_mib >= evidence.host_memory_capacity_mib:
            blocked.append("PHYSICAL_MEMORY_LIMIT_EXCEEDS_HOST_BUDGET")
    if evidence.cpu_budget_seconds is None or evidence.cpu_budget_seconds <= 0:
        blocked.append("CPU_BUDGET_NOT_APPROVED")
    if not evidence.process_group_cleanup_verified:
        blocked.append("WORKER_GROUP_CLEANUP_UNVERIFIED")
    if not evidence.cgroup_descendant_containment_verified:
        blocked.append("CGROUP_DESCENDANT_CONTAINMENT_UNVERIFIED")
    # CPU cgroup controller opsiyonel; yoksa RLIMIT_CPU + wall watchdog ayrıca
    # doğrulanmalı. Bu modül ikisini uygulamaz ve CPU kota garantisi vermez.
    return PreflightDecision(
        status="DESIGN_CHECK_PASS_NOT_EXECUTION_AUTHORIZATION" if not blocked else "BLOCKED",
        blockers=tuple(blocked),
        candidate_uvicorn_as_mib=uvicorn_as_mib,
        candidate_http_worker_as_mib=http_worker_as_mib,
        baseline_smoke_as_mib=CURRENT_SMOKE_AS_MIB,
        physical_memory_limit_mib=evidence.physical_memory_limit_mib,
        cpu_budget_seconds=evidence.cpu_budget_seconds,
    )


def proposed_worker_environment(memory_mib: int = CANDIDATE_AS_MIB) -> dict[str, str]:
    """Yalnız örnek ortam sözlüğü döndürür; os.environ'a YAZMAZ."""
    if memory_mib != CANDIDATE_AS_MIB:
        raise ValueError("1152 MiB dışı kaynak profili ayrı insan onayı gerektirir")
    return {"QIT_HTTP_SOLVER_MEMORY_MB": str(memory_mib), "QIT_HTTP_SOLVER_MAX_ACTIVE": "1"}
