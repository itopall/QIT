"""Local quantum simulator execution and sampling pipeline for QIT Solver.

Architectural note (Issue #96 / #155 / #157):
QIT's ``quantum_local`` solver strictly caps logical qubits at ``DEFAULT_MAX_QUBITS = 16``
and executes depth-1 QAOA:
    |+>^{otimes n} -> exp(-i * gamma * H_total) -> prod_q R_x(2 * beta)_q -> measure
Importing ``qiskit`` / ``qiskit_aer`` inside an ``RLIMIT_AS``-bounded worker maps both
``libscipy_openblas64_`` (via ``qiskit._accelerate`` -> ``numpy``) and ``libopenblas``
(via ``qiskit_aer``), triggering OpenBLAS's C ELF constructor hang under low virtual
address ceilings (104-256 MiB) and >1.3 GiB ``VmSize`` reservation.

``execute_local_quantum_pipeline`` therefore computes the exact depth-1 QAOA statevector
(|psi> in C^{2^n}, n <= 16) in pure Python using the binary polynomial decomposition of
``H_total`` and an O(n * 2^n) fast butterfly transform for ``prod_q R_x(2 * beta)_q``,
followed by Born-rule measurement sampling via standard 64-bit Mersenne Twister
(``std::mt19937_64``). This matches Qiskit ``Statevector`` amplitudes/probabilities to
IEEE-754 machine epsilon (< 1e-15), reproduces ``AerSimulator(seed_simulator=seed)``
shot count dictionaries bit-for-bit, and loads zero NumPy/SciPy/OpenBLAS libraries.
``build_qaoa_circuit`` lazily imports Qiskit when an explicit ``QuantumCircuit`` object
is requested outside memory-constrained worker subprocesses.
"""

from __future__ import annotations

import bisect
import cmath
from dataclasses import dataclass
import math
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from qiskit import QuantumCircuit

from qit_solver.model import ResourceAllocationProblem
from qit_solver.quantum_decoding import decode_quantum_sample
from qit_solver.quantum_encoding import (
    QuantumEncoding,
    build_hamiltonian,
    encode_problem,
    evaluate_bitstring_energy,
)

from qit_solver.quantum_defaults import (  # noqa: F401 - re-exported
    DEFAULT_BETA,
    DEFAULT_GAMMA,
    DEFAULT_QUANTUM_BACKEND,
    DEFAULT_SEED,
    DEFAULT_SHOTS,
)

DEFAULT_QUANTUM_STRATEGY = "qaoa_p1"
DEFAULT_MAX_QUBITS = 16


def __getattr__(name: str) -> Any:
    if name == "QuantumCircuit":
        from qiskit import QuantumCircuit as _QuantumCircuit
        return _QuantumCircuit
    if name == "PauliEvolutionGate":
        from qiskit.circuit.library import PauliEvolutionGate as _PauliEvolutionGate
        return _PauliEvolutionGate
    if name == "AerSimulator":
        from qiskit_aer import AerSimulator as _AerSimulator
        return _AerSimulator
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class _MT19937_64:
    """Standard 64-bit Mersenne Twister matching C++11 ``std::mt19937_64`` in Qiskit Aer."""

    __slots__ = ("_mt", "_index")

    def __init__(self, seed: int) -> None:
        mt = [0] * 312
        mt[0] = int(seed) & 0xFFFFFFFFFFFFFFFF
        for i in range(1, 312):
            prev = mt[i - 1]
            mt[i] = (6364136223846793005 * (prev ^ (prev >> 62)) + i) & 0xFFFFFFFFFFFFFFFF
        self._mt = mt
        self._index = 312

    def _twist(self) -> None:
        mt = self._mt
        for i in range(312):
            x = (mt[i] & 0xFFFFFFFF80000000) | (mt[(i + 1) % 312] & 0x7FFFFFFF)
            x_a = x >> 1
            if x & 1:
                x_a ^= 0xB5026F5AA96619E9
            mt[i] = mt[(i + 156) % 312] ^ x_a
        self._index = 0

    def rand_double(self) -> float:
        if self._index >= 312:
            self._twist()
        x = self._mt[self._index]
        self._index += 1
        x ^= (x >> 29) & 0x5555555555555555
        x ^= (x << 17) & 0x71D67FFFEDA60000
        x ^= (x << 37) & 0xFFF7EEE000000000
        x ^= x >> 43
        return (x & 0xFFFFFFFFFFFFFFFF) / 18446744073709551616.0


