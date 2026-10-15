"""Milestone M3 / Task 1B Pilot: Qiskit Aer Finite-Shot Sampling Infrastructure.

Controlled scientific pilot infrastructure for 6 reproducible runs:
- Target Fixtures: fixture_05 (7q), fixture_18 (12q), fixture_29 (18q).
- Shot Budgets: K in {256, 4096}.
- Repeat index: r = 0.
- Total Runs: Exactly 6.
- Total Shots: Exactly 13,056 (3 * 4,352).
- Fixed Algorithm: p=1 XY-QAOA, gamma=5pi/8, beta=15pi/8.
- Default Mode: DRY-RUN ONLY. Zero Aer simulation executed by default.
- Safety Boundary: Real simulation strictly requires explicit human/gate authorization.
- Resource Guards: 30s per-run timeout, 180s campaign watchdog, 1 GiB cgroup v2 RAM ceiling.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import qiskit
from qiskit import QuantumCircuit

from experiments.m3.pilot_resource_guard import (
    DEFAULT_MAX_RSS_BYTES,
    DEFAULT_RUN_TIMEOUT_SEC,
    DEFAULT_TOTAL_WATCHDOG_SEC,
    CampaignWatchdog,
    CgroupV2Manager,
    inspect_cgroup_environment,
    run_guarded_computation,
)
from experiments.task29b.offline import build, candidates, energy
from scripts.task28a_pilot_oracle import check_schedule

# Canonical paths
TASK31D_RESULTS_PATH = ROOT / "experiments/task31d/transfer_results.json"
FIXTURES_DIR = ROOT / "fixtures/task31b"
FIXTURES_SHA256_PATH = FIXTURES_DIR / "sha256.json"

# Frozen Protocol & Security Bounds
FROZEN_GAMMA: float = 5 * math.pi / 8
FROZEN_BETA: float = 15 * math.pi / 8
FROZEN_P: int = 1

ALLOWED_FIXTURES: tuple[str, ...] = ("fixture_05", "fixture_18", "fixture_29")
ALLOWED_SHOT_BUDGETS: tuple[int, ...] = (256, 4096)
ALLOWED_REPEAT: int = 0
MAX_RUNS: int = 6
MAX_TOTAL_SHOTS: int = 13056

PER_RUN_TIMEOUT_SEC: float = DEFAULT_RUN_TIMEOUT_SEC  # 30.0s
TOTAL_WATCHDOG_SEC: float = DEFAULT_TOTAL_WATCHDOG_SEC  # 180.0s
MEMORY_LIMIT_BYTES: int = DEFAULT_MAX_RSS_BYTES  # 1 GiB

EXPECTED_QUBITS: dict[str, int] = {
    "fixture_05": 7,
    "fixture_18": 12,
    "fixture_29": 18,
}

EXPECTED_SLOTS: dict[str, int] = {
    "fixture_05": 5,
    "fixture_18": 18,
    "fixture_29": 29,
}

TASK31D_EXPECTED_SHA256: str = "207f06b2b3e304671691d68666585dbae89a089607cb643d860bdca322d8f470"

# Explicit human authorization token for Gate G-M3-1B-PILOT
PILOT_AUTHORIZATION_TOKEN: str = "G-M3-1B-PILOT:HUMAN_APPROVED_20261015"



class PilotSecurityError(RuntimeError):
    """Raised when pilot allowlists, budgets, or security boundaries are violated."""
    pass


class PilotIntegrityError(RuntimeError):
    """Raised when SHA-256 digests, fixtures, or references fail verification."""
    pass


def compute_pilot_seed(slot: int, K: int, r: int = 0) -> int:
    """Derive deterministic seed matching canonical M3 protocol scheme.

    Formula: Seed(slot, K, r) = 20261015 + 10000 * slot + 100 * round(log2(K)) + r
    """
    if K not in ALLOWED_SHOT_BUDGETS:
        raise PilotSecurityError(f"Shot budget {K} not in allowlist {ALLOWED_SHOT_BUDGETS}")
    if r != ALLOWED_REPEAT:
        raise PilotSecurityError(f"Repeat index {r} != {ALLOWED_REPEAT}")
    log2_k = int(round(math.log2(K)))
    return 20261015 + 10000 * slot + 100 * log2_k + r


def get_canonical_seed_table() -> dict[tuple[str, int], int]:
    """Return precomputed canonical seed table for all 6 pilot runs."""
    table = {}
    for fix_id in ALLOWED_FIXTURES:
        slot = EXPECTED_SLOTS[fix_id]
        for k in ALLOWED_SHOT_BUDGETS:
            table[(fix_id, k)] = compute_pilot_seed(slot, k, ALLOWED_REPEAT)
    return table


def verify_input_integrity() -> dict[str, Any]:
    """Verify byte-for-byte SHA-256 of Task 31D results and canonical fixtures."""
    # 1. Verify Task 31D results dataset
    if not TASK31D_RESULTS_PATH.exists():
        raise PilotIntegrityError(f"Task 31D results dataset missing: {TASK31D_RESULTS_PATH}")
    task31d_bytes = TASK31D_RESULTS_PATH.read_bytes()
    task31d_sha256 = hashlib.sha256(task31d_bytes).hexdigest()
    if task31d_sha256 != TASK31D_EXPECTED_SHA256:
        raise PilotIntegrityError(
            f"Task 31D results SHA-256 mismatch: expected {TASK31D_EXPECTED_SHA256}, got {task31d_sha256}"
        )

    # 2. Verify Task 31B SHA-256 manifest
    if not FIXTURES_SHA256_PATH.exists():
        raise PilotIntegrityError(f"Task 31B sha256.json manifest missing: {FIXTURES_SHA256_PATH}")
    manifest = json.loads(FIXTURES_SHA256_PATH.read_text(encoding="utf-8"))

    # 3. Verify target fixtures
    fixture_hashes = {}
    for fix_id in ALLOWED_FIXTURES:
        if fix_id not in manifest:
            raise PilotIntegrityError(f"Fixture {fix_id} not in sha256.json manifest")
        cpath = FIXTURES_DIR / fix_id / "canonical.json"
        if not cpath.exists():
            raise PilotIntegrityError(f"Fixture canonical.json missing for {fix_id}: {cpath}")
        raw_bytes = cpath.read_bytes()
        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        expected_file_hash = manifest[fix_id]["files"]["canonical.json"]
        if file_hash != expected_file_hash:
            raise PilotIntegrityError(
                f"File hash mismatch for {fix_id}: expected {expected_file_hash}, got {file_hash}"
            )
        fixture_hashes[fix_id] = file_hash

    return {
        "task31d_results_sha256": task31d_sha256,
        "fixtures_verified": fixture_hashes,
    }


def load_pilot_fixture(fixture_id: str) -> dict[str, Any]:
    """Load and validate a single canonical pilot fixture."""
    if fixture_id not in ALLOWED_FIXTURES:
        raise PilotSecurityError(f"Fixture {fixture_id} not in pilot allowlist: {ALLOWED_FIXTURES}")

    cpath = FIXTURES_DIR / fixture_id / "canonical.json"
    if not cpath.exists():
        raise PilotIntegrityError(f"Fixture file missing: {cpath}")

    payload = json.loads(cpath.read_text(encoding="utf-8"))
    meta = payload.get("metadata", {})
    slot = meta.get("slot")
    qubits = meta.get("n_qubits")

    if slot != EXPECTED_SLOTS[fixture_id]:
        raise PilotIntegrityError(
            f"Fixture slot mismatch for {fixture_id}: expected {EXPECTED_SLOTS[fixture_id]}, got {slot}"
        )
    if qubits != EXPECTED_QUBITS[fixture_id]:
        raise PilotIntegrityError(
            f"Fixture qubit count mismatch for {fixture_id}: expected {EXPECTED_QUBITS[fixture_id]}, got {qubits}"
        )

    return payload


def qiskit_bitstring_to_mask(bitstring: str) -> int:
    """Convert Qiskit measurement bitstring to integer mask.

    Qiskit bitstring order: c[n-1]...c[1]c[0] (little-endian, c[0] rightmost).
    Integer mask bit i represents qubit/clbit i: (mask >> i) & 1.
    int(bitstring, 2) matches this indexing exactly.
    """
    clean = bitstring.replace(" ", "")
    return int(clean, 2)


def mask_to_qiskit_bitstring(mask: int, n: int) -> str:
    """Convert integer mask to Qiskit-ordered bitstring with length n."""
    return format(mask, f"0{n}b")


def decode_mask_to_schedule(
    mask: int,
    variables: list[tuple[str, str, int, int]],
    jobs: list[str],
) -> list[dict[str, Any]] | None:
    """Decode an integer mask into a scheduling solution if valid one-hot.

    Returns None if one-hot constraint is violated (leakage/invalid subspace).
    """
    # Group variables by job
    job_indices: dict[str, list[int]] = {j: [] for j in jobs}
    for i, var in enumerate(variables):
        job_indices[var[0]].append(i)

    schedule: list[dict[str, Any]] = []
    for job, indices in job_indices.items():
        set_in_group = [idx for idx in indices if (mask >> idx) & 1]
        if len(set_in_group) != 1:
            # One-hot violation: not exactly one candidate chosen for this job
            return None
        chosen_var = variables[set_in_group[0]]
        schedule.append(
            {
                "job_id": chosen_var[0],
                "machine_id": chosen_var[1],
                "start_time": chosen_var[2],
                "completion_time": chosen_var[3],
            }
        )

    return schedule


def verify_schedule_with_oracle(problem: dict[str, Any], schedule: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    """Verify schedule feasibility using the independent classical pilot oracle."""
    errors = check_schedule(problem, schedule)
    return len(errors) == 0, errors


def compute_wilson_score_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Compute Wilson score 95% confidence interval for empirical proportion."""
    if total <= 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    spread = z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total) / denom
    lower = max(0.0, center - spread)
    upper = min(1.0, center + spread)
    if successes == total or upper >= 1.0 - 1e-15:
        upper = 1.0
    if successes == 0 or lower <= 1e-15:
        lower = 0.0
    return lower, upper


