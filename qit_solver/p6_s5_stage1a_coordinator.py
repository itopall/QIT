"""Inert Stage 1A coordinator. Only injected mock backends may execute.

No production entry point imports this module. A live host implementation and
authorization require a separate review; this contract never opens host I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Protocol

from qit_solver.p6_s5_stage1a_contract import (
    CompletionSnapshot, ContractBlocked, EvidenceManifest, GlobalOperationLedger,
    HostBarrierSnapshot, OperationIdentity, validate_before_stop, validate_completion,
    validate_evidence_manifest,
)


class MockBackend(Protocol):
    mock_only: bool

    def preflight(self, identity: OperationIdentity) -> bool: ...
    def launch_once(self, identity: OperationIdentity) -> None: ...
    def barrier(self, identity: OperationIdentity) -> HostBarrierSnapshot: ...
    def stop_once(self, snapshot: HostBarrierSnapshot) -> None: ...
    def completion(self, snapshot: HostBarrierSnapshot) -> CompletionSnapshot: ...
    def evidence(self, snapshot: HostBarrierSnapshot) -> tuple[EvidenceManifest, Mapping[str, bytes]]: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class CoordinationResult:
    status: str
    detail: str
    evidence_class: str = "MOCK_ONLY"
    slot_release: str = "NO_SLOT_RELEASE"
    unit_may_exist: bool = False


class Stage1ACoordinator:
    """Single-shot mock lifecycle with a durable, UID-scoped claim.

    The ledger root must be supplied by a test on tmp_path. The fixed real-host
    root has no bootstrap or coordinator wiring here.
    """

    def __init__(self, *, backend: MockBackend | None = None,
                 ledger: GlobalOperationLedger | None = None, enabled: bool = False):
        self.backend = backend
        self.ledger = ledger
        self.enabled = enabled
        self._attempted = False

    def run_mock(self, identity: OperationIdentity) -> CoordinationResult:
        if (not self.enabled or self.backend is None or self.ledger is None
                or getattr(self.backend, "mock_only", False) is not True):
            return CoordinationResult("ABORT", "NO_MUTATION")
        if self._attempted:
            return CoordinationResult("ABORT", "SINGLE_SHOT_ALREADY_ATTEMPTED")
        self._attempted = True
        launched = False
        result = CoordinationResult("UNKNOWN", "STOP")
        try:
            if self.backend.preflight(identity) is not True:
                raise ContractBlocked("PREFLIGHT_FAILED")
            self.ledger.claim_once_for_mock_test(identity)
            # A failed launch can still leave a transient unit behind.
            launched = True
            self.backend.launch_once(identity)
            barrier = self.backend.barrier(identity)
            if barrier.identity != identity:
                raise ContractBlocked("IDENTITY_DRIFT")
            validate_before_stop(barrier)
            self.backend.stop_once(barrier)
            validate_completion(self.backend.completion(barrier), barrier.ownership)
            # Evidence must be complete and closed before any mock release is reported.
            manifest, artifacts = self.backend.evidence(barrier)
            validate_evidence_manifest(manifest, artifacts, barrier.ownership,
                                       self.ledger.inspect(), identity)
            result = CoordinationResult("MOCK_CLEANUP_VERIFIED", "MOCK_ONLY",
                                        slot_release="MOCK_SLOT_RELEASE")
        except Exception as exc:
            result = CoordinationResult("UNKNOWN" if launched else "ABORT",
                                        f"{'UNIT_MAY_EXIST / OPERATOR_ALERT: ' if launched else ''}{type(exc).__name__}:{exc}",
                                        unit_may_exist=launched)
        finally:
            try:
                self.backend.close()
            except Exception as exc:
                result = CoordinationResult("UNKNOWN", f"{'UNIT_MAY_EXIST / OPERATOR_ALERT: ' if launched else ''}CLOSE_FAILED:{type(exc).__name__}",
                                            unit_may_exist=launched)
        return result
