"""Independent domain validation; no Qiskit or mixer import."""

from __future__ import annotations

from dataclasses import dataclass


INSTANCE_DIGEST = "4ba323f0068d74562439b0c2a41b0a1b64225799d64fc2fa869bafc3098662ed"
VALIDATOR_ID = "one_item_validator_v1"


@dataclass(frozen=True)
class Validation:
    bitstring: str
    x_a: int
    x_b: int
    hard_feasible: bool
    violation: int
    objective_diagnostic: int
    accept_improvement: bool


def decode_and_validate(bitstring: str, incumbent_objective: int = 2) -> Validation:
    if not isinstance(bitstring, str) or len(bitstring) != 2:
        raise ValueError("INVALID_BIT_LENGTH")
    if any(bit not in "01" for bit in bitstring):
        raise ValueError("INVALID_CODEWORD")
    x_a, x_b = int(bitstring[0]), int(bitstring[1])
    violation = max(0, x_a + x_b - 1)
    feasible = violation == 0
    objective = 4 - 2 * x_a - 3 * x_b
    return Validation(
        bitstring=bitstring,
        x_a=x_a,
        x_b=x_b,
        hard_feasible=feasible,
        violation=violation,
        objective_diagnostic=objective,
        accept_improvement=feasible and objective < incumbent_objective,
    )
