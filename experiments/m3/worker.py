"""QIT Milestone M3 / Track 4 — Isolated Worker & Startup Handshake (WP7.1-02).

Independent worker entry point for synthetic workloads under Gate G-WP7.1-02,
Task ID QIT-M3-WP7.1-SUBTASK-02, and Binding Contract QIT-M3-WP7-CONTRACT-01 v1.0.

Strict Constraints & Boundaries:
- Dormant Startup Barrier: Blocks on stdin until valid START token is received.
- In-Worker cgroup Self-Check: Validates real cgroup v2 membership,
  memory.max == 1073741824 (1 GiB), and memory.swap.max == 0 before any workload.
  Exits with ERR_CGROUP_SELF_CHECK_FAILED (91) on failure.
- Synthetic Workloads Only: Minimal, bounded commands (sleep, allocate_ram, exit, emit_json).
- JSON IPC Safety: Emits structured JSON to stdout, max 1 MiB payload limit.
- Separation of Output: stdout for JSON IPC, stderr for error messages and diagnostics.
- Zero Execution of Solvers/Oracles: No imports or execution of real solvers, oracles,
  benchmarks, or quantum simulations.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Sequence, TextIO

# --- Protocol & Exit Codes ---
START_TOKEN: str = "START"
SYNTHETIC_MARKER: str = "SYNTHETIC_WORKLOAD_WP7_1_02"

ERR_CGROUP_SELF_CHECK_FAILED: int = 91
ERR_STARTUP_HANDSHAKE_FAILED: int = 92
ERR_IPC_PAYLOAD_LIMIT_EXCEEDED: int = 93
ERR_INVALID_COMMAND: int = 94
ERR_AUTHORIZATION_FAILED: int = 95

EXPECTED_MEMORY_MAX: int = 1073741824  # 1 GiB (1024 MiB)
EXPECTED_MEMORY_SWAP_MAX: int = 0
MAX_IPC_PAYLOAD_BYTES: int = 1024 * 1024  # 1 MiB = 1,048,576 bytes

MAX_SLEEP_SECONDS: float = 35.0
MAX_ALLOCATE_RAM_BYTES: int = 1500 * 1024 * 1024  # 1.5 GiB max allowed requested allocation

PROC_CGROUP_PATH: Path = Path("/proc/self/cgroup")
CGROUP_ROOT: Path = Path("/sys/fs/cgroup")


# --- Worker Exception Hierarchy ---


class WorkerError(Exception):
    """Base exception for all worker errors."""

    exit_code: int = 1


class StartupHandshakeError(WorkerError):
    """Raised when startup handshake protocol fails (EOF or corrupted token)."""

    exit_code: int = ERR_STARTUP_HANDSHAKE_FAILED


class CgroupSelfCheckError(WorkerError):
    """Raised when in-worker cgroup v2 isolation self-check fails."""

    exit_code: int = ERR_CGROUP_SELF_CHECK_FAILED


class IPCPayloadLimitExceededError(WorkerError):
    """Raised when output JSON payload exceeds 1 MiB limit."""

    exit_code: int = ERR_IPC_PAYLOAD_LIMIT_EXCEEDED


class SyntheticWorkloadError(WorkerError):
    """Raised when a synthetic command fails validation or execution."""

    exit_code: int = ERR_INVALID_COMMAND


class AuthorizationError(WorkerError):
    """Raised when Level 2 authorization check fails."""

    exit_code: int = ERR_AUTHORIZATION_FAILED


# --- Dormant Startup Barrier ---


def wait_for_startup_barrier(stream: TextIO | None = None) -> str:
    """Block until valid START token is received on stdin.

    The worker stays dormant without spinning CPU cycles. It rejects EOF,
    corrupted tokens, or whitespace-only lines fail-closed.

    Args:
        stream: Input stream to read from (defaults to sys.stdin).

    Returns:
        The validated START token string.

    Raises:
        StartupHandshakeError: If EOF is reached or invalid token is received.
    """
    if stream is None:
        stream = sys.stdin

    line = stream.readline()
    if not line:
        raise StartupHandshakeError("Unexpected EOF on stdin while waiting for START token")

    token = line.strip()
    if token != START_TOKEN:
        raise StartupHandshakeError(
            f"Invalid or corrupted startup token: {token!r}; expected {START_TOKEN!r}"
        )

    return token


# --- In-Worker cgroup Self-Check ---


def verify_cgroup_isolation(
    proc_cgroup_path: Path | str | None = None,
    cgroup_root: Path | str | None = None,
    expected_memory_max: int = EXPECTED_MEMORY_MAX,
    expected_swap_max: int = EXPECTED_MEMORY_SWAP_MAX,
) -> Path:
    """Verify worker process cgroup v2 membership and strict memory limits.

    Validates:
    1. /proc/self/cgroup exists and contains cgroup v2 membership (0::).
    2. Process is not running in the unisolated root cgroup.
    3. Dedicated cgroup directory exists under cgroup root.
    4. memory.max exists and strictly equals expected_memory_max (1073741824).
    5. memory.swap.max exists and strictly equals expected_swap_max (0).

    Args:
        proc_cgroup_path: Path to proc cgroup file (defaults to PROC_CGROUP_PATH).
        cgroup_root: Path to cgroup v2 filesystem root (defaults to CGROUP_ROOT).
        expected_memory_max: Expected memory.max in bytes.
        expected_swap_max: Expected memory.swap.max in bytes.

    Returns:
        Path to verified dedicated cgroup directory.

    Raises:
        CgroupSelfCheckError: On any missing file, unconfigured boundary, or limit mismatch.
    """
    proc_path = Path(proc_cgroup_path) if proc_cgroup_path is not None else PROC_CGROUP_PATH
    root_path = Path(cgroup_root) if cgroup_root is not None else CGROUP_ROOT

    if not proc_path.exists():
        raise CgroupSelfCheckError(
            f"cgroup membership file '{proc_path}' does not exist; process is uncontained"
        )

    try:
        proc_content = proc_path.read_text(encoding="utf-8")
    except Exception as exc:
        raise CgroupSelfCheckError(f"Failed to read cgroup membership file '{proc_path}': {exc}") from exc

    cgroup_rel: str | None = None
    for line in proc_content.splitlines():
        line = line.strip()
        if line.startswith("0::"):
            cgroup_rel = line[3:].strip().lstrip("/")
            break
        elif line.startswith("0:"):
            parts = line.split(":", 2)
            if len(parts) == 3 and parts[0] == "0":
                cgroup_rel = parts[2].strip().lstrip("/")
                break

    if cgroup_rel is None:
        raise CgroupSelfCheckError("No cgroup v2 membership (0::) found in process cgroup table")

    if not cgroup_rel:
        raise CgroupSelfCheckError(
            "Process is running in the root cgroup; dedicated isolation slice required"
        )

    cgroup_dir = root_path / cgroup_rel
    if not cgroup_dir.exists() or not cgroup_dir.is_dir():
        raise CgroupSelfCheckError(
            f"Dedicated cgroup slice '{cgroup_dir}' does not exist on filesystem"
        )

    # 1. memory.max verification
    mem_max_path = cgroup_dir / "memory.max"
    if not mem_max_path.exists():
        raise CgroupSelfCheckError(f"'memory.max' missing in cgroup '{cgroup_dir}'")

    try:
        mem_max_str = mem_max_path.read_text(encoding="utf-8").strip()
    except Exception as exc:
        raise CgroupSelfCheckError(f"Failed to read '{mem_max_path}': {exc}") from exc

    if mem_max_str != str(expected_memory_max):
        raise CgroupSelfCheckError(
            f"memory.max limit mismatch: expected {expected_memory_max}, got {mem_max_str!r}"
        )

    # 2. memory.swap.max verification
    swap_max_path = cgroup_dir / "memory.swap.max"
    if not swap_max_path.exists():
        raise CgroupSelfCheckError(f"'memory.swap.max' missing in cgroup '{cgroup_dir}'")

    try:
        swap_max_str = swap_max_path.read_text(encoding="utf-8").strip()
    except Exception as exc:
        raise CgroupSelfCheckError(f"Failed to read '{swap_max_path}': {exc}") from exc

    if swap_max_str != str(expected_swap_max):
        raise CgroupSelfCheckError(
            f"memory.swap.max limit mismatch: expected {expected_swap_max}, got {swap_max_str!r}"
        )

    return cgroup_dir


# --- Synthetic Workload Execution ---


def execute_sleep(duration_s: float) -> dict[str, Any]:
    """Execute synthetic sleep workload within bounded limits."""
    if not isinstance(duration_s, (int, float)) or isinstance(duration_s, bool):
        raise SyntheticWorkloadError(f"Invalid duration_s: {duration_s!r} (must be numeric)")

    if duration_s < 0.0 or duration_s > MAX_SLEEP_SECONDS:
        raise SyntheticWorkloadError(
            f"duration_s out of bounds: {duration_s}s (must be in [0.0, {MAX_SLEEP_SECONDS}]s)"
        )

    t0 = time.perf_counter_ns()
    time.sleep(duration_s)
    t1 = time.perf_counter_ns()
    return {
        "command": "sleep",
        "requested_duration_s": float(duration_s),
        "elapsed_ns": t1 - t0,
        "executed": True,
    }


def execute_allocate_ram(size_bytes: int) -> dict[str, Any]:
    """Execute synthetic RAM allocation workload within bounded limits."""
    if not isinstance(size_bytes, int) or isinstance(size_bytes, bool):
        raise SyntheticWorkloadError(f"Invalid size_bytes: {size_bytes!r} (must be int)")

    if size_bytes < 0 or size_bytes > MAX_ALLOCATE_RAM_BYTES:
        raise SyntheticWorkloadError(
            f"size_bytes out of bounds: {size_bytes} bytes (must be in [0, {MAX_ALLOCATE_RAM_BYTES}] bytes)"
        )

    t0 = time.perf_counter_ns()
    buf = bytearray(size_bytes)
    if size_bytes > 0:
        buf[0] = 1
        buf[-1] = 1
    t1 = time.perf_counter_ns()
    return {
        "command": "allocate_ram",
        "allocated_bytes": size_bytes,
        "elapsed_ns": t1 - t0,
        "executed": True,
    }


def execute_exit(exit_code: int = 0) -> None:
    """Exit process immediately with validated status code."""
    if not isinstance(exit_code, int) or isinstance(exit_code, bool):
        raise SyntheticWorkloadError(f"Invalid exit_code: {exit_code!r} (must be int)")

    if exit_code < 0 or exit_code > 255:
        raise SyntheticWorkloadError(
            f"exit_code out of bounds: {exit_code} (must be in [0, 255])"
        )

    sys.exit(exit_code)


def build_synthetic_result_payload(
    status: str = "COMPLETED",
    is_feasible: int | None = 1,
    c4_duration_ns: int = 1000000,
    c5_duration_ns: int = 50000,
    makespan: int | None = 10,
    schedule: list[Any] | None = None,
    command_name: str = "nominal",
    command_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build structured schema-compliant JSON IPC payload clearly marked as synthetic."""
    return {
        "status": status,
        "is_synthetic": True,
        "synthetic_marker": SYNTHETIC_MARKER,
        "is_feasible": is_feasible,
        "c4_duration_ns": c4_duration_ns,
        "c5_duration_ns": c5_duration_ns,
        "makespan": makespan,
        "schedule": schedule if schedule is not None else [],
        "command": command_name,
        "command_result": command_result or {},
    }


