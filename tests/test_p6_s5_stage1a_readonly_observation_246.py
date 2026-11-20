"""All observations are synthetic; no Ubuntu command or connection is made."""
from dataclasses import asdict
import inspect

import pytest

from qit_solver.p6_s5_stage1a_contract import OperationIdentity
from qit_solver.p6_s5_stage1a_harness import Stage1AResourceProfile
from qit_solver.p6_s5_stage1a_readonly_observation import ObservationWindow, Stage1AReadonlyObservationAdapter
from qit_solver.p6_s5_stage1a_ubuntu_fake_probe import FakeHostLayout, FakeRead

ID = OperationIdentity("op246", "qit-stage1a-246.service", 1000)
LAYOUT = FakeHostLayout(1000, "/synthetic/home/uid-1000")
WINDOW = ObservationWindow(100, 200)
BASE_KEYS = ("identity", "manager", "bus", "cgroup", "ledger", "target", "inventory", "profile", "observers")
BINDINGS = ("systemd_binding", "dbus_binding", "cgroup_binding", "ledger_binding")


def facts():
    uid = ID.uid
    subtree = f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service"
    data = {
        "identity": {"uid": uid},
        "manager": {"uid": uid, "running": True},
        "bus": {"uid": uid, "socket": f"/run/user/{uid}/bus", "socket_ready": True, "available": True},
        "cgroup": {"v2": True, "root_controllers": ["memory", "pids"], "delegated_controllers": ["memory", "pids"], "user_path": subtree, "symlink": False},
        "ledger": {"root": LAYOUT.canonical_ledger_root, "owner_uid": uid, "mode": 0o700, "symlink": False, "healthy": True, "claim_state": "UNCLAIMED"},
        "target": {"unit": ID.unit_name, "load_state": "not-found"},
        "inventory": {"namespace": "qit-stage1a-", "units": [], "complete": True},
        "profile": {"values": asdict(Stage1AResourceProfile())},
        "observers": {"stop_unit": True, "dbus": True, "cgroup": True, "metrics": True},
    }
    subjects = (f"user@{uid}.service", f"org.freedesktop.systemd1:user@{uid}.service", subtree, LAYOUT.canonical_ledger_root)
    for key, subject in zip(BINDINGS, subjects):
        data[key] = {"uid": uid, "operation_id": ID.operation_id, "unit_name": ID.unit_name, "sample_ms": 150, "subject": subject}
    return data


class Transport:
    mock_only = True
    def __init__(self, data):
        self.data = data
        self.calls = []
        self.closed = 0
        self.error = None
        self.close_error = None
        self.override = {}
    def read(self, key):
        self.calls.append(key)
        if self.error:
            raise self.error
        return self.override.get(key, FakeRead(f"fake:{key}", ID.uid, ID.unit_name, ID.operation_id, self.data[key]))
    def close(self):
        self.closed += 1
        if self.close_error:
            raise self.close_error


def run(data=None, *, modify=None, window=WINDOW):
    transport = Transport(facts() if data is None else data)
    if modify:
        modify(transport)
    adapter = Stage1AReadonlyObservationAdapter(transport, layout=LAYOUT)
    result = adapter.observe(ID, window)
    adapter.close()
    assert transport.closed == 1
    assert result.slot_release == "NO_SLOT_RELEASE"
    assert result.evidence_class == "REAL_OS_UNVERIFIED"
    return result, transport


def test_consistent_fake_is_partial_and_ordered():
    result, source = run()
    assert (result.status, result.detail) == ("PREFLIGHT_PARTIAL_READONLY", "NOT_READY_FOR_LIVE")
    assert source.calls == list(BASE_KEYS + BINDINGS)


@pytest.mark.parametrize("key,field,value", [
    ("manager", "running", False), ("manager", "uid", 1001),
    ("bus", "socket", "/run/user/1001/bus"), ("bus", "available", False),
    ("cgroup", "delegated_controllers", ["memory"]), ("cgroup", "symlink", True),
    ("ledger", "claim_state", "CLAIMED"), ("ledger", "owner_uid", 1001),
    ("ledger", "mode", 0o777), ("ledger", "symlink", True),
    ("target", "unit", "qit-stage1a-old.service"), ("target", "load_state", "loaded"),
    ("inventory", "complete", False), ("inventory", "units", ["qit-stage1a-246.service"]),
    ("systemd_binding", "uid", 1001), ("dbus_binding", "subject", "other-owner"),
    ("cgroup_binding", "subject", "/wrong"), ("ledger_binding", "sample_ms", 201),
    ("observers", "stop_unit", False),
])
def test_inconsistent_facts_abort(key, field, value):
    data = facts()
    data[key][field] = value
    assert run(data)[0].status == "ABORT"


@pytest.mark.parametrize("error", [TimeoutError(), EOFError(), FileNotFoundError(), PermissionError()])
def test_transport_error_aborts_and_closes(error):
    assert run(modify=lambda t: setattr(t, "error", error))[0].status == "ABORT"


def test_missing_oversize_injection_provenance_and_close():
    data = facts(); data.pop("dbus_binding")
    assert run(data)[0].status == "ABORT"
    data = facts(); data["dbus_binding"]["subject"] = "x" * 9000
    assert run(data)[0].status == "ABORT"
    data = facts(); data["dbus_binding"]["subject"] = "owner\nStopUnit"
    assert run(data)[0].status == "ABORT"
    def wrong(t):
        t.override["dbus_binding"] = FakeRead("fake:bus", ID.uid, ID.unit_name, ID.operation_id, t.data["dbus_binding"])
    assert run(modify=wrong)[0].status == "ABORT"
    assert run(modify=lambda t: setattr(t, "close_error", OSError("close")))[0].detail == "PREFLIGHT_ERROR:CLOSE"


def test_bad_window_and_non_fake_transport_blocked():
    assert run(window=ObservationWindow(100, 5101))[0].status == "ABORT"
    source = Transport(facts()); source.mock_only = False
    with pytest.raises(ValueError):
        Stage1AReadonlyObservationAdapter(source, layout=LAYOUT)


def test_static_transport_boundary():
    import qit_solver.p6_s5_stage1a_readonly_observation as module
    source = inspect.getsource(module)
    for forbidden in ("subprocess", "socket.connect", "os.open", "Path(", "getpwuid", "StopUnit(", "launch("):
        assert forbidden not in source


def test_fake_observation_never_uses_host_operations(monkeypatch):
    import os
    import socket
    import subprocess
    from pathlib import Path
    from qit_solver.p6_s5_stage1a_real_host_ops import Stage1ARealHostOps

    def forbidden(*args, **kwargs):
        raise AssertionError("real host operation forbidden")

    for owner, names in ((os, ("open", "kill", "killpg")),
                         (socket, ("create_connection",)),
                         (socket.socket, ("connect",)),
                         (subprocess, ("Popen", "run", "check_output")),
                         (Path, ("open", "read_text", "read_bytes")),
                         (Stage1ARealHostOps, ("launch",))):
        for name in names:
            monkeypatch.setattr(owner, name, forbidden)
    assert run()[0].status == "PREFLIGHT_PARTIAL_READONLY"
