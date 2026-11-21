"""Issue #234: inert Stage 1A host plan and mock-only global claim contract.

Nothing in this module starts a service, opens a bus, signals a process, or reads a
real cgroup. A future live implementation needs separate authorization and review.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
from typing import Mapping, Optional, Protocol

from qit_solver.p6_s5_stage1a_harness import (
    Stage1AResourceProfile, Stage1APreflightSnapshot, Stage1AUnitLimitSnapshot,
    verify_unit_limits_against_profile,
)
from qit_solver.p6_s5_dual_channel_observer import UnitOwnershipLock
from qit_solver.p6_s5_linux_host_adapter import validate_strict_cgroup_control_group

MOCK_ONLY = "MOCK_ONLY"
MOCK_LEDGER_VALID = "MOCK_LEDGER_VALID"
MOCK_LEDGER_INVALID = "MOCK_LEDGER_INVALID"
HISTORICAL_ATTEMPT_CONSUMED = "HISTORICAL_ATTEMPT_CONSUMED"
HISTORICAL_ATTEMPT_UNKNOWN = "HISTORICAL_ATTEMPT_UNKNOWN"
GLOBAL_HOST_CLAIM_NOT_ENFORCED = "GLOBAL_HOST_CLAIM_NOT_ENFORCED"
CLEANUP_INDETERMINATE_UNKNOWN = "CLEANUP_INDETERMINATE_UNKNOWN"
STAGE1A_NOT_PASSED = "STAGE1A_NOT_PASSED"
NO_LIVE_GO = "NO_LIVE_GO"
NO_RETRY = "NO_RETRY"
STOP = "STOP_NO_SLOT_RELEASE"
LEDGER_FILE = "stage1a-once.json"
GLOBAL_ONE_TEST_PER_UID_FOREVER = "GLOBAL_ONE_TEST_PER_UID_FOREVER"
_MARKER = ".stage1a-ledger-v1"
_MARKER_BYTES = b"stage1a-ledger-v1\n"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_UNIT = re.compile(r"^[A-Za-z0-9_.@:-]+\.service$")


def is_valid_operation_id(value: object) -> bool:
    """The canonical Stage 1A operation identity syntax."""
    return isinstance(value, str) and _ID.fullmatch(value) is not None


class ContractBlocked(RuntimeError):
    """Untrusted, ambiguous, or incomplete state; no live operation permitted."""


@dataclass(frozen=True)
class OperationIdentity:
    operation_id: str
    unit_name: str
    uid: int

    def __post_init__(self) -> None:
        if not is_valid_operation_id(self.operation_id):
            raise ContractBlocked("invalid operation_id")
        if not isinstance(self.unit_name, str) or not _UNIT.fullmatch(self.unit_name):
            raise ContractBlocked("invalid unit_name")
        if isinstance(self.uid, bool) or not isinstance(self.uid, int) or self.uid < 0:
            raise ContractBlocked("invalid uid")


class GlobalOperationLedger:
    """One irreversible claim per UID within the operator-pinned canonical root.

    Root is an operator supplied, pre-existing private directory. Bootstrap is an
    explicit test-only operation. Missing marker, partial claim, crash, retry, or
    any read/close/sync error blocks. The claim is never deleted or recycled.
    A changed canonical_root configuration is outside this guarantee.
    """

    def __init__(self, root: Path, uid: int, *, canonical_root: Path):
        self.root = Path(root)
        canonical_root = Path(canonical_root)
        self.uid = uid
        if (not self.root.is_absolute() or len(self.root.parts) < 2 or ".." in self.root.parts
                or not canonical_root.is_absolute() or len(canonical_root.parts) < 2
                or ".." in canonical_root.parts or self.root != canonical_root):
            raise ContractBlocked("ledger root must match pinned canonical root")
        if isinstance(uid, bool) or not isinstance(uid, int) or uid != os.getuid():
            raise ContractBlocked("ledger UID must match current user")

    def _open_dir(self) -> int:
        fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        try:
            meta = os.fstat(fd)
            if meta.st_uid != 0 or meta.st_mode & 0o022:
                raise ContractBlocked("ledger ancestor owner or mode invalid")
            for part in self.root.parts[1:]:
                nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                previous = fd
                fd = nxt
                os.close(previous)
                meta = os.fstat(fd)
                # Root-owned sticky shared ancestors (for example /tmp) are
                # safe with O_NOFOLLOW. Other writable ancestors can redirect
                # the path between opens and must never anchor a claim.
                shared_sticky = (meta.st_uid == 0 and meta.st_mode & stat.S_ISVTX
                                 and meta.st_mode & stat.S_IWOTH)
                if (meta.st_uid not in (0, self.uid) or
                        (meta.st_mode & 0o022 and not shared_sticky)):
                    raise ContractBlocked("ledger ancestor owner or mode invalid")
            if meta.st_uid != self.uid or meta.st_mode & 0o077:
                raise ContractBlocked("ledger owner or mode invalid")
            return fd
        except BaseException:
            os.close(fd)
            raise

    @staticmethod
    def _read_file(dirfd: int, name: str) -> bytes:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dirfd)
        try:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077 or meta.st_size > 4096:
                raise ContractBlocked("ledger file owner, mode, type or size invalid")
            data = os.read(fd, 4097)
            if len(data) != meta.st_size:
                raise ContractBlocked("ledger file changed while reading")
            return data
        finally:
            os.close(fd)

    def _checked_dir(self) -> int:
        fd = self._open_dir()
        try:
            try:
                marker = self._read_file(fd, _MARKER)
            except FileNotFoundError as exc:
                raise ContractBlocked("ledger marker absent") from exc
            if marker != _MARKER_BYTES:
                raise ContractBlocked("ledger marker invalid")
            return fd
        except BaseException:
            os.close(fd)
            raise

    def bootstrap_for_mock_test(self) -> None:
        """Explicit setup for isolated tmp_path tests only; never called by claim."""
        fd = self._open_dir()
        try:
            marker = os.open(_MARKER, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            try:
                if os.write(marker, _MARKER_BYTES) != len(_MARKER_BYTES):
                    raise ContractBlocked("partial marker write")
                os.fsync(marker)
            finally:
                os.close(marker)
            os.fsync(fd)
        finally:
            os.close(fd)

    def inspect(self) -> Mapping[str, object]:
        fd = self._checked_dir()
        try:
            try:
                raw = self._read_file(fd, LEDGER_FILE)
            except FileNotFoundError as exc:
                raise ContractBlocked("ledger claim absent; no attempt is proven") from exc
            try:
                record = json.loads(raw)
            except (ValueError, UnicodeDecodeError) as exc:
                raise ContractBlocked("ledger claim corrupt or partial") from exc
            if not isinstance(record, dict) or set(record) != {"version", "operation_id", "unit_name", "uid", "state"}:
                raise ContractBlocked("ledger schema invalid")
            identity = OperationIdentity(record["operation_id"], record["unit_name"], record["uid"])
            if (type(record["version"]) is not int or record["version"] != 1
                    or record["state"] != "CLAIMED_NO_RETRY" or identity.uid != self.uid):
                raise ContractBlocked("ledger identity or state invalid")
            return record
        finally:
            os.close(fd)

    def claim_once_for_mock_test(self, identity: OperationIdentity) -> None:
        if identity.uid != self.uid:
            raise ContractBlocked("UID mismatch")
        fd = self._checked_dir()
        try:
            payload = (json.dumps({"version": 1, "operation_id": identity.operation_id,
                                   "unit_name": identity.unit_name, "uid": identity.uid,
                                   "state": "CLAIMED_NO_RETRY"}, sort_keys=True) + "\n").encode()
            try:
                claimfd = os.open(LEDGER_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            except FileExistsError as exc:
                raise ContractBlocked(GLOBAL_ONE_TEST_PER_UID_FOREVER) from exc
            try:
                if os.write(claimfd, payload) != len(payload):
                    raise ContractBlocked("partial ledger write")
                os.fsync(claimfd)
            finally:
                os.close(claimfd)
            os.fsync(fd)
        finally:
            os.close(fd)


@dataclass(frozen=True)
class HostBarrierSnapshot:
    identity: OperationIdentity
    preflight: Stage1APreflightSnapshot
    limits: Stage1AUnitLimitSnapshot
    ownership: UnitOwnershipLock
    initial_populated: Optional[int]
    dbus_subscribed: bool
    dbus_match_installed: bool
    dbus_ready: bool
    observed_unit_count: int
    control_group_v2: bool
    pre_stop_ownership: UnitOwnershipLock


def validate_before_stop(snapshot: HostBarrierSnapshot) -> None:
    """Pure validation of all start/stop barriers; raises on any ambiguity."""
    p, lock, identity = snapshot.preflight, snapshot.ownership, snapshot.identity
    if (p.preflight_error or p.systemd_user_state != "running" or p.cgroup_fs_type != "cgroup2fs"
            or not {"memory", "pids"}.issubset(p.delegated_controllers)
            or p.target_unit_load_state != "not-found" or p.conflicting_units
            or p.user_bus_socket_present is not True or snapshot.observed_unit_count != 1
            or snapshot.control_group_v2 is not True):
        raise ContractBlocked("preflight or collision barrier failed")
    if (snapshot.pre_stop_ownership != lock or lock.unit_name != identity.unit_name or lock.uid != identity.uid
            or not lock.invocation_id or not validate_strict_cgroup_control_group(lock.control_group, identity.uid)
            or any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
                   for value in (lock.leader_pid, lock.leader_pgid, lock.leader_session_id))
            or lock.leader_start_time_ticks <= 0 or snapshot.initial_populated != 1):
        raise ContractBlocked("unit ownership or first populated barrier failed")
    if verify_unit_limits_against_profile(snapshot.limits, Stage1AResourceProfile()):
        raise ContractBlocked("immutable limit drift")
    if not (snapshot.dbus_subscribed is True and snapshot.dbus_match_installed is True and snapshot.dbus_ready is True):
        raise ContractBlocked("D-Bus Subscribe/AddMatch/READY barrier failed")


@dataclass(frozen=True)
class CompletionSnapshot:
    elapsed_seconds: float
    populated_zero: bool
    job_removed_done: bool
    terminal_inactive_dead_success: bool
    invocation_id_before: str
    invocation_id_after: str
    leader_absent: bool
    channel_error: Optional[str] = None


def validate_completion(snapshot: CompletionSnapshot, lock: UnitOwnershipLock) -> None:
    """Pure 6.0 s conjunctive gate; GC, EOF and timeout always block."""
    if (snapshot.channel_error is not None or not isinstance(snapshot.elapsed_seconds, (int, float))
            or isinstance(snapshot.elapsed_seconds, bool) or not math.isfinite(snapshot.elapsed_seconds)
            or not 0 <= snapshot.elapsed_seconds <= 6.0 or snapshot.populated_zero is not True
            or snapshot.job_removed_done is not True or snapshot.terminal_inactive_dead_success is not True
            or snapshot.invocation_id_before != lock.invocation_id
            or snapshot.invocation_id_after != lock.invocation_id or snapshot.leader_absent is not True):
        raise ContractBlocked(STOP)


class FutureLiveHostBackend(Protocol):
    """Design-only interface. No implementation or live entry point is supplied."""

    def read_preflight(self, identity: OperationIdentity) -> Stage1APreflightSnapshot: ...
    def read_identity_and_limits(self, identity: OperationIdentity) -> HostBarrierSnapshot: ...
    def subscribe_add_match_ready(self, identity: OperationIdentity) -> bool: ...
    def stop_unit_once(self, lock: UnitOwnershipLock) -> object: ...
    def observe_six_seconds(self, lock: UnitOwnershipLock) -> CompletionSnapshot: ...
    def close(self) -> None: ...


REQUIRED_ARTIFACTS = frozenset({
    "preflight_summary.txt", "ownership_lock.env", "cgroup_events_initial.txt",
    "cgroup_events_post.txt", "dbus_events.jsonl", "observer_report.json",
})


@dataclass(frozen=True)
class EvidenceManifest:
    identity: OperationIdentity
    invocation_id: str
    evidence_class: str
    artifacts_sha256: Mapping[str, str]
    write_complete: bool
    close_complete: bool


def validate_evidence_manifest(manifest: EvidenceManifest, artifacts: Mapping[str, bytes],
                               lock: UnitOwnershipLock, claim: Mapping[str, object],
                               expected_identity: OperationIdentity) -> None:
    """Pure integrity check. Mock evidence can never certify a real-host PASS."""
    if (not isinstance(claim, Mapping)
            or manifest.evidence_class != MOCK_ONLY or manifest.identity != expected_identity
            or set(claim) != {"version", "operation_id", "unit_name", "uid", "state"}
            or type(claim.get("version")) is not int or type(claim.get("uid")) is not int
            or claim != {"version": 1, "operation_id": expected_identity.operation_id,
                         "unit_name": expected_identity.unit_name, "uid": expected_identity.uid,
                         "state": "CLAIMED_NO_RETRY"}
            or manifest.identity.unit_name != lock.unit_name
            or manifest.identity.uid != lock.uid or manifest.invocation_id != lock.invocation_id
            or manifest.write_complete is not True or manifest.close_complete is not True
            or not REQUIRED_ARTIFACTS.issubset(manifest.artifacts_sha256)
            or set(manifest.artifacts_sha256) != set(artifacts)):
        raise ContractBlocked(STOP)
    for name, expected in manifest.artifacts_sha256.items():
        if (not isinstance(name, str) or name in (".", "..")
                or not re.fullmatch(r"[A-Za-z0-9_.-]+", name)
                or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected)
                or not isinstance(artifacts[name], bytes) or len(artifacts[name]) == 0
                or hashlib.sha256(artifacts[name]).hexdigest() != expected):
            raise ContractBlocked(STOP)
    try:
        ownership_lines = artifacts["ownership_lock.env"].decode("utf-8").splitlines()
        ownership = dict(line.split("=", 1) for line in ownership_lines)
    except (KeyError, UnicodeDecodeError, ValueError) as exc:
        raise ContractBlocked(STOP) from exc
    if len(ownership_lines) != len(ownership) or any(line.count("=") != 1 for line in ownership_lines):
        raise ContractBlocked(STOP)
    expected_fields = {"EVIDENCE_CLASS": MOCK_ONLY, "OPERATION_ID": expected_identity.operation_id,
                       "UNIT_NAME": expected_identity.unit_name, "UID": str(expected_identity.uid),
                       "INVOCATION_ID": lock.invocation_id, "CONTROL_GROUP": lock.control_group,
                       "LEADER_PID": str(lock.leader_pid), "LEADER_PGID": str(lock.leader_pgid),
                       "LEADER_SID": str(lock.leader_session_id),
                       "LEADER_STARTTIME_TICKS": str(lock.leader_start_time_ticks)}
    if any(ownership.get(key) != value for key, value in expected_fields.items()):
        raise ContractBlocked(STOP)


@dataclass(frozen=True)
class HistoricalAttemptRecord:
    """Immutable documentary record of a consumed real-host Stage 1A attempt."""

    attempt_date: str
    payload: str
    cleanup_verdict: str
    stage1a_status: str
    attempt_consumed: bool
    host_claim_proven: bool
    source_ref: str


CANONICAL_HISTORICAL_ATTEMPT_2026_11_19 = HistoricalAttemptRecord(
    attempt_date="2026-11-19",
    payload="/bin/sleep 20",
    cleanup_verdict=CLEANUP_INDETERMINATE_UNKNOWN,
    stage1a_status=STAGE1A_NOT_PASSED,
    attempt_consumed=True,
    host_claim_proven=False,
    source_ref="Issue #219",
)


@dataclass(frozen=True)
class MockReadinessVerdict:
    """Pure mock-only verdict that can never elevate to LIVE_READY or LIVE_GO."""

    mock_ledger_status: str
    historical_attempt_status: str
    host_claim_status: str
    stage1a_status: str
    cleanup_status: str
    live_go: bool
    retry_allowed: bool
    verdict_tokens: tuple[str, ...]


def evaluate_mock_ledger_with_historical_barrier(
    mock_ledger_valid: bool,
    historical_attempt: Optional[HistoricalAttemptRecord] = None,
    *,
    directory_setup_reported: bool = False,
    marker_present: bool = False,
    claim_present: bool = False,
) -> MockReadinessVerdict:
    """Pure safety barrier separating mock ledger validity from real-host readiness.

    Omitting historical_attempt, passing a healthy mock ledger, or reporting
    host directory setup can NEVER yield live_go=True, retry_allowed=True, or
    STAGE1A_PASS. Never wired to any real-host execution path.
    """
    for flag_name, flag_val in (
        ("mock_ledger_valid", mock_ledger_valid),
        ("directory_setup_reported", directory_setup_reported),
        ("marker_present", marker_present),
        ("claim_present", claim_present),
    ):
        if type(flag_val) is not bool:
            raise ContractBlocked(f"{flag_name} must be bool")
    if historical_attempt is not None and not isinstance(historical_attempt, HistoricalAttemptRecord):
        raise ContractBlocked("historical_attempt must be HistoricalAttemptRecord or None")

    mock_status = MOCK_LEDGER_VALID if mock_ledger_valid else MOCK_LEDGER_INVALID
    if historical_attempt is not None and historical_attempt.attempt_consumed is True:
        hist_status = HISTORICAL_ATTEMPT_CONSUMED
    else:
        # Omitting or ignoring the historical record fails closed as UNKNOWN, never unused.
        hist_status = HISTORICAL_ATTEMPT_UNKNOWN

    return MockReadinessVerdict(
        mock_ledger_status=mock_status,
        historical_attempt_status=hist_status,
        host_claim_status=GLOBAL_HOST_CLAIM_NOT_ENFORCED,
        stage1a_status=STAGE1A_NOT_PASSED,
        cleanup_status=CLEANUP_INDETERMINATE_UNKNOWN,
        live_go=False,
        retry_allowed=False,
        verdict_tokens=(
            MOCK_ONLY,
            mock_status,
            hist_status,
            GLOBAL_HOST_CLAIM_NOT_ENFORCED,
            CLEANUP_INDETERMINATE_UNKNOWN,
            STAGE1A_NOT_PASSED,
            NO_LIVE_GO,
            NO_RETRY,
        ),
    )
