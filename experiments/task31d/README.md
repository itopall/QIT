# Task 31D: Guarded QAOA Execution Infrastructure & Evaluator Safeguards

**Milestone:** Task 31 (Controlled QAOA Transfer Benchmark Campaign)
**Status:** `PRODUCTION_INTEGRATION_HARDENED / EXECUTION_UNAUTHORIZED`
**Evidence Class:** `PRODUCTION_INTEGRATION / NON_CONSUMING_MOCKS`
**Date:** 2026-10-15
**Governing Documents:** [`experiments/task31a/preregistration.md`](../task31a/preregistration.md), [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md), [`experiments/task31a/resource_budget_erratum_v1.md`](../task31a/resource_budget_erratum_v1.md), [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)

---

## 1. Overview

Task 31D implements the production execution integration, guarded real statevector evaluator, authoritative SQLite result store, crash-resilient monotonic lifecycle, and preregistered statistical analysis engine for the Task 31D QAOA transfer benchmark across the 32 frozen fixtures (`fixture_01`–`fixture_32`).

**Strict Blinding & Zero Real Evaluation Boundary:**
Zero real QAOA evaluations and zero statevector evolutions occurred during Task 31D-E1. The production SQLite database (`experiments/task31d/budget.sqlite3`) does not exist. Real execution is strictly blocked and isolated to a future, separately authorized Task 31D-E2 phase.

---

## 2. Component Architecture

The infrastructure consists of eight modular components:

1. **Frozen Fixture Loader ([`loader.py`](loader.py)):**
   - Loads all 32 canonical fixtures from `fixtures/task31b/`.
   - Extracts problem definition and makespan threshold $T$ (`payload["problem"]`, `payload["threshold_T"]`).
   - Verifies SHA-256 digests against [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json) prior to any computation.
   - Enforces unique slot ordering and group balance ($N_A = 16, N_B = 16$).

2. **Scientific Pre-Execution Verifier ([`verifier.py`](verifier.py)):**
   - Validates candidate structures and combinatorial one-hot size $N_{\text{onehot}} = \prod |\text{candidates}(j)|$.
   - Confirms QUBO zero-energy ground state equality against independent classical oracle with 0 false positives and 0 false negatives.
   - Observation `OBS-ORACLE-SCALE`: Across all 32 frozen production Task 31B fixtures, the number of binary QUBO variables and qubits is strictly bounded by $7 \le n \le 18$ ($n \le 18$, Gate C1). The total number of fixtures is $N = 32$ (with missing data shortfall threshold $N \ge 28$). Dense statevector allocation requires $2^n \times 16\text{ bytes} \le 2^{18} \times 16 = 4\text{ MiB}$ of raw amplitudes, well within the 1024 MiB resource limit. The classical backtracking oracle verified all 32 fixtures in Task 31B (0 false positives, 0 false negatives).
   - Locks quantum parameters: $p = 1$, $\gamma = 5\pi/8$, $\beta = 15\pi/8$.

3. **Guarded Statevector Evaluator ([`evaluator.py`](evaluator.py)):**
   - Decouples classical preparation from quantum evolution.
   - `prepare_classical_structures()`: Pure classical validation, QUBO construction, and static memory estimation. Permitted pre-reservation.
   - `execute_quantum_evolution()`: Evolving initial $W$-state circuit, diagonal cost phase, and XY ring mixer with independent NumPy cross-verification ($< 10^{-12}$ divergence). Requires a verified, authenticated `QuantumExecutionCapability` AND verified kernel-enforced execution containment (`verify_execution_boundary()`). Direct host-process calls fail closed before any statevector allocation.
   - Evaluator identity: `ideal_statevector_qaoa_p1` (v1.0.0).

4. **Authoritative SQLite Budget & Result Store ([`budget.py`](budget.py)):**
   - Target production path: `experiments/task31d/budget.sqlite3`.
   - SQLite is the single authoritative store for reservations, credits, lifecycle states, and completed numerical results.
   - Monotonic lifecycle:
     $$\text{UNUSED} \longrightarrow \text{RESERVED} \longrightarrow \text{CLAIMED} \longrightarrow \text{ADMITTED} \longrightarrow \begin{cases} \text{COMPLETED} \\ \text{FAILED} \\ \text{RESULT_PERSISTENCE_FAILED} \end{cases}$$
   - No consumed credit may ever return to `UNUSED` (zero retries, zero refunds).
   - Atomic reservation: `BEGIN IMMEDIATE` under `PRAGMA synchronous = FULL` commits reservation to disk before quantum computation.
   - Atomic one-time claim: `claim_reservation()` transitions `RESERVED` to `CLAIMED` under `BEGIN IMMEDIATE` serialization.
   - Durable one-time admission: `admit_execution_reservation()` transitions `CLAIMED` to `ADMITTED` in SQLite before worker computation begins; prevents forked or copied capabilities from starting duplicate evaluations.
   - Dual result persistence: Completed results committed transactionally in SQLite `completed_results` table; derived JSON exports use atomic file-system rename (`.tmp` $\to$ target).
   - Direct production instantiation protection: Rejects unauthenticated constructor calls to production database path, symlink aliases, and temporary ledger execution bypasses.

