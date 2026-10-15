# Task 31D — Scientific Campaign Closure Report
## Controlled Ideal XY-QAOA Fixed-Angle Transfer Across 32 Preregistered Scheduling Fixtures

**Status:** `ACCEPTED / CLOSED`
**Scientific Verdict:** `TRANSFER_EFFECT_CONFIRMED_STATISTICALLY_SIGNIFICANT / NO_DEMONSTRATED_QUANTUM_ADVANTAGE`
**Evidence Class:** `IDEAL_STATEVECTOR` (Deterministic Linear-Algebra Simulation)
**Date:** 2026-10-15
**Canonical Git Revision:** `d8ba03a28dcb228775bbdae9ab7391b995390462`
**Governing Documents:**
- Preregistered Protocol: [`experiments/task31a/preregistration.md`](../task31a/preregistration.md) (`v1.0.0-task31a-canonical`)
- Statistical Analysis Plan: [`experiments/task31a/statistical_analysis_plan.md`](../task31a/statistical_analysis_plan.md)
- Statistical Analysis Plan Erratum v1: [`experiments/task31a/statistical_analysis_plan_erratum_v1.md`](../task31a/statistical_analysis_plan_erratum_v1.md)
- Resource Budget Specification: [`experiments/task31a/resource_budget.md`](../task31a/resource_budget.md)
- Protocol Freeze Manifest: [`experiments/task31a/freeze_manifest.md`](../task31a/freeze_manifest.md)
- Dataset Manifest: [`fixtures/task31b/sha256.json`](../../fixtures/task31b/sha256.json)
- Classical Baseline Benchmark: [`experiments/task31c/classical_results.json`](../task31c/classical_results.json)
- Pre-Execution Closures: [`closure_e8_1.md`](closure_e8_1.md), [`closure_e5_2.md`](closure_e5_2.md), [`closure_e4_1.md`](closure_e4_1.md), [`closure_e4.md`](closure_e4.md)

---

## 1. Executive Summary & Core Scientific Statement

Task 31D evaluated whether fixed-angle single-layer ($p=1$) XY-QAOA angles ($\gamma = 5\pi/8, \beta = 15\pi/8$), originally tuned on a single 11-qubit synthetic reference problem (`base`, $T=10$) during Task 29F, transfer positive feasible-probability enrichment to $N=32$ independent, unseen synthetic scheduling instances without instance-specific parameter re-optimization.

### Non-Negotiable Findings
1. **Statistical Significance Confirmed:** Fixed-angle XY-QAOA achieved positive feasible probability enrichment ($\Delta P_F > 0$) in **31 of 32 fixtures** ($S = 31$). The exact one-sided binomial sign test rejected the null hypothesis $H_0^{(0)}: \Pr(\Delta P_F > 0) \le 0.5$ at $p = 7.6834 \times 10^{-9} \ll 0.05$, surpassing the preregistered critical threshold of $S \ge 22$.
2. **`NO_DEMONSTRATED_QUANTUM_ADVANTAGE`:** Classical exact solvers (CP-SAT and DFS backtracking benchmarked in Task 31C) solve all 32 synthetic instances deterministically in under 2.5 milliseconds (mean CP-SAT runtime 0.88 ms; mean DFS runtime 0.015 ms). XY-QAOA statevector preparation is a probability-distribution generator, not a faster or superior solver. No computational, runtime, or scaling advantage over classical methods was demonstrated or observed.
3. **Physical Hardware Execution:** This campaign was executed strictly in the `IDEAL_STATEVECTOR` simulation evidence class (Qiskit 2.5.2 / NumPy 2.2.6 statevector simulation). No physical quantum processing unit (QPU) was utilized; decoherence, gate infidelity, and readout noise were not present in this data.

---

## 2. Research Question & Preregistered Hypotheses

### 2.1 Research Question
Does a single frozen parameter point $(\gamma, \beta)$ for $p=1$ XY-QAOA, identified on one synthetic problem, generalize across a distribution of unseen combinatorial scheduling instances under candidate-based one-hot encoding, producing a measurable probability shift toward the feasible subspace?

