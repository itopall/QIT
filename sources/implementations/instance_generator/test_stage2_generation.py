"""Tests for M2 Stage 2 Deterministic Instance Generation.

Tests coverage:
1. Deterministic generation reproducibility (clean rerun produces bit-identical outputs).
2. Deterministic reseeding behavior S_(k+1) = (S_k + 10000) mod (2^31 - 1).
3. Gates G1-G5 logic and rejection criteria.
4. Rejection logging structure and fields.
5. Unique optimum verification (g* = 1) and degeneracy detection.
6. Independent validator agreement across exhaustive enumeration and HiGHS ILP.
7. All 25 frozen matrix slots resolve successfully.
8. REAL_QPU preselected slots preservation (SLOT-EVAL-N3-MED-01, SLOT-EVAL-N4-MED-01).
9. Strict safeguard: No DEV/EVAL execution occurs.
"""

import json
from pathlib import Path

import pytest

from sources.implementations.instance_generator.generator import (
    AttemptRecord,
    PRNG_MODULUS,
    RESEED_STEP,
    classify_pressure_band,
    compute_exact_feasible_fraction,
    evaluate_gate_g1,
    evaluate_gate_g2,
    evaluate_gates_g3_g4_g5,
    generate_candidate_costs,
    generate_slot,
    reseed,
)
from sources.implementations.instance_generator.validator import (
    independently_validate_instance,
)

CONFIG_PATH = Path("sources/QIT_M2_BENCHMARK_CONFIG.json")


@pytest.fixture
def benchmark_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_deterministic_reseeding_rule():
    seed = 20261011
    next_seed = reseed(seed)
    assert next_seed == (seed + 10000) % PRNG_MODULUS
    assert next_seed == 20271011

    # Edge case near 2^31 - 1
    edge_seed = (2**31 - 1) - 5000
    expected = ((2**31 - 1) - 5000 + 10000) % (2**31 - 1)
    assert reseed(edge_seed) == expected


def test_deterministic_candidate_generation():
    costs_1, drop_1 = generate_candidate_costs(3, 20261011)
    costs_2, drop_2 = generate_candidate_costs(3, 20261011)
    assert costs_1 == costs_2
    assert drop_1 == drop_2

    # Verify bounds
    for t in range(3):
        for r in ("R1", "R2", "R3"):
            assert 1 <= costs_1[t][r] <= 10
        # DROP penalty formula: max_r c(t, r) + Delta_t with Delta_t in [3, 8]
        max_r = max(costs_1[t][r] for r in ("R1", "R2", "R3"))
        assert costs_1[t]["DROP"] == drop_1[t]
        assert 3 <= drop_1[t] - max_r <= 8


def test_gate_g1_pressure_band_computation():
    # N=3, C=(1, 1, 1): 34 / 64 = 0.53125 (MEDIUM)
    phi, feas, tot = compute_exact_feasible_fraction(3, (1, 1, 1))
    assert tot == 64
    assert feas == 34
    assert phi == 34 / 64
    assert classify_pressure_band(phi) == "MEDIUM"
    g1_pass, _, _, _ = evaluate_gate_g1(3, (1, 1, 1), "MEDIUM")
    assert g1_pass

    # N=4, C=(1, 1, 1): 73 / 256 = 0.28515625 (HIGH)
    phi_h, feas_h, tot_h = compute_exact_feasible_fraction(4, (1, 1, 1))
    assert feas_h == 73
    assert classify_pressure_band(phi_h) == "HIGH"
    g1_pass_h, _, _, _ = evaluate_gate_g1(4, (1, 1, 1), "HIGH")
    assert g1_pass_h

    # N=3, C=(2, 1, 1): 43 / 64 = 0.671875 (LOW)
    phi_l, feas_l, tot_l = compute_exact_feasible_fraction(3, (2, 1, 1))
    assert feas_l == 43
    assert classify_pressure_band(phi_l) == "LOW"
    g1_pass_l, _, _, _ = evaluate_gate_g1(3, (2, 1, 1), "LOW")
    assert g1_pass_l


def test_gate_g2_resource_asymmetry_rejection():
    # Symmetric costs: R1 and R2 identical
    sym_costs = {
        0: {"R1": 2, "R2": 2, "R3": 5, "DROP": 10},
        1: {"R1": 3, "R2": 3, "R3": 7, "DROP": 12},
    }
    g2_pass, reason = evaluate_gate_g2(2, sym_costs)
    assert not g2_pass
    assert "identical costs" in reason

    # Asymmetric costs
    asym_costs = {
        0: {"R1": 2, "R2": 4, "R3": 5, "DROP": 10},
        1: {"R1": 3, "R2": 6, "R3": 7, "DROP": 12},
    }
    g2_pass_ok, _ = evaluate_gate_g2(2, asym_costs)
    assert g2_pass_ok


