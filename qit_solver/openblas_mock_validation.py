"""Pure data plan, fake-telemetry state machine, and fail-closed evidence validator for Issue #155.

MOCK_ONLY / INERT BY DEFAULT:
- Defines the 8-cell dynamic validation matrix from
  `docs/openblas_dynamic_validation_protocol_NO_RUN.md` as pure data.
- Contains NO real subprocess launcher, NO OS signaling, NO `/proc` host scan,
  NO HTTP/worker/solver execution, and NO Stage 1A systemd/cgroup/claim/ledger reuse.
- `MOCK_ONLY` evidence can at best achieve `SIMULATED_ACCEPTANCE_LOGIC_PASS` and
  NEVER grants real runtime `OPENBLAS_RUNTIME_RESOLUTION = RESOLVED`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import re
from typing import Any, Mapping, Protocol, Sequence

# ---------------------------------------------------------------------------
# Canonical Protocol & Status Constants
# ---------------------------------------------------------------------------

PROTOCOL_DOC_PATH = "docs/openblas_dynamic_validation_protocol_NO_RUN.md"
PROTOCOL_STATUS = "NO_RUN / PREPARED_NOT_EXECUTED / AWAITING_EXPLICIT_HUMAN_APPROVAL"
EXECUTION_MODE_MOCK_ONLY = "MOCK_ONLY"
EVIDENCE_SCHEMA_VERSION = "openblas_dynamic_validation_evidence/v1"

OPENBLAS_RUNTIME_RESOLUTION_DEFAULT = "NOT_RESOLVED"
OPENBLAS_RUNTIME_RESOLUTION_DETAIL = "NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED"

VERDICT_SIMULATED_ACCEPTANCE_PASS = "SIMULATED_ACCEPTANCE_LOGIC_PASS"
VERDICT_NOT_RESOLVED_FAIL_CLOSED = "NOT_RESOLVED_FAIL_CLOSED"
VERDICT_REJECTED_FAIL_CLOSED = "REJECTED_FAIL_CLOSED"

RETRY_POLICY_NO_RETRY = "NO_RETRY"
SESSION_MAX_WALL_SECONDS = 120.0
STDERR_TAIL_MAX_BYTES = 1024

RLIMIT_128_MIB_BYTES = 128 * 1024 * 1024  # 134217728
RLIMIT_512_MIB_BYTES = 512 * 1024 * 1024  # 536870912
ALLOWED_RLIMIT_AS_BYTES = frozenset({RLIMIT_128_MIB_BYTES, RLIMIT_512_MIB_BYTES})
ALLOWED_PARENT_OPENBLAS_THREADS = frozenset({1, 4})

TARGET_P1 = "P1_WORKER_STARTUP_AND_FAILCLOSED_EXIT"
TARGET_P2 = "P2_CPSAT_MINIMAL"
ALLOWED_TARGETS = frozenset({TARGET_P1, TARGET_P2})
TARGET_WATCHDOG_TIMEOUTS: Mapping[str, float] = {
    TARGET_P1: 10.0,
    TARGET_P2: 15.0,
}

CLASSIFICATION_OK = "OK"
CLASSIFICATION_RESOURCE_LIMIT = "RESOURCE_LIMIT"
CLASSIFICATION_HUNG_KILLED = "HUNG_KILLED"
CLASSIFICATION_UNKNOWN = "UNKNOWN"
ALLOWED_CLASSIFICATIONS = frozenset({
    CLASSIFICATION_OK,
    CLASSIFICATION_RESOURCE_LIMIT,
    CLASSIFICATION_HUNG_KILLED,
    CLASSIFICATION_UNKNOWN,
})

DISPOSITION_OK = "OK"
DISPOSITION_RESOURCE_LIMIT = "RESOURCE_LIMIT"
DISPOSITION_HUNG_KILLED_NO_RETRY = "HUNG_KILLED / NO_NEXT_RUN"
DISPOSITION_UNKNOWN_ALERT = "UNKNOWN / OPERATOR_ALERT / NO_NEXT_RUN"

MAPS_OBSERVED_ZERO = "OBSERVED_ZERO"
MAPS_OBSERVED_MATCH = "OBSERVED_MATCH"
MAPS_NOT_OBSERVED = "NOT_OBSERVED"
ALLOWED_MAPS_STATUSES = frozenset({
    MAPS_OBSERVED_ZERO,
    MAPS_OBSERVED_MATCH,
    MAPS_NOT_OBSERVED,
})

TRACE_SOURCE_LD_DEBUG = "ld_debug_libs_verified"
TRACE_SOURCE_PROC_MAPS = "proc_maps_verified"
TRACE_SOURCE_NONE = "none"
ALLOWED_TRACE_SOURCES = frozenset({
    TRACE_SOURCE_LD_DEBUG,
    TRACE_SOURCE_PROC_MAPS,
    TRACE_SOURCE_NONE,
})
VERIFIED_TRACE_SOURCES = frozenset({
    TRACE_SOURCE_LD_DEBUG,
    TRACE_SOURCE_PROC_MAPS,
})

WATCHDOG_ACTIVE = "ACTIVE_UNTIL_COMPLETION"
WATCHDOG_DIED_EARLY = "DIED_EARLY"
WATCHDOG_STOPPED_EARLY = "STOPPED_EARLY"
WATCHDOG_NOT_STARTED = "NOT_STARTED"
ALLOWED_WATCHDOG_STATUSES = frozenset({
    WATCHDOG_ACTIVE,
    WATCHDOG_DIED_EARLY,
    WATCHDOG_STOPPED_EARLY,
    WATCHDOG_NOT_STARTED,
})

VM_METRICS_OBSERVED = "OBSERVED"
VM_METRICS_NOT_OBSERVED = "NOT_OBSERVED"
ALLOWED_VM_METRICS_STATUSES = frozenset({
    VM_METRICS_OBSERVED,
    VM_METRICS_NOT_OBSERVED,
})

RESOURCE_LIMIT_MARKERS = (
    "memoryerror",
    "enomem",
    "failed to map segment",
    "cannot allocate memory",
    "out of memory",
    "std::bad_alloc",
)

# Canonical B2 / B3 protocol invariants (pure constants; never execute OS calls)
LD_DEBUG_OUTPUT_PREFIX_TEMPLATE = "<run_dir>/ld_debug.log"
LD_DEBUG_OUTPUT_FILE_PATTERN = "<run_dir>/ld_debug.log.<pid>"
LD_DEBUG_MAX_TRACE_BYTES = 16 * 1024 * 1024  # 16 MiB per-run trace ceiling
LD_DEBUG_COMPLETENESS_EVENT_NORMAL = "calling fini:"
LD_DEBUG_COMPLETENESS_EVENT_EARLY_ENOMEM = "ENOMEM_WITH_BINDER_INIT_AND_NO_TRUNCATION"
MALLOC_ARENA_MAX_REQUIRED = 2

FORBIDDEN_LIBRARY_PATTERNS = (
    "libscipy_openblas",
    "libopenblas",
    "libblas",
    "numpy",
    "scipy",
    "pandas",
)

_BENIGN_LOG_LINE_RE = re.compile(
    r"^\s*(?:userwarning|deprecationwarning|runtimewarning|futurewarning|warning|info|debug|note)\s*:",
    re.IGNORECASE,
)
_FATAL_ALLOC_OVERRIDE_RE = re.compile(
    r"(?:fatal python error|terminate called|abort\b|segmentation fault)",
    re.IGNORECASE,
)
_RESOURCE_LIMIT_LINE_PATTERNS = (
    re.compile(r"\bmemoryerror\b", re.IGNORECASE),
    re.compile(r"\benomem\b", re.IGNORECASE),
    re.compile(r"\[errno\s+12\]", re.IGNORECASE),
    re.compile(r"failed to map segment", re.IGNORECASE),
    re.compile(r"cannot allocate memory", re.IGNORECASE),
    re.compile(r"out of memory", re.IGNORECASE),
    re.compile(r"std::bad_alloc", re.IGNORECASE),
)

# Pure redaction rules for stderr_tail_redacted (B3)
_REDACTION_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(/home/)[^/\s:'\";,)\]]+"), r"\1<REDACTED_USER>"),
    (re.compile(r"(/Users/)[^/\s:'\";,)\]]+"), r"\1<REDACTED_USER>"),
    (re.compile(r"([A-Za-z]:\\Users\\)[^\\\s:'\";,)\]]+"), r"\1<REDACTED_USER>"),
    (re.compile(r"(/root/)[^\s:'\";,)\]]+"), r"\1<REDACTED_PATH>"),
    (re.compile(r"\b(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE), r"\1<REDACTED_TOKEN>"),
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,}|gho_[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{16})\b"), "<REDACTED_SECRET>"),
    (
        re.compile(
            r"\b((?:api[_-]?key|access[_-]?token|auth[_-]?token|token|secret|password|passwd|authorization|user(?:name)?)\s*[:=]\s*['\"]?)([^\s'\",;}{]+)",
            re.IGNORECASE,
        ),
        r"\1<REDACTED>",
    ),
)

_UNREDACTED_SENSITIVE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"/home/(?!<REDACTED_USER>)[^/\s:'\";,)\]]+"),
    re.compile(r"/Users/(?!<REDACTED_USER>)[^/\s:'\";,)\]]+"),
    re.compile(r"[A-Za-z]:\\Users\\(?!<REDACTED_USER>)[^\\\s:'\";,)\]]+"),
    re.compile(r"/root/(?!<REDACTED_PATH>(?:[\s:'\";,)\]]|$))[^\s:'\";,)\]]+"),
    re.compile(r"\bBearer\s+(?!<REDACTED_TOKEN>)[A-Za-z0-9._~+/=-]{8,}", re.IGNORECASE),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,}|gho_[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{16})\b"),
    re.compile(
        r"\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|token|secret|password|passwd|authorization|user(?:name)?)\s*[:=]\s*['\"]?(?!<REDACTED>)[^\s'\",;}{]+",
        re.IGNORECASE,
    ),
)

UNTRACEABLE_LIBRARY_PLACEHOLDERS = frozenset({
    "",
    "unknown",
    "untraceable",
    "none",
    "null",
    "n/a",
    "?",
})

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


class InertExecutionError(RuntimeError):
    """Raised when the default inert backend is invoked without a fake test backend."""


# ---------------------------------------------------------------------------
# Pure Data Plan (8-Cell Matrix & Synthetic Problem Specification)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProtocolCell:
    """Single immutable cell in the 8-run Issue #155 dynamic validation matrix."""

    run_id: str
    target_path: str
    rlimit_as_mib: int
    rlimit_as_bytes: int
    parent_openblas_num_threads: int
    watchdog_timeout_seconds: float
    allowed_classifications: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "target_path": self.target_path,
            "rlimit_as_mib": self.rlimit_as_mib,
            "rlimit_as_bytes": self.rlimit_as_bytes,
            "parent_openblas_num_threads": self.parent_openblas_num_threads,
            "watchdog_timeout_seconds": self.watchdog_timeout_seconds,
            "allowed_classifications": list(self.allowed_classifications),
        }