def account_shot_counts(
    counts: dict[str, int],
    variables: list[tuple[str, str, int, int]],
    problem: dict[str, Any],
    feasible_masks: set[int],
    total_shots: int,
) -> dict[str, Any]:
    """Perform rigorous, complete accounting of all measurement shots."""
    sum_shots = sum(counts.values())
    if sum_shots != total_shots:
        raise PilotIntegrityError(f"Shot accounting discrepancy: sum(counts)={sum_shots} != total_shots={total_shots}")

    feasible_shots = 0
    infeasible_onehot_shots = 0
    leakage_shots = 0

    for bs, cnt in counts.items():
        mask = qiskit_bitstring_to_mask(bs)
        schedule = decode_mask_to_schedule(mask, variables, problem["jobs"])
        if schedule is None:
            leakage_shots += cnt
        else:
            # Independent oracle check
            is_feasible, _ = verify_schedule_with_oracle(problem, schedule)
            # Cross-check against feasible_masks
            in_set = mask in feasible_masks
            if is_feasible != in_set:
                raise PilotIntegrityError(
                    f"Oracle and mask set discrepancy on mask {mask}: oracle={is_feasible}, set={in_set}"
                )

            if is_feasible:
                feasible_shots += cnt
            else:
                infeasible_onehot_shots += cnt

    # Check conservation
    if feasible_shots + infeasible_onehot_shots + leakage_shots != total_shots:
        raise PilotIntegrityError("Shot conservation violated during classification.")

    p_feasible = feasible_shots / total_shots
    p_leakage = leakage_shots / total_shots
    wilson_low, wilson_high = compute_wilson_score_interval(feasible_shots, total_shots)

    return {
        "total_shots": total_shots,
        "feasible_shots": feasible_shots,
        "infeasible_onehot_shots": infeasible_onehot_shots,
        "leakage_shots": leakage_shots,
        "empirical_p_feasible": p_feasible,
        "empirical_p_leakage": p_leakage,
        "wilson_ci_95": [wilson_low, wilson_high],
    }


