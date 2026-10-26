# DEC-0027 — Canonical Scaling Benchmark Evidence Review and M3 Handoff

- **Status:** `ACCEPTED / CANONICAL_EVIDENCE_RECORDED`
- **Date:** 2026-10-26 (TASK_OPT_11 review of TASK_OPT_10 scaling benchmark)
- **Scope:** Review, verification, metric recalculation, and formal handoff of the six-solver resource-allocation scaling benchmark across five sealed evaluation instances.
- **Repository Base:** `ebc69aee860d9877dcd360ab80406d38dede2b51`
- **Related Documents:**
  - Benchmark Reports: [`reports/task_opt_10/scaling_benchmark.json`](../../reports/task_opt_10/scaling_benchmark.json), [`reports/task_opt_10/scaling_benchmark.md`](../../reports/task_opt_10/scaling_benchmark.md)
  - Preceding Decisions: [`DEC-0021-m2-milestone-closure.md`](DEC-0021-m2-milestone-closure.md), [`DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md`](DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md)
  - Workstream State: [`sources/workstreams/benchmark/STATE.md`](../workstreams/benchmark/STATE.md)
  - Canonical Project State: [`sources/PROJECT_STATE.md`](../PROJECT_STATE.md)

---

## 1. Evidence Verification & Integrity Audit

A comprehensive programmatic audit of [`reports/task_opt_10/scaling_benchmark.json`](../../reports/task_opt_10/scaling_benchmark.json) was conducted during TASK_OPT_11:

1. **Trial Record Count:** Exactly 150 individual solver trial records ($5\text{ slots} \times 6\text{ solvers} \times 5\text{ repeats} = 150$). Zero missing, duplicated, or corrupted trials.
2. **Sealed Instance Verification:** 5 sealed evaluation slots from `sources/QIT_M2_INSTANCES.json` were used:
   - `SLOT-EVAL-N3-LOW-01` ($N=3$, 12 qubits, low pressure; exact optimum 17; SHA-256 `251666c65567d53cae4abe3531685e37347573ebf7b64b08967410f46564d67d`, MATCH)
   - `SLOT-EVAL-N3-MED-01` ($N=3$, 12 qubits, medium pressure; exact optimum 5; SHA-256 `3f8c3b0d441b729a614598fdc7e2dfea23ae36e3c56a1378070b9d85209ca67f`, MATCH)
   - `SLOT-EVAL-N4-LOW-01` ($N=4$, 16 qubits, low pressure; exact optimum 6; SHA-256 `a5cddca29ee009b365d28754b94d038b221f53a570390e2c7b74bb62d5152ae9`, MATCH)
   - `SLOT-EVAL-N4-MED-01` ($N=4$, 16 qubits, medium pressure; exact optimum 11; SHA-256 `b4f5fdf378da784556fe19f363d650721ffedec04772485e4ded4d734e2511fd`, MATCH)
   - `SLOT-EVAL-N4-HIGH-01` ($N=4$, 16 qubits, high pressure; exact optimum 24; SHA-256 `2fc7e349577be1a501ccc69754acd7288c2697507478fc42ef7c214fec664727`, MATCH)
3. **Solver Modes:** Exactly 6 solver modes evaluated: `exact_reference`, `classical_heuristic`, `quantum_raw`, `quantum_repaired`, `random_raw`, `random_repaired`.
4. **Sample Budget Parity:** Exact budget equality verified across all 100 stochastic trials (`actual_total_shots == 1024`, `requested_total_shots == 1024`, `budget_match_status == "MATCH"`). QAOA parameter search distributed 256 shots over 4 configurations ($4 \times 256 = 1024$). Random search drew 1024 Bernoulli(0.5) bitstrings ($1 \times 1024 = 1024$).
5. **Independent Validation:** 150/150 trials verified with `validator_status == "VALID"` and `feasible == True` via independent allocation validator.
6. **Optimality Gaps:** 150/150 optimality gap calculations verified strictly against certified `exact_reference` ground truth.
7. **Provenance Tracking:** Provenance was preserved without conflation:
   - `quantum_raw`: 25/25 `RAW_QUANTUM_FEASIBLE`
   - `quantum_repaired`: 23/25 `CLASSICAL_REPAIRED`, 2/25 `RAW_QUANTUM_FEASIBLE` (native optimal hit)
   - `random_raw`: 25/25 `RAW_RANDOM_FEASIBLE`
   - `random_repaired`: 23/25 `RANDOM_REPAIRED`, 2/25 `RAW_RANDOM_FEASIBLE` (native optimal hit)
   - Repaired bitstrings are classified as classical projections and never credited as raw quantum successes.
8. **Summary Recalculation:** All 30 summary lines in `reports/task_opt_10/scaling_benchmark.json` and the markdown table in `scaling_benchmark.md` were independently recomputed from raw trial records. Discrepancies: **0**.

