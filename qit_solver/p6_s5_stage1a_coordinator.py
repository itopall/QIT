"""Inert Stage 1A coordinator. Only injected mock backends may execute.

No production entry point imports this module. A live host implementation and
authorization require a separate review; this contract never opens host I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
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
            if isinstance(self.backend, HarnessMockBridge):
                self.backend.run_integrated(identity, self.ledger.inspect())
                result = CoordinationResult("MOCK_DUAL_CHANNEL_VERIFIED", "MOCK_ONLY")
            else:
                self.backend.launch_once(identity)
                barrier = self.backend.barrier(identity)
                if barrier.identity != identity:
                    raise ContractBlocked("IDENTITY_DRIFT")
                validate_before_stop(barrier)
                self.backend.stop_once(barrier)
                validate_completion(self.backend.completion(barrier), barrier.ownership)
                # Evidence must be complete and closed before contract success is reported.
                manifest, artifacts = self.backend.evidence(barrier)
                validate_evidence_manifest(manifest, artifacts, barrier.ownership,
                                           self.ledger.inspect(), identity)
                result = CoordinationResult("MOCK_CONTRACT_VERIFIED", "CONTRACT_ONLY_NOT_INTEGRATED")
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


class HarnessMockBridge:
    """Mock-only handoff: the harness owns the sole launch and StopUnit call.

    The coordinator owns the durable claim. The harness owns all observer I/O and
    closes its evidence writer. No production entry point constructs this bridge.
    """

    mock_only = True

    def __init__(self, harness, evidence_dir: Path):
        from qit_solver.p6_s5_stage1a_harness import Stage1ASafeHarness, Stage1AEvidenceWriter

        if not isinstance(harness, Stage1ASafeHarness):
            raise ContractBlocked("harness required")
        if (harness._uses_real_host_ops or harness._uses_real_os_ops
                or harness._uses_real_dbus_io or not all(
                    getattr(component, "mock_only", False) is True for component in
                    (harness._host_ops, harness._syscall_ops, harness._dbus_wire_client))):
            raise ContractBlocked("NO_REAL_RUN")
        self.harness = harness
        self.evidence_dir = Path(evidence_dir)
        if harness._evidence_writer is None:
            harness._evidence_writer = Stage1AEvidenceWriter(self.evidence_dir)
        elif harness._evidence_writer.evidence_dir != self.evidence_dir:
            raise ContractBlocked("evidence directory drift")

    def preflight(self, identity: OperationIdentity) -> bool:
        approval = self.harness.config.approval
        return bool(self.harness.config.enabled and approval is not None
                    and approval.operation_id == identity.operation_id
                    and approval.target_unit_name == identity.unit_name
                    and approval.expected_uid == identity.uid
                    and self.harness.config.evidence_dir == str(self.evidence_dir))

    def run_integrated(self, identity: OperationIdentity, claim: Mapping[str, object]) -> None:
        from qit_solver.p6_s5_stage1a_harness import OUTCOME_STAGE1A_MOCK_PASS
        from qit_solver.p6_s5_dual_channel_observer import OUTCOME_CLEANUP_VERIFIED_MOCK, UnitOwnershipLock

        clock = self.harness._monotonic_fn
        if clock is None:
            raise ContractBlocked("mock monotonic clock required")
        started = clock()
        report = self.harness.run_once()
        elapsed = clock() - started
        observer = report.observer_report
        if (report.outcome != OUTCOME_STAGE1A_MOCK_PASS or observer is None
                or observer.outcome != OUTCOME_CLEANUP_VERIFIED_MOCK
                or report.operation_id != identity.operation_id
                or report.unit_name != identity.unit_name
                or not report.preflight_passed or not report.unit_created
                or not report.limits_verified or not report.stop_called
                or report.observation_window_seconds != 6.0 or not 0 <= elapsed <= 6.0
                or report.write_errors or report.close_errors
                or not all((observer.pre_stop_populated_one, observer.populated_zero_observed,
                            observer.job_removed_done_observed, observer.terminal_state_verified,
                            observer.invocation_id_verified, observer.leader_absent_verified))):
            raise ContractBlocked("integrated observer failed")
        files = {name: (self.evidence_dir / name).read_bytes() for name in report.evidence_files}
        written_hashes = self.harness._evidence_writer._written_sha256
        if set(files) != set(written_hashes) or any(
                hashlib.sha256(data).hexdigest() != written_hashes[name]
                for name, data in files.items()):
            raise ContractBlocked("evidence changed after write")
        try:
            fields = dict(line.split("=", 1) for line in files["ownership_lock.env"].decode().splitlines())
            lock = UnitOwnershipLock(identity.unit_name, fields["INVOCATION_ID"],
                                     fields["CONTROL_GROUP"], identity.uid,
                                     int(fields["LEADER_PID"]), int(fields["LEADER_PGID"]),
                                     int(fields["LEADER_SID"]), int(fields["LEADER_STARTTIME_TICKS"]))
        except (KeyError, ValueError, UnicodeDecodeError) as exc:
            raise ContractBlocked("ownership evidence invalid") from exc
        if report.invocation_id != lock.invocation_id:
            raise ContractBlocked("InvocationID drift")
        manifest = EvidenceManifest(identity, lock.invocation_id, "MOCK_ONLY",
                                    dict(written_hashes),
                                    not report.write_errors, not report.close_errors)
        validate_evidence_manifest(manifest, files, lock, claim, identity)

    def close(self) -> None:
        pass  # run_once closes host, observer and writer exactly once.
