# Benchmark — canonical workstream state

Status: M1_CLOSED; M2_CLOSED / COMPLETE (DEC-0021); M3 WP7 documentation rework prepared; Gate = DOCUMENTATION_INDEPENDENT_REVIEW
Date: 2026-10-18
Basis: `../../QIT_M2_BENCHMARK_PROTOCOL.md`, `../../QIT_M2_BENCHMARK_CONFIG.json`, decisions `DEC-0014`, `DEC-0015`, `DEC-0021`, and `DEC-0022`; WP7 contract v1.0.1 and clarification addendum v1.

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

`DOCUMENTATION_INDEPENDENT_REVIEW`

Milestone M2 remains formally CLOSED under DEC-0021; Quantum Advantage Claim: NONE. M3 Track 4 protocol freeze and WP6 component freeze remain in force. The WP7 contract is `QIT-M3-WP7-CONTRACT-01 v1.0.1` at `../../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md`; its original SHA-256 is `018ea8361e0c52b09656ec895498190acba7d509ee094f5f3f8067715b9e8ed8`. The [clarification addendum](../../../docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0_1_CLARIFICATION_ADDENDUM_V1.md) and [DEC-0022](../../decisions/DEC-0022-m3-wp7-budget-guard-architecture.md) are **DOC_REWORK_PREPARED / PENDING_INDEPENDENT_REVIEW**, not independently accepted.

WP7.1-01, WP7.1-02 and WP7.1-03 are **LOCAL_COMMIT_COMPLETE**; this does not assert independent acceptance. WP7.1-04 design review completion was reported, but no persistent review report was located; independent verification of that completion remains open. OQ-01–OQ-05 (and F-01 Option A): **OPERATOR_REPORTED_APPROVAL / INDEPENDENT_EVIDENCE_UNVERIFIED** (recorded under DEC-0022 as operator statement; not independently verified repository acceptance). Documentation gate: **DOC_REWORK_PREPARED / PENDING_INDEPENDENT_REVIEW**; preparation does not imply acceptance. WP7.1-04A and WP7.1-04B are **NOT_AUTHORIZED**; L2 and L3 are **NOT_AUTHORIZED**. NB-04 fallback PID reuse, NB-05 delegated cgroup v2 root, NB-06 duplicate `cgroup.events` keys and NB-07 invalid `populated` values are each **BLOCKER_BEFORE_INTEGRATION**: fix and independently review before WP7.1-04B. L1 synthetic work cannot close real cgroup verification.

---

## Solver MVP Benchmark Extension — Task 31A, 31B & 31C Status

- Task 31A: `PROTOCOL_FROZEN / NOT_EXECUTED`. Protocol: `../../../experiments/task31a/preregistration.md`, `statistical_analysis_plan.md`, `fixture_design.md`, `resource_budget.md`, `freeze_manifest.md`.
- Task 31B: `ACCEPTED / CLOSED — FIXTURE DATASET FROZEN`. 32/32 fixtures generated and independently validated (Group A: 16/16 $N_{\text{feas}}=1$; Group B: 16/16 $6 \le N_{\text{feas}} \le 20$; $n \le 18$; 0 false positive, 0 false negative, 0 shortfall). Evidence: `../../../fixtures/task31b/`, `../../../experiments/task31b/closure.md`, `fixture_manifest.json`, `generator_audit.json`. Unit tests: 6/6 PASS (`test_generator.py`). Zero QAOA execution performed.
- Task 31C: `ACCEPTED / CLOSED — CONTROLLED CLASSICAL BENCHMARK COMPLETED`. 32 fixtures evaluated with CP-SAT (32/32 OPTIMAL, $\le 2.35$ ms), DFS (32/32 FEASIBLE, $\le 0.038$ ms), Greedy (15/32 SOLVED, 17/32 UNSOLVED), and Randomized Search (1,310,720 draws, $R_{\text{fail}}=0$, 9.37 s). 100% oracle validated. Evidence: `../../../experiments/task31c/`, `classical_results.json`, `closure.md`, `README.md`. Unit tests: 5/5 PASS (`test_classical_benchmark.py`). Zero QAOA execution performed.
- Quantum Advantage Claim: NONE.
- Next gate: `TASK31D_REQUIRES_HUMAN_AUTHORIZATION`.
