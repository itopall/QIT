# QIT M2 — Final Scientific Review and Milestone Evaluation

- Milestone: `M2 — Multi-Instance Generalization and Scaling Characterization`
- Canonical Status: `ACCEPTED / COMPLETE / CLOSED`
- Canonical Date: 2026-10-06
- Quantum Advantage Claim: **`NONE`**
- Stage 6 EVAL Classification: **`WEAK_OUT_OF_SAMPLE_TRANSFER`**
- Governing Decisions: `DEC-0014`, `DEC-0015`, `DEC-0016`, `DEC-0017`, `DEC-0018`, `DEC-0019`, `DEC-0020`, `DEC-0021`

---

## 1. Executive Summary

Milestone M2 evaluated whether the hybrid quantum optimization kernel validated on the single M1 reference instance generalizes across controlled combinatorial instances, constraint pressure bands, and problem scales up to $N=8$ ($32$ logical qubits), and how its solution quality and resource scaling compare with strong classical controls.

M2 is **ACCEPTED AND COMPLETE**. All nine scientific stages (protocol architecture freeze, deterministic instance generation, catalog freeze, DEV profiling, global parameter lock, out-of-sample EVAL simulation, REAL_QPU readiness, human approval, and compliant REAL_QPU execution) were fully executed and independently audited.

The primary scientific findings are:
1. **Weak Out-of-Sample Generalization**: The global maximin parameter policy locked from DEV evidence ($p=1, \gamma=0.7, \beta=0.3$) exhibited weak transfer on the 18 out-of-sample EVAL instances (mean statevector $P(\text{opt}) = 0.00237$, mean enrichment $0.185\times$). In 17 of 18 instances, enrichment fell below uniform-feasible random sampling ($<1\times$).
2. **Classical Control Superiority**: The classical heuristic baseline (Policy A with fixed evaluation budgets $K \le 64$) vastly outperformed the $p=1$ quantum policy across all tested instances, finding the exact optimum in $65.6\%$ of seeded EVAL trials with $100\%$ feasibility.
3. **Hardware Noise and Depth Scaling**: On the Heron r2 QPU (`ibm_fez`), the anchor instance `SLOT-EVAL-N3-MED-01` ($12$ qubits, $132$ CZs) retained a `degraded but measurable signal` ($P(\text{opt}) = 0.000732$, $3$ counts in $4,096$ compliant shots, $47.2\%$ subspace leakage). In contrast, `SLOT-EVAL-N4-MED-01` ($16$ qubits, $275$ CZs) experienced `failed to preserve useful signal` ($77.7\%$ subspace leakage, $0$ optimum counts in $5,120$ shots).
4. **Quantum Advantage Claim**: **`NONE`**. Quantum advantage or speedup was not claimed, observed, or supported by any M2 evidence.

Negative results were preserved as first-class scientific deliverables without post-hoc retuning or cherry-picking.

---

## 2. Milestone Architecture and Evidence Chain

| Stage | Milestone Phase | Decision / Gate | Commit (Full Hash) | Principal Evidence Artifact | Downstream Immutability |
|:---|:---|:---|:---|:---|:---:|
| 1 | Protocol Architecture | `DEC-0014`, `DEC-0015` | `9a306862c96ff42cae0d24bcc2d76b645e3da63e` | `QIT_M2_BENCHMARK_PROTOCOL.md`, `QIT_M2_BENCHMARK_CONFIG.json` | Sealed & Immutable |
| 2 | Instance Generation | G1–G5 Gates Passed | `80e9b30ce45790ef380340c000df6050af1f6936` | `sources/experiments/m2_stage2_generation/generation_log.json` | Sealed & Immutable |
| 3 | Instance Set Freeze | `DEC-0016` | `90916a3f6aa6d36687dca9c49af7b4bf7aa315ce` | `sources/QIT_M2_INSTANCES.json` (`3a402651b841f4f8c0374e67728b67cf6237816e0e3e473b1cf9eafdf8ebb31f`) | Sealed & Immutable |
| 4 | DEV Profiling | DEV Evidence Ready | `a741fa658498cd5025be77c0c28415f7f40b3bf4` | `sources/experiments/m2_stage4_dev/` (4 DEV slots profiled under firewall) | Sealed & Immutable |
| 5 | Parameter Freeze | `DEC-0017` | `a93a8e1d5e96141554c689ff428a54a76cd50c45` | `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV` ($p=1, \gamma=0.7, \beta=0.3$, opt=3, seed=20261001) | Sealed & Immutable |
| 6 | EVAL Simulation | EVAL Evidence Ready | `a59a4bcfea4f2deb021ff26ea22abc21728939f4` | `sources/experiments/m2_stage6_eval/` (18 slots, exact, heuristic, SV, shots, transpiled) | Sealed & Immutable |
| 7 | REAL_QPU Readiness | `DEC-0018` | `fe0217a9b40ce6dce38f2f1ea5d9db3852d73530` | `sources/experiments/m2_stage7_readiness/` (live ISA checks, synthetic fixtures) | Sealed & Immutable |
| 8 | Human Approval | Stage 8 Approved | `8502749a0c1fd03753bf4507f8e7893a6525caa0` | `stage8_approval.json` (Open/free instance only, CRN verified) | Sealed & Immutable |
| 9 | REAL_QPU Execution | `DEC-0019`, `DEC-0020` | `5ddf2bf0303c75f4bc666def4fe5141112884ffe` | `compliant_hardware_analysis.json`, `REAL_QPU_EVIDENCE.md` | Sealed & Immutable |

