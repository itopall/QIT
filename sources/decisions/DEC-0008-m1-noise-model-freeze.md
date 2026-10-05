# DEC-0008 — M1 NOISE_MODEL Definition and Freeze Acceptance

**Decision:** ACCEPT — main orchestration review, 2026-10-05. This record documents canonical adoption of the accepted `NOISE_MODEL` definition and freeze candidate; canonical adoption itself remains for final main-orchestration review. `NOISE_MODEL` execution has NOT occurred (`execution_status = NOT_STARTED`).

## Purpose and rationale

Under the frozen Benchmark Protocol (`../QIT_M1_BENCHMARK_PROTOCOL.md`) and Benchmark Config (`../QIT_M1_BENCHMARK_CONFIG.json`), noisy simulation requires an explicit, immutable pre-result device model definition. The freeze exists to guarantee scientific integrity by separating model specification from simulation execution:
1. Preventing calibration-shopping, backend-shopping, and qubit-layout search after observing noisy results.
2. Preventing heuristic noise-model retuning or parameter tweaking to obtain favorable fidelity metrics.
3. Enabling deterministic, reproducible offline construction and exact simulation replay decoupled from live backend state fluctuations and network availability.

## Source snapshot and retained subset

The noise model is derived from the accepted physical `ibm_fez` processor calibration snapshot:
- Backend: `ibm_fez` (156 physical qubits, Heron r2 architecture).
- Snapshot calibration timestamp: `2026-10-05T16:10:46Z`; retrieval timestamp: `2026-10-05T16:45:00Z`.
- Full target snapshot canonical digest (`qit-m1-target-snapshot-v1`): `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0` (`../experiments/m1-transpiled-resource/target_snapshot.json`).
- Accepted retained noise-source subset canonical digest: `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662` (`../experiments/m1-noise-model/noise_source_snapshot.json`).
- Accepted NOISE_MODEL configuration/freeze canonical digest: `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4` (`../experiments/m1-noise-model/noise_model_config.json`).

All consumed calibration values for active physical qubits 0 and 1 are verified:
- Physical 0: $T_1 = 51.105\,\mu\text{s}$, $T_2 = 52.631\,\mu\text{s}$, readout assignment $P(\text{meas}1|\text{prep}0) = 0.004638671875$, $P(\text{meas}0|\text{prep}1) = 0.02978515625$.
- Physical 1: $T_1 = 146.940\,\mu\text{s}$, $T_2 = 181.771\,\mu\text{s}$, readout assignment $P(\text{meas}1|\text{prep}0) = 0.014404296875$, $P(\text{meas}0|\text{prep}1) = 0.03125$.
- Native gates: `sx` and `x` duration 24 ns, error rates $0.0014779174538231247$ (q0) and $0.00028315664207474245$ (q1); `cz` duration 68 ns, pair error rate $0.006304869523336698$ on (0,1) and (1,0); virtual `rz` duration and error rate exactly zero.

## Circuit identity and physical mapping

Future `NOISE_MODEL` execution binds strictly to the accepted target-transpiled circuit:
- Accepted target-transpiled QASM SHA-256: `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564` (`../experiments/m1-transpiled-resource/transpiled_circuit.qasm`).
- No retranspilation, no layout search, and no qubit reassignment are permitted.
- Active physical qubits: `{0, 1}`.
- Frozen observed mapping: $q_0 \to \text{physical } 0 \to c_0$; $q_1 \to \text{physical } 1 \to c_1$.
- Canonical scientific bit order: $b_1b_0$. Qiskit's two-bit register readout $c_1c_0$ maps identically to $b_1b_0$.
- Unique optimum: $01$ ($(x_A, x_B) = (0, 1)$, objective 1 cost point). Reversal maps to incumbent $10$ and fails the synthetic bit-order check.
- Frozen resource metrics: 14 CZ gates, 0 SWAP gates, 77 single-qubit gates (44 `rz`, 32 `sx`, 1 `x`), 2 measurements, measured depth 69.
- Simulation compaction: operations on physical 0/1 are copied in QASM order to a 2-qubit simulation circuit preserving classical bits $c_0, c_1$ without retranspilation.

## Included and excluded noise components

The noise model components are explicitly bounded to prevent arbitrary channel adjustments:
- **INCLUDED:**
  - Calibrated 1Q `sx` and `x` instruction errors.
  - Calibrated 2Q `cz` instruction errors.
  - Gate thermal relaxation ($T_1, T_2$ relaxation during instruction execution).
  - Asymmetric readout assignment error matrix on physical qubits 0 and 1.
- **EXCLUDED:**
  - Stochastic `rz` error: excluded because virtual $Z$-rotations have zero duration and zero error in the calibration record.
  - Separate measurement-relaxation channel: excluded to avoid double-counting readout error (calibrated readout assignment probabilities already summarize the complete readout process; the qubit property `readout_length_seconds = 1.66e-15` s is inconsistent with instruction duration and unused).
  - Reset error: excluded because the circuit contains no reset instructions.
  - Preparation `init_error`: excluded because no separate initialization gate is in the circuit and calibration data is incomplete for qubit 1.
  - Idle relaxation: excluded because no scheduled idle intervals exist in the accepted QASM.
  - Crosstalk, leakage, correlated readout: excluded due to absence of corresponding retained calibration fields.
  - Nonzero thermal excitation: excluded under the zero-temperature approximation ($T = 0$ K) and absent qubit frequencies.

