# Task 29F — canonical parameter-landscape closure

Status: **TECHNICAL ACCEPTED / CLOSED WITH DOCUMENTED PROTOCOL DEVIATION**. Research outcome: **IMPROVED — IN-SAMPLE ONLY**. Evidence class: `IDEAL_STATEVECTOR`.

## Retained result

The unchanged `experiments/task29f/result.json` has SHA-256 `61365cee7fe21c1597246706da2c08cfe743ec4f80d257873c50870a700958bb`. For the `base` fixture, T=10, 11 qubits and p=1, it retains all **256 unique points** of the fixed 16×16 grid (`gamma=k*pi/8`, `beta=l*pi/8`, `k,l=0..15`). The stored maximum-P_F rule treats values within `1e-10` as ties and selects the smallest `(gamma,beta)`: `(k,l)=(5,15)`, **γ=5π/8**, **β=15π/8**, **P_F=0.9188235427441758**. The selected expected energy in the retained record is **0.08117645725582577** (`result.json:selected`); the closure brief's `0.0811764572558242` differs by `1.57e-15`, so the retained value is used without altering the result. The separate NumPy selected-point calculation gives P_F=`0.9188235427441745`, a difference of about `1.22e-15`.

The theoretical uniform one-hot baseline is **24/54**. Task 29D's frozen **403/4096** is an `IDEAL_SHOTS` observation at other angles. The improvement label describes only the selected in-sample ideal probability on this fixture; it is not a statistical superiority, robustness, speedup, QPU, or quantum-advantage claim. Provenance, per-point values and invariant maxima are retained in `experiments/task29f/result.json`; the model and method are in `experiments/task29f/run.py` and `experiments/task29f/README.md`.

## Protocol accounting and audit

**RESULT INTEGRITY: VALID. PROTOCOL COMPLIANCE: DEVIATION CONFIRMED.** The allowed total was **256** grid evaluations. The first failed attempt reportedly computed **2** points before an incorrect γ=0 uniformity assertion failed at `(0,1)`; its raw log and partial result were not retained, so its actual resource use cannot be independently verified. The successful final grid computed **256** points. The reported historical total is **258/256**. The first two evaluations were not appended to the final table or separately used to select its best point. This is a documented protocol exception, not full compliance or a retroactive change to the limit.

R2 added the persistent SQLite pre-evaluation guard in `experiments/task29f/budget.py`, wired into `experiments/task29f/run.py`. It starts from the historical 258, commits a reservation before computing, preserves a failed reservation across restart, and refuses another evaluation. It does not erase the historical deviation. The six focused Task 29F tests (`test_budget.py` and `test_result.py`) passed; they did not run a new grid. No Task 29D file, prior experiment, or canonical M1/M2 result changed.

Scope: local ideal statevector, one fixture and one threshold. The first attempt has no raw run log. No general scheduling, noise, hardware, shot-based selected-point, scaling, or quantum-advantage conclusion follows.
