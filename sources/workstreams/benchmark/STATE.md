# Benchmark — canonical workstream state

Status: M1_CLOSED; M2_CLOSED / COMPLETE (DEC-0021); M3 G-M3-4A `TRACK4_PROTOCOL_RECONCILED / MERGED` (PR #31 `7f2b5d3527f17def6d27d27ed39873999bc394cd`); M3 H4.2 Guidance `PROPOSED / AWAITING_HUMAN_APPROVAL`; M3 G-M3-4B `NOT_AUTHORIZED / NOT_RUN`; M3 WP7 C5.2-B `SYNTHETIC_SCOPE_CLOSED / TECHNICAL_ACCEPT / COMMITTED / PRODUCTION_BLOCKED` (closure record `CLOSURE_COMMITTED`, `71eee1da9715a5afea7ca1322b6cdce56313439d`); M7A P-2/P-5 pure verifiers `DEC-0026 LIMITED_ACCEPTANCE_APPROVED (pure verifiers only, production blocked)`; Gate = C5_2_DURABLE_BINDING_DESIGN_GATE / G_M3_4A_H42_CLARIFICATION_HUMAN_APPROVAL_GATE
Date: 2026-11-02 (previous: 2026-10-27)
Basis: `../../QIT_M2_BENCHMARK_PROTOCOL.md`, `../../QIT_M2_BENCHMARK_CONFIG.json`, decisions `DEC-0014`, `DEC-0015`, `DEC-0021`, `DEC-0022`, `DEC-0023`, `DEC-0024`, `DEC-0027`, `DEC-0028`, `DEC-0029`, `DEC-0030`, and `DEC-0031`; PR #31, WP7 contract v1.0.1, clarification addendum v1, and TASK-07C.2 Security Addendum `v1.0.0-canonical`.

---

## M1 Status (Archived & Complete)
M1 completed under documented provenance exception DEC-0012 and formal closure decision DEC-0013. The single-instance campaign on `ibm_fez` achieved exploratory optimization signal pass with zero quantum advantage claimed. M1 is closed.

---

## M2 Status (Active)

### Stage 1: Protocol Architecture Freeze — ACCEPTED / FROZEN
- Spec: `../../QIT_M2_BENCHMARK_PROTOCOL.md`
- Config: `../../QIT_M2_BENCHMARK_CONFIG.json`
- Decisions: `../../decisions/DEC-0014-m2-protocol-architecture-freeze.md`, `../../decisions/DEC-0015-m2-milestone-opening.md`
- Milestone: `M2 — Multi-Instance Generalization and Scaling Characterization`
- Primary Family: Constrained Resource Allocation ($N$ tasks, 3 real resources, DROP alternative, $C(r) \ge 1$, independent classical validator).
- Canonical Baseline Encoding: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER` (initial probe `ENCODING_GATE_INCONCLUSIVE`; follow-up `ONE_HOT_SUBSPACE_MIXER_RECOMMENDED`; zero claim of universal superiority).
- Pressure Bands: $\phi_F = |\mathcal{F}| / 4^N$; HIGH ($\le 0.30$), MEDIUM ($0.30 < \phi_F \le 0.60$), LOW ($> 0.60$).
- Instance Acceptance: Gates G1–G5, deterministic reseeding $S^{(k+1)} = (S^{(k)} + 10000) \pmod{2^{31} - 1}$. Pre-generation slots define initial candidate seeds only. No accepted seeds, instance IDs, or instance digests exist prior to Stage 2/3.
- Classical Heuristic Policy: Policy A pre-frozen formula $K_{\text{budget}}(N) = \min(16 N^2, \lfloor 0.25 \cdot 4^N \rfloor)$. Wall clock is telemetry only; DEV $k^*$ profiling is diagnostic and must not alter $K_{\text{budget}}$.
- QOE: Descriptive multidimensional empirical operating region. Numerical thresholds `TO_BE_FROZEN_FROM_DEV_EVIDENCE`.
- Transpiler Policy: Probe baseline `optimization_level=1, seed_transpiler=20261005`. Freeze from DEV before EVAL.
- REAL_QPU Slots: Pre-pinned by metadata (`SLOT-EVAL-N3-MED-01`, `SLOT-EVAL-N4-MED-01`). No outcome-based substitution. Execution strictly blocked pending Stage 8 explicit human approval.
- Provenance Remediation: Mandatory execution-time capture of raw PrimitiveResults, job IDs, calibration timestamps, QASM, layouts, and backend snapshots. Post-hoc recovery prohibited.

### Stage 2: Deterministic Instance Generation — COMPLETE
- Pipeline: `sources/implementations/instance_generator/` (generator, validator, pipeline runner, test suite).
- All 25 frozen matrix slots evaluated through gates G1–G5.
- Total candidate attempts: 42; total rejections logged: 17 (G4: 3, G5: 14; G1, G2, G3: 0).
- 100% of matrix slots resolved deterministically and verified with independent classical validation (exhaustive enumeration + SciPy HiGHS ILP).
- Artifacts:
  - Generation log: `sources/experiments/m2_stage2_generation/generation_log.json`
  - Candidate payloads: `sources/experiments/m2_stage2_generation/candidate_accepted_payloads.json`
  - Independent validation report: `sources/experiments/m2_stage2_generation/independent_validation_report.json`
  - Summary report: `sources/experiments/m2_stage2_generation/STAGE_2_GENERATION_SUMMARY.md`
- Preselected REAL_QPU slots resolved by metadata:
  - `SLOT-EVAL-N3-MED-01`: accepted seed `20271021`, $f^* = 5$
  - `SLOT-EVAL-N4-MED-01`: accepted seed `20271021`, $f^* = 11$

### Stage 3: INSTANCE_SET_FREEZE — COMPLETE / FROZEN
- Catalog: `QIT_M2_INSTANCES.json`
- Serialization Format: `qit-m2-canonical-instances-json-v1`
- Manifest Digest: `3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f`
- Governing Decision: `../../decisions/DEC-0016-m2-instance-set-freeze.md`
- 25 / 25 instances sealed with unique canonical instance IDs and per-instance SHA-256 digests.
- Physical target slot bindings sealed:
  - `SLOT-EVAL-N3-MED-01` -> `ra_n3_medium_s20271021` (`d49652adb0dce8fae191db0d6cb677a2c34c1029db535c0176a92bd700cba4df`)
  - `SLOT-EVAL-N4-MED-01` -> `ra_n4_medium_s20271021` (`3a1bbd7706d0733db1c4dde67f3f0ddb3042d3d5dfbd5d1a7c05e1ed812d5301`)
- DEV/EVAL Firewall: `SLOT-DEV-*` (4 instances) unlocked for Stage 4 DEV profiling; `SLOT-EVAL-*` (21 instances) remain strictly LOCKED.

### Stage 4: DEV Execution & Profiling — COMPLETE / DEV_EVIDENCE_READY
- Pipeline: `sources/implementations/dev_profiler/` (firewall loader, exact reference, heuristic profiler, circuit builder, statevector grid, shot profiler, transpiler comparison, test suite).
- Evaluated ONLY 4 DEV slots under strict firewall: `SLOT-DEV-N3-MED-01`, `SLOT-DEV-N3-MED-02`, `SLOT-DEV-N4-HIGH-01`, `SLOT-DEV-N4-MED-01`.
- Verified CLASSICAL_EXACT for all 4 DEV instances (unique optimum $g^*=1$).
- Profiling of CLASSICAL_HEURISTIC under permanently frozen budget $K_{\text{budget}}(N) = \min(16 N^2, \lfloor 0.25 \cdot 4^N \rfloor)$: 100% feasibility, empirical $k^*$ diagnostic recorded.
- IDEAL_STATEVECTOR 25-point parameter landscape sweep evaluated for $p=1$. Best shared candidate point across DEV identified: Grid #19 ($\gamma=0.7, \beta=0.9$, mean $P(\text{opt})=1.84\%$, mean enrichment $0.67\times$). Generalization gaps from per-instance upper bounds characterized.
- IDEAL_SHOTS multi-seed profiling executed at shared candidate point: zero structural leakage ($P(\text{valid})=1.0$), finite sampling variation characterized.
- TRANSPILED_RESOURCE comparison on frozen IBM Heron target: Candidate (`opt_level=3, seed=20261001`) reduces routed CZ count by 14.6%–17.0% and two-qubit depth by 12.3%–27.8% relative to Baseline (`opt_level=1, seed=20261005`). Policy NOT automatically frozen.
- Shot budget proposed: 1024 shots per seed (5,120 pooled shots); NOT frozen.
- QOE thresholds remain `TO_BE_FROZEN_FROM_DEV_EVIDENCE`.
- Artifacts: `sources/experiments/m2_stage4_dev/` (exact, heuristic, statevector landscape, shots, transpiler comparison, parameter policy candidates, QOE characterization, shot budget proposal, summary report).

---

### Stage 5: PARAMETER_FREEZE REWORK — COMPLETE / FROZEN
- Decision: `../../decisions/DEC-0017-m2-stage5-parameter-freeze.md`; full independent 25-point DEV maximin ranking: `../../experiments/m2_stage5_freeze/maximin_dev_ranking.json`.
- Unique maximin winner `(gamma,beta)=(0.7,0.3)` at `p=1`, minimum DEV `P(optimum)=0.005059861935360103`; one global policy `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV` for EVAL. Rejected pre-freeze `(0.5,0.1)` proposal ranked fourth.
- Transpiler frozen at optimization level 3, seed 20261001. Ideal shots frozen at 1024 per seed × five deterministic seeds = 5120 per EVAL instance.
- QOE dimensions frozen descriptively, with no advantage or speedup threshold. Classical heuristic budget unchanged.

### Stage 6: EVAL Unlock and Simulation — COMPLETE / EVAL_EVIDENCE_READY
- Executed exactly the 18 catalog EVAL slots at the Stage 5 frozen global pair; the three SCALING slots were excluded.
- Evidence: `../../experiments/m2_stage6_eval/` with class-separated exact, heuristic, ideal statevector, ideal shots, transpiled resource, grouped analysis, and summary artifacts.
- All exact references matched the frozen catalog; all statevectors passed normalization and one-hot validity; all 90 shot trials retained their frozen seeds and 1024-shot count; all 18 target compilations succeeded.
- Descriptive outcome: weak transfer of this frozen pair. Mean EVAL statevector `P(optimum)=0.0023729625` and enrichment `0.18548×`; 17/18 instances were below uniform-feasible enrichment. Six instances observed zero optimum counts in 5120 ideal shots. No policy changed.
- Noise model and REAL_QPU were not executed. No quantum advantage or speedup claim.

### Stage 7: REAL_QPU Readiness — COMPLETE / REAL_QPU_READY_FOR_HUMAN_APPROVAL
- Decision: `../../decisions/DEC-0018-m2-real-qpu-readiness.md`; report and frozen baselines: `../../experiments/m2_stage7_readiness/`.
- Scientific interpretation remains `WEAK_OUT_OF_SAMPLE_TRANSFER`; hardware validation has a narrower reproducibility/degradation question, not a quantum advantage claim.
- Outcome-independent N3-MED-01 anchor and N4-MED-01 scaling slots verified. Both fixed measured circuits passed read-only live `ibm_fez` ISA and faulty-qubit checks. Proposed workload: 5 × 1024 shots per slot, 10 jobs/10,240 shots total, subject to Stage 8 explicit approval.
- M1 provenance remediation: full raw PrimitiveResult/BitArray, counts, properties/calibration, QASM/layout and job metadata required at execution time. Local synthetic persistence/reload and fail-closed tests passed. No QPU job was submitted.

### Stage 8 and Stage 9: Execution, Provenance Repair, and Hardware Completion

- Stage 8 explicit human approval: `APPROVED / COMPLETE`, restricted to verified free IBM `open-instance`.
- Stage 9 initial stop: `REWORK_REQUIRED / EXECUTION_OR_PROVENANCE_FAILURE` (DEC-0019). Job 1 `db2j7c42ljfc73d4ij4g` completed on `ibm_fez` but raw persistence failed due to non-JSON provider types.
- Stage 9 provenance repair: deterministic canonical serialization, type annotations, and atomic verification implemented in `sources/implementations/m2_qpu_readiness/provenance.py` (`ACCEPTED`).
- Stage 9 resumption: exactly the nine remaining authorized jobs were executed sequentially on `ibm_fez` under Free-Only Open plan constraints with result-time provenance persistence and independent verification.
- Canonical aggregation:
  - `SLOT-EVAL-N3-MED-01` (4 jobs, 4,096 shots): $P(\text{valid})=0.528076$, $P(\text{feasible})=0.350098$, $P(\text{optimum})=0.000732$ (`degraded but measurable signal`).
  - `SLOT-EVAL-N4-MED-01` (5 jobs, 5,120 shots): $P(\text{valid})=0.223242$, $P(\text{feasible})=0.112305$, $P(\text{optimum})=0.000000$ (`failed to preserve useful signal`).
- Historical job `db2j7c42ljfc73d4ij4g` was not retried and remains strictly excluded as `POST_EXECUTION_PROVENANCE_RECOVERY`.
- Free quota consumed: 18 seconds (26s -> 44s, 556s remaining). Zero paid resources used.
- Scientific interpretation: Stage 6 remains `WEAK_OUT_OF_SAMPLE_TRANSFER`; Quantum Advantage Claim: NONE.

## Current M3 WP7 Gate and Blockers

`TASK05_UNIFIED_HUMAN_ACCEPTED / TASK06_WP7_2_COMPLETED_READY_FOR_AUDIT`

Milestone M2 remains formally CLOSED under DEC-0021; Quantum Advantage Claim: NONE.

### M3 Gate G-M3-4A Track 4 Protocol Reconciliation (PR #31, 2026-11-02)
- **Status:** **ACCEPTED / MERGED** via PR [#31](https://github.com/itopall/QIT/pull/31) (squash merge `7f2b5d3527f17def6d27d27ed39873999bc394cd` -> `main`; issues #28, #29, #30, #32, #33).
- **Canonical Normative Protocol:** `docs/m3/TRACK4_COMPARISON_PROTOCOL.md` (SHA-256 `a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d`). Originally frozen on 2026-10-15 and reconciled into `main` on 2026-11-02 via PR #31.
- **Historical Freeze Record:** `docs/m3/G_M3_4A_FREEZE_RECORD.md` (SHA-256 `cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8`).
- **Erratum Record:** `docs/m3/G_M3_4A_ERRATUM_01.md`.
- **H4.2 Decision Clarification:** `docs/m3/G_M3_4A_H42_DECISION_CLARIFICATION_01.md` is **PROPOSED / AWAITING_HUMAN_APPROVAL**. Proposed rules (D4 mandatory telemetry, D1-D9 decision matrix priority, synthetic baseline, and measurement noise separation) are pending human operator review and not yet operative.
- **Gate G-M3-4B / 896-Case Campaign:** **NOT_AUTHORIZED / NOT_RUN**. Zero Aer simulations, zero shots, zero QPU jobs, zero paid APIs executed. Quantum Advantage Claim: NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`).

