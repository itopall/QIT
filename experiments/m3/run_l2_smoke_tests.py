"""QIT Milestone M3 / Track 4 — Level 2 (L2) Physical Smoke Tests & Verification (WP7.2).

Executes the 8 authorized Level 2 smoke matrix runs (2 fixtures x 4 solvers):
- Fixtures: 'fixture_01', 'fixture_02' only.
- Solvers: 'cp_sat', 'dfs', 'greedy', 'randomized_search'.
- Isolation: Real CgroupV2LifecycleGuard under delegated cgroup v2 root
  (/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/qit_benchmark).
- Memory ceiling: 1073741824 bytes (1 GiB), swap.max = 0.
- Timeout ceiling: strictly <= 5.0s.
- Oracle: Independent validation via scripts/task28a_pilot_oracle.py::check_schedule.
- Output: reports/task06_l2_physical_verification.json.

Governing contract: docs/m3/QIT_M3_WP7_CONTRACT_01_V1_0.md §2.6 (BC-06) and §9 (WP7.2).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from experiments.m3.cgroup_lifecycle_guard import (
    CgroupGuardConfig,
    CgroupV2LifecycleGuard,
    GuardedExecutionResult,
    LifecycleStage,
)
from experiments.m3.guarded_case_runner import parse_worker_ipc
from experiments.m3.l2_authorization import (
    AUTHORIZED_FIXTURES,
    CANONICAL_L2_TOKEN_STRING,
    EXPECTED_GIT_HEAD,
    MAX_L2_TIMEOUT_SECONDS,
    L2AuthorizationGuard,
    L2AuthorizationToken,
    L2FixtureDeniedError,
    L2TimeoutExceededError,
    L2TokenIntegrityError,
)
from experiments.m3.solver_backends import ALL_SOLVERS
from scripts.task28a_pilot_oracle import check_schedule


DELEGATED_CGROUP_ROOT = Path(
    "/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/qit_benchmark"
)
CONTRACT_MEMORY_MAX: int = 1073741824  # 1 GiB
CONTRACT_SWAP_MAX: int = 0
DEFAULT_SMOKE_SEED: int = 20271101
MAX_IPC_PAYLOAD_BYTES: int = 1024 * 1024  # 1 MiB


def ensure_delegated_root(root: Path = DELEGATED_CGROUP_ROOT) -> Path:
    """Ensure delegated cgroup root directory exists and has memory and pids controllers."""
    if not root.exists():
        root.mkdir(parents=True, exist_ok=True)
    subtree_control = root / "cgroup.subtree_control"
    if subtree_control.exists():
        try:
            current = subtree_control.read_text(encoding="utf-8")
            to_add = []
            if "memory" not in current:
                to_add.append("+memory")
            if "pids" not in current:
                to_add.append("+pids")
            if to_add:
                subtree_control.write_text(f"{' '.join(to_add)}\n", encoding="utf-8")
        except Exception as exc:
            print(f"[WARN] Failed to write subtree_control: {exc}", file=sys.stderr)
    return root


def count_orphans_in_cgroup_root(cgroup_root: Path) -> int:
    """Count any lingering child processes or directories in the benchmark root."""
    if not cgroup_root.exists():
        return 0
    orphan_count = 0
    procs_file = cgroup_root / "cgroup.procs"
    if procs_file.exists():
        try:
            pids = [p.strip() for p in procs_file.read_text(encoding="utf-8").splitlines() if p.strip()]
            orphan_count += len(pids)
        except Exception:
            pass
    return orphan_count


def execute_l2_guarded_case(
    *,
    fixture_id: str,
    algorithm: str,
    timeout_seconds: float = 5.0,
    seed: int | None = DEFAULT_SMOKE_SEED,
    token: Any = CANONICAL_L2_TOKEN_STRING,
    case_id: str | None = None,
    manifest_id: str = "manifest_l2_smoke",
    cgroup_root: Path = DELEGATED_CGROUP_ROOT,
    slice_name_prefix: str = "l2_smoke",
) -> dict[str, Any]:
    """Execute an authorized L2 smoke case under real cgroup v2 lifecycle guard.

    STRICT PRE-EXECUTION GATE:
    Verifies fixture ID, timeout, and token BEFORE creating any cgroup slice directory
    or spawning any worker process. If unauthorized, raises L2AuthorizationError fail-closed.
    """
    # 1. Pre-execution authorization check (fail-closed before any OS resource allocation)
    L2AuthorizationGuard.authorize(fixture_id, timeout_seconds, token=token)

    # Validate algorithm
    clean_algo = str(algorithm).strip().lower()
    if clean_algo not in ALL_SOLVERS:
        raise ValueError(f"Unknown algorithm {algorithm!r}. Available: {sorted(ALL_SOLVERS.keys())}")

    # Set up case identifiers
    eff_case_id = case_id if case_id is not None else f"case_{fixture_id}_{clean_algo}"
    unique_tag = f"{int(time.time() * 1000) % 1_000_000}_{os.getpid()}"
    slice_name = f"{slice_name_prefix}_{fixture_id}_{clean_algo}_{unique_tag}"
    slice_dir = cgroup_root / slice_name

    # Pre-condition check: slice must NOT exist yet
    assert not slice_dir.exists(), f"Slice directory {slice_dir} already exists prior to guard setup"

    # 2. Configure real CgroupV2LifecycleGuard
    ensure_delegated_root(cgroup_root)
    cfg = CgroupGuardConfig(
        cgroup_root=cgroup_root,
        expected_memory_max=CONTRACT_MEMORY_MAX,
        expected_swap_max=CONTRACT_SWAP_MAX,
        startup_timeout_s=5.0,
        watchdog_timeout_s=32.0,
        kill_timeout_s=3.0,
    )
    guard = CgroupV2LifecycleGuard(config=cfg)

    # 3. Formulate worker arguments
    token_str = token.token_str if isinstance(token, L2AuthorizationToken) else str(token)
    worker_args = [
        "--command", "solve",
        "--fixture-id", fixture_id,
        "--algorithm", clean_algo,
        "--timeout", f"{float(timeout_seconds):.1f}",
        "--token", token_str,
        "--case-id", eff_case_id,
        "--manifest-id", manifest_id,
    ]
    if seed is not None:
        worker_args.extend(["--seed", str(seed)])

    # 4. Execute guarded worker
    guard_res: GuardedExecutionResult = guard.run_guarded_worker(
        slice_name=slice_name,
        worker_args=worker_args,
        raise_on_error=False,
    )

    # 5. Verify physical cgroup cleanup and orphan elimination
    cgroup_cleaned = not slice_dir.exists()
    orphan_count = count_orphans_in_cgroup_root(cgroup_root)

    # 6. Parse and validate worker IPC stdout
    raw_stdout = guard_res.stdout_text
    stdout_bytes = len(raw_stdout.encode("utf-8")) if raw_stdout else 0
    ipc_payload_ok = stdout_bytes <= MAX_IPC_PAYLOAD_BYTES and stdout_bytes > 0

    ipc_data: dict[str, Any] = {}
    ipc_parse_error: str | None = None
    if raw_stdout:
        try:
            ipc_data = parse_worker_ipc(raw_stdout, case_id=eff_case_id, manifest_id=manifest_id)
        except Exception as exc:
            ipc_parse_error = str(exc)
    else:
        ipc_parse_error = "Worker stdout is empty"

    # 7. Independent Oracle Verification
    oracle_errors: list[str] = []
    canonical_problem_path = (
        Path(__file__).resolve().parents[2] / "fixtures" / "task31b" / fixture_id / "canonical.json"
    )
    if not canonical_problem_path.exists():
        canonical_problem_path = Path("fixtures/task31b") / fixture_id / "canonical.json"

    if canonical_problem_path.exists() and "schedule" in ipc_data:
        try:
            with open(canonical_problem_path, "r", encoding="utf-8") as f:
                raw_prob = json.load(f)
            prob_dict = raw_prob["problem"] if "problem" in raw_prob else raw_prob
            oracle_errors = check_schedule(
                prob_dict,
                ipc_data["schedule"],
                ipc_data.get("makespan"),
            )
        except Exception as exc:
            oracle_errors = [f"Oracle execution exception: {exc}"]

    # 8. Extract telemetry and verify invariants
    c1_ns = int(ipc_data.get("c1_duration_ns", 0))
    c4_ns = int(ipc_data.get("c4_duration_ns", 0))
    c5_ns = int(ipc_data.get("c5_duration_ns", 0))
    c6_ns = int(ipc_data.get("c6_duration_ns", 0))
    t_dyn_ns = int(ipc_data.get("t_dynamic_ns", c4_ns + c5_ns))
    dynamic_wall_s = float(ipc_data.get("dynamic_wall_s", t_dyn_ns / 1e9))
    makespan = ipc_data.get("makespan")
    is_feasible = ipc_data.get("is_feasible")
    ipc_status = ipc_data.get("status")
    is_opt_proof = ipc_data.get("is_optimal_makespan_proof", False)

    rss_peak = guard_res.rss_peak_bytes or 0
    rss_ok = rss_peak < CONTRACT_MEMORY_MAX
    time_ok = dynamic_wall_s < timeout_seconds
    clean_ok = cgroup_cleaned and orphan_count == 0

    # Epistemic invariant: is_optimal_makespan_proof must strictly be False
    opt_proof_ok = is_opt_proof is False

    # Timing invariant: T_dynamic = C4 + C5
    timing_invariant_ok = (t_dyn_ns == c4_ns + c5_ns) and (0 <= c6_ns <= c4_ns)

    verified_smoke = (
        guard_res.success
        and guard_res.exit_code == 0
        and ipc_payload_ok
        and ipc_parse_error is None
        and ipc_status == "COMPLETED"
        and is_feasible == 1
        and len(oracle_errors) == 0
        and c1_ns > 0
        and c4_ns > 0
        and c5_ns > 0
        and timing_invariant_ok
        and rss_ok
        and time_ok
        and clean_ok
        and opt_proof_ok
    )

    evidence: dict[str, Any] = {
        "fixture_id": fixture_id,
        "algorithm": clean_algo,
        "case_id": eff_case_id,
        "exit_code": guard_res.exit_code,
        "makespan": makespan,
        "is_feasible": is_feasible,
        "status": ipc_status,
        "oracle_errors": oracle_errors,
        "c1_duration_ns": c1_ns,
        "c4_duration_ns": c4_ns,
        "c5_duration_ns": c5_ns,
        "c6_duration_ns": c6_ns,
        "t_dynamic_ns": t_dyn_ns,
        "dynamic_wall_s": dynamic_wall_s,
        "rss_peak_bytes": rss_peak,
        "cgroup_cleaned": cgroup_cleaned,
        "orphan_count": orphan_count,
        "is_optimal_makespan_proof": is_opt_proof,
        "ipc_payload_bytes": stdout_bytes,
        "ipc_parse_error": ipc_parse_error,
        "stage_reached": guard_res.stage_reached.value,
        "verified_smoke": verified_smoke,
    }

    return evidence


def run_l2_smoke_matrix(
    output_path: Path | str = "reports/task06_l2_physical_verification.json",
    cgroup_root: Path = DELEGATED_CGROUP_ROOT,
    seed: int = DEFAULT_SMOKE_SEED,
) -> list[dict[str, Any]]:
    """Run the 8 authorized L2 smoke matrix runs and record physical evidence."""
    fixtures = sorted(AUTHORIZED_FIXTURES)
    algorithms = ["cp_sat", "dfs", "greedy", "randomized_search"]

    print("=" * 80)
    print("QIT Milestone M3 / Track 4 — Level 2 (L2) Physical Smoke Tests (WP7.2)")
    print(f"Delegated cgroup root: {cgroup_root}")
    print(f"Memory ceiling: {CONTRACT_MEMORY_MAX} bytes (1 GiB) | swap.max = {CONTRACT_SWAP_MAX}")
    print(f"Timeout ceiling: {MAX_L2_TIMEOUT_SECONDS}s")
    print(f"Authorized fixtures: {fixtures}")
    print(f"Solvers: {algorithms}")
    print("=" * 80)

    results: list[dict[str, Any]] = []

    for fix in fixtures:
        for algo in algorithms:
            print(f"\n[RUN] Executing {fix} with {algo} (seed={seed})...", end=" ", flush=True)
            ev = execute_l2_guarded_case(
                fixture_id=fix,
                algorithm=algo,
                timeout_seconds=5.0,
                seed=seed,
                cgroup_root=cgroup_root,
            )
            v_str = "PASS" if ev["verified_smoke"] else "FAIL"
            print(f"[{v_str}] exit={ev['exit_code']} makespan={ev['makespan']} "
                  f"oracle_errs={len(ev['oracle_errors'])} C4={ev['c4_duration_ns']/1e6:.1f}ms "
                  f"C5={ev['c5_duration_ns']/1e6:.3f}ms RSS={ev['rss_peak_bytes']/1024/1024:.1f}MiB "
                  f"cgroup_cleaned={ev['cgroup_cleaned']} orphans={ev['orphan_count']}")
            results.append(ev)

    # Save physical evidence JSON
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    with open(out_p, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"\nPhysical verification evidence saved to: {out_p.resolve()}")

    # Print summary table
    print("\n" + "=" * 80)
    print("L2 SMOKE VERIFICATION SUMMARY MATRIX")
    print("=" * 80)
    header = f"{'Fixture':<12} {'Algorithm':<18} {'Exit':<6} {'Makespan':<10} {'OracleErrs':<12} {'C4 (ms)':<10} {'RSS (MiB)':<10} {'Cleaned':<8} {'Status'}"
    print(header)
    print("-" * len(header))
    all_passed = True
    for r in results:
        status_str = "VERIFIED" if r["verified_smoke"] else "FAILED"
        if not r["verified_smoke"]:
            all_passed = False
        print(
            f"{r['fixture_id']:<12} "
            f"{r['algorithm']:<18} "
            f"{r['exit_code']:<6} "
            f"{str(r['makespan']):<10} "
            f"{len(r['oracle_errors']):<12} "
            f"{r['c4_duration_ns']/1e6:<10.2f} "
            f"{r['rss_peak_bytes']/1024/1024:<10.2f} "
            f"{str(r['cgroup_cleaned']):<8} "
            f"{status_str}"
        )
    print("=" * 80)

    if not all_passed:
        raise RuntimeError("One or more L2 smoke tests failed verification!")

    print(f"ALL {len(results)} LEVEL 2 SMOKE TESTS SUCCESSFULLY VERIFIED.")
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """CLI runner entry point."""
    parser = argparse.ArgumentParser(description="QIT M3 WP7.2 L2 Smoke Tests Runner")
    parser.add_argument(
        "--output",
        default="reports/task06_l2_physical_verification.json",
        help="Path to output JSON evidence report",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SMOKE_SEED,
        help="PRNG seed for randomized search and CP-SAT",
    )
    args = parser.parse_args(argv)

    try:
        run_l2_smoke_matrix(output_path=args.output, seed=args.seed)
        return 0
    except Exception as exc:
        print(f"\n[FATAL] L2 smoke test runner failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