def _qaoa_p1_probabilities(
    problem: ResourceAllocationProblem,
    encoding: QuantumEncoding,
    gamma: float,
    beta: float,
) -> List[float]:
    """Compute exact Born-rule probabilities for depth-1 QAOA on n <= 16 qubits without OpenBLAS."""
    n = encoding.num_logical_variables
    if n < 0 or n > DEFAULT_MAX_QUBITS:
        raise ValueError(
            f"Logical qubit count {n} exceeds local statevector limit {DEFAULT_MAX_QUBITS}"
        )
    dim = 1 << n
    lo_bits = min(n, 8)
    hi_bits = n - lo_bits
    lo_dim = 1 << lo_bits
    hi_dim = 1 << hi_bits

    cost_lo = [0.0] * lo_dim
    cost_hi = [0.0] * hi_dim
    for q, (t, opt) in enumerate(encoding.var_map):
        c = float(problem.get_cost(t, opt))
        if q < lo_bits:
            bit = 1 << q
            for x in range(lo_dim):
                if x & bit:
                    cost_lo[x] += c
        else:
            bit = 1 << (q - lo_bits)
            for x in range(hi_dim):
                if x & bit:
                    cost_hi[x] += c

    p_struct = float(encoding.p_struct)
    p_cap = float(encoding.p_cap)

    task_lo: List[List[int]] = []
    task_hi: List[List[int]] = []
    for t in problem.tasks:
        qs = [q for q, (tn, _) in enumerate(encoding.var_map) if tn == t]
        m_lo = sum(1 << q for q in qs if q < lo_bits)
        m_hi = sum(1 << (q - lo_bits) for q in qs if q >= lo_bits)
        task_lo.append([bin(x & m_lo).count("1") for x in range(lo_dim)])
        task_hi.append([bin(x & m_hi).count("1") for x in range(hi_dim)])

    res_lo: List[List[int]] = []
    res_hi: List[List[int]] = []
    res_cap_table: List[List[float]] = []
    for r in problem.resources:
        cap = problem.capacities[r]
        k = cap + 1
        qs = [q for q, (_, opt) in enumerate(encoding.var_map) if opt == r]
        if k <= len(qs):
            m_lo = sum(1 << q for q in qs if q < lo_bits)
            m_hi = sum(1 << (q - lo_bits) for q in qs if q >= lo_bits)
            res_lo.append([bin(x & m_lo).count("1") for x in range(lo_dim)])
            res_hi.append([bin(x & m_hi).count("1") for x in range(hi_dim)])
            res_cap_table.append([p_cap * math.comb(s, k) for s in range(len(qs) + 1)])

    base_lo = list(cost_lo)
    base_hi = list(cost_hi)
    span_tasks = []
    for ti in range(len(problem.tasks)):
        t_lo = task_lo[ti]
        t_hi = task_hi[ti]
        if max(t_hi) == 0:
            for x in range(lo_dim):
                s = t_lo[x]
                base_lo[x] += p_struct * (s - 1.0) * (s - 1.0)
        elif max(t_lo) == 0:
            for x in range(hi_dim):
                s = t_hi[x]
                base_hi[x] += p_struct * (s - 1.0) * (s - 1.0)
        else:
            span_tasks.append((t_lo, t_hi))

    span_res = []
    for ri in range(len(res_lo)):
        r_lo = res_lo[ri]
        r_hi = res_hi[ri]
        tbl = res_cap_table[ri]
        if max(r_hi) == 0:
            for x in range(lo_dim):
                base_lo[x] += tbl[r_lo[x]]
        elif max(r_lo) == 0:
            for x in range(hi_dim):
                base_hi[x] += tbl[r_hi[x]]
        else:
            span_res.append((r_lo, r_hi, tbl))

    norm = 1.0 / math.sqrt(dim)
    exp = cmath.exp
    minus_i_gamma = -1j * float(gamma)
    state = [0j] * dim
    idx = 0
    for x_hi in range(hi_dim):
        bh = base_hi[x_hi]
        for x_lo in range(lo_dim):
            e = bh + base_lo[x_lo]
            for t_lo, t_hi in span_tasks:
                s = t_lo[x_lo] + t_hi[x_hi]
                e += p_struct * (s - 1.0) * (s - 1.0)
            for r_lo, r_hi, tbl in span_res:
                e += tbl[r_lo[x_lo] + r_hi[x_hi]]
            state[idx] = norm * exp(minus_i_gamma * e)
            idx += 1

    cos_b = math.cos(float(beta))
    neg_i_sin_b = -1j * math.sin(float(beta))
    for q in range(n):
        step = 1 << q
        block = step << 1
        for base in range(0, dim, block):
            for i in range(base, base + step):
                j = i + step
                u = state[i]
                v = state[j]
                state[i] = cos_b * u + neg_i_sin_b * v
                state[j] = neg_i_sin_b * u + cos_b * v

    return [z.real * z.real + z.imag * z.imag for z in state]


