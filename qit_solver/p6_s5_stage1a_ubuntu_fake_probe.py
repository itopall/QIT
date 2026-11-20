"""Strict mock-only Ubuntu preflight reader; no OS transport or live host probes."""
from __future__ import annotations

from dataclasses import dataclass, fields
import json
from pathlib import PurePosixPath
import re
from typing import Protocol

from qit_solver.p6_s5_stage1a_contract import OperationIdentity
from qit_solver.p6_s5_stage1a_harness import Stage1AResourceProfile
from qit_solver.p6_s5_stage1a_real_host_ops import HostPreflightSnapshot


class FakeProbeBlocked(ValueError):
    """A fake record is absent, malformed, conflicting, or cannot be closed."""


@dataclass(frozen=True)
class FakeRead:
    source: str
    uid: int
    unit_name: str
    operation_id: str
    value: object


@dataclass(frozen=True)
class FakeHostLayout:
    """Pinned synthetic fixture paths; never discovered from the host."""

    uid: int
    canonical_home: str

    def __post_init__(self) -> None:
        if type(self.uid) is not int or self.uid <= 0 or self.canonical_home != f"/synthetic/home/uid-{self.uid}":
            raise FakeProbeBlocked("invalid synthetic canonical home")

    @property
    def canonical_ledger_root(self) -> str:
        return self.canonical_home + "/.local/state/qit/stage1a-once"


class FakeReadSource(Protocol):
    mock_only: bool
    def read(self, key: str) -> FakeRead: ...
    def close(self) -> None: ...


_KEYS = frozenset({"identity", "manager", "bus", "cgroup", "ledger", "target",
                   "inventory", "profile", "observers"})
_SOURCES = {key: f"fake:{key}" for key in _KEYS}
_UNIT = re.compile(r"^qit-stage1a-[A-Za-z0-9_.-]{1,96}\.service$")
_CONTROLLERS = frozenset({"cpu", "cpuset", "io", "memory", "pids"})
_MAX_ITEMS = 128


def _record(value: object, keys: set[str]) -> dict:
    if type(value) is not dict or set(value) != keys:
        raise FakeProbeBlocked("fake record schema mismatch")
    return value


def _bool(value: object) -> bool:
    if type(value) is not bool:
        raise FakeProbeBlocked("fake boolean required")
    return value


def _uid(value: object, expected: int) -> int:
    if type(value) is not int or value != expected or value == 0:
        raise FakeProbeBlocked("fake UID mismatch")
    return value


def _text(value: object, maximum: int = 256) -> str:
    if type(value) is not str or not value or len(value.encode("utf-8")) > maximum or any(
            ord(char) < 32 or ord(char) > 126 for char in value):
        raise FakeProbeBlocked("fake text invalid")
    return value


def _path(value: object) -> str:
    path = PurePosixPath(_text(value))
    if (not path.is_absolute() or ".." in value.split("/") or
            "//" in value or str(path) != value or
            value.endswith("/") or "/./" in value):
        raise FakeProbeBlocked("fake path invalid")
    return value


def _controllers(value: object) -> frozenset[str]:
    if type(value) is not list or len(value) > len(_CONTROLLERS) or len(value) != len(set(value)) or not all(
            type(item) is str and item in _CONTROLLERS for item in value):
        raise FakeProbeBlocked("fake controllers invalid")
    return frozenset(value)


