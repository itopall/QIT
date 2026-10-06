"""Main runner for the Resource Allocation encoding probe.

Executes:
1. Exact classical enumeration & fixture validation
2. Mathematical correctness gates (64/64 classical vs CB vs OH agreement)
3. Frozen-target transpilation against IBM Heron (ibm_fez) target snapshot
4. IDEAL_STATEVECTOR exact probability computation
5. IDEAL_SHOTS multi-seed Aer sampling
6. Structured metric export to JSON
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from compact_binary import (
    analyze_compact_binary_hamiltonian,
    build_compact_binary_circuit,
    build_compact_binary_hamiltonian,
    decode_compact_binary_bitstring,
)
from fixture import (
    CAPACITIES,
    COST_MATRIX,
    OPTIONS,
    P_CAP,
    P_STRUCT,
    RESOURCES,
    enumerate_all_assignments,
    evaluate_assignment,
    get_fixture_metadata,
)
from one_hot import (
    analyze_one_hot_hamiltonian,
    build_one_hot_circuit,
    build_one_hot_hamiltonian,
    decode_one_hot_bitstring,
)
from simulation import (
    evaluate_shots_metrics,
    evaluate_statevector_metrics,
    verify_classical_quantum_exact_agreement,
)
from transpilation import (
    DEFAULT_OPT_LEVEL,
    DEFAULT_SEED,
    EXPECTED_TARGET_SNAPSHOT_DIGEST,
    load_frozen_target,
    run_transpilation_comparison,
)


def canonical_bytes(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def run_probe(
    gamma: float = 0.5,
    beta: float = 0.5,
    seed_transpiler: int = DEFAULT_SEED,
    shots_seeds: Optional[List[int]] = None,
    shots_per_seed: int = 1024,
    output_dir: Optional[Path] = None,
) -> dict:
    if shots_seeds is None:
        shots_seeds = [20261001, 20261002, 20261003, 20261004, 20261005]

    if output_dir is None:
        output_dir = Path(__file__).resolve().parent / "results"
    output_dir.mkdir(parents=True, exist_ok=True)

    # 1. Classical fixture metadata
    fixture_meta = get_fixture_metadata()

    # 2. Correctness gate check
    correctness_res = verify_classical_quantum_exact_agreement(
        p_cap=P_CAP,
        p_struct=P_STRUCT,
    )
    if not correctness_res["passed"]:
        raise RuntimeError(f"Correctness validation failed: {correctness_res}")

    # 3. Hamiltonian analysis
    H_cb_total, _, _ = build_compact_binary_hamiltonian(p_cap=P_CAP)
    cb_pauli_analysis = analyze_compact_binary_hamiltonian(H_cb_total)

    H_oh_total, _, _, _ = build_one_hot_hamiltonian(p_cap=P_CAP, p_struct=P_STRUCT)
    oh_pauli_analysis = analyze_one_hot_hamiltonian(H_oh_total)

    # 4. Transpilation on frozen target
    target, target_digest = load_frozen_target()

    qc_cb = build_compact_binary_circuit(gamma=gamma, beta=beta, p_cap=P_CAP, include_measurement=True)
    cb_transpile = run_transpilation_comparison(
        qc_cb, target=target, seed=seed_transpiler, opt_level=DEFAULT_OPT_LEVEL
    )

    qc_oh = build_one_hot_circuit(gamma=gamma, beta=beta, p_cap=P_CAP, p_struct=P_STRUCT, include_measurement=True)
    oh_transpile = run_transpilation_comparison(
        qc_oh, target=target, seed=seed_transpiler, opt_level=DEFAULT_OPT_LEVEL
    )

    # 5. IDEAL_STATEVECTOR simulation
    statevector_metrics = evaluate_statevector_metrics(
        gamma=gamma,
        beta=beta,
        p_cap=P_CAP,
        p_struct=P_STRUCT,
    )

    # 6. IDEAL_SHOTS simulation
    shots_metrics = evaluate_shots_metrics(
        gamma=gamma,
        beta=beta,
        seeds=shots_seeds,
        shots_per_seed=shots_per_seed,
        p_cap=P_CAP,
        p_struct=P_STRUCT,
    )

    # Assemble comprehensive report
    report = {
        "schema_version": "1.0.0",
        "probe_id": "resource-allocation-encoding-probe-n3",
        "fixture": fixture_meta,
        "correctness_gate": correctness_res,
        "transpilation_config": {
            "target_name": "ibm_fez",
            "target_snapshot_digest": target_digest,
            "seed_transpiler": seed_transpiler,
            "optimization_level": DEFAULT_OPT_LEVEL,
            "gamma": gamma,
            "beta": beta,
        },
        "hamiltonian_pauli_structure": {
            "compact_binary": cb_pauli_analysis,
            "one_hot": oh_pauli_analysis,
        },
        "transpiled_resources": {
            "compact_binary": cb_transpile,
            "one_hot": oh_transpile,
        },
        "simulation_ideal_statevector": statevector_metrics,
        "simulation_ideal_shots": shots_metrics,
    }

    report_bytes = canonical_bytes(report)
    report_digest = hashlib.sha256(report_bytes).hexdigest()
    report["probe_result_digest"] = report_digest

    output_path = output_dir / "encoding_probe_result.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, sort_keys=True)

    print(f"Probe execution complete. Digest: {report_digest}")
    print(f"Results written to: {output_path}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Resource Allocation Encoding Probe")
    parser.add_argument("--gamma", type=float, default=0.5)
    parser.add_argument("--beta", type=float, default=0.5)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--shots-per-seed", type=int, default=1024)
    args = parser.parse_args()

    run_probe(
        gamma=args.gamma,
        beta=args.beta,
        seed_transpiler=args.seed,
        shots_per_seed=args.shots_per_seed,
    )
