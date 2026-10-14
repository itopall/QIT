# Task 29D — canonical closure

Status: **TECHNICAL ACCEPTED / CLOSED**. Research outcome: **NOT SUPPORTED**. Closure basis is the bounded ideal-shot experiment in `../experiments/task29d/`, its independent final audit, and the OpenQASM2 R1 repair. Task 29A and Task 29B remain closed; no canonical claim is made about hardware or quantum advantage.

## Frozen experiment and mathematical checks

- Fixture `base`, makespan threshold T=10; 11 logical qubits; p=1; W3 ⊗ W2 ⊗ W3 ⊗ W3 initial state; job-wise XY ring; γ=π/4; β=π/8. No parameter optimization.
- Task 29B QUBO to Ising: **2048/2048** basis-state energies equivalent. W state normalized and XY mixer preserves **54/54** one-hot basis states. Independent scheduling oracle evaluates 4860 raw schedules and identifies 24 feasible states. Machine conflicts are not preserved by the mixer. Evidence: `../experiments/task29d/result.json` (`encoding`, `validation`), `../experiments/task29d/run.py`.
- Ideal local Aer 0.17.2 with Qiskit 2.5.2 only. No noise model, physical target transpilation or QPU execution. Evidence: `../experiments/task29d/result.json` (`provenance`, `resources`).

## Shot results and research decision

| Method | Valid / total | Invalid | One-hot violations | Machine-conflict violations | First valid shot |
|---|---:|---:|---:|---:|---:|
| QAOA | **403/4096** | 3693 | 0 | 3693 | 10 |
| Uniform one-hot | **1833/4096** | 2263 | 0 | 2263 | 2 |

Each QAOA invalid sample has energy 1. The theoretical uniform valid fraction is 24/54. The QAOA-minus-uniform valid-rate difference is **−0.34912109375**; the 95% Newcombe–Wilson interval is **[−0.3667193452, −0.3312202951]**. This frozen experiment therefore **does not support superiority** over uniform one-hot sampling. The negative research result is compatible with technical acceptance. Full ordered bitstrings, counts, energy distributions, Wilson intervals, and comparison are preserved in `../experiments/task29d/result.json` (`qaoa`, `uniform`, `comparison`).

## R1 circuit evidence and provenance

The initial OpenQASM2 export used undefined `u` gate names. R1 changed only the Task 29D export basis to defined `u3/cx`, added direct `qiskit.qasm2.loads` round-trip checks, and separately retained the omitted global phase. Imported and compiled states agree within **2.71×10⁻¹⁶** after applying that phase; operation counts, depth, and measurement map agree. The compiled logical circuit has 182 `u3`, 93 CX, 11 measurements, and measured depth 73. The same-seed 4096 QAOA shot sequence replays exactly, and both methods' 4096 ordered outputs match the pre-repair result bit for bit. Evidence: `../experiments/task29d/r1_evidence.json`, `../experiments/task29d/test_roundtrip.py`, `../experiments/task29d/r1_pytest.log` (**2/2 PASS**).

The retained `../experiments/task29d/pytest.log` reports **687 passed, 1 skipped** for a historical full regression. Its independent execution provenance is not established by the log alone; no full regression was rerun in R1. The historical `replay.log` hashes refer to the pre-repair result; R1 old/new hashes and exact ordered-shot comparisons are separately in `r1_evidence.json`.

Acceptance scope is the stated base fixture, T=10, frozen angles and seeds, and local ideal simulation. It does not establish robustness across parameters, QPU performance, noise tolerance, scheduling generality, speedup, or quantum advantage. **Task 29E — QAOA Failure Diagnosis & Parameter Landscape Assessment is NEXT only.**