# --- QAOA Circuit Synthesis & Aer Adapter ---

def ising(model: dict[str, Any]) -> tuple[float, list[float], dict[tuple[int, int], float]]:
    """Convert QUBO formulation to Ising Hamiltonian.

    E(x) = offset + sum(h_i Z_i) + sum(J_ij Z_i Z_j), with x_i = (1 - Z_i)/2.
    """
    h = [-a / 2.0 for a in model["linear"]]
    offset = float(model["constant"]) + sum(model["linear"]) / 2.0
    couplings: dict[tuple[int, int], float] = {}
    for (i, j), b in model["quadratic"].items():
        offset += b / 4.0
        h[i] -= b / 4.0
        h[j] -= b / 4.0
        couplings[(i, j)] = b / 4.0
    return offset, h, couplings


def ising_energy(
    mask: int,
    offset: float,
    h: list[float],
    couplings: dict[tuple[int, int], float],
) -> float:
    """Evaluate Ising energy for a computational basis mask: x_i = (mask >> i) & 1, z_i = 1 - 2*x_i."""
    n = len(h)
    z = [1 - 2 * ((mask >> i) & 1) for i in range(n)]
    return offset + sum(h[i] * z[i] for i in range(n)) + sum(
        val * z[i] * z[j] for (i, j), val in couplings.items()
    )


