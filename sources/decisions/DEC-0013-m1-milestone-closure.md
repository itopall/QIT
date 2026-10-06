# DEC-0013 — M1 milestone closure

**Decision candidate:** `ACCEPT_M1_CLOSURE`, prepared for main-orchestration canonical-adoption review on 2026-10-06. This uncommitted record becomes canonical only upon adoption. It is a milestone-level decision separate from the accepted REAL_QPU result (DEC-0011) and the bounded provenance authority disposition (DEC-0012).

## Original completion contract and audit result

`../PROJECT_STATE.md` and `../QIT_ARCHITECTURE_M1_SPEC.md` require one small instance traced through an exact reference, separate abstract and gate-level ideal statevector evidence, ideal shots, frozen noise modeling, target-transpiled resources, and real IBM QPU evidence, with independent validation, comparable metrics, labeled classes and reproducible/auditable records. `../QIT_M1_BENCHMARK_PROTOCOL.md` fixes the parameter-selection rule, 12×256 sampling budgets, decoding, uncertainty, comparison and negative-result rules. REAL_QPU is required; favorable solution quality, speedup and quantum advantage are not completion thresholds.

| Required stage | Disposition and principal canonical evidence |
|---|---|
| Architecture and reference instance | ACCEPTED: DEC-0001/0002; `../QIT_M1_REFERENCE_INSTANCE_SPEC.md`; `../experiments/m1-reference-001/CLASSICAL_EXACT.md` proves `F={00,01,10}` and unique optimum `01`, f*=1. |
| Quantum Core and gate-level IDEAL_STATEVECTOR | ACCEPTED: DEC-0003; `../experiments/m1-gate-level-ideal/IDEAL_STATEVECTOR.md`; separate abstract/gate artifacts, 9/9 tests and 675/675 validation checks. |
| Benchmark protocol and parameter lock | ACCEPTED/FROZEN: DEC-0004/0005; one 25-point abstract ideal selection fixed Grid Index 11, γ=π/2, β=π/(4√2), before downstream evidence. |
| TRANSPILED_RESOURCE | ACCEPTED: DEC-0006; physical `ibm_fez` target, saved QASM SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`, 14 CZ, 0 SWAP, measured depth 69; static resource evidence only. |
| IDEAL_SHOTS | ACCEPTED/CANONICAL: DEC-0007; 12 retained seeds × 256, counts `(292,1947,833,0)` and bit-exact replay. |
| NOISE_MODEL freeze and result | ACCEPTED/CANONICAL: DEC-0008/0009; frozen model on target circuit, 12 retained seeds × 256, counts `(476,1613,874,109)` and bit-exact replay. |
| REAL_QPU readiness/freeze and result | ACCEPTED/CANONICAL: DEC-0010/0011; one frozen `ibm_fez` 12-job × 256-shot campaign, 12/12 successful jobs retained, counts `(264,2135,558,115)`, independent decoding and exact validation. |
| Statistical closure rework | RESOLVED: `../experiments/m1-real-qpu/CLOSURE_REWORK.md`, `closure_rework_analysis.py`, `closure_rework_statistics.json`; per-repeat Wilson and all applicable statevector t / ideal-shot / noise-model Welch comparisons are now separately reported from retained evidence. |
| Original REAL_QPU provenance retention | **NOT ORIGINALLY SATISFIED / AUTHORITY EXCEPTION ACCEPTED** under DEC-0012. The full primitive result and per-job calibration timestamp were not retained at execution. Post-execution recovery is permanently identified as such. |

The separate statistical analysis source file SHA-256 is `efa9e5de947c7a453262ae5ef06648b296028dba557ac3325534f6594fff2f9a`; its machine-readable statistics file SHA-256 is `6a11adfd7346ff34be679e76a5cd39de209fbaa1497f856fb55be97f758b0e40`. These additions leave the accepted result, per-job payload, raw manifest, execution freeze, and target QASM digests unchanged.

The digest chain was rechecked without modifying accepted files. The 12 retained original raw job files, manifest, submission log and later recovered provider BitArrays refer to exactly the same 12 job IDs; all 12 recovered arrays decode to the originally retained counts. The parameter lock preceded downstream evaluation, and no post-result retuning, result-based retries, excluded successful job, retranspilation, or extra primary shots were found. `CLASSICAL_HEURISTIC` is expressly unnecessary as an M1 primary comparator for this exhaustively solved four-state fixture under Benchmark Protocol §2.

## Scientific determination

- **A — End-to-end path:** Yes, for this one reference instance, including physical IBM execution, subject to the permanently disclosed provenance exception.
- **B — Intended ideal signal:** Yes. Exact locked `P(optimum)=0.6178511301977578`, above the uniform-feasible `1/3` control.
- **C — Finite-shot ideal retention:** Yes. `1947/3072=0.6337890625`.
- **D — Frozen noise behavior:** `1613/3072≈0.5250651042` optimum and `109/3072≈0.0354817708` leakage under the specified model; this is simulation, not hardware measurement.
- **E — Physical execution:** Yes. Twelve independent completed `ibm_fez` jobs, 3,072 observations.
- **F — Physical optimization signal:** Yes, for this campaign. `2135/3072≈0.6949869792`; both pre-frozen exploratory Wilson and job-level t lower bounds exceed `1/3`. This favorable result was not an acceptance prerequisite.
- **G — Frozen statistical reporting:** RESOLVED by separate offline rework, without changing DEC-0011 or its result payload.
- **H — M1 auditability:** Sufficient for this bounded milestone **by explicit authority exception**; original full primitive and per-job calibration retention were not achieved.
- **I — Quantum advantage:** **NO. Quantum Advantage Claim = NONE.** No speedup, scaling, strong multi-instance comparator or end-to-end cost advantage was demonstrated.

REAL_QPU `P(optimum)` exceeded the ideal statevector, ideal-shot and modeled-noise values in this campaign. This is a descriptive ordering under distinct evidence classes and device/model conditions, not proof that hardware is generally better than ideal simulation. The new optimum difference intervals are in `../experiments/m1-real-qpu/closure_rework_statistics.json`.

## Engineering determination and limits

M1 demonstrated specification of the reference problem and exact validator, a frozen quantum circuit and parameter point, logical/gate equivalence, target-specific compilation, frozen ideal/noise campaigns, a frozen physical campaign, retention of original counts and job provenance, independent result analysis, and a separate remediation/review process. The M1 system is **not** established as a general or scaled optimization platform.

The demonstrated scope is one four-state instance with three feasible states, two active physical qubits, one backend, one hardware campaign and 3,072 hardware observations. There is no scaling study, multi-instance REAL_QPU benchmark, classical runtime speedup, end-to-end cost advantage, production superiority, or quantum-advantage evidence. The two original-retention provenance omissions remain limitations, accepted for M1 only by DEC-0012.

## Closure decision and next gate

`ACCEPT_M1_CLOSURE` is justified under the explicit DEC-0012 exception. Candidate canonical state: `M1 = ACCEPTED / COMPLETE`, `REAL_QPU = ACCEPTED / CANONICAL`, `REAL_QPU provenance exception = ACCEPTED / DOCUMENTED`, `Quantum Advantage Claim = NONE`. No canonical M2 scope or roadmap was found; **Next = `NEXT_MILESTONE_REQUIRES_SCOPING`**. This decision authorizes no additional QPU work or broader scientific claim.