---

## 3. Detailed Scientific Findings

### 3.1 Primary Question: Multi-Instance Generalization

The primary M2 scientific question was whether a quantum optimization kernel exhibiting positive signal on a single instance generalizes out-of-sample across varied problem structures and constraint pressures.

- **Empirical Answer**: The kernel **did not generalize strongly**.
- **Classification**: `WEAK_OUT_OF_SAMPLE_TRANSFER` is the canonical scientific finding.
- **Key Quantitative Findings (18 EVAL Slots)**:
  - Mean EVAL Statevector $P(\text{optimum})$: $0.00237296$ ($0.237\%$), compared to $0.00901592$ on DEV instances at the same parameter pair ($73.7\%$ reduction).
  - Mean EVAL Optimization Enrichment: $0.18548\times$ over uniform-feasible sampling, compared to $0.47480\times$ on DEV.
  - Sub-Uniform Transfer: **17 out of 18 instances ($94.4\%$)** achieved enrichment below $1.0\times$. Only a single instance (`SLOT-EVAL-N4-LOW-01`) achieved enrichment exceeding uniform sampling ($1.0443\times$).
  - Zero-Hit Instances: In finite sampling ($5,120$ ideal shots per slot), **6 out of 18 EVAL instances** yielded zero observed optimum counts.
  - Scale Dependence: Mean $P(\text{opt})$ dropped precipitously with problem size:
    - $N=3$ ($4$ slots): Mean $P(\text{opt}) = 0.008082$, Mean Enrichment = $0.312\times$
    - $N=4$ ($6$ slots): Mean $P(\text{opt}) = 0.001576$, Mean Enrichment = $0.274\times$
    - $N=5$ ($6$ slots): Mean $P(\text{opt}) = 0.000108$, Mean Enrichment = $0.049\times$
    - $N=6$ ($2$ slots): Mean $P(\text{opt}) = 0.000140$, Mean Enrichment = $0.076\times$
  - Constraint Pressure Dependence: High constraint pressure sharply reduced feasible subspace probability (mean $P(\text{feas}) = 15.6\%$ in HIGH vs $47.6\%$ in MEDIUM and $76.6\%$ in LOW), while simultaneously depressing enrichment ($0.052\times$ in HIGH vs $0.371\times$ in LOW).

### 3.2 Limited Question: Scaling and Compilation Resource Characterization

- **Qubit Requirements**: Compiling the one-hot feasible-subspace encoding on IBM Heron r2 required $4N$ active physical qubits ($12$ qubits at $N=3$, $16$ at $N=4$, $20$ at $N=5$, $24$ at $N=6$).
- **Two-Qubit Gate Growth**:
  - Unrouted $CZ$ count: $60$ ($N=3$) $\to 104$ ($N=4$) $\to 160$ ($N=5$) $\to 228$ ($N=6$).
  - Routed $CZ$ count (after heavy-hex layout routing): $132$ ($N=3$) $\to 275$ ($N=4$) $\to 489$ ($N=5$) $\to 665$ ($N=6$).
  - Two-qubit depth: $65$ ($N=3$) $\to 89$ ($N=4$) $\to 166$ ($N=5$) $\to 252$ ($N=6$).