5. **Strong Authorization Barrier & Execution Capability ([`authorization.py`](authorization.py)):**
   - Prevents real execution without a cryptographically bound authorization artifact (`experiments/task31d/authorization.json`).
   - Binds experiment ID (`Task 31D-E2`), scope (`production_experiment_execution`), protocol manifest hash, fixture inventory hash, git revision HEAD, evaluator ID, parameter angles, and external human-held HMAC-SHA256 signature.
   - Issues narrow, immutable `QuantumExecutionCapability` objects bound to the exact approved fixture, reservation ID, and atomic `claim_token`.
   - Verifies durable `CLAIMED` $\to$ `ADMITTED` SQLite transition before unlocking execution.
   - Missing, malformed, forged, or stale artifacts terminate fail-closed immediately.
   - Arbitrary caller-controlled strings or tokens are strictly forbidden.

6. **Preregistered Statistical Analysis Engine ([`analysis.py`](analysis.py)):**
   - Implements exact confirmatory testing from Task 31A Statistical Analysis Plan and prospective administrative erratum [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md):
     - **Primary ($T_0$):** Exact one-sided binomial sign test on $\Delta P_F > 0$ under $H_0: \theta \le 0.5$ ($N = 32, \alpha = 0.05, S \ge 22$). Wilson score 95% CI for $\theta$ and Hodges–Lehmann location shift 95% CI (528 Walsh averages, exact Wilcoxon rank $k=160$).
     - **Multiplicity-Gated Secondary ($T_1, T_2, T_3$):** Gate 2 unlocked only if $S \ge 22$. Step-down Holm-Bonferroni correction on Fisher's exact test ($T_1$), Mann-Whitney U ($T_2$), and Spearman rank correlation ($T_3$).
     - **Exact Effect Sizes & Intervals:** $T_1$ includes Baptista–Pike exact Odds Ratio 95% CI (Algorithm AS 115) and Newcombe–Wilson Risk Difference 95% CI; $T_2$ includes Rank-Biserial correlation $r_B$ with 10,000 stratified BCa bootstrap 95% CI; $T_3$ includes Fisher $z$ CI and 10,000 paired BCa bootstrap 95% CI (deterministic seed `20261015`).
     - **Missing Data Policy:** Reports `INCOMPLETE_CONFIRMATORY_DATA` without imputing synthetic values if $N < 32$. Shortfall of up to 4 fixtures ($N \ge 28$) permits descriptive reporting but revokes confirmatory claims.

7. **Future Result Schema Validator ([`schema.py`](schema.py)):**
   - Validates per-fixture records and campaign summary documents against preregistered estimands ($\Delta P_F = P_F - P_{\text{uniform}}$, statevector norm preservation, leakage $\le 10^{-12}$, Sign Test statistic $S$).