The WP7 contract is `QIT-M3-WP7-CONTRACT-01 v1.0.1` at `../../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md` (SHA-256 `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`), clarified by `Clarification Addendum v1` and normatively superseded on causality by `QIT-M3-WP7-CONTRACT-01 v1.0.2 — Memory Causality & Attribution Addendum` (`docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_2_MEMORY_CAUSALITY_ADDENDUM.md`).

Under TASK-05 UNIFIED:
1. **Human Acceptance:** Commit `e34fa018e922ca5ada6221029d2e6f9d94f8bf0b` formally accepted by human operator.
2. **TASK-05A (Trust Boundary - F-02 & F-04 Permanent Remediation):** Canlı çalıştırmalarda dış nedensellik enjeksiyonu (`causality_established=True`) kesin olarak engellendi. `execute_guarded_case` içinde `isinstance(guard_instance, CgroupV2LifecycleGuard)` tek ve katı kriter yapıldı.
3. **TASK-05B (Kernel Telemetry & GAP-01):** GAP-01 ve B1 **STRICTLY OPEN** korundu; canlı sistemde güvenli `UNKNOWN_TERMINATION` (Senaryo B3 ve A1.b) titizlikle uygulandı.
4. **TASK-05C (Physical Verification - F-01 Remediation):** 5/5 fiziksel cgroup v2 senaryosu doğrulandı (`reports/task05c_physical_verification.json`).

