# M1 NOISE_MODEL Candidate Evidence Report

Status: `ACCEPTED` by main orchestration review; canonical adoption prepared for final review. Evidence class: `NOISE_MODEL`; run ID: `m1-noise-model-2026-10-05-v1`. M1 remains `IN_PROGRESS`.

## 1. Canonical inputs and frozen contract

Execution started from canonical commit `fcd62362fd8807ac4285d2157fce91066575c416` on clean `main`. All upstream immutable bindings were verified before execution:
- Benchmark Protocol SHA-256: `359a15802d87d6541d45dfc5e0e5c8331180a9bec67a692c3a496823f3cc7884` (`../../QIT_M1_BENCHMARK_PROTOCOL.md`)
- Benchmark Config canonical digest: `1a70b2a874a7f3360ceca1fb0057a3e812a2e462bfcd8d658abb5b61e21e3a16` (`../../QIT_M1_BENCHMARK_CONFIG.json`)
- Reference Instance canonical digest: `4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed` (`../../QIT_M1_REFERENCE_INSTANCE_SPEC.md`)
- Parameter Lock canonical digest: `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25` (`../m1-parameter-lock/parameter_lock.json`)
- Target snapshot canonical digest: `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0` (`../m1-transpiled-resource/target_snapshot.json`)
- Transpiler configuration canonical digest: `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8` (`../m1-transpiled-resource/transpiler_config.json`)
- TRANSPILED_RESOURCE canonical digest: `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4` (`../m1-transpiled-resource/transpiled_resource.json`)
- IDEAL_SHOTS payload canonical digest: `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1` (`../m1-ideal-shots/ideal_shots.json`)
- Target-transpiled physical QASM SHA-256: `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564` (`../m1-transpiled-resource/transpiled_circuit.qasm`)
- Retained noise-source snapshot canonical digest: `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662` (`noise_source_snapshot.json`)
- NOISE_MODEL configuration/freeze canonical digest: `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4` (`noise_model_config.json`)

Locked parameter point: Grid Index 11 ($\gamma = \pi/2 \approx 1.570796$, $\beta = \pi/(4\sqrt{2}) \approx 0.555360$). No parameters were retuned.

## 2. Method, circuit, and mapping

Execution environment:
- Python 3.10.12, Qiskit 2.5.2, Qiskit Aer 0.17.2, NumPy 2.2.6, SciPy 1.15.3.
- Simulator: `qiskit_aer.AerSimulator(method="density_matrix", noise_model=frozen_model)`.
- Campaign: exactly 12 independent runs, 256 completed shots per run (3,072 total), each invoked with its designated frozen seed passed as `seed_simulator`.

Circuit compaction:
- The 156-qubit target-transpiled OpenQASM 2.0 file was loaded offline.
- Active physical qubits are `{0, 1}`. Operations on physical 0 and 1 were copied in QASM order to a 2-qubit simulation circuit with classical register `c[2]`.
- Measured depth: 69; native CZ gates: 14; SWAPs: 0. Zero retranspilation was performed.

Bit mapping and independent validation:
- Qiskit register readout `c1c0` displays canonical bit order $b_1b_0$.
- Mapping: $q_0 \to \text{physical } 0 \to c_0$ (bit $b_0 = x_B$), $q_1 \to \text{physical } 1 \to c_1$ (bit $b_1 = x_A$).
- Canonical states:
  - `00` $\to (x_A, x_B) = (0,0)$, feasible, objective = 4
  - `01` $\to (x_A, x_B) = (0,1)$, feasible, objective = 1 (unique optimum)
  - `10` $\to (x_A, x_B) = (1,0)$, feasible, objective = 2
  - `11` $\to (x_A, x_B) = (1,1)$, infeasible leakage, objective diagnostic = -1
- Independent verification via `candidate_validation.py` (`one_item_validator_v1` and `linear_int_v1`) validated all basis states and rejected reversed bitstring interpretation (`10` is not accepted as improvement).

## 3. All 12 primary frozen runs

All 12 primary runs completed with 256 shots each (3,072 total). Every primary run was retained; zero runs were discarded, replaced, or added.

