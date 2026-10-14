"""Task 29D: one frozen, local ideal gate-level XY-QAOA experiment."""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import platform
import resource
import subprocess
import time
from collections import Counter
from pathlib import Path

import numpy as np
import qiskit
import qiskit_aer
from qiskit import QuantumCircuit, transpile
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator

from experiments.task29b.offline import FIXTURES, build, controls, energy, oracle


ROOT = Path(__file__).resolve().parents[2]
HEAD = "4b04ffa3dc87b541837a79d2bde4d7213fb3747d"
SHOTS = 4096
GAMMA = math.pi / 4
BETA = math.pi / 8
QAOA_SEED = 290104
UNIFORM_SEED = 290105
TRANSPILE_SEED = 290106


def groups(model):
    return [tuple(i for i, row in enumerate(model["variables"]) if row[0] == job)
            for job in ("J1", "J2", "J3", "J4")]


def onehot(mask, group_indices):
    return all(sum((mask >> i) & 1 for i in group) == 1 for group in group_indices)


def ising(model):
    """E(x)=offset+sum(h_i Z_i)+sum(J_ij Z_i Z_j), x_i=(1-Z_i)/2."""
    h = [-a / 2 for a in model["linear"]]
    offset = model["constant"] + sum(model["linear"]) / 2
    couplings = {}
    for (i, j), b in model["quadratic"].items():
        offset += b / 4
        h[i] -= b / 4
        h[j] -= b / 4
        couplings[(i, j)] = b / 4
    return offset, h, couplings


def ising_energy(mask, offset, h, couplings):
    z = [1 - 2 * ((mask >> i) & 1) for i in range(len(h))]
    return offset + sum(v * z[i] for i, v in enumerate(h)) + sum(
        v * z[i] * z[j] for (i, j), v in couplings.items())


def w_state(circuit, group):
    """Real positive W_n from open-controlled RY and a final open-controlled X."""
    n = len(group)
    for position, qubit in enumerate(group[:-1]):
        angle = 2 * math.asin(1 / math.sqrt(n - position))
        if position == 0:
            circuit.ry(angle, qubit)
        else:
            for previous in group[:position]:
                circuit.x(previous)
            circuit.append(qiskit.circuit.library.RYGate(angle).control(position),
                           [*group[:position], qubit])
            for previous in group[:position]:
                circuit.x(previous)
    for previous in group[:-1]:
        circuit.x(previous)
    circuit.mcx(list(group[:-1]), group[-1])
    for previous in group[:-1]:
        circuit.x(previous)


def mixer(circuit, group_indices):
    """Ordered ring edges; each edge exp[-i beta(XX+YY)/2]."""
    edges = []
    for group in group_indices:
        pairs = [(group[k], group[(k + 1) % len(group)])
                 for k in range(len(group) if len(group) > 2 else 1)]
        for i, j in pairs:
            circuit.rxx(BETA, i, j)
            circuit.ryy(BETA, i, j)
            edges.append((i, j))
    return edges


def circuits(model):
    n = len(model["variables"])
    group_indices = groups(model)
    offset, h, couplings = ising(model)
    initial = QuantumCircuit(n)
    for group in group_indices:
        w_state(initial, group)
    mix = QuantumCircuit(n)
    edges = mixer(mix, group_indices)
    circuit = initial.copy()
    # exp(-i gamma E): RZ(2 gamma h), CX-RZ(2 gamma J)-CX, global phase.
    circuit.global_phase -= GAMMA * offset
    for i, value in enumerate(h):
        if value:
            circuit.rz(2 * GAMMA * value, i)
    for (i, j), value in sorted(couplings.items()):
        circuit.cx(i, j)
        circuit.rz(2 * GAMMA * value, j)
        circuit.cx(i, j)
    after_cost = circuit.copy()
    circuit.compose(mix, inplace=True)
    measured = circuit.copy()
    measured.measure_all()
    return initial, after_cost, mix, measured, edges, (offset, h, couplings)


def wilson(successes, n):
    z = 1.959963984540054
    p = successes / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    radius = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return [center - radius, center + radius]


def summarize(sequence, model, feasible, group_indices):
    counts = Counter(sequence)
    assert sum(counts.values()) == SHOTS
    valid = sum(count for mask, count in counts.items() if mask in feasible)
    onehot_bad = sum(count for mask, count in counts.items()
                     if not onehot(mask, group_indices))
    conflicts = [(i, j) for (i, j), b in model["quadratic"].items()
                 if model["variables"][i][0] != model["variables"][j][0] and b == 1]
    machine_bad = sum(count for mask, count in counts.items()
                      if any((mask >> i) & 1 and (mask >> j) & 1 for i, j in conflicts))
    distribution = Counter()
    for mask, count in counts.items():
        distribution[energy(model, mask)] += count
    first = next((i + 1 for i, mask in enumerate(sequence) if mask in feasible), None)
    return {
        "counts": {format(mask, "011b"): count for mask, count in sorted(counts.items())},
        "ordered_bitstrings": [format(mask, "011b") for mask in sequence],
        "valid": valid, "invalid": SHOTS - valid,
        "onehot_violations": onehot_bad, "machine_conflict_violations": machine_bad,
        "rates": {"valid": valid / SHOTS, "invalid": (SHOTS - valid) / SHOTS,
                  "onehot_violation": onehot_bad / SHOTS,
                  "machine_conflict_violation": machine_bad / SHOTS},
        "energy_distribution": {str(k): v for k, v in sorted(distribution.items())},
        "best_energy": min(distribution), "first_valid_shot": first,
        "valid_wilson_95": wilson(valid, SHOTS),
    }


