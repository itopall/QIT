# Task 31D-E4.1 — Targeted Pre-Production Closure Report
## Scoped Audit Findings Resolution & Non-Consuming Mock Tests (No Real Experiment)

**Status:** `ACCEPTED / CLOSED`  
**Execution Class:** `TARGETED_PRE_PRODUCTION_CLOSURE / NON_CONSUMING_MOCKS / SCIENTIFIC_BLINDING`  
**Date:** 2026-10-15  
**PRE_HEAD:** `e56baa0d27c83def5b974000161578a7dd6e1a54`  
**Governing Documents:**
- [`experiments/task31a/preregistration.md`](../task31a/preregistration.md)
- [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md)
- [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md)
- [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)
- Historical Closures: [`closure.md`](closure.md), [`closure_r1.md`](closure_r1.md), [`closure_r2.md`](closure_r2.md), [`closure_r3.md`](closure_r3.md), [`closure_r4.md`](closure_r4.md), [`closure_r5.md`](closure_r5.md), [`closure_e4.md`](closure_e4.md)

---

## 1. Executive Summary & Acceptance Distinctions

Task 31D-E4.1 closes exactly two findings identified in the independent Task 31D-E4 read-only acceptance audit:
- **Finding F-E4-01 (MEDIUM):** Unsafe derived JSON export destination.
- **Finding F-E4-02 (LOW):** Missing secure CLI authorization-secret input.

No architectural hardening outside this scope was attempted. All existing authorization boundaries, fail-closed budget monotonicity, cgroup v2 memory limits, startup barrier synchronization, and frozen scientific artifacts remain completely intact.

