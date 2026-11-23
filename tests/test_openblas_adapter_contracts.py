"""Pure in-memory mock and negative contract tests for Issue #155 Package A.

STRICT SAFETY INVARIANT (PACKAGE_A_ONLY / NO_OS_CALL / MOCK_ONLY):
- Never launches a real subprocess, worker, solver, HTTP server, or TestClient.
- Never reads host `/proc`, never probes the filesystem, never sends OS signals,
  never touches watchdog/LD_DEBUG/RLIMIT_AS/cgroup/systemd/D-Bus/Stage 1A or network.
- All tests operate strictly on pure in-memory data structures and inert/fake objects.
"""
from __future__ import annotations

import pytest

from qit_solver import openblas_adapter_contracts as ac
from qit_solver import openblas_mock_validation as mv


def _make_pure_fake_telemetry(pid: int = 21001) -> mv.FakeRunTelemetry:
    spawn = mv.FakeProcStatSample(pid=pid, pgid=pid, starttime_ticks=60000 + pid)
    return mv.FakeRunTelemetry(
        spawn_stat=spawn,
        pre_signal_stat=spawn,
        wall_seconds=0.2,
        exit_code=1,
        stdout_text='{"status":"error","kind":"invalid_input"}',
        stderr_text="",
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
        observed_matched_libraries=(),
        residual_children_count=0,
    )


# ---------------------------------------------------------------------------
# 1. Fail-Closed Defaults & Canonical Gate Constants
# ---------------------------------------------------------------------------


def test_canonical_gate_constants_and_defaults_are_fail_closed():
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN == "PILOT_RESOURCE_ISOLATION_UNPROVEN"
    assert ac.CONTAINER_LIFECYCLE_UNPROVEN == "CONTAINER_LIFECYCLE_UNPROVEN"
    assert ac.ENV_PARITY_UNPROVEN == "ENV_PARITY_UNPROVEN"
    assert ac.DESIGN_NOT_READY == "DESIGN_NOT_READY"
    assert ac.NO_LIVE_GO == "NO_LIVE_GO"

    default_profile = ac.IsolationProfile()
    assert default_profile.tier == ac.ISOLATION_TIER_UNSELECTED
    assert default_profile.pilot_host_shared is True
    assert default_profile.stage1a_reused is False
    profile_gates = default_profile.blocking_gates()
    assert ac.DESIGN_NOT_READY in profile_gates
    assert ac.NO_LIVE_GO in profile_gates
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in profile_gates

    default_contract = ac.AdapterPreflightContract()
    evaluation = default_contract.evaluate_contract()
    assert evaluation.contract_valid is False
    assert evaluation.gate_status == ac.DESIGN_NOT_READY
    assert evaluation.live_go_allowed is False
    assert evaluation.openblas_runtime_resolution == "NOT_RESOLVED"
    assert evaluation.openblas_runtime_resolution_detail == "NOT_RESOLVED / DYNAMIC_VALIDATION_REQUIRED"
    assert evaluation.real_runtime_resolved is False
    assert ac.DESIGN_NOT_READY in evaluation.blocking_gates
    assert ac.NO_LIVE_GO in evaluation.blocking_gates
    assert ac.LIVE_RUN_NOT_AUTHORIZED in evaluation.blocking_gates


# ---------------------------------------------------------------------------
# 2. Unsupported & Unproven Isolation Profiles -> DESIGN_NOT_READY / NO_LIVE_GO
# ---------------------------------------------------------------------------


def test_unsupported_isolation_tier_is_design_not_ready_and_no_live_go():
    profile = ac.IsolationProfile(
        tier="UNSUPPORTED_CUSTOM_SANDBOX",
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        pilot_host_shared=False,
    )
    gates = profile.blocking_gates()
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in gates
    assert ac.DESIGN_NOT_READY in gates
    assert ac.NO_LIVE_GO in gates

    ev = ac.AdapterPreflightContract(isolation_profile=profile).evaluate_contract()
    assert ev.contract_valid is False
    assert ev.gate_status == ac.DESIGN_NOT_READY
    assert ev.live_go_allowed is False
    assert ac.NO_LIVE_GO in ev.blocking_gates


def test_bare_host_level_1_remains_unmitigated_and_no_live_go():
    profile = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_1_BARE_HOST,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        bare_host_residual_risk_exception_approved=True,
    )
    gates = profile.blocking_gates()
    assert ac.BARE_HOST_LIFECYCLE_UNMITIGATED in gates
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in gates
    assert ac.DESIGN_NOT_READY in gates
    assert ac.NO_LIVE_GO in gates


def test_rootless_container_level_2_gates_lifecycle_and_resource_isolation_separately():
    no_pid1 = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_2_ROOTLESS_CONTAINER,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        container_direct_pid1_chain_proven=False,
        container_non_stage1a_resource_limits_proven=True,
    )
    gates_no_pid1 = no_pid1.blocking_gates()
    assert ac.CONTAINER_LIFECYCLE_UNPROVEN in gates_no_pid1
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN not in gates_no_pid1
    assert ac.DESIGN_NOT_READY in gates_no_pid1
    assert ac.NO_LIVE_GO in gates_no_pid1

    no_limits = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_2_ROOTLESS_CONTAINER,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        container_direct_pid1_chain_proven=True,
        container_non_stage1a_resource_limits_proven=False,
    )
    gates_no_limits = no_limits.blocking_gates()
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in gates_no_limits
    assert ac.CONTAINER_LIFECYCLE_UNPROVEN not in gates_no_limits
    assert ac.DESIGN_NOT_READY in gates_no_limits
    assert ac.NO_LIVE_GO in gates_no_limits