- **Hardware Noise Sensitivity**:
  - At $N=3$ ($132$ CZs): Subspace leakage reached $47.19\%$, feasible yield was $35.01\%$, and optimum rate was $0.0732\%$ ($3$ counts in $4,096$ shots), demonstrating `degraded but measurable signal`.
  - At $N=4$ ($275$ CZs): Subspace leakage expanded to $77.68\%$, feasible yield dropped to $11.23\%$, and zero optimum counts were observed in $5,120$ shots ($0.000\%$), demonstrating `failed to preserve useful signal`.
  - Extrapolation beyond $N=4$: Classifiable observationally as `SCALING_RISK / HYPOTHESIS`. Unmitigated gate errors and decoherence rapidly quench weak variational interference as circuit depth scales.

### 3.3 Mandatory Control Review: Strong Classical Baselines

- **`CLASSICAL_EXACT`**: Exhaustive combinatorial ground truth established exact global optima, uniqueness ($g^*=1$), and exact feasible subspace fractions for all $25$ catalog instances.
- **`CLASSICAL_HEURISTIC`**: Frozen Policy A random search ($K_{\text{budget}}(N) = \min(16N^2, \lfloor 0.25 \cdot 4^N \rfloor)$) achieved:
  - $100\%$ feasible solutions across all evaluations.
  - $65.6\%$ mean optimum hit rate across all seeded EVAL trials ($K=16$ to $64$).
  - Mean objective gap to exact optimum of only $1.24$.
- **Comparative Assessment**:
  - The frozen $p=1$ quantum policy did not outperform the classical heuristic on any metric (hit rate, expected cost, feasibility, or evaluation efficiency).
  - No evidence of quantum advantage or speedup was observed.

---

## 4. Multi-Evidence Class Synthesis (Anchor Slots)

### SLOT-EVAL-N3-MED-01 ($N=3, 12$ Qubits)
- `CLASSICAL_EXACT`: $f^* = 5$ (assignment: `[R3, R2, R1]`), feasible states: $34 / 64$ ($53.1\%$).
- `CLASSICAL_HEURISTIC`: $40.0\%$ optimum hit rate ($K=16$), $100\%$ feasible, best obj: $5$.
- `IDEAL_STATEVECTOR`: $P(\text{feas}) = 0.643379$, $P(\text{opt}) = 0.001447$, enrichment: $0.0492\times$, $E[f|F] = 21.93$.
- `IDEAL_SHOTS` ($5,120$ shots): $P(\text{feas}) = 0.638672$, $P(\text{opt}) = 0.001758$ ($9$ hits), enrichment: $0.0598\times$, $E[f|F] = 21.97$.
- `REAL_QPU` ($4,096$ compliant shots): $P(\text{valid}) = 0.528076$, $P(\text{feas}) = 0.350098$, $P(\text{opt}) = 0.000732$ ($3$ hits), enrichment: $0.0249\times$, $E[f|F] = 22.78$.
- Classification: **`DEGRADED_BUT_MEASURABLE_SIGNAL`**.

### SLOT-EVAL-N4-MED-01 ($N=4, 16$ Qubits)
- `CLASSICAL_EXACT`: $f^* = 11$ (assignment: `[DROP, R3, R2, R1]`), feasible states: $115 / 256$ ($44.9\%$).
- `CLASSICAL_HEURISTIC`: $40.0\%$ optimum hit rate ($K=64$), $100\%$ feasible, best obj: $11$.
- `IDEAL_STATEVECTOR`: $P(\text{feas}) = 0.530752$, $P(\text{opt}) = 0.000624$, enrichment: $0.0718\times$, $E[f|F] = 30.89$.
- `IDEAL_SHOTS` ($5,120$ shots): $P(\text{feas}) = 0.536133$, $P(\text{opt}) = 0.000781$ ($4$ hits), enrichment: $0.0898\times$, $E[f|F] = 30.82$.
- `REAL_QPU` ($5,120$ compliant shots): $P(\text{valid}) = 0.223242$, $P(\text{feas}) = 0.112305$, $P(\text{opt}) = 0.000000$ ($0$ hits), enrichment: $0.0000\times$, $E[f|F] = 32.38$.
- Classification: **`FAILED_TO_PRESERVE_USEFUL_SIGNAL`**.