Under TASK-06 (WP7.2 L2 Implementation — Solver Smoke Integration):
1. **TASK-06A (L2 Authorization Barrier):** `experiments/m3/l2_authorization.py` uygulandı (70/70 PASS). Yalnızca `fixture_01` ve `fixture_02` izinli, timeout $\le 5.0\text{ s}$, fail-closed pre-execution kontrolü.
2. **TASK-06B (Classical Solver Backends):** `experiments/m3/solver_backends.py` uygulandı (29/29 PASS). OR-Tools CP-SAT, pure Python DFS, Greedy, Randomized Search tam entegre. Bağımsız oracle `check_schedule` ile 0 hata. `is_optimal_makespan_proof: False` epistemik kuralı korundu.
3. **TASK-06C (Worker Integration & Telemetry):** `experiments/m3/worker.py` solve modu eklendi (26/26 PASS). $C_1, C_4, C_5$ nanosaniye telemetrisi, $T_{\text{dynamic}} = C_4 + C_5$, $C_6$ ayrıştırması, $\le 1\text{ MiB}$ JSON IPC sağlandı. AST kontrolleri tam korundu.
4. **TASK-06D (L2 Acceptance & Physical Smoke Tests):** 8 duman testi fiziksel delege cgroup altında 1 GiB tavan ve $\le 5.0\text{ s}$ sınırıyla başarıyla tamamlandı (`reports/task06_l2_physical_verification.json`). 552/552 test PASS (50/50 acceptance PASS).


## M3 WP7 C5.2-B — Synthetic Cleanup Proof Persistence (2026-10-23)

Status: `APPROVED_SYNTHETIC_SCOPE / GOVERNANCE_RECORDING_COMPLETE / INDEPENDENT_SECURITY_AUDIT_PENDING / PRODUCTION_NOT_AUTHORIZED` (`../../decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md`).

**C5.2-B: `SYNTHETIC_SCOPE_CLOSED / TECHNICAL_ACCEPT / COMMITTED / PRODUCTION_BLOCKED`** (2026-10-23, DEC-0024 §13).
- The audited C5.2-B content is committed locally in `cfa85f81e71e9ef949e8c9f626e67e74573127f9` (not pushed).
- This closure record itself is `CLOSURE_COMMITTED` (`71eee1da9715a5afea7ca1322b6cdce56313439d`; not pushed).
- Evidence: `../../audits/2026-10-23-m3-wp7-c5-2b-audit-01-final-independent-technical-acceptance.md` (`d1926e95…`) and `../../audits/2026-10-23-m3-wp7-c5-2b-audit-02-d2-independent-technical-acceptance.md` (`837ca647…`); `LOCAL_SOURCE_MATCH_VERIFIED` (not cryptographic provenance); code hash `FULL_MATCH`.
- Closure covers the synthetic/disposable scope only. Audit independence `PARTIAL`; independent security audit `PENDING`; GAP-C5.2-01 OPEN; NORM-06 OPEN; GAP-01/B1 OPEN; live L3 BLOCKED; persistent migration NOT_AUTHORIZED; C6 not started or authorized.
- Earlier statement ("C5.2-B final closure is not declared") is superseded for the synthetic scope only.