def test_same_host_vm_level_3_requires_quota_and_hypervisor_cleanup():
    vm_unproven = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_3_SAME_HOST_VM,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        vm_resource_quota_and_host_reserve_proven=True,
        vm_hypervisor_cleanup_proven=False,
    )
    gates = vm_unproven.blocking_gates()
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in gates
    assert ac.DESIGN_NOT_READY in gates
    assert ac.NO_LIVE_GO in gates


def test_separate_linux_host_level_4_requires_env_parity_and_unshared_pilot_host():
    no_parity = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        remote_env_parity_proven=False,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=False,
    )
    gates_no_parity = no_parity.blocking_gates()
    assert ac.ENV_PARITY_UNPROVEN in gates_no_parity
    assert ac.DESIGN_NOT_READY in gates_no_parity
    assert ac.NO_LIVE_GO in gates_no_parity

    shared_host = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        remote_env_parity_proven=True,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=True,
    )
    gates_shared = shared_host.blocking_gates()
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in gates_shared
    assert ac.DESIGN_NOT_READY in gates_shared
    assert ac.NO_LIVE_GO in gates_shared


def test_missing_pidfd_or_pdeathsig_prerequisites_block_design_readiness():
    no_pidfd = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        pidfd_waitid_supported=False,
        pdeathsig_child_only_supported=True,
        remote_env_parity_proven=True,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=False,
    )
    assert ac.DESIGN_NOT_READY in no_pidfd.blocking_gates()
    assert ac.NO_LIVE_GO in no_pidfd.blocking_gates()

    no_pdeathsig = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=False,
        remote_env_parity_proven=True,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=False,
    )
    assert ac.DESIGN_NOT_READY in no_pdeathsig.blocking_gates()
    assert ac.NO_LIVE_GO in no_pdeathsig.blocking_gates()


# ---------------------------------------------------------------------------
# 3. Partial Observation Stays NOT_OBSERVED (Never Coerced to OBSERVED_ZERO)
# ---------------------------------------------------------------------------


def test_partial_trace_stays_not_observed_and_preserves_forbidden_library_diagnostic():
    # Truncated/incomplete trace (no `calling fini:`) with forbidden library mention
    note = ac.build_partial_trace_diagnostic_note(
        worker_pid=20001,
        trace_files_by_name={
            "ld_debug.log.20001": (
                "20001: calling init: /usr/lib/libpython3.10.so\n"
                "20001: find library=libscipy_openblas64_-99b71e71.so [0]; searching\n"
            ),
        },
        truncated=True,
    )
    assert note.openblas_maps_status == mv.MAPS_NOT_OBSERVED
    assert note.openblas_maps_match_count is None
    assert note.matched_libraries is None
    assert note.openblas_trace_complete is False
    assert note.partial_trace_diagnostic_matches == ("libscipy_openblas64_-99b71e71.so",)
    assert note.diagnostic_note is not None
    assert "NOT_OBSERVED" in note.diagnostic_note


def test_incomplete_trace_without_match_stays_not_observed_never_observed_zero():
    note = ac.build_partial_trace_diagnostic_note(
        worker_pid=20002,
        trace_files_by_name={
            "ld_debug.log.20002": "20002: transferring control: python3\n",
        },
    )
    assert note.openblas_maps_status == mv.MAPS_NOT_OBSERVED
    assert note.openblas_maps_match_count is None
    assert note.matched_libraries is None
    assert note.openblas_trace_complete is False
    assert note.partial_trace_diagnostic_matches == ()


def test_partial_trace_diagnostic_rejects_coercion_to_observed_zero_or_zero_count():
    with pytest.raises(ac.ContractValidationError, match="INCOMPLETE_TRACE_MUST_BE_NOT_OBSERVED"):
        ac.PartialTraceDiagnosticNote(
            openblas_maps_status=mv.MAPS_OBSERVED_ZERO,
            openblas_maps_match_count=0,
            matched_libraries=(),
            openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
            openblas_trace_complete=False,
        )

    with pytest.raises(ac.ContractValidationError, match="NOT_OBSERVED_COERCED_TO_NON_NULL_COUNT"):
        ac.PartialTraceDiagnosticNote(
            openblas_maps_status=mv.MAPS_NOT_OBSERVED,
            openblas_maps_match_count=0,
            matched_libraries=None,
            openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
            openblas_trace_complete=False,
        )

    with pytest.raises(ac.ContractValidationError, match="NOT_OBSERVED_MATCHED_LIBS_MUST_BE_NULL"):
        ac.PartialTraceDiagnosticNote(
            openblas_maps_status=mv.MAPS_NOT_OBSERVED,
            openblas_maps_match_count=None,
            matched_libraries=(),
            openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
            openblas_trace_complete=False,
        )


# ---------------------------------------------------------------------------
# 4. Anti-Elevation: Mock Results Can NEVER Claim OPENBLAS_RUNTIME_RESOLUTION=RESOLVED
# ---------------------------------------------------------------------------


def test_mock_result_and_contract_cannot_elevate_runtime_resolution_to_resolved():
    with pytest.raises(ac.ContractValidationError, match=ac.MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED):
        ac.assert_mock_cannot_resolve_runtime("RESOLVED")

    with pytest.raises(ac.ContractValidationError, match=ac.MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED):
        ac.AdapterCellExecutionResult(
            run_id="DYN-01",
            telemetry=_make_pure_fake_telemetry(),
            claimed_runtime_resolution="RESOLVED",
        )

    contract = ac.AdapterPreflightContract(claimed_runtime_resolution="RESOLVED")
    ev = contract.evaluate_contract()
    assert ev.contract_valid is False
    assert ev.live_go_allowed is False
    assert ev.openblas_runtime_resolution == "NOT_RESOLVED"
    assert ev.real_runtime_resolved is False
    assert ac.MOCK_CANNOT_CLAIM_RUNTIME_RESOLVED in ev.violations
    assert ac.DESIGN_NOT_READY in ev.blocking_gates
    assert ac.NO_LIVE_GO in ev.blocking_gates


