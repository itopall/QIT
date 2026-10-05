# Handoff — M1 NOISE_MODEL Closure

**Date:** 2026-10-05. **Canonical adoption start:** `main` at `fcd62362fd8807ac4285d2157fce91066575c416`, matching local `origin/main` and remote `main`, zero unpushed commits. **Evidence class:** `NOISE_MODEL`, accepted by main orchestration review; canonical adoption prepared for final review. Freeze decision: `../decisions/DEC-0008-m1-noise-model-freeze.md`. Acceptance decision: `../decisions/DEC-0009-m1-noise-model.md`. Evidence package: `../experiments/m1-noise-model/`.

## Accepted campaign summary

- Locked Parameter Point: Grid Index 11 ($\gamma = \pi/2$, $\beta = \pi/(4\sqrt{2})$, digest `8078c3fc757fba7db8c7039bc4db97734b225f32d0dea67b52e74c131a32ba25`). No parameters retuned.
- Target Circuit: Target-transpiled physical QASM (SHA-256 `43163973ac8044be6b4535b09825aec13b9eb433b1b3dd4bc6ac8359ecdef564`), active physical qubits `{0, 1}`, 14 CZ, 0 SWAP, measured depth 69.
- Mapping: $q_0 \to \text{physical } 0 \to c_0$, $q_1 \to \text{physical } 1 \to c_1$; Qiskit `c1c0` displays canonical $b_1b_0$. Unique optimum: $01$.
- Noise Model: Built offline from accepted `ibm_fez` snapshot (`2026-10-05T16:10:46Z`, subset digest `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662`). Included: 1Q `sx`/`x`, 2Q `cz`, gate thermal relaxation, asymmetric readout. Excluded: `rz` error, measurement relaxation, reset/prep errors, idle relaxation, crosstalk, nonzero temperature.
- Campaign: 12 independent seeds (`2026100601`–`2026100612`) × 256 completed shots = 3,072 observations. All 12 primary runs retained.
- Simulator: `qiskit_aer.AerSimulator(method="density_matrix", noise_model=frozen_model)`.

## Results, uncertainty, and comparisons

- Pooled canonical counts: $(n_{00}, n_{01}, n_{10}, n_{11}) = (476, 1613, 874, 109)$, zero decode errors.
- Pooled rates: $P(\text{feasible}) = 0.9645182292$ (Wilson 95%: $[0.9574488, 0.9704443]$), $P(\text{optimum}) = P(\text{improving}) = 0.5250651042$ (Wilson 95%: $[0.5073618, 0.5426960]$), $P(\text{leakage}) = 0.0354817708$ (Wilson 95%: $[0.0295557, 0.0425512]$).
- Feasible conditional objective: $E[f|\mathcal{F}] = 1.7769152886$ cost points. Best feasible objective: 1 (gap 0).
- Run variation: $P(\text{optimum})$ across seeds has mean $0.5250651042$, sample SD $0.0412537233$, Student-$t$ 95% interval $[0.4988528956, 0.5512773127]$. 10,000-resample cluster bootstrap of $E[f|\mathcal{F}]$ (seed `2026100701`): $[1.7355694981, 1.8139615695]$.
- Comparisons:
  - vs. ideal statevector ($0.617851$): $\Delta P(\text{optimum}) = -0.0927860260$ (model-predicted degradation, retention ratio $0.8498246232$).
  - vs. IDEAL_SHOTS ($0.633789$): $\Delta P(\text{optimum}) = -0.1087239583$ (retention ratio $0.8284540318$); Welch 95% interval $[-0.1369223707, -0.0805255460]$.
  - vs. uniform-feasible baseline ($1/3$): absolute enrichment $\Delta P(\text{optimum}) = +0.1917317708$ ($1.5751953125\times$).

## Verification and reproduction

- Offline reproduction via `python3 -B sources/experiments/m1-noise-model/reproduce.py` passed with bit-exact matching of all 12 count vectors, total counts, and aggregate metrics.
- Candidate result digest: `20cbb3159783ce03b25fed0ef497e8812efcce19475fcd7a25a5d5762088ee54`.
- Per-seed payload digest: `54eb48a7c2e4c8dbf07b2b906c09700460441598fa0039bc3c4ec68d1ad710e7`.
- Source subset digest: `3a8029691920a7f93da7894a4b1749ac261682bff9f979e235bd29a78b3ad662`.
- Freeze config digest: `8f9afaa69990ac0dd31aff590fb2dbd37e3886383ef939342c1c95f63c4739b4`.

## Claim boundary and downstream status

- `NOISE_MODEL` is a classical simulation evidence class under a frozen device-inspired model; it does not constitute measured QPU performance, hardware fidelity, speedup, or quantum advantage.
- Acceptance has **NO NOISE_MODEL QUALITY THRESHOLD**; validity is based on compliance with the frozen scientific contract.
- M1 remains **IN_PROGRESS**.
- `REAL_QPU` remains **BLOCKED** pending live execution readiness, Runtime/credential preparation, execution setup, and explicit human operator authorization (`../AGENTS.md`). `NOISE_MODEL` acceptance does not authorize QPU jobs or impose an artificial gate threshold.
