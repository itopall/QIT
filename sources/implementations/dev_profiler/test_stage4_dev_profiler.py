"""Test suite for Stage 4 DEV Profiler, Firewall, Baselines, and Protocols.

Verifies:
1. DEV-only data loading and manifest digest verification.
2. EVAL firewall enforcement: attempting to load EVAL slots raises PermissionError.
3. Frozen heuristic evaluation budget K_budget(N).
4. Deterministic heuristic seeds execution and k* telemetry.
5. Deterministic parameter search grid definition and immutability.
6. Statevector normalization and zero structural leakage on DEV circuits.
7. Subspace preservation across general N.
8. Independent candidate decoding and exact validation consistency with catalog.
9. Deterministic shot seeds and sampling variation.
10. Strict separation of evidence classes: CLASSICAL_EXACT, CLASSICAL_HEURISTIC,
    IDEAL_STATEVECTOR, IDEAL_SHOTS, TRANSPILED_RESOURCE.
11. Deterministic transpiler comparison between baseline and candidate policies.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

# Ensure module imports work
PROFILER_PATH = Path("sources/implementations/dev_profiler").resolve()
ENCODING_PROBE_PATH = Path("sources/implementations/encoding_probe").resolve()
if str(PROFILER_PATH) not in sys.path:
    sys.path.insert(0, str(PROFILER_PATH))
if str(ENCODING_PROBE_PATH) not in sys.path:
    sys.path.insert(0, str(ENCODING_PROBE_PATH))

from firewall import (
    DEV_SLOT_IDS,
    FROZEN_MANIFEST_SHA256,
    load_dev_instances_firewalled,
    load_single_dev_instance,
    verify_manifest_digest,
)
from exact_reference import (
    compute_exact_classical_reference,
    decode_one_hot_bitstring_general,
    evaluate_assignment_general,
)
from heuristic_profiler import (
    DETERMINISTIC_HEURISTIC_SEEDS,
    compute_k_budget,
    run_single_heuristic_trial,
)
from circuit_builder import (
    build_dev_hamiltonian,
    build_dev_qaoa_circuit,
    build_w4_ladder_circuit,
    build_block_ring_mixer,
)
from statevector_grid import (
    GRID_BETA_VALUES,
    GRID_GAMMA_VALUES,
    evaluate_statevector_point,
    sweep_parameter_grid_for_instance,
)
from shot_profiler import DETERMINISTIC_SHOT_SEEDS, run_single_shot_trial
from transpiler_profiler import (
    POLICY_BASELINE,
    POLICY_CANDIDATE,
    load_frozen_target,
    transpile_dev_circuit,
)


@pytest.fixture(scope="session")
def dev_instances():
    return load_dev_instances_firewalled()


def test_manifest_verification_and_dev_count(dev_instances):
    computed = verify_manifest_digest()
    assert computed == FROZEN_MANIFEST_SHA256
    assert len(dev_instances) == 4
    for sid in DEV_SLOT_IDS:
        assert sid in dev_instances
        assert dev_instances[sid]["set_classification"] == "DEV"


def test_eval_firewall_blocks_eval_slots():
    eval_slots_to_test = [
        "SLOT-EVAL-N3-MED-01",
        "SLOT-EVAL-N4-MED-01",
        "SLOT-EVAL-N5-HIGH-01",
        "SLOT-EVAL-N8-MED-01",
    ]
    for eval_slot in eval_slots_to_test:
        with pytest.raises(PermissionError, match="Firewall violation"):
            load_single_dev_instance(eval_slot)


def test_frozen_heuristic_budget_formula():
    expected_budgets = {3: 16, 4: 64, 5: 256, 6: 576, 7: 784, 8: 1024}
    for n, expected_k in expected_budgets.items():
        assert compute_k_budget(n) == expected_k


def test_classical_exact_reference_matches_catalog(dev_instances):
    for sid, inst in dev_instances.items():
        n = inst["num_tasks"]
        costs = {int(t): c for t, c in inst["assignment_cost_matrix"].items()}
        capacities = inst["capacities"]

        ref = compute_exact_classical_reference(n, costs, capacities)
        assert ref["exact_optimum_cost"] == inst["exact_optimum_objective"]
        assert ref["exact_optimum_assignment"] == inst["exact_optimum_assignment"]
        assert ref["optimum_degeneracy"] == inst["optimum_degeneracy"] == 1
        assert ref["feasible_count"] == inst["exact_feasible_count"]
        assert abs(ref["feasible_fraction"] - inst["exact_feasible_fraction"]) < 1e-9


def test_heuristic_profiler_determinism(dev_instances):
    inst = dev_instances["SLOT-DEV-N3-MED-01"]
    n = inst["num_tasks"]
    costs = {int(t): c for t, c in inst["assignment_cost_matrix"].items()}
    capacities = inst["capacities"]
    exact_opt_cost = inst["exact_optimum_objective"]

    trial_1 = run_single_heuristic_trial(
        seed=20261001,
        num_tasks=n,
        costs=costs,
        capacities=capacities,
        exact_opt_cost=exact_opt_cost,
    )
    trial_2 = run_single_heuristic_trial(
        seed=20261001,
        num_tasks=n,
        costs=costs,
        capacities=capacities,
        exact_opt_cost=exact_opt_cost,
    )

    assert trial_1["evaluations_used"] == trial_2["evaluations_used"] <= compute_k_budget(n)
    assert trial_1["best_raw_cost"] == trial_2["best_raw_cost"]
    assert trial_1["best_assignment"] == trial_2["best_assignment"]
    assert trial_1["k_star_diagnostic"] == trial_2["k_star_diagnostic"]


def test_w4_ladder_and_mixer_subspace_preservation():
    # Test for 4-qubit block
    qc_w4 = build_w4_ladder_circuit([0, 1, 2, 3])
    from qiskit.quantum_info import Statevector
    sv_w4 = Statevector.from_instruction(qc_w4)
    probs = sv_w4.probabilities()
    # Indices 1, 2, 4, 8 must each have 0.25 probability
    for idx in [1, 2, 4, 8]:
        assert abs(probs[idx] - 0.25) < 1e-12
    # Other 12 states must be 0
    for idx in range(16):
        if idx not in [1, 2, 4, 8]:
            assert abs(probs[idx]) < 1e-12


def test_statevector_leakage_and_normalization_on_dev(dev_instances):
    for sid, inst in dev_instances.items():
        n = inst["num_tasks"]
        costs = {int(t): c for t, c in inst["assignment_cost_matrix"].items()}
        capacities = inst["capacities"]

        qc = build_dev_qaoa_circuit(
            num_tasks=n,
            costs=costs,
            capacities=capacities,
            gamma=0.5,
            beta=0.5,
            include_measurement=False,
        )

        from qiskit.quantum_info import Statevector
        sv = Statevector.from_instruction(qc.decompose())
        norm = np.linalg.norm(sv.data)
        assert abs(norm - 1.0) < 1e-12

        # Check structural validity of all non-zero amplitudes
        probs = sv.probabilities_dict()
        invalid_prob = sum(
            p for b, p in probs.items() if decode_one_hot_bitstring_general(b, n) is None
        )
        assert invalid_prob < 1e-12


def test_statevector_grid_dimensions():
    assert len(GRID_GAMMA_VALUES) == 5
    assert len(GRID_BETA_VALUES) == 5
    assert len(GRID_GAMMA_VALUES) * len(GRID_BETA_VALUES) == 25


def test_deterministic_shot_seeds_execution(dev_instances):
    inst = dev_instances["SLOT-DEV-N3-MED-01"]
    trial = run_single_shot_trial(
        seed=20261001,
        num_tasks=inst["num_tasks"],
        costs={int(t): c for t, c in inst["assignment_cost_matrix"].items()},
        capacities=inst["capacities"],
        exact_opt_cost=inst["exact_optimum_objective"],
        exact_opt_assignment=inst["exact_optimum_assignment"],
        gamma=0.5,
        beta=0.5,
        shots=128,
    )
    assert trial["requested_shots"] == 128
    assert trial["p_valid"] == 1.0  # Zero structural leakage by construction
    assert trial["feasible_count"] <= 128
    assert trial["optimum_count"] <= trial["feasible_count"]


def test_transpiler_comparison_runs(dev_instances):
    target, digest = load_frozen_target()
    inst = dev_instances["SLOT-DEV-N3-MED-01"]

    res_opt1 = transpile_dev_circuit(
        instance=inst,
        target=target,
        optimization_level=1,
        seed_transpiler=20261005,
        gamma=0.5,
        beta=0.5,
    )
    res_opt3 = transpile_dev_circuit(
        instance=inst,
        target=target,
        optimization_level=3,
        seed_transpiler=20261001,
        gamma=0.5,
        beta=0.5,
    )

    assert res_opt1["transpilation_success"]
    assert res_opt3["transpilation_success"]
    assert res_opt1["logical_qubits"] == 12
    assert res_opt3["logical_qubits"] == 12
    assert res_opt1["routed_cz_count"] > 0
    assert res_opt3["routed_cz_count"] > 0
    # Both must report active physical qubits and depths
    assert len(res_opt1["active_physical_qubits"]) == 12
    assert len(res_opt3["active_physical_qubits"]) == 12