@dataclass(frozen=True)
class QuantumSamplingResult:
    """Structured result of local quantum execution and sampling."""

    backend_type: str
    strategy_id: str
    shots: int
    seed: int
    distinct_states_count: int
    counts: Dict[str, int]
    selected_bitstring: str
    selected_sample_count: int
    selected_probability: float
    selected_energy: float
    is_structurally_valid: bool
    decoded_assignment: Optional[Dict[str, str]]
    solver_reported_objective: Optional[float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "backend_type": self.backend_type,
            "strategy_id": self.strategy_id,
            "shots": self.shots,
            "seed": self.seed,
            "distinct_states_count": self.distinct_states_count,
            "selected_bitstring": self.selected_bitstring,
            "selected_sample_count": self.selected_sample_count,
            "selected_probability": self.selected_probability,
            "selected_energy": self.selected_energy,
            "is_structurally_valid": self.is_structurally_valid,
            "decoded_assignment": dict(self.decoded_assignment) if self.decoded_assignment is not None else None,
            "solver_reported_objective": self.solver_reported_objective,
        }


def build_qaoa_circuit(
    encoding: QuantumEncoding,
    problem: ResourceAllocationProblem,
    gamma: float = DEFAULT_GAMMA,
    beta: float = DEFAULT_BETA,
) -> QuantumCircuit:
    """Construct depth-1 QAOA circuit: |+>^n -> e^{-i gamma H} -> e^{-i beta sum X} -> measure."""
    from qiskit import QuantumCircuit as _QuantumCircuit
    from qiskit.circuit.library import PauliEvolutionGate as _PauliEvolutionGate

    n = encoding.num_logical_variables
    H_total, _, _, _ = build_hamiltonian(problem, encoding)

    qc = _QuantumCircuit(n, n)
    # 1. Uniform superposition initial state
    qc.h(range(n))
    # 2. Problem / Cost unitary evolution
    qc.append(_PauliEvolutionGate(H_total, time=gamma), range(n))
    # 3. Transverse mixer unitary
    qc.rx(2.0 * beta, range(n))
    # 4. Measurement in computational basis
    qc.measure(range(n), range(n))
    return qc