class UbuntuFakeReadonlyProvider:
    """Dependency-injected fake records. No command, filesystem, or socket transport."""

    mock_only = True

    def __init__(self, source: FakeReadSource, *, layout: FakeHostLayout):
        if getattr(source, "mock_only", False) is not True:
            raise FakeProbeBlocked("source must be mock-only")
        if type(layout) is not FakeHostLayout:
            raise FakeProbeBlocked("synthetic layout required")
        self._source = source
        self._layout = layout
        self._closed = False

    def _read(self, key: str, identity: OperationIdentity) -> object:
        if key not in _KEYS:
            raise FakeProbeBlocked("unknown fake key")
        try:
            record = self._source.read(key)
        except (KeyError, FileNotFoundError) as exc:
            raise FakeProbeBlocked("fake record missing") from exc
        if (type(record) is not FakeRead or record.source != _SOURCES[key] or
                record.uid != identity.uid or record.unit_name != identity.unit_name or
                record.operation_id != identity.operation_id):
            raise FakeProbeBlocked("fake provenance mismatch")
        try:
            encoded = json.dumps(record.value, allow_nan=False, ensure_ascii=True)
        except (TypeError, ValueError, OverflowError) as exc:
            raise FakeProbeBlocked("fake value encoding invalid") from exc
        if len(encoded.encode("ascii")) > 8192:
            raise FakeProbeBlocked("fake value too large")
        return record.value

    def read_snapshot(self, identity: OperationIdentity) -> HostPreflightSnapshot:
        if self._closed or type(identity) is not OperationIdentity or identity.uid == 0 or identity.uid != self._layout.uid or not _UNIT.fullmatch(identity.unit_name):
            raise FakeProbeBlocked("invalid operation or closed provider")
        ident = _record(self._read("identity", identity), {"uid"})
        _uid(ident["uid"], identity.uid)
        manager = _record(self._read("manager", identity), {"uid", "running"})
        manager_uid = _uid(manager["uid"], identity.uid)
        manager_running = _bool(manager["running"])
        bus = _record(self._read("bus", identity), {"uid", "socket", "socket_ready", "available"})
        bus_uid = _uid(bus["uid"], identity.uid)
        _path(bus["socket"])
        if bus["socket"] != f"/run/user/{identity.uid}/bus":
            raise FakeProbeBlocked("wrong fake bus")
        socket_ready, bus_available = _bool(bus["socket_ready"]), _bool(bus["available"])
        if bus_available and not socket_ready:
            raise FakeProbeBlocked("fake bus contradiction")
        cg = _record(self._read("cgroup", identity), {"v2", "root_controllers", "delegated_controllers", "user_path", "symlink"})
        cgroup_v2 = _bool(cg["v2"])
        root = _controllers(cg["root_controllers"])
        delegated = _controllers(cg["delegated_controllers"])
        if not delegated.issubset(root) or _bool(cg["symlink"]):
            raise FakeProbeBlocked("fake cgroup contradiction")
        _path(cg["user_path"])
        user_subtree = f"/sys/fs/cgroup/user.slice/user-{identity.uid}.slice/user@{identity.uid}.service"
        if cg["user_path"] != user_subtree:
            raise FakeProbeBlocked("wrong fake user cgroup subtree")
        ledger = _record(self._read("ledger", identity), {"root", "owner_uid", "mode", "symlink", "healthy", "claim_state"})
        _path(ledger["root"])
        if ledger["root"] != self._layout.canonical_ledger_root:
            raise FakeProbeBlocked("wrong fake ledger root")
        _uid(ledger["owner_uid"], identity.uid)
        if type(ledger["mode"]) is not int or ledger["mode"] != 0o700 or _bool(ledger["symlink"]):
            raise FakeProbeBlocked("unsafe fake ledger")
        ledger_healthy = _bool(ledger["healthy"])
        if ledger["claim_state"] not in ("UNCLAIMED", "CLAIMED", "CORRUPT"):
            raise FakeProbeBlocked("invalid fake claim")
        if ledger_healthy and ledger["claim_state"] == "CORRUPT":
            raise FakeProbeBlocked("fake ledger contradiction")
        target = _record(self._read("target", identity), {"unit", "load_state"})
        if target["unit"] != identity.unit_name or target["load_state"] not in ("not-found", "loaded", "error"):
            raise FakeProbeBlocked("fake target mismatch")
        inventory = _record(self._read("inventory", identity), {"namespace", "units", "complete"})
        if inventory["namespace"] != "qit-stage1a-" or type(inventory["units"]) is not list or len(inventory["units"]) > _MAX_ITEMS:
            raise FakeProbeBlocked("fake inventory invalid")
        units = inventory["units"]
        if len(set(units)) != len(units) or not all(type(unit) is str and _UNIT.fullmatch(unit) for unit in units):
            raise FakeProbeBlocked("fake unit inventory invalid")
        complete = _bool(inventory["complete"])
        if target["load_state"] == "not-found" and identity.unit_name in units:
            raise FakeProbeBlocked("fake unit contradiction")
        profile = _record(self._read("profile", identity), {"values"})
        expected = Stage1AResourceProfile()
        values = profile["values"]
        if type(values) is not dict or set(values) != {field.name for field in fields(expected)}:
            raise FakeProbeBlocked("fake profile schema mismatch")
        limits_match = all(type(values[field.name]) is type(getattr(expected, field.name)) and
                           values[field.name] == getattr(expected, field.name) for field in fields(expected))
        observers = _record(self._read("observers", identity), {"stop_unit", "dbus", "cgroup", "metrics"})
        availability = {key: _bool(value) for key, value in observers.items()}
        return HostPreflightSnapshot(
            identity, manager_uid, manager_running, bus_uid, bus_available and socket_ready,
            cgroup_v2, root, delegated, target["load_state"], tuple(units),
            ledger_healthy and ledger["claim_state"] == "UNCLAIMED", limits_match,
            availability["stop_unit"], availability["dbus"], availability["cgroup"],
            availability["metrics"], None if complete else "INCOMPLETE_INVENTORY")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._source.close()