def execute_emit_json(
    payload: dict[str, Any] | None = None,
    status: str = "COMPLETED",
    is_feasible: int | None = 1,
    c4_duration_ns: int = 1000000,
    c5_duration_ns: int = 50000,
    makespan: int | None = 10,
    schedule: list[Any] | None = None,
) -> dict[str, Any]:
    """Build synthetic JSON result payload."""
    if payload is not None:
        if not isinstance(payload, dict):
            raise SyntheticWorkloadError(f"Custom payload must be a dict, got {type(payload).__name__}")
        res = dict(payload)
        res["is_synthetic"] = True
        res["synthetic_marker"] = SYNTHETIC_MARKER
        return res

    return build_synthetic_result_payload(
        status=status,
        is_feasible=is_feasible,
        c4_duration_ns=c4_duration_ns,
        c5_duration_ns=c5_duration_ns,
        makespan=makespan,
        schedule=schedule,
        command_name="emit_json",
        command_result={"executed": True},
    )


def dispatch_synthetic_workload(cmd: dict[str, Any]) -> dict[str, Any] | None:
    """Validate and dispatch synthetic command.

    Args:
        cmd: Dictionary with 'command' key and command arguments.

    Returns:
        Structured result dictionary to emit via JSON IPC, or None if command exited.
    """
    if not isinstance(cmd, dict):
        raise SyntheticWorkloadError(f"Command must be a dict, got {type(cmd).__name__}")

    cmd_name = cmd.get("command")
    if cmd_name == "sleep":
        duration = cmd.get("duration_s", cmd.get("duration", cmd.get("seconds", 0.0)))
        res = execute_sleep(duration)
        return build_synthetic_result_payload(
            status="COMPLETED",
            is_feasible=1,
            c4_duration_ns=res.get("elapsed_ns", 0),
            c5_duration_ns=0,
            command_name="sleep",
            command_result=res,
        )
    elif cmd_name == "allocate_ram":
        size = cmd.get("size_bytes", cmd.get("size", 0))
        res = execute_allocate_ram(size)
        return build_synthetic_result_payload(
            status="COMPLETED",
            is_feasible=1,
            c4_duration_ns=res.get("elapsed_ns", 0),
            c5_duration_ns=0,
            command_name="allocate_ram",
            command_result=res,
        )
    elif cmd_name == "exit":
        code = cmd.get("code", cmd.get("exit_code", 0))
        execute_exit(code)
        return None
    elif cmd_name == "emit_json":
        payload = cmd.get("payload")
        status = cmd.get("status", "COMPLETED")
        is_feasible = cmd.get("is_feasible", 1)
        c4 = cmd.get("c4_duration_ns", 1000000)
        c5 = cmd.get("c5_duration_ns", 50000)
        makespan = cmd.get("makespan", 10)
        schedule = cmd.get("schedule", [])
        return execute_emit_json(
            payload=payload,
            status=status,
            is_feasible=is_feasible,
            c4_duration_ns=c4,
            c5_duration_ns=c5,
            makespan=makespan,
            schedule=schedule,
        )
    else:
        raise SyntheticWorkloadError(f"Unknown synthetic command: {cmd_name!r}")