CANONICAL_MATRIX: tuple[ProtocolCell, ...] = (
    ProtocolCell(
        run_id="DYN-01",
        target_path=TARGET_P1,
        rlimit_as_mib=512,
        rlimit_as_bytes=RLIMIT_512_MIB_BYTES,
        parent_openblas_num_threads=1,
        watchdog_timeout_seconds=10.0,
        allowed_classifications=(CLASSIFICATION_OK,),
    ),
    ProtocolCell(
        run_id="DYN-02",
        target_path=TARGET_P1,
        rlimit_as_mib=512,
        rlimit_as_bytes=RLIMIT_512_MIB_BYTES,
        parent_openblas_num_threads=4,
        watchdog_timeout_seconds=10.0,
        allowed_classifications=(CLASSIFICATION_OK,),
    ),
    ProtocolCell(
        run_id="DYN-03",
        target_path=TARGET_P1,
        rlimit_as_mib=128,
        rlimit_as_bytes=RLIMIT_128_MIB_BYTES,
        parent_openblas_num_threads=1,
        watchdog_timeout_seconds=10.0,
        allowed_classifications=(CLASSIFICATION_OK, CLASSIFICATION_RESOURCE_LIMIT),
    ),
    ProtocolCell(
        run_id="DYN-04",
        target_path=TARGET_P1,
        rlimit_as_mib=128,
        rlimit_as_bytes=RLIMIT_128_MIB_BYTES,
        parent_openblas_num_threads=4,
        watchdog_timeout_seconds=10.0,
        allowed_classifications=(CLASSIFICATION_OK, CLASSIFICATION_RESOURCE_LIMIT),
    ),
    ProtocolCell(
        run_id="DYN-05",
        target_path=TARGET_P2,
        rlimit_as_mib=512,
        rlimit_as_bytes=RLIMIT_512_MIB_BYTES,
        parent_openblas_num_threads=1,
        watchdog_timeout_seconds=15.0,
        allowed_classifications=(CLASSIFICATION_OK,),
    ),
    ProtocolCell(
        run_id="DYN-06",
        target_path=TARGET_P2,
        rlimit_as_mib=512,
        rlimit_as_bytes=RLIMIT_512_MIB_BYTES,
        parent_openblas_num_threads=4,
        watchdog_timeout_seconds=15.0,
        allowed_classifications=(CLASSIFICATION_OK,),
    ),
    ProtocolCell(
        run_id="DYN-07",
        target_path=TARGET_P2,
        rlimit_as_mib=128,
        rlimit_as_bytes=RLIMIT_128_MIB_BYTES,
        parent_openblas_num_threads=1,
        watchdog_timeout_seconds=15.0,
        allowed_classifications=(CLASSIFICATION_OK, CLASSIFICATION_RESOURCE_LIMIT),
    ),
    ProtocolCell(
        run_id="DYN-08",
        target_path=TARGET_P2,
        rlimit_as_mib=128,
        rlimit_as_bytes=RLIMIT_128_MIB_BYTES,
        parent_openblas_num_threads=4,
        watchdog_timeout_seconds=15.0,
        allowed_classifications=(CLASSIFICATION_OK, CLASSIFICATION_RESOURCE_LIMIT),
    ),
)

CANONICAL_CELLS_BY_ID: Mapping[str, ProtocolCell] = {
    cell.run_id: cell for cell in CANONICAL_MATRIX
}


def get_p2_cpsat_minimal_problem_spec() -> dict[str, Any]:
    """Return a fresh copy of the deterministic 2-task / 2-resource synthetic P2 worker request envelope.

    Aligned as pure data with `qit_solver.http_worker.run(request)` and
    `qit_solver.model.parse_problem_dict(request["problem"])`.
    """
    return {
        "kind": "solve",
        "solver": "cp_sat",
        "problem": {
            "problem_id": "SYNTHETIC_ANONYMIZED_P2_MINIMAL",
            "problem_type": "constrained_resource_allocation",
            "tasks": ["T1", "T2"],
            "resources": ["R1", "R2"],
            "capacities": {"R1": 1, "R2": 1},
            "cost_matrix": {
                "T1": {"R1": 1.0, "R2": 5.0},
                "T2": {"R1": 4.0, "R2": 2.0},
            },
            "drop_enabled": False,
            "metadata": {
                "synthetic_tag": "SYNTHETIC_ANONYMIZED_P2_MINIMAL",
            },
        },
        "cp_sat": {
            "time_limit": 2.0,
        },
    }


def validate_p2_request_envelope(spec: Any) -> tuple[bool, str]:
    """Validate that a P2 request spec matches `http_worker.run()` canonical schema (pure data)."""
    if not isinstance(spec, dict):
        return False, "P2_SPEC_NOT_DICT"
    if spec.get("kind") != "solve":
        return False, "P2_SPEC_INVALID_KIND"
    if spec.get("solver") != "cp_sat":
        return False, "P2_SPEC_INVALID_SOLVER"
    problem = spec.get("problem")
    if not isinstance(problem, dict):
        return False, "P2_SPEC_MISSING_PROBLEM"
    if problem.get("problem_type") != "constrained_resource_allocation":
        return False, "P2_SPEC_INVALID_PROBLEM_TYPE"
    if problem.get("drop_enabled") is not False:
        return False, "P2_SPEC_DROP_MUST_BE_FALSE"
    tasks = problem.get("tasks")
    resources = problem.get("resources")
    capacities = problem.get("capacities")
    cost_matrix = problem.get("cost_matrix")
    if not (isinstance(tasks, list) and len(tasks) == 2 and all(isinstance(t, str) and t for t in tasks)):
        return False, "P2_SPEC_INVALID_TASKS"
    if not (isinstance(resources, list) and len(resources) == 2 and all(isinstance(r, str) and r for r in resources)):
        return False, "P2_SPEC_INVALID_RESOURCES"
    if not isinstance(capacities, dict) or set(capacities.keys()) != set(resources):
        return False, "P2_SPEC_INVALID_CAPACITIES"
    if not all(_is_real_int(v) and v >= 1 for v in capacities.values()):
        return False, "P2_SPEC_INVALID_CAPACITY_VALUES"
    if not isinstance(cost_matrix, dict) or set(cost_matrix.keys()) != set(tasks):
        return False, "P2_SPEC_INVALID_COST_MATRIX"
    for task in tasks:
        row = cost_matrix.get(task)
        if not isinstance(row, dict) or set(row.keys()) != set(resources):
            return False, "P2_SPEC_INVALID_COST_ROW"
        if not all(_is_finite_non_negative_number(v) for v in row.values()):
            return False, "P2_SPEC_INVALID_COST_VALUE"
    cp_sat = spec.get("cp_sat")
    if not isinstance(cp_sat, dict) or not _is_finite_non_negative_number(cp_sat.get("time_limit")) or float(cp_sat["time_limit"]) <= 0:
        return False, "P2_SPEC_INVALID_CPSAT_CONFIG"
    return True, "P2_REQUEST_ENVELOPE_OK"


def build_inert_protocol_plan() -> dict[str, Any]:
    """Return the pure-data, completely inert 8-cell dynamic validation plan."""
    return {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "protocol_doc": PROTOCOL_DOC_PATH,
        "protocol_status": PROTOCOL_STATUS,
        "execution_mode": EXECUTION_MODE_MOCK_ONLY,
        "live_execution_enabled": False,
        "stage1a_reused": False,
        "retry_policy": RETRY_POLICY_NO_RETRY,
        "fail_fast": True,
        "repeats_per_cell": 1,
        "total_cells": len(CANONICAL_MATRIX),
        "session_max_wall_seconds": SESSION_MAX_WALL_SECONDS,
        "allowed_rlimit_as_bytes": sorted(ALLOWED_RLIMIT_AS_BYTES),
        "allowed_parent_openblas_num_threads": sorted(ALLOWED_PARENT_OPENBLAS_THREADS),
        "allowed_targets": sorted(ALLOWED_TARGETS),
        "malloc_arena_max": MALLOC_ARENA_MAX_REQUIRED,
        "ld_debug_output_prefix_template": LD_DEBUG_OUTPUT_PREFIX_TEMPLATE,
        "ld_debug_output_file_pattern": LD_DEBUG_OUTPUT_FILE_PATTERN,
        "ld_debug_max_trace_bytes": LD_DEBUG_MAX_TRACE_BYTES,
        "pdeathsig_required": True,
        "reap_before_proc_stat_forbidden": True,
        "pgid_escape_boundary_documented": True,
        "openblas_runtime_resolution_default": OPENBLAS_RUNTIME_RESOLUTION_DEFAULT,
        "openblas_runtime_resolution_detail": OPENBLAS_RUNTIME_RESOLUTION_DETAIL,
        "p2_problem_spec": get_p2_cpsat_minimal_problem_spec(),
        "cells": [cell.to_dict() for cell in CANONICAL_MATRIX],
    }


# ---------------------------------------------------------------------------
# Pure Fake-Telemetry Types & Inert/Scripted Backends
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FakeProcStatSample:
    """Simulated `/proc/<pid>/stat` observation (pure data; never reads host `/proc`)."""

    pid: int
    pgid: int
    starttime_ticks: int
    read_ok: bool = True
    proc_race_gone: bool = False


@dataclass(frozen=True)
class FakeSignalOutcome:
    """Simulated signal delivery outcome (pure data; never sends OS signals)."""

    signal_name: str
    pgid: int
    delivered: bool
    permission_denied: bool = False
    error_code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal_name": self.signal_name,
            "pgid": self.pgid,
            "delivered": self.delivered,
            "permission_denied": self.permission_denied,
            "error_code": self.error_code,
        }


