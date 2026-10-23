# External instance benchmark

Solvers: exact_reference, classical_heuristic, quantum_local. Seed: `20261008`. Repeats: 3. Per run: 5.0s, per instance: 120.0s, address space: 768 MiB.

Platform: `Linux-6.8.0-138-generic-x86_64-with-glibc2.35`; Python `3.10.12`.

| Instance | SHA-256 | Tasks | Variables | Exact space | Feasible assignments | Solver | Success | Feasible runs | Objective | Gap to exact | Median solver s | Deterministic | Evidence class | Note |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|---|
| global_constraint | `1d76bf5312cd` | 3 | 6 | 8 | 3 | exact_reference | 100% | 3/3 | 2.0000 | — | 0.0001 | True | VALIDATED_PROVEN_OPTIMAL |  |
| global_constraint | `1d76bf5312cd` | 3 | 6 | 8 | 3 | classical_heuristic | 100% | 3/3 | 2.0000 | 0.0000 | 0.0003 | True | VALIDATED_FEASIBLE_HEURISTIC |  |
| global_constraint | `1d76bf5312cd` | 3 | 6 | 8 | 3 | quantum_local | 100% | 3/3 | 2.0000 | 0.0000 | 0.0160 | True | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |  |
| example_resource_allocation_01 | `2929ecd2b868` | 4 | 11 | 54 | 20 | exact_reference | 100% | 3/3 | 14.0000 | — | 0.0002 | True | VALIDATED_PROVEN_OPTIMAL |  |
| example_resource_allocation_01 | `2929ecd2b868` | 4 | 11 | 54 | 20 | classical_heuristic | 100% | 3/3 | 14.0000 | 0.0000 | 0.0005 | True | VALIDATED_FEASIBLE_HEURISTIC |  |
| example_resource_allocation_01 | `2929ecd2b868` | 4 | 11 | 54 | 20 | quantum_local | 100% | 3/3 | 24.0000 | 10.0000 | 0.0266 | True | VALIDATED_FEASIBLE_LOCAL_SIMULATOR |  |
| allocation-10-5-20261008 | `0f94fe9e54b9` | 10 | 20 | 1024 | 560 | exact_reference | 100% | 3/3 | 414.0000 | — | 0.0024 | True | VALIDATED_PROVEN_OPTIMAL |  |
| allocation-10-5-20261008 | `0f94fe9e54b9` | 10 | 20 | 1024 | 560 | classical_heuristic | 100% | 3/3 | 414.0000 | 0.0000 | 0.0007 | True | VALIDATED_FEASIBLE_HEURISTIC |  |
| allocation-10-5-20261008 | `0f94fe9e54b9` | 10 | 20 | 1024 | 560 | quantum_local | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | UNSUPPORTED: Problem requires 20 logical qubits/variables, exceeding quantum-local capability limit of 16 qubits. |
| allocation-25-10-20261008 | `62b9e902b895` | 25 | 50 | 33554432 | — | exact_reference | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | UNSUPPORTED: exact search bound 33554432 > 50000 |
| allocation-25-10-20261008 | `62b9e902b895` | 25 | 50 | 33554432 | — | classical_heuristic | 100% | 3/3 | 1120.0000 | — | 0.0029 | True | VALIDATED_FEASIBLE_HEURISTIC |  |
| allocation-25-10-20261008 | `62b9e902b895` | 25 | 50 | 33554432 | — | quantum_local | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | UNSUPPORTED: Problem requires 50 logical qubits/variables, exceeding quantum-local capability limit of 16 qubits. |
| allocation-50-20-20261008 | `b9b0706f98e0` | 50 | 100 | 1125899906842624 | — | exact_reference | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | UNSUPPORTED: exact search bound 1125899906842624 > 50000 |
| allocation-50-20-20261008 | `b9b0706f98e0` | 50 | 100 | 1125899906842624 | — | classical_heuristic | 100% | 3/3 | 2278.0000 | — | 0.0062 | True | VALIDATED_FEASIBLE_HEURISTIC |  |
| allocation-50-20-20261008 | `b9b0706f98e0` | 50 | 100 | 1125899906842624 | — | quantum_local | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | UNSUPPORTED: Problem requires 100 logical qubits/variables, exceeding quantum-local capability limit of 16 qubits. |
| allocation-infeasible-10-5-20261008 | `0d385a5957bf` | 10 | 10 | 1 | 0 | exact_reference | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | ERROR: SolverExecutionError: Solver 'exact_reference' failed: No feasible assignment found for problem 'allocation-infeasible-10-5-20261008'. |
| allocation-infeasible-10-5-20261008 | `0d385a5957bf` | 10 | 10 | 1 | 0 | classical_heuristic | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | ERROR: SolverExecutionError: Solver 'classical_heuristic' failed: Classical heuristic failed to find a feasible solution for problem 'allocation-infeasible-10-5 |
| allocation-infeasible-10-5-20261008 | `0d385a5957bf` | 10 | 10 | 1 | 0 | quantum_local | 0% | 0/3 | — | — | — | True | NO_VALID_SOLUTION | ERROR: SolutionValidationError: Candidate solution from solver 'quantum_local' failed independent validation: Assignment is incomplete. Missing tasks: ['T000',  |

Objectives and feasibility come from the worker's independent validator; only `SUCCESS` runs count as successes.
Gaps are reported only against an independently validated `PROVEN_OPTIMAL` exact objective.
Feasible assignments are counted by the validator only inside the exact enumeration bound.
quantum_local results are local simulator samples, not hardware runs or advantage claims.