def test_package_a_never_grants_live_go_even_when_all_mock_flags_are_true():
    bare_boolean_l4 = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        remote_env_parity_proven=True,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=False,
    )
    bare_ev = ac.AdapterPreflightContract(
        isolation_profile=bare_boolean_l4,
        human_design_review_approved=True,
        human_adapter_code_approved=True,
        human_static_audit_passed=True,
        human_live_run_approved=True,
    ).evaluate_contract()
    assert bare_ev.contract_valid is False
    assert bare_ev.gate_status == ac.DESIGN_NOT_READY
    assert bare_ev.live_go_allowed is False
    assert ac.EVIDENCE_REFERENCE_MISSING in bare_ev.blocking_gates
    assert ac.HUMAN_APPROVAL_REFERENCE_MISSING in bare_ev.blocking_gates

    proven_l4 = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        evidence_references=("issue-155#mock-env-parity-ref",),
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        remote_env_parity_proven=True,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=False,
    )
    contract = ac.AdapterPreflightContract(
        isolation_profile=proven_l4,
        human_design_review_approved=True,
        human_adapter_code_approved=True,
        human_static_audit_passed=True,
        human_live_run_approved=True,
        human_approval_references=("issue-155#mock-human-approval-ref",),
    )
    ev = contract.evaluate_contract()
    assert ev.contract_valid is True
    assert ev.gate_status == ac.PREFLIGHT_STATUS_CONTRACT_SATISFIED_MOCK_ONLY
    assert ev.live_go_allowed is False
    assert ev.openblas_runtime_resolution == "NOT_RESOLVED"
    assert ev.real_runtime_resolved is False
    assert ac.LIVE_RUN_NOT_AUTHORIZED in ev.blocking_gates
    assert ac.NO_LIVE_GO in ev.blocking_gates


def test_non_mock_execution_mode_is_rejected_in_package_a():
    contract = ac.AdapterPreflightContract(execution_mode="REAL_PRIMARY")
    ev = contract.evaluate_contract()
    assert ev.contract_valid is False
    assert ev.live_go_allowed is False
    assert ac.REAL_EXECUTION_MODE_NOT_AUTHORIZED in ev.violations
    assert ac.ADAPTER_CODING_NOT_AUTHORIZED in ev.blocking_gates
    assert ac.LIVE_RUN_NOT_AUTHORIZED in ev.blocking_gates
    assert ac.NO_LIVE_GO in ev.blocking_gates


# ---------------------------------------------------------------------------
# 5. Strict Data Validation: Invalid Types, Missing Fields, & Matrix Bounds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"tier": ""},
        {"tier": "   "},
        {"tier": None},
        {"tier": 4},
        {"stage1a_reused": "false"},
        {"stage1a_reused": 0},
        {"stage1a_references": ["systemd-run"]},
        {"stage1a_references": ("",)},
        {"pidfd_waitid_supported": 1},
        {"pilot_host_shared": None},
    ],
)
def test_isolation_profile_rejects_invalid_types_and_missing_fields(kwargs):
    with pytest.raises(ac.ContractValidationError):
        ac.IsolationProfile(**kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"isolation_profile": "LEVEL_4_SEPARATE_LINUX_HOST"},
        {"execution_mode": ""},
        {"protocol_doc": None},
        {"rlimit_as_bytes_allowed": ()},
        {"rlimit_as_bytes_allowed": (True, 536870912)},
        {"parent_openblas_threads_allowed": [1, 4]},
        {"malloc_arena_max": True},
        {"ld_debug_max_trace_bytes": "16MiB"},
        {"session_max_wall_seconds": float("nan")},
        {"session_max_wall_seconds": float("inf")},
        {"session_max_wall_seconds": 0.0},
        {"session_max_wall_seconds": -5.0},
        {"retry_policy": ""},
        {"stage1a_reused": 0},
        {"human_live_run_approved": "yes"},
        {"claimed_runtime_resolution": None},
    ],
)
def test_preflight_contract_rejects_invalid_types_and_missing_fields(kwargs):
    with pytest.raises(ac.ContractValidationError):
        ac.AdapterPreflightContract(**kwargs)


def test_preflight_contract_rejects_out_of_matrix_rlimit_threads_arena_and_retry():
    bad_rlimit = ac.AdapterPreflightContract(
        rlimit_as_bytes_allowed=(mv.RLIMIT_128_MIB_BYTES, 1152 * 1024 * 1024),
    ).evaluate_contract()
    assert "INVALID_RLIMIT_AS_ALLOWED_SET" in bad_rlimit.violations

    bad_threads = ac.AdapterPreflightContract(
        parent_openblas_threads_allowed=(1, 2),
    ).evaluate_contract()
    assert "INVALID_PARENT_OPENBLAS_THREADS_SET" in bad_threads.violations

    bad_arena = ac.AdapterPreflightContract(malloc_arena_max=4).evaluate_contract()
    assert "INVALID_MALLOC_ARENA_MAX" in bad_arena.violations

    bad_trace_cap = ac.AdapterPreflightContract(
        ld_debug_max_trace_bytes=mv.LD_DEBUG_MAX_TRACE_BYTES + 1,
    ).evaluate_contract()
    assert "INVALID_LD_DEBUG_MAX_TRACE_BYTES" in bad_trace_cap.violations

    bad_wall = ac.AdapterPreflightContract(session_max_wall_seconds=121.0).evaluate_contract()
    assert "SESSION_MAX_WALL_SECONDS_EXCEEDS_120S" in bad_wall.violations

    bad_retry = ac.AdapterPreflightContract(retry_policy="RETRY_1").evaluate_contract()
    assert "INVALID_RETRY_POLICY_MUST_BE_NO_RETRY" in bad_retry.violations