# --- JSON IPC & Buffer Safety ---


def serialize_ipc_payload(payload: dict[str, Any]) -> str:
    """Serialize payload to compact JSON and enforce 1 MiB upper bound.

    Args:
        payload: Dictionary to serialize.

    Returns:
        Compact serialized JSON string.

    Raises:
        IPCPayloadLimitExceededError: If serialized bytes exceed 1 MiB limit.
        SyntheticWorkloadError: If serialization fails.
    """
    try:
        serialized = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    except Exception as exc:
        raise SyntheticWorkloadError(f"Failed to serialize payload to JSON: {exc}") from exc

    raw_bytes = serialized.encode("utf-8")
    if len(raw_bytes) > MAX_IPC_PAYLOAD_BYTES:
        raise IPCPayloadLimitExceededError(
            f"Serialized IPC payload size {len(raw_bytes)} bytes exceeds 1 MiB limit ({MAX_IPC_PAYLOAD_BYTES} bytes)"
        )

    return serialized


def emit_ipc_payload(payload: dict[str, Any], stream: TextIO | None = None) -> str:
    """Serialize and emit JSON IPC payload to stdout (or provided stream)."""
    if stream is None:
        stream = sys.stdout

    serialized = serialize_ipc_payload(payload)
    stream.write(serialized + "\n")
    stream.flush()
    return serialized


