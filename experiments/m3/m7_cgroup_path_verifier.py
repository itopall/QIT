"""M7-a P-5 pure cgroup v2 path verifier (M7A-T2).

Parses the text of a Linux ``/proc/<pid>/cgroup`` document, extracts the
single cgroup v2 path and compares it for exact equality with the expected
cgroup path (DEC-0025 §6.1 ``cgroup_rel_path``, L-6 membership check, N-07).

Accepted evidence format (unified hierarchy only, as on the reference host,
DEC-0025 E-10): exactly one line ``0::<absolute-path>``, optionally terminated
by a single ``\\n``. Any other line, including cgroup v1 ``<id>:<controllers>:``
lines of a hybrid hierarchy, is rejected: with v1 lines present the v2 entry
need not be the hierarchy that binds the worker, so the narrower reading is
chosen.

Path rules (applied identically to observed and expected paths):
- ``str`` only, non-empty, at most ``MAX_CGROUP_PATH_BYTES`` UTF-8 bytes;
- absolute; the root ``/`` is the only path allowed to end with ``/``;
- no empty, ``.`` or ``..`` component (so no repeated ``/``);
- each component at most ``MAX_COMPONENT_BYTES`` UTF-8 bytes;
- no NUL, control, format, separator or surrogate code point (Unicode
  categories ``Cc``, ``Cf``, ``Cs``, ``Zl``, ``Zp``);
- the last component may not end with ``" (deleted)"``, the marker the kernel
  appends for a removed cgroup.
Nothing is normalised: no ``os.path.normpath``, no Unicode normalisation, no
case folding, no stripping. Ambiguous input is rejected, not repaired.

SCOPE AND LIMITS:
- This module is pure parsing and comparison. It opens no file, reads no PID,
  makes no system call, and creates, moves or writes no cgroup.
- A matching path is NOT proof of cgroup membership or process identity. The
  text may be stale, may describe a different process (PID reuse) or may not
  come from the kernel at all. Paths are names, not identities: DEC-0025 DB-09
  binds cgroup identity to ``(boot_id, mount_id, cgroup_id, cgroup_nonce)``
  plus a pinned descriptor, and treats the path as informational. Every
  observation therefore carries ``identity_binding == "NOT_ESTABLISHED"``.
- ``CgroupPathObservation`` is an unsigned observation record. Any code can
  construct one; it must not be used alone as an authorization token.
- Paths are compared as given. Whether they are relative to the reader's
  cgroup namespace root or to a delegated root is the caller's contract.
"""

from __future__ import annotations

from dataclasses import dataclass
import unicodedata

from experiments.m3.m7_errors import M7SecurityError

EVIDENCE_CLASS: str = "PROC_CGROUP_V2_PATH_SNAPSHOT"
IDENTITY_BINDING_NOT_ESTABLISHED: str = "NOT_ESTABLISHED"

# Linux PATH_MAX and NAME_MAX, in bytes.
MAX_CGROUP_PATH_BYTES: int = 4096
MAX_COMPONENT_BYTES: int = 255
# One "0::" line plus its newline; anything longer cannot be valid evidence.
MAX_PROC_CGROUP_CHARS: int = MAX_CGROUP_PATH_BYTES + 4

_V2_PREFIX: str = "0::"
_DELETED_SUFFIX: str = " (deleted)"
_FORBIDDEN_CATEGORIES: frozenset[str] = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})


class CgroupPathError(M7SecurityError):
    """Base class for P-5 cgroup path verification errors (never raised directly)."""


class InvalidCgroupPathRequestError(CgroupPathError):
    """The caller-supplied expected cgroup path is invalid."""


class CgroupEvidenceUnavailableError(CgroupPathError):
    """The ``/proc/<pid>/cgroup`` evidence is missing, malformed or ambiguous."""


class CgroupPathMismatchError(CgroupPathError):
    """Both paths are valid, but the observed path is not exactly the expected one."""


def _path_violation(path: object) -> str | None:
    """Return a fixed description of the first rule ``path`` violates, else ``None``.

    The description never contains any part of ``path``.
    """
    if type(path) is not str:
        return "not text"
    if not path:
        return "empty"
    if len(path) > MAX_CGROUP_PATH_BYTES:
        return "exceeds size limit"
    for char in path:
        if unicodedata.category(char) in _FORBIDDEN_CATEGORIES:
            return "contains a control or invalid character"
    if len(path.encode("utf-8")) > MAX_CGROUP_PATH_BYTES:
        return "exceeds size limit"
    if path[0] != "/":
        return "not absolute"
    if path == "/":
        return None
    if path.endswith("/"):
        return "trailing separator"
    for component in path[1:].split("/"):
        if not component:
            return "empty component"
        if component in (".", ".."):
            return "dot component"
        if len(component.encode("utf-8")) > MAX_COMPONENT_BYTES:
            return "component exceeds size limit"
    if path.endswith(_DELETED_SUFFIX):
        return "deleted-cgroup marker"
    return None