def test_cell_execution_result_rejects_unknown_run_id_and_invalid_types():
    with pytest.raises(ac.ContractValidationError, match="UNKNOWN_RUN_ID"):
        ac.AdapterCellExecutionResult(run_id="DYN-99", telemetry=_make_pure_fake_telemetry())

    with pytest.raises(ac.ContractValidationError, match="INVALID_TYPE:telemetry"):
        ac.AdapterCellExecutionResult(run_id="DYN-01", telemetry={"fake": True})  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 6. Default ExecutionBackend Is Completely Inert & Matches Protocol
# ---------------------------------------------------------------------------


def test_default_execution_backend_is_inert_and_implements_protocol():
    backend = ac.get_default_execution_backend()
    assert isinstance(backend, ac.InertExecutionBackend)
    assert isinstance(backend, ac.ExecutionBackend)
    assert backend.backend_id == "inert_mock_only_default"
    assert backend.execution_mode == mv.EXECUTION_MODE_MOCK_ONLY

    contract = ac.AdapterPreflightContract()
    ev = backend.preflight(contract)
    assert ev.gate_status == ac.DESIGN_NOT_READY
    assert ev.live_go_allowed is False
    assert ac.NO_LIVE_GO in ev.blocking_gates

    cell = mv.CANONICAL_MATRIX[0]
    tel = _make_pure_fake_telemetry()
    with pytest.raises(mv.InertExecutionError, match="INERT_ADAPTER_BACKEND_NO_EXECUTION"):
        backend.execute_cell(cell, contract)

    with pytest.raises(mv.InertExecutionError, match="INERT_ADAPTER_BACKEND_NO_SIGNAL"):
        backend.send_signal(21001, "SIGTERM", tel)


def test_in_memory_mock_backend_conforms_to_execution_backend_protocol():
    class _PureInMemoryMockBackend:
        @property
        def backend_id(self) -> str:
            return "pure_in_memory_test_mock"

        @property
        def execution_mode(self) -> str:
            return mv.EXECUTION_MODE_MOCK_ONLY

        def preflight(self, contract: ac.AdapterPreflightContract) -> ac.AdapterPreflightEvaluation:
            return contract.evaluate_contract()

        def execute_cell(
            self,
            cell: mv.ProtocolCell,
            contract: ac.AdapterPreflightContract,
        ) -> ac.AdapterCellExecutionResult:
            return ac.AdapterCellExecutionResult(
                run_id=cell.run_id,
                telemetry=_make_pure_fake_telemetry(),
            )

        def send_signal(
            self,
            pgid: int,
            signal_name: str,
            telemetry: mv.FakeRunTelemetry,
        ) -> mv.FakeSignalOutcome:
            return mv.FakeSignalOutcome(
                signal_name=signal_name,
                pgid=pgid,
                delivered=False,
                error_code="MOCK_NO_SIGNAL",
            )

    mock_backend = _PureInMemoryMockBackend()
    assert isinstance(mock_backend, ac.ExecutionBackend)
    result = mock_backend.execute_cell(mv.CANONICAL_MATRIX[0], ac.AdapterPreflightContract())
    assert result.run_id == "DYN-01"
    assert result.execution_mode == mv.EXECUTION_MODE_MOCK_ONLY
    assert result.claimed_runtime_resolution == "NOT_RESOLVED"


# ---------------------------------------------------------------------------
# 7. Stage 1A Reuse Remains Strictly Forbidden
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stage1a_token", ac.FORBIDDEN_STAGE1A_IDENTIFIERS)
def test_stage1a_identifiers_and_reuse_flags_are_strictly_forbidden(stage1a_token):
    assert ac.has_forbidden_stage1a_reference(stage1a_token) is True

    profile_ref = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        stage1a_references=(stage1a_token,),
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        remote_env_parity_proven=True,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=False,
    )
    gates = profile_ref.blocking_gates()
    assert ac.STAGE1A_REUSE_FORBIDDEN in gates
    assert ac.DESIGN_NOT_READY in gates
    assert ac.NO_LIVE_GO in gates

    ev = ac.AdapterPreflightContract(isolation_profile=profile_ref).evaluate_contract()
    assert ev.contract_valid is False
    assert ev.live_go_allowed is False
    assert ac.STAGE1A_REUSE_FORBIDDEN in ev.violations
    assert ac.STAGE1A_REUSE_FORBIDDEN in ev.blocking_gates


def test_stage1a_reused_flag_on_profile_or_contract_blocks_fail_closed():
    ev_contract = ac.AdapterPreflightContract(stage1a_reused=True).evaluate_contract()
    assert ev_contract.contract_valid is False
    assert ev_contract.live_go_allowed is False
    assert ac.STAGE1A_REUSE_FORBIDDEN in ev_contract.violations
    assert ac.DESIGN_NOT_READY in ev_contract.blocking_gates
    assert ac.NO_LIVE_GO in ev_contract.blocking_gates