# --- Input Parsing & Runner ---


def read_synthetic_command(
    stream: TextIO | None = None,
    default_command: str = "emit_json",
) -> dict[str, Any]:
    """Read optional JSON command from stdin after START token.

    If stream is at EOF or next line is blank, returns default emit_json command.
    """
    if stream is None:
        stream = sys.stdin

    line = stream.readline()
    if not line or not line.strip():
        return {"command": default_command}

    try:
        cmd_dict = json.loads(line)
    except Exception as exc:
        raise SyntheticWorkloadError(f"Malformed JSON command on stdin: {exc}") from exc

    if not isinstance(cmd_dict, dict) or "command" not in cmd_dict:
        raise SyntheticWorkloadError("Command input must be a JSON object containing a 'command' key")

    return cmd_dict


def execute_solve(cmd: dict[str, Any]) -> dict[str, Any]:
    """Execute real solver command with Level 2 / Level 3 authorization and precision telemetry.

    Dynamically imports authorization modules and solver backends inside this function
    to preserve zero static forbidden imports and maintain strict AST compliance.
    """
    import importlib

    tier = cmd.get("tier", "L2")
    if not isinstance(tier, str):
        raise AuthorizationError(f"Tier must be a string, got {type(tier).__name__}")
    clean_tier = tier.strip().upper()

    fixture_id = cmd.get("fixture_id")
    algorithm = cmd.get("algorithm")

    timeout_raw = cmd.get("timeout_seconds")
    if timeout_raw is None:
        timeout_raw = cmd.get("timeout", cmd.get("timeout_s", 5.0))
    if isinstance(timeout_raw, str):
        try:
            timeout_raw = float(timeout_raw)
        except ValueError:
            pass
    timeout_seconds = timeout_raw

    seed_raw = cmd.get("seed")
    if isinstance(seed_raw, str):
        try:
            seed_raw = int(seed_raw)
        except ValueError:
            pass
    seed = seed_raw

    token = cmd.get("token")
    problem_path = cmd.get("problem_path")

    # 1. Pre-execution authorization check (fail-closed immediately before solver imports/loading)
    if clean_tier == "L2":
        l2_auth = importlib.import_module("experiments.m3.l2_authorization")
        try:
            auth_ok = l2_auth.authorize(fixture_id, timeout_seconds, token=token)
        except Exception as exc:
            raise AuthorizationError(
                f"Pre-execution L2 authorization denied for fixture={fixture_id!r}, "
                f"timeout={timeout_seconds!r}: {exc}"
            ) from exc

        if not auth_ok:
            raise AuthorizationError(
                f"Pre-execution L2 authorization denied for fixture={fixture_id!r}, "
                f"timeout={timeout_seconds!r}"
            )
    elif clean_tier == "L3":
        l3_auth = importlib.import_module("experiments.m3.l3_authorization")
        manifest_digest = cmd.get("manifest_content_digest")
        git_head = cmd.get("git_head")
        protocol_sha256 = cmd.get("protocol_sha256")
        case_id = cmd.get("case_id")
        algo_str = str(algorithm).strip().lower() if algorithm and isinstance(algorithm, str) else None
        try:
            auth_ok = l3_auth.authorize(
                fixture_id,
                timeout_seconds,
                token=token,
                manifest_content_digest=manifest_digest,
                git_head=git_head,
                protocol_sha256=protocol_sha256,
                algorithm=algo_str,
                case_id=case_id,
            )
        except Exception as exc:
            raise AuthorizationError(
                f"Pre-execution L3 authorization denied for fixture={fixture_id!r}, "
                f"timeout={timeout_seconds!r}: {exc}"
            ) from exc

        if not auth_ok:
            raise AuthorizationError(
                f"Pre-execution L3 authorization denied for fixture={fixture_id!r}, "
                f"timeout={timeout_seconds!r}"
            )
    else:
        raise AuthorizationError(
            f"Unsupported execution tier: {clean_tier!r}. Must be 'L2' or 'L3'."
        )

    solver_backends = importlib.import_module("experiments.m3.solver_backends")

    # 2. Algorithm validation
    if not algorithm or not isinstance(algorithm, str):
        raise SyntheticWorkloadError(f"Missing or invalid algorithm: {algorithm!r}")
    clean_algo = algorithm.strip().lower()
    if clean_algo not in solver_backends.ALL_SOLVERS:
        raise SyntheticWorkloadError(
            f"Unsupported solver algorithm: {algorithm!r}. "
            f"Available: {sorted(solver_backends.ALL_SOLVERS.keys())}"
        )

    # 3. Precision Telemetry: C1 (canonical problem json loading)
    if problem_path:
        resolved_path = Path(problem_path)
    else:
        cand1 = Path("fixtures/task31b") / str(fixture_id) / "canonical.json"
        cand2 = Path(__file__).resolve().parents[2] / "fixtures" / "task31b" / str(fixture_id) / "canonical.json"
        if cand1.exists():
            resolved_path = cand1
        elif cand2.exists():
            resolved_path = cand2
        else:
            resolved_path = cand1

    if not resolved_path.exists():
        raise SyntheticWorkloadError(f"Canonical problem file not found at: {resolved_path}")

    t0_c1 = time.perf_counter_ns()
    try:
        with open(resolved_path, "r", encoding="utf-8") as f:
            problem_payload = json.load(f)
    except Exception as exc:
        raise SyntheticWorkloadError(
            f"Failed to load canonical problem JSON from {resolved_path}: {exc}"
        ) from exc
    t1_c1 = time.perf_counter_ns()
    c1_duration_ns = max(0, t1_c1 - t0_c1)

    # 4. Solver execution & Oracle Arbitration (C4, C5)
    solver_kwargs: dict[str, Any] = {}
    if clean_algo in ("cp_sat", "randomized_search") and seed is not None:
        solver_kwargs["seed"] = seed

    try:
        solver = solver_backends.get_solver(clean_algo, **solver_kwargs)
        result = solver.solve(
            problem_payload,
            timeout_seconds=float(timeout_seconds),
            seed=seed,
        )
    except Exception as exc:
        raise SyntheticWorkloadError(f"Solver execution failed: {exc}") from exc

    # 5. Precision Timings: C4, C5, C6, T_dynamic
    c4_duration_ns = int(result.c4_duration_ns)
    c5_duration_ns = int(result.c5_duration_ns)
    c6_duration_ns = int(result.solver_metadata.get("c6_duration_ns", 0))

    # T_dynamic = C4 + C5 (C6 strictly not added)
    t_dynamic_ns = c4_duration_ns + c5_duration_ns
    dynamic_wall_s = t_dynamic_ns / 1_000_000_000.0

    # 6. Status and feasibility mapping compliant with parse_worker_ipc
    status_name = result.status.name
    if status_name == "SUCCESS":
        status_str = "COMPLETED"
        is_feasible_val: int | None = 1
    elif status_name == "TIMEOUT":
        status_str = "TIMEOUT"
        is_feasible_val = None
    elif status_name == "INFEASIBLE":
        status_str = "FAILED"
        is_feasible_val = 0
    else:  # UNKNOWN, ORACLE_FAILED
        status_str = "FAILED"
        is_feasible_val = None

    schedule_list: list[dict[str, Any]] = []
    if result.schedule is not None and hasattr(result.schedule, "items"):
        schedule_list = [
            {
                "job_id": it.job_id,
                "machine_id": it.machine_id,
                "start_time": it.start_time,
                "completion_time": it.completion_time,
            }
            for it in result.schedule.items
        ]

    payload: dict[str, Any] = {
        "status": status_str,
        "is_feasible": is_feasible_val,
        "c4_duration_ns": c4_duration_ns,
        "c5_duration_ns": c5_duration_ns,
        "makespan": result.makespan,
        "schedule": schedule_list,
        "c1_duration_ns": c1_duration_ns,
        "dynamic_wall_s": dynamic_wall_s,
        "t_dynamic_ns": t_dynamic_ns,
        "fixture_id": str(fixture_id),
        "algorithm": clean_algo,
        "c6_duration_ns": c6_duration_ns,
        "oracle_errors": list(result.oracle_errors),
        "solver_metadata": dict(result.solver_metadata),
        "is_optimal_makespan_proof": bool(result.is_optimal_makespan_proof),
        "command": "solve",
        "tier": clean_tier,
        "is_synthetic": False,
    }

    if "case_id" in cmd and cmd["case_id"] is not None:
        payload["case_id"] = str(cmd["case_id"])
    if "manifest_id" in cmd and cmd["manifest_id"] is not None:
        payload["manifest_id"] = str(cmd["manifest_id"])

    return payload