| Seed | n00 | n01 | n10 | n11 | P(optimum) | P(feasible) | P(leakage) | E[f\|F] | Status | Disposition |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 2026100601 | 46 | 123 | 78 | 9 | 0.480469 | 0.964844 | 0.035156 | 1.874494 | completed | VALID |
| 2026100602 | 44 | 147 | 56 | 9 | 0.574219 | 0.964844 | 0.035156 | 1.761134 | completed | VALID |
| 2026100603 | 47 | 141 | 64 | 4 | 0.550781 | 0.984375 | 0.015625 | 1.813492 | completed | VALID |
| 2026100604 | 34 | 132 | 83 | 7 | 0.515625 | 0.972656 | 0.027344 | 1.742972 | completed | VALID |
| 2026100605 | 42 | 129 | 74 | 11 | 0.503906 | 0.957031 | 0.042969 | 1.816327 | completed | VALID |
| 2026100606 | 29 | 143 | 74 | 10 | 0.558594 | 0.960938 | 0.039062 | 1.654472 | completed | VALID |
| 2026100607 | 41 | 123 | 77 | 15 | 0.480469 | 0.941406 | 0.058594 | 1.838174 | completed | VALID |
| 2026100608 | 33 | 150 | 66 | 7 | 0.585938 | 0.972656 | 0.027344 | 1.662651 | completed | VALID |
| 2026100609 | 42 | 119 | 81 | 14 | 0.464844 | 0.945312 | 0.054688 | 1.855372 | completed | VALID |
| 2026100610 | 38 | 125 | 86 | 7 | 0.488281 | 0.972656 | 0.027344 | 1.803213 | completed | VALID |
| 2026100611 | 45 | 138 | 62 | 11 | 0.539062 | 0.957031 | 0.042969 | 1.804082 | completed | VALID |
| 2026100612 | 35 | 143 | 73 | 5 | 0.558594 | 0.980469 | 0.019531 | 1.709163 | completed | VALID |

## 4. Pooled results and uncertainty

### Pooled campaign counts
- Total completed shots: $N = 3,072$ (zero decode errors)
- Canonical distribution $(n_{00}, n_{01}, n_{10}, n_{11}) = (476, 1613, 874, 109)$
- Probabilities:
  - $P(00) = 476 / 3072 \approx 0.1549479167$ (Wilson 95%: $[0.1425988, 0.1681721]$)
  - $P(01) = 1613 / 3072 \approx 0.5250651042$ (Wilson 95%: $[0.5073618, 0.5426960]$)
  - $P(10) = 874 / 3072 \approx 0.2845052083$ (Wilson 95%: $[0.2687504, 0.3008453]$)
  - $P(11) = 109 / 3072 \approx 0.0354817708$ (Wilson 95%: $[0.0295557, 0.0425512]$)
- High-level rates:
  - $P(\text{feasible}) = 2963 / 3072 \approx 0.9645182292$ (Wilson 95%: $[0.9574488, 0.9704443]$)
  - $P(\text{optimum}) = P(\text{improving}) = 1613 / 3072 \approx 0.5250651042$
  - Leakage / infeasible rate: $109 / 3072 \approx 0.0354817708$
  - Decode-error rate: $0.0$
- Objectives:
  - Feasible conditional objective $E[f|\mathcal{F}] = (4 \times 476 + 1 \times 1613 + 2 \times 874) / 2963 = 5265 / 2963 \approx 1.7769152886$ cost points
  - Best feasible objective over campaign: $1$ cost point
  - Best feasible gap: $0$
  - Optimum observed in 12/12 repeats (frequency = 1.0)

### Variation and statistical intervals
- Optimum rate across 12 runs:
  - Mean: $0.5250651042$
  - Sample SD ($\text{ddof}=1$): $0.0412537233$
  - Median: $0.5273437500$
  - Minimum: $0.4648437500$ (Seed 2026100609)
  - Maximum: $0.5859375000$ (Seed 2026100608)
  - Student-$t$ 95% interval ($\text{df}=11$): $[0.4988528956, 0.5512773127]$
- Feasible rate across 12 runs:
  - Mean: $0.9645182292$
  - Sample SD: $0.0131498662$
  - Minimum: $0.9414062500$
  - Maximum: $0.9843750000$
  - Student-$t$ 95% interval ($\text{df}=11$): $[0.9561654316, 0.9728710268]$