# ---------------------------------------------------------------------------
# 8. Package A2 Hardening Negative Contract Tests (A1-1 .. A1-9, MOCK_ONLY)
# ---------------------------------------------------------------------------


def test_a1_1_missing_human_flags_or_references_keep_contract_design_not_ready():
    proven_l4 = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        evidence_references=("issue-155#mock-ref-1",),
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        remote_env_parity_proven=True,
        remote_zero_shared_fs_and_net_proven=True,
        pilot_host_shared=False,
    )
    ev_no_human_flags = ac.AdapterPreflightContract(
        isolation_profile=proven_l4,
        human_design_review_approved=False,
        human_adapter_code_approved=False,
        human_static_audit_passed=False,
        human_live_run_approved=False,
        human_approval_references=("issue-155#mock-approval-1",),
    ).evaluate_contract()
    assert ev_no_human_flags.contract_valid is False
    assert ev_no_human_flags.gate_status == ac.DESIGN_NOT_READY
    assert ev_no_human_flags.live_go_allowed is False
    assert ac.HUMAN_APPROVAL_MISSING in ev_no_human_flags.blocking_gates
    assert ac.DESIGN_NOT_READY in ev_no_human_flags.blocking_gates
    assert ac.NO_LIVE_GO in ev_no_human_flags.blocking_gates

    ev_missing_approval_ref = ac.AdapterPreflightContract(
        isolation_profile=proven_l4,
        human_design_review_approved=True,
        human_adapter_code_approved=True,
        human_static_audit_passed=True,
        human_live_run_approved=True,
        human_approval_references=(),
    ).evaluate_contract()
    assert ev_missing_approval_ref.contract_valid is False
    assert ev_missing_approval_ref.gate_status == ac.DESIGN_NOT_READY
    assert ev_missing_approval_ref.live_go_allowed is False
    assert ac.HUMAN_APPROVAL_REFERENCE_MISSING in ev_missing_approval_ref.blocking_gates

    unreferenced_l2 = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_2_ROOTLESS_CONTAINER,
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        container_direct_pid1_chain_proven=True,
        container_non_stage1a_resource_limits_proven=True,
        pilot_host_shared=True,
    )
    l2_gates = unreferenced_l2.blocking_gates()
    assert ac.EVIDENCE_REFERENCE_MISSING in l2_gates
    assert ac.DESIGN_NOT_READY in l2_gates
    assert ac.NO_LIVE_GO in l2_gates


def test_a1_2_same_host_tiers_reject_unshared_pilot_host_claim_and_document_semantics():
    l2_unshared = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_2_ROOTLESS_CONTAINER,
        evidence_references=("issue-155#mock-l2-ref",),
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        container_direct_pid1_chain_proven=True,
        container_non_stage1a_resource_limits_proven=True,
        pilot_host_shared=False,
    )
    l2_gates = l2_unshared.blocking_gates()
    assert ac.SAME_HOST_TIER_CANNOT_CLAIM_UNSHARED_PILOT_HOST in l2_gates
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in l2_gates
    assert ac.DESIGN_NOT_READY in l2_gates
    assert ac.NO_LIVE_GO in l2_gates

    l3_unshared = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_3_SAME_HOST_VM,
        evidence_references=("issue-155#mock-l3-ref",),
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        vm_resource_quota_and_host_reserve_proven=True,
        vm_hypervisor_cleanup_proven=True,
        pilot_host_shared=False,
    )
    l3_gates = l3_unshared.blocking_gates()
    assert ac.SAME_HOST_TIER_CANNOT_CLAIM_UNSHARED_PILOT_HOST in l3_gates
    assert ac.PILOT_RESOURCE_ISOLATION_UNPROVEN in l3_gates
    assert ac.DESIGN_NOT_READY in l3_gates
    assert ac.NO_LIVE_GO in l3_gates

    l3_shared = ac.IsolationProfile(
        tier=ac.ISOLATION_TIER_3_SAME_HOST_VM,
        evidence_references=("issue-155#mock-l3-ref",),
        pidfd_waitid_supported=True,
        pdeathsig_child_only_supported=True,
        vm_resource_quota_and_host_reserve_proven=True,
        vm_hypervisor_cleanup_proven=True,
        pilot_host_shared=True,
    )
    assert "SAME_PHYSICAL_HOST_SHARED" in l3_shared.pilot_host_sharing_semantics()
    assert "zero pilot impact cannot be claimed" in l3_shared.to_dict()["pilot_host_sharing_semantics"]


def test_a1_3_partial_trace_diagnostic_matches_rejected_on_observed_zero_and_complete_trace():
    with pytest.raises(
        ac.ContractValidationError,
        match="OBSERVED_ZERO_CONTRADICTS_PARTIAL_DIAGNOSTIC_MATCHES",
    ):
        ac.PartialTraceDiagnosticNote(
            openblas_maps_status=mv.MAPS_OBSERVED_ZERO,
            openblas_maps_match_count=0,
            matched_libraries=(),
            openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
            openblas_trace_complete=True,
            partial_trace_diagnostic_matches=("libscipy_openblas64_.so",),
        )

    with pytest.raises(
        ac.ContractValidationError,
        match="COMPLETE_TRACE_MUST_NOT_CARRY_PARTIAL_DIAGNOSTIC_MATCHES",
    ):
        ac.PartialTraceDiagnosticNote(
            openblas_maps_status=mv.MAPS_OBSERVED_MATCH,
            openblas_maps_match_count=1,
            matched_libraries=("libscipy_openblas64_.so",),
            openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
            openblas_trace_complete=True,
            partial_trace_diagnostic_matches=("libscipy_openblas64_.so",),
        )