def edges_for(groups: list[tuple[int, ...]]) -> list[tuple[int, int]]:
    """Compute ring mixer edges for each one-hot variable group."""
    return [
        (group[k], group[(k + 1) % len(group)])
        for group in groups
        for k in range(len(group) if len(group) > 2 else 1)
    ]


def build_initial_w_state_circuit(n: int, groups: list[tuple[int, ...]]) -> QuantumCircuit:
    """Construct circuit preparing the exact uniform one-hot superposition over groups."""
    circuit = QuantumCircuit(n)
    for group in groups:
        gl = len(group)
        for position, qubit in enumerate(group[:-1]):
            angle = 2 * math.asin(1 / math.sqrt(gl - position))
            if position == 0:
                circuit.ry(angle, qubit)
            else:
                for previous in group[:position]:
                    circuit.x(previous)
                circuit.append(
                    qiskit.circuit.library.RYGate(angle).control(position, annotated=False),
                    [*group[:position], qubit],
                )
                for previous in group[:position]:
                    circuit.x(previous)
        for previous in group[:-1]:
            circuit.x(previous)
        circuit.mcx(list(group[:-1]), group[-1])
        for previous in group[:-1]:
            circuit.x(previous)
    return circuit


def build_cost_circuit(
    n: int,
    offset: float,
    h: list[float],
    couplings: dict[tuple[int, int], float],
    gamma: float,
) -> QuantumCircuit:
    """Construct problem Hamiltonian phase evolution circuit: exp(-i * gamma * H_C).

    H_C = offset * I + sum(h_i * Z_i) + sum(J_ij * Z_i * Z_j)
    RZ(theta) = exp(-i * theta/2 * Z) => theta = 2 * gamma * h_i
    CX - RZ(2 * gamma * J_ij) - CX => exp(-i * gamma * J_ij * Z_i * Z_j)
    Global phase gets -gamma * offset
    """
    circuit = QuantumCircuit(n)
    circuit.global_phase -= gamma * offset
    for i, val in enumerate(h):
        if abs(val) > 1e-15:
            circuit.rz(2 * gamma * val, i)
    for (i, j), val in sorted(couplings.items()):
        if abs(val) > 1e-15:
            circuit.cx(i, j)
            circuit.rz(2 * gamma * val, j)
            circuit.cx(i, j)
    return circuit


def build_mixer_circuit(n: int, edges: list[tuple[int, int]], beta: float) -> QuantumCircuit:
    """Construct one-hot preserving XY ring mixer circuit."""
    circuit = QuantumCircuit(n)
    for i, j in edges:
        circuit.rxx(beta, i, j)
        circuit.ryy(beta, i, j)
    return circuit


