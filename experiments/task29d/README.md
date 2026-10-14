# Task 29D — First ideal XY-QAOA experiment

Status: local experiment; **technical PASS**, **research NOT SUPPORTED**. Evidence class: `IDEAL_SHOTS`. This does not change Task 29A/29B closure or canonical project state.

## A. Başlangıç bütünlüğü

Preflight: `main`, clean working tree, HEAD `4b04ffa3dc87b541837a79d2bde4d7213fb3747d`. The runner checks HEAD and the frozen base fixture hash (`aec7e3ea0af04f85cd95606e63b92a43a437a849176499ab29bbdf6a19b5c5da`). Task 29B accepted evidence was read from `../task29b/README.md`, `../task29b/offline.py`, `../task29b/results.json`, and `../../reports/task29b_closure.md`. Canonical state was read from `../../sources/PROJECT_STATE.md` and `../../sources/workstreams/quantum-core/STATE.md`; neither was edited. All new files are under this directory.

## B. Matematiksel doğrulama

The Task 29B model is reused directly via `build(problem, 10)` in `run.py`. Its 11 variables are listed in `result.json` in q0–q10 order. Let `x_i=(1-Z_i)/2`; then `E=offset+Σh_i Z_i+ΣJ_ij Z_iZ_j`, with offset, fields, couplings, and original QUBO coefficients retained in `result.json`. All **2048** bitstrings have exact QUBO–Ising energy agreement (maximum deviation **0.0**). The cost circuit's amplitude phase differs from direct `exp(-iγE)` by at most **2.29×10⁻¹⁶**. The `W3⊗W2⊗W3⊗W3` state has norm squared **0.9999999999999996**, with exactly 54 positive equal amplitudes. See `validation` in `result.json` and `ising`, `circuits`, and validation assertions in `run.py`.

## C. Devre ve mixer doğrulaması

Bit order: rightmost displayed bit is q0/c0, leftmost is q10/c10; integer mask bit `i` is q_i. The circuit applies W preparation, then `U_C=exp(-iγE)` at γ=π/4, then ordered XY ring `U_M` at β=π/8, then computational measurement. Each ring edge applies `RXX(β)` followed by `RYY(β)`, together `exp[-iβ(XX+YY)/2]`. Ring edges: `(0,1),(1,2),(2,0); (3,4); (5,6),(6,7),(7,5); (8,9),(9,10),(10,8)`. The one-hot subspace was checked for **all 54** basis states; maximum leaked probability was **2.06×10⁻³³**. Among initially machine-feasible basis states, mixer evolution puts as much as **32.13%** probability on machine-infeasible states, so machine-conflict feasibility is not invariant. Qiskit 2.5.2 and Qiskit Aer 0.17.2, local ideal statevector simulator. The compiled `u3/cx` gate circuit is stored as directly parseable OpenQASM2 in `result.json`; its **global phase is stored separately** because OpenQASM2 does not encode it. No noise model, QPU, paid service, parameter search, or optimizer was used.

## D. QAOA ölçümleri

One circuit, **4096** ideal shots, seed `290104`. Valid **403/4096 = 9.8389%**; invalid **3693/4096 = 90.1611%**. One-hot violations **0**; machine-conflict violations **3693**. Energy counts: `E=0: 403`, `E=1: 3693`. Best energy **0**; first valid sample at shot **10**. Wilson 95% valid-rate interval **[8.9640%, 10.7890%]**. `result.json` stores every ordered bitstring and full bitstring counts, permitting exact replay of all shots and first-hit statistics.

## E. Klasik karşılaştırma

