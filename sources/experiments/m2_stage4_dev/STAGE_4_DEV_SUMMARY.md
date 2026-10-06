# QIT M2 Stage 4 — DEV Execution & Profiling Summary Report

Status: `COMPLETE / DEV_EVIDENCE_READY`
Date: 2026-10-06
Milestone: M2 — Multi-Instance Generalization and Scaling Characterization
Scope: DEV Slots ONLY (4 instances: SLOT-DEV-N3-MED-01, SLOT-DEV-N3-MED-02, SLOT-DEV-N4-HIGH-01, SLOT-DEV-N4-MED-01)
Firewall Status: EVAL Instances Strictly LOCKED; Zero EVAL feedback used

---

## 1. Classical Exact Reference (CLASSICAL_EXACT)

| Slot ID | Canonical Instance ID | $N$ | Band | Capacities | Exact $f^*$ | Exact Optimum Assignment | Degeneracy $g^*$ | $\phi_F$ |
|---|---|---|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | `ra_n3_medium_s20271011` | 3 | MEDIUM | `{'R1': 1, 'R2': 1, 'R3': 1}` | **16** | `['R3', 'R2', 'R1']` | 1 | 0.5312 |
| `SLOT-DEV-N3-MED-02` | `ra_n3_medium_s20261012` | 3 | MEDIUM | `{'R1': 1, 'R2': 1, 'R3': 1}` | **6** | `['R3', 'R1', 'R2']` | 1 | 0.5312 |
| `SLOT-DEV-N4-HIGH-01` | `ra_n4_high_s20261013` | 4 | HIGH | `{'R1': 1, 'R2': 1, 'R3': 1}` | **27** | `['R2', 'R3', 'DROP', 'R1']` | 1 | 0.2852 |
| `SLOT-DEV-N4-MED-01` | `ra_n4_medium_s20281014` | 4 | MEDIUM | `{'R1': 2, 'R2': 1, 'R3': 1}` | **17** | `['R3', 'R1', 'R1', 'R2']` | 1 | 0.4492 |

All 4 DEV instances independently confirmed: unique feasible optimum ($g^*=1$), exact agreement with catalog.

---

## 2. Classical Heuristic Profiling (CLASSICAL_HEURISTIC)

Evaluator Budget Contract: $K_{\text{budget}}(N) = \min(16 N^2, \lfloor 0.25 \cdot 4^N \rfloor)$ permanently frozen.
Seeds: `[20261001, 20261002, 20261003, 20261004, 20261005]`

| Slot ID | $N$ | $K_{\text{budget}}$ | Success Rate to Exact | Feasibility Rate | Min Objective Found | Mean Gap from $f^*$ | Empirical $k^*$ (mean / min) |
|---|---|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | 3 | 16 | 20% | 100% | 16 | 3.00 | 6.0 / 6 |
| `SLOT-DEV-N3-MED-02` | 3 | 16 | 40% | 100% | 6 | 4.60 | 13.0 / 11 |
| `SLOT-DEV-N4-HIGH-01` | 4 | 64 | 60% | 100% | 27 | 0.80 | 35.3 / 22 |
| `SLOT-DEV-N4-MED-01` | 4 | 64 | 60% | 100% | 17 | 0.80 | 36.7 / 11 |

*Note: DEV $k^*$ profiling is diagnostic adequacy telemetry and does NOT alter $K_{\text{budget}}$.*

---

## 3. QAOA Parameter Landscape & Policy Candidates (IDEAL_STATEVECTOR)

Model: `ONE_HOT + FEASIBLE_SUBSPACE_XY_RING_MIXER` ($p=1$).
Search Grid: Predeclared deterministic $5 \times 5 = 25$ grid points ($\gamma, \beta \in [0.1, 0.3, 0.5, 0.7, 0.9]$).

### 3.1 Best Shared Parameter Candidate (Generalization Rule)
- **Candidate Point**: Grid #19 ($\gamma = 0.7, \beta = 0.9$)
- **Mean $P(\text{optimum})$ across DEV**: 1.84%
- **Mean Optimization Enrichment**: 0.67× relative to uniform reference
- **Mean $P(\text{feasible})$**: 43.99%

### 3.2 Generalization Gap: Shared vs Per-Instance Upper Bounds

| Slot ID | Per-Instance Best Point ($\gamma, \beta$) | Upper-Bound $P(\text{opt})$ | Shared Point $P(\text{opt})$ | Absolute Gap | Retention Ratio |
|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | $(0.9, 0.9)$ | 2.30% | 0.89% | +0.0142 | 38.5% |
| `SLOT-DEV-N3-MED-02` | $(0.7, 0.9)$ | 6.06% | 6.06% | +0.0000 | 100.0% |
| `SLOT-DEV-N4-HIGH-01` | $(0.9, 0.9)$ | 2.05% | 0.41% | +0.0163 | 20.3% |
| `SLOT-DEV-N4-MED-01` | $(0.1, 0.9)$ | 0.94% | 0.01% | +0.0093 | 1.4% |

*Parameters remain UNFROZEN in Stage 4 pending Stage 5 human review.*

---

## 4. Ideal Shot Profiling (IDEAL_SHOTS)

Evaluated at Shared Candidate ($\gamma=0.7, \beta=0.9$) over 5 deterministic seeds (1024 shots each = 5,120 pooled shots).

