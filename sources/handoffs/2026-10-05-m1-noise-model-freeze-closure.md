# Handoff — M1 NOISE_MODEL Freeze Closure

**Date:** 2026-10-05. **Canonical adoption start:** `main` at `4fc1f97dc3f387cf46722ebe5401877dc45b119b`, matching local `origin/main` and remote `main`, zero unpushed commits. **Evidence class:** `NOISE_MODEL` definition and freeze accepted by main orchestration; execution status is **NOT_STARTED**. Durable decision: `../decisions/DEC-0008-m1-noise-model-freeze.md`. Package: `../experiments/m1-noise-model/`.

## Canonical sources and freeze digests

- Source backend: `ibm_fez` (156 qubits, Heron r2), snapshot calibration timestamp `2026-10-05T16:10:46Z`, retrieval timestamp `2026-10-05T16:45:00Z`.
- Full target snapshot digest: `dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0` (`../experiments/m1-transpiled-resource/target_snapshot.json`).
- Accepted retained noise-source subset digest: `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662` (`../experiments/m1-noise-model/noise_source_snapshot.json`).
- Accepted NOISE_MODEL configuration/freeze digest: `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4` (`../experiments/m1-noise-model/noise_model_config.json`).
- Upstream bindings: Parameter Lock `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`, Transpiler Config `7515b63d27177608d37e818ba19d8173957d7824a27f351813172b131427f4e8`, TRANSPILED_RESOURCE `2f8cb37b61138374f05343ae9d248228b35ce7babaa63ac7130db297e11425d4`, IDEAL_SHOTS `b2fb0e00158e0a5c2e81fc2c407de43a8519ff163297b2ad44a34b1fbff31fe1`.

## Frozen circuit and mapping

- Circuit: accepted target-transpiled QASM, SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564` (`../experiments/m1-transpiled-resource/transpiled_circuit.qasm`).
- Compaction: copy operations on physical 0/1 in QASM order to a 2-qubit circuit with classical bits c0, c1; **no retranspilation, no layout search, no lower-noise qubit search**.
- Observed mapping: $q_0 \to \text{physical } 0 \to c_0$, $q_1 \to \text{physical } 1 \to c_1$. Canonical bit order: $b_1b_0$. Qiskit `c1c0` displays canonical $b_1b_0$. Unique optimum: $01$ ($(x_A, x_B)=(0,1)$, objective 1).
- Resources: active physical qubits `{0, 1}`, 14 CZ, 0 SWAP, measured depth 69.

## Frozen model components and construction rules

- Environment: Python 3.10.12, Qiskit 2.5.2, Qiskit Aer 0.17.2, NumPy 2.2.6, SciPy 1.15.3.
- Included components: calibrated 1Q `sx`/`x` gate errors, 2Q `cz` gate errors, gate thermal relaxation ($T_1, T_2$), asymmetric readout assignment error matrix on physical 0 and 1.
- Excluded components: stochastic `rz` error (duration/error zero), measurement thermal relaxation (avoid double counting; inconsistent $1.66\times 10^{-15}$ s property ignored), reset error (no reset), preparation `init_error`, idle relaxation, crosstalk, leakage, correlated readout, nonzero thermal excitation ($T = 0$ K).
- Construction rules: SI seconds directly; $T_2$ capped at $\min(T_2, 2 T_1)$; gate error $e$ interpreted as total average gate infidelity; depolarizing strength $p = d(e - (1 - F_{\text{relax}}))/(d F_{\text{relax}} - 1)$ composed after relaxation (`depolarizing_error(p, n).compose(relax)`); asymmetric readout `ReadoutError([[1-p01, p01], [p10, 1-p10]])`; missing consumed fields fail validation; zero-temperature assumption.

## Future sampling campaign and metrics

- Seeds: `2026100601` through `2026100612` (12 independent runs).
- Shots: 256 completed shots per run (3,072 total observations).
- Simulator: 12 separate `AerSimulator(method="density_matrix", noise_model=frozen_model)` calls with `seed_simulator` set to the corresponding seed.
- Complete retention: all 12 primary runs retained; no replacement of unfavorable runs.
- Metrics: raw counts, canonical counts, $P(\text{feasible})$, $P(\text{improving}) = P(\text{optimum})$, leakage $n_{11}/N$, decode errors $n_e/N$, best feasible objective/gap, feasible conditional objective $E[f|\mathcal{F}]$, 95% Wilson intervals, run mean/SD/min/max, Student-$t$ 95% interval, optimum occurrence, and 10,000-resample cluster bootstrap of $E[f|\mathcal{F}]$ (seed `2026100701`).
- Baselines: 1) accepted ideal statevector ($P_{\text{opt}} \approx 0.617851$), 2) accepted `IDEAL_SHOTS` ($P_{\text{opt}} = 0.633789$, counts `(292, 1947, 833, 0)`), 3) theoretical uniform-feasible baseline ($P_{\text{opt}} = 1/3, P_{\text{feasible}} = 1, E[f|\mathcal{F}] = 7/3$). Predicted differences are classical model-predicted behavior, not measured hardware degradation.

## Acceptance semantics and execution status

- **NO NOISE_MODEL QUALITY THRESHOLD**: validity is strictly contractual (correct frozen inputs, digests, mapping, bit ordering, Validator, shot counts, complete run retention, metric reporting).
- Unfavorable, degraded results remain valid evidence if the frozen contract is satisfied.
- **Prohibited mutations:** no noisy sampling in freeze adoption; no exploratory sampling; no parameter retuning; no calibration/backend/layout shopping; no retranspilation; no commit/push.
- Current status: **`NOISE_MODEL` execution = NOT_STARTED**. M1 remains `IN_PROGRESS`. `REAL_QPU` remains BLOCKED pending live execution preparation and explicit human operator authorization.
