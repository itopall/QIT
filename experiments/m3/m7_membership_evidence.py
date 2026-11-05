"""M7-a synthetic process identity and cgroup membership evidence (M7A-T4).

Evaluates caller-supplied texts against explicitly stated expected values:

- a ``/proc/<pid>/stat`` text: PID (field 1), ``comm`` (field 2) and
  ``starttime`` (field 22, clock ticks since boot; DEC-0025 §6.2
  ``worker_starttime_ticks``, N-06);
- a ``cgroup.procs`` text: one PID per line (DEC-0025 L-6 membership check);
- optionally a ``/proc/<pid>/cgroup`` text, checked by the P-5 verifier
  (``m7_cgroup_path_verifier``) against an expected cgroup path (N-07).

Accepted ``stat`` format (applied strictly, nothing is repaired):
``<pid> (<comm>) <state> <field 4> ... <field N>``, optionally terminated by a
single ``\\n``. The PID is ``1..PID_MAX_LIMIT`` in plain ASCII decimal without
leading zeros. ``comm`` is everything between the first ``(`` and the *last*
``)``; it may contain blanks and parentheses, because no field after it can
contain ``)``. ``comm`` is at most ``MAX_COMM_BYTES`` UTF-8 bytes and contains
no control, format, separator or surrogate code point (so no newline). The
state is one Linux state letter; every later field is an ASCII decimal integer
(sign allowed, no leading zeros) separated by exactly one blank. Between
``MIN_STAT_FIELDS`` and ``MAX_STAT_FIELDS`` fields are required. ``starttime``
must be in ``0..2**64-1``.

Accepted ``cgroup.procs`` format: one or more lines, each a PID as above and
each terminated by ``\\n``. An empty text lists no member and is insufficient
evidence. An unterminated last line may be a truncated read and is rejected.
A repeated PID is rejected as invalid evidence: cgroup v2 can list a PID twice
when the process moved out and back, or the PID was recycled, during the read,
so the list is not a consistent snapshot.

Outcome (``MembershipEvidenceResult.status``), first matching rule wins:
``INVALID_EVIDENCE`` (a component is present but malformed),
``INSUFFICIENT_EVIDENCE`` (a required component is missing or empty),
``MISMATCH`` (all components valid, but a comparison fails),
``VERIFIED_SYNTHETIC`` (every required check passed).

SCOPE AND LIMITS:
- This module is pure parsing and comparison. It opens no file, reads no PID,
  makes no system call, and creates, signals, moves or writes nothing.
- ``VERIFIED_SYNTHETIC`` means only that the supplied texts are consistent
  with each other and with the expected values. It is NOT proof of real
  process identity, of protection against PID reuse, of an atomic snapshot,
  of real kernel cgroup membership, of the texts' origin, of which cgroup the
  ``cgroup.procs`` text belongs to, of cgroup namespace root mapping, or of
  durable execution identity binding (DEC-0025 DB-09, DB-10). Every result
  carries ``identity_binding == "NOT_ESTABLISHED"`` and
  ``kernel_membership == "UNVERIFIED"``.
- ``comm`` and the process state are parsed and recorded but are never
  identity or acceptance conditions.
- ``MembershipEvidenceResult`` is an unsigned observation record. Any code can
  construct one; it must not be used alone as an authorization token.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import re
from typing import Any, Optional
import unicodedata

from experiments.m3.m7_cgroup_path_verifier import (
    CgroupEvidenceUnavailableError,
    CgroupPathMismatchError,
    InvalidCgroupPathRequestError,
    parse_proc_cgroup,
    verify_exact_cgroup_path,
)
from experiments.m3.m7_errors import M7SecurityError

EVIDENCE_CLASS: str = "SYNTHETIC_MEMBERSHIP_TEXT_CONSISTENCY"
IDENTITY_BINDING_NOT_ESTABLISHED: str = "NOT_ESTABLISHED"
KERNEL_MEMBERSHIP_UNVERIFIED: str = "UNVERIFIED"

STATUS_VERIFIED_SYNTHETIC: str = "VERIFIED_SYNTHETIC"
STATUS_MISMATCH: str = "MISMATCH"
STATUS_INVALID_EVIDENCE: str = "INVALID_EVIDENCE"
STATUS_INSUFFICIENT_EVIDENCE: str = "INSUFFICIENT_EVIDENCE"
STATUSES: frozenset[str] = frozenset(
    {STATUS_VERIFIED_SYNTHETIC, STATUS_MISMATCH, STATUS_INVALID_EVIDENCE, STATUS_INSUFFICIENT_EVIDENCE}
)

# Per-check outcomes.
PASS: str = "PASS"
FAIL: str = "FAIL"
INVALID: str = "INVALID"
MISSING: str = "MISSING"
NOT_EVALUATED: str = "NOT_EVALUATED"
NOT_REQUESTED: str = "NOT_REQUESTED"
OUTCOMES: frozenset[str] = frozenset({PASS, FAIL, INVALID, MISSING, NOT_EVALUATED, NOT_REQUESTED})

CHECK_STAT_FORMAT: str = "proc_stat_format"
CHECK_PROCS_FORMAT: str = "cgroup_procs_format"
CHECK_CGROUP_FORMAT: str = "proc_cgroup_format"
CHECK_PID: str = "pid_match"
CHECK_STARTTIME: str = "starttime_match"
CHECK_MEMBERSHIP: str = "pid_in_cgroup_procs"
CHECK_CGROUP_PATH: str = "cgroup_path_match"
CHECK_NAMES: tuple[str, ...] = (
    CHECK_STAT_FORMAT,
    CHECK_PROCS_FORMAT,
    CHECK_CGROUP_FORMAT,
    CHECK_PID,
    CHECK_STARTTIME,
    CHECK_MEMBERSHIP,
    CHECK_CGROUP_PATH,
)
# Checks that can never be NOT_REQUESTED.
_ALWAYS_REQUIRED: frozenset[str] = frozenset(
    {CHECK_STAT_FORMAT, CHECK_PROCS_FORMAT, CHECK_PID, CHECK_STARTTIME, CHECK_MEMBERSHIP}
)

# Linux PID_MAX_LIMIT on 64-bit (2**22); PID 0 is never a process.
PID_MAX_LIMIT: int = 1 << 22
# starttime is an unsigned long long.
STARTTIME_LIMIT: int = 1 << 64
# TASK_COMM_LEN is 16, but workqueue workers report up to 64 bytes in field 2.
MAX_COMM_BYTES: int = 64
# 52 fields since Linux 3.5 (the reference host emits 52); headroom for growth.
MIN_STAT_FIELDS: int = 52
MAX_STAT_FIELDS: int = 64
MAX_PROC_STAT_CHARS: int = 4096
MAX_CGROUP_PROCS_CHARS: int = 1 << 20

_STARTTIME_INDEX: int = 22
_PID = r"[1-9][0-9]{0,6}"
_STAT_HEAD = re.compile(rf"({_PID}) \(", re.ASCII)
_STAT_INT = r"(?:0|-?[1-9][0-9]{0,19})"
_STAT_TAIL = re.compile(
    rf"[RSDZTtWXxKPI](?: {_STAT_INT}){{{MIN_STAT_FIELDS - 3},{MAX_STAT_FIELDS - 3}}}", re.ASCII
)
_PROCS_LINE = re.compile(_PID, re.ASCII)
_FORBIDDEN_CATEGORIES: frozenset[str] = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})


class MembershipEvidenceError(M7SecurityError):
    """Base class for M7A-T4 membership evidence errors (never raised directly)."""


class InvalidMembershipRequestError(MembershipEvidenceError):
    """The caller-supplied expected values are invalid."""


class MembershipEvidenceInvalidError(MembershipEvidenceError):
    """An evidence component is present but malformed or ambiguous."""


class MembershipEvidenceInsufficientError(MembershipEvidenceError):
    """An evidence component is missing or empty."""


def _is_valid_pid(value: object) -> bool:
    return type(value) is int and 0 < value <= PID_MAX_LIMIT


def _is_valid_starttime(value: object) -> bool:
    return type(value) is int and 0 <= value < STARTTIME_LIMIT


def _comm_violation(comm: object) -> Optional[str]:
    if type(comm) is not str:
        return "not text"
    if len(comm) > MAX_COMM_BYTES:
        return "exceeds size limit"
    for char in comm:
        if unicodedata.category(char) in _FORBIDDEN_CATEGORIES:
            return "contains a control or invalid character"
    if len(comm.encode("utf-8")) > MAX_COMM_BYTES:
        return "exceeds size limit"
    return None


@dataclass(frozen=True)
class ProcStatRecord:
    """Strictly parsed identity fields of one ``/proc/<pid>/stat`` text."""

    pid: int
    comm: str
    state: str
    starttime_ticks: int
    field_count: int

    def __post_init__(self) -> None:
        if not _is_valid_pid(self.pid):
            raise MembershipEvidenceInvalidError("malformed stat field: pid")
        violation = _comm_violation(self.comm)
        if violation is not None:
            raise MembershipEvidenceInvalidError(f"malformed stat field: comm ({violation})")
        if type(self.state) is not str or len(self.state) != 1 or self.state not in "RSDZTtWXxKPI":
            raise MembershipEvidenceInvalidError("malformed stat field: state")
        if not _is_valid_starttime(self.starttime_ticks):
            raise MembershipEvidenceInvalidError("malformed stat field: starttime")
        if type(self.field_count) is not int or not MIN_STAT_FIELDS <= self.field_count <= MAX_STAT_FIELDS:
            raise MembershipEvidenceInvalidError("malformed stat field count")


def parse_proc_stat(text: object) -> ProcStatRecord:
    """Parse PID, ``comm``, state and ``starttime`` from a ``/proc/<pid>/stat`` text.

    Raises ``MembershipEvidenceInsufficientError`` for an empty text and
    ``MembershipEvidenceInvalidError`` for non-text or oversized input, or any
    deviation from the format in the module docstring.
    """
    if type(text) is not str:
        raise MembershipEvidenceInvalidError("stat evidence is not text")
    if not text:
        raise MembershipEvidenceInsufficientError("stat evidence is empty")
    if len(text) > MAX_PROC_STAT_CHARS:
        raise MembershipEvidenceInvalidError("stat evidence exceeds size limit")

    body = text[:-1] if text.endswith("\n") else text
    head = _STAT_HEAD.match(body)
    if head is None:
        raise MembershipEvidenceInvalidError("malformed stat field: pid")
    close = body.rfind(")")
    if close < head.end():
        raise MembershipEvidenceInvalidError("malformed stat field: comm")
    comm = body[head.end():close]
    rest = body[close + 1:]
    if not rest.startswith(" ") or _STAT_TAIL.fullmatch(rest[1:]) is None:
        raise MembershipEvidenceInvalidError("malformed or missing stat fields")

    tail = rest[1:].split(" ")
    starttime = int(tail[_STARTTIME_INDEX - 3], 10)
    if not _is_valid_starttime(starttime):
        raise MembershipEvidenceInvalidError("malformed stat field: starttime")
    pid = int(head.group(1), 10)
    if not _is_valid_pid(pid):
        raise MembershipEvidenceInvalidError("malformed stat field: pid")

    return ProcStatRecord(
        pid=pid, comm=comm, state=tail[0], starttime_ticks=starttime, field_count=len(tail) + 2
    )


def parse_cgroup_procs(text: object) -> tuple[int, ...]:
    """Parse a ``cgroup.procs`` text into its PIDs, in listed order.

    Raises ``MembershipEvidenceInsufficientError`` for an empty text and
    ``MembershipEvidenceInvalidError`` for non-text or oversized input, an
    unterminated last line, a blank, signed, zero, padded or out-of-range
    line, or a repeated PID.
    """
    if type(text) is not str:
        raise MembershipEvidenceInvalidError("member list evidence is not text")
    if not text:
        raise MembershipEvidenceInsufficientError("member list evidence is empty")
    if len(text) > MAX_CGROUP_PROCS_CHARS:
        raise MembershipEvidenceInvalidError("member list evidence exceeds size limit")
    if not text.endswith("\n"):
        raise MembershipEvidenceInvalidError("member list evidence is unterminated")

    pids: list[int] = []
    seen: set[int] = set()
    for line in text[:-1].split("\n"):
        if _PROCS_LINE.fullmatch(line) is None:
            raise MembershipEvidenceInvalidError("malformed member list line")
        pid = int(line, 10)
        if not _is_valid_pid(pid):
            raise MembershipEvidenceInvalidError("malformed member list line")
        if pid in seen:
            raise MembershipEvidenceInvalidError("repeated PID in member list")
        seen.add(pid)
        pids.append(pid)
    return tuple(pids)


@dataclass(frozen=True)
class ExpectedMembership:
    """Caller-stated expected identity values; validated on construction."""

    pid: int
    starttime_ticks: int
    cgroup_path: Optional[str] = None

    def __post_init__(self) -> None:
        _validate_expected(self)


def _validate_expected(expected: ExpectedMembership) -> None:
    if not _is_valid_pid(expected.pid):
        raise InvalidMembershipRequestError("invalid expected PID")
    if not _is_valid_starttime(expected.starttime_ticks):
        raise InvalidMembershipRequestError("invalid expected starttime")
    if expected.cgroup_path is not None:
        # The P-5 verifier validates the expected path first; a valid path
        # trivially matches itself.
        try:
            verify_exact_cgroup_path(expected.cgroup_path, expected.cgroup_path)
        except InvalidCgroupPathRequestError:
            raise InvalidMembershipRequestError("invalid expected cgroup path") from None


@dataclass(frozen=True)
class SyntheticMembershipSnapshot:
    """Caller-supplied evidence texts. ``None`` marks a missing component.

    Not validated on construction, so that malformed snapshots can be
    represented and evaluated.
    """

    proc_stat_text: object = None
    cgroup_procs_text: object = None
    proc_cgroup_text: object = None


def _derive_status(checks: tuple[tuple[str, str], ...]) -> str:
    outcomes = [outcome for _, outcome in checks]
    if INVALID in outcomes:
        return STATUS_INVALID_EVIDENCE
    if MISSING in outcomes:
        return STATUS_INSUFFICIENT_EVIDENCE
    if FAIL in outcomes:
        return STATUS_MISMATCH
    if all(outcome in (PASS, NOT_REQUESTED) for outcome in outcomes):
        return STATUS_VERIFIED_SYNTHETIC
    return STATUS_INSUFFICIENT_EVIDENCE


@dataclass(frozen=True)
class MembershipEvidenceResult:
    """Immutable outcome of one synthetic membership evidence evaluation.

    Observation only: it is unsigned, binds no process identity
    (``identity_binding == "NOT_ESTABLISHED"``), proves no kernel membership
    (``kernel_membership == "UNVERIFIED"``) and must not be used alone to
    authorize any action. ``status`` must agree with ``checks``.
    """

    status: str
    checks: tuple[tuple[str, str], ...]
    expected_pid: int
    expected_starttime_ticks: int
    expected_cgroup_path: Optional[str] = None
    evidence_class: str = EVIDENCE_CLASS
    identity_binding: str = IDENTITY_BINDING_NOT_ESTABLISHED
    kernel_membership: str = KERNEL_MEMBERSHIP_UNVERIFIED

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise MembershipEvidenceInvalidError("unknown status")
        if (
            type(self.checks) is not tuple
            or tuple(name for name, _ in self.checks) != CHECK_NAMES
            or not all(type(outcome) is str and outcome in OUTCOMES for _, outcome in self.checks)
        ):
            raise MembershipEvidenceInvalidError("malformed check list")
        for name, outcome in self.checks:
            if name in _ALWAYS_REQUIRED and outcome == NOT_REQUESTED:
                raise MembershipEvidenceInvalidError("required check marked as not requested")
        if _derive_status(self.checks) != self.status:
            raise MembershipEvidenceInvalidError("status does not agree with checks")
        if not _is_valid_pid(self.expected_pid) or not _is_valid_starttime(self.expected_starttime_ticks):
            raise MembershipEvidenceInvalidError("malformed expected values")
        cgroup_requested = dict(self.checks)[CHECK_CGROUP_PATH] != NOT_REQUESTED
        if cgroup_requested != (self.expected_cgroup_path is not None):
            raise MembershipEvidenceInvalidError("cgroup path check does not agree with expected values")
        if self.evidence_class != EVIDENCE_CLASS:
            raise MembershipEvidenceInvalidError("unexpected evidence class")
        if self.identity_binding != IDENTITY_BINDING_NOT_ESTABLISHED:
            raise MembershipEvidenceInvalidError("identity binding cannot be claimed here")
        if self.kernel_membership != KERNEL_MEMBERSHIP_UNVERIFIED:
            raise MembershipEvidenceInvalidError("kernel membership cannot be claimed here")

    @property
    def verified_synthetic(self) -> bool:
        return self.status == STATUS_VERIFIED_SYNTHETIC


def _parse_component(parser: Callable[[object], Any], text: object) -> tuple[str, Any]:
    """Map one component parse to ``(outcome, value)``; ``value`` is ``None`` unless PASS."""
    if text is None:
        return MISSING, None
    try:
        return PASS, parser(text)
    except MembershipEvidenceInsufficientError:
        return MISSING, None
    except MembershipEvidenceInvalidError:
        return INVALID, None
    except CgroupEvidenceUnavailableError:
        return INVALID, None


def _compare(ok: bool, *inputs: str) -> str:
    if all(outcome == PASS for outcome in inputs):
        return PASS if ok else FAIL
    return NOT_EVALUATED


def evaluate_membership_evidence(snapshot: object, expected: object) -> MembershipEvidenceResult:
    """Evaluate ``snapshot`` against ``expected`` and return a result record.

    ``expected`` must be an ``ExpectedMembership``; invalid expected values
    raise ``InvalidMembershipRequestError`` before any evidence is examined.
    Evidence problems never raise: a missing snapshot is
    ``INSUFFICIENT_EVIDENCE`` and an object that is not a
    ``SyntheticMembershipSnapshot`` is ``INVALID_EVIDENCE``. The cgroup path
    checks run only when ``expected.cgroup_path`` is set; then the
    ``/proc/<pid>/cgroup`` text is required.
    """
    if type(expected) is not ExpectedMembership:
        raise InvalidMembershipRequestError("expected values are not an ExpectedMembership")
    # Re-validate: a frozen dataclass can still be altered through object.__setattr__.
    _validate_expected(expected)
    cgroup_requested = expected.cgroup_path is not None

    def result(outcomes: dict[str, str]) -> MembershipEvidenceResult:
        checks = tuple((name, outcomes[name]) for name in CHECK_NAMES)
        return MembershipEvidenceResult(
            status=_derive_status(checks),
            checks=checks,
            expected_pid=expected.pid,
            expected_starttime_ticks=expected.starttime_ticks,
            expected_cgroup_path=expected.cgroup_path,
        )

    def uniform(format_outcome: str) -> MembershipEvidenceResult:
        outcomes = {name: NOT_EVALUATED for name in CHECK_NAMES}
        outcomes[CHECK_STAT_FORMAT] = outcomes[CHECK_PROCS_FORMAT] = format_outcome
        if cgroup_requested:
            outcomes[CHECK_CGROUP_FORMAT] = format_outcome
        else:
            outcomes[CHECK_CGROUP_FORMAT] = outcomes[CHECK_CGROUP_PATH] = NOT_REQUESTED
        return result(outcomes)

    if snapshot is None:
        return uniform(MISSING)
    if type(snapshot) is not SyntheticMembershipSnapshot:
        return uniform(INVALID)

    stat_outcome, stat = _parse_component(parse_proc_stat, snapshot.proc_stat_text)
    procs_outcome, procs = _parse_component(parse_cgroup_procs, snapshot.cgroup_procs_text)
    outcomes = {
        CHECK_STAT_FORMAT: stat_outcome,
        CHECK_PROCS_FORMAT: procs_outcome,
        CHECK_PID: _compare(stat is not None and stat.pid == expected.pid, stat_outcome),
        CHECK_STARTTIME: _compare(
            stat is not None and stat.starttime_ticks == expected.starttime_ticks, stat_outcome
        ),
        CHECK_MEMBERSHIP: _compare(procs is not None and expected.pid in procs, procs_outcome),
    }

    if not cgroup_requested:
        outcomes[CHECK_CGROUP_FORMAT] = outcomes[CHECK_CGROUP_PATH] = NOT_REQUESTED
        return result(outcomes)

    cgroup_outcome, observed_path = _parse_component(parse_proc_cgroup, snapshot.proc_cgroup_text)
    outcomes[CHECK_CGROUP_FORMAT] = cgroup_outcome
    path_outcome = NOT_EVALUATED
    if cgroup_outcome == PASS:
        try:
            verify_exact_cgroup_path(observed_path, expected.cgroup_path)
            path_outcome = PASS
        except CgroupPathMismatchError:
            path_outcome = FAIL
    outcomes[CHECK_CGROUP_PATH] = path_outcome
    return result(outcomes)