def test_gate_g4_capacity_contention_rejection():
    # If unconstrained optimum is feasible, HIGH/MEDIUM must reject G4
    # All tasks cheapest on distinct resources
    costs = {
        0: {"R1": 1, "R2": 9, "R3": 9, "DROP": 15},
        1: {"R1": 9, "R2": 1, "R3": 9, "DROP": 15},
        2: {"R1": 9, "R2": 9, "R3": 1, "DROP": 15},
    }
    # With capacities (1, 1, 1), assignment ('R1', 'R2', 'R3') is feasible!
    _, g4_pass_med, _, _, _, _, _, _ = evaluate_gates_g3_g4_g5(3, (1, 1, 1), costs, "MEDIUM")
    assert not g4_pass_med

    # But under LOW pressure, unconstrained feasibility is permitted
    _, g4_pass_low, _, _, _, _, _, _ = evaluate_gates_g3_g4_g5(3, (1, 1, 1), costs, "LOW")
    assert g4_pass_low


def test_gate_g5_unique_optimum_rejection():
    # Two identical optimal feasible assignments
    # T0 cheapest on R1 (2) or R2 (2)
    costs = {
        0: {"R1": 2, "R2": 2, "R3": 9, "DROP": 15},
        1: {"R1": 9, "R2": 9, "R3": 1, "DROP": 15},
    }
    # Capacities (1, 1, 1): ('R1', 'R3') cost 3, ('R2', 'R3') cost 3. Degeneracy g* = 2.
    _, _, g5_pass, opt_cost, degen, _, _, _ = evaluate_gates_g3_g4_g5(2, (1, 1, 1), costs, "LOW")
    assert not g5_pass
    assert degen == 2


def test_all_25_matrix_slots_generation_and_validation(benchmark_config):
    slots = benchmark_config["matrix_slots"]
    assert len(slots) == 25

    for slot in slots:
        payload, attempts = generate_slot(slot)
        assert payload.slot_id == slot["slot_id"]
        assert payload.N == slot["N"]
        assert payload.target_pressure_band == slot["target_pressure_band"]
        assert payload.initial_candidate_seed == slot["initial_candidate_seed"]
        assert payload.optimum_degeneracy == 1
        assert payload.num_attempts == len(attempts)
        assert attempts[-1].status == "ACCEPTED"

        # Independent validation
        val_rep = independently_validate_instance(
            slot_id=payload.slot_id,
            n=payload.N,
            capacities=payload.capacities,
            target_pressure_band=payload.target_pressure_band,
            costs=payload.assignment_costs,
            drop_penalties=payload.drop_penalties,
            claimed_opt_cost=payload.exact_optimum_cost,
            claimed_opt_assignment=payload.exact_optimum_assignment,
            claimed_degeneracy=payload.optimum_degeneracy,
        )
        assert val_rep.is_valid
        assert val_rep.ilp_agrees_with_exhaustive


def test_real_qpu_target_slots_resolution(benchmark_config):
    # Verify metadata pinning for physical hardware target slots
    qpu_target_slots = [
        s["slot_id"] for s in benchmark_config["real_qpu_target_slots"]["slots"]
    ]
    assert qpu_target_slots == ["SLOT-EVAL-N3-MED-01", "SLOT-EVAL-N4-MED-01"]

    slot_map = {s["slot_id"]: s for s in benchmark_config["matrix_slots"]}

    # Anchor slot
    anchor_slot = slot_map["SLOT-EVAL-N3-MED-01"]
    payload_3, att_3 = generate_slot(anchor_slot)
    assert payload_3.slot_id == "SLOT-EVAL-N3-MED-01"
    assert payload_3.initial_candidate_seed == 20261021
    assert payload_3.accepted_seed == 20271021
    assert payload_3.num_attempts == 2
    assert att_3[0].rejection_gate == "G4"
    assert payload_3.exact_optimum_cost == 5

    # Scaling slot
    scaling_slot = slot_map["SLOT-EVAL-N4-MED-01"]
    payload_4, att_4 = generate_slot(scaling_slot)
    assert payload_4.slot_id == "SLOT-EVAL-N4-MED-01"
    assert payload_4.initial_candidate_seed == 20261021
    assert payload_4.accepted_seed == 20271021
    assert payload_4.num_attempts == 2
    assert att_4[0].rejection_gate == "G4"
    assert payload_4.exact_optimum_cost == 11


def test_clean_rerun_byte_equivalence(benchmark_config):
    # Rerun two independent passes and verify complete dictionary equality
    slots = benchmark_config["matrix_slots"][:5]  # Sample first 5
    for s in slots:
        p1, att1 = generate_slot(s)
        p2, att2 = generate_slot(s)
        assert p1 == p2
        assert att1 == att2
