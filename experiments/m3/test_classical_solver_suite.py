"""Tests for QIT Milestone M3 Classical Solver Suite Registry (WP5).

Non-consuming tests verifying the Option A+ Immutable Factory Registry,
canonical algorithm bindings, argument contracts, mock-only boundaries,
default-deny authorization, and absence of forbidden imports or seed generation.

Strictly zero solver execution, zero Aer simulation, zero shot consumption, zero QPU calls.
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from types import MappingProxyType
from typing import Any
import pytest

from experiments.m3.benchmark_harness import (
    ExecutionDeniedError,
    IsolatedTestProtocolGuard,
    ProtocolGuard,
    SolverInput,
)
from experiments.m3.classical_adapters import (
    CPSATAdapter,
    CandidateSchedule,
    CandidateScheduleItem,
    ClassicalSolverAdapter,
    DFSAdapter,
    SolverStatus,
    ValidatedResult,
)
from experiments.m3.heuristic_adapters import (
    GreedyAdapter,
    HeuristicSolverAdapter,
    RandomizedSearchAdapter,
)
from experiments.m3.classical_solver_suite import (
    CANONICAL_ALGORITHMS,
    REGISTRY,
    ClassicalSolverSuite,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SUITE_SRC_PATH = REPO_ROOT / "experiments/m3/classical_solver_suite.py"

# --- Hash records for test 24 -------------------------------------------------
#
# Two deliberately separate records (PR #99 REWORK, governance separation):
#
# 1. HISTORICAL_FROZEN_HASHES: the original M3 freeze hashes of the six canonical
#    files, exactly as recorded in experiments/p1/task_opt_21a/baseline_m3_hashes.json
#    and the 2026-10-23 governance closure handoff. These values are NEVER updated.
#
# 2. POST_FREEZE_TEST_FIX_HASHES: the two test files that PR #99 intentionally changed
#    AFTER the freeze (test isolation fix: process-wide sys.modules checks replaced by a
#    fresh-interpreter import-boundary probe). This is NOT a new baseline; the canonical
#    baseline manifest is left unchanged and still records the frozen hashes above.
#
# The original frozen bytes of every post-freeze file are preserved in commit
# FROZEN_BYTES_COMMIT (the PR #99 1:1 backup commit).
HISTORICAL_FROZEN_HASHES: MappingProxyType[str, str] = MappingProxyType({
    "docs/m3/TRACK4_COMPARISON_PROTOCOL.md": (
        "a0dc9e8c2d772b5113ecce5b040764c60d2699cc3f38f584f386309bbb42c81d"
    ),
    "docs/m3/G_M3_4A_FREEZE_RECORD.md": (
        "cb3ae1af082d3dbe560a3129127bbac0e62332339d809ef47bd2dc6bb70a9bc8"
    ),
    "experiments/m3/classical_adapters.py": (
        "5bbead353f4d5de408af65be0fc7682ede1a8e1ffb1b9774058a1bc928bac1a6"
    ),
    "experiments/m3/test_classical_adapters.py": (
        "762a382f357df18827509d956099e2bc5ce20aead182a97ee005121c34124aae"
    ),
    "experiments/m3/heuristic_adapters.py": (
        "e9d0dc0bb4717ab56b0d960f6ae6a49dd5043a9e3fcd525982f46d1c80928d2e"
    ),
    "experiments/m3/test_heuristic_adapters.py": (
        "1bd2991889e5a0bd8d3140ea77d7a1dc272f237aafd1ec468504219de06a6a56"
    ),
})

POST_FREEZE_TEST_FIX_HASHES: MappingProxyType[str, str] = MappingProxyType({
    "experiments/m3/test_classical_adapters.py": (
        "d8d4c3e8d914d568f9cc71f484e7076d6b869e24a62f8aebdf9d5682283bec3f"
    ),
    "experiments/m3/test_heuristic_adapters.py": (
        "140fe527b7a40a752a95499aa4d36fa297180dfe36c2b54eec94aa39dabc4441"
    ),
})

# All files PR #99 changed after the freeze, with their frozen (baseline) hashes. The two
# not pinned above cannot be pinned by current hash here (test_classical_solver_suite.py
# would be self-referential); their historical bytes are still verified via git below.
POST_FREEZE_CHANGED_FILES_FROZEN_HASHES: MappingProxyType[str, str] = MappingProxyType({
    "experiments/m3/test_benchmark_harness.py": (
        "27af52d72fbc1bfa8892211a6de238c79122cd8d08d8a933866062fe6ee858cf"
    ),
    "experiments/m3/test_classical_adapters.py": (
        "762a382f357df18827509d956099e2bc5ce20aead182a97ee005121c34124aae"
    ),
    "experiments/m3/test_classical_solver_suite.py": (
        "515e716ca8775e97df0e4f4bf194844333fc428efb1ae72937b12f1525c1c1c8"
    ),
    "experiments/m3/test_heuristic_adapters.py": (
        "1bd2991889e5a0bd8d3140ea77d7a1dc272f237aafd1ec468504219de06a6a56"
    ),
})

FROZEN_BYTES_COMMIT = "79cad1d3e86993a64f9893a3809c7abce3bfdfac"
BASELINE_MANIFEST_PATH = "experiments/p1/task_opt_21a/baseline_m3_hashes.json"
BASELINE_MANIFEST_SHA256 = (
    "788282417a652f082bf1ef37d05a52da0c5c882189cde4f4ec2811996d9bb0ac"
)
GOVERNANCE_CLOSURE_PATH = "sources/handoffs/2026-10-23-m3-wp7-c5-2b-governance-closure.md"
GOVERNANCE_CLOSURE_SHA256 = (
    "63d6347c16e8078c995d2a1059f138dde07b82705977728389f4f1d12f6ed0f7"
)


@pytest.fixture
def suite() -> ClassicalSolverSuite:
    """Fixture providing a fresh ClassicalSolverSuite instance."""
    return ClassicalSolverSuite()


@pytest.fixture
def sample_problem() -> dict[str, Any]:
    """Sample scheduling problem instance with zero oracle or solution metadata."""
    return {
        "problem_id": "test_suite_fixture",
        "jobs": ["J1", "J2"],
        "machines": ["M1", "M2"],
        "processing_times": {"J1": {"M1": 2, "M2": 3}, "J2": {"M1": 2, "M2": 2}},
        "job_eligibility": {"J1": ["M1", "M2"], "J2": ["M1", "M2"]},
        "release_times": {"J1": 0, "J2": 0},
        "due_dates": {"J1": 5, "J2": 5},
        "horizon": 10,
        "machine_calendars": {
            "M1": {"available": [[0, 10]], "maintenance": []},
            "M2": {"available": [[0, 10]], "maintenance": []},
        },
    }


@pytest.fixture
def sample_solver_input(sample_problem: dict[str, Any]) -> SolverInput:
    """Sample sanitized solver input."""
    return SolverInput(
        fixture_id="fixture_01",
        problem=sample_problem,
        threshold_T=5,
    )


# --- 1. Canonical Algorithms Registered ---


def test_01_canonical_algorithms_registered(suite: ClassicalSolverSuite) -> None:
    """Verify that all four canonical algorithms are registered in CANONICAL_ALGORITHMS and suite."""
    expected = ("cp_sat", "dfs", "greedy", "randomized_search")
    assert CANONICAL_ALGORITHMS == expected
    assert suite.supported_algorithms() == expected
    assert set(suite.registry.keys()) == set(expected)
    assert len(suite.supported_algorithms()) == 4


# --- 2. Deterministic Algorithm Ordering ---


def test_02_deterministic_algorithm_ordering(suite: ClassicalSolverSuite) -> None:
    """Verify that algorithm ordering is deterministic across repeated calls and instances."""
    expected = ("cp_sat", "dfs", "greedy", "randomized_search")
    for _ in range(10):
        fresh_suite = ClassicalSolverSuite()
        assert fresh_suite.supported_algorithms() == expected
        assert tuple(fresh_suite.registry.keys()) == expected


# --- 3. Canonical Binding to Correct Classes ---


def test_03_canonical_adapter_class_bindings(suite: ClassicalSolverSuite) -> None:
    """Verify each canonical identifier maps strictly to its designated adapter class."""
    assert suite.get_adapter_class("cp_sat") is CPSATAdapter
    assert suite.get_adapter_class("dfs") is DFSAdapter
    assert suite.get_adapter_class("greedy") is GreedyAdapter
    assert suite.get_adapter_class("randomized_search") is RandomizedSearchAdapter

    # Class hierarchy check
    for algo in CANONICAL_ALGORITHMS:
        cls = suite.get_adapter_class(algo)
        assert issubclass(cls, ClassicalSolverAdapter)


# --- 4. Factory Returns Fresh Instance Per Call ---


def test_04_factory_returns_fresh_instance_per_call(suite: ClassicalSolverSuite) -> None:
    """Verify that every call to create_adapter returns a new, independent instance."""
    for algo in CANONICAL_ALGORITHMS:
        inst1 = suite.create_adapter(algo)
        inst2 = suite.create_adapter(algo)
        assert inst1 is not inst2
        assert isinstance(inst1, suite.get_adapter_class(algo))
        assert isinstance(inst2, suite.get_adapter_class(algo))


# --- 5. Unknown Algorithm Rejection ---


def test_05_unknown_algorithm_rejection(suite: ClassicalSolverSuite) -> None:
    """Verify that unknown algorithm identifiers are rejected with KeyError."""
    for bad_name in ("qaoa", "vqe", "genetic", "annealing", "", "CP_SAT", "Dfs"):
        with pytest.raises(KeyError, match="Unsupported or unregistered algorithm"):
            suite.get_adapter_class(bad_name)
        with pytest.raises(KeyError, match="Unsupported or unregistered algorithm"):
            suite.create_adapter(bad_name)


# --- 6. Invalid Algorithm Input Type Rejection ---


def test_06_invalid_algorithm_type_rejection(suite: ClassicalSolverSuite) -> None:
    """Verify that non-string algorithm inputs are rejected fail-closed with TypeError."""
    for bad_type in (None, 123, 45.6, [], {}, (), True, False, object()):
        with pytest.raises(TypeError, match="algorithm identifier must be a string"):
            suite.get_adapter_class(bad_type)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="algorithm identifier must be a string"):
            suite.create_adapter(bad_type)  # type: ignore[arg-type]


# --- 7. T05-R: Registry Mutation Rejection ---


def test_07_t05_r_registry_mutation_rejection(suite: ClassicalSolverSuite) -> None:
    """Verify that attempting to mutate the registry mapping or tuple fails-closed."""
    # Module-level REGISTRY is a MappingProxyType
    assert isinstance(REGISTRY, MappingProxyType)
    assert isinstance(suite.registry, MappingProxyType)

    # Attempt item assignment
    with pytest.raises(TypeError):
        suite.registry["new_algo"] = CPSATAdapter  # type: ignore[index]

    with pytest.raises(TypeError):
        suite.registry["cp_sat"] = DFSAdapter  # type: ignore[index]

    with pytest.raises(TypeError):
        REGISTRY["new_algo"] = CPSATAdapter  # type: ignore[index]

    # Attempt item deletion
    with pytest.raises(TypeError):
        del suite.registry["cp_sat"]  # type: ignore[attr-defined]

    with pytest.raises(TypeError):
        del REGISTRY["dfs"]  # type: ignore[attr-defined]

    # Attempt mutation via dictionary methods (should not exist on mappingproxy)
    assert not hasattr(suite.registry, "clear")
    assert not hasattr(suite.registry, "update")
    assert not hasattr(suite.registry, "pop")
    assert not hasattr(suite.registry, "popitem")

    # Tuple immutability
    with pytest.raises(TypeError):
        CANONICAL_ALGORITHMS[0] = "mutated"  # type: ignore[index]

    with pytest.raises(TypeError):
        suite.supported_algorithms()[0] = "mutated"  # type: ignore[index]


# --- 8. T06-R: Canonical Binding Integrity ---


def test_08_t06_r_canonical_binding_integrity(suite: ClassicalSolverSuite) -> None:
    """Verify exact 1:1 binding integrity of the 4 canonical algorithms."""
    assert len(suite.registry) == 4
    assert len(CANONICAL_ALGORITHMS) == 4

    expected_bindings = {
        "cp_sat": CPSATAdapter,
        "dfs": DFSAdapter,
        "greedy": GreedyAdapter,
        "randomized_search": RandomizedSearchAdapter,
    }
    for algo, expected_cls in expected_bindings.items():
        assert suite.registry[algo] is expected_cls
        assert suite.get_adapter_class(algo) is expected_cls

    # Verify no foreign classes or mock types exist in the registry
    for name, cls in suite.registry.items():
        assert isinstance(name, str)
        assert isinstance(cls, type)
        assert issubclass(cls, ClassicalSolverAdapter)


# --- 9. Public Registration API Absence ---


def test_09_no_public_registration_api(suite: ClassicalSolverSuite) -> None:
    """Verify that ClassicalSolverSuite provides no registration or deregistration APIs."""
    forbidden_methods = (
        "register",
        "unregister",
        "register_adapter",
        "unregister_adapter",
        "add_adapter",
        "remove_adapter",
        "set_adapter",
    )
    for method in forbidden_methods:
        assert not hasattr(ClassicalSolverSuite, method), f"Unexpected method {method} on class"
        assert not hasattr(suite, method), f"Unexpected method {method} on instance"


# --- 10. CP-SAT Unsupported kwargs Rejection ---


def test_10_cpsat_unsupported_kwargs_rejection(suite: ClassicalSolverSuite) -> None:
    """Verify CP-SAT factory rejects any keyword arguments with TypeError."""
    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("cp_sat", seed=42)

    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("cp_sat", max_draws=100)

    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("cp_sat", timeout_seconds=30.0)

    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("cp_sat", extra="unexpected")


# --- 11. DFS Unsupported kwargs Rejection ---


def test_11_dfs_unsupported_kwargs_rejection(suite: ClassicalSolverSuite) -> None:
    """Verify DFS factory rejects any keyword arguments with TypeError."""
    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("dfs", seed=42)

    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("dfs", max_depth=100)

    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("dfs", timeout_seconds=30.0)


# --- 12. Greedy Unsupported kwargs Rejection ---


def test_12_greedy_unsupported_kwargs_rejection(suite: ClassicalSolverSuite) -> None:
    """Verify Greedy factory rejects any keyword arguments with TypeError."""
    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("greedy", seed=42)

    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("greedy", tie_breaker="random")

    with pytest.raises(TypeError, match="does not accept keyword arguments"):
        suite.create_adapter("greedy", timeout_seconds=30.0)


# --- 13. Randomized Search Supported kwargs Passthrough ---


def test_13_randomized_search_supported_kwargs_passthrough(suite: ClassicalSolverSuite) -> None:
    """Verify Randomized Search correctly receives and preserves seed and max_draws."""
    # Default values
    default_adapter = suite.create_adapter("randomized_search")
    assert isinstance(default_adapter, RandomizedSearchAdapter)
    assert default_adapter.seed is None
    assert default_adapter.max_draws == 4096

    # Explicit seed and max_draws
    custom_adapter = suite.create_adapter("randomized_search", seed=12345, max_draws=500)
    assert isinstance(custom_adapter, RandomizedSearchAdapter)
    assert custom_adapter.seed == 12345
    assert custom_adapter.max_draws == 500

    # Seed = 0 (boundary edge case)
    zero_seed_adapter = suite.create_adapter("randomized_search", seed=0)
    assert isinstance(zero_seed_adapter, RandomizedSearchAdapter)
    assert zero_seed_adapter.seed == 0
    assert zero_seed_adapter.max_draws == 4096

    # Only max_draws override
    draws_only_adapter = suite.create_adapter("randomized_search", max_draws=1024)
    assert isinstance(draws_only_adapter, RandomizedSearchAdapter)
    assert draws_only_adapter.seed is None
    assert draws_only_adapter.max_draws == 1024


# --- 14. Randomized Search Unsupported and Invalid kwargs Rejection ---


def test_14_randomized_search_unsupported_and_invalid_kwargs(suite: ClassicalSolverSuite) -> None:
    """Verify Randomized Search rejects unsupported kwargs and invalid parameter types/values."""
    # Unsupported kwargs
    with pytest.raises(TypeError, match="unsupported keyword arguments"):
        suite.create_adapter("randomized_search", timeout_seconds=30.0)

    with pytest.raises(TypeError, match="unsupported keyword arguments"):
        suite.create_adapter("randomized_search", invalid_arg="val")

    # Invalid seed type
    with pytest.raises(TypeError, match="seed must be an integer or None"):
        suite.create_adapter("randomized_search", seed="not_an_int")

    with pytest.raises(TypeError, match="seed must be an integer or None"):
        suite.create_adapter("randomized_search", seed=True)

    with pytest.raises(TypeError, match="seed must be an integer or None"):
        suite.create_adapter("randomized_search", seed=3.14)  # type: ignore[arg-type]

    # Invalid max_draws value/type
    with pytest.raises(ValueError, match="max_draws must be a positive integer"):
        suite.create_adapter("randomized_search", max_draws=0)

    with pytest.raises(ValueError, match="max_draws must be a positive integer"):
        suite.create_adapter("randomized_search", max_draws=-10)

    with pytest.raises(ValueError, match="max_draws must be a positive integer"):
        suite.create_adapter("randomized_search", max_draws=True)

    with pytest.raises(ValueError, match="max_draws must be a positive integer"):
        suite.create_adapter("randomized_search", max_draws="4096")  # type: ignore[arg-type]


# --- 15. WP5 Does Not Generate Seeds ---


def test_15_wp5_does_not_generate_seeds(suite: ClassicalSolverSuite) -> None:
    """Verify WP5 does not generate PRNG seeds, and contains no seed formulas or constants."""
    # Calling factory without seed leaves seed as None
    adapter = suite.create_adapter("randomized_search")
    assert adapter.seed is None

    # Static code inspection: classical_solver_suite.py must not contain seed constants or random module
    source = SUITE_SRC_PATH.read_text(encoding="utf-8")
    assert "20261015" not in source, "Historical/erroneous seed constant 20261015 found in WP5 source!"
    assert "20271101" not in source, "Canonical seed constant 20271101 found in WP5 source!"
    assert "random" not in source.split(), "random module import found in WP5 source!"

    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name != "random" and not alias.name.startswith("random.")
        elif isinstance(node, ast.ImportFrom):
            assert node.module != "random"


# --- 16. WP5 Contains No Repetition or Benchmark Loop ---


def test_16_wp5_contains_no_repetition_or_benchmark_loop() -> None:
    """Verify WP5 contains no benchmark execution, repetition loop, or campaign loop."""
    source = SUITE_SRC_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)

    # Walk AST to verify no loops or benchmark orchestration
    for node in ast.walk(tree):
        assert not isinstance(node, (ast.For, ast.While)), "WP5 source contains loop constructs!"

    assert "benchmark" not in source.lower().replace("benchmark adapters", "").replace("benchmark runs", "")


# --- 17. WP5 Contains No solve() Facade ---


def test_17_wp5_contains_no_solve_facade(suite: ClassicalSolverSuite) -> None:
    """Verify ClassicalSolverSuite contains no solve, run, or execute methods."""
    for method in ("solve", "run", "execute", "dispatch", "evaluate"):
        assert not hasattr(ClassicalSolverSuite, method)
        assert not hasattr(suite, method)


# --- 18. WP5 Does Not Create Guards or Capabilities ---


def test_18_wp5_does_not_create_guards_or_capabilities(suite: ClassicalSolverSuite) -> None:
    """Verify WP5 does not instantiate ProtocolGuard or create capability tokens."""
    for method in ("create_guard", "create_capability", "get_guard", "authorize"):
        assert not hasattr(ClassicalSolverSuite, method)
        assert not hasattr(suite, method)

    source = SUITE_SRC_PATH.read_text(encoding="utf-8")
    assert "ProtocolGuard" not in source
    assert "capability" not in source.lower().replace("capabilities", "")


# --- 19. Default-Deny Security Boundary Preserved ---


def test_19_default_deny_security_boundary_preserved(
    suite: ClassicalSolverSuite, sample_solver_input: SolverInput
) -> None:
    """Verify adapters instantiated via suite maintain default-deny authorization on solve()."""
    for algo in CANONICAL_ALGORITHMS:
        adapter = suite.create_adapter(algo)

        # Invalid guard raises ExecutionDeniedError
        with pytest.raises(ExecutionDeniedError, match="Invalid guard instance"):
            adapter.solve(sample_solver_input, guard="not_a_guard")  # type: ignore[arg-type]

        # Canonical ProtocolGuard raises ExecutionDeniedError (execution denied by default under G-M3-4A)
        canonical_guard = ProtocolGuard()
        with pytest.raises(ExecutionDeniedError, match="Benchmark execution is DENIED by default"):
            adapter.solve(sample_solver_input, guard=canonical_guard)


# --- 20. Mock-Only Barriers Preserved Across All Four Adapters ---


def test_20_mock_only_barriers_preserved(
    suite: ClassicalSolverSuite, sample_solver_input: SolverInput
) -> None:
    """Verify adapters reject IsolatedTestProtocolGuard in production adapter paths."""
    for algo in CANONICAL_ALGORITHMS:
        adapter = suite.create_adapter(algo)
        isolated_guard = IsolatedTestProtocolGuard()
        with pytest.raises(
            ExecutionDeniedError,
            match="Unauthorized or isolated test guard rejected in production adapter",
        ):
            adapter.solve(sample_solver_input, guard=isolated_guard)


def _fresh_interpreter_import_boundary(
    target_modules: tuple[str, ...], prohibited: tuple[str, ...]
) -> list[str]:
    """Import ``target_modules`` in a fresh Python process and report prohibited modules.

    A process-wide ``sys.modules`` check inside pytest is order-dependent: any other
    test file collected in the same session (e.g. one that legitimately imports qiskit)
    pollutes it. Checking a clean interpreter tests the real import boundary of the
    modules under test, independent of collection order, and still fails if they (or
    anything they transitively import) load a prohibited module.
    """
    repo_root = str(Path(__file__).resolve().parents[2])
    probe = (
        "import importlib, json, sys\n"
        f"sys.path.insert(0, {repo_root!r})\n"
        f"prohibited = {list(prohibited)!r}\n"
        f"targets = {list(target_modules)!r}\n"
        "preloaded = [m for m in prohibited if m in sys.modules]\n"
        "for name in targets:\n"
        "    importlib.import_module(name)\n"
        "missing = [m for m in targets if m not in sys.modules]\n"
        "loaded = [m for m in prohibited if m in sys.modules]\n"
        "print(json.dumps({'preloaded': preloaded, 'missing': missing, 'loaded': loaded}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, f"Import probe failed:\n{proc.stderr}"
    report = json.loads(proc.stdout.strip().splitlines()[-1])
    assert report["preloaded"] == [], f"Probe interpreter not clean: {report['preloaded']}"
    assert report["missing"] == [], f"Target modules not imported: {report['missing']}"
    return report["loaded"]


# --- 21. No Forbidden Solver or Oracle Imports ---


def test_21_no_forbidden_solver_or_oracle_imports() -> None:
    """Verify WP5 module does not import OR-Tools, Qiskit, Aer, or real oracle modules."""
    targets = (
        "experiments.m3.benchmark_harness",
        "experiments.m3.classical_adapters",
        "experiments.m3.heuristic_adapters",
        "experiments.m3.classical_solver_suite",
    )
    forbidden_modules = (
        "ortools",
        "ortools.sat",
        "ortools.sat.python.cp_model",
        "qiskit",
        "qiskit_aer",
        "scripts.task28a_pilot_oracle",
    )
    loaded = _fresh_interpreter_import_boundary(targets, forbidden_modules)
    assert loaded == [], f"Forbidden module(s) {loaded} loaded by WP5 import boundary!"

    source = SUITE_SRC_PATH.read_text(encoding="utf-8")
    for mod in ("ortools", "qiskit", "qiskit_aer", "task28a_pilot_oracle"):
        assert mod not in source, f"Forbidden module reference {mod} found in WP5 source!"


# --- 22. WP3 / WP4 Data Models and Result Contracts Unaltered ---


def test_22_wp3_wp4_data_models_unaltered() -> None:
    """Verify that WP3 and WP4 data models and contracts are unchanged."""
    item = CandidateScheduleItem(
        job_id="J1",
        machine_id="M1",
        start_time=0,
        completion_time=2,
    )
    assert item.job_id == "J1"
    assert item.machine_id == "M1"
    assert item.start_time == 0
    assert item.completion_time == 2

    sched = CandidateSchedule(
        fixture_id="fixture_01",
        algorithm="cp_sat",
        items=(item,),
        raw_status="OPTIMAL",
        reported_makespan=2,
        c4_duration_ns=1_000_000,
        c4_duration_s=0.001,
    )
    assert sched.reported_makespan == 2

    # Status enum preservation
    assert SolverStatus.CANDIDATE_FOUND.value == "CANDIDATE_FOUND"
    assert SolverStatus.SUCCESS.value == "SUCCESS"
    assert SolverStatus.INFEASIBLE.value == "INFEASIBLE"
    assert SolverStatus.TIMEOUT.value == "TIMEOUT"
    assert SolverStatus.UNKNOWN.value == "UNKNOWN"
    assert SolverStatus.ORACLE_FAILED.value == "ORACLE_FAILED"
    assert SolverStatus.ERROR.value == "ERROR"
    assert SolverStatus.DENIED.value == "DENIED"


# --- 23. C1-C7 Accounting Untouched by WP5 ---


def test_23_c1_to_c7_accounting_untouched_by_wp5(suite: ClassicalSolverSuite) -> None:
    """Verify ClassicalSolverSuite contains no duration measurement, accounting, or metadata mutation."""
    timing_methods = (
        "measure_time",
        "measure_c4",
        "measure_c5",
        "measure_c6",
        "validate_telemetry",
        "normalize_result",
        "record_result",
    )
    for method in timing_methods:
        assert not hasattr(ClassicalSolverSuite, method)
        assert not hasattr(suite, method)

    source = SUITE_SRC_PATH.read_text(encoding="utf-8")
    assert "time.perf_counter" not in source
    assert "c4_duration" not in source
    assert "c5_duration" not in source
    assert "c6_duration" not in source


# --- 24. Canonical File Hashes Unaltered ---


def _sha256_of(rel_path: str) -> str:
    file_path = REPO_ROOT / rel_path
    assert file_path.exists(), f"Hash-tracked file missing: {rel_path}"
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def test_24a_frozen_canonical_files_unaltered_since_freeze() -> None:
    """Frozen canonical files NOT changed post-freeze still match their historical hash."""
    frozen_only = {
        k: v for k, v in HISTORICAL_FROZEN_HASHES.items() if k not in POST_FREEZE_TEST_FIX_HASHES
    }
    assert len(frozen_only) == 4
    for rel_path, frozen_sha in frozen_only.items():
        actual_sha = _sha256_of(rel_path)
        assert actual_sha == frozen_sha, (
            f"Frozen canonical file altered: {rel_path}: frozen {frozen_sha}, got {actual_sha}"
        )


def test_24b_post_freeze_test_fix_files_match_declared_hash() -> None:
    """The two deliberately changed test files match their declared post-freeze hash.

    They must also DIFFER from the historical frozen hash: this records explicitly that
    they are post-freeze versions, not the frozen canonical bytes.
    """
    assert set(POST_FREEZE_TEST_FIX_HASHES) <= set(HISTORICAL_FROZEN_HASHES)
    for rel_path, fix_sha in POST_FREEZE_TEST_FIX_HASHES.items():
        actual_sha = _sha256_of(rel_path)
        assert actual_sha == fix_sha, (
            f"Post-freeze test fix drifted: {rel_path}: declared {fix_sha}, got {actual_sha}"
        )
        assert actual_sha != HISTORICAL_FROZEN_HASHES[rel_path], (
            f"{rel_path} equals its frozen hash; POST_FREEZE_TEST_FIX_HASHES entry is stale"
        )


def test_24c_historical_hashes_match_unchanged_baseline_manifest() -> None:
    """The baseline manifest and governance closure are unchanged and agree with the freeze."""
    assert _sha256_of(BASELINE_MANIFEST_PATH) == BASELINE_MANIFEST_SHA256, (
        "Canonical baseline manifest was modified; post-freeze fixes must not rewrite it"
    )
    assert _sha256_of(GOVERNANCE_CLOSURE_PATH) == GOVERNANCE_CLOSURE_SHA256, (
        "Governance closure handoff was modified"
    )
    baseline = json.loads((REPO_ROOT / BASELINE_MANIFEST_PATH).read_text(encoding="utf-8"))
    for record in (HISTORICAL_FROZEN_HASHES, POST_FREEZE_CHANGED_FILES_FROZEN_HASHES):
        for rel_path, frozen_sha in record.items():
            assert baseline.get(rel_path) == frozen_sha, (
                f"Historical hash for {rel_path} disagrees with baseline manifest"
            )
    governance = (REPO_ROOT / GOVERNANCE_CLOSURE_PATH).read_text(encoding="utf-8")
    for rel_path in POST_FREEZE_TEST_FIX_HASHES:
        assert HISTORICAL_FROZEN_HASHES[rel_path] in governance
        assert POST_FREEZE_TEST_FIX_HASHES[rel_path] not in governance


def test_24d_original_frozen_bytes_preserved_in_backup_commit() -> None:
    """Every post-freeze-changed file's original bytes in FROZEN_BYTES_COMMIT match the freeze."""
    def git(*args: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            ["git", "-C", str(REPO_ROOT), *args], capture_output=True, check=False, timeout=60
        )

    try:
        has_commit = git("cat-file", "-e", f"{FROZEN_BYTES_COMMIT}^{{commit}}").returncode == 0
    except FileNotFoundError:
        pytest.skip("git executable not available")
    if not has_commit:
        pytest.skip(f"commit {FROZEN_BYTES_COMMIT} not present (shallow clone or no history)")
    for rel_path, frozen_sha in POST_FREEZE_CHANGED_FILES_FROZEN_HASHES.items():
        blob = git("show", f"{FROZEN_BYTES_COMMIT}:{rel_path}")
        assert blob.returncode == 0, f"{rel_path} missing in {FROZEN_BYTES_COMMIT}"
        assert hashlib.sha256(blob.stdout).hexdigest() == frozen_sha, (
            f"Original frozen bytes of {rel_path} not preserved in {FROZEN_BYTES_COMMIT}"
        )
