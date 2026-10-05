# DEC-0009 — M1 NOISE_MODEL Acceptance

**Decision:** ACCEPT — main orchestration review, 2026-10-05. This record prepares canonical adoption of the accepted `NOISE_MODEL` scientific evidence; final adoption review remains with main orchestration. This decision accepts the scientific campaign results under DEC-0008, distinguishing scientific result acceptance (DEC-0009) from model definition/freeze acceptance (DEC-0008).

## 1. Frozen contract and execution integrity

The accepted `NOISE_MODEL` campaign package is located at `../experiments/m1-noise-model/`, run ID `m1-noise-model-2026-10-05-v1`. Execution strictly followed the canonical freeze established in `DEC-0008-m1-noise-model-freeze.md`:
- Frozen Parameter Lock: Grid Index 11 ($\gamma = \pi/2$, $\beta = \pi/(4\sqrt{2})$, digest `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`). No parameters were retuned.
- Target circuit: accepted target-transpiled OpenQASM 2.0 (byte SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`). Compaction to 2 simulation qubits preserved physical 0/1 operations without retranspilation (14 CZ, 0 SWAP, measured depth 69).
- Frozen mapping: $q_0 \to \text{physical } 0 \to c_0$, $q_1 \to \text{physical } 1 \to c_1$. Classical readout $c_1c_0$ corresponds to canonical scientific order $b_1b_0$. Unique optimum: $01$ ($(x_A, x_B) = (0,1)$, objective = 1). Reversal was rejected by independent Validator (`one_item_validator_v1` and `linear_int_v1`).
- Pinned noise model: derived from accepted `ibm_fez` snapshot (`2026-10-05T16:10:46Z`, subset digest `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662`). Included calibrated 1Q `sx`/`x` infidelities, 2Q `cz` infidelity, gate thermal relaxation ($T_1, T_2$), and asymmetric readout errors. Excluded virtual `rz` error, measurement relaxation double-counting, reset/prep errors, idle relaxation, crosstalk, and thermal excitation.
- Pinned toolchain: Python 3.10.12, Qiskit 2.5.2, Qiskit Aer 0.17.2, NumPy 2.2.6, SciPy 1.15.3. Simulator: `qiskit_aer.AerSimulator(method="density_matrix", noise_model=frozen_model)`.
- Primary campaign: exactly 12 independent runs, 256 completed shots per run (3,072 total observations), seeds `2026100601` through `2026100612`. All 12 primary runs completed on attempt 1 with zero failures, zero retries, zero replacements, and zero postselection.

## 2. Results, uncertainty, and comparisons

Pooled canonical counts over 3,072 completed observations:
- $(n_{00}, n_{01}, n_{10}, n_{11}) = (476, 1613, 874, 109)$, with $n_e = 0$ decode errors.
- $P(\text{feasible}) = (476 + 1613 + 874) / 3072 = 2963 / 3072 \approx 0.9645182292$ (Wilson 95%: $[0.9574488, 0.9704443]$).
- $P(\text{optimum}) = P(\text{improving}) = 1613 / 3072 \approx 0.5250651042$ (Wilson 95%: $[0.5073618, 0.5426960]$).
- $P(\text{leakage}) = 109 / 3072 \approx 0.0354817708$ (Wilson 95%: $[0.0295557, 0.0425512]$).
- Feasible conditional objective $E[f|\mathcal{F}] = 5265 / 2963 \approx 1.7769152886$ cost points.
- Best feasible objective: 1 (gap 0); optimum observed in 12/12 runs.

Run-level variation across the 12 seeds:
- $P(\text{optimum})$: mean $0.5250651042$, sample SD $0.0412537233$, min $0.4648437500$, max $0.5859375000$, Student-$t$ 95% interval $[0.4988528956, 0.5512773127]$.
- Feasible conditional objective $E[f|\mathcal{F}]$: mean $1.7781944886$, sample SD $0.0694146039$, 10,000-resample cluster bootstrap 95% interval $[1.7355694981, 1.8139615695]$ (seed `2026100701`, 0 undefined resamples).

Model-predicted comparisons:
- Against ideal statevector ($P_{\text{opt}} \approx 0.617851$, $E[f|\mathcal{F}] \approx 1.577411$): $\Delta P(\text{optimum}) = -0.0927860260$ (model-predicted degradation of $-9.28\%$; retention ratio $0.8498246232$), $\Delta E[f|\mathcal{F}] = +0.1995042729$ cost points.
- Against IDEAL_SHOTS ($P_{\text{opt}} = 0.633789$, counts `(292, 1947, 833, 0)`, $E[f|\mathcal{F}] \approx 1.556315$): $\Delta P(\text{optimum}) = -0.1087239583$ (retention ratio $0.8284540318$), $\Delta E[f|\mathcal{F}] = +0.2206001844$ cost points. Welch test difference of repeat means: $-0.1087239583$, Welch 95% interval $[-0.1369223707, -0.0805255460]$ ($\text{df}=16.1693$).
- Against uniform-feasible baseline ($P_{\text{opt}} = 1/3$, $E[f|\mathcal{F}] = 7/3$): absolute enrichment $\Delta P(\text{optimum}) = +0.1917317708$, ratio $1.5751953125\times$, objective improvement $-0.5564180448$ cost points.

## 3. Reproduction and evidence digests

Read-only offline replay via `python3 -B sources/experiments/m1-noise-model/reproduce.py` passed with bit-exact reproduction of every retained count vector, total counts, and aggregate metrics.
- Candidate result payload digest (`noise_model_result.json`): `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54`.
- Per-seed payload digest (`per_seed_results.json`): `54eb48a7c2e4c8dbf07b2b906c09700460441598fa0039bc3c4ec68d1ad710e7`.
- Source subset digest: `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662`.
- Freeze config digest: `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4`.

## 4. Acceptance semantics and claim boundary

**NO NOISE_MODEL QUALITY THRESHOLD.** Acceptance is based strictly on execution integrity, contract conformance, complete data retention, independent decoding, and reproducibility. The observed model-predicted degradation does not invalidate the evidence; unfavorable or degraded noisy results are valid first-class scientific evidence.

The result class is `NOISE_MODEL`. It represents classical simulation of a frozen hardware-inspired error model. It does **not** constitute measured quantum hardware performance, real-QPU fidelity, quantum speedup, or quantum advantage.

## 5. Downstream state and REAL_QPU protection

`NOISE_MODEL` scientific evidence is **ACCEPTED**. M1 remains **IN_PROGRESS**.
`REAL_QPU` remains **BLOCKED** pending live backend/calibration verification, Runtime/credential readiness, execution preparation, and explicit human operator authorization (`../AGENTS.md`). `NOISE_MODEL` acceptance does not authorize hardware execution, nor does it impose any artificial performance threshold on subsequent real-device experiments.
