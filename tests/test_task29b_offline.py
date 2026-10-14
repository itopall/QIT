"""Small independent and algebraic checks for the Task 29B offline encoding."""

import json

from experiments.task29b.offline import FIXTURES, build, controls, energy, oracle


def test_thresholds_and_oracle_equivalence():
    for fixture in ("base", "variant_a", "variant_b"):
        problem = json.loads((FIXTURES / fixture / "canonical.json").read_text())
        for threshold in range(9, 13):
            model = build(problem, threshold)
            independent = oracle(problem, threshold, model["variables"])
            zero = {mask for mask in range(1 << len(model["variables"]))
                    if energy(model, mask) == 0}
            assert zero == independent["feasible_masks"]
            assert bool(zero) == (fixture != "variant_b" and threshold >= 10)
            control = controls(problem, threshold, model["variables"])
            assert control["backtracking_feasible"] == bool(zero)
            assert not control["greedy_feasible"] or bool(zero)


def test_boundary_and_penalty_terms():
    problem = json.loads((FIXTURES / "base" / "canonical.json").read_text())
    model = build(problem, 10)
    assert model["constant"] == 4
    assert energy(model, 0) == 4
    assert all(row[2] >= problem["release_times"][row[0]] and row[3] <= 10
               for row in model["variables"])
    assert any(coefficient == 2 for coefficient in model["quadratic"].values())
    assert any(coefficient == 1 for coefficient in model["quadratic"].values())