- Feasible conditional objective across 12 runs:
  - Mean: $1.7781944886$
  - Sample SD: $0.0694146039$
  - Median: $1.8036472420$
  - Minimum: $1.6544715447$
  - Maximum: $1.8744939271$
  - 10,000-resample cluster bootstrap interval ($E[f|\mathcal{F}]$, seed 2026100701, zero undefined draws): $[1.7355694981, 1.8139615695]$

## 5. Frozen comparisons

### Comparison 1: Locked Ideal Statevector
- Ideal statevector: $P(\text{optimum}) = 0.6178511301977578$, $E[f|\mathcal{F}] = 1.5774110156778773$.
- Pooled difference $\Delta P(\text{optimum}) = 0.5250651042 - 0.6178511302 = -0.0927860260$ (model-predicted degradation).
- Ratio $P_{\text{noise}} / P_{\text{ideal}} = 0.8498246232$ (85.0% of ideal optimum probability retained).
- Difference from run-mean $t$-interval: $[-0.1189982346, -0.0665738175]$.
- Feasible conditional objective difference: $\Delta E[f|\mathcal{F}] = +0.1995042729$ cost points.

### Comparison 2: Accepted IDEAL_SHOTS Campaign
- IDEAL_SHOTS: $P(\text{optimum}) = 1947 / 3072 = 0.6337890625$, $E[f|\mathcal{F}] = 1.5563151041666667$.
- Pooled difference $\Delta P(\text{optimum}) = 0.5250651042 - 0.6337890625 = -0.1087239583$.
- Ratio $P_{\text{noise}} / P_{\text{ideal\_shots}} = 0.8284540318$.
- Feasible conditional objective difference: $\Delta E[f|\mathcal{F}] = +0.2206001844$ cost points.
- Welch two-sample $t$-test on independent repeat means ($n_1=12, n_2=12, \text{df}=16.1693$):
  - Difference of means: $-0.1087239583$
  - Standard error: $0.0133132717$
  - Welch 95% interval: $[-0.1369223707, -0.0805255460]$

### Comparison 3: Uniform-Feasible Baseline
- Baseline: $P(\text{optimum}) = 1/3 \approx 0.3333333333$, $P(\text{feasible}) = 1.0$, $E[f|\mathcal{F}] = 7/3 \approx 2.3333333333$.
- Absolute optimum enrichment: $\Delta P(\text{optimum}) = 0.5250651042 - 1/3 = +0.1917317708$.
- Ratio: $P_{\text{noise}} / (1/3) = 1.5751953125\times$.
- Feasible rate delta: $-0.0354817708$ (due to $3.55\%$ model-predicted leakage into $|11\rangle$).
- Objective delta: $1.7769152886 - 7/3 = -0.5564180448$ cost points (improving over uniform sampling).

## 6. Acceptance and scientific interpretation

Under the frozen benchmark protocol and DEC-0008, there is **NO NOISE_MODEL QUALITY THRESHOLD**. Technical validity is evaluated against execution integrity:
1. Frozen inputs, digests, and configuration were verified exactly.
2. The model was constructed strictly offline according to pinned calibration fields.
3. Target QASM compaction preserved physical operations without retranspilation or layout changes.
4. All 12 primary runs completed their full 256 shots (3,072 total) and were fully retained.
5. Bit ordering and independent validation confirmed $01$ as the unique optimum and rejected reversed interpretation.
6. The campaign disposition is strictly **`VALID`**.

### Claim boundaries
- This result represents classical simulation of a frozen device-inspired noise model.
- It does **not** constitute measured quantum hardware performance on `ibm_fez`.
- It does **not** constitute physical quantum speedup or quantum advantage.
- Model-predicted degradation ($-9.28\%$ vs. ideal statevector, $-10.87\%$ vs. ideal shots) reflects the finite coherence times ($T_1, T_2$), native gate infidelities, and asymmetric readout errors recorded in the captured snapshot.

## 7. Reproduction and candidate digests

Deterministic replay:
- Offline replay command: `python3 -B sources/experiments/m1-noise-model/reproduce.py`
- Verification outcome: Bit-exact match for all 12 count vectors and aggregate statistics against `per_seed_results.json` and `noise_model_result.json`.

Candidate digests:
- Per-seed payload digest (`per_seed_results.json`): `54eb48a7c2e4c8dbf07b2b906c09700460441598fa0039bc3c4ec68d1ad710e7`
- Candidate result payload digest (`noise_model_result.json`): `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54`
- Canonicalization schema: `qit-m1-benchmark-json-v1`