---

## 5. First-Class Negative Results

In accordance with platform principles, negative outcomes are recorded as core scientific findings:
1. **Transfer Failure**: The maximin transferable parameter pair identified in DEV did not maintain utility across EVAL instances ($17/18$ instances sub-uniform).
2. **Signal Extinction at $N=4$**: Zero optimum observations in $5,120$ hardware shots on `ibm_fez` demonstrate that unmitigated QAOA at $p=1$ loses measurable optimization signal on 16-qubit Heron circuits.
3. **Severe Hardware Subspace Leakage**: Physical gate infidelity broke the theoretical guarantee of the subspace mixer, resulting in $47.2\%$ leakage at $N=3$ and $77.7\%$ leakage at $N=4$.
4. **Heuristic Dominance**: The simple classical heuristic comprehensively outpaced the unmitigated quantum policy in feasibility, optimum discovery, and computational efficiency.
5. **Result-Time Provenance Vulnerability**: Initial execution experienced provenance failure due to provider object types; repaired with fail-closed serialization; historical job `db2j7c42ljfc73d4ij4g` permanently excluded from canonical aggregation.

---

## 6. What M2 Established vs What It Did Not Establish

### What M2 Established
- A rigorous, deterministic multi-instance benchmarking protocol with pre-frozen gates, seed schedules, and classical validators.
- Strict DEV/EVAL firewalling that enabled zero-retuning out-of-sample evaluation.
- Empirical characterization of weak transfer for a global $p=1$ feasible-subspace QAOA policy.
- Precise hardware compilation metrics and depth scaling curves on IBM Heron r2.
- Demonstrating that measurable hardware optimization signal survived at $N=3$ ($12$ qubits, $132$ CZs) but degraded below the detection floor at $N=4$ ($16$ qubits, $275$ CZs).
- Execution-time raw provenance capture enforcing reproducible BitArray reconstructions.

### What M2 Did Not Establish
- No quantum advantage or quantum speedup.
- No superiority over classical heuristics.
- No proof that $p=1$ is the optimal depth or that the XY-ring mixer is globally optimal.
- No empirical validation that error mitigation would recover the signal at $N \ge 4$.
- No proof that the degradation law extrapolated beyond $N=4$ is exact without physical tests.

---

## 7. Milestone Evaluation Against Frozen Criteria

| # | Frozen Objective | Status | Evidence Summary |
|:---:|:---|:---:|:---|
| 1 | Multi-instance benchmark established | **PASS** | 25 catalog instances across 3 pressure bands and 4 scales; verified in Stage 1 & 2. |
| 2 | Deterministic frozen instance set | **PASS** | G1–G5 gates passed; unique digests sealed in `QIT_M2_INSTANCES.json` (`DEC-0016`). |
| 3 | Strong classical controls established | **PASS** | `CLASSICAL_EXACT` exhaustive verification + `CLASSICAL_HEURISTIC` Policy A ($K \le 64$). |
| 4 | Global quantum policy frozen before EVAL | **PASS** | `GLOBAL_TRANSFERABLE_P1_MAXIMIN_DEV` ($p=1, \gamma=0.7, \beta=0.3$) locked in Stage 5 (`DEC-0017`). |
| 5 | Out-of-sample EVAL completed | **PASS** | All 18 EVAL instances simulated under strict firewall without retuning (`DEC-0017`). |
| 6 | Resource scaling characterized | **PASS** | Compilation and physical layouts evaluated up to $N=6$ ($24$ qubits, $665$ CZs). |
| 7 | Controlled REAL_QPU validation completed | **PASS** | $N=3$ and $N=4$ anchor slots evaluated on `ibm_fez` under Free Open plan constraints. |
| 8 | Mandatory provenance captured | **PASS** | Repaired result-time pipeline captured atomic raw records, digests, and metadata. |
| 9 | Negative results preserved | **PASS** | Weak transfer, classical dominance, leakage, and $N=4$ signal loss fully documented. |
| 10 | Scientific question answered | **PASS** | Kernel generalization, resource growth, and classical comparison rigorously quantified. |

---

## 8. Final Scientific Verdict and Closure

**Final Verdict**: **`M2_ACCEPTED_COMPLETE`**

Milestone M2 is formally closed. All planned experimental questions have been rigorously and conclusively answered. Quantum advantage claim remains **`NONE`**.