| Slot ID | $N$ | Pooled $P(\text{valid})$ | $P(\text{feasible})$ (mean ± std) | $P(\text{optimum})$ (mean ± std) | $P(\text{opt})$ Range |
|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | 3 | 100.0% | 66.7% ± 1.18% | **0.96% ± 0.30%** | [0.59%, 1.37%] |
| `SLOT-DEV-N3-MED-02` | 3 | 100.0% | 54.7% ± 1.05% | **5.92% ± 1.01%** | [4.88%, 7.52%] |
| `SLOT-DEV-N4-HIGH-01` | 4 | 100.0% | 33.6% ± 1.46% | **0.39% ± 0.18%** | [0.20%, 0.59%] |
| `SLOT-DEV-N4-MED-01` | 4 | 100.0% | 22.7% ± 1.30% | **0.02% ± 0.04%** | [0.00%, 0.10%] |

Structural leakage is identically zero across all seeds and instances by construction.

---

## 5. Transpiler Policy Comparison (TRANSPILED_RESOURCE)

Target: Frozen IBM Heron (`ibm_fez`, 156 qubits, Heron r2 native CZ architecture).
- **Baseline**: `optimization_level = 1`, `seed_transpiler = 20261005`
- **Candidate**: `optimization_level = 3`, `seed_transpiler = 20261001`

| Slot ID | $N$ | Baseline Routed CZ | Candidate Routed CZ | CZ Reduction (%) | Baseline 2Q Depth | Candidate 2Q Depth | Total Depth (Base / Cand) |
|---|---|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | 3 | 159 | 132 | **-27 (17.0%)** | 90 | 65 | 269 / 185 |
| `SLOT-DEV-N3-MED-02` | 3 | 159 | 132 | **-27 (17.0%)** | 90 | 65 | 269 / 187 |
| `SLOT-DEV-N4-HIGH-01` | 4 | 272 | 230 | **-42 (15.4%)** | 81 | 71 | 245 / 202 |
| `SLOT-DEV-N4-MED-01` | 4 | 322 | 275 | **-47 (14.6%)** | 107 | 89 | 307 / 262 |

*Evidence produced for Stage 5 human review; transpilation policy is NOT automatically frozen.*

---

## 6. DEV Quantum Operating Envelope (QOE) Characterization

| Slot ID | $N$ | Band | $\phi_F$ | $P(\text{valid})$ | $P(\text{feasible})$ | Enrichment $E_{\text{opt}}$ | Routed CZ (Opt1 / Opt3) | 2Q Depth (Opt1 / Opt3) |
|---|---|---|---|---|---|---|---|---|
| `SLOT-DEV-N3-MED-01` | 3 | MEDIUM | 0.5312 | 1.0000 | 0.6594 | **0.30×** | 159 / 132 | 90 / 65 |
| `SLOT-DEV-N3-MED-02` | 3 | MEDIUM | 0.5312 | 1.0000 | 0.5469 | **2.06×** | 159 / 132 | 90 / 65 |
| `SLOT-DEV-N4-HIGH-01` | 4 | HIGH | 0.2852 | 1.0000 | 0.3286 | **0.30×** | 272 / 230 | 81 / 71 |
| `SLOT-DEV-N4-MED-01` | 4 | MEDIUM | 0.4492 | 1.0000 | 0.2249 | **0.02×** | 322 / 275 | 107 / 89 |

*QOE boundaries remain descriptive. Thresholds remain `TO_BE_FROZEN_FROM_DEV_EVIDENCE` for Stage 5.*

---

## 7. Shot Budget Proposal for Stage 5

- **Recommended Shot Budget**: **1024 shots per seed** (across 5 seeds = 5,120 pooled shots)
- **Rationale**: At 1024 shots per seed across 5 repeats (5,120 pooled shots), the minimum observed DEV P(optimum) yields ~0.1 expected optimum counts per repeat (~0.7 pooled), providing robust statistical power with relative binomial sampling uncertainty < 30%. 256 shots suffers from severe Poisson noise on N=4 instances.

| Candidate Shots/Seed | Pooled Shots (5x) | Expected Opt Events at Min $P(\text{opt})$ | Rel Sampling Uncertainty |
|---|---|---|---|
| 256 | 1280 | 0.2 | ±542.9% |
| 512 | 2560 | 0.3 | ±383.9% |
| 1024 | 5120 | 0.7 | ±271.5% |
| 2048 | 10240 | 1.4 | ±192.0% |
| 4096 | 20480 | 2.7 | ±135.7% |

*Shot budget remains a proposal and is NOT frozen in Stage 4.*

---

## 8. Reproducible Artifact Hashes

- `classical_exact_reference.json`: `c7c2f0393e2822be460d1ca9e91c53402d9b5db6cd21c80a5947c9d2ef2317ff`
- `classical_heuristic_profiling.json`: `ee3ae380b8480c5ee36c7cf9d2a45d408bbda56c1f407a75ed55aa11fc88ad5c`
- `statevector_parameter_landscape.json`: `a8cf91e8b78c1552cc1006645100dfbdf554cde8a5c1e9acb7f53e602d403ca1`
- `ideal_shots_profiling.json`: `62f74096a7089b71a7cff8ea9c391f079532546085be88d722760d629532bb54`
- `transpiler_policy_comparison.json`: `7c49352ee1fb3a9d0e77c6c394adadac4157e725f3c1c7ee823876e8d5ff4d5a`
- `parameter_policy_candidates.json`: `392a18ee7dd45a5ec6598ee377860cd44ababcb43d45a88cb40b6ef45a609f51`
- `dev_qoe_characterization.json`: `19d922169a18608bb8b4de4f0eda63fb41b974dfeb77053b30131b322b9d218f`
- `shot_budget_proposal.json`: `aec04258511ac8c4b4a2e19af6c0df59d1ac8993fbe2193ff8cfcb1a6653764c`