---

## 2. Empirical Observations vs. Causal Attribution

A critical scientific distinction is maintained between direct empirical measurements and their causal interpretation:

### Observed Empirical Results
- **Feasible Density Degradation:** As logical variables increase from 12 ($N=3$) to 16 ($N=4$), native feasible sampling density collapses: from ~1.1% to 0.1%–0.2% in both QAOA and uniform Bernoulli sampling.
- **Parity with Random Baseline:** On `SLOT-EVAL-N4-HIGH-01`, raw random Bernoulli sampling yielded a higher raw feasible sample rate ($0.2\%$, 1.6 feasible shots/1024) than $p=1$ QAOA parameter search ($0.1\%$, 1.0 feasible shots/1024).
- **Exact Optimality under Repair:** Both `quantum_repaired` and `random_repaired` attained 100% feasibility and a 0.0000 median optimality gap (100% exact optimum hit rate) across all 5 evaluation instances.
- **Classical Heuristic Dominance:** `classical_heuristic` achieved 100% feasibility and 0.0% optimality gap across all 5 evaluation instances in $\sim 0.0021\text{ s}$ per instance.

### Causal Attribution
- **Optimization Attribution:** Because uniform Bernoulli noise passed through the minimum-distance repair operator (`random_repaired`) finds the exact global optimum with identical 100% fidelity and zero optimality gap, **the solution discovery is causally driven by the classical repair search**, not by quantum state preparation or interference.
- **No Quantum Advantage:** $p=1$ QAOA parameter search fails to demonstrate superiority over classical uniform sampling or deterministic heuristics in feasibility concentration, solution quality, or runtime efficiency.
- **Scope of Validity:** These results are bounded to noiseless local statevector simulation at $N \le 4$ (12–16 qubits) and do not support claims of hardware-level quantum advantage or asymptotic scaling.

---

## 3. Computational and Runtime Comparison

| Solver Category | Typical Runtime per Instance | Computational Characteristic |
| :--- | :--- | :--- |
| `exact_reference` | $\approx 0.0020\text{ s}$ | Exhaustive branch-and-bound verification ($\le 16$ variables). |
| `classical_heuristic` | $\approx 0.0021\text{ s}$ | Deterministic greedy allocation; $\approx 65\times$ faster than raw QAOA, $\approx 120\times$ faster than repaired QAOA. |
| `random_raw` | $\approx 0.011\text{ s}$ | Fast pseudo-random Bernoulli sampling ($1024$ bitstrings in $\approx 0.007\text{ s}$). |
| `random_repaired` | $\approx 0.082\text{ s} - 0.142\text{ s}$ | Bernoulli sampling + classical branch-and-bound feasibility repair ($1000$ node budget). |
| `quantum_raw` | $\approx 0.066\text{ s} - 0.143\text{ s}$ | Local Qiskit Aer statevector simulation ($4 \times 256 = 1024$ shots). |
| `quantum_repaired` | $\approx 0.133\text{ s} - 0.264\text{ s}$ | Local Aer simulation + classical branch-and-bound feasibility repair. |

---

## 4. Reproducibility Configuration

- Platform: Linux x86_64 (`Linux-6.8.0-138-generic-x86_64-with-glibc2.35`), Python `3.10.12`
- Seed Strategy: Base seed `20261001` with per-repeat offset `base_seed + repeat_idx`
- Sample Budget: Exactly 1024 shots per stochastic solver run
- QAOA Configuration: $p=1$, `parameter_search` across 4 grid points, 256 shots/point
- Classical Repair Budget: Maximum 1000 search nodes per candidate repair
- Safety Bounds: Subprocess timeout 30s, memory limit 768 MB

---

## 5. Next Scaling Milestone Recommendation

Future research should pivot to practical combinatorial resource-allocation scalability:

1. **Scale Horizons:** Scale instances to $N \in \{10, 25, 50, 100\}$ tasks ($40$ to $400$ assignment variables).
2. **Solver Suite:** Evaluate strong classical baselines:
   - Exact solvers (CP-SAT / MIP) where computationally practical.
   - Deterministic and randomized classical heuristics (Greedy, Large Neighborhood Search, Tabu / Local Search).
3. **Core Metrics:** Solution quality (optimality gap to certified lower bounds), feasibility rate, wall-clock time, and peak memory consumption.
4. **Quantum Separation:** Quantum algorithmic experiments should be maintained in a separate, isolated exploratory research track, without raising local simulator limits beyond verified boundaries ($16$ qubits) on production systems.

---

## 6. Verdict and Handoff

The evidence from TASK_OPT_10 is verified as **CONSISTENT, REPRODUCIBLE, AND METHODOLOGICALLY RIGOROUS**. Milestone 3 optimization review is complete and accepted.
