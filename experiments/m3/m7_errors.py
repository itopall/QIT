"""M7-a error taxonomy (M7A-T1, P-2 credential verifier).

All M7 verification failures derive from ``M7SecurityError`` so that callers can
fail closed with a single ``except`` clause. Messages name the failing check or
field only; they never carry observed credential values, PIDs, paths or raw
``/proc`` content.

Classification (``M7SecurityError`` itself is never raised directly):
- ``InvalidCredentialRequestError``: the caller supplied an invalid
  verification request (invalid PID, or an invalid or root expected UID/GID).
- ``EvidenceUnavailableError``: evidence is missing, unreadable or malformed.
- ``CredentialMismatchError``: evidence is well-formed but does not satisfy the
  reduced-credential policy.
"""

from __future__ import annotations


class M7SecurityError(Exception):
    """Base class for all M7 fail-closed security verification errors."""


class InvalidCredentialRequestError(M7SecurityError):
    """The verification request itself is invalid (PID or expected UID/GID)."""


class CredentialMismatchError(M7SecurityError):
    """Well-formed credential evidence violates the reduced-credential policy."""


class EvidenceUnavailableError(M7SecurityError):
    """Credential evidence is missing, unreadable or cannot be parsed strictly."""