1. **Technical (D2):** `ACCEPT` only for the audited content hashes of `experiments/m3/benchmark_ledger.py`, `experiments/m3/test_benchmark_ledger.py`, `experiments/m3/trusted_cleanup_proof.py`, `requirements.txt` (hashes in DEC-0024 §1). 508 PASS reported by both audits. Reports archived verbatim in `../../audits/` (AUDIT-01 `d1926e95…`, AUDIT-02 `837ca647…`; source integrity `LOCAL_SOURCE_MATCH_VERIFIED` — byte match against unsigned local session records, not cryptographic provenance). Full code hash: `FULL_MATCH` (DEC-0024 §1). Code is uncommitted on top of HEAD `9efb110`.
2. **Audit independence:** `PARTIAL` — separate session only; not a full independent security audit. DEC-0023 independent security audit remains OPEN.
3. **Human approval (D1):** DEC-0023 §6 deviation accepted retroactively solely for the synthetic/disposable C5.2-B scope. OS-separated authority requirement retained; no production recovery, persistent migration, live L3 or C6 authority.
4. **DEC-0024 scope:** 14-column `cleanup_proofs` (DEC-0023 §4.2), `consumed_cleanups` single-use consumption, immutability triggers, test-only `DisposableMigrationHarness` migration (production ledger exposes no migration path), signed Ed25519 proof re-verification from persisted rows, Policy B strict terminal immutability (`COMPLETED`, `TIMEOUT`, `MEMORY_LIMIT_EXCEEDED`, `FAILED`, `CRASH_ABORTED`; identical rewrite also rejected; `max_retries = 0`).
5. **GAP-C5.2-01:** `OPEN`. AUDIT-02 §6: an unissued `authorization_id`, a random worker PID/starttime, a random `cgroup_path` and a random `authority_identity` are accepted by the synthetic harness (a mismatched `cgroup_nonce`/`boot_id` is rejected). Closure: approved durable schema design, durable authorization and worker identity records, negative security tests, independent audit.
6. **Open risks (reconciled against archived AUDIT-01/AUDIT-02, DEC-0024 §9; none closed):** AUDIT-01 P3-1 → AUDIT-02 P2-1 (read-only API file/WAL side effects); AUDIT-01 P3-2 (trigger body substring validation, `WHEN 0` accepted); AUDIT-01 BİLGİ → AUDIT-02 P2-3 (init repairs before validation); AUDIT-01 P3-3 (migration helper accepts any ledger; H2-A covers production isolation only); AUDIT-01 P3-4 (raw `OperationalError` on auto-init path); S-2/BİLGİ → AUDIT-02 P2-2 (`cryptography` transitive hard dependency, no upper bound); H2-6 pre-existing auto-init effects; AUDIT-02 P3-1 (= GAP-C5.2-01), P3-2 (60 s tolerance), P3-3 (SQLite ≥ 3.37); NORM-06 not implemented; GAP-01/B1 STRICTLY OPEN.
7. **Production blockers:** DEC-0024 §10. Production recovery remains fail-closed (NORM-07, NORM-12); live L3 `BLOCKED_BY_AUTHORITY_DESIGN`; C6 not authorized.
8. **Governance records:** DEC-0023 §7 status reconciliation appended; DEC-0024 created; `PROJECT_STATE.md` updated; handoff `../../handoffs/2026-10-23-m3-wp7-c5-2b-governance-closure.md`. Not committed.

### Open reconciliation item — TASK-07A … C5.1 canonical records
Commits `86c084c` (TASK-07C.2 security contract), `eb37b30` (C1 crash-recovery ledger preparation), `44d658c` (C2 durable spawn intent / pinned cgroup identity), `96466f2` (C3 pidfd termination / physical cleanup evidence) and `9efb110` (DEC-0023 + C5.1 synthetic proof foundation) are in Git history, but their acceptance status was never recorded in this file or `PROJECT_STATE.md`. This item remains **OPEN**; no acceptance is inferred here from commit messages.

### Next gate
`C5_2_DURABLE_BINDING_DESIGN_GATE` (design-only, DEC-0024 §11) and, separately, `DEC-0023_INDEPENDENT_SECURITY_AUDIT`. The earlier `M3_WP7_3_SCOPING_AND_AUDIT` gate and the 896-case campaign remain subject to these blockers.

## M3 WP7 M7A — Pure Verifiers P-2 / P-5 (2026-10-25, Limited Acceptance)

Status: `DEC-0026 LIMITED_ACCEPTANCE_APPROVED / PURE_VERIFIERS_ONLY / PRODUCTION_BLOCKED` (`../../decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md`); evidence index `../../audits/2026-10-23-m3-wp7-m7a-evidence-index.md`; handoff `../../handoffs/2026-10-23-m3-wp7-m7a-canonical-integration.md`.
- Components: P-2 reduced-credential verifier (M7A-T1: `experiments/m3/m7_errors.py`, `m7_credential_verifier.py`, `test_m7_credential_verifier.py`) and P-5 cgroup v2 path verifier (M7A-T2: `m7_cgroup_path_verifier.py`, `test_m7_cgroup_path_verifier.py`). Pure parsing/comparison only; all five files **untracked** on HEAD `1a7e367`; hashes in DEC-0026 §1 (5/5 match).
- `REPRODUCED_SYNTHETIC_TEST_RESULT` (QIT-M7A-EVIDENCE-01, 2026-10-25): P-2 231 PASS, P-5 240 PASS, combined 471 PASS (0.40s; Python 3.10.12, pytest 6.2.5, exit 0, 0 FAIL, 0 SKIP).
- `ACCEPTED_GAP`: absence of original T1/T2 GATE-2 reports and raw logs is formally acknowledged and recorded as an accepted historical evidence gap.
- Unchanged: identity binding `NOT_ESTABLISHED`; actual cgroup containment `NOT_VERIFIED`; DEC-0025 `DRAFT (not approved)`; GAP-C5.2-01 `OPEN`; NORM-06 `OPEN`; GAP-01/B1 `STRICTLY OPEN`; production recovery `BLOCKED`; live L3 `BLOCKED`; durable migration `NOT_AUTHORIZED`; C6 `NOT_AUTHORIZED`; no quantum advantage claim.
- Next: separately authorized tracking commit of the five verifier files and governance records.

---

## Solver MVP Benchmark Extension — Task 31A, 31B, 31C & 31D Status

