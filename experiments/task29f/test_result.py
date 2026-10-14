"""Read-only checks of the retained Task 29F grid evidence."""

import json
import math
from pathlib import Path


RESULT = json.loads(Path(__file__).with_name("result.json").read_text())


def test_complete_frozen_grid_and_selection():
    grid = RESULT["grid"]
    rows = grid["points"]
    assert len(rows) == grid["evaluations"] == 256
    assert [(r["k"], r["l"]) for r in rows] == [(k, l) for k in range(16) for l in range(16)]
    for row in rows:
        assert row["gamma"] == row["k"] * math.pi / 8
        assert row["beta"] == row["l"] * math.pi / 8
        assert row["compute_seconds"] >= 0
    maximum = max(r["p_feasible"] for r in rows)
    ties = [r for r in rows if maximum - r["p_feasible"] <= 1e-10]
    assert RESULT["selected"] == min(ties, key=lambda r: (r["gamma"], r["beta"]))
    assert len(ties) == grid["tied_points"] == 2


def test_oracle_invariants_and_control_lines():
    model = RESULT["model"]
    assert (model["logical_qubits"], model["onehot_states"], model["valid_states"],
            model["invalid_states"]) == (11, 54, 24, 30)
    assert model["oracle_combinations"] == 4860
    assert model["backtracking_feasible"]
    baseline = 24 / 54
    rows = RESULT["grid"]["points"]
    for row in rows:
        assert abs(row["p_feasible"] + row["p_invalid"] - 1) <= 1e-10
        assert abs(row["expected_energy"] - (1 - row["p_feasible"])) <= 1e-10
        assert abs(row["statevector_norm"] - 1) <= 1e-10
        assert row["onehot_leakage"] <= 1e-12
    assert all(abs(row["p_feasible"] - baseline) <= 1e-10 for row in rows if row["l"] == 0)
    gamma_zero = RESULT["controls"]["gamma_zero_line"]
    assert [(row["l"], row["p_feasible"]) for row in gamma_zero] == [
        (row["l"], row["p_feasible"]) for row in rows if row["k"] == 0]
    assert max(row["p_feasible"] for row in gamma_zero) > baseline
    assert min(row["p_feasible"] for row in gamma_zero) < baseline


def test_independent_recalculation_and_frozen_comparison():
    selected = RESULT["selected"]
    second = RESULT["independent_selected"]
    assert second["evaluations"] == 1
    for field in ("p_feasible", "expected_energy", "statevector_norm", "onehot_leakage"):
        assert abs(second[field] - selected[field]) <= 1e-10
    assert RESULT["resources"]["retained_grid_evaluations"] == 256
    assert RESULT["resources"]["total_grid_evaluations"] == 258
    assert RESULT["resources"]["grid_budget_compliant"] is False
    assert RESULT["resources"]["shots"] == 0
    assert RESULT["controls"]["task29d_frozen_shots"] == "403/4096"
    assert RESULT["controls"]["task29d_frozen_rate"] == 403 / 4096
    assert selected["p_feasible"] > RESULT["controls"]["uniform_onehot_theoretical"]
    assert selected["p_feasible"] > RESULT["controls"]["task29d_frozen_rate"]
