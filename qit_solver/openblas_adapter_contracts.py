"""Pure data contracts and inert mock backend interface for Issue #155 (Package A).

PACKAGE_A_ONLY / NO_OS_CALL / MOCK_ONLY / NO_REAL_BACKEND:
- Defines ONLY pure, immutable data contracts (`IsolationProfile`,
  `PartialTraceDiagnosticNote`, `AdapterPreflightContract`,
  `AdapterPreflightEvaluation`, `AdapterCellExecutionResult`), canonical
  fail-closed gate constants, the structural `ExecutionBackend` Protocol, and
  the completely inert default `InertExecutionBackend`.
- Contains NO real backend implementation, NO subprocess/process launcher,
  NO PID/pidfd/watchdog/OS lifecycle calls, NO `/proc` or filesystem probing,
  NO OS signaling, NO HTTP/worker/solver execution, and NO Stage 1A
  (`systemd-run`/D-Bus/cgroup/ledger) reuse.
- Importing this module executes NO host checks and produces NO side effects.
- These contracts provide NO real runtime security guarantee on their own and
  NEVER authorize live execution or `OPENBLAS_RUNTIME_RESOLUTION = RESOLVED`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

from qit_solver import openblas_mock_validation as mv

# ---------------------------------------------------------------------------
# Canonical Package A Scope & Gate Constants (Pure Data)
# ---------------------------------------------------------------------------

ADAPTER_DESIGN_DOC_PATH = "docs/openblas_execution_adapter_design_NO_RUN.md"
ADAPTER_CONTRACTS_SCHEMA_VERSION = "openblas_adapter_contracts/v1"
PACKAGE_A_SCOPE_LOCK = (
    "PACKAGE_A_ONLY / NO_OS_CALL / MOCK_ONLY / NO_TEST_RUN / NO_REAL_BACKEND / "
    "NO_LIVE_PROBE / NO_HOST_ACTION / NO_RUN / NO_RETRY"
)

# Canonical blocking gate constants (design doc Section 2, 3, 4 & Issue #155 #7106490217)
PILOT_RESOURCE_ISOLATION_UNPROVEN = "PILOT_RESOURCE_ISOLATION_UNPROVEN"
CONTAINER_LIFECYCLE_UNPROVEN = "CONTAINER_LIFECYCLE_UNPROVEN"
ENV_PARITY_UNPROVEN = "ENV_PARITY_UNPROVEN"
DESIGN_NOT_READY = "DESIGN_NOT_READY"
NO_LIVE_GO = "NO_LIVE_GO"

# Related immutable safety/decision lock constants
BARE_HOST_LIFECYCLE_UNMITIGATED = "UNMITIGATED"
STAGE1A_REUSE_FORBIDDEN = "STAGE1A_REUSE_FORBIDDEN"
ADAPTER_CODING_NOT_AUTHORIZED = "ADAPTER_CODING_NOT_AUTHORIZED"
LIVE_RUN_NOT_AUTHORIZED = "LIVE_RUN_NOT_AUTHORIZED"
MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED = "MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED"
REAL_EXECUTION_MODE_NOT_AUTHORIZED = "REAL_EXECUTION_MODE_NOT_AUTHORIZED_IN_PACKAGE_A"
REAL_BACKEND_INJECTION_FORBIDDEN = "REAL_BACKEND_INJECTION_FORBIDDEN"
EVIDENCE_REFERENCE_MISSING = "EVIDENCE_REFERENCE_MISSING"
HUMAN_APPROVAL_MISSING = "HUMAN_APPROVAL_MISSING"
HUMAN_APPROVAL_REFERENCE_MISSING = "HUMAN_APPROVAL_REFERENCE_MISSING"
SAME_HOST_TIER_CANNOT_CLAIM_UNSHARED_PILOT_HOST = (
    "SAME_HOST_TIER_CANNOT_CLAIM_UNSHARED_PILOT_HOST"
)

# Canonical protocol/design contract bounds (pure data; production 512 MiB limit unchanged)
P1_WATCHDOG_TIMEOUT_SECONDS_MAX: float = float(mv.TARGET_WATCHDOG_TIMEOUTS[mv.TARGET_P1])
P2_WATCHDOG_TIMEOUT_SECONDS_MAX: float = float(mv.TARGET_WATCHDOG_TIMEOUTS[mv.TARGET_P2])
MATRIX_CELL_COUNT_REQUIRED: int = len(mv.CANONICAL_MATRIX)
REPEATS_PER_CELL_REQUIRED: int = 1
STREAM_CAPTURE_MAX_BYTES: int = 4 * 1024 * 1024  # 4 MiB per-stream stdout/stderr cap

PREFLIGHT_STATUS_DESIGN_NOT_READY = DESIGN_NOT_READY
PREFLIGHT_STATUS_CONTRACT_SATISFIED_MOCK_ONLY = "CONTRACT_SATISFIED_MOCK_ONLY"

# Re-exported canonical resolution defaults (reconciled with openblas_mock_validation.py)
DEFAULT_EXECUTION_MODE = mv.EXECUTION_MODE_MOCK_ONLY
OPENBLAS_RUNTIME_RESOLUTION_DEFAULT = mv.OPENBLAS_RUNTIME_RESOLUTION_DEFAULT
OPENBLAS_RUNTIME_RESOLUTION_DETAIL = mv.OPENBLAS_RUNTIME_RESOLUTION_DETAIL

# Canonical isolation tiers (design doc Section 2.1 & 4.2)
ISOLATION_TIER_UNSELECTED = "UNSELECTED"
ISOLATION_TIER_1_BARE_HOST = "LEVEL_1_BARE_HOST"
ISOLATION_TIER_2_ROOTLESS_CONTAINER = "LEVEL_2_ROOTLESS_CONTAINER"
ISOLATION_TIER_3_SAME_HOST_VM = "LEVEL_3_SAME_HOST_VM"
ISOLATION_TIER_4_SEPARATE_LINUX_HOST = "LEVEL_4_SEPARATE_LINUX_HOST"

ALLOWED_ISOLATION_TIERS = frozenset({
    ISOLATION_TIER_1_BARE_HOST,
    ISOLATION_TIER_2_ROOTLESS_CONTAINER,
    ISOLATION_TIER_3_SAME_HOST_VM,
    ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
})

# Stage 1A identifiers strictly forbidden across all adapter contracts and implementations.
# Note: pure lexical/normalized string list only; NOT a substitute for AST or OS-level audit.
FORBIDDEN_STAGE1A_IDENTIFIERS: tuple[str, ...] = (
    "systemd-run",
    "systemd_run",
    "systemctl",
    "busctl",
    "dbus",
    "org.freedesktop.systemd1",
    "/run/systemd",
    "/sys/fs/cgroup",
    "cgroup.procs",
    "cgroup.kill",
    "memory.max",
    "smoke_systemd_adapter",
    "smoke_cgroup_adapter",
    ".stage1a-ledger-v1",
    "stage1a-once.json",
    "stage1a",
    "stage_1a",
    "stage-1a",
    "host_claim",
    "host-claim",
)

_PARTIAL_TRACE_LIB_TOKEN_RE = re.compile(r"([A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*)")


class ContractValidationError(ValueError):
    """Raised fail-closed when pure adapter contract data has invalid types or values."""


# ---------------------------------------------------------------------------
# Pure Internal Type-Validation Helpers
# ---------------------------------------------------------------------------

def _require_bool(value: Any, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise ContractValidationError(f"INVALID_TYPE:{field_name}:expected_bool")
    return value


def _require_non_empty_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"INVALID_OR_MISSING_STR:{field_name}")
    return value


def _require_real_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ContractValidationError(f"INVALID_TYPE:{field_name}:expected_int")
    return value


def _require_finite_positive_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractValidationError(f"INVALID_TYPE:{field_name}:expected_number")
    num = float(value)
    if not math.isfinite(num) or num <= 0.0:
        raise ContractValidationError(f"INVALID_VALUE:{field_name}:must_be_finite_positive")
    return num


def _require_str_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise ContractValidationError(f"INVALID_TYPE:{field_name}:expected_tuple_of_str")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ContractValidationError(f"INVALID_ITEM:{field_name}:expected_non_empty_str")
    return value


def _require_int_tuple(value: Any, field_name: str) -> tuple[int, ...]:
    if not isinstance(value, tuple) or len(value) == 0:
        raise ContractValidationError(f"INVALID_TYPE:{field_name}:expected_non_empty_tuple_of_int")
    for item in value:
        _require_real_int(item, f"{field_name}[]")
    return value


def _dedupe_preserve_order(items: Sequence[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return tuple(ordered)


def _extract_partial_trace_lib_token(line: str, fallback_pattern: str) -> str:
    """Extract a concrete `.so` filename associated with `fallback_pattern` from a trace line.

    Pure string helper: selects a `.so` token ONLY when it matches `fallback_pattern`
    unambiguously (ignoring unrelated earlier `.so` tokens such as `libpython.so`).
    Falls back to `fallback_pattern` when no `.so` token matches or when multiple distinct
    `.so` tokens match ambiguously on the same line.
    """
    pattern_lower = fallback_pattern.lower()
    matching_tokens = _dedupe_preserve_order(
        [
            token
            for token in _PARTIAL_TRACE_LIB_TOKEN_RE.findall(line)
            if pattern_lower in token.lower()
        ]
    )
    if len(matching_tokens) == 1:
        return matching_tokens[0]
    return fallback_pattern


def has_forbidden_stage1a_reference(text: str) -> bool:
    """Return True if text references any forbidden Stage 1A mechanism (pure string check).

    Fail-closed on non-`str` inputs (`ContractValidationError`). Performs slash and case
    normalization on pure strings only; this is NOT a real AST, static-analysis, or OS-level
    enforcement check.
    """
    if not isinstance(text, str):
        raise ContractValidationError("INVALID_TYPE:text:expected_str")
    normalized = re.sub(r"/+", "/", text.strip().lower().replace("\\", "/"))
    return any(token in normalized for token in FORBIDDEN_STAGE1A_IDENTIFIERS)


def assert_mock_cannot_resolve_runtime(
    claimed_resolution: Any,
    *,
    execution_mode: str = DEFAULT_EXECUTION_MODE,
) -> None:
    """Fail-closed guard rejecting any attempt to claim runtime RESOLVED from mock data."""
    _require_non_empty_str(execution_mode, "execution_mode")
    if not isinstance(claimed_resolution, str) or not claimed_resolution.strip():
        raise ContractValidationError("INVALID_OR_MISSING_STR:claimed_runtime_resolution")
    if execution_mode != DEFAULT_EXECUTION_MODE:
        raise ContractValidationError(REAL_EXECUTION_MODE_NOT_AUTHORIZED)
    if claimed_resolution != OPENBLAS_RUNTIME_RESOLUTION_DEFAULT:
        raise ContractValidationError(MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED)


# ---------------------------------------------------------------------------
# Pure Data Contracts (Frozen Dataclasses)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IsolationProfile:
    """Pure-data isolation declaration for a future execution adapter (fail-closed defaults).

    All defaults are fail-closed (`UNSELECTED`, unproven prerequisites, `pilot_host_shared=True`),
    yielding `DESIGN_NOT_READY` and `NO_LIVE_GO`.

    Security boundary note (A1-1 / A1-2):
    - `*_proven` booleans and `evidence_references` are pure in-memory declarations ONLY; this
      dataclass performs NO host inspection, does NOT verify the real environment, and NEVER
      authorizes live execution.
    - L1 (`LEVEL_1_BARE_HOST`), L2 (`LEVEL_2_ROOTLESS_CONTAINER`), and L3 (`LEVEL_3_SAME_HOST_VM`)
      share the same physical host as the desktop pilot (`pilot_host_shared` MUST remain `True`);
      claiming `pilot_host_shared=False` on L1/L2/L3 is rejected fail-closed and zero pilot impact
      is NEVER claimed without separate independent proof.
    """

    tier: str = ISOLATION_TIER_UNSELECTED
    stage1a_reused: bool = False
    stage1a_references: tuple[str, ...] = ()
    evidence_references: tuple[str, ...] = ()
    pidfd_waitid_supported: bool = False
    pdeathsig_child_only_supported: bool = False
    bare_host_residual_risk_exception_approved: bool = False
    container_direct_pid1_chain_proven: bool = False
    container_non_stage1a_resource_limits_proven: bool = False
    vm_resource_quota_and_host_reserve_proven: bool = False
    vm_hypervisor_cleanup_proven: bool = False
    remote_env_parity_proven: bool = False
    remote_zero_shared_fs_and_net_proven: bool = False
    pilot_host_shared: bool = True

    def __post_init__(self) -> None:
        _require_non_empty_str(self.tier, "tier")
        _require_bool(self.stage1a_reused, "stage1a_reused")
        _require_str_tuple(self.stage1a_references, "stage1a_references")
        _require_str_tuple(self.evidence_references, "evidence_references")
        _require_bool(self.pidfd_waitid_supported, "pidfd_waitid_supported")
        _require_bool(self.pdeathsig_child_only_supported, "pdeathsig_child_only_supported")
        _require_bool(
            self.bare_host_residual_risk_exception_approved,
            "bare_host_residual_risk_exception_approved",
        )
        _require_bool(
            self.container_direct_pid1_chain_proven,
            "container_direct_pid1_chain_proven",
        )
        _require_bool(
            self.container_non_stage1a_resource_limits_proven,
            "container_non_stage1a_resource_limits_proven",
        )
        _require_bool(
            self.vm_resource_quota_and_host_reserve_proven,
            "vm_resource_quota_and_host_reserve_proven",
        )
        _require_bool(self.vm_hypervisor_cleanup_proven, "vm_hypervisor_cleanup_proven")
        _require_bool(self.remote_env_parity_proven, "remote_env_parity_proven")
        _require_bool(
            self.remote_zero_shared_fs_and_net_proven,
            "remote_zero_shared_fs_and_net_proven",
        )
        _require_bool(self.pilot_host_shared, "pilot_host_shared")

    def pilot_host_sharing_semantics(self) -> str:
        """Return explicit pure-data semantics for `pilot_host_shared` under this tier."""
        if self.tier == ISOLATION_TIER_1_BARE_HOST:
            return (
                "SAME_PHYSICAL_HOST_SHARED: bare-host shares kernel/RAM/CPU/disk with pilot; "
                "zero pilot impact cannot be claimed."
            )
        if self.tier == ISOLATION_TIER_2_ROOTLESS_CONTAINER:
            return (
                "SAME_PHYSICAL_HOST_SHARED: rootless container shares host kernel/RAM/CPU with "
                "pilot; zero pilot impact cannot be claimed without independent non-Stage1A proof."
            )
        if self.tier == ISOLATION_TIER_3_SAME_HOST_VM:
            return (
                "SAME_PHYSICAL_HOST_SHARED: same-host VM shares physical host RAM/CPU/disk with "
                "pilot; zero pilot impact cannot be claimed even with quota/cleanup proofs."
            )
        if self.tier == ISOLATION_TIER_4_SEPARATE_LINUX_HOST:
            if self.pilot_host_shared:
                return (
                    "PILOT_HOST_SHARED_CONTRADICTS_L4: separate Linux host tier requires "
                    "pilot_host_shared=False."
                )
            return (
                "SEPARATE_PHYSICAL_HOST_DECLARED: requires pilot_host_shared=False plus "
                "env-parity and zero-shared-fs/net evidence references."
            )
        return "UNSELECTED_OR_UNSUPPORTED_TIER: pilot host resource isolation unproven."

    def blocking_gates(self) -> tuple[str, ...]:
        """Return deterministic fail-closed blocking gates for this isolation declaration."""
        gates: list[str] = []

        if (
            self.stage1a_reused
            or self.stage1a_references
            or has_forbidden_stage1a_reference(self.tier)
            or any(has_forbidden_stage1a_reference(ref) for ref in self.evidence_references)
        ):
            gates.extend((STAGE1A_REUSE_FORBIDDEN, DESIGN_NOT_READY, NO_LIVE_GO))

        if self.tier not in ALLOWED_ISOLATION_TIERS:
            gates.extend((PILOT_RESOURCE_ISOLATION_UNPROVEN, DESIGN_NOT_READY, NO_LIVE_GO))
            return _dedupe_preserve_order(gates)

        if not self.pidfd_waitid_supported or not self.pdeathsig_child_only_supported:
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.tier == ISOLATION_TIER_1_BARE_HOST:
            if not self.pilot_host_shared:
                gates.append(SAME_HOST_TIER_CANNOT_CLAIM_UNSHARED_PILOT_HOST)
            gates.extend((
                BARE_HOST_LIFECYCLE_UNMITIGATED,
                PILOT_RESOURCE_ISOLATION_UNPROVEN,
                DESIGN_NOT_READY,
                NO_LIVE_GO,
            ))
        elif self.tier == ISOLATION_TIER_2_ROOTLESS_CONTAINER:
            if not self.pilot_host_shared:
                gates.extend((
                    SAME_HOST_TIER_CANNOT_CLAIM_UNSHARED_PILOT_HOST,
                    PILOT_RESOURCE_ISOLATION_UNPROVEN,
                    DESIGN_NOT_READY,
                    NO_LIVE_GO,
                ))
            if not self.container_direct_pid1_chain_proven:
                gates.append(CONTAINER_LIFECYCLE_UNPROVEN)
            if not self.container_non_stage1a_resource_limits_proven:
                gates.append(PILOT_RESOURCE_ISOLATION_UNPROVEN)
            if (
                not self.container_direct_pid1_chain_proven
                or not self.container_non_stage1a_resource_limits_proven
            ):
                gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))
            if not self.evidence_references:
                gates.extend((EVIDENCE_REFERENCE_MISSING, DESIGN_NOT_READY, NO_LIVE_GO))
        elif self.tier == ISOLATION_TIER_3_SAME_HOST_VM:
            if not self.pilot_host_shared:
                gates.extend((
                    SAME_HOST_TIER_CANNOT_CLAIM_UNSHARED_PILOT_HOST,
                    PILOT_RESOURCE_ISOLATION_UNPROVEN,
                    DESIGN_NOT_READY,
                    NO_LIVE_GO,
                ))
            if (
                not self.vm_resource_quota_and_host_reserve_proven
                or not self.vm_hypervisor_cleanup_proven
            ):
                gates.extend((PILOT_RESOURCE_ISOLATION_UNPROVEN, DESIGN_NOT_READY, NO_LIVE_GO))
            if not self.evidence_references:
                gates.extend((EVIDENCE_REFERENCE_MISSING, DESIGN_NOT_READY, NO_LIVE_GO))
        elif self.tier == ISOLATION_TIER_4_SEPARATE_LINUX_HOST:
            if not self.remote_env_parity_proven:
                gates.append(ENV_PARITY_UNPROVEN)
            if not self.remote_zero_shared_fs_and_net_proven or self.pilot_host_shared:
                gates.append(PILOT_RESOURCE_ISOLATION_UNPROVEN)
            if (
                not self.remote_env_parity_proven
                or not self.remote_zero_shared_fs_and_net_proven
                or self.pilot_host_shared
            ):
                gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))
            if not self.evidence_references:
                gates.extend((EVIDENCE_REFERENCE_MISSING, DESIGN_NOT_READY, NO_LIVE_GO))

        return _dedupe_preserve_order(gates)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "stage1a_reused": self.stage1a_reused,
            "stage1a_references": list(self.stage1a_references),
            "evidence_references": list(self.evidence_references),
            "pidfd_waitid_supported": self.pidfd_waitid_supported,
            "pdeathsig_child_only_supported": self.pdeathsig_child_only_supported,
            "bare_host_residual_risk_exception_approved": (
                self.bare_host_residual_risk_exception_approved
            ),
            "container_direct_pid1_chain_proven": self.container_direct_pid1_chain_proven,
            "container_non_stage1a_resource_limits_proven": (
                self.container_non_stage1a_resource_limits_proven
            ),
            "vm_resource_quota_and_host_reserve_proven": (
                self.vm_resource_quota_and_host_reserve_proven
            ),
            "vm_hypervisor_cleanup_proven": self.vm_hypervisor_cleanup_proven,
            "remote_env_parity_proven": self.remote_env_parity_proven,
            "remote_zero_shared_fs_and_net_proven": self.remote_zero_shared_fs_and_net_proven,
            "pilot_host_shared": self.pilot_host_shared,
            "pilot_host_sharing_semantics": self.pilot_host_sharing_semantics(),
            "blocking_gates": list(self.blocking_gates()),
        }


@dataclass(frozen=True)
class PartialTraceDiagnosticNote:
    """Pure-data trace diagnostic preserving `NOT_OBSERVED` schema without losing partial matches.

    Aligned with `docs/openblas_execution_adapter_design_NO_RUN.md` Section 1.2 item 4:
    - An incomplete/partial trace MUST stay `openblas_maps_status == "NOT_OBSERVED"`,
      `openblas_maps_match_count is None`, and `matched_libraries is None` (NEVER coerced to
      `OBSERVED_ZERO` or `0`).
    - Any forbidden library token observed in that partial trace is preserved separately in
      `partial_trace_diagnostic_matches` and `diagnostic_note` for operator visibility.
    """

    openblas_maps_status: str = mv.MAPS_NOT_OBSERVED
    openblas_maps_match_count: int | None = None
    matched_libraries: tuple[str, ...] | None = None
    openblas_trace_source: str = mv.TRACE_SOURCE_NONE
    openblas_trace_complete: bool = False
    partial_trace_diagnostic_matches: tuple[str, ...] = ()
    diagnostic_note: str | None = None

    def __post_init__(self) -> None:
        _require_non_empty_str(self.openblas_maps_status, "openblas_maps_status")
        if self.openblas_maps_status not in mv.ALLOWED_MAPS_STATUSES:
            raise ContractValidationError("INVALID_VALUE:openblas_maps_status")
        _require_non_empty_str(self.openblas_trace_source, "openblas_trace_source")
        if self.openblas_trace_source not in mv.ALLOWED_TRACE_SOURCES:
            raise ContractValidationError("INVALID_VALUE:openblas_trace_source")
        _require_bool(self.openblas_trace_complete, "openblas_trace_complete")
        _require_str_tuple(
            self.partial_trace_diagnostic_matches,
            "partial_trace_diagnostic_matches",
        )
        if self.diagnostic_note is not None:
            _require_non_empty_str(self.diagnostic_note, "diagnostic_note")

        if self.openblas_maps_match_count is not None:
            count = _require_real_int(self.openblas_maps_match_count, "openblas_maps_match_count")
            if count < 0:
                raise ContractValidationError("INVALID_VALUE:openblas_maps_match_count:negative")
        if self.matched_libraries is not None:
            if not isinstance(self.matched_libraries, tuple):
                raise ContractValidationError("INVALID_TYPE:matched_libraries:expected_tuple_or_none")
            for lib in self.matched_libraries:
                _require_non_empty_str(lib, "matched_libraries[]")

        # Strict fail-closed invariants: partial/incomplete trace is ALWAYS NOT_OBSERVED with None
        if not self.openblas_trace_complete or self.openblas_trace_source == mv.TRACE_SOURCE_NONE:
            if self.openblas_maps_status != mv.MAPS_NOT_OBSERVED:
                raise ContractValidationError("INCOMPLETE_TRACE_MUST_BE_NOT_OBSERVED")
            if self.openblas_maps_match_count is not None:
                raise ContractValidationError("NOT_OBSERVED_COERCED_TO_NON_NULL_COUNT")
            if self.matched_libraries is not None:
                raise ContractValidationError("NOT_OBSERVED_MATCHED_LIBS_MUST_BE_NULL")

        if self.openblas_maps_status == mv.MAPS_NOT_OBSERVED:
            if self.openblas_maps_match_count is not None:
                raise ContractValidationError("NOT_OBSERVED_COERCED_TO_NON_NULL_COUNT")
            if self.matched_libraries is not None:
                raise ContractValidationError("NOT_OBSERVED_MATCHED_LIBS_MUST_BE_NULL")
        elif self.openblas_maps_status == mv.MAPS_OBSERVED_ZERO:
            if self.openblas_maps_match_count != 0 or self.matched_libraries != ():
                raise ContractValidationError("OBSERVED_ZERO_SCHEMA_MISMATCH")
            if self.partial_trace_diagnostic_matches:
                raise ContractValidationError(
                    "OBSERVED_ZERO_CONTRADICTS_PARTIAL_DIAGNOSTIC_MATCHES"
                )
        elif self.openblas_maps_status == mv.MAPS_OBSERVED_MATCH:
            if (
                self.openblas_maps_match_count is None
                or self.openblas_maps_match_count < 1
                or self.matched_libraries is None
                or len(self.matched_libraries) != self.openblas_maps_match_count
            ):
                raise ContractValidationError("OBSERVED_MATCH_SCHEMA_MISMATCH")

        if self.openblas_trace_complete and self.partial_trace_diagnostic_matches:
            raise ContractValidationError(
                "COMPLETE_TRACE_MUST_NOT_CARRY_PARTIAL_DIAGNOSTIC_MATCHES"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "openblas_maps_status": self.openblas_maps_status,
            "openblas_maps_match_count": self.openblas_maps_match_count,
            "matched_libraries": (
                list(self.matched_libraries) if self.matched_libraries is not None else None
            ),
            "openblas_trace_source": self.openblas_trace_source,
            "openblas_trace_complete": self.openblas_trace_complete,
            "partial_trace_diagnostic_matches": list(self.partial_trace_diagnostic_matches),
            "diagnostic_note": self.diagnostic_note,
        }


def build_partial_trace_diagnostic_note(
    worker_pid: int,
    trace_files_by_name: Mapping[str, str],
    *,
    prefix: str = "ld_debug.log",
    truncated: bool = False,
    max_bytes: int = mv.LD_DEBUG_MAX_TRACE_BYTES,
    allow_early_enomem_completion: bool = False,
) -> PartialTraceDiagnosticNote:
    """Evaluate in-memory `LD_DEBUG` traces via `openblas_mock_validation` and preserve partial matches.

    Pure in-memory function; performs NO filesystem or host access.
    """
    _require_real_int(worker_pid, "worker_pid")
    if worker_pid <= 0:
        raise ContractValidationError("INVALID_VALUE:worker_pid:must_be_positive")
    if not isinstance(trace_files_by_name, Mapping):
        raise ContractValidationError("INVALID_TYPE:trace_files_by_name:expected_mapping")
    _require_non_empty_str(prefix, "prefix")
    _require_bool(truncated, "truncated")
    _require_real_int(max_bytes, "max_bytes")
    if max_bytes <= 0 or max_bytes > mv.LD_DEBUG_MAX_TRACE_BYTES:
        raise ContractValidationError("INVALID_VALUE:max_bytes:must_be_between_1_and_16_mib")
    _require_bool(allow_early_enomem_completion, "allow_early_enomem_completion")

    evaluated = mv.evaluate_ld_debug_trace_bundle(
        worker_pid,
        trace_files_by_name,
        prefix=prefix,
        truncated=truncated,
        max_bytes=max_bytes,
        allow_early_enomem_completion=allow_early_enomem_completion,
    )

    partial_matches: list[str] = []
    if evaluated["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED:
        for fname in sorted(k for k in trace_files_by_name if isinstance(k, str)):
            content = trace_files_by_name.get(fname)
            if not isinstance(content, str):
                continue
            for line in content.splitlines():
                lower_line = line.lower()
                for pattern in mv.FORBIDDEN_LIBRARY_PATTERNS:
                    if pattern in lower_line:
                        partial_matches.append(_extract_partial_trace_lib_token(line, pattern))

    deduped_partial = _dedupe_preserve_order(partial_matches)
    diagnostic_note: str | None = None
    if evaluated["openblas_maps_status"] == mv.MAPS_NOT_OBSERVED:
        if deduped_partial:
            diagnostic_note = (
                "PARTIAL_TRACE_FORBIDDEN_LIBRARY_SIGNAL_PRESERVED: "
                "trace remains NOT_OBSERVED (never OBSERVED_ZERO)."
            )
        else:
            diagnostic_note = "INCOMPLETE_OR_MISSING_TRACE: remains NOT_OBSERVED (never OBSERVED_ZERO)."

    raw_libs = evaluated["matched_libraries"]
    matched_libs_tuple = tuple(raw_libs) if isinstance(raw_libs, list) else None
    return PartialTraceDiagnosticNote(
        openblas_maps_status=evaluated["openblas_maps_status"],
        openblas_maps_match_count=evaluated["openblas_maps_match_count"],
        matched_libraries=matched_libs_tuple,
        openblas_trace_source=evaluated["openblas_trace_source"],
        openblas_trace_complete=evaluated["openblas_trace_complete"],
        partial_trace_diagnostic_matches=deduped_partial,
        diagnostic_note=diagnostic_note,
    )


@dataclass(frozen=True)
class AdapterPreflightEvaluation:
    """Immutable fail-closed evaluation result for `AdapterPreflightContract`."""

    schema_version: str
    package_scope: str
    contract_valid: bool
    gate_status: str
    live_go_allowed: bool
    openblas_runtime_resolution: str
    openblas_runtime_resolution_detail: str
    real_runtime_resolved: bool
    blocking_gates: tuple[str, ...]
    violations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "package_scope": self.package_scope,
            "contract_valid": self.contract_valid,
            "gate_status": self.gate_status,
            "live_go_allowed": self.live_go_allowed,
            "openblas_runtime_resolution": self.openblas_runtime_resolution,
            "openblas_runtime_resolution_detail": self.openblas_runtime_resolution_detail,
            "real_runtime_resolved": self.real_runtime_resolved,
            "blocking_gates": list(self.blocking_gates),
            "violations": list(self.violations),
        }


@dataclass(frozen=True)
class AdapterPreflightContract:
    """Pure-data preflight contract for a future OpenBLAS validation adapter.

    Defaults are strictly fail-closed (`MOCK_ONLY`, `UNSELECTED` isolation, all human gates
    `False`, `NOT_RESOLVED`). In Package A, evaluation NEVER returns `live_go_allowed=True`
    and NEVER elevates `OPENBLAS_RUNTIME_RESOLUTION` to `RESOLVED`.
    """

    isolation_profile: IsolationProfile = field(default_factory=IsolationProfile)
    execution_mode: str = DEFAULT_EXECUTION_MODE
    protocol_doc: str = mv.PROTOCOL_DOC_PATH
    design_doc: str = ADAPTER_DESIGN_DOC_PATH
    rlimit_as_bytes_allowed: tuple[int, ...] = (
        mv.RLIMIT_128_MIB_BYTES,
        mv.RLIMIT_512_MIB_BYTES,
    )
    parent_openblas_threads_allowed: tuple[int, ...] = (1, 4)
    malloc_arena_max: int = mv.MALLOC_ARENA_MAX_REQUIRED
    ld_debug_max_trace_bytes: int = mv.LD_DEBUG_MAX_TRACE_BYTES
    session_max_wall_seconds: float = mv.SESSION_MAX_WALL_SECONDS
    p1_watchdog_timeout_seconds: float = P1_WATCHDOG_TIMEOUT_SECONDS_MAX
    p2_watchdog_timeout_seconds: float = P2_WATCHDOG_TIMEOUT_SECONDS_MAX
    matrix_cell_count: int = MATRIX_CELL_COUNT_REQUIRED
    repeats_per_cell: int = REPEATS_PER_CELL_REQUIRED
    stdout_stderr_max_bytes: int = STREAM_CAPTURE_MAX_BYTES
    retry_policy: str = mv.RETRY_POLICY_NO_RETRY
    stage1a_reused: bool = False
    human_design_review_approved: bool = False
    human_adapter_code_approved: bool = False
    human_static_audit_passed: bool = False
    human_live_run_approved: bool = False
    human_approval_references: tuple[str, ...] = ()
    claimed_runtime_resolution: str = OPENBLAS_RUNTIME_RESOLUTION_DEFAULT

    def __post_init__(self) -> None:
        if not isinstance(self.isolation_profile, IsolationProfile):
            raise ContractValidationError("INVALID_TYPE:isolation_profile:expected_IsolationProfile")
        _require_non_empty_str(self.execution_mode, "execution_mode")
        _require_non_empty_str(self.protocol_doc, "protocol_doc")
        _require_non_empty_str(self.design_doc, "design_doc")
        _require_int_tuple(self.rlimit_as_bytes_allowed, "rlimit_as_bytes_allowed")
        _require_int_tuple(self.parent_openblas_threads_allowed, "parent_openblas_threads_allowed")
        _require_real_int(self.malloc_arena_max, "malloc_arena_max")
        _require_real_int(self.ld_debug_max_trace_bytes, "ld_debug_max_trace_bytes")
        _require_finite_positive_float(self.session_max_wall_seconds, "session_max_wall_seconds")
        _require_finite_positive_float(
            self.p1_watchdog_timeout_seconds,
            "p1_watchdog_timeout_seconds",
        )
        _require_finite_positive_float(
            self.p2_watchdog_timeout_seconds,
            "p2_watchdog_timeout_seconds",
        )
        _require_real_int(self.matrix_cell_count, "matrix_cell_count")
        _require_real_int(self.repeats_per_cell, "repeats_per_cell")
        _require_real_int(self.stdout_stderr_max_bytes, "stdout_stderr_max_bytes")
        _require_non_empty_str(self.retry_policy, "retry_policy")
        _require_bool(self.stage1a_reused, "stage1a_reused")
        _require_bool(self.human_design_review_approved, "human_design_review_approved")
        _require_bool(self.human_adapter_code_approved, "human_adapter_code_approved")
        _require_bool(self.human_static_audit_passed, "human_static_audit_passed")
        _require_bool(self.human_live_run_approved, "human_live_run_approved")
        _require_str_tuple(self.human_approval_references, "human_approval_references")
        _require_non_empty_str(self.claimed_runtime_resolution, "claimed_runtime_resolution")

    def evaluate_contract(self) -> AdapterPreflightEvaluation:
        """Evaluate all contract invariants purely in memory (fail-closed, NO_LIVE_GO)."""
        gates: list[str] = list(self.isolation_profile.blocking_gates())
        violations: list[str] = []

        if (
            self.stage1a_reused
            or self.isolation_profile.stage1a_reused
            or self.isolation_profile.stage1a_references
            or has_forbidden_stage1a_reference(self.isolation_profile.tier)
            or any(
                has_forbidden_stage1a_reference(ref)
                for ref in self.isolation_profile.evidence_references
            )
            or any(
                has_forbidden_stage1a_reference(ref)
                for ref in self.human_approval_references
            )
            or STAGE1A_REUSE_FORBIDDEN in gates
        ):
            violations.append(STAGE1A_REUSE_FORBIDDEN)
            gates.extend((STAGE1A_REUSE_FORBIDDEN, DESIGN_NOT_READY, NO_LIVE_GO))

        if self.execution_mode != DEFAULT_EXECUTION_MODE:
            violations.append(REAL_EXECUTION_MODE_NOT_AUTHORIZED)
            gates.extend((ADAPTER_CODING_NOT_AUTHORIZED, LIVE_RUN_NOT_AUTHORIZED, DESIGN_NOT_READY, NO_LIVE_GO))

        if self.claimed_runtime_resolution != OPENBLAS_RUNTIME_RESOLUTION_DEFAULT:
            violations.append(MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED)
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.protocol_doc != mv.PROTOCOL_DOC_PATH:
            violations.append("PROTOCOL_DOC_PATH_MISMATCH")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.design_doc != ADAPTER_DESIGN_DOC_PATH:
            violations.append("ADAPTER_DESIGN_DOC_PATH_MISMATCH")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if (
            len(self.rlimit_as_bytes_allowed) != len(set(self.rlimit_as_bytes_allowed))
            or frozenset(self.rlimit_as_bytes_allowed) != mv.ALLOWED_RLIMIT_AS_BYTES
        ):
            violations.append("INVALID_RLIMIT_AS_ALLOWED_SET")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if (
            len(self.parent_openblas_threads_allowed)
            != len(set(self.parent_openblas_threads_allowed))
            or frozenset(self.parent_openblas_threads_allowed)
            != mv.ALLOWED_PARENT_OPENBLAS_THREADS
        ):
            violations.append("INVALID_PARENT_OPENBLAS_THREADS_SET")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.malloc_arena_max != mv.MALLOC_ARENA_MAX_REQUIRED:
            violations.append("INVALID_MALLOC_ARENA_MAX")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if (
            self.ld_debug_max_trace_bytes <= 0
            or self.ld_debug_max_trace_bytes > mv.LD_DEBUG_MAX_TRACE_BYTES
        ):
            violations.append("INVALID_LD_DEBUG_MAX_TRACE_BYTES")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.session_max_wall_seconds > mv.SESSION_MAX_WALL_SECONDS:
            violations.append("SESSION_MAX_WALL_SECONDS_EXCEEDS_120S")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.p1_watchdog_timeout_seconds > P1_WATCHDOG_TIMEOUT_SECONDS_MAX:
            violations.append("P1_WATCHDOG_TIMEOUT_EXCEEDS_10S")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.p2_watchdog_timeout_seconds > P2_WATCHDOG_TIMEOUT_SECONDS_MAX:
            violations.append("P2_WATCHDOG_TIMEOUT_EXCEEDS_15S")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.matrix_cell_count != MATRIX_CELL_COUNT_REQUIRED:
            violations.append("INVALID_MATRIX_CELL_COUNT_MUST_BE_8")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.repeats_per_cell != REPEATS_PER_CELL_REQUIRED:
            violations.append("INVALID_REPEATS_PER_CELL_MUST_BE_1")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if (
            self.stdout_stderr_max_bytes <= 0
            or self.stdout_stderr_max_bytes > STREAM_CAPTURE_MAX_BYTES
        ):
            violations.append("INVALID_STDOUT_STDERR_MAX_BYTES")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if self.retry_policy != mv.RETRY_POLICY_NO_RETRY:
            violations.append("INVALID_RETRY_POLICY_MUST_BE_NO_RETRY")
            gates.extend((DESIGN_NOT_READY, NO_LIVE_GO))

        if not (
            self.human_design_review_approved
            and self.human_adapter_code_approved
            and self.human_static_audit_passed
            and self.human_live_run_approved
        ):
            gates.extend((HUMAN_APPROVAL_MISSING, DESIGN_NOT_READY, LIVE_RUN_NOT_AUTHORIZED, NO_LIVE_GO))
        elif not self.human_approval_references:
            gates.extend((
                HUMAN_APPROVAL_REFERENCE_MISSING,
                DESIGN_NOT_READY,
                LIVE_RUN_NOT_AUTHORIZED,
                NO_LIVE_GO,
            ))

        # Package A is strictly MOCK_ONLY / NO_REAL_BACKEND: live go is unconditionally blocked.
        gates.extend((LIVE_RUN_NOT_AUTHORIZED, NO_LIVE_GO))

        deduped_gates = _dedupe_preserve_order(gates)
        deduped_violations = _dedupe_preserve_order(violations)
        contract_valid = (
            len(deduped_violations) == 0 and DESIGN_NOT_READY not in deduped_gates
        )
        gate_status = (
            PREFLIGHT_STATUS_CONTRACT_SATISFIED_MOCK_ONLY
            if contract_valid
            else PREFLIGHT_STATUS_DESIGN_NOT_READY
        )

        return AdapterPreflightEvaluation(
            schema_version=ADAPTER_CONTRACTS_SCHEMA_VERSION,
            package_scope=PACKAGE_A_SCOPE_LOCK,
            contract_valid=contract_valid,
            gate_status=gate_status,
            live_go_allowed=False,
            openblas_runtime_resolution=OPENBLAS_RUNTIME_RESOLUTION_DEFAULT,
            openblas_runtime_resolution_detail=OPENBLAS_RUNTIME_RESOLUTION_DETAIL,
            real_runtime_resolved=False,
            blocking_gates=deduped_gates,
            violations=deduped_violations,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": ADAPTER_CONTRACTS_SCHEMA_VERSION,
            "isolation_profile": self.isolation_profile.to_dict(),
            "execution_mode": self.execution_mode,
            "protocol_doc": self.protocol_doc,
            "design_doc": self.design_doc,
            "rlimit_as_bytes_allowed": list(self.rlimit_as_bytes_allowed),
            "parent_openblas_threads_allowed": list(self.parent_openblas_threads_allowed),
            "malloc_arena_max": self.malloc_arena_max,
            "ld_debug_max_trace_bytes": self.ld_debug_max_trace_bytes,
            "session_max_wall_seconds": self.session_max_wall_seconds,
            "p1_watchdog_timeout_seconds": self.p1_watchdog_timeout_seconds,
            "p2_watchdog_timeout_seconds": self.p2_watchdog_timeout_seconds,
            "matrix_cell_count": self.matrix_cell_count,
            "repeats_per_cell": self.repeats_per_cell,
            "stdout_stderr_max_bytes": self.stdout_stderr_max_bytes,
            "retry_policy": self.retry_policy,
            "stage1a_reused": self.stage1a_reused,
            "human_design_review_approved": self.human_design_review_approved,
            "human_adapter_code_approved": self.human_adapter_code_approved,
            "human_static_audit_passed": self.human_static_audit_passed,
            "human_live_run_approved": self.human_live_run_approved,
            "human_approval_references": list(self.human_approval_references),
            "claimed_runtime_resolution": self.claimed_runtime_resolution,
        }


def _validate_fake_run_telemetry(telemetry: mv.FakeRunTelemetry) -> None:
    """Pure in-memory fail-closed schema checks for `FakeRunTelemetry` (A1-8)."""
    if not isinstance(telemetry.spawn_stat, mv.FakeProcStatSample):
        raise ContractValidationError("INVALID_TELEMETRY:spawn_stat:expected_FakeProcStatSample")
    if telemetry.pre_signal_stat is not None and not isinstance(
        telemetry.pre_signal_stat, mv.FakeProcStatSample
    ):
        raise ContractValidationError(
            "INVALID_TELEMETRY:pre_signal_stat:expected_FakeProcStatSample_or_none"
        )
    if isinstance(telemetry.wall_seconds, bool) or not isinstance(
        telemetry.wall_seconds, (int, float)
    ):
        raise ContractValidationError("INVALID_TELEMETRY:wall_seconds:expected_number")
    wall = float(telemetry.wall_seconds)
    if not math.isfinite(wall) or wall < 0.0:
        raise ContractValidationError("INVALID_TELEMETRY:wall_seconds:must_be_finite_non_negative")

    _require_bool(telemetry.timed_out, "telemetry.timed_out")
    _require_non_empty_str(telemetry.watchdog_status, "telemetry.watchdog_status")
    if telemetry.watchdog_status not in mv.ALLOWED_WATCHDOG_STATUSES:
        raise ContractValidationError("INVALID_TELEMETRY:watchdog_status")

    if telemetry.exit_code is not None:
        _require_real_int(telemetry.exit_code, "telemetry.exit_code")
    if telemetry.termination_signal is not None:
        _require_non_empty_str(telemetry.termination_signal, "telemetry.termination_signal")
    if not isinstance(telemetry.stdout_text, str):
        raise ContractValidationError("INVALID_TELEMETRY:stdout_text:expected_str")
    if not isinstance(telemetry.stderr_text, str):
        raise ContractValidationError("INVALID_TELEMETRY:stderr_text:expected_str")

    for vm_field_name in ("vm_peak_kb", "vm_size_kb", "vm_rss_kb"):
        vm_value = getattr(telemetry, vm_field_name)
        if vm_value is not None:
            vm_int = _require_real_int(vm_value, f"telemetry.{vm_field_name}")
            if vm_int < 0:
                raise ContractValidationError(
                    f"INVALID_TELEMETRY:{vm_field_name}:must_be_non_negative"
                )

    _require_non_empty_str(telemetry.openblas_trace_source, "telemetry.openblas_trace_source")
    if telemetry.openblas_trace_source not in mv.ALLOWED_TRACE_SOURCES:
        raise ContractValidationError("INVALID_TELEMETRY:openblas_trace_source")
    _require_bool(telemetry.openblas_trace_complete, "telemetry.openblas_trace_complete")
    if telemetry.observed_matched_libraries is not None:
        _require_str_tuple(
            telemetry.observed_matched_libraries,
            "telemetry.observed_matched_libraries",
        )
    if telemetry.residual_children_count is not None:
        residual = _require_real_int(
            telemetry.residual_children_count,
            "telemetry.residual_children_count",
        )
        if residual < 0:
            raise ContractValidationError(
                "INVALID_TELEMETRY:residual_children_count:must_be_non_negative"
            )

    _require_bool(telemetry.sigterm_permission_denied, "telemetry.sigterm_permission_denied")
    _require_bool(telemetry.sigkill_permission_denied, "telemetry.sigkill_permission_denied")
    _require_bool(telemetry.exited_after_sigterm, "telemetry.exited_after_sigterm")
    _require_bool(telemetry.pdeathsig_configured, "telemetry.pdeathsig_configured")
    _require_bool(telemetry.proc_stat_read_before_reap, "telemetry.proc_stat_read_before_reap")

    if (
        isinstance(telemetry.malloc_arena_max, bool)
        or not isinstance(telemetry.malloc_arena_max, int)
        or telemetry.malloc_arena_max != mv.MALLOC_ARENA_MAX_REQUIRED
    ):
        raise ContractValidationError("INVALID_TELEMETRY:malloc_arena_max_must_be_2")


def _validate_trace_diagnostic_consistency(
    telemetry: mv.FakeRunTelemetry,
    trace_diagnostic: PartialTraceDiagnosticNote,
) -> None:
    """Verify pure-data consistency between `telemetry` and `trace_diagnostic` (A1-8)."""
    expected = mv.classify_openblas_trace(
        telemetry.openblas_trace_source,
        telemetry.openblas_trace_complete,
        telemetry.observed_matched_libraries,
    )
    if trace_diagnostic.openblas_trace_source != expected["openblas_trace_source"]:
        raise ContractValidationError("TRACE_DIAGNOSTIC_MISMATCH:openblas_trace_source")
    if trace_diagnostic.openblas_trace_complete != expected["openblas_trace_complete"]:
        raise ContractValidationError("TRACE_DIAGNOSTIC_MISMATCH:openblas_trace_complete")
    if trace_diagnostic.openblas_maps_status != expected["openblas_maps_status"]:
        raise ContractValidationError("TRACE_DIAGNOSTIC_MISMATCH:openblas_maps_status")
    if trace_diagnostic.openblas_maps_match_count != expected["openblas_maps_match_count"]:
        raise ContractValidationError("TRACE_DIAGNOSTIC_MISMATCH:openblas_maps_match_count")
    expected_libs = (
        tuple(expected["matched_libraries"])
        if expected["matched_libraries"] is not None
        else None
    )
    if trace_diagnostic.matched_libraries != expected_libs:
        raise ContractValidationError("TRACE_DIAGNOSTIC_MISMATCH:matched_libraries")


@dataclass(frozen=True)
class AdapterCellExecutionResult:
    """Pure-data cell result contract for `ExecutionBackend` (anti-elevation enforced)."""

    run_id: str
    telemetry: mv.FakeRunTelemetry
    execution_mode: str = DEFAULT_EXECUTION_MODE
    trace_diagnostic: PartialTraceDiagnosticNote | None = None
    claimed_runtime_resolution: str = OPENBLAS_RUNTIME_RESOLUTION_DEFAULT

    def __post_init__(self) -> None:
        _require_non_empty_str(self.run_id, "run_id")
        if self.run_id not in mv.CANONICAL_CELLS_BY_ID:
            raise ContractValidationError(f"UNKNOWN_RUN_ID:{self.run_id}")
        if not isinstance(self.telemetry, mv.FakeRunTelemetry):
            raise ContractValidationError("INVALID_TYPE:telemetry:expected_FakeRunTelemetry")
        _validate_fake_run_telemetry(self.telemetry)
        if self.trace_diagnostic is not None:
            if not isinstance(self.trace_diagnostic, PartialTraceDiagnosticNote):
                raise ContractValidationError(
                    "INVALID_TYPE:trace_diagnostic:expected_PartialTraceDiagnosticNote_or_none"
                )
            _validate_trace_diagnostic_consistency(self.telemetry, self.trace_diagnostic)
        assert_mock_cannot_resolve_runtime(
            self.claimed_runtime_resolution,
            execution_mode=self.execution_mode,
        )


# ---------------------------------------------------------------------------
# Pure Structural Protocol & Completely Inert Default Mock Backend
# ---------------------------------------------------------------------------

@runtime_checkable
class ExecutionBackend(Protocol):
    """Pure structural protocol for an OpenBLAS validation execution backend.

    Package A defines ONLY this Protocol and an inert mock default; NO real OS,
    subprocess, pidfd, signal, container, VM, or Stage 1A backend is implemented.

    Security boundary note (A1-5):
    - `@runtime_checkable` / `isinstance(obj, ExecutionBackend)` checks ONLY attribute
      and method names structurally in Python. It does NOT verify signatures, return types,
      `execution_mode == "MOCK_ONLY"`, or safety invariants, and MUST NEVER be treated as
      a security authorization or backend attestation boundary.
    - Use `validate_package_a_backend_boundary()` to enforce the inert Package A default
      and reject injected or spoofed non-inert backends fail-closed.
    """

    @property
    def backend_id(self) -> str:
        ...

    @property
    def execution_mode(self) -> str:
        ...

    def preflight(self, contract: AdapterPreflightContract) -> AdapterPreflightEvaluation:
        ...

    def execute_cell(
        self,
        cell: mv.ProtocolCell,
        contract: AdapterPreflightContract,
    ) -> AdapterCellExecutionResult:
        ...

    def send_signal(
        self,
        pgid: int,
        signal_name: str,
        telemetry: mv.FakeRunTelemetry,
    ) -> mv.FakeSignalOutcome:
        ...


class InertExecutionBackend:
    """Completely inert default `ExecutionBackend` implementation (NO_OS_CALL / MOCK_ONLY).

    - `preflight()` evaluates the contract purely in memory and ALWAYS returns `NO_LIVE_GO`.
    - `execute_cell()` and `send_signal()` unconditionally raise `InertExecutionError`.
    """

    @property
    def backend_id(self) -> str:
        return "inert_mock_only_default"

    @property
    def execution_mode(self) -> str:
        return DEFAULT_EXECUTION_MODE

    def preflight(self, contract: AdapterPreflightContract) -> AdapterPreflightEvaluation:
        if not isinstance(contract, AdapterPreflightContract):
            raise ContractValidationError("INVALID_TYPE:contract:expected_AdapterPreflightContract")
        return contract.evaluate_contract()

    def execute_cell(
        self,
        cell: mv.ProtocolCell,
        contract: AdapterPreflightContract,
    ) -> AdapterCellExecutionResult:
        if not isinstance(cell, mv.ProtocolCell):
            raise ContractValidationError("INVALID_TYPE:cell:expected_ProtocolCell")
        if not isinstance(contract, AdapterPreflightContract):
            raise ContractValidationError("INVALID_TYPE:contract:expected_AdapterPreflightContract")
        raise mv.InertExecutionError(
            f"INERT_ADAPTER_BACKEND_NO_EXECUTION: cannot execute cell {cell.run_id}; "
            "Package A is MOCK_ONLY / NO_REAL_BACKEND and live execution is not authorized."
        )

    def send_signal(
        self,
        pgid: int,
        signal_name: str,
        telemetry: mv.FakeRunTelemetry,
    ) -> mv.FakeSignalOutcome:
        raise mv.InertExecutionError(
            f"INERT_ADAPTER_BACKEND_NO_SIGNAL: cannot signal pgid={pgid} ({signal_name}); "
            "real OS signaling is forbidden in Package A."
        )


def validate_package_a_backend_boundary(
    backend: Any,
    *,
    allow_non_inert_mock: bool = False,
) -> None:
    """Fail-closed Package A backend boundary check (never trusts `isinstance(..., ExecutionBackend)`).

    By default (`allow_non_inert_mock=False`), ONLY an exact `InertExecutionBackend` instance
    (`type(backend) is InertExecutionBackend` with no instance-level attribute overrides) is
    accepted so that structurally spoofed backends, `InertExecutionBackend` subclasses overriding
    `execute_cell()`/`send_signal()`, or real-backend injections are rejected fail-closed.

    `allow_non_inert_mock=True` is strictly an explicit pure in-memory test-injection escape hatch
    for synthetic unit tests; it provides NO security, isolation, or live-execution authorization
    guarantee.
    """
    _require_bool(allow_non_inert_mock, "allow_non_inert_mock")
    if backend is None:
        raise ContractValidationError("INVALID_BACKEND:expected_ExecutionBackend")
    for method_name in ("preflight", "execute_cell", "send_signal"):
        if not callable(getattr(backend, method_name, None)):
            raise ContractValidationError(f"INVALID_BACKEND:missing_callable:{method_name}")
    backend_id = getattr(backend, "backend_id", None)
    _require_non_empty_str(backend_id, "backend.backend_id")
    if has_forbidden_stage1a_reference(backend_id):
        raise ContractValidationError(STAGE1A_REUSE_FORBIDDEN)
    execution_mode = getattr(backend, "execution_mode", None)
    _require_non_empty_str(execution_mode, "backend.execution_mode")
    if execution_mode != DEFAULT_EXECUTION_MODE:
        raise ContractValidationError(REAL_EXECUTION_MODE_NOT_AUTHORIZED)
    if not allow_non_inert_mock and (
        type(backend) is not InertExecutionBackend
        or bool(getattr(backend, "__dict__", None))
    ):
        raise ContractValidationError(REAL_BACKEND_INJECTION_FORBIDDEN)


def get_default_execution_backend() -> ExecutionBackend:
    """Return the completely inert default `ExecutionBackend` (never executes OS actions)."""
    return InertExecutionBackend()