@pytest.mark.parametrize(
    ("bad_max_bytes", "error_pattern"),
    [
        (mv.LD_DEBUG_MAX_TRACE_BYTES + 1, "must_be_between_1_and_16_mib"),
        (0, "must_be_between_1_and_16_mib"),
        (-1024, "must_be_between_1_and_16_mib"),
        (True, "INVALID_TYPE:max_bytes"),
        ("16MiB", "INVALID_TYPE:max_bytes"),
        (1024.5, "INVALID_TYPE:max_bytes"),
        (None, "INVALID_TYPE:max_bytes"),
    ],
)
def test_a1_4_build_partial_trace_diagnostic_note_enforces_max_bytes_bounds_and_types(
    bad_max_bytes,
    error_pattern,
):
    with pytest.raises(ac.ContractValidationError, match=error_pattern):
        ac.build_partial_trace_diagnostic_note(
            worker_pid=20003,
            trace_files_by_name={"ld_debug.log.20003": "20003: calling fini:\n"},
            max_bytes=bad_max_bytes,  # type: ignore[arg-type]
        )


def test_a1_5_runtime_checkable_protocol_is_not_security_boundary_and_rejects_spoofed_backend():
    class _SpoofedRealModeBackend:
        backend_id = "spoofed_real_backend"
        execution_mode = "REAL_PRIMARY"

        def preflight(self, contract):
            return contract.evaluate_contract()

        def execute_cell(self, cell, contract):
            return None

        def send_signal(self, pgid, signal_name, telemetry):
            return None

    spoofed = _SpoofedRealModeBackend()
    # Demonstrates why `@runtime_checkable` `isinstance()` alone is NOT a security boundary
    assert isinstance(spoofed, ac.ExecutionBackend) is True
    with pytest.raises(ac.ContractValidationError, match=ac.REAL_EXECUTION_MODE_NOT_AUTHORIZED):
        ac.validate_package_a_backend_boundary(spoofed)

    class _NonInertMockBackend:
        backend_id = "non_inert_in_memory_mock"
        execution_mode = mv.EXECUTION_MODE_MOCK_ONLY

        def preflight(self, contract):
            return contract.evaluate_contract()

        def execute_cell(self, cell, contract):
            return None

        def send_signal(self, pgid, signal_name, telemetry):
            return None

    non_inert = _NonInertMockBackend()
    assert isinstance(non_inert, ac.ExecutionBackend) is True
    with pytest.raises(ac.ContractValidationError, match=ac.REAL_BACKEND_INJECTION_FORBIDDEN):
        ac.validate_package_a_backend_boundary(non_inert)
    ac.validate_package_a_backend_boundary(non_inert, allow_non_inert_mock=True)

    class _Stage1ABackend:
        backend_id = "systemd-run-backend"
        execution_mode = mv.EXECUTION_MODE_MOCK_ONLY

        def preflight(self, contract):
            return contract.evaluate_contract()

        def execute_cell(self, cell, contract):
            return None

        def send_signal(self, pgid, signal_name, telemetry):
            return None

    with pytest.raises(ac.ContractValidationError, match=ac.STAGE1A_REUSE_FORBIDDEN):
        ac.validate_package_a_backend_boundary(_Stage1ABackend(), allow_non_inert_mock=True)

    default_backend = ac.get_default_execution_backend()
    ac.validate_package_a_backend_boundary(default_backend)


def test_a1_5_inert_backend_subclass_override_is_rejected_fail_closed():
    class _NonInertSubclass(ac.InertExecutionBackend):
        # Inherits backend_id="inert_mock_only_default" and execution_mode="MOCK_ONLY"
        # but overrides inert execution/signaling methods with non-inert behavior.
        def execute_cell(self, cell, contract):
            return ac.AdapterCellExecutionResult(
                run_id=cell.run_id,
                telemetry=_make_pure_fake_telemetry(),
            )

        def send_signal(self, pgid, signal_name, telemetry):
            return mv.FakeSignalOutcome(
                signal_name=signal_name,
                pgid=pgid,
                delivered=False,
                error_code="SUBCLASS_OVERRIDE_MOCK",
            )

    subclass_backend = _NonInertSubclass()
    assert isinstance(subclass_backend, ac.InertExecutionBackend) is True
    assert type(subclass_backend) is not ac.InertExecutionBackend
    assert subclass_backend.backend_id == "inert_mock_only_default"
    assert subclass_backend.execution_mode == mv.EXECUTION_MODE_MOCK_ONLY

    with pytest.raises(ac.ContractValidationError, match=ac.REAL_BACKEND_INJECTION_FORBIDDEN):
        ac.validate_package_a_backend_boundary(subclass_backend)

    # Instance-level method shadowing on an InertExecutionBackend instance is also rejected
    patched_inert = ac.InertExecutionBackend()
    patched_inert.execute_cell = lambda cell, contract: None  # type: ignore[method-assign]
    with pytest.raises(ac.ContractValidationError, match=ac.REAL_BACKEND_INJECTION_FORBIDDEN):
        ac.validate_package_a_backend_boundary(patched_inert)

    # Pure test-only escape hatch still allows explicit mock injection (never a security guarantee)
    ac.validate_package_a_backend_boundary(subclass_backend, allow_non_inert_mock=True)