def _validate_expected_path(expected_path: object) -> str:
    violation = _path_violation(expected_path)
    if violation is not None:
        raise InvalidCgroupPathRequestError(f"invalid expected cgroup path: {violation}")
    return expected_path  # type: ignore[return-value]


def _validate_observed_path(observed_path: object) -> str:
    violation = _path_violation(observed_path)
    if violation is not None:
        raise CgroupEvidenceUnavailableError(f"invalid observed cgroup path: {violation}")
    return observed_path  # type: ignore[return-value]


@dataclass(frozen=True)
class CgroupPathObservation:
    """Immutable record of an exact cgroup path match.

    Observation only: it is unsigned, proves neither membership nor process
    identity (``identity_binding == "NOT_ESTABLISHED"``) and must not be used
    alone to authorize any action.
    """

    observed_path: str
    expected_path: str
    exact_match: bool = True
    evidence_class: str = EVIDENCE_CLASS
    identity_binding: str = IDENTITY_BINDING_NOT_ESTABLISHED

    def __post_init__(self) -> None:
        _validate_expected_path(self.expected_path)
        _validate_observed_path(self.observed_path)
        if self.observed_path != self.expected_path or self.exact_match is not True:
            raise CgroupPathMismatchError("observation does not record an exact match")
        if self.evidence_class != EVIDENCE_CLASS:
            raise CgroupEvidenceUnavailableError("unexpected evidence class")
        if self.identity_binding != IDENTITY_BINDING_NOT_ESTABLISHED:
            raise CgroupEvidenceUnavailableError("identity binding cannot be claimed here")


def parse_proc_cgroup(text: object) -> str:
    """Return the cgroup v2 path from a ``/proc/<pid>/cgroup`` text.

    Fails closed with ``CgroupEvidenceUnavailableError`` on non-text, empty or
    oversized input; any line other than one ``0::<path>`` (cgroup v1 lines,
    blank lines, ``\\r``, a second v2 line); or a path that breaks the module's
    path rules.
    """
    if type(text) is not str:
        raise CgroupEvidenceUnavailableError("cgroup evidence is not text")
    if not text:
        raise CgroupEvidenceUnavailableError("cgroup evidence is empty")
    if len(text) > MAX_PROC_CGROUP_CHARS:
        raise CgroupEvidenceUnavailableError("cgroup evidence exceeds size limit")

    body = text[:-1] if text.endswith("\n") else text
    lines = body.split("\n")
    v2_lines = [line for line in lines if line.startswith(_V2_PREFIX)]
    if not v2_lines:
        raise CgroupEvidenceUnavailableError("no cgroup v2 entry")
    if len(v2_lines) > 1:
        raise CgroupEvidenceUnavailableError("multiple cgroup v2 entries")
    if len(lines) != 1:
        raise CgroupEvidenceUnavailableError("unexpected non-v2 cgroup line")

    return _validate_observed_path(v2_lines[0][len(_V2_PREFIX):])


def verify_exact_cgroup_path(observed_path: object, expected_path: object) -> CgroupPathObservation:
    """Verify that ``observed_path`` is exactly ``expected_path``.

    The expected path is validated first (``InvalidCgroupPathRequestError``),
    then the observed path (``CgroupEvidenceUnavailableError``). Equal
    validated strings return a ``CgroupPathObservation``; anything else,
    including prefix, ancestor, descendant, same-leaf or case-only
    differences, raises ``CgroupPathMismatchError`` without echoing either path.
    """
    expected = _validate_expected_path(expected_path)
    observed = _validate_observed_path(observed_path)
    if observed != expected:
        raise CgroupPathMismatchError("observed cgroup path does not exactly match expected path")
    return CgroupPathObservation(observed_path=observed, expected_path=expected)


def parse_and_verify(text: object, expected_path: object) -> CgroupPathObservation:
    """Parse ``/proc/<pid>/cgroup`` text and verify its v2 path exactly.

    Pure: the caller supplies the text. An invalid expected path is reported
    as a request error before the evidence is parsed.
    """
    expected = _validate_expected_path(expected_path)
    return verify_exact_cgroup_path(parse_proc_cgroup(text), expected)
