# Task 29F — Deterministic XY-QAOA parameter landscape

Evidence class: `IDEAL_STATEVECTOR`. Status: **TECHNICAL ACCEPTED / CLOSED WITH DOCUMENTED PROTOCOL DEVIATION**; research outcome **IMPROVED — IN-SAMPLE ONLY**. The complete 256-row table is in `result.json`; code and read-only evidence tests are in this directory. Canonical closure: `../../reports/task29f_closure.md`.

## A. Başlangıç bütünlüğü

Historical preflight before closure: `main`, clean working tree, HEAD `2d8a15fe78df4b3b98491fb35387389c1edc4060`; `origin/main` was one commit behind. `sources/AGENTS.md`, `sources/PROJECT_STATE.md`, and `sources/workstreams/quantum-core/STATE.md` were read. At that time the repository's canonical state still named 29E as next. Tasks 29A–29D remained untouched. The later 29E/29F canonical closure is recorded separately in `../../sources/PROJECT_STATE.md`.

## B. 256 nokta doğrulaması

The fixed grid is `gamma=k*pi/8`, `beta=l*pi/8`, `k,l=0,...,15`, ordered by `(k,l)`. All 256 points completed with an ideal 2048-amplitude statevector. The model is the Task 29D base fixture, T=10, p=1: 11 qubits, `W3⊗W2⊗W3⊗W3`, the same cost energy, and the same ten ordered `RXX(beta)` then `RYY(beta)` edges. The oracle enumerated 4,860 raw schedules, found 24 feasible masks, and backtracking found a witness in 5 nodes. The 54 one-hot states contain 24 valid and 30 invalid states. All 2048 QUBO energies agree with the inherited Ising form within the stored numerical tolerance.

## C. En iyi parametreler

Selected `(k,l)=(5,15)`: **γ=5π/8**, **β=15π/8**, `P_F=0.9188235427441758`, expected energy `0.08117645725582577`. The selection rule is maximum `P_F`, with numerical ties within `1e-10` broken by smallest `(gamma,beta)`. `(11,1)` has `P_F=0.9188235427441731`, lower by `2.66e-15`, and is treated as the same mathematical peak for tie selection. No grid refinement or optimizer ran.

## D. Uniform baseline karşılaştırması

The theoretical uniform one-hot probability is `24/54 = 0.4444444444444444`. The selected ideal probability exceeds it by `0.47437909829973135` (47.44 percentage points). This is an in-sample distribution comparison on one fixture. For all 16 `beta=0` points, the largest baseline deviation was `5.55e-17`.

## E. Task 29D sabit açı sonucu ile karşılaştırma

Task 29D's retained **403/4096 = 0.098388671875** is an `IDEAL_SHOTS` observation at `(π/4,π/8)`. The selected 29F ideal probability is higher by `0.8204348708691758`. These differ in both angles and evidence class; the difference is descriptive, in-sample, and is not a statistical superiority or quantum advantage claim. Task 29D files were not modified.

## F. Bağımsız seçili nokta doğrulaması

One separate NumPy calculation used direct cost phases and explicit two-amplitude XY rotations at the selected point. It returned `P_F=0.9188235427441745`, differing by `1.22e-15`; energy, norm, and leakage also agree within `1e-10`. It did not evaluate other grid points.

## G. Matematiksel invariant kontrolleri

Maximum across 256 points: `|P_F+P_invalid-1|=2.44e-15`, `|E-(1-P_F)|=2.55e-15`, statevector norm error `1.33e-15`, one-hot leakage `9.76e-33`. The γ=0 control line is recorded separately in `result.json`: `P_F` ranges from `0.30596440627115074` at β=π/4 to `0.777368927062183` at β=3π/4. The ordered mixer changes the distribution even with zero cost angle, so this line is not generally uniform.

## H. Kaynak ve provenance

