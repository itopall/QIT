# M1 Benchmark Primary Parameter Lock Report

Record status: accepted by main orchestration review (2026-10-05)
Protocol: `m1-benchmark-protocol/1.0.0`
Config canonical digest: `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16` (`qit-m1-benchmark-json-v1`)
Parameter lock canonical digest: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25` (`qit-m1-parameter-lock-json-v1`)
Evaluation authority: independent abstract ideal mathematical reference (`abstract_reference.py`)

## 1. Executive Summary

Under the frozen M1 Benchmark Protocol (`QIT_M1_BENCHMARK_PROTOCOL.md` and `QIT_M1_BENCHMARK_CONFIG.json`), all 25 Cartesian grid points for $p=1$ QAOA have been evaluated using the independent abstract matrix reference.

The primary selection rule is:
$$\text{maximize } P(01) = P(\text{optimum})$$
with tie tolerance $10^{-12}$ and tie-break rule: lowest $\gamma$ index, then lowest $\beta$ index.

Grid Index **11** strictly dominates all other 24 candidates with $P(01) \approx 0.617851$, exceeding the uniform feasible reference ($1/3 \approx 0.333333$) by $+0.284518$ (+85.4% relative enrichment). No tie-break was needed as the second-best candidates achieve $P(01) \approx 0.569036$ (margin $> 0.0488$).

## 2. Locked Parameter Point

| Property | Symbolic Form | Numeric Value (rad / index) |
|---|---|---|
| Grid Index | `11` | `11` (Cartesian index 0 to 24) |
| $\gamma$ (Phase parameter) | `pi/2` | `1.5707963267948966` rad (index 2) |
| $\beta$ (Mixer parameter) | `pi/(4*sqrt(2))` | `0.5553603672697958` rad (index 1) |

### Exact Analytical Forms at Locked Point
- Statevector amplitudes: $|\psi\rangle = c_{00} |00\rangle + c_{01} |01\rangle + c_{10} |10\rangle + 0 |11\rangle$
  - $c_{00} = \frac{( \sqrt{2} - 1 ) + i}{2\sqrt{3}}$
  - $c_{01} = \frac{( 2 - \sqrt{2} ) - i( 4 + \sqrt{2} )}{4\sqrt{3}}$
  - $c_{10} = \frac{-( 2 + \sqrt{2} ) - i \sqrt{2}}{4\sqrt{3}}$
- Probabilities:
  - $P(00) = \frac{2 - \sqrt{2}}{6} = \frac{1}{3} - \frac{\sqrt{2}}{6} \approx 0.09763107293781754$
  - $P(01) = \frac{6 + \sqrt{2}}{12} = \frac{1}{2} + \frac{\sqrt{2}}{12} \approx 0.6178511301977578$ ($P_{\text{optimum}} = P_{\text{improving}}$)
  - $P(10) = \frac{2 + \sqrt{2}}{12} = \frac{1}{6} + \frac{\sqrt{2}}{12} \approx 0.2845177968644247$
  - $P(11) = 0.0000000000000000$ (leakage = 0)
- Expected feasible objective:
  - $E[f|\mathcal{F}] = 4 P(00) + 1 P(01) + 2 P(10) = \frac{13}{6} - \frac{5\sqrt{2}}{12} \approx 1.5774110156778773\text{ cost_point}$

## 3. Comparison with Baselines

| Baseline / Candidate | $P(\text{feasible})$ | $P(\text{optimum})$ | $E[f|\mathcal{F}]$ | Incumbent beaten? |
|---|---:|---:|---:|:---:|
| Classical Incumbent (`10`) | 1.0 | 0.0 | 2.000000 | — |
| Uniform Feasible Sampling | 1.0 | 0.333333 ($1/3$) | 2.333333 ($7/3$) | NO |
| **Locked QAOA Point (Index 11)** | **1.0** | **0.617851** | **1.577411** | **YES** ($1.577 < 2.0$) |

## 4. Independent Gate-Level Cross-Check

The accepted gate-level realization (`sources/implementations/m1_gate_level/gate_circuits.py`) was evaluated independently at the locked point $(\gamma = \pi/2, \beta = \pi/(4\sqrt{2}))$.
- Abstract statevector vs Gate-level statevector distance: $d_{\text{state}} = 5.39 \times 10^{-16}$ (limit: $10^{-6}$)
- Total variation distance: $\text{TV} = 4.44 \times 10^{-16}$ (limit: $10^{-6}$)
- Maximum absolute probability difference: $5.55 \times 10^{-16}$ (limit: $10^{-7}$)
- **Cross-check outcome:** PASS.
- **Independence confirmation:** Gate-level circuits were evaluated strictly post-hoc as a consistency check; selection authority resided entirely in `abstract_reference.py`.

## 5. Mandatory Self-Checks Inventory

1. Exactly 25 unique Cartesian grid points evaluated: **PASS** (25/25)
2. Normalization within tolerance across all 25 points: **PASS** ($\max |\sum P - 1| < 10^{-15}$)
3. $P(11)$ leakage zero within tolerance across all 25 points: **PASS** ($\max P(11) = 0.0$)
4. $P(\text{feasible}) = 1$ within tolerance across all 25 points: **PASS** ($\max |P_{\text{feas}} - 1| < 10^{-15}$)
5. $P(\text{improving}) = P(\text{optimum}) = P(01)$ identity verified: **PASS** (strictly equal)
6. Canonical bit order $b_1 b_0$ preserved: **PASS**
7. Deterministic tie-break rule applied: **PASS** (unique maximum, no tie break necessary)
8. Config canonical digest equals `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`: **PASS**

## 6. Cryptographic Digests and Provenance

- Benchmark Config Canonical Digest (`qit-m1-benchmark-json-v1`): `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16`
- Benchmark Config Raw File SHA-256: `992879763c7acb85b41f9d35306df48e5a2a69f5f849fdbf369b2949fe351373`
- Benchmark Protocol Spec SHA-256: `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884`
- Reference Instance Digest: `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed`
- Quantum Core Spec SHA-256: `ef0ea84601929a3031c8baf8d8fd05a2adfa12e3447db8a739e30cd045a72f08`
- Abstract Reference Code SHA-256: `060f66c37642eabff5a7841538289b11db1f0f10dab30c162259c26274f3e281`
- 25-Point Table Canonical Digest (`qit-m1-benchmark-json-v1`): `35d4399df4bf31c2a1b71b9d831f2c157d62c065631f6fa2efb963ea38dd61cb`
- Parameter Lock Canonical Digest (`qit-m1-parameter-lock-json-v1`): `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`

## 7. Evidence Boundary and Downstream Invariants

This parameter lock fixes the single primary operating point for all subsequent sampled campaigns:
- `IDEAL_SHOTS`: 12 repeats × 256 shots at this locked point using seeds `2026100501`–`2026100512`.
- `NOISE_MODEL`: 12 repeats × 256 shots at this locked point using seeds `2026100601`–`2026100612`.
- `TRANSPILED_RESOURCE`: static hardware mapping of this circuit at this locked point.
- `REAL_QPU`: 12 independent jobs × 256 shots on IBM QPU.

Under the protocol rules, re-tuning parameters based on QPU calibration, noise results, or shot distributions is strictly forbidden and constitutes a protocol violation. IBM QPU execution remains BLOCKED until this lock is reviewed and accepted by main orchestration and target-specific hardware preparation is completed.