def execute_local_quantum_pipeline(
    problem: ResourceAllocationProblem,
    encoding: Optional[QuantumEncoding] = None,
    shots: int = DEFAULT_SHOTS,
    seed: int = DEFAULT_SEED,
    gamma: float = DEFAULT_GAMMA,
    beta: float = DEFAULT_BETA,
    filter_valid: bool = True,
) -> QuantumSamplingResult:
    """Execute local quantum circuit simulation and return structured sampling outcome.

    Execution Flow:
    1. Problem -> QuantumEncoding.
    2. Exact depth-1 QAOA statevector simulation (|+>^n -> e^{-i gamma H_total} -> R_x(2 beta)^{otimes n}).
    3. Deterministic Born-rule measurement sampling with MT19937_64(seed).
    4. Collect measurement counts.
    5. Deterministically evaluate sampled bitstrings by energy and count.
       - If filter_valid=True: candidate selection prioritizes structurally valid samples
         with minimum energy (breaking ties by sample count then bitstring). If no valid
         sample was observed, selects the overall minimum energy sample.
       - If filter_valid=False: selects minimum energy sample across all observed states.
    6. Decode selected sample to canonical assignment without hidden repair.
    """
    if encoding is None:
        encoding = encode_problem(problem)

    n = encoding.num_logical_variables
    probs = _qaoa_p1_probabilities(problem, encoding, gamma=gamma, beta=beta)
    dim = len(probs)
    cdf = [0.0] * dim
    acc = 0.0
    for i, p in enumerate(probs):
        acc += p
        cdf[i] = acc

    rng = _MT19937_64(seed)
    bisect_right = bisect.bisect_right
    raw_idx_counts: Dict[int, int] = {}
    for _ in range(shots):
        u = rng.rand_double()
        chosen = bisect_right(cdf, u)
        if chosen >= dim:
            chosen = dim - 1
        raw_idx_counts[chosen] = raw_idx_counts.get(chosen, 0) + 1

    fmt = f"0{n}b"
    counts: Dict[str, int] = {
        format(idx_k, fmt): raw_idx_counts[idx_k] for idx_k in sorted(raw_idx_counts.keys())
    }
    distinct_states = len(counts)

    # Score each observed bitstring: (energy, -count, bitstring)
    scored_all: List[Tuple[float, int, str, Optional[Dict[str, str]]]] = []
    scored_valid: List[Tuple[float, int, str, Optional[Dict[str, str]]]] = []

    for b, cnt in counts.items():
        energy = evaluate_bitstring_energy(b, problem, encoding)
        decoded = decode_quantum_sample(b, problem, encoding)
        item = (energy, -cnt, b, decoded)
        scored_all.append(item)
        if decoded is not None:
            scored_valid.append(item)

    scored_all.sort()
    scored_valid.sort()

    if filter_valid and scored_valid:
        selected_tuple = scored_valid[0]
    elif scored_all:
        selected_tuple = scored_all[0]
    else:
        raise RuntimeError("Quantum simulator produced zero sample outcomes.")

    selected_energy, neg_cnt, selected_b, decoded_assignment = selected_tuple
    selected_cnt = -neg_cnt
    selected_prob = float(selected_cnt) / float(shots)
    is_valid = (decoded_assignment is not None)

    # Compute solver-reported objective if decoded assignment is valid
    solver_reported_objective: Optional[float] = None
    if is_valid and decoded_assignment is not None:
        solver_reported_objective = sum(
            problem.get_cost(t, opt) for t, opt in decoded_assignment.items()
        )

    return QuantumSamplingResult(
        backend_type=DEFAULT_QUANTUM_BACKEND,
        strategy_id=DEFAULT_QUANTUM_STRATEGY,
        shots=shots,
        seed=seed,
        distinct_states_count=distinct_states,
        counts=counts,
        selected_bitstring=selected_b,
        selected_sample_count=selected_cnt,
        selected_probability=selected_prob,
        selected_energy=selected_energy,
        is_structurally_valid=is_valid,
        decoded_assignment=decoded_assignment,
        solver_reported_objective=solver_reported_objective,
    )