**R2 provenance correction.** The first attempt reportedly failed on its second grid point, `(k,l)=(0,1)`, because an incorrect assertion assumed the entire `gamma=0` line would remain uniform. Its raw log and partial result were not retained. The reported first-attempt count is **2**; the successful final run contains **256** grid evaluations. The reported historical total is **258**, against an allowed total of **256**. **PROTOCOL COMPLIANCE: DEVIATION CONFIRMED.** The first attempt's actual time and other resource use cannot be independently verified. Its two evaluations were not added to the final 256-row result table or used as separate selection candidates. The final grid, selected `(5,15)` parameters, and `result.json` remain unchanged. The historical limit has not been revised.

R2 adds a persistent SQLite budget ledger in `budget.py`, called immediately before each grid statevector evolution in `run.py`. Its initial historical count is 258, so a rerun of this campaign refuses the first new grid evaluation before QAOA computation. A reservation is committed before computation and remains spent if computation fails; a restart reads that count. If the ledger has not yet been created, it is seeded from the historical 258, never zero. This guard prevents future spending and does not repair the historical violation. No grid rerun was performed for R2. The R2 provenance and guard repair passed its focused checks; the historical 258/256 protocol verdict remains a deviation.

- Fixture file SHA-256: `aec7e3ea0af04f85cd95606e63b92a43a437a849176499ab29bbdf6a19b5c5da`; canonical fixture SHA-256: `34c1d9ac19e2f7faef9d9ea3c8b039fe765479ff66c23ddcced68545997c6ce9`.
- Fixture manifest SHA-256: `bd70ff57a0fc718db686a645e47a3465867275bd91854722eae1c4f5fb3f4462`; retained Task 29D result SHA-256: `7c3289499d293c51fd34ace0df5c5e2ef004bd743c5b2e2d5e8f16f9cc677bb2`.
- Python `3.10.12`, Qiskit `2.5.2`, Qiskit Aer `0.17.2`, NumPy `2.2.6`. Aer is version-recorded but this task used `qiskit.quantum_info.Statevector` and no Aer shot execution.
- The successful run retained 256 grid evaluations and one independent selected-point evaluation. The failed first run computed two grid points, making **258 total grid evaluations**, above the task limit of 256. There were zero shots and zero QPU or paid-service calls. Local successful-run wall time was `0.370655 s`; per-point times are in `result.json`. This is telemetry, not a speed claim.
- Commands and exit codes: `python3 -m experiments.task29f.run` first exited **1** because an overly strong γ=0 uniformity assertion failed on the second point; the assertion was removed and the full fixed-grid run exited **0**. `python3 -m pytest -q experiments/task29f/test_result.py` exited **0**, **3 passed**. `git diff --check` exited **0**. After the full run, the retained norm-squared values were converted offline by square root to report actual statevector norm; this did not evaluate any new points. Retained `result.json` SHA-256: `61365cee7fe21c1597246706da2c08cfe743ec4f80d257873c50870a700958bb`.

## I. Sınırlamalar

One base fixture and one threshold; ideal local simulation only. Grid selection and comparison are in-sample. No noise, hardware, new shots, confidence interval for the selected ideal probability, speedup, scaling, or general scheduling conclusion follows. The one-hot sector is preserved; machine-conflict feasibility is not.

## J. Technical verdict

The original audit verdict was **REWORK** because the initial failed run plus the successful full run exceeded the 256-evaluation cap by two. The retained grid, independent selected-point check, and numerical invariants passed. R2 documented the deviation and added a guard; canonical closure is **TECHNICAL ACCEPTED / CLOSED WITH DOCUMENTED PROTOCOL DEVIATION**, never full protocol compliance. No further grid execution was performed.

## K. Research outcome

**IMPROVED** for the selected ideal `P_F` relative to the stated theoretical uniform baseline and retained 29D shot rate on this same fixture. The comparison to 29D is descriptive because its evidence class and angles differ.
