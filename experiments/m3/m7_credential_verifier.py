"""M7-a P-2 reduced-credential verifier (M7A-T1).

Parses the credential lines of a Linux ``/proc/<pid>/status`` document and
verifies the reduced worker state required at L-6 by DEC-0025 (§4.4 step 9,
§6.2 ``worker_uid``, O-08):

- all four ``Uid`` values (real, effective, saved, filesystem) equal the
  expected worker UID;
- all four ``Gid`` values equal the expected worker GID;
- ``Groups`` is empty;
- ``CapInh``, ``CapPrm``, ``CapEff`` and ``CapAmb`` are zero;
- ``NoNewPrivs`` is exactly 1.

``CapBnd`` is parsed and recorded but is not an acceptance condition.

SCOPE AND LIMITS:
- This module is pure parsing and comparison. It performs no privilege
  operation, starts or signals no process and writes nothing.
- A ``/proc/<pid>/status`` read is a point-in-time snapshot of whatever process
  currently holds that PID. It does NOT by itself bind the evidence to a
  specific process: PID reuse between launch and read, or between read and any
  later action, is not detected here. Process identity binding (pidfd,
  starttime, cgroup membership; DEC-0025 §6, L-6) is a separate component and
  is not implemented or claimed by this module. Every evidence record therefore
  carries ``identity_binding == "NOT_ESTABLISHED"``.
- Passing verification is not proof of separate-UID isolation (DEC-0025 A-12a,
  O-01/O-02/O-07 remain UNVERIFIED).
- ``VerifiedCredentialEvidence`` is an unsigned observation record. Any code
  can construct one, and frozen dataclasses only guard against accidental
  mutation. P-1..P-6 integration must not treat it alone as an authorization
  token or as kernel- or cryptographically-attested identity binding.
- The expected UID/GID must be non-root: ``0`` is rejected as an invalid
  request. No other UID/GID range policy is applied here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import re
from typing import Optional, Union

from experiments.m3.m7_errors import (
    CredentialMismatchError,
    EvidenceUnavailableError,
    InvalidCredentialRequestError,
)

EVIDENCE_CLASS: str = "PROC_STATUS_CREDENTIAL_SNAPSHOT"
IDENTITY_BINDING_NOT_ESTABLISHED: str = "NOT_ESTABLISHED"

# Upper bound on accepted status text; real documents are a few KiB.
MAX_STATUS_BYTES: int = 1 << 20

# uid_t/gid_t are 32-bit; (uid_t)-1 is the "no change" sentinel, never an identity.
_ID_LIMIT: int = (1 << 32) - 1
# Decimal digits of the largest accepted ID (4294967294); bounds input before int().
_MAX_ID_DIGITS: int = 10

UID_SLOTS: tuple[str, ...] = ("real", "effective", "saved", "filesystem")
CAPABILITY_FIELDS: tuple[str, ...] = ("CapInh", "CapPrm", "CapEff", "CapAmb", "CapBnd")
REQUIRED_FIELDS: frozenset[str] = frozenset(
    {"Uid", "Gid", "Groups", "NoNewPrivs", *CAPABILITY_FIELDS}
)

_KEY_LINE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*):(.*)", re.ASCII | re.DOTALL)
_ID = r"[0-9]{1,%d}" % _MAX_ID_DIGITS
_ID_QUAD_VALUE = re.compile(
    rf"[ \t]+({_ID})[ \t]+({_ID})[ \t]+({_ID})[ \t]+({_ID})[ \t]*", re.ASCII
)
# Every value field is separated from its key by at least one blank, as the
# kernel emits it. An empty Groups value is only blanks (possibly none).
_ID_TOKEN = re.compile(_ID, re.ASCII)
_GROUPS_EMPTY_VALUE = re.compile(r"[ \t]*", re.ASCII)
_GROUPS_VALUE = re.compile(rf"[ \t]+({_ID}(?:[ \t]+{_ID})*)[ \t]*", re.ASCII)
_CAP_VALUE = re.compile(r"[ \t]+([0-9a-f]{16})[ \t]*", re.ASCII)
_NO_NEW_PRIVS_VALUE = re.compile(r"[ \t]+([01])[ \t]*", re.ASCII)


def _is_valid_id(value: object) -> bool:
    return type(value) is int and 0 <= value < _ID_LIMIT


def _is_valid_expected_id(value: object) -> bool:
    return _is_valid_id(value) and value != 0


def _is_valid_cap(value: object) -> bool:
    return type(value) is int and 0 <= value < (1 << 64)


@dataclass(frozen=True)
class ProcStatusFields:
    """Strictly parsed credential fields of one ``/proc/<pid>/status`` document."""

    uid: tuple[int, int, int, int]
    gid: tuple[int, int, int, int]
    groups: tuple[int, ...]
    cap_inh: int
    cap_prm: int
    cap_eff: int
    cap_amb: int
    cap_bnd: int
    no_new_privs: int

    def __post_init__(self) -> None:
        for name in ("uid", "gid"):
            value = getattr(self, name)
            if type(value) is not tuple or len(value) != 4 or not all(map(_is_valid_id, value)):
                raise EvidenceUnavailableError(f"malformed credential field: {name}")
        if type(self.groups) is not tuple or not all(map(_is_valid_id, self.groups)):
            raise EvidenceUnavailableError("malformed credential field: groups")
        for name in ("cap_inh", "cap_prm", "cap_eff", "cap_amb", "cap_bnd"):
            if not _is_valid_cap(getattr(self, name)):
                raise EvidenceUnavailableError(f"malformed credential field: {name}")
        if type(self.no_new_privs) is not int or self.no_new_privs not in (0, 1):
            raise EvidenceUnavailableError("malformed credential field: no_new_privs")


@dataclass(frozen=True)
class VerifiedCredentialEvidence:
    """Immutable record of a successful reduced-credential verification.

    Observation only: it is unsigned, binds no process identity
    (``identity_binding == "NOT_ESTABLISHED"``) and must not be used alone to
    authorize any action.
    """

    expected_uid: int
    expected_gid: int
    uid: tuple[int, int, int, int]
    gid: tuple[int, int, int, int]
    groups: tuple[int, ...]
    cap_inh: int
    cap_prm: int
    cap_eff: int
    cap_amb: int
    cap_bnd: int
    no_new_privs: int
    evidence_class: str = EVIDENCE_CLASS
    identity_binding: str = IDENTITY_BINDING_NOT_ESTABLISHED


def _parse_id(token: str, field: str) -> int:
    if len(token) > _MAX_ID_DIGITS or _ID_TOKEN.fullmatch(token) is None:
        raise EvidenceUnavailableError(f"malformed credential field: {field}")
    try:
        value = int(token, 10)
    except ValueError:
        raise EvidenceUnavailableError(f"malformed credential field: {field}") from None
    if not _is_valid_id(value):
        raise EvidenceUnavailableError(f"malformed credential field: {field}")
    return value


def parse_proc_status(text: object) -> ProcStatusFields:
    """Parse the credential fields of a ``/proc/<pid>/status`` text.

    Fails closed with ``EvidenceUnavailableError`` on non-text or oversized
    input, a line without a ``Key:`` prefix, any duplicated key, a missing
    required field, or any required value outside the kernel's format.
    Non-credential lines (``Name``, ``State``, ...) are syntax-checked but
    otherwise ignored.
    """
    if not isinstance(text, str):
        raise EvidenceUnavailableError("status evidence is not text")
    if not text:
        raise EvidenceUnavailableError("status evidence is empty")
    if len(text) > MAX_STATUS_BYTES:
        raise EvidenceUnavailableError("status evidence exceeds size limit")

    raw: dict[str, str] = {}
    seen: set[str] = set()
    for line in text.split("\n"):
        if not line:
            continue
        match = _KEY_LINE.fullmatch(line)
        if match is None:
            raise EvidenceUnavailableError("malformed status line")
        key, value = match.group(1), match.group(2)
        if key in seen:
            # Only fixed field names may reach the message; arbitrary keys are omitted.
            if key in REQUIRED_FIELDS:
                raise EvidenceUnavailableError(f"duplicate status field: {key}")
            raise EvidenceUnavailableError("duplicate status field")
        seen.add(key)
        if key in REQUIRED_FIELDS:
            raw[key] = value

    missing = sorted(REQUIRED_FIELDS - raw.keys())
    if missing:
        raise EvidenceUnavailableError(f"missing status field(s): {', '.join(missing)}")

    ids: dict[str, tuple[int, int, int, int]] = {}
    for key in ("Uid", "Gid"):
        match = _ID_QUAD_VALUE.fullmatch(raw[key])
        if match is None:
            raise EvidenceUnavailableError(f"malformed status field: {key}")
        quad = tuple(_parse_id(token, key) for token in match.groups())
        ids[key] = quad  # type: ignore[assignment]

    groups: tuple[int, ...] = ()
    if _GROUPS_EMPTY_VALUE.fullmatch(raw["Groups"]) is None:
        match = _GROUPS_VALUE.fullmatch(raw["Groups"])
        if match is None:
            raise EvidenceUnavailableError("malformed status field: Groups")
        tokens = re.split(r"[ \t]+", match.group(1))
        groups = tuple(_parse_id(token, "Groups") for token in tokens)

    caps: dict[str, int] = {}
    for key in CAPABILITY_FIELDS:
        match = _CAP_VALUE.fullmatch(raw[key])
        if match is None:
            raise EvidenceUnavailableError(f"malformed status field: {key}")
        caps[key] = int(match.group(1), 16)

    match = _NO_NEW_PRIVS_VALUE.fullmatch(raw["NoNewPrivs"])
    if match is None:
        raise EvidenceUnavailableError("malformed status field: NoNewPrivs")

    return ProcStatusFields(
        uid=ids["Uid"],
        gid=ids["Gid"],
        groups=groups,
        cap_inh=caps["CapInh"],
        cap_prm=caps["CapPrm"],
        cap_eff=caps["CapEff"],
        cap_amb=caps["CapAmb"],
        cap_bnd=caps["CapBnd"],
        no_new_privs=int(match.group(1)),
    )


def _validate_expected_ids(expected_uid: object, expected_gid: object) -> None:
    if not _is_valid_expected_id(expected_uid):
        raise InvalidCredentialRequestError("invalid expected UID")
    if not _is_valid_expected_id(expected_gid):
        raise InvalidCredentialRequestError("invalid expected GID")


def verify_reduced_credentials(
    fields: object, expected_uid: object, expected_gid: object
) -> VerifiedCredentialEvidence:
    """Verify parsed status fields against the reduced-credential policy.

    Raises ``InvalidCredentialRequestError`` for an invalid or root (``0``)
    expected UID/GID,
    ``EvidenceUnavailableError`` when ``fields`` is not a ``ProcStatusFields``
    and ``CredentialMismatchError`` naming every violated check (never the
    observed values).
    """
    _validate_expected_ids(expected_uid, expected_gid)
    if not isinstance(fields, ProcStatusFields):
        raise EvidenceUnavailableError("credential evidence is not parsed status fields")

    violations: list[str] = []
    for slot, value in zip(UID_SLOTS, fields.uid):
        if value != expected_uid:
            violations.append(f"Uid[{slot}]")
    for slot, value in zip(UID_SLOTS, fields.gid):
        if value != expected_gid:
            violations.append(f"Gid[{slot}]")
    if fields.groups:
        violations.append("Groups")
    for name, value in (
        ("CapInh", fields.cap_inh),
        ("CapPrm", fields.cap_prm),
        ("CapEff", fields.cap_eff),
        ("CapAmb", fields.cap_amb),
    ):
        if value != 0:
            violations.append(name)
    if fields.no_new_privs != 1:
        violations.append("NoNewPrivs")
    if violations:
        raise CredentialMismatchError(f"credential policy violated: {', '.join(violations)}")

    return VerifiedCredentialEvidence(
        expected_uid=expected_uid,  # type: ignore[arg-type]
        expected_gid=expected_gid,  # type: ignore[arg-type]
        uid=fields.uid,
        gid=fields.gid,
        groups=fields.groups,
        cap_inh=fields.cap_inh,
        cap_prm=fields.cap_prm,
        cap_eff=fields.cap_eff,
        cap_amb=fields.cap_amb,
        cap_bnd=fields.cap_bnd,
        no_new_privs=fields.no_new_privs,
    )


StatusReader = Callable[[int], Union[str, bytes]]


def _read_proc_status(pid: int) -> bytes:
    """Default production reader: one bounded read-only read of the status file.

    Not exercised by the M7A-T1 synthetic tests.
    """
    with open(f"/proc/{pid}/status", "rb") as handle:
        return handle.read(MAX_STATUS_BYTES + 1)


def read_and_verify(
    pid: object,
    expected_uid: object,
    expected_gid: object,
    *,
    reader: Optional[StatusReader] = None,
) -> VerifiedCredentialEvidence:
    """Read ``/proc/<pid>/status`` through ``reader`` and verify it.

    ``reader`` is injected for tests; when omitted the bounded default reader
    is used. An invalid PID or expected UID/GID raises
    ``InvalidCredentialRequestError`` before the reader is called. Any reader failure, non-text result, invalid UTF-8 or oversized
    result fails closed with ``EvidenceUnavailableError``.

    The returned evidence describes whichever process held ``pid`` at read
    time. This function does NOT validate that ``pid`` is the intended worker,
    does NOT hold or check a pidfd and does NOT resolve PID-reuse races; the
    caller must bind identity separately (DEC-0025 §6, L-6).
    """
    _validate_expected_ids(expected_uid, expected_gid)
    if type(pid) is not int or pid <= 0:
        raise InvalidCredentialRequestError("invalid PID argument")

    active_reader = reader if reader is not None else _read_proc_status
    try:
        payload = active_reader(pid)
    except Exception as exc:  # fail closed on any reader failure
        raise EvidenceUnavailableError(
            f"status evidence read failed ({type(exc).__name__})"
        ) from None

    if isinstance(payload, bytes):
        if len(payload) > MAX_STATUS_BYTES:
            raise EvidenceUnavailableError("status evidence exceeds size limit")
        try:
            payload = payload.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            raise EvidenceUnavailableError("status evidence is not valid UTF-8") from None
    if not isinstance(payload, str):
        raise EvidenceUnavailableError("status evidence is not text")

    return verify_reduced_credentials(parse_proc_status(payload), expected_uid, expected_gid)
