# Task 31D-E2-R1 — Real-Evaluator Execution Boundary Security Rework Closure Report

**Status:** `ACCEPTED / CLOSED`
**Execution Class:** `SECURITY_REWORK / NON_CONSUMING_TESTS`
**Date:** 2026-10-15
**PRE_HEAD:** `8e6f37cbd09324e924c081b11514baa4edee672e`
**Governing Findings:** F-01 (Forged Reservation Token), F-02 (Temporary Ledger Bypass) from Task 31D-E2-P0 Audit.
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)

---

## 1. Executive Summary

Task 31D-E2-R1 implements strict cryptographic and durable SQLite execution boundary defenses for the Task 31D evaluator infrastructure, closing security audit findings F-01 and F-02.

**Compliance & Zero-Real-Evaluation Guarantees:**
- **F-01 Closed:** String-only reservation token check replaced by authenticated `QuantumExecutionCapability` verifying human authorization claims, git revision, fixture binding, evaluator identity, and active SQLite reservation.
- **F-02 Closed:** Temporary/mock ledgers prohibited from issuing quantum execution capabilities; canonical production ledger path verified; symlink aliases, directory symlinks, and relative-path tricks rejected.
- **Atomic One-Time Claim:** Monotonic lifecycle extended ($\text{UNUSED} \to \text{RESERVED} \to \text{CLAIMED} \to \text{COMPLETED} / \text{FAILED} / \text{RESULT_PERSISTENCE_FAILED}$) with single-winner `BEGIN IMMEDIATE` claim serialization and unique `claim_token`.
- **Zero Real Quantum Evolutions:** Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy.
- **Production SQLite Database:** `experiments/task31d/budget.sqlite3` does **NOT** exist.
- **Production Tokens & Secrets:** Exactly **0** production authorization tokens or signing secrets created.
- **Historical Ledgers:** Task 29H and Task 30D databases unchanged and verified.
- **Test Suite:** All 44 existing Task 31D-E1 tests retained; 20 new security tests added; **64/64 PASS**.

---

## 2. Findings Resolution & Evidence References