@dataclass(frozen=True)
class FakeRunTelemetry:
    """Pure scripted telemetry input for simulating a single protocol cell."""

    spawn_stat: FakeProcStatSample
    wall_seconds: float
    timed_out: bool = False
    watchdog_status: str = WATCHDOG_ACTIVE
    pre_signal_stat: FakeProcStatSample | None = None
    exit_code: int | None = 0
    termination_signal: str | None = None
    stdout_text: str = ""
    stderr_text: str = ""
    vm_peak_kb: int | None = 45000
    vm_size_kb: int | None = 45000
    vm_rss_kb: int | None = 18000
    openblas_trace_source: str = TRACE_SOURCE_LD_DEBUG
    openblas_trace_complete: bool = True
    observed_matched_libraries: tuple[str, ...] | None = ()
    residual_children_count: int | None = 0
    sigterm_permission_denied: bool = False
    sigkill_permission_denied: bool = False
    exited_after_sigterm: bool = False
    pdeathsig_configured: bool = True
    proc_stat_read_before_reap: bool = True
    malloc_arena_max: int | None = MALLOC_ARENA_MAX_REQUIRED


class MockTelemetryBackend(Protocol):
    """Pure fake-telemetry backend interface; live execution is intentionally absent."""

    def simulate_cell(self, cell: ProtocolCell) -> FakeRunTelemetry:
        ...

    def send_fake_signal(
        self,
        pgid: int,
        signal_name: str,
        telemetry: FakeRunTelemetry,
    ) -> FakeSignalOutcome:
        ...


class InertMockBackend:
    """Default completely inert backend: refuses any execution attempt."""

    def simulate_cell(self, cell: ProtocolCell) -> FakeRunTelemetry:
        raise InertExecutionError(
            f"INERT_DEFAULT_NO_EXECUTION: cannot execute cell {cell.run_id}; "
            "live execution is disabled and requires separate explicit human approval."
        )

    def send_fake_signal(
        self,
        pgid: int,
        signal_name: str,
        telemetry: FakeRunTelemetry,
    ) -> FakeSignalOutcome:
        raise InertExecutionError(
            f"INERT_DEFAULT_NO_SIGNAL: cannot signal pgid={pgid} ({signal_name}); "
            "real OS signaling is forbidden in MOCK_ONLY module."
        )


@dataclass
class ScriptedFakeBackend:
    """Deterministic in-memory fake backend for unit and state-machine testing."""

    telemetry_by_run_id: Mapping[str, FakeRunTelemetry]
    executed_run_ids: list[str] = field(default_factory=list)
    signal_calls: list[dict[str, Any]] = field(default_factory=list)

    def simulate_cell(self, cell: ProtocolCell) -> FakeRunTelemetry:
        if cell.run_id not in self.telemetry_by_run_id:
            raise KeyError(f"No scripted fake telemetry configured for {cell.run_id}")
        self.executed_run_ids.append(cell.run_id)
        return self.telemetry_by_run_id[cell.run_id]

    def send_fake_signal(
        self,
        pgid: int,
        signal_name: str,
        telemetry: FakeRunTelemetry,
    ) -> FakeSignalOutcome:
        if signal_name == "SIGTERM" and telemetry.sigterm_permission_denied:
            outcome = FakeSignalOutcome(
                signal_name=signal_name,
                pgid=pgid,
                delivered=False,
                permission_denied=True,
                error_code="EPERM",
            )
        elif signal_name == "SIGKILL" and telemetry.sigkill_permission_denied:
            outcome = FakeSignalOutcome(
                signal_name=signal_name,
                pgid=pgid,
                delivered=False,
                permission_denied=True,
                error_code="EPERM",
            )
        else:
            outcome = FakeSignalOutcome(
                signal_name=signal_name,
                pgid=pgid,
                delivered=True,
                permission_denied=False,
                error_code=None,
            )
        self.signal_calls.append(outcome.to_dict())
        return outcome


# ---------------------------------------------------------------------------
# Pure Helpers: Hashing, Redaction, Ownership, Trace & Output Classification
# ---------------------------------------------------------------------------

def _is_real_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_finite_non_negative_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value)) and float(value) >= 0.0


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def redact_sensitive_text(text: str) -> str:
    """Redact local home paths, usernames, bearer tokens, and secret key-value pairs (pure)."""
    redacted = text
    for pattern, replacement in _REDACTION_RULES:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def has_unredacted_sensitive_data(text: str) -> bool:
    """Return True if unredacted local home paths, tokens, or secrets remain in text."""
    return any(pattern.search(text) is not None for pattern in _UNREDACTED_SENSITIVE_PATTERNS)


def bounded_stderr_tail(stderr_text: str, max_bytes: int = STDERR_TAIL_MAX_BYTES) -> str:
    """Redact sensitive data first, then return at most the last `max_bytes` UTF-8 bytes."""
    redacted = redact_sensitive_text(stderr_text)
    raw = redacted.encode("utf-8")
    if len(raw) <= max_bytes:
        return redacted
    return raw[-max_bytes:].decode("utf-8", errors="ignore")


def parse_proc_stat_line(stat_line: str) -> FakeProcStatSample:
    """Safely parse a simulated `/proc/<pid>/stat` line using `rfind(')')` (pure; never reads host `/proc`)."""
    if not isinstance(stat_line, str) or not stat_line.strip():
        return FakeProcStatSample(pid=0, pgid=0, starttime_ticks=0, read_ok=False)
    open_idx = stat_line.find("(")
    close_idx = stat_line.rfind(")")
    if open_idx <= 0 or close_idx <= open_idx:
        return FakeProcStatSample(pid=0, pgid=0, starttime_ticks=0, read_ok=False)
    pid_str = stat_line[:open_idx].strip()
    rest = stat_line[close_idx + 1 :].split()
    # After `(comm)`, fields start at field 3 (`state`):
    # index 0 = field 3 (state), index 1 = field 4 (ppid), index 2 = field 5 (pgrp/pgid),
    # index 19 = field 22 (starttime).
    if len(rest) < 20:
        return FakeProcStatSample(pid=0, pgid=0, starttime_ticks=0, read_ok=False)
    try:
        pid = int(pid_str)
        pgid = int(rest[2])
        starttime_ticks = int(rest[19])
    except ValueError:
        return FakeProcStatSample(pid=0, pgid=0, starttime_ticks=0, read_ok=False)
    if pid <= 0 or pgid <= 0 or starttime_ticks <= 0:
        return FakeProcStatSample(pid=0, pgid=0, starttime_ticks=0, read_ok=False)
    return FakeProcStatSample(pid=pid, pgid=pgid, starttime_ticks=starttime_ticks, read_ok=True)


def _has_early_enomem_completeness(lower_content: str) -> bool:
    """Return True iff a single untruncated trace has binder activity and explicit ENOMEM."""
    has_binder_activity = (
        "calling init:" in lower_content
        or "find library=" in lower_content
        or "file=" in lower_content
    )
    has_binder_enomem = (
        "failed to map segment" in lower_content
        or "cannot allocate memory" in lower_content
        or "enomem" in lower_content
    )
    return has_binder_activity and has_binder_enomem


def evaluate_ld_debug_trace_bundle(
    worker_pid: int,
    trace_files_by_name: Mapping[str, str],
    *,
    prefix: str = "ld_debug.log",
    truncated: bool = False,
    max_bytes: int = LD_DEBUG_MAX_TRACE_BYTES,
    allow_early_enomem_completion: bool = False,
) -> dict[str, Any]:
    """Evaluate simulated `LD_DEBUG_OUTPUT=<prefix>.<pid>` files purely in memory (B2).

    Invariants:
    - Expects `<prefix>.<worker_pid>` plus inspects ALL `<prefix>.<pid>` files (including child PIDs)
      where `<pid>` is a canonical positive decimal PID.
    - Any unexpected `<prefix>*` filename (suffixless `<prefix>`, non-numeric suffix, zero/leading-zero
      PID, or extra suffix like `<prefix>.123.tmp`) ALWAYS fails closed to `NOT_OBSERVED`.
    - Truncated or oversized (cumulative total across all `.PID` files > `max_bytes`, default 16 MiB)
      traces ALWAYS fail closed to `NOT_OBSERVED`.
    - Normal runs require `calling fini:` in `<prefix>.<worker_pid>` AND every observed child trace.
    - Early 128 MiB RESOURCE_LIMIT runs require EVERY observed trace file (worker AND every child
      `<prefix>.<child_pid>`) to carry independent objective completeness evidence (`calling fini:`
      OR its own untruncated binder init/file + explicit ENOMEM/failed-to-map-segment/cannot-allocate-memory
      lines). A worker-only ENOMEM NEVER vouches for an incomplete child trace; otherwise strictly
      `NOT_OBSERVED` (NEVER coerced to 0).
    """
    if not _is_real_int(worker_pid) or worker_pid <= 0 or not isinstance(trace_files_by_name, Mapping):
        return {
            **classify_openblas_trace(TRACE_SOURCE_LD_DEBUG, False, None),
            "completeness_event": None,
            "inspected_trace_files": [],
            "unexpected_trace_files": [],
            "total_trace_bytes": 0,
            "trace_truncated": True,
        }

    expected_worker_file = f"{prefix}.{worker_pid}"
    matching_files: list[str] = []
    unexpected_files: list[str] = []
    for name in trace_files_by_name:
        if not isinstance(name, str):
            unexpected_files.append(repr(name))
            continue
        if not name.startswith(prefix):
            continue
        if name.startswith(f"{prefix}."):
            suffix = name[len(prefix) + 1 :]
            if suffix.isascii() and suffix.isdigit() and not suffix.startswith("0"):
                matching_files.append(name)
            else:
                unexpected_files.append(name)
        else:
            unexpected_files.append(name)

    matching_files.sort()
    unexpected_files.sort()

    if unexpected_files or expected_worker_file not in matching_files:
        return {
            **classify_openblas_trace(TRACE_SOURCE_LD_DEBUG, False, None),
            "completeness_event": None,
            "inspected_trace_files": matching_files,
            "unexpected_trace_files": unexpected_files,
            "total_trace_bytes": 0,
            "trace_truncated": truncated,
        }

    total_bytes = 0
    matched_libs: list[str] = []
    seen_libs: set[str] = set()
    all_have_fini = True
    all_files_have_independent_completeness = True

    for fname in matching_files:
        content = trace_files_by_name.get(fname)
        if not isinstance(content, str) or not content.strip():
            return {
                **classify_openblas_trace(TRACE_SOURCE_LD_DEBUG, False, None),
                "completeness_event": None,
                "inspected_trace_files": matching_files,
                "unexpected_trace_files": [],
                "total_trace_bytes": total_bytes,
                "trace_truncated": truncated,
            }
        total_bytes += len(content.encode("utf-8"))
        if truncated or total_bytes > max_bytes:
            return {
                **classify_openblas_trace(TRACE_SOURCE_LD_DEBUG, False, None),
                "completeness_event": None,
                "inspected_trace_files": matching_files,
                "unexpected_trace_files": [],
                "total_trace_bytes": total_bytes,
                "trace_truncated": True,
            }

        lower_content = content.lower()
        has_fini = LD_DEBUG_COMPLETENESS_EVENT_NORMAL in lower_content
        if not has_fini:
            all_have_fini = False

        file_early_enomem = (
            allow_early_enomem_completion and _has_early_enomem_completeness(lower_content)
        )
        if not (has_fini or file_early_enomem):
            all_files_have_independent_completeness = False

        for line in content.splitlines():
            line_lower = line.lower()
            for pat in FORBIDDEN_LIBRARY_PATTERNS:
                if pat in line_lower:
                    token = _extract_traceable_lib_token(line, pat)
                    if token not in seen_libs:
                        seen_libs.add(token)
                        matched_libs.append(token)

    if all_have_fini:
        completeness_event: str | None = LD_DEBUG_COMPLETENESS_EVENT_NORMAL
        trace_complete = True
    elif allow_early_enomem_completion and all_files_have_independent_completeness:
        completeness_event = LD_DEBUG_COMPLETENESS_EVENT_EARLY_ENOMEM
        trace_complete = True
    else:
        completeness_event = None
        trace_complete = False

    # If a forbidden library was observed even before completion, preserve OBSERVED_MATCH
    # only when trace_complete is True; otherwise classify_openblas_trace enforces NOT_OBSERVED
    # unless we explicitly flag match. Per strict schema, incomplete trace is NOT_OBSERVED
    # and never counts as 0.
    base = classify_openblas_trace(
        TRACE_SOURCE_LD_DEBUG,
        trace_complete,
        matched_libs if trace_complete else None,
    )
    return {
        **base,
        "completeness_event": completeness_event,
        "inspected_trace_files": matching_files,
        "unexpected_trace_files": [],
        "total_trace_bytes": total_bytes,
        "trace_truncated": False,
    }