def run():
    start = time.perf_counter()
    actual_head = subprocess.check_output(["git", "rev-parse", "HEAD"],
                                          cwd=ROOT, text=True).strip()
    assert actual_head == HEAD, "Task 29D frozen starting HEAD changed"
    fixture_path = FIXTURES / "base" / "canonical.json"
    raw = fixture_path.read_bytes()
    manifest = json.loads((FIXTURES / "sha256.json").read_text())
    assert hashlib.sha256(raw).hexdigest() == manifest["base"]["files"]["canonical.json"]
    problem = json.loads(raw)
    model = build(problem, 10)
    n = len(model["variables"])
    group_indices = groups(model)
    assert n == 11 and [len(g) for g in group_indices] == [3, 2, 3, 3]
    independent = oracle(problem, 10, model["variables"])
    control = controls(problem, 10, model["variables"])
    feasible = independent["feasible_masks"]
    assert len(feasible) == 24 and independent["feasible"] == 24
    assert control["backtracking_feasible"]
    initial, after_cost, mix, circuit, edges, (offset, h, couplings) = circuits(model)
    deviations = [abs(energy(model, mask) - ising_energy(mask, offset, h, couplings))
                  for mask in range(1 << n)]
    assert max(deviations) < 1e-12
    initial_vector = Statevector.from_instruction(initial).data
    initial_norm = float(np.vdot(initial_vector, initial_vector).real)
    expected = {sum(1 << i for i in choice) for choice in itertools.product(*group_indices)}
    assert len(expected) == 54 and abs(initial_norm - 1) < 1e-12
    assert all(abs(abs(initial_vector[k]) ** 2 - 1 / 54) < 1e-12 for k in expected)
    assert all(abs(initial_vector[k] - 1 / math.sqrt(54)) < 1e-12 for k in expected)
    assert sum(abs(initial_vector[k]) ** 2 for k in range(1 << n) if k not in expected) < 1e-12
    cost_vector = Statevector.from_instruction(after_cost).data
    cost_error = max(abs(cost_vector[k] - initial_vector[k] *
                         np.exp(-1j * GAMMA * energy(model, k))) for k in range(1 << n))
    assert cost_error < 1e-12
    max_mixer_leakage = 0.0
    max_mixer_machine_leakage = 0.0
    for mask in expected:
        vector = Statevector.from_int(mask, 1 << n).evolve(mix).data
        leakage = sum(abs(vector[k]) ** 2 for k in range(1 << n) if k not in expected)
        max_mixer_leakage = max(max_mixer_leakage, float(leakage))
        if mask in feasible:
            machine_leakage = sum(abs(vector[k]) ** 2 for k in expected if k not in feasible)
            max_mixer_machine_leakage = max(max_mixer_machine_leakage, float(machine_leakage))
    assert max_mixer_leakage < 1e-12
    assert max_mixer_machine_leakage > 0
    compiled = transpile(circuit, basis_gates=["u3", "cx"], optimization_level=0,
                         seed_transpiler=TRANSPILE_SEED)
    # OpenQASM2 qelib1.inc defines u3, whereas an exported bare u is undefined.
    qasm = qiskit.qasm2.dumps(compiled)
    imported = qiskit.qasm2.loads(qasm)
    assert dict(imported.count_ops()) == dict(compiled.count_ops())
    assert imported.depth() == compiled.depth()
    assert [(imported.find_bit(item.qubits[0]).index,
             imported.find_bit(item.clbits[0]).index)
            for item in imported.data if item.operation.name == "measure"] == [
                (compiled.find_bit(item.qubits[0]).index,
                 compiled.find_bit(item.clbits[0]).index)
                for item in compiled.data if item.operation.name == "measure"]
    original_vector = Statevector.from_instruction(
        compiled.remove_final_measurements(inplace=False)).data
    imported_vector = Statevector.from_instruction(
        imported.remove_final_measurements(inplace=False)).data
    roundtrip_error = float(np.max(np.abs(
        original_vector - np.exp(1j * float(compiled.global_phase)) * imported_vector)))
    assert roundtrip_error < 1e-12
    simulator = AerSimulator(method="statevector")
    result = simulator.run(compiled, shots=SHOTS, memory=True,
                           seed_simulator=QAOA_SEED).result()
    # Qiskit count strings are c[n-1]...c[0]; q[i] -> c[i], mask bit i -> q[i].
    qaoa_sequence = [int(bits.replace(" ", ""), 2) for bits in result.get_memory()]
    rng = np.random.default_rng(UNIFORM_SEED)
    uniform_sequence = [sum(1 << group[int(rng.integers(len(group)))]
                            for group in group_indices) for _ in range(SHOTS)]
    qaoa = summarize(qaoa_sequence, model, feasible, group_indices)
    uniform = summarize(uniform_sequence, model, feasible, group_indices)
    assert all(mask in feasible for mask in feasible if energy(model, mask) == 0)
    assert {mask for mask in range(1 << n) if energy(model, mask) == 0} == feasible
    assert sum(mask in feasible for mask in expected) == 24
    q_low, q_high = qaoa["valid_wilson_95"]
    u_low, u_high = uniform["valid_wilson_95"]
    # Newcombe score interval from the two independent Wilson intervals.
    diff = qaoa["rates"]["valid"] - uniform["rates"]["valid"]
    diff_ci = [diff - math.hypot(qaoa["rates"]["valid"] - q_low,
                                u_high - uniform["rates"]["valid"]),
               diff + math.hypot(q_high - qaoa["rates"]["valid"],
                                 uniform["rates"]["valid"] - u_low)]
    counts = dict(compiled.count_ops())
    return {
        "scope": "Task 29D; IDEAL_SHOTS; base; T=10; p=1; no optimization",
        "provenance": {"expected_head": HEAD, "actual_head": actual_head,
                       "fixture_sha256": hashlib.sha256(raw).hexdigest(),
                       "python": platform.python_version(), "qiskit": qiskit.__version__,
                       "qiskit_aer": qiskit_aer.__version__, "numpy": np.__version__,
                       "simulator": "AerSimulator(method=statevector), ideal",
                       "qasm2_omitted_global_phase_radians": float(compiled.global_phase),
                       "qaoa_seed": QAOA_SEED, "uniform_seed": UNIFORM_SEED,
                       "transpile_seed": TRANSPILE_SEED},
        "encoding": {"variables_in_q0_to_q10_order": model["variables"],
                     "bitstring_order": "leftmost q10/c10, rightmost q0/c0; mask bit i = q_i",
                     "qubo_constant": model["constant"], "qubo_linear": model["linear"],
                     "qubo_quadratic": {f"{i},{j}": v for (i, j), v in model["quadratic"].items()},
                     "groups": group_indices, "gamma": GAMMA, "beta": BETA,
                     "cost": "exp(-i gamma E); offset retained as circuit global phase",
                     "mixer": "ordered ring edges, exp[-i beta(XX+YY)/2] per edge",
                     "order": "W initial, cost, XY mixer, computational measurement",
                     "ring_edges": edges, "ising_offset": offset, "ising_h": h,
                     "ising_J": {f"{i},{j}": v for (i, j), v in couplings.items()}},
        "validation": {"basis_states": 1 << n, "maximum_energy_deviation": max(deviations),
                       "initial_norm_squared": initial_norm,
                       "initial_nonzero_states": len(expected),
                       "maximum_cost_phase_error": float(cost_error),
                       "mixer_tested_onehot_basis_states": len(expected),
                       "maximum_mixer_leakage": max_mixer_leakage,
                       "maximum_mixer_machine_infeasible_probability_from_feasible_basis":
                           max_mixer_machine_leakage,
                       "qasm2_direct_roundtrip": True,
                       "qasm2_roundtrip_statevector_max_error": roundtrip_error,
                       "oracle_combinations": independent["checked"],
                       "oracle_feasible": independent["feasible"],
                       "backtracking": {k: v for k, v in control.items() if k != "backtracking_witness"},
                       "uniform_feasible_states": 24, "uniform_onehot_states": 54},
        "resources": {"logical_qubits": n, "compiled_basis": ["u3", "cx"],
                      "compiled_gate_counts": counts, "compiled_gate_total": sum(
                          v for k, v in counts.items() if k not in ("measure", "barrier")),
                      "compiled_depth": compiled.depth(), "qaoa_circuits": 1,
                      "compiled_global_phase_radians": float(compiled.global_phase),
                      "qaoa_shots": SHOTS, "uniform_draws": SHOTS,
                      "total_observations": 2 * SHOTS,
                      "wall_seconds": time.perf_counter() - start,
                      "process_max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
        "qaoa": qaoa, "uniform": uniform,
        "comparison": {"valid_rate_difference_qaoa_minus_uniform": diff,
                       "newcombe_wilson_95_difference_ci": diff_ci,
                       "theoretical_uniform_feasibility": 24 / 54,
                       "research_outcome": "SUPPORTED" if diff_ci[0] > 0 else
                           ("NOT SUPPORTED" if diff_ci[1] < 0 else "INCONCLUSIVE")},
        "compiled_openqasm2": qasm,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, ensure_ascii=False))
