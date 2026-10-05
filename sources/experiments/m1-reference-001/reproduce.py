import hashlib
import itertools
import json

# New M1 toy instance, not an inherited BNAO result.
instance = {
    "canonicalization_id": "qit-m1-ascii-json-v1",
    "constraints": [{
        "id": "at_most_one", "kind": "hard", "relation": "le", "rhs": 1,
        "terms": [{"coefficient": 1, "variable_id": v} for v in ("x_A", "x_B")],
        "tolerance": 0,
    }],
    "instance_id": "m1-reference-001",
    "objective": {
        "constant": 4, "exact_evaluator_id": "linear_int_v1", "sense": "minimize",
        "terms": [
            {"coefficient": -2, "variable_id": "x_A"},
            {"coefficient": -3, "variable_id": "x_B"},
        ],
        "unit": "cost_point",
    },
    "problem_id": "one-item-two-options-or-drop",
    "reference_data": [],
    "schema_version": "1.0.0",
    "variables": [{"domain": [0, 1], "id": v} for v in ("x_A", "x_B")],
}

def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("utf-8")

def evaluator(x):
    return 4 - 2*x[0] - 3*x[1]

def validator(x):
    if not isinstance(x, tuple) or len(x) != 2 or any(type(v) is not int or v not in (0, 1) for v in x):
        return {"structural_validity": False, "hard_feasible": False, "objective_value": None}
    return {"structural_validity": True, "hard_feasible": sum(x) <= 1, "objective_value": evaluator(x)}

rows = []
for x in itertools.product((0, 1), repeat=2):
    bitstring = "".join(map(str, x))
    v = validator(x)
    rows.append({"bitstring": bitstring, "objective": v["objective_value"], "feasible": v["hard_feasible"], "violation": max(0, sum(x)-1)})

feasible = [r for r in rows if r["feasible"]]
optimum = min(r["objective"] for r in feasible)
optima = [r["bitstring"] for r in feasible if r["objective"] == optimum]

# Independent cross-check via the three mutually exclusive choices.
expected = {"00": 4, "10": 2, "01": 1}
assert {r["bitstring"]: r["objective"] for r in feasible} == expected
assert len(rows) == 4 and len(feasible) == 3 and optimum == 1 and optima == ["01"]
assert not validator((1, 1))["hard_feasible"]

print("INSTANCE_CANONICAL_JSON", canonical_bytes(instance).decode())
print("INSTANCE_SHA256", hashlib.sha256(canonical_bytes(instance)).hexdigest())
for row in rows: print("ROW", json.dumps(row, sort_keys=True))
print("FEASIBLE", [r["bitstring"] for r in feasible])
print("PROVEN_OPTIMUM", optimum, optima)