- Task 31A: `PROTOCOL_FROZEN / NOT_EXECUTED`.
- Task 31B: `ACCEPTED / CLOSED — FIXTURE DATASET FROZEN` (32/32 fixtures).
- Task 31C: `ACCEPTED / CLOSED — CONTROLLED CLASSICAL BENCHMARK COMPLETED` (32/32 optimal, 100% oracle validated).
- Task 31D: `ACCEPTED / CLOSED — CONTROLLED IDEAL QAOA TRANSFER CAMPAIGN COMPLETED` (32/32 evaluated under atomic SQLite ledger and cgroup v2 ceiling; 31 positive, 1 negative transfer; sign test $p = 7.68 \times 10^{-9}$; Task 31 closed under `scientific_closure.md`).
- Quantum Advantage Claim: NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`).
- Next gate: `M3_WP7_3_SCOPING_AND_AUDIT`.
- Product benchmark (`qit_solver/benchmark.py`) gap fields, 2026-10-24: QIT-SCI-01 optimality evidence `COMPLETED` (`a0f0f63`); QIT-SCI-02 numerical integrity `COMPLETED / UNCOMMITTED` — gaps go through `lower_bound.checked_gap`, with `gap_to_proven_exact_status` / `gap_to_lower_bound_status` (`COMPUTED`, `ZERO_WITHIN_TOLERANCE`, `INCONSISTENT_NEGATIVE`, `UNAVAILABLE`, `NON_FINITE`). Details and limits in `../../PROJECT_STATE.md`. Research M3/M7A records above are unaffected.

---

## Canonical Scaling Benchmark Extension — TASK_OPT_08–11 Status (2026-10-26)

- Task OPT_08: `ACCEPTED / CLOSED — BENCHMARK READINESS AUDIT`. Evaluated existing benchmark fixtures, problem sizes ($N=3, 4$), constraint bands, and classical repair behavior.
- Task OPT_09A: `ACCEPTED / CLOSED — MINIMUM-DISTANCE REPAIR IMPLEMENTED`. Classical repair operator restricted to minimum Hamming distance projection with original objective tie-breaking, ensuring repair does not act as an unconstrained optimizer.
- Task OPT_09B: `ACCEPTED / CLOSED — RANDOM CONTROL ADAPTER IMPLEMENTED`. Uniform Bernoulli(0.5) sampling registered as `random_raw` and `random_repaired` baseline solvers with identical encoding and repair operators.
- Task OPT_09C: `ACCEPTED / CLOSED — MULTI-SOLVER BENCHMARK RUNNER INTEGRATED`. Six-mode benchmark runner integrated with sealed fixture verification, exact budget accounting, and strict fairness disclosures.
- Task OPT_10A: `ACCEPTED / CLOSED — FAIR TOTAL SAMPLE BUDGET ENFORCEMENT`. Exact total sample budget validation resolved (`resolve_stochastic_sample_budget`); rejects mismatches; enforces exact total budget ($N_{\text{total}} = 1024$) across QAOA parameter search ($4 \times 256 = 1024$) and random sampling ($1 \times 1024 = 1024$).
- Task OPT_10: `ACCEPTED / CLOSED — CANONICAL SCALING BENCHMARK EXECUTED`. 150/150 trials completed across 5 sealed evaluation slots (`SLOT-EVAL-N3-LOW-01`, `SLOT-EVAL-N3-MED-01`, `SLOT-EVAL-N4-LOW-01`, `SLOT-EVAL-N4-MED-01`, `SLOT-EVAL-N4-HIGH-01`) and 6 solver modes with 5 repeats. Reports: `reports/task_opt_10/scaling_benchmark.json` and `scaling_benchmark.md`.
- Task OPT_11: `ACCEPTED / CLOSED — EVIDENCE REVIEW & M3 HANDOFF` (`decisions/DEC-0027-canonical-scaling-benchmark-and-m3-handoff.md`; handoff `../../handoffs/2026-10-26-task-opt-11-m3-evidence-review-and-handoff.md`). Programmatic recalculation confirmed 150/150 runs valid, 0 discrepancies across summary and markdown reports.
- Scientific Findings:
  1. Quantum Advantage Claim: **NONE** (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`). In ideal local statevector simulation ($p=1$, 12–16 qubits), QAOA parameter search fails to demonstrate superiority over uniform Bernoulli random sampling in feasible sample density or objective quality.
  2. Classical Repair Dominance: `random_repaired` matches `quantum_repaired` at 100% feasibility and 100% exact optimum hit rate across all 5 evaluation instances, proving solution quality is driven by the classical repair search, not quantum state preparation.
  3. Classical Heuristic Superiority: `classical_heuristic` achieves 100% optimal solutions with 0.0% gap across all instances in $\sim 0.0021\text{ s}$ ($\sim 65\times$ faster than raw QAOA, $\sim 120\times$ faster than repaired QAOA).
- Immediate Next Gate: `SCALING_MILESTONE_SCOPING_GATE` (Practical resource allocation scalability: $N \in \{10, 25, 50, 100\}$ tasks, classical heuristic and exact MIP/CP-SAT baselines; quantum simulation kept in separate research track $\le 16$ qubits).

---

## Classical Scaling Benchmark Extension — TASK_OPT_13A–13E Status (2026-10-26)

