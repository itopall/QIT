"""Processless, networkless fake-runner checks for the inert real host API."""
import pytest

from qit_solver.p6_s5_stage1a_contract import OperationIdentity
from qit_solver.p6_s5_stage1a_real_host_ops import (
    HumanOperationApproval, RealHostBlocked, Stage1ARealHostOps,
)


class FakeRunner:
    mock_only = True
    def __init__(self, outputs=()):
        self.outputs = iter(outputs)
        self.calls = []

    def run(self, argv):
        self.calls.append(tuple(argv))
        return next(self.outputs)


def setup(*, enabled=True, approval=None, outputs=()):
    identity = OperationIdentity("op-236", "qit-stage1a-236.service", 1000)
    if approval is None:
        approval = HumanOperationApproval("human-236", identity.operation_id,
                                          identity.unit_name, identity.uid, 20, True)
    runner = FakeRunner(outputs)
    ops = Stage1ARealHostOps(runner=runner, enabled=enabled, approval=approval,
                             uid_fn=lambda: 1000, monotonic_fn=lambda: 10)
    return ops, identity, runner


def test_default_off_and_no_approval_never_touch_runner():
    ops = Stage1ARealHostOps(runner=FakeRunner())
    with pytest.raises(RealHostBlocked):
        ops.launch(OperationIdentity("op", "qit-stage1a.service", 1000))
    for changed in (dict(approval_id=""), dict(operation_id="other"),
                    dict(unit_name="other.service"), dict(uid=1001),
                    dict(expires_monotonic=9), dict(explicit_real_host_approval=False)):
        base = dict(approval_id="human", operation_id="op-236",
                    unit_name="qit-stage1a-236.service", uid=1000,
                    expires_monotonic=20, explicit_real_host_approval=True)
        base.update(changed)
        ops, identity, runner = setup(approval=HumanOperationApproval(**base))
        with pytest.raises(RealHostBlocked):
            ops.launch(identity)
        assert runner.calls == []


def test_preflight_fake_runner_and_fail_closed():
    ops, identity, runner = setup(outputs=("running", "cgroup2fs", "memory pids", "not-found", ""))
    result = ops.readonly_preflight(identity)
    assert result.status == "PREFLIGHT_PARTIAL_READONLY"
    assert result.detail == "NOT_READY_FOR_LIVE"
    assert len(runner.calls) == 5


def test_root_controllers_do_not_prove_delegation_socket_or_ledger():
    # Runner reports favorable sampled facts, but supplies no per-UID
    # delegation, bus socket or global ledger proof at all.
    ops, identity, runner = setup(outputs=("running", "cgroup2fs", "memory pids", "not-found", ""))
    result = ops.readonly_preflight(identity)
    assert (result.status, result.detail, result.slot_release) == (
        "PREFLIGHT_PARTIAL_READONLY", "NOT_READY_FOR_LIVE", "NO_SLOT_RELEASE")
    assert len(runner.calls) == 5
    ops, identity, runner = setup(outputs=("degraded", "cgroup2fs", "memory pids", "not-found", ""))
    assert ops.readonly_preflight(identity).status == "ABORT"
    assert len(runner.calls) == 5


def test_launch_stays_inert_and_one_shot():
    ops, identity, runner = setup()
    with pytest.raises(RealHostBlocked, match="ledger claim unavailable"):
        ops.launch(identity)
    with pytest.raises(RealHostBlocked, match="SINGLE_SHOT"):
        ops.launch(identity)
    assert runner.calls == []
    assert Stage1ARealHostOps.fixed_ledger_root(1000).as_posix().endswith("/.local/state/qit/stage1a-once")
    fresh, identity, runner = setup()
    assert fresh.planned_argv(identity)[-2:] == ("/bin/sleep", "20")
    assert runner.calls == []


@pytest.mark.parametrize("expiry", [float("nan"), float("inf"), -float("inf"),
                                      True, "20", None, -1, 10, 71, 10**100])
def test_invalid_expiry_blocks_all_runner_calls(expiry):
    approval = HumanOperationApproval("human", "op-236", "qit-stage1a-236.service",
                                      1000, expiry, True)
    ops, identity, runner = setup(approval=approval)
    with pytest.raises(RealHostBlocked, match="NO_MUTATION"):
        ops.readonly_preflight(identity)
    assert runner.calls == []


@pytest.mark.parametrize("clock", [float("nan"), float("inf"), -float("inf"),
                                     True, "10", None, -1, 100])
def test_invalid_clock_blocks_all_runner_calls(clock):
    ops, identity, runner = setup()
    ops._monotonic = lambda: clock
    with pytest.raises(RealHostBlocked, match="NO_MUTATION"):
        ops.readonly_preflight(identity)
    assert runner.calls == []


def test_whitespace_approval_and_non_mock_runner_blocked():
    approval = HumanOperationApproval("  ", "op-236", "qit-stage1a-236.service",
                                      1000, 20, True)
    ops, identity, runner = setup(approval=approval)
    with pytest.raises(RealHostBlocked):
        ops.readonly_preflight(identity)
    assert runner.calls == []
    runner.mock_only = False
    with pytest.raises(RealHostBlocked):
        ops.launch(identity)
    assert runner.calls == []


def test_plan_requires_exact_approval():
    ops, identity, runner = setup(approval=HumanOperationApproval(
        "human", "op-236", "other.service", 1000, 20, True))
    with pytest.raises(RealHostBlocked):
        ops.planned_argv(identity)
    assert runner.calls == []