The Task 29B independent oracle evaluates **4860** raw schedules and yields **24** feasible schedules; its backtracking control finds a witness in **5** nodes. The QUBO zero set exactly equals the oracle feasible set, and each sampled bitstring is checked by set membership. Uniform sampling draws one of each job's `[3,2,3,3]` choices with independent NumPy RNG seed `290105`: **4096** draws. Theoretical feasibility is **24/54 = 44.4444%**. Observed valid **1833/4096 = 44.7510%**; invalid and machine conflicts **2263/4096 = 55.2490%**; one-hot violations **0**. Energy counts: `E=0: 1833`, `E=1: 2263`. Best energy **0**; first valid sample at shot **2**. Wilson 95% valid-rate interval **[43.2338%, 46.2779%]**. Full ordered bitstrings and counts are in `result.json`.

## F. İstatistiksel değerlendirme

Predefined comparison is the difference in valid-shot rates, QAOA minus uniform. Observed difference **−34.9121 percentage points**; independent-sample Newcombe interval built from Wilson score bounds: **[−36.6719, −33.1220] percentage points** at 95%. The interval lies below zero: **NOT SUPPORTED**. This is a negative result for this frozen setting, not a technical failure or a general claim about QAOA.

## G. Kaynak tüketimi

**11 logical qubits**, **182 `u3` + 93 `cx` = 275 unitary gates**, plus 11 measurements and one barrier; compiled measured-circuit depth **73**. One quantum circuit and 4096 QAOA shots, plus 4096 classical draws: **8192** observations. The recorded local wall time for model setup, exhaustive validation, compilation, sampling, and analysis is in `result.json` (about **0.7 s**); process peak RSS is also recorded there. This timing is local telemetry, not a speed comparison. No target transpilation or hardware resource claim is made.

## H. Test sonuçları

`run.py` asserts all mathematical, initial-state, mixer, oracle, sample-count, and direct QASM2 round-trip conditions during execution. The focused Task 29D-R1 test is `test_roundtrip.py`; its new **2 passed** execution is in `r1_pytest.log` and `r1_evidence.json`. The older `replay.log` and `pytest.log` are historical Task 29D records from before R1; their hashes do not identify the repaired result, and their execution provenance is not independently established here. The recorded full MVP regression was **687 passed, 1 skipped, 20 warnings**; it was not rerun for R1.

## I. Açık riskler

The result is one fixture, threshold, p=1 angle pair, seed set, and ideal simulator. It does not measure robustness over parameter choices, noise, QPU behavior, speedup, or scheduling generality. The confidence interval treats two fixed-seed shot streams as independent samples from their respective sampling distributions. Compilation resources are for local `u3/cx` basis only. Stored OpenQASM2 needs the separately recorded global phase to reproduce the full state phase.

## J. Technical verdict

**PASS** for the bounded Task 29D technical acceptance criteria; see the assertions and recorded regression/replay logs. This is an experiment result pending independent review, not a canonical status change.

## K. Research outcome

**NOT SUPPORTED**: under the frozen parameters, QAOA's valid-sample rate is lower than the uniform one-hot control, with a 95% difference interval wholly below zero.

Reproduce from repo root: `python3 -m experiments.task29d.run > experiments/task29d/result.json`. This command overwrites the current evidence file; retain a copy if comparing a new run.

## Task 29D-R1 — OpenQASM2 evidence repair

The original `compiled_openqasm2` failed direct `qiskit.qasm2.loads` at its first `u(...)` gate: `u` is undefined by `qelib1.inc`. `run.py` now compiles the same circuit to the QASM2-defined `u3/cx` basis and immediately parses the exported text. It checks operation counts, depth, measurement mapping, and statevector equivalence after applying the global phase separately retained as `provenance.qasm2_omitted_global_phase_radians`. Direct round-trip maximum statevector error is **2.71×10⁻¹⁶**. The repaired `result.json` retained both methods' ordered 4096-shot arrays, counts, energies, intervals, and research outcome bit for bit; resource counts remain 182 one-qubit gates and 93 CX at depth 73. `r1_evidence.json` records old/new result hashes, QASM hash, test commands, versions, exit codes, and comparison results. `r1_pytest.log` is the focused new test output. No full regression was rerun and no canonical state was updated.