def _extract_traceable_lib_token(line: str, fallback_pattern: str) -> str:
    """Extract a concrete `.so`/library filename from an `LD_DEBUG=libs` line."""
    so_match = re.search(r"([A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*)", line)
    if so_match:
        return so_match.group(1)
    return fallback_pattern


def verify_pgid_ownership(
    spawn_stat: FakeProcStatSample,
    check_stat: FakeProcStatSample | None = None,
    *,
    require_recheck: bool = False,
) -> tuple[bool, str]:
    """Verify PGID ownership and guard against PID reuse (pure, fail-closed)."""
    if not spawn_stat.read_ok or spawn_stat.proc_race_gone:
        return False, "SPAWN_PROC_STAT_UNREADABLE"
    if not (_is_real_int(spawn_stat.pid) and spawn_stat.pid > 0):
        return False, "INVALID_SPAWN_PID"
    if not (_is_real_int(spawn_stat.pgid) and spawn_stat.pgid == spawn_stat.pid):
        return False, "SPAWN_PGID_NOT_SESSION_LEADER"
    if not (_is_real_int(spawn_stat.starttime_ticks) and spawn_stat.starttime_ticks > 0):
        return False, "INVALID_SPAWN_STARTTIME"

    if check_stat is None:
        if require_recheck:
            return False, "PRE_SIGNAL_PROC_STAT_MISSING"
        return True, "SPAWN_OWNERSHIP_VERIFIED"

    if not check_stat.read_ok or check_stat.proc_race_gone:
        return False, "PRE_SIGNAL_PROC_STAT_UNREADABLE_OR_RACE"
    if check_stat.pid != spawn_stat.pid:
        return False, "PRE_SIGNAL_PID_MISMATCH"
    if check_stat.starttime_ticks != spawn_stat.starttime_ticks:
        return False, "PID_REUSE_STARTTIME_MISMATCH"
    if check_stat.pgid != spawn_stat.pgid or check_stat.pgid != spawn_stat.pid:
        return False, "PRE_SIGNAL_PGID_MISMATCH"
    return True, "OWNERSHIP_VERIFIED"


def _is_traceable_library_name(name: Any) -> bool:
    if not isinstance(name, str):
        return False
    stripped = name.strip()
    if not stripped:
        return False
    return stripped.lower() not in UNTRACEABLE_LIBRARY_PLACEHOLDERS


def classify_openblas_trace(
    trace_source: str,
    trace_complete: bool,
    matched_libraries: Sequence[str] | None,
) -> dict[str, Any]:
    """Classify OpenBLAS mapping evidence; missing/partial evidence NEVER counts as 0."""
    if (
        trace_source not in VERIFIED_TRACE_SOURCES
        or not isinstance(trace_complete, bool)
        or not trace_complete
        or matched_libraries is None
    ):
        return {
            "openblas_maps_status": MAPS_NOT_OBSERVED,
            "openblas_maps_match_count": None,
            "openblas_trace_source": trace_source if trace_source in ALLOWED_TRACE_SOURCES else TRACE_SOURCE_NONE,
            "openblas_trace_complete": False,
            "matched_libraries": None,
        }

    libs = list(matched_libraries)
    if any(not _is_traceable_library_name(item) for item in libs):
        return {
            "openblas_maps_status": MAPS_NOT_OBSERVED,
            "openblas_maps_match_count": None,
            "openblas_trace_source": TRACE_SOURCE_NONE,
            "openblas_trace_complete": False,
            "matched_libraries": None,
        }

    if len(libs) == 0:
        return {
            "openblas_maps_status": MAPS_OBSERVED_ZERO,
            "openblas_maps_match_count": 0,
            "openblas_trace_source": trace_source,
            "openblas_trace_complete": True,
            "matched_libraries": [],
        }

    return {
        "openblas_maps_status": MAPS_OBSERVED_MATCH,
        "openblas_maps_match_count": len(libs),
        "openblas_trace_source": trace_source,
        "openblas_trace_complete": True,
        "matched_libraries": libs,
    }