def test_partial_trace_single_line_selects_matching_forbidden_so_or_safe_fallback():
    # Unrelated earlier `.so` token (`libpython3.10.so`) must NOT shadow `libopenblas.so.0`
    note_ordered = ac.build_partial_trace_diagnostic_note(
        worker_pid=20004,
        trace_files_by_name={
            "ld_debug.log.20004": (
                "20004: needed by /usr/lib/libpython3.10.so -> /usr/lib/libopenblas.so.0\n"
            ),
        },
        truncated=True,
    )
    assert note_ordered.openblas_maps_status == mv.MAPS_NOT_OBSERVED
    assert note_ordered.openblas_trace_complete is False
    assert note_ordered.partial_trace_diagnostic_matches == ("libopenblas.so.0",)
    assert "libpython3.10.so" not in note_ordered.partial_trace_diagnostic_matches

    # When no `.so` token matches the forbidden pattern, preserve the safe pattern name
    note_no_matching_so = ac.build_partial_trace_diagnostic_note(
        worker_pid=20005,
        trace_files_by_name={
            "ld_debug.log.20005": (
                "20005: calling init: /usr/lib/libpython3.10.so; "
                "search path=/venv/site-packages/numpy/core\n"
            ),
        },
        truncated=True,
    )
    assert note_no_matching_so.openblas_maps_status == mv.MAPS_NOT_OBSERVED
    assert note_no_matching_so.openblas_trace_complete is False
    assert note_no_matching_so.partial_trace_diagnostic_matches == ("numpy",)
    assert "libpython3.10.so" not in note_no_matching_so.partial_trace_diagnostic_matches

    # When multiple distinct `.so` tokens match ambiguously on one line, fall back to pattern name
    note_ambiguous = ac.build_partial_trace_diagnostic_note(
        worker_pid=20006,
        trace_files_by_name={
            "ld_debug.log.20006": (
                "20006: trying /opt/a/libopenblas_a.so and /opt/b/libopenblas_b.so\n"
            ),
        },
        truncated=True,
    )
    assert note_ambiguous.openblas_maps_status == mv.MAPS_NOT_OBSERVED
    assert note_ambiguous.openblas_trace_complete is False
    assert note_ambiguous.partial_trace_diagnostic_matches == ("libopenblas",)


def test_a1_6_stage1a_in_tier_appears_in_both_blocking_gates_and_violations():
    profile = ac.IsolationProfile(tier="systemd-run")
    ev = ac.AdapterPreflightContract(isolation_profile=profile).evaluate_contract()
    assert ev.contract_valid is False
    assert ev.live_go_allowed is False
    assert ac.STAGE1A_REUSE_FORBIDDEN in ev.blocking_gates
    assert ac.STAGE1A_REUSE_FORBIDDEN in ev.violations
    assert ac.DESIGN_NOT_READY in ev.blocking_gates
    assert ac.NO_LIVE_GO in ev.blocking_gates


@pytest.mark.parametrize(
    "variant",
    [
        "/sys/fs//cgroup",
        "\\sys\\fs\\\\cgroup",
        "org.freedesktop.systemd1",
        "/run/systemd",
        "/run//systemd/user",
        "systemd_run",
        "cgroup.procs",
        "cgroup.kill",
        "memory.max",
        "stage1a",
        "stage_1a",
        "stage-1a",
        "host_claim",
        "host-claim",
    ],
)
def test_a1_7_stage1a_variant_detection_catches_blind_spots(variant):
    assert ac.has_forbidden_stage1a_reference(variant) is True


@pytest.mark.parametrize("bad_input", [None, 123, True, ["systemd-run"]])
def test_a1_7_stage1a_reference_check_fails_closed_on_non_str(bad_input):
    with pytest.raises(ac.ContractValidationError, match="INVALID_TYPE:text:expected_str"):
        ac.has_forbidden_stage1a_reference(bad_input)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "legitimate_value",
    [
        ac.ISOLATION_TIER_UNSELECTED,
        ac.ISOLATION_TIER_1_BARE_HOST,
        ac.ISOLATION_TIER_2_ROOTLESS_CONTAINER,
        ac.ISOLATION_TIER_3_SAME_HOST_VM,
        ac.ISOLATION_TIER_4_SEPARATE_LINUX_HOST,
        ac.ADAPTER_DESIGN_DOC_PATH,
        mv.PROTOCOL_DOC_PATH,
        "inert_mock_only_default",
        "issue-155#comment-7108574935",
    ],
)
def test_a1_7_stage1a_reference_check_has_no_false_positives_on_legitimate_constants(
    legitimate_value,
):
    assert ac.has_forbidden_stage1a_reference(legitimate_value) is False


