"""Inert, in-memory Stage 1A multi-source observation contract (#246)."""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Protocol

from qit_solver.p6_s5_stage1a_contract import OperationIdentity
from qit_solver.p6_s5_stage1a_real_host_ops import HostResult, evaluate_host_preflight
from qit_solver.p6_s5_stage1a_ubuntu_fake_probe import (
    FakeHostLayout, FakeProbeBlocked, FakeRead, UbuntuFakeReadonlyProvider,
)


class FakeObservationTransport(Protocol):
    mock_only: bool
    def read(self, key: str) -> FakeRead: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class ObservationWindow:
    """Synthetic monotonic sample window, in milliseconds."""
    issued_ms: int
    deadline_ms: int


class _BorrowedBaseSource:
    """The adapter alone owns closing the transport."""
    mock_only = True

    def __init__(self, transport: FakeObservationTransport):
        self.transport = transport

    def read(self, key: str) -> FakeRead:
        return self.transport.read(key)

    def close(self) -> None:
        pass


class Stage1AReadonlyObservationAdapter:
    """Reads nine base facts, then four bindings; closes transport exactly once.

    The caller supplies only in-memory fake transport. No live operation is
    exposed. A favorable result remains contract-only and cannot release a slot.
    """
    mock_only = True
    _bindings = ("systemd_binding", "dbus_binding", "cgroup_binding", "ledger_binding")

    def __init__(self, transport: FakeObservationTransport, *, layout: FakeHostLayout):
        if getattr(transport, "mock_only", False) is not True or type(layout) is not FakeHostLayout:
            raise FakeProbeBlocked("in-memory fake transport and layout required")
        self._transport = transport
        self._layout = layout
        self._closed = False

    def _read_binding(self, key: str, identity: OperationIdentity, window: ObservationWindow) -> dict:
        record = self._transport.read(key)
        if (type(record) is not FakeRead or record.source != f"fake:{key}" or
                record.uid != identity.uid or record.unit_name != identity.unit_name or
                record.operation_id != identity.operation_id):
            raise FakeProbeBlocked("binding provenance mismatch")
        value = record.value
        if type(value) is not dict or set(value) != {"uid", "operation_id", "unit_name", "sample_ms", "subject"}:
            raise FakeProbeBlocked("binding schema mismatch")
        try:
            encoded = json.dumps(value, allow_nan=False, ensure_ascii=True)
        except (TypeError, ValueError, OverflowError) as exc:
            raise FakeProbeBlocked("binding encoding invalid") from exc
        if len(encoded) > 8192:
            raise FakeProbeBlocked("binding oversized")
        if (type(value["uid"]) is not int or value["uid"] != identity.uid or
                value["operation_id"] != identity.operation_id or
                value["unit_name"] != identity.unit_name or
                type(value["sample_ms"]) is not int or
                not window.issued_ms <= value["sample_ms"] <= window.deadline_ms or
                type(value["subject"]) is not str):
            raise FakeProbeBlocked("binding identity or window mismatch")
        return value

    def observe(self, identity: OperationIdentity, window: ObservationWindow) -> HostResult:
        if self._closed:
            return HostResult("ABORT", "PREFLIGHT_ERROR:CLOSED")
        try:
            if (type(identity) is not OperationIdentity or type(window) is not ObservationWindow or
                    type(window.issued_ms) is not int or type(window.deadline_ms) is not int or
                    window.issued_ms < 0 or window.deadline_ms < window.issued_ms or
                    window.deadline_ms - window.issued_ms > 5000):
                raise FakeProbeBlocked("invalid identity or observation window")
            provider = UbuntuFakeReadonlyProvider(_BorrowedBaseSource(self._transport), layout=self._layout)
            snapshot = provider.read_snapshot(identity)
            facts = {key: self._read_binding(key, identity, window) for key in self._bindings}
            uid = identity.uid
            expected = {
                "systemd_binding": f"user@{uid}.service",
                "dbus_binding": f"org.freedesktop.systemd1:user@{uid}.service",
                "cgroup_binding": f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service",
                "ledger_binding": self._layout.canonical_ledger_root,
            }
            if any(facts[key]["subject"] != subject for key, subject in expected.items()):
                raise FakeProbeBlocked("cross-source subject mismatch")
            result = evaluate_host_preflight(snapshot, identity)
        except Exception as exc:
            result = HostResult("ABORT", f"PREFLIGHT_ERROR:{type(exc).__name__}")
        try:
            self.close()
        except Exception:
            return HostResult("ABORT", "PREFLIGHT_ERROR:CLOSE")
        return result

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._transport.close()