def build_qaoa_circuit(
    problem: dict[str, Any],
    threshold_T: int,
    gamma: float = FROZEN_GAMMA,
    beta: float = FROZEN_BETA,
    p: int = FROZEN_P,
) -> tuple[QuantumCircuit, dict[str, Any]]:
    """Assemble complete p=1 XY-QAOA circuit with measurement for given fixture."""
    if p != FROZEN_P:
        raise PilotSecurityError(f"Depth p={p} != FROZEN_P={FROZEN_P}")
    if abs(gamma - FROZEN_GAMMA) > 1e-12:
        raise PilotSecurityError(f"Gamma {gamma} != FROZEN_GAMMA={FROZEN_GAMMA}")
    if abs(beta - FROZEN_BETA) > 1e-12:
        raise PilotSecurityError(f"Beta {beta} != FROZEN_BETA={FROZEN_BETA}")

    cand_list = candidates(problem, threshold_T)
    n = len(cand_list)
    model = build(problem, threshold_T)

    groups = [
        tuple(i for i, row in enumerate(model["variables"]) if row[0] == job)
        for job in problem["jobs"]
    ]
    edges = edges_for(groups)
    offset, h, couplings = ising(model)

    # 1. Initial W-state
    circuit = build_initial_w_state_circuit(n, groups)

    # 2. Cost evolution exp(-i * gamma * H_C)
    cost_circ = build_cost_circuit(n, offset, h, couplings, gamma)
    circuit.compose(cost_circ, inplace=True)

    # 3. XY ring mixer exp(-i * beta * H_M)
    mix_circ = build_mixer_circuit(n, edges, beta)
    circuit.compose(mix_circ, inplace=True)

    # 4. Measurement
    circuit.measure_all()

    meta = {
        "n_qubits": n,
        "variables": model["variables"],
        "mixer_groups": groups,
        "mixer_edges": edges,
        "ising_offset": offset,
        "ising_h": h,
        "ising_couplings": couplings,
        "num_gates": sum(circuit.count_ops().values()),
        "depth": circuit.depth(),
    }
    return circuit, meta


def verify_ising_qubo_equivalence(problem: dict[str, Any], threshold_T: int) -> float:
    """Statically verify that Ising energy equals QUBO energy across all basis states."""
    model = build(problem, threshold_T)
    offset, h, couplings = ising(model)
    n = len(model["variables"])
    max_dev = max(
        abs(energy(model, mask) - ising_energy(mask, offset, h, couplings))
        for mask in range(1 << n)
    )
    if max_dev > 1e-12:
        raise PilotIntegrityError(f"QUBO vs Ising energy mismatch: max deviation {max_dev} > 1e-12")
    return float(max_dev)


def execute_aer_shot_run(
    run_config: dict[str, Any],
    problem: dict[str, Any],
    threshold_T: int,
    feasible_masks: set[int],
    *,
    capability_token: str | None = None,
    enforce_authorization_lock: bool = True,
) -> dict[str, Any]:
    """Execute a single Aer shot simulation run under strict security guard.

    THIS FUNCTION WILL FAIL CLOSED AND REFUSE EXECUTION UNLESS EXPLICITLY AUTHORIZED.
    Current Gate G-M3-1B-PILOT status is strictly SIMULATION_NOT_AUTHORIZED.
    """
    if enforce_authorization_lock or capability_token != PILOT_AUTHORIZATION_TOKEN:
        raise PilotSecurityError(
            "Aer shot execution is strictly UNAUTHORIZED under Gate G-M3-1B-PILOT (Status: SIMULATION_NOT_AUTHORIZED). "
            "Approval of Gate G-M3-1B by Human Operator and Research Auditor is required."
        )

    # Validate configuration against allowlists
    fix_id = run_config.get("fixture_id")
    if fix_id not in ALLOWED_FIXTURES:
        raise PilotSecurityError(f"Fixture {fix_id} not in allowlist {ALLOWED_FIXTURES}")
    k = run_config.get("shot_budget_K")
    if k not in ALLOWED_SHOT_BUDGETS:
        raise PilotSecurityError(f"Shot budget {k} not in allowlist {ALLOWED_SHOT_BUDGETS}")
    rep = run_config.get("repeat_r")
    if rep != ALLOWED_REPEAT:
        raise PilotSecurityError(f"Repeat {rep} != {ALLOWED_REPEAT}")
    slot = run_config.get("slot", EXPECTED_SLOTS.get(fix_id))
    expected_seed = compute_pilot_seed(slot, k, rep)
    seed = run_config.get("seed")
    if seed != expected_seed:
        raise PilotSecurityError(f"Seed {seed} != expected {expected_seed}")

    # Build QAOA circuit
    circuit, meta = build_qaoa_circuit(problem, threshold_T)

    # Initialize AerSimulator (strictly gated)
    from qiskit_aer import AerSimulator

    simulator = AerSimulator(method="statevector", seed_simulator=seed)
    # Decompose circuit to unroll high-level control gates for Aer assembly
    sim_circuit = circuit.decompose()
    job = simulator.run(sim_circuit, shots=k)
    result = job.result()
    counts = result.get_counts()

    # Full shot accounting
    accounting = account_shot_counts(
        counts=counts,
        variables=meta["variables"],
        problem=problem,
        feasible_masks=feasible_masks,
        total_shots=k,
    )

    return {
        "run_id": run_config.get("run_id"),
        "fixture_id": fix_id,
        "slot": slot,
        "n_qubits": meta["n_qubits"],
        "shot_budget_K": k,
        "repeat_r": rep,
        "seed": seed,
        "counts": counts,
        "accounting": accounting,
        "circuit_depth": meta["depth"],
        "circuit_num_gates": meta["num_gates"],
    }