def test_a1_8_cell_execution_result_rejects_invalid_fake_telemetry_and_trace_mismatch():
    spawn = mv.FakeProcStatSample(pid=21010, pgid=21010, starttime_ticks=81010)

    bad_negative_wall = mv.FakeRunTelemetry(spawn_stat=spawn, wall_seconds=-0.5)
    with pytest.raises(ac.ContractValidationError, match="INVALID_TELEMETRY:wall_seconds"):
        ac.AdapterCellExecutionResult(run_id="DYN-01", telemetry=bad_negative_wall)

    bad_arena = mv.FakeRunTelemetry(spawn_stat=spawn, wall_seconds=0.2, malloc_arena_max=4)
    with pytest.raises(ac.ContractValidationError, match="INVALID_TELEMETRY:malloc_arena_max"):
        ac.AdapterCellExecutionResult(run_id="DYN-01", telemetry=bad_arena)

    bad_arena_bool = mv.FakeRunTelemetry(
        spawn_stat=spawn,
        wall_seconds=0.2,
        malloc_arena_max=True,  # type: ignore[arg-type]
    )
    with pytest.raises(ac.ContractValidationError, match="INVALID_TELEMETRY:malloc_arena_max"):
        ac.AdapterCellExecutionResult(run_id="DYN-01", telemetry=bad_arena_bool)

    bad_watchdog = mv.FakeRunTelemetry(
        spawn_stat=spawn,
        wall_seconds=0.2,
        watchdog_status="UNKNOWN_WATCHDOG",
    )
    with pytest.raises(ac.ContractValidationError, match="INVALID_TELEMETRY:watchdog_status"):
        ac.AdapterCellExecutionResult(run_id="DYN-01", telemetry=bad_watchdog)

    bad_residual = mv.FakeRunTelemetry(
        spawn_stat=spawn,
        wall_seconds=0.2,
        residual_children_count=-1,
    )
    with pytest.raises(
        ac.ContractValidationError,
        match="INVALID_TELEMETRY:residual_children_count",
    ):
        ac.AdapterCellExecutionResult(run_id="DYN-01", telemetry=bad_residual)

    # Contradictory trace_diagnostic: telemetry is incomplete (NOT_OBSERVED) vs OBSERVED_ZERO note
    incomplete_tel = mv.FakeRunTelemetry(
        spawn_stat=spawn,
        wall_seconds=0.2,
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=False,
        observed_matched_libraries=None,
    )
    contradicting_zero_note = ac.PartialTraceDiagnosticNote(
        openblas_maps_status=mv.MAPS_OBSERVED_ZERO,
        openblas_maps_match_count=0,
        matched_libraries=(),
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=True,
    )
    with pytest.raises(ac.ContractValidationError, match="TRACE_DIAGNOSTIC_MISMATCH"):
        ac.AdapterCellExecutionResult(
            run_id="DYN-01",
            telemetry=incomplete_tel,
            trace_diagnostic=contradicting_zero_note,
        )

    # Consistent incomplete telemetry + partial trace note stays NOT_RESOLVED / MOCK_ONLY
    consistent_partial_note = ac.PartialTraceDiagnosticNote(
        openblas_maps_status=mv.MAPS_NOT_OBSERVED,
        openblas_maps_match_count=None,
        matched_libraries=None,
        openblas_trace_source=mv.TRACE_SOURCE_LD_DEBUG,
        openblas_trace_complete=False,
        partial_trace_diagnostic_matches=("libscipy_openblas64_.so",),
        diagnostic_note="PARTIAL_TRACE_FORBIDDEN_LIBRARY_SIGNAL_PRESERVED",
    )
    valid_res = ac.AdapterCellExecutionResult(
        run_id="DYN-01",
        telemetry=incomplete_tel,
        trace_diagnostic=consistent_partial_note,
    )
    assert valid_res.execution_mode == mv.EXECUTION_MODE_MOCK_ONLY
    assert valid_res.claimed_runtime_resolution == "NOT_RESOLVED"


def test_a1_9_preflight_contract_rejects_duplicate_sets_and_enforces_design_bounds():
    dup_rlimit = ac.AdapterPreflightContract(
        rlimit_as_bytes_allowed=(
            mv.RLIMIT_128_MIB_BYTES,
            mv.RLIMIT_128_MIB_BYTES,
            mv.RLIMIT_512_MIB_BYTES,
        ),
    ).evaluate_contract()
    assert dup_rlimit.contract_valid is False
    assert "INVALID_RLIMIT_AS_ALLOWED_SET" in dup_rlimit.violations

    dup_threads = ac.AdapterPreflightContract(
        parent_openblas_threads_allowed=(1, 1, 4),
    ).evaluate_contract()
    assert dup_threads.contract_valid is False
    assert "INVALID_PARENT_OPENBLAS_THREADS_SET" in dup_threads.violations

    bad_p1 = ac.AdapterPreflightContract(p1_watchdog_timeout_seconds=10.1).evaluate_contract()
    assert bad_p1.contract_valid is False
    assert "P1_WATCHDOG_TIMEOUT_EXCEEDS_10S" in bad_p1.violations

    bad_p2 = ac.AdapterPreflightContract(p2_watchdog_timeout_seconds=15.1).evaluate_contract()
    assert bad_p2.contract_valid is False
    assert "P2_WATCHDOG_TIMEOUT_EXCEEDS_15S" in bad_p2.violations

    bad_cells = ac.AdapterPreflightContract(matrix_cell_count=9).evaluate_contract()
    assert bad_cells.contract_valid is False
    assert "INVALID_MATRIX_CELL_COUNT_MUST_BE_8" in bad_cells.violations

    bad_repeats = ac.AdapterPreflightContract(repeats_per_cell=2).evaluate_contract()
    assert bad_repeats.contract_valid is False
    assert "INVALID_REPEATS_PER_CELL_MUST_BE_1" in bad_repeats.violations

    bad_stream_over = ac.AdapterPreflightContract(
        stdout_stderr_max_bytes=ac.STREAM_CAPTURE_MAX_BYTES + 1,
    ).evaluate_contract()
    assert bad_stream_over.contract_valid is False
    assert "INVALID_STDOUT_STDERR_MAX_BYTES" in bad_stream_over.violations

    bad_stream_zero = ac.AdapterPreflightContract(
        stdout_stderr_max_bytes=0,
    ).evaluate_contract()
    assert bad_stream_zero.contract_valid is False
    assert "INVALID_STDOUT_STDERR_MAX_BYTES" in bad_stream_zero.violations

    # Existing 512 MiB production limit constant remains unchanged
    assert mv.RLIMIT_512_MIB_BYTES == 512 * 1024 * 1024
