# Task 19 benchmark

Seed: `20261008`. Repeats: 3. Per run: 2.0s, total: 90.0s, address space: 768 MiB.

Platform: `Linux-6.8.0-138-generic-x86_64-with-glibc2.35`; Python `3.10.12`.

worker solver plus independent validation; process_wall includes startup; ru_maxrss is process peak; timed out CPU/memory unavailable

| Dataset | Solver | Success | Median solver s | Worst solver s | Worst process s | Peak MiB | Timeout | Unsupported | Deterministic | Objective | Exact gap |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| allocation-10-5-20261008 | exact_reference | 100% | 0.0025 | 0.0026 | 0.3212 | 88.8477 | 0 | 0 | True | 414.0000 | — |
| allocation-10-5-20261008 | classical_heuristic | 100% | 0.0007 | 0.0007 | 0.3442 | 88.7969 | 0 | 0 | True | 414.0000 | 0.0000 |
| scheduling-10-3-20261008 | exact_reference | 0% | — | — | — | — | 0 | 3 | True | — | — |
| scheduling-10-3-20261008 | classical_heuristic | 100% | 0.0015 | 0.0015 | 0.3193 | 89.1797 | 0 | 0 | True | 29.0000 | — |
| allocation-25-10-20261008 | exact_reference | 0% | — | — | — | — | 0 | 3 | True | — | — |
| allocation-25-10-20261008 | classical_heuristic | 100% | 0.0029 | 0.0030 | 0.3340 | 88.6914 | 0 | 0 | True | 1120.0000 | — |
| scheduling-25-5-20261008 | exact_reference | 0% | — | — | — | — | 0 | 3 | True | — | — |
| scheduling-25-5-20261008 | classical_heuristic | 100% | 0.0016 | 0.0016 | 0.3233 | 89.0273 | 0 | 0 | True | 59.0000 | — |
| allocation-50-20-20261008 | exact_reference | 0% | — | — | — | — | 0 | 3 | True | — | — |
| allocation-50-20-20261008 | classical_heuristic | 100% | 0.0062 | 0.0062 | 0.3295 | 88.9805 | 0 | 0 | True | 2278.0000 | — |
| scheduling-50-10-20261008 | exact_reference | 0% | — | — | — | — | 0 | 3 | True | — | — |
| scheduling-50-10-20261008 | classical_heuristic | 100% | 0.0019 | 0.0020 | 0.3258 | 88.9688 | 0 | 0 | True | 61.0000 | — |
| allocation-100-30-20261008 | exact_reference | 0% | — | — | — | — | 0 | 3 | True | — | — |
| allocation-100-30-20261008 | classical_heuristic | 100% | 0.0276 | 0.0280 | 0.3470 | 89.1758 | 0 | 0 | True | 3850.0000 | — |
| scheduling-100-15-20261008 | exact_reference | 0% | — | — | — | — | 0 | 3 | True | — | — |
| scheduling-100-15-20261008 | classical_heuristic | 100% | 0.0024 | 0.0024 | 0.3253 | 88.9492 | 0 | 0 | True | 79.0000 | — |
| allocation-infeasible-10-5-20261008 | exact_reference | 0% | — | 0.0001 | 0.3162 | 89.0000 | 0 | 0 | True | — | — |
| allocation-infeasible-10-5-20261008 | classical_heuristic | 0% | — | 0.0003 | 0.3200 | 88.9766 | 0 | 0 | True | — | — |

Scheduling is always feasible for valid finite positive durations and nonempty eligibility; no invalid input is labeled infeasible.
Exact gaps are shown only where exact completed with an independently validated OPTIMAL result.
Quantum is excluded from default runs. All target Scheduling instances lack a quantum adapter; all target allocation instances exceed the 16-variable local limit. The infeasible allocation fixture is capability-eligible but was not run because it is a separate negative-control dataset.
