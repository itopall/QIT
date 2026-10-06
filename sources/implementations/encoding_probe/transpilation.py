"""Transpilation module using frozen IBM Heron (ibm_fez) target.

Reuses canonical target evidence from M1:
- Target snapshot: sources/experiments/m1-transpiled-resource/target_snapshot.json
- Target digest: dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0
- Transpiler entry point: qiskit.compiler.transpile
- Optimization level: 1
- Transpiler seed: 20261005
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import qiskit
from qiskit import QuantumCircuit, transpile
from qiskit.circuit import Parameter
from qiskit.circuit.library import CZGate, IGate, Measure, Reset, RZGate, SXGate, XGate
from qiskit.transpiler import InstructionProperties, Target

EXPECTED_TARGET_SNAPSHOT_DIGEST = "dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0"
DEFAULT_SEED = 20261005
DEFAULT_OPT_LEVEL = 1


def canonical_bytes(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def load_frozen_target(snapshot_path: Optional[Path] = None) -> Tuple[Target, str]:
    """Load and build Qiskit Target from the frozen snapshot."""
    if snapshot_path is None:
        # Default relative to this file
        current_dir = Path(__file__).resolve().parent
        snapshot_path = current_dir.parent.parent / "experiments" / "m1-transpiled-resource" / "target_snapshot.json"

    with open(snapshot_path, "r", encoding="utf-8") as f:
        snapshot = json.load(f)

    snapshot_digest = hashlib.sha256(canonical_bytes(snapshot)).hexdigest()
    if snapshot_digest != EXPECTED_TARGET_SNAPSHOT_DIGEST:
        raise ValueError(
            f"Target snapshot digest mismatch: got {snapshot_digest}, expected {EXPECTED_TARGET_SNAPSHOT_DIGEST}"
        )

    num_qubits = snapshot["num_qubits"]
    target = Target(num_qubits=num_qubits)
    inst_props = snapshot["instruction_properties"]

    # 1. Single-qubit fixed operations
    for op_name, gate_cls in [("x", XGate), ("sx", SXGate), ("measure", Measure), ("id", IGate), ("reset", Reset)]:
        props_map = {}
        for q in range(num_qubits):
            k = f"{op_name}_{q}"
            if k in inst_props:
                p = inst_props[k]
                props_map[(q,)] = InstructionProperties(
                    duration=p["duration_seconds"], error=p["error_rate"]
                )
            else:
                props_map[(q,)] = None
        target.add_instruction(gate_cls(), props_map)

    # 2. Single-qubit parameterized RZ
    rz_props = {}
    for q in range(num_qubits):
        k = f"rz_{q}"
        if k in inst_props:
            p = inst_props[k]
            rz_props[(q,)] = InstructionProperties(
                duration=p["duration_seconds"], error=p["error_rate"]
            )
        else:
            rz_props[(q,)] = None
    target.add_instruction(RZGate(Parameter("lambda")), rz_props)

    # 3. Two-qubit CZ
    cz_props = {}
    for edge in snapshot["coupling_map"]:
        k = f"cz_{edge[0]}_{edge[1]}"
        if k in inst_props:
            p = inst_props[k]
            cz_props[tuple(edge)] = InstructionProperties(
                duration=p["duration_seconds"], error=p["error_rate"]
            )
        else:
            cz_props[tuple(edge)] = None
    target.add_instruction(CZGate(), cz_props)

    return target, snapshot_digest


def run_transpilation_comparison(
    circuit: QuantumCircuit,
    target: Target,
    seed: int = DEFAULT_SEED,
    opt_level: int = DEFAULT_OPT_LEVEL,
) -> dict:
    """Transpile a decomposed circuit both unrouted (ideal basis) and routed (frozen target)."""
    # Decompose any high-level gates first
    decomp_circuit = circuit.decompose()

    # 1. Unrouted baseline (basis gates only, no connectivity constraints)
    unrouted = transpile(
        decomp_circuit,
        basis_gates=["cz", "sx", "x", "rz"],
        optimization_level=opt_level,
        seed_transpiler=seed,
    )
    unrouted_cz = unrouted.count_ops().get("cz", 0)
    unrouted_depth = unrouted.depth()
    unrouted_two_q_depth = unrouted.depth(filter_function=lambda x: len(x.qubits) == 2)

    # 2. Routed to frozen target
    routed = transpile(
        decomp_circuit,
        target=target,
        optimization_level=opt_level,
        seed_transpiler=seed,
    )
    routed_cz = routed.count_ops().get("cz", 0)
    routed_depth = routed.depth()
    routed_two_q_depth = routed.depth(filter_function=lambda x: len(x.qubits) == 2)

    active_physical_qubits = sorted({routed.find_bit(q).index for instr in routed.data for q in instr.qubits})

    cz_routing_overhead = routed_cz - unrouted_cz
    cz_routing_overhead_ratio = (cz_routing_overhead / unrouted_cz) if unrouted_cz > 0 else 0.0

    return {
        "unrouted_ops": dict(unrouted.count_ops()),
        "unrouted_cz_count": unrouted_cz,
        "unrouted_depth": unrouted_depth,
        "unrouted_two_q_depth": unrouted_two_q_depth,
        "routed_ops": dict(routed.count_ops()),
        "routed_cz_count": routed_cz,
        "routed_depth": routed_depth,
        "routed_two_q_depth": routed_two_q_depth,
        "cz_routing_overhead": cz_routing_overhead,
        "cz_routing_overhead_ratio": cz_routing_overhead_ratio,
        "active_physical_qubits": active_physical_qubits,
        "physical_qubit_count": len(active_physical_qubits),
        "seed_transpiler": seed,
        "optimization_level": opt_level,
    }