### 1.1 Four-Way Acceptance Distinction
- **`STATIC_IMPLEMENTATION_COMPLETE`:** **CONFIRMED**.
  1. [`experiments/task31d/budget.py`](budget.py#L65-L115) enforces destination path validation (`validate_safe_export_path`) before any export write, explicitly rejecting collisions with the authoritative SQLite ledger, ledger journal/WAL/SHM sidecars, production authorization artifact, historical ledgers, and all frozen scientific directory trees (`experiments/task31a/`, `fixtures/task31b/`, `experiments/task31c/`).
  2. [`experiments/task31d/harness.py`](harness.py#L428-L468) implements secure interactive terminal secret prompting (`prompt_authorization_secret`) using `getpass.getpass()`, failing closed on non-interactive environments, echo fallback, empty input, or EOF/interruption.
- **`MOCK_VERIFIED`:** **CONFIRMED**. All 175 automated tests in [`experiments/task31d/test_harness.py`](test_harness.py) (including 20 new tests, Tests 156–175) pass cleanly in ~9.8 seconds.
- **`HOST_CGROUP_DELEGATION_VERIFIED_READ_ONLY`:** **CONFIRMED**. Unified cgroup v2 hierarchy at `/sys/fs/cgroup` and delegated user control subtree at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice` inspected read-only. Exactly 0 host cgroup control files were mutated.
- **`PRODUCTION_RUNTIME_NOT_EXECUTED`:** **CONFIRMED**. Exactly **0** real QAOA evaluations executed; **0** statevector simulations on Qiskit or NumPy; production SQLite ledger `experiments/task31d/budget.sqlite3` does **NOT** exist; zero production authorization tokens or signing secrets created.

---

## 2. Root Cause Analysis & Remediations

### 2.1 Finding F-E4-01: Unsafe Derived JSON Export Destination (CLOSED)

#### Root Cause
In Task 31D-E4, `TransferBudget.export_results_json` accepted any caller-supplied `output_path` and performed an unconditional `tmp_path.replace(dest_path)`. A caller or CLI user supplying `--export-json` pointing to `experiments/task31d/authorization.json`, `experiments/task31d/budget.sqlite3`, or any frozen scientific artifact (`experiments/task31a/preregistration.md`) would overwrite that protected file with derived JSON results.

#### Architecture & Implementation
1. **Protected Export Targets & Directories:**
   [`experiments/task31d/budget.py`](budget.py#L50-L115) defines:
   - `PRODUCTION_AUTH_PATH = (ROOT / "experiments/task31d/authorization.json").resolve()`
   - `PROTECTED_EXPORT_DIRECTORIES = ("experiments/task31a", "fixtures/task31b", "experiments/task31c")`
   - SQLite sidecars computed via `get_sqlite_sidecars(db_path)`: `{db_path, db_path-journal, db_path-wal, db_path-shm}`.
2. **Path Validation Boundary (`validate_safe_export_path`):**
   - Resolves canonical absolute paths and checks both `raw_path.resolve()` and `abspath(raw_path)`.
   - Rejects destination collisions with `current_ledger_path` (and sidecars), `PRODUCTION_LEDGER_PATH` (and sidecars), `PRODUCTION_AUTH_PATH`, and `FORBIDDEN_HISTORICAL_PATHS` (and sidecars).
   - Rejects destinations inside any protected directory tree (`candidate.relative_to(prot_dir)`).
   - Fails closed immediately by raising `BudgetSecurityError` before creating parent directories or opening temporary files.
3. **Defense-in-Depth Integration:**
   - Enforced in `TransferBudget.export_results_json()` for all direct API callers.
   - Enforced early in `harness.py:run_execute()` and `harness.py:execute_campaign()` so illegal destinations fail closed before any computation or reservation commit.

---

### 2.2 Finding F-E4-02: Missing Secure CLI Authorization-Secret Input (CLOSED)

#### Root Cause
In Task 31D-E4, `harness.py:main()` called `run_execute(auth_path=args.auth_path, export_json_path=args.export_json)` with default `secret=None`. Because `validate_authorization()` requires `secret: bytes` to verify the HMAC signature, invoking `--mode execute` from the CLI permanently failed closed with `UnauthorizedExecutionError: Authorization verification secret not provided`.

#### Architecture & Implementation
1. **Interactive Secret Prompting (`prompt_authorization_secret`):**
   [`experiments/task31d/harness.py`](harness.py#L428-L468) implements a secure terminal input handler:
   - Verifies `sys.stdin.isatty()`; non-interactive execution immediately raises `UnauthorizedExecutionError`.
   - Catches `getpass.GetPassWarning` as a strict error to prevent visible terminal echo.
   - Handles `EOFError` and `KeyboardInterrupt` by failing closed without leaking partial inputs.
   - Rejects empty or whitespace-only inputs.
   - Encodes the secret strictly to `bytes` in memory without writing, logging, or storing.
2. **CLI Invariants Preserved:**
   - No `--secret` argument was added to CLI `argparse`. Process arguments (`/proc/<pid>/cmdline`, `ps aux`) remain devoid of credentials.
   - Inspect mode (`--mode inspect`) and test mode (`--mode test`) remain completely independent of secret input.
   - Python API callers continue to pass explicit `secret: bytes` to `run_execute(auth_path=..., secret=...)` without terminal interaction.

---

## 3. Test Coverage Matrix (Tests 156–175)

20 new automated unit and integration tests were added to [`experiments/task31d/test_harness.py`](test_harness.py):

| Test ID | Requirement Verified | Evidence Classification | Result |
| :--- | :--- | :---: | :---: |
| `test_156` | Canonical production SQLite destination rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_157` | Production authorization.json destination rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_158` | Historical Task 29H/30D SQLite destinations rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_159` | Frozen Task 31A directory destination rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_160` | Task 31B fixture directory destination rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_161` | Task 31C classical directory destination rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_162` | Symlink-based protected path rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_163` | SQLite sidecar destinations (-journal, -wal, -shm) rejected | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_164` | Rejected export destination performs zero writes on disk | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_165` | Allowed temporary-directory JSON export remains atomic | `COVERED_BY_MOCK` | **PASS** |
| `test_166` | Direct API export cannot bypass protection; early harness checks | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_167` | Execute mode requests hidden secret input via getpass | `COVERED_BY_MOCK` | **PASS** |
| `test_168` | CLI secret passed as bytes to authorization validation | `COVERED_BY_MOCK` | **PASS** |
| `test_169` | CLI empty secret fails closed | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_170` | CLI EOF and KeyboardInterrupt fail closed | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_171` | CLI non-interactive terminal fails closed | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_172` | Inspect mode never requests secret | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_173` | Secret value never appears in output or exception messages | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_174` | CLI exposes no plaintext `--secret` argument in argparse | `COVERED_BY_STATIC_ASSERTION` | **PASS** |
| `test_175` | Zero real QAOA and zero production artifacts after E4.1 suite | `COVERED_BY_STATIC_ASSERTION` | **PASS** |

Total test suite: **175 passed in ~9.8 seconds**.

---

## 4. Cryptographic & Scientific Invariance

1. **Git Revision:** PRE_HEAD `e56baa0d27c83def5b974000161578a7dd6e1a54`.
2. **Historical Ledgers:**
   - Task 29H SHA-256: `2997b46d86124634cb04f04387892b103845e96ddbb773cc8d27f97947bf53d8` (Verified)
   - Task 30D SHA-256: `bf8f802cffeee7d82cdaecd390aa9716540c84d9ad9c57a8cac6767a87e16303` (Verified)
3. **Frozen Task 31A Manifests & Documents:**
   - `experiments/task31a/freeze_manifest.md`: `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d` (Verified)
   - `experiments/task31a/preregistration.md`: `617b5ccebf80793ad44eb42d806091a8b2ec987bde59360bb1021a90a15c80de` (Verified)
   - `experiments/task31a/statistical_analysis_plan.md`: `d0b95a3b125893f6ebcdc0d277630e0fc9e86084a9e8f2dc2a67f7f1cc4074fc` (Verified)
   - `experiments/task31a/fixture_design.md`: `363f99b84c362ada76a9c41628798e9834ce6b8c0745d19c8170f2e60a9f273f` (Verified)
   - `experiments/task31a/resource_budget.md`: `d688c1083e80e36484c541a23c206bfbb8ed7c359a2d4ece21b5bd32057e832f` (Verified)
   - `experiments/task31a/resource_budget_erratum_v1.md`: `972be3a807477378512ef1a44ee0f420d4c2f4210d21a03d054114b929b8efee` (Verified)
   - `experiments/task31a/statistical_analysis_plan_erratum_v1.md`: `9c3314247b19ca7b3b72f867e03ca11ad74033f0b5bbda2994ea1bda350f770f` (Verified)
4. **Frozen Task 31B Fixtures:** All 32 fixtures match [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json) (`340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7`).
5. **Frozen Task 31C Baseline:** Preserved unchanged in `experiments/task31c/classical_results.json` (`6e19f8226697705a61ed9dc2afd86efc359add80a5051b4e2650f7e7edf900ed`).
6. **Task 31D Production SQLite:** `experiments/task31d/budget.sqlite3` does **NOT** exist.
7. **Task 31D Authorization Artifact:** `experiments/task31d/authorization.json` does **NOT** exist.

---

## 5. Remaining Runtime Limitations & Production Prerequisites

1. **Separate Human Authorization Prerequisite:** Production execution remains locked and cannot execute without a separately authorized and signed `experiments/task31d/authorization.json` artifact matching the exact commit HEAD, signed by the human operator's external HMAC key.
2. **Host Cgroup v2 Delegation Prerequisite:** While read-only inspection confirmed Linux 6.8.0-generic and user delegation availability at `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice`, actual runtime subcgroup creation occurs strictly during guarded supervisor execution under production authorization in Gate E5.
3. **Zero Real Experiment Execution:** Zero real QAOA statevector evaluations were performed.

---

## 6. Explicit Statement on Quantum Evaluations

**Exactly zero (0) real QAOA statevector evaluations, zero circuit transpilations, zero QPU evaluations, and zero shot-based simulations were performed during Task 31D-E4.1.**

---

## 7. Next Gate

**`TASK31D_E5_SEPARATE_PRODUCTION_AUTHORIZATION_REQUIRES_HUMAN_APPROVAL`**
