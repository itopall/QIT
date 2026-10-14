# Task 31D: Guarded QAOA Execution Infrastructure

**Milestone:** Task 31 (Controlled QAOA Transfer Benchmark Campaign)
**Status:** `INFRASTRUCTURE_VALIDATED / EXECUTION_UNAUTHORIZED`
**Evidence Class:** `INFRASTRUCTURE / NON_CONSUMING_TESTS`
**Date:** 2026-10-15
**Governing Documents:** [`experiments/task31a/preregistration.md`](../task31a/preregistration.md), [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md), [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)

---

## 1. Overview

Task 31D-I implements the execution infrastructure, safety guards, budget enforcement, and test harness for the preregistered Task 31D QAOA transfer experiment across the 32 frozen fixtures from Task 31B (`fixture_01`–`fixture_32`).

**Strict Blinding & Fail-Closed Boundary:** Zero real QAOA statevector evaluations and zero production SQLite database writes were performed during Task 31D-I. Real QAOA execution is isolated to a future, separately authorized Task 31D-E phase.

---

## 2. Component Architecture

The infrastructure consists of six modular components:

1. **Frozen Fixture Loader ([`loader.py`](loader.py)):**
   - Loads all 32 canonical fixtures from `fixtures/task31b/`.
   - Extracts problem definition and makespan threshold $T$ (`payload["problem"]`, `payload["threshold_T"]`).
   - Verifies SHA-256 digests against [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json) prior to any computation.
   - Enforces unique slot ordering and group balance ($N_A = 16, N_B = 16$).

2. **Scientific Pre-Execution Verifier ([`verifier.py`](verifier.py)):**
   - Validates candidate structures ($|\text{candidates}(j)| \ge 2$, $n \le 18$).
   - Calculates exact combinatorial one-hot size $N_{\text{onehot}} = \prod |\text{candidates}(j)|$.
   - Confirms QUBO zero-energy ground state equality against independent oracle [`scripts/task28a_pilot_oracle.py:check_schedule`](../../scripts/task28a_pilot_oracle.py) with 0 false positives and 0 false negatives.
   - Locks quantum parameters: $p = 1$, $\gamma = 5\pi/8$, $\beta = 15\pi/8$.

3. **Fail-Closed Budget Guard ([`budget.py`](budget.py)):**
   - Target production path: `experiments/task31d/budget.sqlite3`.
   - Hard cap: exactly 32 total evaluations, maximum 1 reservation per authorized fixture (`fixture_01`–`fixture_32`).
   - Atomic reservation: `BEGIN IMMEDIATE` under `PRAGMA synchronous = FULL` commits the credit on disk *before* statevector evolution is called.
   - Crash durability: any unhandled exception or process termination permanently expends the reservation (zero retries, zero refunds).
   - Strict isolation: constructor rejects any path pointing to historical ledgers (`task29h` or `task30d`).

4. **Strong Authorization Barrier ([`authorization.py`](authorization.py)):**
   - Prevents real execution without a cryptographically bound authorization artifact (`experiments/task31d/authorization.json`).
   - Binds experiment ID (`Task 31D-E`), protocol manifest hash, fixture inventory hash, git revision HEAD, evaluator ID, parameter angles, and HMAC-SHA256 operator signature.
   - Missing, malformed, forged, or stale artifacts terminate fail-closed immediately.

5. **Future Result Schema Validator ([`schema.py`](schema.py)):**
   - Strictly validates per-fixture records and campaign summary documents against preregistered estimands ($\Delta P_F = P_F - P_{\text{uniform}}$, statevector norm preservation, leakage $\le 10^{-12}$, Sign Test statistic $S$).

6. **Execution Harness ([`harness.py`](harness.py)):**
   - Multi-mode CLI interface:
     - `--mode inspect`: Read-only preflight across all 32 fixtures. 0 budget writes, 0 statevector calls.
     - `--mode test`: Synthetic mock evaluation using an isolated temporary SQLite database.
     - `--mode execute`: Production evaluation; strictly blocked and inaccessible during Task 31D-I.

---

## 3. Test Suite

[`test_harness.py`](test_harness.py) executes 20 mandatory non-consuming tests verifying:
- 32/32 canonical fixture hashes and loader integrity
- Missing, corrupted, and duplicate fixture rejection
- Frozen parameter enforcement ($p=1, \gamma=5\pi/8, \beta=15\pi/8$)
- Qubit bounds ($n \le 18$) and one-hot state space mapping
- QUBO ground state set equality against independent classical oracle
- Single-reservation and global 32-reservation budget caps
- Multi-thread and multi-process atomic concurrency serialization
- Crash-after-reservation fail-closed durability
- Missing, forged, and stale authorization artifact rejection
- Absence of production SQLite database
- Invariance of historical SQLite ledgers (`task29h` and `task30d`)
- Conforming and non-conforming result schema validation
- Zero quantum evaluations in inspect and test modes

Run the test suite:
```bash
python3 -m pytest experiments/task31d/test_harness.py -v
```

---

## 4. Next Gate

**`TASK31D_E_REQUIRES_SEPARATE_HUMAN_AUTHORIZATION`**

All infrastructure, guards, and test suites are validated. Real QAOA execution is blocked until explicit human authorization for Task 31D-E is granted.