- Task OPT_13A: `ACCEPTED / CLOSED — SCALING INSTANCE GENERATOR & CANDIDATE SUITE`. Generator implemented in `qit_solver/scaling_generator.py`; 12 unsealed candidate instances generated across $N \in \{10, 25, 50, 100\}$ and LOW/MED/HIGH pressure bands. Manifest created at `reports/task_opt_13a/scaling_candidates_manifest.json` (`status: CANDIDATE_UNSEALED`; 12/12 SHA-256 verified).
- Task OPT_13B: `ACCEPTED / CLOSED — CP-SAT RESOURCE ALLOCATION SOLVER`. Isolated Google OR-Tools CP-SAT adapter implemented in `qit_solver/cp_sat.py` (`CP_SAT_SOLVER_ID = "cp_sat"`), registered as opt-in classical solver preserving defaults, with lossless integer cost scaling ($scale = 1$, verified via rational Fraction and float round-trip) and independent validator integration. Unit tests: 12/12 PASS (`tests/test_cp_sat_solver.py`).
- Task OPT_13C: `ACCEPTED / CLOSED — CLASSICAL HEURISTIC PERFORMANCE OPTIMIZATION`. `qit_solver/classical_heuristic.py` optimized (pre-cached eligible lists/sets and cost map; pre-computed base task pairs; redundant dict copies eliminated). 1.41x–1.68x speedup achieved with 100% bit-for-bit behavioral equivalence and deterministic tie-breaking verified across all 12 candidate instances.
- Task OPT_13D: `ACCEPTED / CLOSED — CLASSICAL SCALING BENCHMARK EXECUTED`. 120/120 trials completed across 12 candidate instances and 2 solvers with 5 repeats under isolated subprocess execution (40.0s timeout, 2048 MiB address space ceiling). CP-SAT achieved 100% proof rate (60/60 OPTIMAL, zero bound gap); classical heuristic achieved 100% feasibility (60/60) and 0.0000 optimality gap across all instances. Reports: `reports/task_opt_13d/scaling_benchmark.json` and `scaling_benchmark.md`.
- Task OPT_13E: `ACCEPTED / CLOSED — SCALING EVIDENCE REVIEW & M3 HANDOFF` (`decisions/DEC-0028-classical-scaling-benchmark-and-m3-decomposition-readiness.md`; handoff `../../handoffs/2026-10-26-task-opt-13e-scaling-evidence-review-and-handoff.md`). Programmatic audit confirmed 120/120 trials valid, 0 discrepancies across metric recalculation, pairwise objectives, gaps, and runtime medians.
- Scientific Findings:
  1. Quantum Advantage Claim: **NONE** (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`). Local gate-level simulation remains constrained to $\le 16$ qubits, while classical CP-SAT certifies global optimality for up to 386 boolean variables ($N=100$) in milliseconds to 1.2 seconds.
  2. Constraint Pressure Crossover Dynamics: Under tight constraint pressure (HIGH), CP-SAT prunes search spaces rapidly and is **26.4x faster** than the local search heuristic at $N=100$ (14.5 ms vs 381.4 ms). In unconstrained spaces (LOW), the heuristic reaches the optimum in 84.5 ms, while CP-SAT spends 1.22 seconds completing branch-and-bound proofs.
  3. Epistemic Heuristic Status: Heuristic objective equality on benign synthetic instances does not independently certify optimality; mathematical optimality requires dual bound convergence.
  4. Adversarial Need: Deceptive/adversarial instances are required to induce meaningful heuristic optimality gaps before decomposition techniques can be rigorously evaluated.
- Immediate Next Gate: `DECOMPOSITION_SCOPING_AND_ADVERSARIAL_BENCHMARK_GATE` (Direction A: Adversarial instance generation to expose heuristic sub-optimality, followed by Direction B: Bounded hybrid quantum decomposition research with explicit classical-only controls and strict decomposition overhead tracking).

---

## Adversarial Benchmark & Hybrid Decomposition Extension — TASK_OPT_14A–15C Status (2026-10-26)

- Task OPT_14A: `ACCEPTED / CLOSED — ADVERSARIAL BENCHMARK DISCOVERY & CANDIDATE GENERATION`. Adversarial generator implemented in `qit_solver/adversarial_generator.py` spanning 4 families (`cyclic_permutation_trap`, `deceptive_chasing_chain`, `four_way_exchange_cycle`, `interleaved_bottleneck_cliff`) across $N \in \{10, 25, 50, 100\}$. 48 unsealed candidates generated (32 exploratory + 16 holdout; manifest `reports/task_opt_14a/adversarial_manifest.json`, 48/48 verified). 39/48 instances (81.25%) exposed certified heuristic optimality gaps up to 93.15%.
- Task OPT_14B: `ACCEPTED / CLOSED — ADVERSARIAL BENCHMARK VALIDATION & MULTI-REPEAT AUDIT`. 480 trials executed across 48 candidates, 2 solvers, 5 repeats (`reports/task_opt_14b/adversarial_validation.json` and `.md`). 240/240 CP-SAT trials achieved `PROVEN_OPTIMAL` with zero dual gap under lossless integer scaling; 240/240 heuristic trials achieved 100% feasibility. Certified heuristic gaps persisted identically across all 5 repeats per instance, confirming deterministic local search trapping.
- Task OPT_15A: `ACCEPTED / CLOSED — HYBRID DECOMPOSITION FOUNDATION PILOT`. 4-task neighborhood extraction, combinatorial enumeration, and delta-guaranteed reintegration implemented in `qit_solver/decomposition.py`. Evaluated 600 subproblems (12 $N=25$ candidates $\times$ 50 neighborhoods; `reports/task_opt_15a/pilot_decomposition_report.json` and `.md`). Combinatorial enumeration and CP-SAT matched 100% (600/600). Decomposition improved 9/12 instances, closing an average of 13.05% of the initial gap (and 37.5% on `deceptive_chasing_chain`).
- Task OPT_15B: `ACCEPTED / CLOSED — QUANTUM SUBPROBLEM ADAPTER & FAIR CLASSICAL COMPARISON`. Opt-in QAOA subproblem adapter implemented in `qit_solver/quantum_subproblem.py` ($p=1$, 1024 shots/neighborhood) and evaluated on 99 neighborhoods from the $N=25$ suite (`reports/task_opt_15b/quantum_subproblem_report.json` and `.md`). Across 101,376 shots, 194 samples were feasible (0.191% feasibility rate; 20 neighborhoods had 0 feasible shots). QAOA raw achieved 0/99 accepted moves. Classical enumeration and CP-SAT identified improving moves in 31/99 neighborhoods (100% agreement, 99/99).
- Task OPT_15C: `ACCEPTED / CLOSED — SCIENTIFIC SYNTHESIS AND MILESTONE DECISION` (`decisions/DEC-0029-hybrid-decomposition-and-quantum-subproblem-synthesis.md`; handoff `../../handoffs/2026-10-26-task-opt-15c-synthesis-and-milestone-decision.md`).
- Scientific Findings:
  1. Quantum Advantage Claim: **NONE** (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`). Standard soft-penalty QAOA with unconstrained transverse X-mixers failed to produce a single improving move across 101,376 shots (0/99 accepted).
  2. Subspace Leakage: The 16-qubit one-hot space contains 65,536 basis states, of which only 256 (0.39%) are structurally valid and even fewer satisfy resource capacities. Unconstrained mixers disperse the quantum state, resulting in a severe 0.191% feasibility rate.
  3. Classical Runtime Dominance: Classical enumeration solved 4-task subproblems in **0.65 ms** on average (**566x faster** than simulated QAOA at 366.48 ms), while CP-SAT solved them in **2.81 ms** (**131x faster**).
  4. Classical Repair Attribution: Repaired QAOA and Repaired Random Control reached identical certified optimums ($N_{\text{repair}} = 3$), confirming that solution recovery is driven by classical post-processing rather than quantum state preparation.
- Architecture Decision (DEC-0029):
  Adopt **Option C: Measurable-Evidence Hybrid Architecture** with classical large-neighborhood search (Option B) as the operational default. Quantum subproblem optimization is parked as an optional research module, requiring simulation evidence of $P_{\text{feas}} \ge 50\%$ under constraint-preserving formulations before any costly quantum or hardware experiments are authorized.