### 2.2 Primary Hypothesis ($T_0$)
Let $P_F(\text{QAOA})$ be the ideal statevector probability of measuring a feasible schedule, and $P_{\text{uniform}} = N_{\text{feas}} / |\mathcal{S}_{\text{one-hot}}|$ be the combinatorial uniform one-hot baseline probability. The difference is:
$$\Delta P_{F, i} = P_{F, i}(\text{QAOA}) - P_{\text{uniform}, i}$$
The primary hypothesis tests consistent positive enrichment:
$$H_0^{(0)}: \Pr(\Delta P_F > 0) \le 0.5 \quad \text{vs.} \quad H_1^{(0)}: \Pr(\Delta P_F > 0) > 0.5$$
- Any fixture yielding $\Delta P_F \le 0$ counts strictly as non-positive (evidence for $H_0$).
- Preregistered significance level: $\alpha = 0.05$.
- Sample size: $N = 32$. Critical rejection threshold: $S \ge 22$ ($p \le 0.02508$).

### 2.3 Secondary Hypotheses (Gate 2 Family)
Evaluated conditionally only if Gate 1 ($T_0$) rejects $H_0^{(0)}$:
- **$T_1$ (Negative Transfer Rate Difference):** Ultra-sparse fixtures ($N_{\text{feas}} = 1$, Group A) have a higher non-positive rate than moderate fixtures ($6 \le N_{\text{feas}} \le 20$, Group B): $H_0^{(1)}: \pi_A \le \pi_B$ vs $H_1^{(1)}: \pi_A > \pi_B$ (Fisher's exact test).
- **$T_2$ (Continuous Enrichment Dominance):** Enrichment ratio $E_i = P_{F, i} / P_{\text{uniform}, i}$ in Group B stochastically exceeds Group A: $H_0^{(2)}: F_A = F_B$ vs $H_1^{(2)}: F_A < F_B$ (Mann–Whitney $U$).
- **$T_3$ (Feasibility Density Correlation):** Feasibility density $\phi_{F, i} = N_{\text{feas}, i} / |\mathcal{S}_{\text{one-hot}, i}|$ positively correlates with $\Delta P_{F, i}$: $H_0^{(3)}: \rho_s \le 0$ vs $H_1^{(3)}: \rho_s > 0$ (Spearman rank correlation).
- Family-wise error rate ($\alpha = 0.05$) controlled via the step-down Holm–Bonferroni method.

---

## 3. Experimental Design & Evaluation Environment

### 3.1 Sample Partitioning
- **Sample Size:** $N = 32$ frozen synthetic scheduling fixtures.
- **Group A (Ultra-Sparse Feasibility, Slots 1–16):** Exactly $N_{\text{feas}} = 1$, $n \in [7, 13]$ logical qubits, $|\mathcal{S}_{\text{one-hot}}| \in [12, 72]$ states.
- **Group B (Moderate Feasibility, Slots 17–32):** $6 \le N_{\text{feas}} \le 20$, $n \in [12, 18]$ logical qubits, $|\mathcal{S}_{\text{one-hot}}| \in [54, 168]$ states.
- **Blinding & Freezing:** Fixtures were deterministically generated and cryptographically sealed in Task 31B prior to any execution authorization.

### 3.2 Fixed Quantum Configuration
- **Circuit Depth:** $p = 1$.
- **Angles:** $\gamma = \frac{5\pi}{8} \approx 1.9634954084936207\text{ rad}, \quad \beta = \frac{15\pi}{8} \approx 5.890486225480862\text{ rad}$.
- **Encoding & Mixer:** Candidate-based one-hot encoding with uniform $W$-state initial superposition per job; job-wise XY ring mixer $H_M = \sum_{j} \sum_{(u, v) \in \text{Ring}(j)} \frac{1}{2}(X_u X_v + Y_u Y_v)$ preserving Hamming weight 1.
- **Zero In-Flight Tuning:** Zero target-specific angle adjustment, line search, or parameter perturbation.

### 3.3 Execution Safeguards & Runtime Environment
- **Subprocess Isolation:** Each evaluation executed in an isolated process group (`os.setpgrp`) with 30.0s monotonic timeout.
- **Memory Ceiling:** Linux cgroup v2 hard memory ceiling of 1024 MiB (`memory.max = 1073741824`). Peak physical RSS observed: mean 110.1 MiB, max 137.3 MiB (well within limits).
- **Evaluation Budget Guard:** Authoritative SQLite ledger (`experiments/task31d/budget.sqlite3`) enforcing serialized monotonic lifecycle: `UNUSED` $\to$ `RESERVED` $\to$ `CLAIMED` $\to$ `ADMITTED` $\to$ `COMPLETED`. Exactly 1 credit per fixture; zero retries, refunds, or overruns.

---

## 4. Evidence Integrity & Cryptographic Provenance

All production artifacts were generated during the authorized production run under commit `d8ba03a28dcb228775bbdae9ab7391b995390462`:

| Artifact | File Path | Canonical SHA-256 Digest | Status |
| :--- | :--- | :--- | :---: |
| **Production JSON Export** | `experiments/task31d/transfer_results.json` | `207f06b2b3e304671691d68666585dbae89a089607cb643d860bdca322d8f470` | **VERIFIED** |
| **Production SQLite Ledger** | `experiments/task31d/budget.sqlite3` | `f7ac7c157c71cabbf383afb4a772c2c26fc63d817bcc43f4327c646b0fdbea93` | **VERIFIED** |
| **Authorization Token** | `experiments/task31d/authorization.json` | `37e49c186f0d5d921122a0beabfda4d5e8a02295f8e0c5e6857c434c9c87e301` | **VERIFIED** |
| **Protocol Freeze Manifest** | `experiments/task31a/freeze_manifest.md` | `5842812a24f5b3e3cf424737b0706a200289e2e1862f3dea8d5540fa6e8d258d` | **VERIFIED** |
| **Task 31B Fixture Manifest** | `fixtures/task31b/sha256.json` | `340e600034651963427b381755513d214f9414e673176b8671ba75cfa96229f7` | **VERIFIED** |
| **Task 31C Classical Benchmark** | `experiments/task31c/classical_results.json` | `6e19f8226697705a61ed9dc2afd86efc359add80a5051b4e2650f7e7edf900ed` | **VERIFIED** |

### Reconciliation Audit Summary
- **Fixture Coverage:** Exactly 32 of 32 fixtures represented.
- **Ledger Rows:** 32 budget rows (`COMPLETED`), 32 reservations (`COMPLETED`), 32 completed results, 128 audit events (4 per fixture).
- **SQLite vs JSON Equivalence:** 100% bit-exact equivalence between `completed_results.result_json` and `transfer_results.json` (0 mismatches).
- **Statevector Norm Conservation:** Maximum error $|\langle\psi|\psi\rangle - 1| = 5.44 \times 10^{-14}$.
- **Qiskit vs NumPy Max Divergence:** $1.28 \times 10^{-14}$.
- **Subspace Leakage:** Maximum $1.57 \times 10^{-30}$ (strictly zero leakage into non-one-hot states).

---

## 5. Statistical Results & Hypothesis Testing

### 5.1 Primary Endpoint ($T_0$ — Exact One-Sided Sign Test)
- **Sample Size ($N$):** 32
- **Successes ($S$, fixtures with $\Delta P_F > 0$):** **31**
- **Non-positive ($N - S$, fixtures with $\Delta P_F \le 0$):** **1** (`fixture_12`)
- **Neutral ($\Delta P_F = 0$):** **0**
- **Critical Rejection Threshold:** $S \ge 22$ (Achieved: $31 \ge 22$)
- **Exact One-Sided $p$-value:**
  $$p = \sum_{k=31}^{32} \binom{32}{k} 0.5^{32} = \frac{33}{4{,}294{,}967{,}296} \approx \mathbf{7.6834 \times 10^{-9}}$$
- **Binomial Point Estimate ($\hat{\theta}$):** $31 / 32 = \mathbf{0.96875}$
- **Wilson Score 95% CI for $\theta$:** $[\mathbf{0.8426}, \mathbf{0.9945}]$
- **Sample Median $\Delta P_F$:** $+\mathbf{0.073295}$ ($+7.33\%$)
- **Hodges–Lehmann Pseudomedian:** $+\mathbf{0.078728}$ ($+7.87\%$)
  - **Hodges–Lehmann 95% CI (528 Walsh averages, $k=160$):** $[\mathbf{0.056665}, \mathbf{0.101757}]$
- **Decision:** **REJECT $H_0^{(0)}$** at $\alpha = 0.05$. The fixed-angle transfer effect is statistically significant across the synthetic fixture distribution. Gate 2 is unlocked.

### 5.2 Group Comparison
| Metric | Group A (Ultra-Sparse, $N=16$) | Group B (Moderate, $N=16$) | Pooled ($N=32$) |
| :--- | :---: | :---: | :---: |
| **Positive Transfer ($\Delta P_F > 0$)** | 15 / 16 (93.75%) | 16 / 16 (100.0%) | 31 / 32 (96.88%) |
| **Non-positive Transfer ($\Delta P_F \le 0$)** | 1 / 16 (6.25%) | 0 / 16 (0.00%) | 1 / 32 (3.12%) |
| **Mean $P_{\text{uniform}}$** | 0.040726 | 0.108869 | 0.074798 |
| **Mean $P_F(\text{QAOA})$** | 0.089437 | 0.223374 | 0.156405 |
| **Mean $\Delta P_F$** | +0.048710 | +0.114504 | +0.081607 |
| **Median $\Delta P_F$** | +0.041300 | +0.109792 | +0.073295 |
| **Mean Enrichment Ratio ($E_i$)** | $2.1439\times$ | $2.0643\times$ | $2.1041\times$ |
| **Median Enrichment Ratio** | $1.7174\times$ | $2.0960\times$ | $2.0105\times$ |
| **Range of Enrichment** | $[0.9389\times, 4.3782\times]$ | $[1.5453\times, 2.5998\times]$ | $[0.9389\times, 4.3782\times]$ |

### 5.3 Secondary Hypotheses (Gate 2 with Step-Down Holm–Bonferroni Correction)
Multiplicity control across the three secondary tests at family-wide $\alpha = 0.05$:

| Rank | Test ID | Description | Raw $p$-value | Holm Threshold | Decision | Confirmatory Status | Effect Size & 95% Confidence Interval |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **1** | **$T_3$** | Spearman rank correlation ($\phi_F$ vs $\Delta P_F$) | $\mathbf{9.46 \times 10^{-7}}$ | $0.05 / 3 \approx 0.01667$ | **REJECT $H_0^{(3)}$** | `CONFIRMATORY_GATE2_EVALUATED` | $\rho_s = \mathbf{0.7323}$<br>Fisher $z$ 95% CI: $[0.5152, 0.8611]$<br>BCa 95% CI: $[0.4482, 0.8851]$ |
| **2** | **$T_2$** | Continuous enrichment difference (B > A) | $\mathbf{0.1683}$ | $0.05 / 2 = 0.02500$ | **FAIL TO REJECT** | `CONFIRMATORY_GATE2_EVALUATED` | $U = 154.0, r_B = \mathbf{0.2031}$<br>BCa 95% CI: $[-0.2969, 0.5938]$ |
| **3** | **$T_1$** | Negative transfer rate difference ($\pi_A > \pi_B$) | $\mathbf{0.5000}$ | $0.05 / 1 = 0.05000$ | **FAIL TO REJECT** | `CONFIRMATORY_GATE2_EVALUATED` | $\text{RD} = \mathbf{0.0625}$ ($6.25\%$)<br>Newcombe–Wilson 95% CI: $[-0.1378, 0.2833]$<br>Baptista–Pike OR 95% CI: $[0.0256, \infty]$ |

*Bootstrap PRNG Details:* BCa confidence intervals evaluated using 10,000 resamples with locked seed `20261015` under prospective administrative erratum `experiments/task31a/statistical_analysis_plan_erratum_v1.md`.

---

## 6. Analysis of the Negative Transfer Exception (`fixture_12`)

The single non-positive transfer event occurred on `fixture_12` (Slot 12, Group A):
- **Parameters:** $n = 13$ logical qubits, $T = 7$, $N_{\text{feas}} = 1$, $|\mathcal{S}_{\text{one-hot}}| = 72$.
- **Probabilities:** $P_{\text{uniform}} = 1/72 \approx 0.0138889$, $P_F(\text{QAOA}) = 0.0130406$.
- **Transfer Difference:** $\Delta P_F = -0.00084825$ (depletion of $0.085$ percentage points).
- **Enrichment Ratio:** $0.9389\times$.
- **Interpretation:** In accordance with [`sources/AGENTS.md`](../../sources/AGENTS.md), this negative result is preserved without censorship. It confirms that single-layer fixed angles do not universally enrich all constraint graphs. When the ratio of feasible states is extremely low ($1/72$) and specific phase-cancellation structures occur under the problem Hamiltonian, fixed parameters can slightly suppress the feasible state amplitude.

---

## 7. Classical Baseline Comparison & Metric Compatibility

In compliance with project principles, quantum and classical methods must be evaluated across compatible evidence classes and metrics:

| Method | Evidence Class | Solved Instances | Typical Time | Metric Compatibility Caveat |
| :--- | :--- | :---: | :---: | :--- |
| **CP-SAT (`ortools 9.15.6755`)** | `CLASSICAL_EXACT` | **32 / 32** (100%) | 0.88 ms ($\le 2.35$ ms) | Determinist constraint solver. Solves satisfaction with mathematical certainty. |
| **DFS Backtracking** | `CLASSICAL_EXACT` | **32 / 32** (100%) | 0.015 ms ($\le 0.038$ ms) | Exact graph search exploring 4–12 recursive nodes. Deterministic feasibility. |
| **Greedy Heuristic** | `CLASSICAL_HEURISTIC` | **15 / 32** (46.9%) | 0.007 ms | Earliest-finish heuristic. Fails completely on 14/16 Group A instances. |
| **Randomized Search ($K=4096, R=10$)** | `CLASSICAL_EMPIRICAL` | **32 / 32** (100% in repeat) | 9.37 s total | Monte Carlo uniform one-hot sampling. Directly mirrors $P_{\text{uniform}}$. |
| **$p=1$ XY-QAOA (Statevector)** | `IDEAL_STATEVECTOR` | **31 / 32** ($\Delta P_F > 0$) | 391 ms (CPU sim) | Olasılıksal kuantum durum hazırlığı. $P_F$'yi ortalama $2.10\times$ artırır. |

### Scientific Caveats
1. **Statistical Significance vs Practical Advantage:** The primary Sign Test demonstrates statistical significance ($p < 10^{-8}$) against a uniform random sampling null. It does **NOT** demonstrate practical superiority over classical algorithms.
2. **Deterministic Classical Superiority:** At $n \le 18$ qubits, CP-SAT and DFS find feasible solutions in milliseconds. Statevector QAOA simulation requires classical exponential matrix operations ($O(2^n)$) and physical QPU sampling requires shots, readout error mitigation, and quantum-classical communication overhead.
3. **Sampling Efficiency Context:** While QAOA achieves higher feasible probability than uniform sampling (mean $15.6\%$ vs $7.5\%$), it does not guarantee solution feasibility in a single shot. CP-SAT delivers a validated solution in a single call with 100% certainty.

---

## 8. Scientific Limitations

1. **Evidence Class Limitation (`IDEAL_STATEVECTOR`):** All evaluations represent mathematical statevector simulations. Physical quantum hardware was not utilized. Target gate compilation, qubit connectivity routing (e.g., SWAP overhead on heavy-hex topologies), decoherence ($T_1, T_2$), and measurement error are omitted.
2. **Small Problem Regime:** The benchmark is confined to $n \le 18$ logical qubits (3–4 jobs, 2 machines). Extrapolation to large combinatorial instances ($n > 100$) is scientifically unwarranted without further empirical scaling studies.
3. **Sunk Parameter Optimization Cost:** Although fixed-angle transfer required zero target-instance optimization during Task 31D, the angles $(\gamma, \beta)$ were obtained in Task 29F via a 256-point grid search.
4. **Finite Sample Power for Subgroup Contrasts:** While $N=32$ provided $>95\%$ power for the primary Sign Test, $N_A = 16$ vs $N_B = 16$ had limited statistical power to detect subtle subgroup rate differences ($T_1, T_2$).

---

## 9. Reproducibility Instructions (Strict Read-Only)

All numerical statistics and hypothesis test results can be reproduced directly from the existing production export without rerunning quantum simulations or consuming evaluation credits:

```bash
# In the QIT repository root:
python3 -c '
import json
from experiments.task31d.analysis import analyze_transfer_results

with open("experiments/task31d/transfer_results.json") as f:
    data = json.load(f)

report = analyze_transfer_results(data["fixtures"])
print("Status:", report["status"])
print("Primary Test (T0) p-value:", report["primary_test"]["p_value"])
print("Successes S:", report["primary_test"]["successes_S"])
print("Median Delta P_F:", report["primary_test"]["median_delta_p_f"])
print("Gate 2 Unlocked:", report["secondary_tests"]["gate_2_unlocked"])
print("T3 Spearman rho:", report["secondary_tests"]["tests"]["T3"]["spearman_rho"])
print("T3 raw p-value:", report["secondary_tests"]["tests"]["T3"]["raw_p"])
'
```

---

## 10. Conclusion and Milestone Status

- **Task 31D Status:** `ACCEPTED / CLOSED — CONTROLLED IDEAL QAOA TRANSFER EXPERIMENT COMPLETED`.
- **Primary Scientific Claim:** Single-layer fixed-angle XY-QAOA reliably enriches feasible schedule probabilities across unseen synthetic problem instances under candidate-based one-hot encoding ($\hat{\theta} = 0.96875, p = 7.68 \times 10^{-9}$).
- **Advantage Assessment:** `NO_DEMONSTRATED_QUANTUM_ADVANTAGE`.
- **Next Step:** Formal scoping and architectural charter for Milestone M3.
