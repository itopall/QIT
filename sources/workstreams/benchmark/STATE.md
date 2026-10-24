# Benchmark — canonical workstream state

Status: M1_CLOSED; M2_CLOSED / COMPLETE (DEC-0021); M3 WP7 C5.2-B `SYNTHETIC_SCOPE_CLOSED / TECHNICAL_ACCEPT / COMMITTED / PRODUCTION_BLOCKED` (closure record `CLOSURE_COMMITTED`, `71eee1da9715a5afea7ca1322b6cdce56313439d`); M7A P-2/P-5 pure verifiers `DEC-0026 LIMITED_ACCEPTANCE_APPROVED (pure verifiers only, production blocked)`; Gate = C5_2_DURABLE_BINDING_DESIGN_GATE
Date: 2026-10-23 (previous: 2026-10-18)
Basis: `../../QIT_M2_BENCHMARK_PROTOCOL.md`, `../../QIT_M2_BENCHMARK_CONFIG.json`, decisions `DEC-0014`, `DEC-0015`, `DEC-0021`, `DEC-0022`, `DEC-0023`, and `DEC-0024`; WP7 contract v1.0.1, clarification addendum v1, and TASK-07C.2 Security Addendum `v1.0.0-canonical`.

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

Milestone M2 remains formally CLOSED under DEC-0021; Quantum Advantage Claim: NONE. M3 Track 4 protocol freeze and WP6 component freeze remain in force. The WP7 contract is `QIT-M3-WP7-CONTRACT-01 v1.0.1` at `../../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md` (SHA-256 `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`), clarified by `Clarification Addendum v1` and normatively superseded on causality by `QIT-M3-WP7-CONTRACT-01 v1.0.2 — Memory Causality & Attribution Addendum` (`docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_2_MEMORY_CAUSALITY_ADDENDUM.md`).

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
