"""Inactive Ubuntu host API for Stage 1A (Issue #236).

This module is deliberately not wired to the mock harness or product execution.
The fixed per-UID ledger is a prerequisite for a later, separately approved live
coordinator. No live ledger bootstrap or claim is implemented here.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
import pwd
from pathlib import Path
import time
from typing import Callable, Optional, Protocol, Sequence

from qit_solver.p6_s5_stage1a_contract import GlobalOperationLedger, OperationIdentity
from qit_solver.p6_s5_stage1a_harness import Stage1AResourceProfile


class RealHostBlocked(RuntimeError):
    """No mutation is permitted; operator intervention may be required."""


@dataclass(frozen=True)
class HumanOperationApproval:
    approval_id: str
    operation_id: str
    unit_name: str
    uid: int
    expires_monotonic: float
    explicit_real_host_approval: bool = False


@dataclass(frozen=True)
class HostResult:
    status: str
    detail: str
    unit_may_exist: bool = False
    evidence_class: str = "REAL_OS_UNVERIFIED"
    slot_release: str = "NO_SLOT_RELEASE"


class CommandRunner(Protocol):
    mock_only: bool
    def run(self, argv: Sequence[str]) -> str: ...


@dataclass(frozen=True)
class HostPreflightSnapshot:
    """Facts supplied by a fake reader; never evidence of a real Ubuntu host."""

    identity: OperationIdentity
    manager_uid: int
    manager_running: bool
    bus_uid: int
    bus_available: bool
    cgroup_v2: bool
    root_controllers: frozenset[str]
    delegated_controllers: frozenset[str]
    target_load_state: str
    conflicting_units: tuple[str, ...]
    ledger_trusted: bool
    limits_match_profile: bool
    stop_observation_available: bool
    dbus_observation_available: bool
    cgroup_observation_available: bool
    metrics_available: bool
    read_error: Optional[str] = None


class ReadonlyHostProvider(Protocol):
    mock_only: bool
    def read_snapshot(self, identity: OperationIdentity) -> HostPreflightSnapshot: ...
    def close(self) -> None: ...


def evaluate_host_preflight(snapshot: HostPreflightSnapshot,
                            identity: OperationIdentity) -> HostResult:
    """Pure fail-closed evaluation; a favorable fake is still not live approval."""
    if (identity.uid == 0 or snapshot.identity != identity or
            type(snapshot.manager_uid) is not int or snapshot.manager_uid != identity.uid or
            type(snapshot.bus_uid) is not int or snapshot.bus_uid != identity.uid or
            snapshot.manager_running is not True or snapshot.bus_available is not True or
            snapshot.cgroup_v2 is not True or
            not {"memory", "pids"}.issubset(snapshot.root_controllers) or
            not {"memory", "pids"}.issubset(snapshot.delegated_controllers) or
            snapshot.target_load_state != "not-found" or snapshot.conflicting_units or
            snapshot.ledger_trusted is not True or snapshot.limits_match_profile is not True or
            snapshot.stop_observation_available is not True or
            snapshot.dbus_observation_available is not True or
            snapshot.cgroup_observation_available is not True or
            snapshot.metrics_available is not True or snapshot.read_error is not None):
        return HostResult("ABORT", "PREFLIGHT_MISMATCH")
    return HostResult("PREFLIGHT_PARTIAL_READONLY", "NOT_READY_FOR_LIVE")


MAX_APPROVAL_TTL_SECONDS = 60.0


class Stage1ARealHostOps:
    """Separate, opt-in host command boundary with a single operation identity.

    The fixed ledger path cannot be supplied by a caller or evidence directory.
    An absent, mismatched, or corrupt ledger blocks launch. This issue does not
    implement the irreversible real ledger claim, so even a valid record is
    inspection-only; a later reviewed coordinator must provide that claim.
    """

    def __init__(self, *, runner: Optional[CommandRunner] = None,
                 enabled: bool = False, approval: Optional[HumanOperationApproval] = None,
                 uid_fn: Callable[[], int] = os.getuid,
                 monotonic_fn: Callable[[], float] = time.monotonic):
        self._runner = runner
        self.enabled = enabled
        self.approval = approval
        self._uid_fn = uid_fn
        self._monotonic = monotonic_fn
        self._attempted = False

    @staticmethod
    def fixed_ledger_root(uid: int) -> Path:
        if isinstance(uid, bool) or not isinstance(uid, int) or uid < 0:
            raise RealHostBlocked("invalid UID")
        return Path(pwd.getpwuid(uid).pw_dir) / ".local/state/qit/stage1a-once"

    @classmethod
    def fixed_ledger(cls, uid: int) -> GlobalOperationLedger:
        """Pin the claim to the per-user root; never derive it from evidence."""
        root = cls.fixed_ledger_root(uid)
        return GlobalOperationLedger(root, uid, canonical_root=root)

    def _authorize(self, identity: OperationIdentity) -> None:
        if self._attempted:
            raise RealHostBlocked("SINGLE_SHOT_ALREADY_ATTEMPTED")
        if not self.enabled or self._runner is None or getattr(self._runner, "mock_only", False) is not True:
            raise RealHostBlocked("NO_MUTATION: adapter disabled")
        approval = self.approval
        try:
            now = self._monotonic()
        except Exception as exc:
            raise RealHostBlocked("NO_MUTATION: invalid monotonic clock") from exc
        def finite_nonnegative(value: object) -> bool:
            return (type(value) in (int, float) and math.isfinite(value) and value >= 0)
        try:
            actual_uid = self._uid_fn()
        except Exception as exc:
            raise RealHostBlocked("NO_MUTATION: UID probe failed") from exc
        if (approval is None or approval.explicit_real_host_approval is not True or
                not isinstance(approval.approval_id, str) or not approval.approval_id.strip() or
                approval.operation_id != identity.operation_id or
                approval.unit_name != identity.unit_name or type(approval.uid) is not int or
                approval.uid != identity.uid or type(actual_uid) is not int or
                identity.uid != actual_uid or
                not finite_nonnegative(now) or
                not finite_nonnegative(approval.expires_monotonic) or
                approval.expires_monotonic <= now or
                approval.expires_monotonic - now > MAX_APPROVAL_TTL_SECONDS):
            raise RealHostBlocked("NO_MUTATION: missing, mismatched or expired human approval")

    def readonly_preflight(self, identity: OperationIdentity) -> HostResult:
        self._authorize(identity)
        assert self._runner is not None
        try:
            state = self._runner.run(("systemctl", "--user", "is-system-running"))
            fs = self._runner.run(("stat", "-fc", "%T", "/sys/fs/cgroup"))
            controllers = self._runner.run(("cat", "/sys/fs/cgroup/cgroup.controllers"))
            load = self._runner.run(("systemctl", "--user", "show", identity.unit_name,
                                     "--property=LoadState", "--value"))
            units = self._runner.run(("systemctl", "--user", "list-units", "--all",
                                      "--plain", "--no-legend", "qit-stage1a-*.service"))
        except Exception as exc:
            return HostResult("ABORT", f"PREFLIGHT_ERROR:{type(exc).__name__}")
        if (state != "running" or fs != "cgroup2fs" or
                not {"memory", "pids"}.issubset(controllers.split()) or
                load != "not-found" or units.strip()):
            return HostResult("ABORT", "PREFLIGHT_MISMATCH")
        # Root controllers do not prove per-UID delegation. No user bus, ledger
        # health, or complete collision inventory is checked in this probe.
        return HostResult("PREFLIGHT_PARTIAL_READONLY", "NOT_READY_FOR_LIVE")

    def readonly_snapshot_preflight(self, identity: OperationIdentity,
                                    provider: ReadonlyHostProvider) -> HostResult:
        """Read injected mock facts only; no host or bus connection is made."""
        self._authorize(identity)
        if getattr(provider, "mock_only", False) is not True:
            raise RealHostBlocked("NO_MUTATION: provider must be mock-only")
        try:
            snapshot = provider.read_snapshot(identity)
            result = evaluate_host_preflight(snapshot, identity)
        except Exception as exc:
            result = HostResult("ABORT", f"PREFLIGHT_ERROR:{type(exc).__name__}")
        try:
            provider.close()
        except Exception:
            return HostResult("ABORT", "PREFLIGHT_ERROR:CLOSE")
        return result

    def launch(self, identity: OperationIdentity) -> HostResult:
        """No live launch until a durable host-wide ledger claim is reviewed."""
        self._authorize(identity)
        self._attempted = True
        raise RealHostBlocked("ABORT: real global ledger claim unavailable; NO_MUTATION")

    def planned_argv(self, identity: OperationIdentity) -> tuple[str, ...]:
        """Only a mock plan after exact approval; never an execution path."""
        self._authorize(identity)
        return Stage1AResourceProfile().build_systemd_run_argv(identity.unit_name)