def generate_pilot_plan() -> dict[str, Any]:
    """Generate canonical pilot plan containing exactly 6 runs and 13,056 shots."""
    runs = []
    run_idx = 1
    total_shots = 0

    for fix_id in ALLOWED_FIXTURES:
        slot = EXPECTED_SLOTS[fix_id]
        qubits = EXPECTED_QUBITS[fix_id]
        for k in ALLOWED_SHOT_BUDGETS:
            seed = compute_pilot_seed(slot, k, ALLOWED_REPEAT)
            runs.append(
                {
                    "run_id": f"run_{run_idx:02d}",
                    "fixture_id": fix_id,
                    "slot": slot,
                    "n_qubits": qubits,
                    "shot_budget_K": k,
                    "repeat_r": ALLOWED_REPEAT,
                    "seed": seed,
                    "timeout_sec": PER_RUN_TIMEOUT_SEC,
                }
            )
            total_shots += k
            run_idx += 1

    return {
        "milestone": "M3",
        "task": "Task 1B Pilot",
        "algorithm": {
            "name": "fixed_angle_xy_qaoa",
            "p": FROZEN_P,
            "gamma": FROZEN_GAMMA,
            "beta": FROZEN_BETA,
        },
        "resource_limits": {
            "max_runs": MAX_RUNS,
            "max_total_shots": MAX_TOTAL_SHOTS,
            "per_run_timeout_sec": PER_RUN_TIMEOUT_SEC,
            "total_watchdog_sec": TOTAL_WATCHDOG_SEC,
            "max_rss_bytes": MEMORY_LIMIT_BYTES,
        },
        "total_runs": len(runs),
        "total_shots": total_shots,
        "runs": runs,
    }


def validate_pilot_plan(plan: dict[str, Any]) -> None:
    """Validate that pilot plan strictly satisfies all security and resource bounds."""
    runs = plan.get("runs", [])
    if len(runs) > MAX_RUNS:
        raise PilotSecurityError(f"Plan exceeds run ceiling: {len(runs)} > {MAX_RUNS}")

    seen_runs = set()
    total_shots = 0
    for r in runs:
        fix = r.get("fixture_id")
        k = r.get("shot_budget_K")
        rep = r.get("repeat_r")
        seed = r.get("seed")
        slot = r.get("slot")

        if fix not in ALLOWED_FIXTURES:
            raise PilotSecurityError(f"Fixture {fix} not in allowlist {ALLOWED_FIXTURES}")
        if k not in ALLOWED_SHOT_BUDGETS:
            raise PilotSecurityError(f"Shot budget {k} not in allowlist {ALLOWED_SHOT_BUDGETS}")
        if rep != ALLOWED_REPEAT:
            raise PilotSecurityError(f"Repeat {rep} != {ALLOWED_REPEAT}")
        if slot != EXPECTED_SLOTS[fix]:
            raise PilotSecurityError(f"Slot {slot} mismatch for {fix}")

        expected_seed = compute_pilot_seed(slot, k, rep)
        if seed != expected_seed:
            raise PilotSecurityError(f"Seed {seed} != expected {expected_seed} for {fix}, K={k}")

        key = (fix, k, rep)
        if key in seen_runs:
            raise PilotSecurityError(f"Duplicate run configuration: {key}")
        seen_runs.add(key)
        total_shots += k

    if total_shots > MAX_TOTAL_SHOTS:
        raise PilotSecurityError(f"Plan exceeds total shot ceiling: {total_shots} > {MAX_TOTAL_SHOTS}")