### Finding F-01: Forged Reservation Token
- **Defect:** `execute_quantum_evolution(prepared, reservation_token="dummy")` previously accepted caller-controlled strings.
- **Correction:** Replaced string-only check with `QuantumExecutionCapability` verification in [`evaluator.py`](evaluator.py#L190-L225) and [`authorization.py`](authorization.py#L75-L215).
- **Enforcement:** Evaluator verifies 9 security assertions before allocating statevectors or evolving circuits:
  1. Capability is an instance of `QuantumExecutionCapability` (strings/dicts rejected fail-closed).
  2. Single-use guard: `capability.is_consumed` is false; marked consumed during verification.
  3. Fixture binding: `capability.fixture_id == prepared["problem_id"]`.
  4. Evaluator identity: `capability.evaluator_id == FROZEN_EVALUATOR_ID` (`ideal_statevector_qaoa_p1`).
  5. Scientific configuration: $p=1, \gamma=5\pi/8, \beta=15\pi/8$.
  6. Authorization claims: experiment ID is `Task 31D-E2`, scope is `production_experiment_execution`, protocol and fixture digests match, and git revision matches current HEAD.
  7. Production ledger path: resolves to canonical `experiments/task31d/budget.sqlite3` and is not a symlink.
  8. Durable database state: reservation is committed in SQLite, state is `CLAIMED`, `claimed_at` is non-null, and `claim_token` matches disk record.
  9. Result absence: fixture does not already have a completed record in `completed_results`.

### Finding F-02: Temporary Ledger Bypass
- **Defect:** `TransferBudget("/tmp/alternate_budget.sqlite3")` did not require production authorization and could issue reservation data to an evaluator.
- **Correction:** Separated mock testing budget operations from production quantum-execution capabilities in [`budget.py`](budget.py#L340-L450).
- **Enforcement:**
  - `claim_execution_capability()` rejects any non-production database path (`BudgetSecurityError`).
  - `verify_production_ledger_path()` validates the canonical production ledger path, rejecting symlinks and relative-path trickery.
  - Temporary databases remain functional for mock testing but cannot unlock real quantum evolution.

---

## 3. Capability & Lifecycle Architecture

```
+-----------------------------------------------------------------------------------+
|                            PRODUCTION CALL CHAIN                                  |
+-----------------------------------------------------------------------------------+
| 1. Validate external human authorization artifact & HMAC-SHA256 signature         |
| 2. Validate Task 31A manifest and Task 31B fixture catalog SHA-256 digests        |
| 3. Validate canonical production SQLite ledger path (non-symlink, canonical path) |
| 4. Atomically commit reservation in SQLite: UNUSED -> RESERVED                    |
| 5. Atomically claim reservation in SQLite: RESERVED -> CLAIMED (mint claim_token) |
| 6. Mint & verify narrow QuantumExecutionCapability bound to fixture & claim_token |
| 7. Invoke real statevector evolution (DEFERRED TO TASK 31D-E2; MOCKS ONLY IN R1)  |
| 8. Commit numerical result transactionally to completed_results: CLAIMED->COMPLETED|
| 9. Export derived JSON from authoritative SQLite store                            |
+-----------------------------------------------------------------------------------+
```

---

## 4. Test & Verification Results

All 64 automated tests in [`test_harness.py`](test_harness.py) pass with zero warnings, zero errors, and zero quantum evaluations:

```text
============================= test session starts ==============================
collected 64 items

experiments/task31d/test_harness.py::test_01_all_32_canonical_fixture_hashes PASSED
experiments/task31d/test_harness.py::test_02_missing_fixture_rejection PASSED
experiments/task31d/test_harness.py::test_03_corrupted_payload_hash_rejection PASSED
experiments/task31d/test_harness.py::test_04_slot_uniqueness_and_coverage PASSED
experiments/task31d/test_harness.py::test_05_parameter_locking_validation PASSED
experiments/task31d/test_harness.py::test_06_candidate_structure_validation PASSED
experiments/task31d/test_harness.py::test_07_qubit_bound_enforcement PASSED
experiments/task31d/test_harness.py::test_08_onehot_count_product_validation PASSED
experiments/task31d/test_harness.py::test_09_independent_classical_oracle_validation PASSED
experiments/task31d/test_harness.py::test_10_qubo_ground_state_set_equality PASSED
experiments/task31d/test_harness.py::test_11_budget_ledger_isolation PASSED
experiments/task31d/test_harness.py::test_12_per_fixture_evaluation_cap PASSED
experiments/task31d/test_harness.py::test_13_global_32_evaluation_cap PASSED
experiments/task31d/test_harness.py::test_14_reservation_committed_before_compute_and_fail_closed PASSED
experiments/task31d/test_harness.py::test_15_forged_or_missing_authorization_rejection PASSED
experiments/task31d/test_harness.py::test_16_stale_revision_rejection PASSED
experiments/task31d/test_harness.py::test_17_production_sqlite_remains_absent PASSED
experiments/task31d/test_harness.py::test_18_historical_sqlite_invariance PASSED
experiments/task31d/test_harness.py::test_19_mock_result_schema_validation PASSED
experiments/task31d/test_harness.py::test_20_no_real_evaluator_invocation PASSED
experiments/task31d/test_harness.py::test_21_mock_evaluator_wiring_in_campaign PASSED
experiments/task31d/test_harness.py::test_22_reservation_before_computation_ordering PASSED
experiments/task31d/test_harness.py::test_23_no_statevector_construction_before_reservation PASSED
experiments/task31d/test_harness.py::test_24_sqlite_completed_result_persistence PASSED
experiments/task31d/test_harness.py::test_25_crash_after_reservation PASSED
experiments/task31d/test_harness.py::test_26_crash_after_computation_before_result_commit PASSED
experiments/task31d/test_harness.py::test_27_recovery_without_recomputation PASSED
experiments/task31d/test_harness.py::test_28_no_retry_after_incomplete_failed_evaluation PASSED
experiments/task31d/test_harness.py::test_29_json_export_regeneration_from_sqlite PASSED
experiments/task31d/test_harness.py::test_30_json_export_failure_does_not_invalidate_committed_results PASSED
experiments/task31d/test_harness.py::test_31_missing_production_authorization_rejection PASSED
experiments/task31d/test_harness.py::test_32_invalid_hmac_signature_rejection PASSED
experiments/task31d/test_harness.py::test_33_stale_git_revision_rejection PASSED
experiments/task31d/test_harness.py::test_34_incorrect_fixture_digest_rejection PASSED
experiments/task31d/test_harness.py::test_35_incorrect_evaluator_identity_rejection PASSED
experiments/task31d/test_harness.py::test_36_direct_budget_access_protection PASSED
experiments/task31d/test_harness.py::test_37_exact_sign_test_s21_and_s22_boundaries PASSED
experiments/task31d/test_harness.py::test_38_zero_and_negative_delta_pf_handling PASSED
experiments/task31d/test_harness.py::test_39_secondary_test_direction_and_holm_ordering PASSED
experiments/task31d/test_harness.py::test_40_missing_data_handling PASSED
experiments/task31d/test_harness.py::test_41_thread_process_concurrency_regression PASSED
experiments/task31d/test_harness.py::test_42_production_sqlite_remains_absent PASSED
experiments/task31d/test_harness.py::test_43_historical_ledgers_remain_unchanged PASSED
experiments/task31d/test_harness.py::test_44_zero_real_qaoa_evaluator_invocations PASSED
experiments/task31d/test_harness.py::test_45_arbitrary_reservation_string_rejected PASSED
experiments/task31d/test_harness.py::test_46_forged_capability_rejected PASSED
experiments/task31d/test_harness.py::test_47_capability_fixture_mismatch_rejected PASSED
experiments/task31d/test_harness.py::test_48_capability_experiment_mismatch_rejected PASSED
experiments/task31d/test_harness.py::test_49_capability_stale_git_revision_rejected PASSED
experiments/task31d/test_harness.py::test_50_capability_evaluator_mismatch_rejected PASSED
experiments/task31d/test_harness.py::test_51_missing_human_authorization_rejected PASSED
experiments/task31d/test_harness.py::test_52_temporary_sqlite_reservation_cannot_authorize_real_evolution PASSED
experiments/task31d/test_harness.py::test_53_symlink_and_relative_path_alias_bypass_rejected PASSED
experiments/task31d/test_harness.py::test_54_reservation_not_committed_rejected PASSED
experiments/task31d/test_harness.py::test_55_already_completed_reservation_rejected PASSED
experiments/task31d/test_harness.py::test_56_failed_reservation_rejected PASSED
experiments/task31d/test_harness.py::test_57_reused_reservation_rejected PASSED
experiments/task31d/test_harness.py::test_58_concurrent_claim_race_exactly_one_winner PASSED
experiments/task31d/test_harness.py::test_59_crash_after_claim_no_retry PASSED
experiments/task31d/test_harness.py::test_60_evolution_callback_not_reached_before_guards PASSED
experiments/task31d/test_harness.py::test_61_mock_budget_operations_remain_functional PASSED
experiments/task31d/test_harness.py::test_62_production_sqlite_remains_absent PASSED
experiments/task31d/test_harness.py::test_63_historical_sqlite_checksums_remain_unchanged PASSED
experiments/task31d/test_harness.py::test_64_zero_real_qaoa_statevector_invocations PASSED

============================== 64 passed in 3.64s ==============================
```

---

## 5. Ledger Integrity & Hash Verification

- **Task 29H Ledger:** `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8` (Verified invariant).
- **Task 30D Ledger:** `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303` (Verified invariant).
- **Production SQLite (`experiments/task31d/budget.sqlite3`):** Does **NOT** exist.
- **Production Tokens:** 0 production tokens or secrets exist.

---

## 6. Open Findings & Next Gate

- **Closed in R1:** F-01 (Forged Reservation Token), F-02 (Temporary Ledger Bypass).
- **Remaining Open Findings:**
  - F-03: Statistical corrections.
  - F-04: Resource-limit corrections.
  - F-05: Protocol audit items.
- **Next Gate:** **`TASK31D_E2_R2_REQUIRES_SEPARATE_HUMAN_AUTHORIZATION`**