def _parse_stdout_json_object(stdout_text: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(stdout_text)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _extract_nested_result_validation_status(payload: dict[str, Any] | None) -> str | None:
    if not isinstance(payload, dict):
        return None
    res = payload.get("result")
    if isinstance(res, dict) and isinstance(res.get("validation_status"), str):
        return res["validation_status"]
    return None


def _is_success_stdout_json(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    if (
        payload.get("status") == "ok"
        or payload.get("ok") is True
        or payload.get("validation_status") == "VALID"
    ):
        return True
    return _extract_nested_result_validation_status(payload) == "VALID"


def _is_resource_limit_error_json(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    if _is_success_stdout_json(payload):
        return False
    is_error_envelope = (
        payload.get("status") == "error"
        or payload.get("ok") is False
        or isinstance(payload.get("error"), dict)
    )
    if not is_error_envelope:
        return False
    if payload.get("kind") == "resource_limit":
        return True
    err = payload.get("error")
    if isinstance(err, dict) and err.get("kind") == "resource_limit":
        return True
    return False


def _stderr_line_is_contextual_resource_limit(line: str) -> bool:
    """Return True iff a single stderr line is a genuine memory/RLIMIT_AS failure (case-insensitive).

    Aligned with `qit_solver/http_execution.py:130-140` (`memoryerror`, `failed to map segment`,
    `cannot allocate memory`, `out of memory`, `std::bad_alloc`, plus `enomem`/`errno 12`),
    while rejecting benign `WARNING:` / `UserWarning:` / `INFO:` / `DEBUG:` / `NOTE:` lines
    that do not carry a fatal allocation/abort indicator.
    """
    stripped = line.strip()
    if not stripped:
        return False
    if _BENIGN_LOG_LINE_RE.match(stripped) and not _FATAL_ALLOC_OVERRIDE_RE.search(stripped):
        return False
    return any(pat.search(stripped) is not None for pat in _RESOURCE_LIMIT_LINE_PATTERNS)


def has_explicit_resource_limit_evidence(stdout_text: str, stderr_text: str) -> bool:
    """Return True iff explicit, context-valid memory/RLIMIT_AS failure evidence is present."""
    for line in stderr_text.splitlines():
        if _stderr_line_is_contextual_resource_limit(line):
            return True
    parsed = _parse_stdout_json_object(stdout_text)
    if isinstance(parsed, dict):
        if parsed.get("kind") == "resource_limit":
            return True
        err = parsed.get("error")
        if isinstance(err, dict) and err.get("kind") == "resource_limit":
            return True
    return False


def is_consistent_resource_limit_outcome(
    exit_code: Any,
    termination_signal: Any,
    stdout_text: str,
    stderr_text: str,
) -> tuple[bool, str]:
    """Verify that exit/signal/stdout/stderr form a coherent fail-closed RESOURCE_LIMIT."""
    if not has_explicit_resource_limit_evidence(stdout_text, stderr_text):
        return False, "MISSING_EXPLICIT_RESOURCE_LIMIT_MARKER"

    has_valid_exit = _is_real_int(exit_code)
    if exit_code is not None and not has_valid_exit:
        return False, "INVALID_EXIT_CODE_TYPE"

    has_signal = isinstance(termination_signal, str) and bool(termination_signal.strip())
    if termination_signal is not None and not has_signal:
        return False, "INVALID_SIGNAL_TYPE"

    if not has_valid_exit and not has_signal:
        return False, "MISSING_EXIT_CODE_AND_SIGNAL"

    if has_valid_exit and exit_code == 0 and has_signal:
        return False, "CONTRADICTORY_EXIT_ZERO_WITH_SIGNAL"

    payload = _parse_stdout_json_object(stdout_text)
    if _is_success_stdout_json(payload):
        return False, "SUCCESS_JSON_CONTRADICTS_RESOURCE_LIMIT"

    is_res_limit_json = _is_resource_limit_error_json(payload)
    if payload is not None and not is_res_limit_json:
        return False, "NON_RESOURCE_LIMIT_JSON_CONTRADICTS_RESOURCE_LIMIT"

    if has_valid_exit and exit_code == 0:
        if is_res_limit_json and not has_signal:
            return True, "WORKER_RESOURCE_LIMIT_JSON_OK"
        return False, "EXIT_ZERO_WITHOUT_RESOURCE_LIMIT_JSON"

    return True, "FAILCLOSED_RESOURCE_LIMIT_TERMINATION_OK"


def validate_target_stdout_json(target_path: str, stdout_text: str) -> tuple[bool, str]:
    """Validate expected worker JSON contract for P1 or P2 (pure JSON parse)."""
    try:
        payload = json.loads(stdout_text)
    except (ValueError, TypeError):
        return False, "INVALID_OR_MISSING_JSON"
    if not isinstance(payload, dict):
        return False, "JSON_NOT_OBJECT"

    if target_path == TARGET_P1:
        is_failclosed_err = (
            payload.get("status") == "error"
            or payload.get("ok") is False
            or isinstance(payload.get("error"), (str, dict))
        )
        if is_failclosed_err and payload.get("status") != "ok":
            return True, "P1_FAILCLOSED_JSON_OK"
        return False, "P1_EXPECTED_FAILCLOSED_JSON_ERROR"

    if target_path == TARGET_P2:
        if payload.get("status") != "ok":
            return False, "P2_EXPECTED_STATUS_OK"
        result = payload.get("result")
        if not isinstance(result, dict):
            return False, "P2_EXPECTED_NESTED_RESULT_OBJECT"
        if result.get("validation_status") != "VALID":
            return False, "P2_EXPECTED_NESTED_RESULT_VALID"
        if result.get("is_feasible") is False:
            return False, "P2_RESULT_NOT_FEASIBLE"
        obj_integrity = result.get("objective_integrity_status")
        if obj_integrity is not None and obj_integrity != "MATCH":
            return False, "P2_RESULT_OBJECTIVE_INTEGRITY_MISMATCH"
        return True, "P2_VALID_SOLUTION_JSON_OK"

    return False, "UNKNOWN_TARGET_PATH"


# ---------------------------------------------------------------------------
# Pure State Machine: Single Cell Evaluation & Fail-Fast Session Runner
# ---------------------------------------------------------------------------

def evaluate_simulated_run(
    cell: ProtocolCell,
    telemetry: FakeRunTelemetry,
    backend: MockTelemetryBackend,
) -> dict[str, Any]:
    """Evaluate a single simulated cell using pure state-machine transitions."""
    stdout_hash = sha256_text(telemetry.stdout_text)
    stderr_hash = sha256_text(telemetry.stderr_text)
    stderr_tail = bounded_stderr_tail(telemetry.stderr_text)

    vm_values = (telemetry.vm_peak_kb, telemetry.vm_size_kb, telemetry.vm_rss_kb)
    if all(_is_real_int(v) and v >= 0 for v in vm_values):
        vm_metrics_status = VM_METRICS_OBSERVED
        vm_peak_kb, vm_size_kb, vm_rss_kb = vm_values
    else:
        vm_metrics_status = VM_METRICS_NOT_OBSERVED
        vm_peak_kb = telemetry.vm_peak_kb if (_is_real_int(telemetry.vm_peak_kb) and telemetry.vm_peak_kb >= 0) else None
        vm_size_kb = telemetry.vm_size_kb if (_is_real_int(telemetry.vm_size_kb) and telemetry.vm_size_kb >= 0) else None
        vm_rss_kb = telemetry.vm_rss_kb if (_is_real_int(telemetry.vm_rss_kb) and telemetry.vm_rss_kb >= 0) else None

    trace_info = classify_openblas_trace(
        telemetry.openblas_trace_source,
        telemetry.openblas_trace_complete,
        telemetry.observed_matched_libraries,
    )

    signal_actions: list[dict[str, Any]] = []
    reason_codes: list[str] = []
    operator_alert = False
    no_next_run = False
    classification = CLASSIFICATION_UNKNOWN
    disposition = DISPOSITION_UNKNOWN_ALERT
    pgid_ownership_verified = False

    residual_valid = _is_real_int(telemetry.residual_children_count) and telemetry.residual_children_count >= 0
    residual_count: int | None = telemetry.residual_children_count if residual_valid else None

    # 1. Watchdog integrity & B3 pre-execution safety invariants must hold.
    if telemetry.watchdog_status != WATCHDOG_ACTIVE:
        reason_codes.append(f"WATCHDOG_FAILURE:{telemetry.watchdog_status}")
        operator_alert = True
        no_next_run = True
        classification = CLASSIFICATION_UNKNOWN
        disposition = DISPOSITION_UNKNOWN_ALERT
    elif telemetry.pdeathsig_configured is not True:
        reason_codes.append("PDEATHSIG_NOT_CONFIGURED")
        operator_alert = True
        no_next_run = True
        classification = CLASSIFICATION_UNKNOWN
        disposition = DISPOSITION_UNKNOWN_ALERT
    elif telemetry.proc_stat_read_before_reap is not True:
        reason_codes.append("PROC_STAT_READ_AFTER_REAP_UNSAFE")
        operator_alert = True
        no_next_run = True
        classification = CLASSIFICATION_UNKNOWN
        disposition = DISPOSITION_UNKNOWN_ALERT
    else:
        timed_out = bool(
            telemetry.timed_out
            or (
                _is_finite_non_negative_number(telemetry.wall_seconds)
                and telemetry.wall_seconds > cell.watchdog_timeout_seconds
            )
        )

        if timed_out:
            # 2a. Timeout path: MUST verify PGID ownership BEFORE sending any signal.
            owned, own_reason = verify_pgid_ownership(
                telemetry.spawn_stat,
                telemetry.pre_signal_stat,
                require_recheck=True,
            )
            pgid_ownership_verified = owned
            if not owned:
                reason_codes.append(f"NO_SIGNAL_SENT:{own_reason}")
                operator_alert = True
                no_next_run = True
                classification = CLASSIFICATION_UNKNOWN
                disposition = DISPOSITION_UNKNOWN_ALERT
            else:
                pgid = telemetry.spawn_stat.pgid
                term_outcome = backend.send_fake_signal(pgid, "SIGTERM", telemetry)
                signal_actions.append(term_outcome.to_dict())
                if term_outcome.permission_denied or not term_outcome.delivered:
                    reason_codes.append("SIGNAL_PERMISSION_DENIED_SIGTERM")
                    operator_alert = True
                    no_next_run = True
                    classification = CLASSIFICATION_UNKNOWN
                    disposition = DISPOSITION_UNKNOWN_ALERT
                else:
                    sigkill_failed = False
                    if not telemetry.exited_after_sigterm:
                        kill_outcome = backend.send_fake_signal(pgid, "SIGKILL", telemetry)
                        signal_actions.append(kill_outcome.to_dict())
                        if kill_outcome.permission_denied or not kill_outcome.delivered:
                            sigkill_failed = True
                            reason_codes.append("SIGNAL_PERMISSION_DENIED_SIGKILL")
                            operator_alert = True
                            no_next_run = True
                            classification = CLASSIFICATION_UNKNOWN
                            disposition = DISPOSITION_UNKNOWN_ALERT
                    if not sigkill_failed:
                        if residual_count != 0:
                            reason_codes.append("RESIDUAL_CHILDREN_AFTER_KILL")
                            operator_alert = True
                            no_next_run = True
                            classification = CLASSIFICATION_UNKNOWN
                            disposition = DISPOSITION_UNKNOWN_ALERT
                        else:
                            reason_codes.append("WATCHDOG_TIMEOUT_HUNG_KILLED")
                            classification = CLASSIFICATION_HUNG_KILLED
                            operator_alert = False
                            no_next_run = True
                            disposition = DISPOSITION_HUNG_KILLED_NO_RETRY
        else:
            # 2b. Non-timeout path: verify spawn (and optional recheck) ownership + residual children.
            owned, own_reason = verify_pgid_ownership(
                telemetry.spawn_stat,
                telemetry.pre_signal_stat,
                require_recheck=False,
            )
            pgid_ownership_verified = owned
            if not owned:
                reason_codes.append(f"OWNERSHIP_UNVERIFIED:{own_reason}")
                operator_alert = True
                no_next_run = True
                classification = CLASSIFICATION_UNKNOWN
                disposition = DISPOSITION_UNKNOWN_ALERT
            elif residual_count != 0:
                reason_codes.append("RESIDUAL_CHILDREN_DETECTED_OR_INDETERMINATE")
                operator_alert = True
                no_next_run = True
                classification = CLASSIFICATION_UNKNOWN
                disposition = DISPOSITION_UNKNOWN_ALERT
            else:
                stdout_ok, stdout_reason = validate_target_stdout_json(
                    cell.target_path, telemetry.stdout_text
                )
                has_res_limit = has_explicit_resource_limit_evidence(
                    telemetry.stdout_text, telemetry.stderr_text
                )
                if has_res_limit:
                    res_consistent, res_reason = is_consistent_resource_limit_outcome(
                        telemetry.exit_code,
                        telemetry.termination_signal,
                        telemetry.stdout_text,
                        telemetry.stderr_text,
                    )
                    if res_consistent:
                        classification = CLASSIFICATION_RESOURCE_LIMIT
                        disposition = DISPOSITION_RESOURCE_LIMIT
                        reason_codes.append("EXPLICIT_RESOURCE_LIMIT_OBSERVED")
                        reason_codes.append(res_reason)
                        if CLASSIFICATION_RESOURCE_LIMIT not in cell.allowed_classifications:
                            reason_codes.append("DISALLOWED_RESOURCE_LIMIT_FOR_CELL")
                            no_next_run = True
                    else:
                        reason_codes.append(f"CONTRADICTORY_RESOURCE_LIMIT_EVIDENCE:{res_reason}")
                        classification = CLASSIFICATION_UNKNOWN
                        operator_alert = True
                        no_next_run = True
                        disposition = DISPOSITION_UNKNOWN_ALERT
                elif (
                    stdout_ok
                    and telemetry.termination_signal is None
                    and (
                        (cell.target_path == TARGET_P1 and telemetry.exit_code in (0, 1))
                        or (cell.target_path == TARGET_P2 and telemetry.exit_code == 0)
                    )
                ):
                    classification = CLASSIFICATION_OK
                    disposition = DISPOSITION_OK
                    reason_codes.append(stdout_reason)
                else:
                    reason_codes.append(f"UNEXPECTED_EXIT_OR_JSON:{stdout_reason}")
                    classification = CLASSIFICATION_UNKNOWN
                    operator_alert = True
                    no_next_run = True
                    disposition = DISPOSITION_UNKNOWN_ALERT

    # 3. OpenBLAS library match triggers immediate fail-fast halt (NO_RETRY).
    if trace_info["openblas_maps_status"] == MAPS_OBSERVED_MATCH:
        reason_codes.append("OPENBLAS_LIBRARY_MAPPED")
        no_next_run = True

    stdout_payload = _parse_stdout_json_object(telemetry.stdout_text)
    stdout_json_status = stdout_payload.get("status") if isinstance(stdout_payload, dict) else None
    stdout_json_result_validation_status = _extract_nested_result_validation_status(stdout_payload)
    stdout_json_kind: str | None = None
    if isinstance(stdout_payload, dict):
        if isinstance(stdout_payload.get("kind"), str):
            stdout_json_kind = stdout_payload["kind"]
        elif isinstance(stdout_payload.get("error"), dict) and isinstance(
            stdout_payload["error"].get("kind"), str
        ):
            stdout_json_kind = stdout_payload["error"]["kind"]

    return {
        "run_id": cell.run_id,
        "target_path": cell.target_path,
        "rlimit_as_bytes": cell.rlimit_as_bytes,
        "parent_openblas_num_threads": cell.parent_openblas_num_threads,
        "watchdog_timeout_seconds": cell.watchdog_timeout_seconds,
        "wall_seconds": telemetry.wall_seconds,
        "exit_code": telemetry.exit_code,
        "signal": telemetry.termination_signal,
        "stdout_json_status": stdout_json_status,
        "stdout_json_kind": stdout_json_kind,
        "stdout_json_result_validation_status": stdout_json_result_validation_status,
        "classification": classification,
        "disposition": disposition,
        "operator_alert": operator_alert,
        "no_next_run": no_next_run,
        "watchdog_status": telemetry.watchdog_status,
        "pdeathsig_configured": telemetry.pdeathsig_configured,
        "proc_stat_read_before_reap": telemetry.proc_stat_read_before_reap,
        "malloc_arena_max": telemetry.malloc_arena_max,
        "VmPeak_kB": vm_peak_kb,
        "VmSize_kB": vm_size_kb,
        "VmRSS_kB": vm_rss_kb,
        "vm_metrics_status": vm_metrics_status,
        **trace_info,
        "stdout_sha256": stdout_hash,
        "stderr_sha256": stderr_hash,
        "stderr_tail_redacted": stderr_tail,
        "pgid_ownership_verified": pgid_ownership_verified,
        "residual_children_count": residual_count,
        "pid": telemetry.spawn_stat.pid,
        "pgid": telemetry.spawn_stat.pgid,
        "starttime_ticks": telemetry.spawn_stat.starttime_ticks,
        "signal_actions": signal_actions,
        "reason_codes": reason_codes,
    }


def build_default_mock_environment(git_head_sha: str = "0" * 40) -> dict[str, Any]:
    """Return a pure-data mock environment metadata block (never queries host)."""
    return {
        "git_head_sha": git_head_sha,
        "python_version": "3.10.12-mock",
        "platform": "Linux-mock-x86_64",
        "glibc_version": "2.35-mock",
        "ortools_version": "9.11.4210-mock",
        "numpy_version": "1.26.4-mock",
        "scipy_version": "1.13.1-mock",
    }


def run_mock_validation_session(
    backend: MockTelemetryBackend | None = None,
    *,
    environment: dict[str, Any] | None = None,
    matrix: Sequence[ProtocolCell] = CANONICAL_MATRIX,
) -> dict[str, Any]:
    """Run the 8-cell state machine against a fake backend with strict fail-fast / NO_RETRY.

    When `backend` is omitted, defaults to `InertMockBackend` which raises
    `InertExecutionError` to guarantee zero accidental execution.
    """
    active_backend: MockTelemetryBackend = backend if backend is not None else InertMockBackend()
    env_meta = dict(environment) if environment is not None else build_default_mock_environment()

    runs: list[dict[str, Any]] = []
    raw_io_by_run_id: dict[str, tuple[str, str]] = {}
    skipped_run_ids: list[str] = []
    halted_early = False
    halt_reason: str | None = None
    total_wall_seconds = 0.0

    for idx, cell in enumerate(matrix):
        telemetry = active_backend.simulate_cell(cell)
        record = evaluate_simulated_run(cell, telemetry, active_backend)
        runs.append(record)
        raw_io_by_run_id[cell.run_id] = (telemetry.stdout_text, telemetry.stderr_text)

        if _is_finite_non_negative_number(record["wall_seconds"]):
            total_wall_seconds += float(record["wall_seconds"])

        should_halt = (
            record["no_next_run"]
            or record["operator_alert"]
            or record["classification"] in (CLASSIFICATION_HUNG_KILLED, CLASSIFICATION_UNKNOWN)
            or record["openblas_maps_status"] == MAPS_OBSERVED_MATCH
            or record["residual_children_count"] != 0
            or total_wall_seconds > SESSION_MAX_WALL_SECONDS
        )
        if should_halt:
            halted_early = True
            if total_wall_seconds > SESSION_MAX_WALL_SECONDS:
                halt_reason = "SESSION_WALL_TIME_BUDGET_EXCEEDED"
            else:
                halt_reason = record["disposition"]
            skipped_run_ids = [remaining.run_id for remaining in matrix[idx + 1 :]]
            break

    bundle: dict[str, Any] = {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "protocol_doc": PROTOCOL_DOC_PATH,
        "protocol_status": PROTOCOL_STATUS,
        "execution_mode": EXECUTION_MODE_MOCK_ONLY,
        "retry_policy": RETRY_POLICY_NO_RETRY,
        "stage1a_reused": False,
        "human_approval_granted": False,
        "environment": env_meta,
        "total_wall_seconds": round(total_wall_seconds, 6),
        "halted_early": halted_early,
        "halt_reason": halt_reason,
        "skipped_run_ids": skipped_run_ids,
        "runs": runs,
    }
    validation = validate_evidence_bundle(bundle, raw_io_by_run_id=raw_io_by_run_id)
    bundle["validation"] = validation.to_dict()
    bundle["openblas_runtime_resolution"] = validation.openblas_runtime_resolution
    bundle["openblas_runtime_resolution_detail"] = validation.openblas_runtime_resolution_detail
    bundle["real_runtime_resolved"] = False
    return bundle


# ---------------------------------------------------------------------------
# Fail-Closed Evidence Validator
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EvidenceValidationResult:
    """Fail-closed validation result for a dynamic validation evidence bundle."""

    schema_valid: bool
    acceptance_logic_passed: bool
    verdict: str
    openblas_runtime_resolution: str
    openblas_runtime_resolution_detail: str
    real_runtime_resolved: bool
    raw_io_verified: bool
    violations: tuple[str, ...]
    schema_violations: tuple[str, ...]
    acceptance_violations: tuple[str, ...]
    checked_run_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_valid": self.schema_valid,
            "acceptance_logic_passed": self.acceptance_logic_passed,
            "verdict": self.verdict,
            "openblas_runtime_resolution": self.openblas_runtime_resolution,
            "openblas_runtime_resolution_detail": self.openblas_runtime_resolution_detail,
            "real_runtime_resolved": self.real_runtime_resolved,
            "raw_io_verified": self.raw_io_verified,
            "violations": list(self.violations),
            "schema_violations": list(self.schema_violations),
            "acceptance_violations": list(self.acceptance_violations),
            "checked_run_ids": list(self.checked_run_ids),
        }


def validate_evidence_bundle(
    bundle: Any,
    *,
    raw_io_by_run_id: Mapping[str, tuple[str, str]] | None = None,
) -> EvidenceValidationResult:
    """Validate an evidence bundle fail-closed.

    Invariants:
    - Missing, forged, contradictory, duplicate, or untraceable fields fail closed.
    - When `raw_io_by_run_id` is provided, EVERY run in the bundle MUST have a valid
      `(stdout_text: str, stderr_text: str)` pair whose SHA-256 hashes and exit/JSON
      semantics match the run record; missing or mistyped entries fail closed.
    - When `raw_io_by_run_id` is omitted (`None`), `MOCK_ONLY` schema/logic validation
      may still yield `SIMULATED_ACCEPTANCE_LOGIC_PASS` with `raw_io_verified=False`,
      which is ONLY a simulated logic check and NOT raw-evidence or real-runtime
      verification.
    - `MOCK_ONLY` data NEVER yields real runtime `RESOLVED`.
    - Any claim of `RESOLVED`, `real_runtime_resolved=True`, `human_approval_granted=True`,
      or non-`MOCK_ONLY` execution mode in this mock validator is rejected fail-closed.
    """
    schema_violations: list[str] = []
    acceptance_violations: list[str] = []
    checked_run_ids: list[str] = []

    raw_io_mapping_valid = False
    raw_io_all_verified = False
    if raw_io_by_run_id is not None:
        if not isinstance(raw_io_by_run_id, Mapping):
            schema_violations.append("INVALID_RAW_IO_MAPPING_TYPE")
        else:
            raw_io_mapping_valid = True
            raw_io_all_verified = True

    if not isinstance(bundle, dict):
        schema_violations.append("BUNDLE_NOT_DICT")
        return _finalize_validation(
            schema_violations,
            acceptance_violations,
            checked_run_ids,
            raw_io_verified=False,
        )

    # 1. Schema version, provenance, and anti-fake-approval checks
    if bundle.get("schema_version") != EVIDENCE_SCHEMA_VERSION:
        schema_violations.append("INVALID_SCHEMA_VERSION")

    if bundle.get("execution_mode") != EXECUTION_MODE_MOCK_ONLY:
        schema_violations.append("FAKE_OR_UNVERIFIED_EXECUTION_MODE")

    if bundle.get("retry_policy") != RETRY_POLICY_NO_RETRY:
        schema_violations.append("INVALID_RETRY_POLICY_MUST_BE_NO_RETRY")

    if bundle.get("stage1a_reused") is not False:
        schema_violations.append("STAGE1A_REUSE_FORBIDDEN")

    # Anti-fake-approval / anti-elevation guards
    if bundle.get("human_approval_granted") is True or bundle.get("human_approval_token"):
        schema_violations.append("FAKE_HUMAN_APPROVAL_IN_MOCK_BUNDLE")
    if (
        bundle.get("openblas_runtime_resolution") == "RESOLVED"
        or bundle.get("claimed_runtime_resolution") == "RESOLVED"
        or bundle.get("real_runtime_resolved") is True
    ):
        schema_violations.append("MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED")

    # 2. Environment & version metadata
    env = bundle.get("environment")
    if not isinstance(env, dict):
        schema_violations.append("MISSING_ENVIRONMENT_METADATA")
    else:
        git_sha = env.get("git_head_sha")
        if not isinstance(git_sha, str) or not _GIT_SHA_RE.match(git_sha):
            schema_violations.append("INVALID_GIT_HEAD_SHA")
        for req_key in ("python_version", "platform", "glibc_version", "ortools_version"):
            val = env.get(req_key)
            if not isinstance(val, str) or not val.strip():
                schema_violations.append(f"MISSING_ENV_FIELD:{req_key}")
        for opt_key in ("numpy_version", "scipy_version"):
            if opt_key not in env:
                schema_violations.append(f"MISSING_ENV_FIELD:{opt_key}")
            else:
                val = env.get(opt_key)
                if val is not None and (not isinstance(val, str) or not val.strip()):
                    schema_violations.append(f"INVALID_ENV_FIELD:{opt_key}")

    # 3. Runs collection & 8/8 matrix completeness
    runs = bundle.get("runs")
    if not isinstance(runs, list):
        schema_violations.append("MISSING_OR_INVALID_RUNS_LIST")
        return _finalize_validation(
            schema_violations,
            acceptance_violations,
            checked_run_ids,
            raw_io_verified=False,
        )

    seen_ids: set[str] = set()
    total_wall = 0.0

    for idx, run in enumerate(runs):
        prefix = f"run[{idx}]"
        if not isinstance(run, dict):
            schema_violations.append(f"{prefix}:NOT_DICT")
            continue

        run_id = run.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            schema_violations.append(f"{prefix}:MISSING_RUN_ID")
            continue

        prefix = run_id
        if run_id in seen_ids:
            schema_violations.append(f"{prefix}:DUPLICATE_RUN_ID")
            continue
        seen_ids.add(run_id)
        checked_run_ids.append(run_id)

        cell = CANONICAL_CELLS_BY_ID.get(run_id)
        if cell is None:
            schema_violations.append(f"{prefix}:UNKNOWN_RUN_ID")
            continue

        # Cell parameter integrity
        if run.get("target_path") != cell.target_path:
            schema_violations.append(f"{prefix}:TARGET_PATH_MISMATCH")
        rlimit_val = run.get("rlimit_as_bytes")
        if not _is_real_int(rlimit_val) or rlimit_val not in ALLOWED_RLIMIT_AS_BYTES or rlimit_val != cell.rlimit_as_bytes:
            schema_violations.append(f"{prefix}:RLIMIT_AS_INVALID_OR_MISMATCH")
        threads_val = run.get("parent_openblas_num_threads")
        if (
            not _is_real_int(threads_val)
            or threads_val not in ALLOWED_PARENT_OPENBLAS_THREADS
            or threads_val != cell.parent_openblas_num_threads
        ):
            schema_violations.append(f"{prefix}:PARENT_THREADS_INVALID_OR_MISMATCH")
        timeout_val = run.get("watchdog_timeout_seconds")
        if not _is_finite_non_negative_number(timeout_val) or float(timeout_val) != cell.watchdog_timeout_seconds:
            schema_violations.append(f"{prefix}:WATCHDOG_TIMEOUT_MISMATCH")

        # Wall time
        wall_val = run.get("wall_seconds")
        if not _is_finite_non_negative_number(wall_val):
            schema_violations.append(f"{prefix}:INVALID_WALL_SECONDS")
        else:
            total_wall += float(wall_val)

        # Classification & flags
        classification = run.get("classification")
        if classification not in ALLOWED_CLASSIFICATIONS:
            schema_violations.append(f"{prefix}:INVALID_CLASSIFICATION")
        op_alert = run.get("operator_alert")
        no_next = run.get("no_next_run")
        if not isinstance(op_alert, bool):
            schema_violations.append(f"{prefix}:INVALID_OPERATOR_ALERT_TYPE")
        if not isinstance(no_next, bool):
            schema_violations.append(f"{prefix}:INVALID_NO_NEXT_RUN_TYPE")

        # Exit code, signal, and classification/status consistency
        exit_code = run.get("exit_code")
        sig = run.get("signal")
        exit_code_valid = exit_code is None or _is_real_int(exit_code)
        sig_valid = sig is None or (isinstance(sig, str) and bool(sig.strip()))
        if not exit_code_valid:
            schema_violations.append(f"{prefix}:INVALID_EXIT_CODE_TYPE")
        if not sig_valid:
            schema_violations.append(f"{prefix}:INVALID_SIGNAL_TYPE")
        if exit_code_valid and sig_valid and exit_code == 0 and sig is not None:
            schema_violations.append(f"{prefix}:CONTRADICTORY_EXIT_ZERO_WITH_SIGNAL")

        stdout_json_status = run.get("stdout_json_status")
        stdout_json_kind = run.get("stdout_json_kind")
        disposition = run.get("disposition")

        if classification == CLASSIFICATION_RESOURCE_LIMIT:
            if disposition is not None and disposition != DISPOSITION_RESOURCE_LIMIT:
                schema_violations.append(f"{prefix}:RESOURCE_LIMIT_DISPOSITION_MISMATCH")
            if stdout_json_status == "ok":
                schema_violations.append(f"{prefix}:RESOURCE_LIMIT_WITH_SUCCESS_JSON_STATUS")
            if stdout_json_kind is not None and stdout_json_kind != "resource_limit":
                schema_violations.append(f"{prefix}:RESOURCE_LIMIT_WITH_NON_RESOURCE_LIMIT_JSON_KIND")
            if exit_code_valid and sig_valid:
                if exit_code is None and sig is None:
                    schema_violations.append(f"{prefix}:RESOURCE_LIMIT_MISSING_EXIT_AND_SIGNAL")
                elif exit_code == 0 and sig is None:
                    if not (stdout_json_status == "error" and stdout_json_kind == "resource_limit"):
                        schema_violations.append(f"{prefix}:RESOURCE_LIMIT_EXIT_ZERO_CONTRADICTION")
        elif classification == CLASSIFICATION_OK:
            if sig_valid and sig is not None:
                schema_violations.append(f"{prefix}:OK_WITH_TERMINATION_SIGNAL")
            if exit_code_valid:
                allowed_ok_exits = (0, 1) if cell.target_path == TARGET_P1 else (0,)
                if exit_code not in allowed_ok_exits:
                    schema_violations.append(f"{prefix}:OK_INVALID_EXIT_CODE")
            if cell.target_path == TARGET_P2:
                res_val_status = run.get("stdout_json_result_validation_status")
                if res_val_status != "VALID":
                    schema_violations.append(f"{prefix}:P2_OK_MISSING_NESTED_RESULT_VALID")

        # Watchdog status & B3 pre-execution safety invariants
        wd_status = run.get("watchdog_status")
        if wd_status not in ALLOWED_WATCHDOG_STATUSES:
            schema_violations.append(f"{prefix}:INVALID_WATCHDOG_STATUS")
        elif wd_status != WATCHDOG_ACTIVE:
            acceptance_violations.append(f"{prefix}:WATCHDOG_LOST_EARLY:{wd_status}")
            if classification != CLASSIFICATION_UNKNOWN or op_alert is not True or no_next is not True:
                schema_violations.append(f"{prefix}:WATCHDOG_LOSS_MUST_BE_UNKNOWN_ALERT")

        if "pdeathsig_configured" not in run:
            schema_violations.append(f"{prefix}:MISSING_PDEATHSIG_CONFIGURED")
            acceptance_violations.append(f"{prefix}:PDEATHSIG_NOT_CONFIGURED")
        else:
            pdeathsig_val = run.get("pdeathsig_configured")
            if not isinstance(pdeathsig_val, bool):
                schema_violations.append(f"{prefix}:INVALID_PDEATHSIG_CONFIGURED_TYPE")
                acceptance_violations.append(f"{prefix}:PDEATHSIG_NOT_CONFIGURED")
            elif pdeathsig_val is not True:
                acceptance_violations.append(f"{prefix}:PDEATHSIG_NOT_CONFIGURED")
                if classification != CLASSIFICATION_UNKNOWN or op_alert is not True or no_next is not True:
                    schema_violations.append(f"{prefix}:PDEATHSIG_MISSING_MUST_BE_UNKNOWN_ALERT")

        if "proc_stat_read_before_reap" not in run:
            schema_violations.append(f"{prefix}:MISSING_PROC_STAT_READ_BEFORE_REAP")
            acceptance_violations.append(f"{prefix}:PROC_STAT_READ_AFTER_REAP_UNSAFE")
        else:
            proc_stat_val = run.get("proc_stat_read_before_reap")
            if not isinstance(proc_stat_val, bool):
                schema_violations.append(f"{prefix}:INVALID_PROC_STAT_READ_BEFORE_REAP_TYPE")
                acceptance_violations.append(f"{prefix}:PROC_STAT_READ_AFTER_REAP_UNSAFE")
            elif proc_stat_val is not True:
                acceptance_violations.append(f"{prefix}:PROC_STAT_READ_AFTER_REAP_UNSAFE")
                if classification != CLASSIFICATION_UNKNOWN or op_alert is not True or no_next is not True:
                    schema_violations.append(f"{prefix}:PROC_STAT_REAP_RACE_MUST_BE_UNKNOWN_ALERT")

        if "malloc_arena_max" not in run:
            schema_violations.append(f"{prefix}:MISSING_MALLOC_ARENA_MAX")
        else:
            arena_val = run.get("malloc_arena_max")
            if not _is_real_int(arena_val) or arena_val != MALLOC_ARENA_MAX_REQUIRED:
                schema_violations.append(f"{prefix}:INVALID_MALLOC_ARENA_MAX")

        # PGID ownership
        pgid_ok = run.get("pgid_ownership_verified")
        if not isinstance(pgid_ok, bool):
            schema_violations.append(f"{prefix}:INVALID_PGID_OWNERSHIP_TYPE")
        elif not pgid_ok:
            acceptance_violations.append(f"{prefix}:PGID_OWNERSHIP_UNVERIFIED")
            if classification != CLASSIFICATION_UNKNOWN or op_alert is not True or no_next is not True:
                schema_violations.append(f"{prefix}:UNVERIFIED_PGID_MUST_BE_UNKNOWN_ALERT")
            sig_actions = run.get("signal_actions", [])
            if isinstance(sig_actions, list) and any(
                isinstance(act, dict) and act.get("delivered") is True for act in sig_actions
            ):
                schema_violations.append(f"{prefix}:SIGNAL_DELIVERED_WITHOUT_OWNERSHIP")

        # Residual children
        res_children = run.get("residual_children_count")
        if res_children is None:
            acceptance_violations.append(f"{prefix}:RESIDUAL_CHILDREN_INDETERMINATE")
            if classification != CLASSIFICATION_UNKNOWN or op_alert is not True or no_next is not True:
                schema_violations.append(f"{prefix}:INDETERMINATE_RESIDUAL_MUST_BE_UNKNOWN_ALERT")
        elif not _is_real_int(res_children) or res_children < 0:
            schema_violations.append(f"{prefix}:INVALID_RESIDUAL_CHILDREN_COUNT")
        elif res_children > 0:
            acceptance_violations.append(f"{prefix}:RESIDUAL_CHILDREN_PRESENT:{res_children}")
            if classification != CLASSIFICATION_UNKNOWN or op_alert is not True or no_next is not True:
                schema_violations.append(f"{prefix}:RESIDUAL_CHILDREN_MUST_BE_UNKNOWN_ALERT")

        # VM metrics (missing must stay null, never coerced to 0)
        vm_status = run.get("vm_metrics_status")
        if vm_status not in ALLOWED_VM_METRICS_STATUSES:
            schema_violations.append(f"{prefix}:INVALID_VM_METRICS_STATUS")
        else:
            vm_fields = (run.get("VmPeak_kB"), run.get("VmSize_kB"), run.get("VmRSS_kB"))
            for vm_name, vm_v in zip(("VmPeak_kB", "VmSize_kB", "VmRSS_kB"), vm_fields):
                if vm_v is not None and (not _is_real_int(vm_v) or vm_v < 0):
                    schema_violations.append(f"{prefix}:INVALID_VM_METRIC:{vm_name}")
            if vm_status == VM_METRICS_OBSERVED and any(v is None for v in vm_fields):
                schema_violations.append(f"{prefix}:VM_OBSERVED_WITH_NULL_METRIC")

        # OpenBLAS library mapping & zero-count prohibition
        maps_status = run.get("openblas_maps_status")
        match_count = run.get("openblas_maps_match_count")
        trace_source = run.get("openblas_trace_source")
        trace_complete = run.get("openblas_trace_complete")
        matched_libs = run.get("matched_libraries")

        if maps_status not in ALLOWED_MAPS_STATUSES:
            schema_violations.append(f"{prefix}:INVALID_OPENBLAS_MAPS_STATUS")
        if trace_source not in ALLOWED_TRACE_SOURCES:
            schema_violations.append(f"{prefix}:UNTRACEABLE_OPENBLAS_TRACE_SOURCE")
        if not isinstance(trace_complete, bool):
            schema_violations.append(f"{prefix}:INVALID_OPENBLAS_TRACE_COMPLETE_TYPE")

        if trace_complete is False or trace_source == TRACE_SOURCE_NONE:
            if maps_status != MAPS_NOT_OBSERVED:
                schema_violations.append(f"{prefix}:INCOMPLETE_TRACE_MUST_BE_NOT_OBSERVED")
            if match_count is not None:
                schema_violations.append(f"{prefix}:INCOMPLETE_TRACE_MATCH_COUNT_MUST_BE_NULL")
            if matched_libs is not None:
                schema_violations.append(f"{prefix}:INCOMPLETE_TRACE_MATCHED_LIBS_MUST_BE_NULL")

        if maps_status == MAPS_NOT_OBSERVED:
            if match_count is not None:
                schema_violations.append(f"{prefix}:NOT_OBSERVED_COERCED_TO_NON_NULL_COUNT")
            if matched_libs is not None:
                schema_violations.append(f"{prefix}:NOT_OBSERVED_MATCHED_LIBS_MUST_BE_NULL")
            acceptance_violations.append(f"{prefix}:OPENBLAS_TRACE_NOT_OBSERVED")
        elif maps_status == MAPS_OBSERVED_ZERO:
            if trace_complete is not True or trace_source not in VERIFIED_TRACE_SOURCES:
                schema_violations.append(f"{prefix}:OBSERVED_ZERO_WITHOUT_VERIFIED_COMPLETE_TRACE")
            if not _is_real_int(match_count) or match_count != 0:
                schema_violations.append(f"{prefix}:OBSERVED_ZERO_COUNT_MUST_BE_0")
            if matched_libs != []:
                schema_violations.append(f"{prefix}:OBSERVED_ZERO_MATCHED_LIBS_MUST_BE_EMPTY")
        elif maps_status == MAPS_OBSERVED_MATCH:
            if trace_complete is not True or trace_source not in VERIFIED_TRACE_SOURCES:
                schema_violations.append(f"{prefix}:OBSERVED_MATCH_WITHOUT_VERIFIED_COMPLETE_TRACE")
            if not _is_real_int(match_count) or match_count < 1:
                schema_violations.append(f"{prefix}:OBSERVED_MATCH_COUNT_MUST_BE_GE_1")
            if not isinstance(matched_libs, list) or len(matched_libs) == 0:
                schema_violations.append(f"{prefix}:OBSERVED_MATCH_MISSING_LIBRARY_IDENTITIES")
            else:
                if _is_real_int(match_count) and len(matched_libs) != match_count:
                    schema_violations.append(f"{prefix}:OBSERVED_MATCH_COUNT_LEN_MISMATCH")
                if any(not _is_traceable_library_name(item) for item in matched_libs):
                    schema_violations.append(f"{prefix}:UNTRACEABLE_LIBRARY_IDENTITY")
            acceptance_violations.append(f"{prefix}:OPENBLAS_LIBRARY_MATCH_OBSERVED")

        # SHA-256 & stderr tail integrity
        stdout_sha = run.get("stdout_sha256")
        stderr_sha = run.get("stderr_sha256")
        if not isinstance(stdout_sha, str) or not _SHA256_RE.match(stdout_sha):
            schema_violations.append(f"{prefix}:INVALID_STDOUT_SHA256")
        if not isinstance(stderr_sha, str) or not _SHA256_RE.match(stderr_sha):
            schema_violations.append(f"{prefix}:INVALID_STDERR_SHA256")

        stderr_tail = run.get("stderr_tail_redacted")
        if not isinstance(stderr_tail, str):
            schema_violations.append(f"{prefix}:INVALID_STDERR_TAIL_TYPE")
        elif len(stderr_tail.encode("utf-8")) > STDERR_TAIL_MAX_BYTES:
            schema_violations.append(f"{prefix}:STDERR_TAIL_EXCEEDS_1024_BYTES")
        elif has_unredacted_sensitive_data(stderr_tail):
            schema_violations.append(f"{prefix}:STDERR_TAIL_UNREDACTED_SENSITIVE_DATA")

        if raw_io_mapping_valid:
            if run_id not in raw_io_by_run_id:
                schema_violations.append(f"{prefix}:MISSING_RAW_IO_PAIR")
                raw_io_all_verified = False
            else:
                raw_pair = raw_io_by_run_id[run_id]
                if (
                    not isinstance(raw_pair, (tuple, list))
                    or len(raw_pair) != 2
                    or not isinstance(raw_pair[0], str)
                    or not isinstance(raw_pair[1], str)
                ):
                    schema_violations.append(f"{prefix}:INVALID_RAW_IO_PAIR_TYPE")
                    raw_io_all_verified = False
                else:
                    raw_out, raw_err = raw_pair
                    if stdout_sha != sha256_text(raw_out):
                        schema_violations.append(f"{prefix}:STDOUT_SHA256_MISMATCH")
                        raw_io_all_verified = False
                    if stderr_sha != sha256_text(raw_err):
                        schema_violations.append(f"{prefix}:STDERR_SHA256_MISMATCH")
                        raw_io_all_verified = False
                    if classification == CLASSIFICATION_RESOURCE_LIMIT:
                        res_ok, res_reason = is_consistent_resource_limit_outcome(
                            exit_code, sig, raw_out, raw_err
                        )
                        if not res_ok:
                            schema_violations.append(
                                f"{prefix}:RAW_IO_CONTRADICTS_RESOURCE_LIMIT:{res_reason}"
                            )
                            raw_io_all_verified = False
                    elif classification == CLASSIFICATION_OK:
                        ok_json, ok_reason = validate_target_stdout_json(cell.target_path, raw_out)
                        if not ok_json:
                            schema_violations.append(f"{prefix}:RAW_IO_CONTRADICTS_OK:{ok_reason}")
                            raw_io_all_verified = False
                        elif has_explicit_resource_limit_evidence(raw_out, raw_err):
                            schema_violations.append(f"{prefix}:RAW_IO_OK_HAS_RESOURCE_LIMIT_MARKER")
                            raw_io_all_verified = False

        # Classification-level acceptance gates
        if classification == CLASSIFICATION_HUNG_KILLED:
            acceptance_violations.append(f"{prefix}:RUN_HUNG_KILLED")
        elif classification == CLASSIFICATION_UNKNOWN:
            acceptance_violations.append(f"{prefix}:RUN_CLASSIFICATION_UNKNOWN")
        elif classification in ALLOWED_CLASSIFICATIONS and classification not in cell.allowed_classifications:
            acceptance_violations.append(f"{prefix}:DISALLOWED_CLASSIFICATION:{classification}")

        if op_alert is True:
            acceptance_violations.append(f"{prefix}:OPERATOR_ALERT_ACTIVE")
        if no_next is True:
            acceptance_violations.append(f"{prefix}:NO_NEXT_RUN_ACTIVE")

    # 4. Missing runs check (8/8 required)
    expected_ids = [cell.run_id for cell in CANONICAL_MATRIX]
    missing_ids = [rid for rid in expected_ids if rid not in seen_ids]
    if missing_ids:
        acceptance_violations.append(f"INCOMPLETE_MATRIX_MISSING_RUNS:{','.join(missing_ids)}")

    # 5. Session total wall budget
    if total_wall > SESSION_MAX_WALL_SECONDS:
        acceptance_violations.append("SESSION_WALL_TIME_EXCEEDED_120S")

    raw_io_verified = raw_io_mapping_valid and raw_io_all_verified and not missing_ids
    return _finalize_validation(
        schema_violations,
        acceptance_violations,
        checked_run_ids,
        raw_io_verified=raw_io_verified,
    )


def _finalize_validation(
    schema_violations: list[str],
    acceptance_violations: list[str],
    checked_run_ids: list[str],
    *,
    raw_io_verified: bool = False,
) -> EvidenceValidationResult:
    all_violations = tuple(schema_violations + acceptance_violations)
    schema_valid = len(schema_violations) == 0
    acceptance_passed = schema_valid and len(acceptance_violations) == 0

    if not schema_valid:
        verdict = VERDICT_REJECTED_FAIL_CLOSED
    elif not acceptance_passed:
        verdict = VERDICT_NOT_RESOLVED_FAIL_CLOSED
    else:
        verdict = VERDICT_SIMULATED_ACCEPTANCE_PASS

    return EvidenceValidationResult(
        schema_valid=schema_valid,
        acceptance_logic_passed=acceptance_passed,
        verdict=verdict,
        openblas_runtime_resolution=OPENBLAS_RUNTIME_RESOLUTION_DEFAULT,
        openblas_runtime_resolution_detail=OPENBLAS_RUNTIME_RESOLUTION_DETAIL,
        real_runtime_resolved=False,
        raw_io_verified=raw_io_verified,
        violations=all_violations,
        schema_violations=tuple(schema_violations),
        acceptance_violations=tuple(acceptance_violations),
        checked_run_ids=tuple(checked_run_ids),
    )
