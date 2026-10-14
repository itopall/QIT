# Task 29C — QUBO/Ising and QAOA resource feasibility assessment

Status: **ACCEPTED / CLOSED** at the Task 29C/29D canonical closure. This is an analytical assessment derived from the accepted Task 29B model and retained Task 29D ideal circuit. It is not a separate Task 29C hardware or noise experiment.

## QUBO to Ising

Task 29B defines `E(x)=C+Σ a_i x_i+Σ b_ij x_i x_j`, where `C=|J|`, `a_i=-1`, a same-job pair has `b_ij=2`, and a conflicting different-job machine pair has `b_ij=1` (`../experiments/task29b/offline.py`, `build`). Substituting `x_i=(1-Z_i)/2` gives

- `offset=C+Σ_i a_i/2+Σ_(i,j) b_ij/4`,
- `h_i=-a_i/2-Σ_(j:(i,j)) b_ij/4`,
- `J_ij=b_ij/4`.

The offset is required for absolute energy equivalence and contributes the cost circuit's global phase. The Task 29D `base`, T=10 coefficients give 11 variables, 14 pairs, offset 4.5, and exact agreement on all 2048 binary states (`../experiments/task29d/result.json`, `encoding` and `validation`). This finite check supports that case; it does not establish hardware behavior.

## Mixer choices and constraint scope

| Choice | Analytical property | Boundary |
|---|---|---|
| Transverse-field X | Simple single-qubit rotations and connectivity | Leaves each job's one-hot sector; penalties must handle these violations. Not used in Task 29D. |
| Job-wise XY ring | `XX+YY` swaps an excitation within a job; each ring edge preserves that job's Hamming weight. W-product preparation starts in the one-hot sector. | Does not preserve machine non-overlap. Task 29D verifies all 54 one-hot basis states and measures machine-infeasible transitions. |
| Mixer restricted to feasible schedules | Could preserve both one-hot and machine feasibility by construction. | Requires an additional instance-dependent feasible-state graph and controlled implementation; no such circuit or resource measurement exists here. |

Task 29D fixes the XY ring with 10 ordered edges for group sizes 3, 2, 3, 3. The `base`, T=10 one-hot space has 54 assignments and the independent Task 29B oracle finds 24 feasible schedules. A high one-hot retention rate therefore does not imply a high valid-schedule rate (`../experiments/task29d/result.json`, `validation`).

## Resource bounds and evidence classes

The 12 accepted Task 29B fixture/threshold cases span **5–21 logical variables** and **3–85 nonzero quadratic terms** (`../experiments/task29b/results.json`, `runs`). A full complex128 statevector alone needs `16·2^n` bytes: **32 KiB at n=11** and **32 MiB at n=21**, before simulator and circuit overhead. The direct cost decomposition uses one RZ per nonzero field and one `CX–RZ–CX` per quadratic term; at the largest recorded 85-pair model this implies **170 cost-stage CX gates before any compilation or cancellation**, excluding W preparation, mixer, measurements, and routing. These are analytic logical counts, not physical target resources or runtime predictions.

The one implemented Task 29D circuit is local ideal evidence: 11 logical qubits, 182 `u3`, 93 CX, and measured depth 73 in the local `u3/cx` basis (`../experiments/task29d/result.json`, `resources`). These numbers are neither target-transpiled resources nor QPU measurements. No Task 29C physical transpilation, noise-model simulation, or QPU run was performed. No speedup or quantum-advantage conclusion follows from this assessment.

Next gate: **Task 29D** was the first fixed-parameter ideal experiment and is separately closed in `task29d_closure.md`; **Task 29E** is NEXT only.