def run_pilot(
    plan: dict[str, Any] | None = None,
    *,
    dry_run: bool = True,
    authorize_simulation: bool = False,
    execute: bool = False,
    authorization_token: str | None = None,
) -> dict[str, Any]:
    """Execute Task 1B Pilot under strict security rules.

    DEFAULT BEHAVIOR: Dry-run only. Zero Aer simulation executed.
    Real simulation requires explicit human authorization and future gate unlocking.
    """
    # 1. Input integrity check
    integrity = verify_input_integrity()

    # 2. Plan generation & validation
    pilot_plan = plan or generate_pilot_plan()
    validate_pilot_plan(pilot_plan)

    # 3. Host cgroup v2 environment inspection
    cgroup_env = inspect_cgroup_environment()

    # 4. Dry-run mode enforcement
    if dry_run or not execute or not authorize_simulation:
        return {
            "verdict": "READY",
            "execution_mode": "DRY_RUN",
            "simulation_authorized": False,
            "gate": "G-M3-1B-PILOT / IMPLEMENTATION_PREPARATION",
            "status": "SIMULATION_NOT_AUTHORIZED",
            "integrity_verification": integrity,
            "pilot_plan": pilot_plan,
            "cgroup_environment": cgroup_env,
            "shots_executed": 0,
            "runs_executed": 0,
            "message": "Dry-run completed successfully. All allowlists and integrity checks passed. Simulation not authorized.",
        }

    # 5. Fail-closed: Real simulation requires explicit matching authorization token
    if authorization_token != PILOT_AUTHORIZATION_TOKEN:
        raise PilotSecurityError(
            "Simulation execution is strictly UNAUTHORIZED under Gate G-M3-1B-PILOT (Status: SIMULATION_NOT_AUTHORIZED). "
            "Approval of Gate G-M3-1B by Human Operator and Research Auditor is required."
        )

    # 6. Fail-closed cgroup v2 verification
    if cgroup_env.get("delegation_status") != "DELEGATION_AVAILABLE":
        raise PilotSecurityError(
            "Cgroup v2 delegation is unavailable; cannot enforce physical RSS ceiling. Simulation blocked."
        )

    # 7. Execute controlled pilot runs under resource guards
    import qiskit_aer
    from experiments.task29b.offline import candidates, oracle

    task31d_payload = json.loads(TASK31D_RESULTS_PATH.read_text(encoding="utf-8"))
    task31d_fixtures = task31d_payload.get("fixtures", {})

    watchdog = CampaignWatchdog(TOTAL_WATCHDOG_SEC)
    watchdog.start()
    cgroup_mgr = CgroupV2Manager()

    runs_completed = []
    total_shots_executed = 0

    for run_cfg in pilot_plan["runs"]:
        watchdog.check()
        fix_id = run_cfg["fixture_id"]
        k = run_cfg["shot_budget_K"]

        fixture_payload = load_pilot_fixture(fix_id)
        problem = fixture_payload["problem"]
        threshold_t = fixture_payload["threshold_T"]

        cands = candidates(problem, threshold_t)
        indep = oracle(problem, threshold_t, cands)
        feasible_masks = set(indep["feasible_masks"])

        # Execute single run inside isolated, cgroup v2-guarded subprocess
        guarded_res = run_guarded_computation(
            target_fn=execute_aer_shot_run,
            args=(run_cfg, problem, threshold_t, feasible_masks),
            kwargs={
                "capability_token": authorization_token,
                "enforce_authorization_lock": False,
            },
            timeout_sec=PER_RUN_TIMEOUT_SEC,
            watchdog=watchdog,
            max_rss_bytes=MEMORY_LIMIT_BYTES,
            enforce_cgroup=True,
            cgroup_manager=cgroup_mgr,
        )

        run_output = guarded_res["result"]
        run_output["telemetry"] = {
            "wall_time_sec": guarded_res["wall_time_sec"],
            "peak_rss_bytes": guarded_res["peak_rss_bytes"],
            "peak_rss_kib": guarded_res["peak_rss_kib"],
            "exit_code": guarded_res["exit_code"],
            "termination_signal": guarded_res["termination_signal"],
            "terminal_status": guarded_res["terminal_status"],
        }

        # Compare with Task 31D ideal reference
        ideal_data = task31d_fixtures.get(fix_id, {})
        ideal_p_f = ideal_data.get("p_feasible_qaoa")
        obs_p_f = run_output["accounting"]["empirical_p_feasible"]
        diff_p_f = (obs_p_f - ideal_p_f) if ideal_p_f is not None else None

        wilson_low, wilson_high = run_output["accounting"]["wilson_ci_95"]
        covers = (wilson_low <= ideal_p_f <= wilson_high) if ideal_p_f is not None else False

        run_output["comparison"] = {
            "task31d_ideal_p_f": ideal_p_f,
            "task31d_p_uniform": ideal_data.get("p_uniform"),
            "observed_p_f": obs_p_f,
            "delta_vs_ideal": diff_p_f,
            "wilson_ci_95": [wilson_low, wilson_high],
            "covers_ideal": covers,
        }

        # Verify conservation
        acc = run_output["accounting"]
        if acc["feasible_shots"] + acc["infeasible_onehot_shots"] + acc["leakage_shots"] != k:
            raise PilotIntegrityError(f"Shot conservation failed for {run_cfg['run_id']}")

        runs_completed.append(run_output)
        total_shots_executed += k

    total_campaign_wall_time = watchdog.elapsed()

    return {
        "verdict": "PASS",
        "gate": "G-M3-1B-PILOT / SIMULATION_EXECUTION",
        "execution_mode": "REAL_AER_SIMULATION",
        "simulation_authorized": True,
        "authorization_scope": {
            "authority": "HUMAN_APPROVED — LIMITED LOCAL AER PILOT",
            "fixtures": list(ALLOWED_FIXTURES),
            "shot_budgets": list(ALLOWED_SHOT_BUDGETS),
            "allowed_repeat": ALLOWED_REPEAT,
            "max_runs": MAX_RUNS,
            "max_total_shots": MAX_TOTAL_SHOTS,
            "actual_runs": len(runs_completed),
            "actual_total_shots": total_shots_executed,
        },
        "integrity_verification": integrity,
        "campaign_telemetry": {
            "total_wall_time_sec": total_campaign_wall_time,
            "watchdog_limit_sec": TOTAL_WATCHDOG_SEC,
            "peak_rss_kib_across_runs": max(r["telemetry"]["peak_rss_kib"] for r in runs_completed),
            "all_runs_clean_exit": all(r["telemetry"]["exit_code"] == 0 for r in runs_completed),
        },
        "qiskit_version": str(getattr(qiskit, "__version__", "unknown")),
        "aer_version": str(getattr(qiskit_aer, "__version__", "unknown")),
        "runs": runs_completed,
    }


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="M3 Task 1B Pilot: Controlled Aer Shot Sampling Infrastructure")
    parser.add_argument("--dry-run", action="store_true", default=False, help="Perform dry-run without simulation")
    parser.add_argument("--execute", action="store_true", default=False, help="Attempt execution (blocked without authorization)")
    parser.add_argument("--authorize-simulation", action="store_true", default=False, help="Explicit authorization flag")
    parser.add_argument("--authorization-token", type=str, default=None, help="Explicit authorization token")
    parser.add_argument("--json", action="store_true", default=False, help="Output machine-readable JSON")
    cli_args = parser.parse_args()

    is_dry_run = True if not cli_args.execute else cli_args.dry_run

    try:
        result = run_pilot(
            dry_run=is_dry_run,
            authorize_simulation=cli_args.authorize_simulation,
            execute=cli_args.execute,
            authorization_token=cli_args.authorization_token,
        )
        if cli_args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"VERDICT: {result['verdict']}")
            print(f"EXECUTION MODE: {result['execution_mode']}")
            print(f"GATE: {result['gate']}")
            print(f"STATUS: {result.get('status', result['verdict'])}")
            if 'pilot_plan' in result:
                print(f"TOTAL RUNS IN PLAN: {result['pilot_plan']['total_runs']}")
                print(f"TOTAL SHOTS IN PLAN: {result['pilot_plan']['total_shots']}")
            elif 'authorization_scope' in result:
                print(f"ACTUAL RUNS: {result['authorization_scope']['actual_runs']}")
                print(f"ACTUAL TOTAL SHOTS: {result['authorization_scope']['actual_total_shots']}")
            print(f"SHOTS EXECUTED: {result.get('shots_executed', result.get('authorization_scope', {}).get('actual_total_shots', 0))}")
            if 'cgroup_environment' in result:
                print(f"CGROUP DELEGATION: {result['cgroup_environment']['delegation_status']}")
            print(f"MESSAGE: {result.get('message', 'Pilot execution completed successfully.')}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