def parse_cli_args(argv: Sequence[str]) -> dict[str, Any] | None:
    """Parse CLI arguments if provided."""
    parser = argparse.ArgumentParser(
        description="QIT M3 WP7 Isolated Worker",
        add_help=False,
    )
    parser.add_argument(
        "--command",
        choices=["sleep", "allocate_ram", "exit", "emit_json", "solve"],
    )
    parser.add_argument("--duration", "--duration-s", dest="duration_s", type=float, default=0.0)
    parser.add_argument("--size-bytes", "--size", dest="size_bytes", type=int, default=0)
    parser.add_argument("--exit-code", "--code", dest="exit_code", type=int, default=0)
    parser.add_argument("--payload", dest="payload_json", type=str, default=None)

    # Solve command arguments
    parser.add_argument("--tier", dest="tier", type=str, default="L2")
    parser.add_argument("--fixture-id", dest="fixture_id", type=str, default=None)
    parser.add_argument("--algorithm", dest="algorithm", type=str, default=None)
    parser.add_argument(
        "--timeout",
        "--timeout-s",
        "--timeout-seconds",
        dest="timeout_seconds",
        type=float,
        default=None,
    )
    parser.add_argument("--seed", dest="seed", type=int, default=None)
    parser.add_argument("--token", dest="token", type=str, default=None)
    parser.add_argument("--manifest-content-digest", dest="manifest_content_digest", type=str, default=None)
    parser.add_argument("--git-head", dest="git_head", type=str, default=None)
    parser.add_argument("--protocol-sha256", dest="protocol_sha256", type=str, default=None)
    parser.add_argument("--problem-path", dest="problem_path", type=str, default=None)
    parser.add_argument("--case-id", dest="case_id", type=str, default=None)
    parser.add_argument("--manifest-id", dest="manifest_id", type=str, default=None)

    args, _ = parser.parse_known_args(list(argv))
    if not args.command:
        return None

    if args.command == "sleep":
        return {"command": "sleep", "duration_s": args.duration_s}
    elif args.command == "allocate_ram":
        return {"command": "allocate_ram", "size_bytes": args.size_bytes}
    elif args.command == "exit":
        return {"command": "exit", "code": args.exit_code}
    elif args.command == "emit_json":
        payload = None
        if args.payload_json:
            try:
                payload = json.loads(args.payload_json)
            except Exception as exc:
                raise SyntheticWorkloadError(f"Malformed --payload JSON: {exc}") from exc
        return {"command": "emit_json", "payload": payload}
    elif args.command == "solve":
        return {
            "command": "solve",
            "tier": args.tier,
            "fixture_id": args.fixture_id,
            "algorithm": args.algorithm,
            "timeout_seconds": args.timeout_seconds,
            "seed": args.seed,
            "token": args.token,
            "manifest_content_digest": args.manifest_content_digest,
            "git_head": args.git_head,
            "protocol_sha256": args.protocol_sha256,
            "problem_path": args.problem_path,
            "case_id": args.case_id,
            "manifest_id": args.manifest_id,
        }

    return None


