"""P6/S5/S2-h — tamamen ağsız/süreçsiz saf fonksiyon testleri."""
from dataclasses import replace

import pytest

from qit_solver.smoke_resource_candidate import (
    CANDIDATE_AS_MIB,
    CURRENT_SMOKE_AS_MIB,
    ResourceEvidence,
    assess_resource_candidate,
    proposed_worker_environment,
)


def _synthetic_evidence():
    """Tamamen sentetik örnek, gerçek host ölçümü ya da insan onayı değildir."""
    return ResourceEvidence(
        host_memory_capacity_mib=8192,
        host_cpu_count=4,
        memory_controller_delegated=True,
        pids_controller_delegated=True,
        cpu_controller_delegated=False,
        physical_memory_limit_mib=384,
        cpu_budget_seconds=10,
        process_group_cleanup_verified=True,
        cgroup_descendant_containment_verified=True,
        operator_approved_resource_profile=True,
    )


def test_default_is_fail_closed_without_host_data_or_human_approval():
    result = assess_resource_candidate(ResourceEvidence())
    assert result.status == "BLOCKED"
    assert "RESOURCE_PROFILE_NOT_APPROVED" in result.blockers
    assert "HOST_MEMORY_NOT_VERIFIED" in result.blockers
    assert "CGROUP_MEMORY_DELEGATION_UNVERIFIED" in result.blockers
    assert result.is_execution_authorized is False


def test_both_layers_must_match_candidate():
    ev = _synthetic_evidence()
    for server, worker in ((512, 1152), (1152, 512), (1024, 1152), (1152, 1024)):
        result = assess_resource_candidate(ev, uvicorn_as_mib=server, http_worker_as_mib=worker)
        assert result.status == "BLOCKED"
        assert "AS_LIMITS_MUST_MATCH_APPROVED_CANDIDATE_ON_BOTH_LEVELS" in result.blockers


def test_never_raises_current_512_mib_main_limit():
    result = assess_resource_candidate(_synthetic_evidence())
    assert result.candidate_uvicorn_as_mib == CANDIDATE_AS_MIB == 1152
    assert result.candidate_http_worker_as_mib == 1152
    assert result.baseline_smoke_as_mib == CURRENT_SMOKE_AS_MIB == 512
    assert result.is_execution_authorized is False


@pytest.mark.parametrize("host", ["0.0.0.0", "localhost", "::1", "192.168.0.10"])
def test_only_literal_loopback(host):
    result = assess_resource_candidate(_synthetic_evidence(), host=host)
    assert "HOST_MUST_BE_LITERAL_LOOPBACK" in result.blockers


@pytest.mark.parametrize("posts,health", [(3, 0), (2, 1), (108, 0), (1, 1)])
def test_scope_prevents_extra_http_and_108_pilot(posts, health):
    result = assess_resource_candidate(_synthetic_evidence(), max_posts=posts, health_gets=health)
    assert "HTTP_SCOPE_VIOLATION" in result.blockers


def test_first_failure_policy_and_request_budget_are_documented():
    result = assess_resource_candidate(_synthetic_evidence(), max_posts=2, health_gets=0)
    assert result.status == "DESIGN_CHECK_PASS_NOT_EXECUTION_AUTHORIZATION"
    assert result.is_execution_authorized is False


@pytest.mark.parametrize("times", [(6.0, 6.0, 15.0), (5.0, 10.0, 15.0), (5.0, 6.0, 30.0)])
def test_time_budgets_cannot_be_silently_changed(times):
    result = assess_resource_candidate(
        _synthetic_evidence(),
        solver_seconds=times[0], startup_seconds=times[1], socket_seconds=times[2],
    )
    assert "TIME_BUDGET_CHANGED" in result.blockers


def test_cgroup_undelgated_is_blocked_and_not_silently_fallback():
    ev = replace(_synthetic_evidence(), memory_controller_delegated=False)
    result = assess_resource_candidate(ev)
    assert result.status == "BLOCKED"
    assert "CGROUP_MEMORY_DELEGATION_UNVERIFIED" in result.blockers


def test_cpu_controller_missing_not_misrepresented_as_cgroup_cpu_quota():
    ev = replace(_synthetic_evidence(), cpu_controller_delegated=False)
    result = assess_resource_candidate(ev)
    assert result.is_execution_authorized is False
    # CPU bütçesi POSIX RLIMIT_CPU tasarım adayıdır; uygulanmış cgroup kotası değildir.
    assert result.cpu_budget_seconds == 10


def test_host_memory_and_cpu_must_be_verified():
    ev = replace(_synthetic_evidence(), host_memory_capacity_mib=None, host_cpu_count=None)
    result = assess_resource_candidate(ev)
    assert "HOST_MEMORY_NOT_VERIFIED" in result.blockers
    assert "HOST_CPU_NOT_VERIFIED" in result.blockers


def test_physical_limit_must_not_exceed_host_capacity():
    ev = replace(_synthetic_evidence(), host_memory_capacity_mib=256)
    result = assess_resource_candidate(ev)
    assert "PHYSICAL_MEMORY_LIMIT_EXCEEDS_HOST_BUDGET" in result.blockers


def test_descendant_containment_and_cleanup_fail_closed():
    ev = replace(_synthetic_evidence(), process_group_cleanup_verified=False,
                 cgroup_descendant_containment_verified=False)
    result = assess_resource_candidate(ev)
    assert "WORKER_GROUP_CLEANUP_UNVERIFIED" in result.blockers
    assert "CGROUP_DESCENDANT_CONTAINMENT_UNVERIFIED" in result.blockers


def test_resource_profile_needs_separate_human_approval():
    ev = replace(_synthetic_evidence(), operator_approved_resource_profile=False)
    result = assess_resource_candidate(ev)
    assert "RESOURCE_PROFILE_NOT_APPROVED" in result.blockers


def test_worker_env_is_only_a_returned_dictionary(monkeypatch):
    import os
    monkeypatch.delenv("QIT_HTTP_SOLVER_MEMORY_MB", raising=False)
    env = proposed_worker_environment()
    assert env == {"QIT_HTTP_SOLVER_MEMORY_MB": "1152", "QIT_HTTP_SOLVER_MAX_ACTIVE": "1"}
    assert "QIT_HTTP_SOLVER_MEMORY_MB" not in os.environ


def test_other_unapproved_limits_are_rejected():
    with pytest.raises(ValueError):
        proposed_worker_environment(1024)
