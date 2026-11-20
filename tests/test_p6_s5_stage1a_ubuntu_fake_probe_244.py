"""In-memory fake Ubuntu probe tests; no host reads or service execution."""
from dataclasses import asdict

import pytest

from qit_solver.p6_s5_stage1a_contract import OperationIdentity
from qit_solver.p6_s5_stage1a_harness import Stage1AResourceProfile
from qit_solver.p6_s5_stage1a_real_host_ops import evaluate_host_preflight
from qit_solver.p6_s5_stage1a_ubuntu_fake_probe import FakeHostLayout, FakeProbeBlocked, FakeRead, UbuntuFakeReadonlyProvider

IDENTITY = OperationIdentity("op244", "qit-stage1a-244.service", 1000)
LAYOUT = FakeHostLayout(1000, "/synthetic/home/uid-1000")


def records():
    uid = IDENTITY.uid
    return {
        "identity": {"uid": uid},
        "manager": {"uid": uid, "running": True},
        "bus": {"uid": uid, "socket": f"/run/user/{uid}/bus", "socket_ready": True, "available": True},
        "cgroup": {"v2": True, "root_controllers": ["memory", "pids"],
                   "delegated_controllers": ["memory", "pids"], "user_path": f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service", "symlink": False},
        "ledger": {"root": LAYOUT.canonical_ledger_root, "owner_uid": uid,
                   "mode": 0o700, "symlink": False, "healthy": True, "claim_state": "UNCLAIMED"},
        "target": {"unit": IDENTITY.unit_name, "load_state": "not-found"},
        "inventory": {"namespace": "qit-stage1a-", "units": [], "complete": True},
        "profile": {"values": asdict(Stage1AResourceProfile())},
        "observers": {"stop_unit": True, "dbus": True, "cgroup": True, "metrics": True},
    }


class Source:
    mock_only = True
    def __init__(self, values):
        self.values = values
        self.closed = False
        self.error = None
        self.close_error = None
        self.override = {}
    def read(self, key):
        if self.error:
            raise self.error
        return self.override.get(key, FakeRead(f"fake:{key}", IDENTITY.uid, IDENTITY.unit_name,
                                               IDENTITY.operation_id, self.values[key]))
    def close(self):
        self.closed = True
        if self.close_error:
            raise self.close_error


def run(values):
    source = Source(values)
    provider = UbuntuFakeReadonlyProvider(source, layout=LAYOUT)
    try:
        return evaluate_host_preflight(provider.read_snapshot(IDENTITY), IDENTITY)
    finally:
        provider.close()


def test_positive_fake_is_partial_only():
    result = run(records())
    assert (result.status, result.detail, result.evidence_class, result.slot_release) == (
        "PREFLIGHT_PARTIAL_READONLY", "NOT_READY_FOR_LIVE", "REAL_OS_UNVERIFIED", "NO_SLOT_RELEASE")


@pytest.mark.parametrize("key,field,value", [
    ("manager", "running", False), ("manager", "uid", 1001),
    ("bus", "socket_ready", False), ("bus", "socket", "/run/user/1001/bus"),
    ("cgroup", "v2", False), ("cgroup", "delegated_controllers", ["memory"]),
    ("ledger", "healthy", False), ("ledger", "claim_state", "CLAIMED"),
    ("target", "load_state", "loaded"), ("inventory", "complete", False),
    ("observers", "stop_unit", False), ("observers", "dbus", False),
    ("observers", "cgroup", False), ("observers", "metrics", False),
    ("profile", "values", {}),
])
def test_negative_facts_abort(key, field, value):
    values = records()
    values[key][field] = value
    try:
        result = run(values)
    except FakeProbeBlocked:
        return
    assert (result.status, result.slot_release) == ("ABORT", "NO_SLOT_RELEASE")


@pytest.mark.parametrize("key,field,value", [
    ("bus", "socket", "/run/user/1000/../1001/bus"),
    ("bus", "available", 1), ("cgroup", "symlink", True),
    ("cgroup", "root_controllers", ["memory"]),
    ("ledger", "owner_uid", 1001), ("ledger", "mode", 0o777),
    ("ledger", "symlink", True), ("ledger", "claim_state", "CORRUPT"),
    ("ledger", "root", "/run/user/1000/qit/stage1a-once"),
    ("cgroup", "user_path", "/run/user/1000/cgroup"),
    ("target", "unit", "qit-stage1a-old.service"),
    ("inventory", "units", ["qit-stage1a-244.service"]),
    ("inventory", "units", ["bad\nunit.service"]),
    ("manager", "running", "running; StopUnit"),
    ("identity", "uid", float("nan")),
    ("profile", "values", float("inf")),
])
def test_malformed_or_conflicting_data_fails_closed(key, field, value):
    values = records()
    values[key][field] = value
    with pytest.raises(FakeProbeBlocked):
        run(values)


def test_profile_value_change_aborts():
    values = records()
    values["profile"]["values"]["memory_max_spec"] = "128M"
    assert run(values).status == "ABORT"


def test_missing_extra_and_oversize_records_fail_closed():
    for mutate in (lambda v: v.pop("bus"),
                   lambda v: v["bus"].update({"unknown": True}),
                   lambda v: v["inventory"].update({"units": ["qit-stage1a-x.service"] * 129})):
        values = records()
        mutate(values)
        with pytest.raises(FakeProbeBlocked):
            run(values)


@pytest.mark.parametrize("error", [TimeoutError(), EOFError(), FileNotFoundError(), PermissionError()])
def test_read_errors_and_close_error_fail_closed(error):
    source = Source(records())
    source.error = error
    provider = UbuntuFakeReadonlyProvider(source, layout=LAYOUT)
    with pytest.raises(FakeProbeBlocked if isinstance(error, FileNotFoundError) else type(error)):
        provider.read_snapshot(IDENTITY)
    provider.close()
    assert source.closed
    source = Source(records())
    source.close_error = OSError("fake close")
    provider = UbuntuFakeReadonlyProvider(source, layout=LAYOUT)
    with pytest.raises(OSError, match="fake close"):
        provider.close()
    assert source.closed


def test_provenance_mismatch_and_live_source_rejected():
    source = Source(records())
    source.override["manager"] = FakeRead("fake:bus", 1000, IDENTITY.unit_name, IDENTITY.operation_id, source.values["manager"])
    provider = UbuntuFakeReadonlyProvider(source, layout=LAYOUT)
    with pytest.raises(FakeProbeBlocked):
        provider.read_snapshot(IDENTITY)
    provider.close()
    source.mock_only = False
    with pytest.raises(FakeProbeBlocked):
        UbuntuFakeReadonlyProvider(source, layout=LAYOUT)


def test_provider_integration_and_close_failure(monkeypatch):
    from qit_solver.p6_s5_stage1a_real_host_ops import HumanOperationApproval, Stage1ARealHostOps
    class Runner:
        mock_only = True
        def run(self, argv):
            raise AssertionError("command forbidden")
    approval = HumanOperationApproval("human244", IDENTITY.operation_id, IDENTITY.unit_name, 1000, 20, True)
    ops = Stage1ARealHostOps(runner=Runner(), enabled=True, approval=approval,
                            uid_fn=lambda: 1000, monotonic_fn=lambda: 10)
    import subprocess, socket, os
    def forbidden(*args, **kwargs):
        raise AssertionError("host operation forbidden")
    for target, names in ((subprocess, ("Popen", "run")), (socket.socket, ("connect",)),
                          (os, ("kill", "killpg"))):
        for name in names:
            monkeypatch.setattr(target, name, forbidden)
    source = Source(records())
    result = ops.readonly_snapshot_preflight(IDENTITY, UbuntuFakeReadonlyProvider(source, layout=LAYOUT))
    assert (result.status, result.slot_release) == ("PREFLIGHT_PARTIAL_READONLY", "NO_SLOT_RELEASE")
    assert source.closed
    source = Source(records())
    source.close_error = OSError("fake close")
    result = ops.readonly_snapshot_preflight(IDENTITY, UbuntuFakeReadonlyProvider(source, layout=LAYOUT))
    assert (result.status, result.detail, result.slot_release) == ("ABORT", "PREFLIGHT_ERROR:CLOSE", "NO_SLOT_RELEASE")


def test_static_no_live_transport_and_launch_blocked():
    from qit_solver.p6_s5_stage1a_real_host_ops import Stage1ARealHostOps, RealHostBlocked
    import inspect
    import qit_solver.p6_s5_stage1a_ubuntu_fake_probe as module
    source = inspect.getsource(module)
    for forbidden in ("subprocess", "socket.connect", "systemd-run", "StopUnit(", "os.kill", "os.open", "pathlib.Path", "pwd.getpwuid"):
        assert forbidden not in source
    with pytest.raises(RealHostBlocked, match="NO_MUTATION"):
        Stage1ARealHostOps().launch(IDENTITY)


def _approved_mock_ops():
    from qit_solver.p6_s5_stage1a_real_host_ops import HumanOperationApproval, Stage1ARealHostOps
    class NoCommandRunner:
        mock_only = True
        def run(self, argv):
            raise AssertionError("command forbidden")
    approval = HumanOperationApproval("human244", IDENTITY.operation_id, IDENTITY.unit_name, 1000, 20, True)
    return Stage1ARealHostOps(runner=NoCommandRunner(), enabled=True, approval=approval,
                              uid_fn=lambda: 1000, monotonic_fn=lambda: 10)


@pytest.mark.parametrize("failure", ["timeout", "eof", "enoent", "permission", "missing_key",
                                    "provenance", "wrong_root", "oversize", "close"])
def test_integrated_fake_errors_abort_and_close(failure):
    source = Source(records())
    if failure in ("timeout", "eof", "enoent", "permission"):
        source.error = {"timeout": TimeoutError(), "eof": EOFError(),
                        "enoent": FileNotFoundError(), "permission": PermissionError()}[failure]
    elif failure == "missing_key":
        source.values.pop("bus")
    elif failure == "provenance":
        source.override["manager"] = FakeRead("fake:bus", 1000, IDENTITY.unit_name,
                                               IDENTITY.operation_id, source.values["manager"])
    elif failure == "wrong_root":
        source.values["ledger"]["root"] = "/run/user/1000/qit/stage1a-once"
    elif failure == "oversize":
        source.values["inventory"]["unknown"] = "x" * 9000
    elif failure == "close":
        source.close_error = OSError("fake close")
    provider = UbuntuFakeReadonlyProvider(source, layout=LAYOUT)
    result = _approved_mock_ops().readonly_snapshot_preflight(IDENTITY, provider)
    assert (result.status, result.slot_release, result.evidence_class) == (
        "ABORT", "NO_SLOT_RELEASE", "REAL_OS_UNVERIFIED")
    assert source.closed
    with pytest.raises(FakeProbeBlocked):
        provider.read_snapshot(IDENTITY)
    # A second close must not access the source again, even after its first close failed.
    provider.close()


def test_synthetic_layout_cannot_be_redirected():
    for home in ("/run/user/1000", "/home/real-user", "/synthetic/home/uid-1000/../other"):
        with pytest.raises(FakeProbeBlocked):
            FakeHostLayout(1000, home)
    values = records()
    values["cgroup"]["user_path"] = "/sys/fs/cgroup/user.slice/user-1001.slice/user@1001.service"
    with pytest.raises(FakeProbeBlocked):
        run(values)