8. **Guarded Process Isolation & Resource Boundaries ([`resource_guard.py`](resource_guard.py)):**
   - Linux cgroup v2 hard memory limit (`memory.max = 1073741824`, 1024 MiB) with active `memory.events` OOM detection.
   - Startup barrier synchronization pipe: worker is spawned blocked and released only after verified cgroup attachment.
   - Subprocess isolation via independent process group (`os.setpgrp()`) and parent-supervised monotonic 30.0s wall-clock timeout.
   - Violations trigger immediate `SIGKILL` to process group (`os.killpg`) and permanent terminal status recording in SQLite (`TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `WORKER_TERMINATED`, `RESOURCE_MONITOR_ERROR`).
   - Diagnostic physical RSS sampling via `/proc/<pid>/statm`.

9. **Guarded Execution Harness ([`harness.py`](harness.py)):**
   - Multi-mode CLI interface:
     - `--mode inspect`: Read-only preflight across all 32 fixtures. 0 budget writes, 0 statevector calls.
     - `--mode test`: Synthetic mock evaluation using an isolated temporary SQLite database.
     - `--mode execute`: Production evaluation; strictly blocked and inaccessible without verified Task 31D-E2 authorization. Claims `QuantumExecutionCapability` before worker dispatch.
     - `--mode authorize`: Interactive authorization artifact generator. Prompts for operator secret via non-echoing terminal getpass, binds claims to git revision HEAD, frozen protocol digests, and authorized fixtures, writing `experiments/task31d/authorization.json` atomically with permissions `0600` and no-clobber semantics. 0 ledger writes, 0 QAOA simulations.

---

## 3. Test Suite

[`test_harness.py`](test_harness.py) executes 175 mandatory non-consuming tests verifying:
- 32/32 canonical fixture hashes and loader integrity (Tests 1–4)
- Parameter locking, candidate structures, qubit bounds, and QUBO ground state set equality (Tests 5–10)
- Single-reservation and global 32-reservation budget caps (Tests 11–13)
- Reservation-before-compute and fail-closed crash durability (Tests 14, 22, 25, 26)
- Authorization security: missing, forged, stale revision, and tampered digest rejections (Tests 15, 16, 31–35)
- Absence of production SQLite database & invariance of historical ledgers (Tests 17, 18, 42, 43, 62, 63)
- Conforming and non-conforming result schema validation (Test 19)
- Mock evaluator wiring, campaign execution, and zero real evaluations (Tests 20, 21, 44, 64)
- No statevector construction before reservation (Test 23)
- SQLite transactional completed-result persistence and recovery without recomputation (Tests 24, 27, 28)
- Derived JSON export regeneration and export failure isolation (Tests 29, 30)
- Direct budget access protection on production path (Test 36)
- Exact sign test boundaries ($S=21$ fail, $S=22$ reject $H_0$) and zero/negative transfer handling (Tests 37, 38)
- Secondary test direction, Holm-Bonferroni ordering, and Gate 2 gating (Test 39)
- Missing data shortfall reporting without fabricated values (Test 40)
- Multi-thread concurrency serialization via `BEGIN IMMEDIATE` (Test 41)
- Arbitrary non-empty reservation string rejection (F-01, Test 45)
- Forged capability rejection (F-01, Test 46)
- Capability fixture mismatch rejection (Test 47)
- Capability experiment ID mismatch rejection (Test 48)
- Capability stale Git revision rejection (Test 49)
- Capability incorrect evaluator identity rejection (Test 50)
- Missing human authorization rejection (Test 51)
- Temporary SQLite reservation bypass rejection (F-02, Test 52)
- Symlink and relative-path alias bypass rejection (Test 53)
- Uncommitted reservation rejection (Test 54)
- Already completed reservation reuse rejection (Test 55)
- Failed reservation reuse rejection (Test 56)
- Reused capability consumption rejection (Test 57)
- Concurrent claim race serialization: exactly one winner (Test 58)
- Crash after claim without retry or refund (Test 59)
- Real evolution callback not reached before guards (Test 60)
- Mock budget operations functionality preservation (Test 61)
- Production SQLite database absence verification (Test 62)
- Historical Task 29H and 30D checksum verification (Test 63)
- Zero real QAOA evaluations verification (Test 64)
- Hodges–Lehmann known small example and Walsh averages (F-03, Test 65)
- Hodges–Lehmann boundary, repetition, and exact N=32 Wilcoxon rank k=160 (F-03, Test 66)
- Wilson score 95% CI known reference and analytical formula (F-03, Test 67)
- Wilson score S=0 and S=32 boundary conditions (F-03, Test 68)
- Newcombe–Wilson hybrid-score difference CI vs Task 29D canon (F-03, Test 69)
- Risk difference group direction in T1 (pi_A - pi_B) (F-03, Test 70)
- BCa bootstrap deterministic seed reproducibility (F-03, Test 71)
- BCa bootstrap known reference coverage (F-03, Test 72)
- Degenerate bootstrap safe error handling without crashing (F-03, Test 73)
- Confidence interval report schema completeness (F-03, Test 74)
- Primary sign test decision boundary S=21 vs S=22 regression (F-03, Test 75)
- Secondary T1/T2/T3 Holm-Bonferroni ordering and Gate-2 gating (F-03, Test 76)
- Missing data shortfall confirmatory revocation regression (F-03, Test 77)
- Mock worker terminated on wall-clock timeout (F-04, Test 78)
- Zero orphan or zombie processes remaining after timeout (F-04, Test 79)
- Timeout failure consumes credit permanently without refund (F-04, Test 80)
- No retry permitted after timeout failure (F-04, Test 81)
- Mock worker terminated on physical RSS memory limit violation (F-04, Test 82)
- Memory limit violation terminal status recorded in SQLite (F-04, Test 83)
- Worker abnormal exit handled and recorded as WORKER_TERMINATED (F-04, Test 84)
- Resource monitor error handling and status recording (F-04, Test 85)
- Normal compliant mock worker success path and result persistence (F-04, Test 86)
- Worker requires verified capability before quantum evolution (F-04, Test 87)
- Mock capability cannot unlock real production QAOA (F-04, Test 88)
- Concurrent claim race serialization regression (F-04, Test 89)
- JSON export fidelity from authoritative SQLite store (F-04, Test 90)
- Production SQLite database absence check (F-04, Test 91)
- Historical Task 29H and 30D checksum invariance (F-04, Test 92)
- Zero real QAOA evaluations verification (F-04, Test 93)
- Harness claims capability before production worker dispatch (F-06, Test 94)
- Raw reservation ID never passed to real evaluator (F-06, Test 95)
- Concurrent duplicate worker admission: exactly one winner (F-06, Test 96)
- Copied capability cannot authorize second worker on disk (F-06, Test 97)
- Worker crash after admission does not allow retry or refund (F-06, Test 98)
- Existing mock campaign behavior remains unchanged (Test 99)
- Host cgroup environment read-only inspection (F-04, Test 100)
- Cgroup unavailable fails closed (F-04, Test 101)
- Cgroup delegation denied fails closed (F-04, Test 102)
- Memory.max write failure fails closed (F-04, Test 103)
- Worker pid attachment failure fails closed (F-04, Test 104)
- Effective limit mismatch fails closed (F-04, Test 105)
- Startup barrier not released on cgroup setup failure (F-04, Test 106)
- Worker cannot begin before verified attachment (F-04, Test 107)
- Simulated cgroup OOM event triggers fail-closed termination (F-04, Test 108)
- Timeout termination without zombie processes (F-04, Test 109)
- Baptista-Pike odds ratio point estimate and known reference (F-03, Test 110)
- Baptista-Pike zero cells handling without arbitrary shifts (F-03, Test 111)
- Baptista-Pike symmetric/neutral contingency tables (F-03, Test 112)
- Baptista-Pike group directionality consistency (F-03, Test 113)
- Secondary T1 reporting schema compliance (F-03, Test 114)
- Bootstrap administrative erratum v1 consistency (F-03, Test 115)
- Production SQLite database remains absent & 0 QAOA ran (Test 116)
- Startup barrier EOF terminates child with zero execution (Test 117)
- Startup barrier invalid release byte terminates child without target execution (Test 118)
- Production harness selects hard cgroup enforcement (Test 119)
- Explicit attempts to disable hard limits on production ledger fail closed (Test 120)
- Real evaluator direct invocation requires hard limit (Test 121)
- Mock execution remains non-consuming without cgroup mutation (Test 122)
- Production invariant preserves monotonic durability (Test 123)
- Custom cgroup manager injection rejected on production ledger (R4-01, Test 124)
- Custom cgroup manager injection rejected with real evaluator (R4-01, Test 125)
- Test-only flag cannot override manager safety (R4-01, Test 126)
- Test-only flag cannot override hard limit requirement (R4-01, Test 127)
- Test-only flag cannot override guarded requirement (R4-01, Test 128)
- Trusted manager selection enforced; introspection unwraps wrappers (R4-01, Test 129)
- Direct evaluator call outside guarded worker fails before statevector (R4-02, Test 130)
- Valid capability does not bypass resource isolation (R4-02, Test 131)
- Incorrect cgroup identity fails closed (R4-02, Test 132)
- Missing memory.max in cgroup hierarchy fails closed (R4-02, Test 133)
- Incorrect memory.max fails closed (R4-02, Test 134)
- Failed worker attachment prevents computation (R4-02, Test 135)
- Single-use admission preserved and no second evaluation after failure (R4-02, Test 136)
- Conforming worker cgroup hierarchy satisfies execution boundary check (Test 137)
- Zero real QAOA and zero production artifacts after suite (Test 138)
- Missing authorization rejects before campaign invocation (Test 139)
- Invalid signature rejects before campaign invocation (Test 140)
- Valid synthetic authorization reaches only mocked campaign (Test 141)
- Exact revision and fixture binding enforced (Test 142)
- Production path rejects custom cgroup managers (Test 143)
- Production path cannot disable hard limits (Test 144)
- Production path cannot disable guarded execution (Test 145)
- Production path uses canonical production ledger (Test 146)
- Production path selects real evaluator without executing it (Test 147)
- Test doubles cannot accidentally execute real quantum evolution (Test 148)
- One-time budget transitions remain atomic (Test 149)
- No retry after irreversible credit consumption (Test 150)
- Cgroup setup failure classified according to actual reservation timing (Test 151)
- Worker failure before and after admission recorded and unretryable (Test 152)
- Interrupted campaign preserves consumed credits (Test 153)
- No production SQLite or authorization artifact created (Test 154)
- Zero actual host cgroup mutation and zero QAOA confirmed (Test 155)
- Safe JSON export rejects canonical production SQLite destination (F-E4-01, Test 156)
- Safe JSON export rejects production authorization artifact destination (F-E4-01, Test 157)
- Safe JSON export rejects historical SQLite destinations (Task 29H/30D) (F-E4-01, Test 158)
- Safe JSON export rejects SQLite sidecar destinations (-journal, -wal, -shm) (F-E4-01, Test 159)
- Safe JSON export rejects destinations in frozen Task 31A directory (F-E4-01, Test 160)
- Safe JSON export rejects destinations in Task 31B fixture directory (F-E4-01, Test 161)
- Safe JSON export rejects destinations in Task 31C directory (F-E4-01, Test 162)
- Safe JSON export rejects symlinks resolving to protected paths (F-E4-01, Test 163)
- Safe JSON export preserves valid export to permitted destinations (F-E4-01, Test 164)
- Safe JSON export rejected path causes zero filesystem writes (F-E4-01, Test 165)
- Early harness export path validation rejects protected paths before campaign (F-E4-01, Test 166)
- Secure CLI secret prompt fails closed on non-interactive stdin (F-E4-02, Test 167)
- Secure CLI secret prompt fails closed on empty or whitespace secret (F-E4-02, Test 168)
- Secure CLI secret prompt fails closed on EOFError (F-E4-02, Test 169)
- Secure CLI secret prompt fails closed on KeyboardInterrupt (F-E4-02, Test 170)
- Secure CLI secret prompt succeeds on valid interactive input (F-E4-02, Test 171)
- Secure CLI secret prompt never falls back to visible input on GetPassWarning (F-E4-02, Test 172)
- CLI inspect mode does not prompt for secret (F-E4-02, Test 173)
- CLI test mode does not prompt for secret (F-E4-02, Test 174)
- Cryptographic invariance and zero real QAOA evaluations confirmed (Test 175)
- First fixture failure immediately stops campaign loop (G-E5-01, Test 176)
- No later fixture evaluation or reservation after failure (G-E5-01, Test 177)
- Successful partial export after fixture failure (G-E5-01, Test 178)
- Exact completed-result count in partial export JSON (G-E5-01, Test 179)
- Original exception type and message preserved and re-raised (G-E5-01, Test 180)
- Export failure does not mask original fixture failure (G-E5-01, Test 181)
- No retry or refund; failed fixture permanently spent (G-E5-01, Test 182)
- Existing failed ledger cannot restart failed fixture (G-E5-01, Test 183)
- Execute mode defaults export destination to canonical path (G-E5-02, Test 184)
- Execute mode honors explicit --export-json override (G-E5-02, Test 185)
- Inspect and test modes unaffected by execute default export path (G-E5-02, Test 186)
- No false confirmatory success on incomplete data (G-E5-01, Test 187)
- Zero real QAOA and zero production artifacts after E5.2 suite (Test 188)
- Authorize mode creates valid artifact with HMAC signature (Test 189)
- Authorize artifact mode 0600 permissions verified (Test 190)
- Authorize rejects existing destination without overwrite (Test 191)
- Authorize rejects symlink destination (Test 192)
- Authorize rejects symlink parent directory (Test 193)
- Authorize atomic publication no-clobber race protection (Test 194)
- Authorize wrong expected revision fails closed (Test 195)
- Authorize missing or empty secret fails closed (Test 196)
- Authorize atomic failure cleanup on validation error (Test 197)
- Authorize mode zero ledger and zero QAOA confirmed (Test 198)
- Authorize mode no secret leakage in stdout, stderr, or exceptions (Test 199)
- Harness CLI authorize mode dispatch verified (Test 200)
- Authorize rejects protected destination collisions (Test 201)
- Authorize canonical 32 fixtures and frozen scientific parameters verified (Test 202)
- Zero real QAOA and zero production artifacts after E8.1 suite (Test 203)

Run the complete test suite:
```bash
python3 -m pytest experiments/task31d/test_harness.py -v
```

---

## 4. Next Gate

**`TASK31D_E8_AUTHORIZATION_ARTIFACT_CREATION_PENDING`**

Task 31D-E8.1 authorization-only CLI implementation is complete. All 203 non-consuming mock tests pass cleanly. Production execution remains strictly fail-closed and impossible without separately supplied human cryptographic authorization and interactive credential input.