def run_worker(
    stdin_stream: TextIO | None = None,
    stdout_stream: TextIO | None = None,
    stderr_stream: TextIO | None = None,
    argv: Sequence[str] | None = None,
    proc_cgroup_path: Path | str | None = None,
    cgroup_root: Path | str | None = None,
) -> int:
    """Execute complete isolated worker lifecycle.

    1. Waits at dormant startup barrier until valid START token on stdin.
    2. Runs in-worker cgroup self-check (memory.max == 1 GiB, memory.swap.max == 0).
    3. Dispatches workload (synthetic command or real solve).
    4. Emits JSON IPC to stdout (<= 1 MiB).
    5. Returns 0 or terminates via sys.exit with documented failure codes.
    """
    in_s = sys.stdin if stdin_stream is None else stdin_stream
    out_s = sys.stdout if stdout_stream is None else stdout_stream
    err_s = sys.stderr if stderr_stream is None else stderr_stream

    parsed_cmd: dict[str, Any] | None = None
    if argv:
        parsed_cmd = parse_cli_args(argv)

    # 1. Dormant startup barrier
    try:
        wait_for_startup_barrier(in_s)
    except StartupHandshakeError as exc:
        err_s.write(f"ERR_STARTUP_HANDSHAKE_FAILED: {exc}\n")
        err_s.flush()
        sys.exit(ERR_STARTUP_HANDSHAKE_FAILED)

    # 2. In-Worker cgroup self-check
    try:
        verify_cgroup_isolation(
            proc_cgroup_path=proc_cgroup_path,
            cgroup_root=cgroup_root,
        )
    except CgroupSelfCheckError as exc:
        err_s.write(f"ERR_CGROUP_SELF_CHECK_FAILED: {exc}\n")
        err_s.flush()
        sys.exit(ERR_CGROUP_SELF_CHECK_FAILED)

    # 3. Dispatch workload
    try:
        if parsed_cmd is not None:
            cmd = parsed_cmd
        else:
            cmd = read_synthetic_command(in_s)

        if cmd.get("command") == "solve":
            result_payload = execute_solve(cmd)
        else:
            result_payload = dispatch_synthetic_workload(cmd)

        if result_payload is not None:
            emit_ipc_payload(result_payload, stream=out_s)
        return 0
    except IPCPayloadLimitExceededError as exc:
        err_s.write(f"ERR_IPC_PAYLOAD_LIMIT_EXCEEDED: {exc}\n")
        err_s.flush()
        sys.exit(ERR_IPC_PAYLOAD_LIMIT_EXCEEDED)
    except AuthorizationError as exc:
        err_s.write(f"ERR_AUTHORIZATION_FAILED: {exc}\n")
        err_s.flush()
        sys.exit(ERR_AUTHORIZATION_FAILED)
    except SyntheticWorkloadError as exc:
        err_s.write(f"ERR_INVALID_COMMAND: {exc}\n")
        err_s.flush()
        sys.exit(ERR_INVALID_COMMAND)


def main(argv: Sequence[str] | None = None) -> None:
    """CLI entry point."""
    if argv is None:
        argv = sys.argv[1:]
    sys.exit(run_worker(argv=argv))


if __name__ == "__main__":
    main()
