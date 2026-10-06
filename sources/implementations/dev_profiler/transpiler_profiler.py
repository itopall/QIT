"""Stage 4 — Transpiler Policy Comparison (TRANSPILED_RESOURCE).

Compares ONLY the canonical DEV candidates:
- Baseline:
  - optimization_level = 1
  - seed_transpiler = 20261005
- Candidate:
  - optimization_level = 3
  - seed_transpiler = 20261001

Measures:
- logical qubits
- active physical qubits
- routed two-qubit/CZ count
- total depth
- two-qubit depth
- SWAP count / routing overhead
- transpilation success/failure

Target:
- Frozen IBM Heron (ibm_fez) target snapshot:
  sources/experiments/m1-transpiled-resource/target_snapshot.json
  SHA-256: dabde2558db9bf36e0292d7ad709de9e4267b0067a3702a6240b7df4332818a0

Rules:
- Produce comparative evidence for Stage 5 human review.
- Do NOT select final policy automatically.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from qiskit import transpile
from qiskit.transpiler import Target

# Ensure encoding_probe can be imported for load_frozen_target
ENCODING_PROBE_PATH = Path("sources/implementations/encoding_probe").resolve()
if str(ENCODING_PROBE_PATH) not in sys.path:
    sys.path.insert(0, str(ENCODING_PROBE_PATH))

from transpilation import EXPECTED_TARGET_SNAPSHOT_DIGEST, load_frozen_target

from circuit_builder import build_dev_qaoa_circuit

POLICY_BASELINE = {
    "policy_id": "BASELINE_OPT1_S20261005",
    "optimization_level": 1,
    "seed_transpiler": 20261005,
}

POLICY_CANDIDATE = {
    "policy_id": "CANDIDATE_OPT3_S20261001",
    "optimization_level": 3,
    "seed_transpiler": 20261001,
}


def transpile_dev_circuit(
    instance: Dict[str, Any],
    target: Target,
    optimization_level: int,
    seed_transpiler: int,
    gamma: float = 0.5,
    beta: float = 0.5,
) -> Dict[str, Any]:
    """Transpile a DEV instance circuit to the frozen IBM Heron target."""
    num_tasks = instance["num_tasks"]
    costs = {int(t): c for t, c in instance["assignment_cost_matrix"].items()}
    capacities = instance["capacities"]

    # Build unmeasured circuit for compilation profiling
    qc = build_dev_qaoa_circuit(
        num_tasks=num_tasks,
        costs=costs,
        capacities=capacities,
        gamma=gamma,
        beta=beta,
        p_cap=10.0,
        p_struct=0.0,
        include_measurement=False,
    )

    decomp = qc.decompose()
    logical_qubits = qc.num_qubits

    # 1. Unrouted baseline (basis gates only: cz, sx, x, rz)
    unrouted = transpile(
        decomp,
        basis_gates=["cz", "sx", "x", "rz"],
        optimization_level=optimization_level,
        seed_transpiler=seed_transpiler,
    )
    unrouted_cz = unrouted.count_ops().get("cz", 0)
    unrouted_depth = unrouted.depth()
    unrouted_2q_depth = unrouted.depth(filter_function=lambda x: len(x.qubits) == 2)

    # 2. Routed to target
    routed = transpile(
        decomp,
        target=target,
        optimization_level=optimization_level,
        seed_transpiler=seed_transpiler,
    )
    routed_ops = dict(routed.count_ops())
    routed_cz = routed_ops.get("cz", 0)
    routed_depth = routed.depth()
    routed_2q_depth = routed.depth(filter_function=lambda x: len(x.qubits) == 2)

    active_qubits = sorted({routed.find_bit(q).index for instr in routed.data for q in instr.qubits})
    cz_routing_overhead = routed_cz - unrouted_cz
    cz_overhead_ratio = (cz_routing_overhead / unrouted_cz) if unrouted_cz > 0 else 0.0

    return {
        "optimization_level": optimization_level,
        "seed_transpiler": seed_transpiler,
        "logical_qubits": logical_qubits,
        "active_physical_qubits": active_qubits,
        "physical_qubit_count": len(active_qubits),
        "unrouted_cz_count": unrouted_cz,
        "unrouted_depth": unrouted_depth,
        "unrouted_two_qubit_depth": unrouted_2q_depth,
        "routed_cz_count": routed_cz,
        "routed_depth": routed_depth,
        "routed_two_qubit_depth": routed_2q_depth,
        "cz_routing_overhead": cz_routing_overhead,
        "cz_routing_overhead_ratio": cz_overhead_ratio,
        "routed_operations": routed_ops,
        "transpilation_success": True,
    }


def compare_transpiler_policies_for_instance(
    instance: Dict[str, Any],
    target: Target,
    gamma: float = 0.5,
    beta: float = 0.5,
) -> Dict[str, Any]:
    """Compare baseline and candidate transpilation policies for a DEV instance."""
    baseline_res = transpile_dev_circuit(
        instance=instance,
        target=target,
        optimization_level=POLICY_BASELINE["optimization_level"],
        seed_transpiler=POLICY_BASELINE["seed_transpiler"],
        gamma=gamma,
        beta=beta,
    )

    candidate_res = transpile_dev_circuit(
        instance=instance,
        target=target,
        optimization_level=POLICY_CANDIDATE["optimization_level"],
        seed_transpiler=POLICY_CANDIDATE["seed_transpiler"],
        gamma=gamma,
        beta=beta,
    )

    # Resource differences: candidate vs baseline
    cz_reduction = baseline_res["routed_cz_count"] - candidate_res["routed_cz_count"]
    depth_reduction = baseline_res["routed_depth"] - candidate_res["routed_depth"]
    two_q_depth_reduction = (
        baseline_res["routed_two_qubit_depth"] - candidate_res["routed_two_qubit_depth"]
    )

    return {
        "slot_id": instance["slot_id"],
        "num_tasks": instance["num_tasks"],
        "pressure_band": instance["pressure_band"],
        "baseline_opt1": baseline_res,
        "candidate_opt3": candidate_res,
        "deltas_candidate_minus_baseline": {
            "routed_cz_delta": -cz_reduction,
            "routed_cz_reduction": cz_reduction,
            "routed_depth_delta": -depth_reduction,
            "two_qubit_depth_delta": -two_q_depth_reduction,
        },
    }