## Construction semantics

The model must be constructed using pinned offline libraries:
- Environment: Python 3.10.12, Qiskit 2.5.2, Qiskit Aer 0.17.2, NumPy 2.2.6, SciPy 1.15.3.
- Library APIs: `qiskit_aer.noise.NoiseModel`, `depolarizing_error`, `thermal_relaxation_error`, `ReadoutError`, `qiskit.quantum_info.average_gate_fidelity`.
- Durations are interpreted directly in SI seconds with no unit conversion.
- $T_2$ is capped at $\min(T_2, 2 T_1)$.
- Reported gate error $e$ is interpreted as total average gate infidelity. For each gate, thermal relaxation channel `relax` is computed over the instruction duration. If $e > 1 - F_{\text{relax}}$, the residual depolarizing parameter is solved via $p = d \cdot (e - (1 - F_{\text{relax}})) / (d \cdot F_{\text{relax}} - 1)$ where dimension $d = 2^n$, clamped to $[0, 4^n/(4^n-1)]$, and composed as `depolarizing_error(p, n).compose(relax)` matching Aer 0.17.2 device-model convention. If $e \le 1 - F_{\text{relax}}$, relaxation alone is applied.
- Asymmetric readout error matrices `[[1-p01, p01], [p10, 1-p10]]` are attached to physical 0 and 1.
- Missing consumed calibration values constitute immediate validation failure (no live fallback, no interpolation).

## Sampling campaign contract

Future simulation execution must adhere to the frozen campaign contract:
- Seeds: decimal integers `2026100601` through `2026100612` inclusive (12 independent runs).
- Shots: exactly 256 completed shots per seed; 3,072 total completed observations.
- Execution harness: 12 separate `AerSimulator(method="density_matrix", noise_model=frozen_model)` invocations, each with `seed_simulator` set to the corresponding frozen seed.
- Exact RNG replay semantics are tied to Qiskit Aer 0.17.2.
- Complete retention: all 12 primary runs, raw provider counts, canonical counts, and execution metadata must be retained. No unfavorable runs may be discarded or replaced.

## Required metrics and analysis

Analysis must evaluate the full pre-result metric contract:
- Distribution: raw counts, canonical counts $(n_{00}, n_{01}, n_{10}, n_{11}, n_e)$, total observations $N = \sum n$.
- Proportions: $P(\text{feasible}) = (n_{00} + n_{01} + n_{10}) / N$, $P(\text{improving}) = P(\text{optimum}) = n_{01} / N$, leakage $n_{11} / N$, decode-error rate $n_e / N$.
- Objectives: best feasible objective, best gap to optimum, feasible conditional objective $E[f|\mathcal{F}] = (4n_{00} + n_{01} + 2n_{10}) / (n_{00} + n_{01} + n_{10})$.
- Uncertainty: Wilson 95% score intervals ($z = 1.9599639845$), run-level sample mean, sample SD ($\text{ddof} = 1$), min/max, clipped Student-$t$ 95% interval, and 10,000-resample cluster bootstrap of $E[f|\mathcal{F}]$ across the 12 count vectors with replacement (seed `2026100701`).
- Baselines: comparisons must be evaluated against:
  1. Accepted ideal statevector ($P(\text{optimum}) \approx 0.617851$, $E[f|\mathcal{F}] \approx 1.577411$).
  2. Accepted `IDEAL_SHOTS` ($P(\text{optimum}) = 0.633789$, counts `(292, 1947, 833, 0)`).
  3. Theoretical uniform-feasible distribution ($P(\text{optimum}) = 1/3$, $P(\text{feasible}) = 1$, $E[f|\mathcal{F}] = 7/3$).
- Any degradation or shift in metrics is strictly **model-predicted simulation behavior**, not physical hardware degradation or measured device fidelity.

## Acceptance semantics

**NO NOISE_MODEL QUALITY THRESHOLD.**
Technical validity follows the frozen benchmark protocol:
- Compliance with frozen inputs, digests, physical mapping, and bit ordering.
- Independent validation by `one_item_validator_v1` and `linear_int_v1`.
- Shot count and count integrity across all 12 seeds without postselection or data repair.
- Complete metric reporting.
- A scientifically degraded or low-fidelity noisy result remains fully VALID evidence if the execution contract is satisfied. No favorable-result threshold or QPU-specific optimization signal is applied.

## Prohibitions and boundaries

- NO noisy simulation sampling has occurred in this task.
- NO exploratory noisy samples were generated.
- NO parameter retuning, retranspilation, or layout/calibration shopping is permitted.
- `NOISE_MODEL` is a classical simulation evidence class; it does not constitute hardware execution or quantum advantage.
- `REAL_QPU` remains BLOCKED pending live backend/calibration verification, Runtime/credential readiness, execution preparation, and explicit human operator authorization (`../AGENTS.md`).
- M1 status remains `IN_PROGRESS`.