- Immediate Next Gate: `HYBRID_LNS_AND_CONSTRAINED_MIXER_DESIGN_GATE` (Step 1: Classical multi-neighborhood search and adaptive selection; Step 2: Analytical evaluation of constraint-preserving XY mixers on 4-task subproblems).

---

## Classical Large-Neighborhood Optimization & Quantum Closure — TASK_OPT_16A–16D Status (2026-10-26)

- Task OPT_16A: `ACCEPTED / CLOSED — ADAPTIVE CLASSICAL LARGE-NEIGHBORHOOD SEARCH BENCHMARK`. 48 adversarial candidates evaluated across 3 neighborhood policies (fixed $k=4$, fixed $k=6$, adaptive $k \in \{4, 6\}$) with 50-step budget ($7,200$ subproblem evaluations; reports `reports/task_opt_16a/adaptive_lns_benchmark.json` and `.md`). Fixed $k=6$ achieved superior performance, closing **12.41%** of the mean gap (reducing mean heuristic gap from 30.34% to **17.93%**, with 33 accepted moves), outperforming adaptive $k=4/6$ (closed 9.99%, remaining gap 20.36%). On $N=25$, fixed $k=6$ reduced gap to **6.24%** (closing 24.42%). Mean wall-clock per 50-step run: 70.8 ms ($k=4$), 86.2 ms ($k=6$), 77.7 ms (adaptive). Full-problem CP-SAT certified global optimality (**0.00% gap**) across all 48 instances in mean runtime of **9.75 ms**.
- Task OPT_16B: `ACCEPTED / CLOSED — CONSTRAINT-PRESERVING MIXER FEASIBILITY STUDY`. Analytical and discrete mathematical analysis of constraint-preserving quantum mixers on 4-task subproblems (`reports/task_opt_16b/analytical_checks.json` and `mixer_feasibility_study.md`). Proven mathematically: (1) $[H_M, W_t] = 0$ preserves per-task Hamming weight, eliminating the 99.6% non-one-hot leakage; (2) $[H_M, N_r] \ne 0$: single-task excitation mixers do NOT preserve multi-task capacity bounds; (3) under tight capacities ($C_{\text{res}} = \{1, 1, 1, 1\}$), the feasible subgraph under single-task moves decomposes into **24 completely isolated components**, proving that capacity constraints trap the mixer unless capacity-infeasible intermediate states are traversed.
- Task OPT_16C: `ACCEPTED / CLOSED — CONSTRAINT-PRESERVING QUANTUM SIMULATION COMPARISON`. Gate-level AerSimulator experiment across 16 representative 4-task neighborhoods (4 families, 3 capacity regimes, 8 improving + 8 non-improving, exploratory and holdout) evaluated across 3 deterministic seeds ($163,840$ total shots evaluated; reports `reports/task_opt_16c/simulation_comparison.json` and `.md`). Structural validity: 100.0% for Formulation A (16q XY ring) and Formulation B (8q compact binary) vs 0.39% for Control D (unconstrained 16q X QAOA). Full capacity feasibility: Formulation A: **32.75%** (95% CI: $[32.34\%, 33.17\%]$); Formulation B: **32.23%** (95% CI: $[31.81\%, 32.64\%]$); Control C (uniform random one-hot): **41.74%**; Control D: **0.17%**. Improving move sample rate: Formulation A: 0.163%; Formulation B: 0.173%; Control C: 0.248%. Classical exhaustive enumeration solved identical subproblems in **0.569 ms** (**1,186x faster** than Formulation A, **301x faster** than Formulation B). DEC-0029 decision gate evaluation: Condition A ($P_{\text{feas}} \ge 50\%$) **FAILED**; Condition B (Enrichment over Control C) **FAILED** (differences strictly non-positive). Verdict: `FAIL_BOTH_GATES_A_AND_B`.
- Task OPT_16D: `ACCEPTED / CLOSED — QUANTUM RESEARCH CLOSURE & MILESTONE DECISION` (`decisions/DEC-0030-quantum-subproblem-closure-and-classical-optimization-readiness.md`; handoff `../../handoffs/2026-10-26-task-opt-16d-quantum-research-closure.md`).
- Scientific Findings:
  1. Quantum Advantage Claim: **NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**. Neither constraint-preserving XY ring mixers nor compact binary encodings provide optimization enrichment over matched classical random controls.
  2. Capacity Infeasibility Bottleneck: Eliminating one-hot leakage fails to restore competitive feasibility when capacity constraints are active.
  3. Classical Dominance: Exact classical enumeration is >300x faster than simulated QAOA at $k=4$, and CP-SAT certifies global optimality for $N \le 100$ in $<10\text{ ms}$.
- Milestone Decision (DEC-0030):
  The DEC-0029 quantum subproblem research branch is **FORMALLY CLOSED AND PARKED**. QIT transitions to **Milestone L4: Classical Industrial Optimization & Exact-Heuristic Synergy**, adopting OR-Tools CP-SAT as the primary exact operational engine ($N \le 100$) and Fixed $k=6$ Large-Neighborhood Search as the scalable metaheuristic engine ($N > 200$).
- Immediate Next Gate: `CLASSICAL_SCALING_AND_PRODUCT_READINESS_GATE` (Superseded by TASK_OPT_17A–17C).

---

## Classical Scaling Benchmark & Operational Decision — TASK_OPT_17A–17C Status (2026-10-26)

- Task OPT_17A: `ACCEPTED / CLOSED — CLASSICAL L4 SCALING READINESS REPORT`. Audited previous empirical scaling data, identified $O(N^4)$ dynamic programming state counter bottleneck in instance generator, established 10,000 swap evaluation cap for classical heuristic, and defined bounded scaling benchmark design across $N \in \{100, 200, 500, 1000\}$ (`reports/task_opt_17a/scaling_readiness.json` and `.md`).
- Task OPT_17B: `ACCEPTED / CLOSED — GUARDED CLASSICAL SCALING BENCHMARK CAMPAIGN`. 64 trials completed across 16 instances (4 adversarial families $\times$ 4 scales $N \in \{100, 200, 500, 1000\}$) and 4 solvers (`full_problem_cp_sat`, `budget_limited_classical_heuristic`, `fixed_k6_lns`, `adaptive_k4_6_lns`) under 30.0s timeout and 2048.0 MB ceiling (`reports/task_opt_17b/scaling_benchmark.json` and `.md`). Key results:
  1. CP-SAT achieved 100% `OPTIMAL` status (16/16) with 0.00% dual bound gap.
  2. At $N=1000$, CP-SAT mean solver runtime was **204.55 ms** and mean end-to-end time was **263.01 ms**.
  3. Bounded heuristic capped runtimes at $<2.2\text{ s}$ but terminated with `pair_evaluation_budget_exhausted` on all 12 trials where $N \ge 200$, leaving mean optimality gaps of $43.9\%$ ($N=200$), $43.0\%$ ($N=500$), and $85.2\%$ ($N=1000$).
  4. LNS ($k=6$ and adaptive $k=4/6$) was dominated by full CP-SAT, closing $<0.8\%$ gap at $N=1000$ while running at comparable or slower end-to-end times ($214–234\text{ ms}$).
  5. Peak physical memory was 1152.5 MB; total campaign completed in 29.26 s (`resource_gate.passed = True`).
