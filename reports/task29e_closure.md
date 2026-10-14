# Task 29E — QAOA failure diagnosis and landscape rationale

Status: **ACCEPTED / CLOSED**. This is a bounded analytical assessment of the existing `base`, T=10 encoding and Task 29D's frozen result. It adds no QAOA run, shot, noise, or QPU measurement.

## Discrete structure

Task 29B's unchanged QUBO and Task 29D's job groups give four one-hot choices of sizes `(3,2,3,3)`, hence **54 one-hot states**. Directly enumerating those masks with `experiments/task29b/offline.py:build,energy` gives **24 valid** at E=0 and **30 invalid** at E=1. This reproduces the counts in `experiments/task29f/result.json:model` and the Task 29D oracle result.

Use the existing ordered job-wise XY ring edges from `experiments/task29f/run.py:edges_for`. Connect two one-hot masks when one occupied bit moves along one such edge within its job. The resulting undirected transition graph has **54 vertices, 189 edges, one connected component of size 54**. The subgraph induced by the 24 valid masks has **60 edges and one connected component of size 24**. These are discrete graph calculations from the frozen model, not measurements of QAOA amplitudes. The mixer preserves the one-hot sector but can reach machine-conflict-invalid states; graph connectivity alone does not predict their probability.

## Diagnosis and decision

Task 29D's fixed `(γ,β)=(π/4,π/8)` ideal-shot valid rate was **403/4096**, below its uniform one-hot observation **1833/4096** and the theoretical valid fraction **24/54** (`reports/task29d_closure.md`). The E=0 and E=1 split and connected mixer graph show that feasible states exist and are not isolated in the transition graph. They do **not** identify one certain cause of the low fixed-angle result. Angle choice, phase interference, and the ordered mixer require a parameter-dependent calculation to distinguish their effects. This analytical finding justified the separately recorded, fixed-grid Task 29F ideal-statevector landscape; it did not itself evaluate that landscape.

Scope: one fixture, one threshold and the inherited encoding. No claim of general scheduling performance, noise robustness, QPU behavior, speedup, or quantum advantage.