- Task OPT_17C: `ACCEPTED / CLOSED — CLASSICAL SOLVER DECISION & PRODUCT READINESS AUDIT` (`decisions/DEC-0031-cp-sat-default-solver-and-product-readiness.md`).
  1. Quantum Advantage Claim: **NONE (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`)**.
  2. Solver Decision: CP-SAT adopted as the recommended default solver candidate for canonical constrained resource allocation ($N \le 1000$).
  3. Product Readiness Gap Analysis: Identified 7 architectural gaps across solver registry/selection, input envelope schema, timeout/UNKNOWN error handling, certified-bound and optimality proof classification, end-to-end testing, observability, and web UI integration.
  4. Production Readiness Claim: **NONE**. Operational integration required before production claims.

---

## Operational CP-SAT Pipeline Integration & Acceptance — TASK_OPT_18A–18C Status (2026-10-27)

- Task OPT_18A: `ACCEPTED / CLOSED — CP-SAT OPERATIONAL PIPELINE INTEGRATION & VERIFICATION` (`reports/task_opt_18a/cp_sat_integration_report.md`). Implemented end-to-end integration of OR-Tools CP-SAT as recommended default solver for constrained resource allocation:
  1. Registry & selector: `create_default_registry(include_cp_sat=True)` with auto-selection routing to CP-SAT.
  2. Parameter forwarding: CLI `--cp-sat-time-limit`, `--cp-sat-workers`, `--cp-sat-seed` and API `cp_sat` configuration dict.
  3. Structured error handling: 422 `NO_FEASIBLE_ALLOCATION` for combinatorial infeasibility, clean timeout mapping, and strict input validation.
  4. Dual bound and proof certification: `VALIDATED_PROVEN_OPTIMAL` minting under verified CP-SAT OPTIMAL proofs.
  5. Web UI: Section 05 JSON solve & compare panel, Section 03/04 solver dropdown.
- Task OPT_18B: `ACCEPTED / CLOSED — OPERATIONAL ACCEPTANCE AUDIT` (`reports/task_opt_18b/operational_acceptance.md`). Independent end-to-end audit across CLI, API, and Web workflows under headless Chromium. Discovered 3 minor sync defects (web UI explanation contradiction, auto-selection test assertion, 4-solver comparison test count).
- Task OPT_18C: `ACCEPTED / CLOSED — TARGETED ACCEPTANCE REWORK`. Resolved all 3 acceptance defects:
  1. `qit_solver/web/app.js`: Added explicit `cp_sat` branch to `solverExplanation(a)` claiming proven optimality for the mathematical model only when `PROVEN_MODEL_OPTIMUM` is certified. Verified in headless Chromium.
  2. `tests/test_web.py`: Replaced legacy solver assertion with precise check that `constrained_resource_allocation` selects `cp_sat` when OR-Tools is available.
  3. `tests/test_mvp06_json_web.py`: Updated comparison test to assert all 4 solver IDs, 4 completed results, and `4/4` comparison status.
- Verification: Full regression selection **94/94 PASS** (72.98 s); real browser smoke test PASS; CLI and API smoke tests PASS.
- Sınırlar: CP-SAT kısıtlı kaynak atama ($N \le 1000$) modeli için varsayılandır; makine çizelgeleme için `exact_reference` ve `classical_heuristic` korunur; kuantum avantajı iddiası YOKTUR (`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`); localhost/tek worker sınırları geçerlidir; tam üretim hazırlığı iddiası yoktur.
- Immediate Next Gate: `MILESTONE_L4_CLOSURE_OR_NEXT_ROADMAP_GATE` (Superseded by TASK_OPT_19A).

---

## Milestone L4 Formal Closure & Product Roadmap — TASK_OPT_19A Status (2026-10-27)

- Task OPT_19A: `ACCEPTED / CLOSED — MILESTONE L4 CLOSURE & PRODUCT ROADMAP` (`decisions/DEC-0032-milestone-l4-closure-and-product-roadmap.md`, `reports/milestone_l4_closure.md`).
- Milestone L4 Evaluation:
  1. CP-SAT is the verified recommended default for bipartite constrained resource allocation ($N \le 1000$).
  2. 16/16 scaling instances solved to certified optimality with 0.00% gap (TASK_OPT_17B).
  3. 94/94 operational regression tests verified PASS (TASK_OPT_18C / TASK_OPT_19A audit).
  4. CLI, REST API, and real headless Chromium browser workflows verified operational.
  5. Independent validation and cryptographic proof minting verified working without bound fabrication.
  6. No production deployment has occurred; operation is restricted to local single-worker environment.
- Verdict: Milestone L4 is formally **CLOSED AND ACCEPTED** (`MILESTONE_L4_CLOSED`).
- Practical Product Roadmap:
  1. Rank 1: Real-World Constraint Modeling (Milestone P1: Multi-attribute worker skills, availability shifts, min/max workload balancing).
  2. Rank 2: User-Facing Workflow & Usability (Milestone P2: Operative usability, assignment matrix visualization, interactive schedule adjustments).
  3. Rank 3: Enterprise Data Ingestion (Milestone P3: Structured CSV/XLSX schema ingestion, dirty data error localization).
  4. Rank 4: Complex Scheduling Engine (Milestone P4: Precedence graphs, disjunctive machine constraints via CP-SAT interval variables).
  5. Rank 5: Production Hardening (Milestone P5: Multi-worker concurrency, cgroup memory enforcement, telemetry).
- Next Proposed Implementation Task: `TASK_OPT_20A: REAL-WORLD CONSTRAINT MODELING — MULTI-ATTRIBUTE WORKER SKILLS & WORKLOAD BALANCING IN CP-SAT`.
- Immediate Next Gate: `MILESTONE_P1_OPENING_GATE`.
