"""Static AST and pure-function/mock guards for Issue #155; never launch a worker, solver, HTTP server, or real subprocess."""
from __future__ import annotations

import ast
import asyncio
import importlib
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

import qit_solver
from qit_solver import adapter as adapter_mod
from qit_solver import benchmark, http_execution, http_worker
from qit_solver.api import _execution_error
from qit_solver.constants import CP_SAT_SOLVER_ID, EXACT_REFERENCE_SOLVER_ID
from qit_solver.evidence_classification import evidence_class
from qit_solver.exceptions import SolutionValidationError
from qit_solver.http_execution import ExecutionConfig, ExecutionFailure, SolverCapacity
from qit_solver.model import parse_problem_dict
from qit_solver.optimality import NO_PROOF, PROVEN_OPTIMAL, proof_status
from qit_solver.service import SolverResult
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

ROOT = Path(__file__).resolve().parents[1]


def _mod_path(mod: str) -> Path | None:
    parts = mod.split(".")
    p = ROOT.joinpath(*parts)
    if (p / "__init__.py").exists():
        return p / "__init__.py"
    if p.with_suffix(".py").exists():
        return p.with_suffix(".py")
    return None


def _is_type_checking_if(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    t = node.test
    return (isinstance(t, ast.Name) and t.id == "TYPE_CHECKING") or (
        isinstance(t, ast.Attribute) and t.attr == "TYPE_CHECKING"
    )


def _top_level_imports(mod: str) -> set[str]:
    """Collect runtime top-level imported modules (excluding `if TYPE_CHECKING:` and function/class bodies)."""
    p = _mod_path(mod)
    assert p is not None, f"Module path not found: {mod}"
    tree = ast.parse(p.read_text(encoding="utf-8"))
    found: set[str] = set()

    def collect(node: ast.AST) -> None:
        if _is_type_checking_if(node):
            for child in node.orelse:
                collect(child)
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            m = node.module or ""
            if node.level > 0:
                base = mod.split(".")[:-node.level]
                m = ".".join(base + ([m] if m else []))
            if m == "qit_solver":
                found.add("qit_solver")
                for alias in node.names:
                    cand = f"qit_solver.{alias.name}"
                    if _mod_path(cand):
                        found.add(cand)
            elif m:
                found.add(m)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        else:
            for child in ast.iter_child_nodes(node):
                collect(child)

    for stmt in tree.body:
        collect(stmt)
    return found


def _transitive_eager_closure(start_mods: list[str]) -> tuple[set[str], set[str]]:
    """Return (internal_qit_modules, external_modules) reachable via eager top-level imports."""
    internal: set[str] = set()
    external: set[str] = set()
    queue = list(start_mods)
    while queue:
        mod = queue.pop(0)
        if mod in internal:
            continue
        internal.add(mod)
        for target in _top_level_imports(mod):
            if target.startswith("qit_solver"):
                if target not in internal and _mod_path(target):
                    queue.append(target)
            else:
                external.add(target)
    return internal, external


# ---------------------------------------------------------------------------
# 1. Static transitive import contract (AST-only)
# ---------------------------------------------------------------------------


def test_package_init_has_no_eager_submodule_imports():
    imports = _top_level_imports("qit_solver")
    qit_submodules = {m for m in imports if m.startswith("qit_solver")}
    assert qit_submodules == set(), f"qit_solver/__init__.py must stay lazy, found: {qit_submodules}"


def test_worker_does_not_import_benchmark_or_numerical_stack():
    imports = _top_level_imports("qit_solver.http_worker")
    assert "qit_solver.evidence_classification" in imports
    assert not imports.intersection({
        "qit_solver.benchmark",
        "qit_solver.lower_bound",
        "qit_solver.decision",
        "numpy",
        "scipy",
        "pandas",
        "ortools.sat.python.cp_model",
    })


def test_worker_transitive_eager_import_closure_is_classical_only():
    internal, external = _transitive_eager_closure(["qit_solver", "qit_solver.http_worker"])

    forbidden_internal = {
        "qit_solver.benchmark",
        "qit_solver.lower_bound",
        "qit_solver.decision",
        "qit_solver.decomposition",
        "qit_solver.intake",
        "qit_solver.scaling_generator",
        "qit_solver.adversarial_generator",
        "qit_solver.random_search",
        "qit_solver.quantum_search",
        "qit_solver.quantum_encoding",
        "qit_solver.quantum_decoding",
        "qit_solver.quantum_defaults",
        "qit_solver.quantum_repair",
        "qit_solver.quantum_execution",
        "qit_solver.constraint_preserving_quantum",
        "qit_solver.p5_s4b_pilot",
    }
    assert internal.isdisjoint(forbidden_internal), (
        f"Unexpected eager modules in classical worker closure: {sorted(internal & forbidden_internal)}"
    )

    forbidden_external_prefixes = ("numpy", "scipy", "pandas", "qiskit", "ortools")
    bad_ext = [m for m in external if m.startswith(forbidden_external_prefixes)]
    assert bad_ext == [], f"Unexpected eager third-party numerical/solver imports: {bad_ext}"


def test_worker_thread_env_guard_precedes_qit_solver_imports():
    tree = ast.parse((ROOT / "qit_solver/http_worker.py").read_text(encoding="utf-8"))
    env_loop_line = None
    first_qit_import_line = None
    for node in tree.body:
        if isinstance(node, ast.For) and env_loop_line is None:
            src_segment = ast.dump(node)
            if "OPENBLAS_NUM_THREADS" in src_segment:
                env_loop_line = node.lineno
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("qit_solver"):
            if first_qit_import_line is None:
                first_qit_import_line = node.lineno
    assert env_loop_line is not None
    assert first_qit_import_line is not None
    assert env_loop_line < first_qit_import_line


def test_cp_sat_and_lite_do_not_import_official_cp_model_or_numpy():
    for rel in ("qit_solver/cp_sat.py", "qit_solver/_cp_sat_lite.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        all_mods: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    all_mods.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                all_mods.add(node.module)
                for alias in node.names:
                    all_mods.add(f"{node.module}.{alias.name}")
        for forbidden in ("ortools.sat.python.cp_model", "numpy", "scipy", "pandas"):
            assert forbidden not in all_mods, f"{rel} unexpectedly references {forbidden}"


def test_evidence_classifier_has_no_benchmark_or_numerical_imports():
    imports = _top_level_imports("qit_solver.evidence_classification")
    assert imports == {"qit_solver.constants", "qit_solver.optimality"}


# ---------------------------------------------------------------------------
# 2. Backward API compatibility & evidence classification
# ---------------------------------------------------------------------------


def test_package_lazy_exports_match_all_and_documented_legacy_set():
    all_set = set(qit_solver.__all__)
    lazy_set = set(qit_solver._LAZY_EXPORTS)
    legacy_set = set(qit_solver._LEGACY_NON_ALL_EXPORTS)
    assert all_set.issubset(lazy_set)
    assert lazy_set - all_set == legacy_set
    assert len(qit_solver.__all__) == len(all_set), "Duplicate entries in qit_solver.__all__"
    assert all_set.issubset(set(dir(qit_solver)))
    with pytest.raises(AttributeError):
        getattr(qit_solver, "_definitely_nonexistent_symbol_155")


@pytest.mark.parametrize("symbol", sorted(qit_solver._LAZY_EXPORTS.keys()))
def test_package_lazy_export_resolves_to_exact_canonical_target(symbol):
    """Pure import/attribute contract for every exported symbol in __all__ and legacy non-__all__."""
    module_name, attr_name = qit_solver._LAZY_EXPORTS[symbol]
    resolved_first = getattr(qit_solver, symbol)
    resolved_second = getattr(qit_solver, symbol)
    canonical = getattr(importlib.import_module(module_name), attr_name)
    assert resolved_first is canonical
    assert resolved_second is resolved_first


def test_package_star_import_resolves_every_all_symbol():
    ns: dict[str, object] = {}
    exec("from qit_solver import *", ns)
    for symbol in qit_solver.__all__:
        assert symbol in ns, f"Missing symbol in `from qit_solver import *`: {symbol}"
        module_name, attr_name = qit_solver._LAZY_EXPORTS[symbol]
        canonical = getattr(importlib.import_module(module_name), attr_name)
        assert ns[symbol] is canonical
    assert callable(ns["intake"])


def test_intake_collision_both_import_orders_and_idempotence():
    """Verify `qit_solver.intake` stays callable under both import orders without losing submodule access."""
    saved_attr = qit_solver.__dict__.get("intake")
    saved_has_attr = "intake" in qit_solver.__dict__
    saved_submod = sys.modules.get("qit_solver.intake")

    def _reset_intake_state() -> None:
        qit_solver.__dict__.pop("intake", None)
        sys.modules.pop("qit_solver.intake", None)

    try:
        # Order A: `from qit_solver import intake` BEFORE importing submodule `qit_solver.intake`
        _reset_intake_state()
        ns_a: dict[str, object] = {}
        exec("from qit_solver import intake as fn1", ns_a)
        submod_a = importlib.import_module("qit_solver.intake")
        exec("from qit_solver import intake as fn2", ns_a)
        exec("from qit_solver.intake import IntakeError", ns_a)
        assert isinstance(submod_a, types.ModuleType)
        assert callable(ns_a["fn1"])
        assert ns_a["fn1"] is ns_a["fn2"]
        assert ns_a["fn1"] is submod_a.intake
        assert ns_a["IntakeError"] is submod_a.IntakeError
        assert getattr(qit_solver, "intake") is submod_a.intake

        # Order B: importing submodule `qit_solver.intake` BEFORE `from qit_solver import intake`
        _reset_intake_state()
        submod_b = importlib.import_module("qit_solver.intake")
        assert isinstance(submod_b, types.ModuleType)
        assert "intake" not in qit_solver.__dict__
        ns_b: dict[str, object] = {}
        exec("from qit_solver import intake as fn1", ns_b)
        exec("from qit_solver import intake as fn2", ns_b)
        exec("from qit_solver.intake import solve_intake", ns_b)
        assert callable(ns_b["fn1"])
        assert ns_b["fn1"] is ns_b["fn2"]
        assert ns_b["fn1"] is submod_b.intake
        assert ns_b["solve_intake"] is submod_b.solve_intake
        assert sys.modules["qit_solver.intake"] is submod_b
    finally:
        _reset_intake_state()
        if saved_submod is not None:
            sys.modules["qit_solver.intake"] = saved_submod
        if saved_has_attr:
            qit_solver.__dict__["intake"] = saved_attr


def test_adapter_lazy_compat_getattr():
    assert callable(getattr(adapter_mod, "quantum_candidate"))
    assert callable(getattr(adapter_mod, "random_candidate"))
    with pytest.raises(AttributeError):
        getattr(adapter_mod, "_definitely_nonexistent_adapter_attr")


@pytest.mark.parametrize("solver,status,proof,expected", [
    ("exact_reference", "ERROR", "PROVEN_OPTIMAL", "NO_VALID_SOLUTION"),
    ("cp_sat", "TIMEOUT", "PROVEN_OPTIMAL", "NO_VALID_SOLUTION"),
    ("classical_heuristic", "UNSUPPORTED", "NONE", "NO_VALID_SOLUTION"),
    ("exact_reference", "SUCCESS", "PROVEN_OPTIMAL", "VALIDATED_PROVEN_OPTIMAL"),
    ("cp_sat", "SUCCESS", "PROVEN_OPTIMAL", "VALIDATED_PROVEN_OPTIMAL"),
    ("exact_reference", "SUCCESS", "NONE", "VALIDATED_FEASIBLE_HEURISTIC"),
    ("cp_sat", "SUCCESS", "NONE", "VALIDATED_FEASIBLE_CP_SAT"),
    ("classical_heuristic", "SUCCESS", "PROVEN_OPTIMAL", "VALIDATED_FEASIBLE_HEURISTIC"),
    ("quantum_local", "SUCCESS", "NONE", "VALIDATED_FEASIBLE_LOCAL_SIMULATOR"),
    ("quantum_raw", "SUCCESS", "PROVEN_OPTIMAL", "VALIDATED_FEASIBLE_LOCAL_SIMULATOR"),
    ("quantum_repaired", "SUCCESS", "NONE", "VALIDATED_FEASIBLE_LOCAL_SIMULATOR"),
    ("random_raw", "SUCCESS", "NONE", "VALIDATED_FEASIBLE_RANDOM_CONTROL"),
    ("random_repaired", "SUCCESS", "PROVEN_OPTIMAL", "VALIDATED_FEASIBLE_RANDOM_CONTROL"),
    ("unknown_solver", "SUCCESS", "NONE", "VALIDATED_FEASIBLE_HEURISTIC"),
])
def test_evidence_class_preserves_benchmark_api(solver, status, proof, expected):
    result = {"status": status, "proof_status": proof}
    assert benchmark.evidence_class is evidence_class
    assert benchmark.evidence_class(solver, result) == expected


# ---------------------------------------------------------------------------
# 3. Invalid result & proof anti-elevation guards (pure functions, no solver)
# ---------------------------------------------------------------------------


def _tiny_ra_problem():
    return parse_problem_dict({
        "problem_id": "pure_ra_155",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1"],
        "resources": ["R1"],
        "capacities": {"R1": 1},
        "drop_enabled": False,
        "cost_matrix": {"T1": {"R1": 3.0}},
    })


def test_proof_status_rejects_dict_unminted_and_forged_proofs():
    problem = _tiny_ra_problem()
    assignment = {"T1": "R1"}
    report = validate_candidate_solution(
        problem,
        CandidateAssignment(assignment=assignment, solver_reported_objective=3.0, solver_id=EXACT_REFERENCE_SOLVER_ID),
    )
    assert report.validation_status == "VALID"

    # Plain dict can never mint or elevate proof
    plain_dict = {
        "problem_id": problem.problem_id,
        "problem_type": problem.problem_type,
        "solver_id": EXACT_REFERENCE_SOLVER_ID,
        "selected_solver": EXACT_REFERENCE_SOLVER_ID,
        "solver_status": "OPTIMAL",
        "assignment": assignment,
        "solution": assignment,
        "objective_value": 3.0,
        "validation_status": "VALID",
        "metadata": {"method": "exhaustive_enumeration", "origin": "solver_execution"},
    }
    assert proof_status(problem, plain_dict, report) == NO_PROOF

    # Unminted SolverResult (execution_proof=None) cannot elevate to PROVEN_OPTIMAL
    unminted = SolverResult(
        problem_id=problem.problem_id,
        problem_type=problem.problem_type,
        solver_id=EXACT_REFERENCE_SOLVER_ID,
        solver_status="OPTIMAL",
        assignment=assignment,
        solver_reported_objective=3.0,
        recalculated_objective=3.0,
        is_feasible=True,
        resource_usage={"R1": 1},
        validation_status="VALID",
        validation_report=report,
        metadata={"method": "exhaustive_enumeration", "origin": "solver_execution"},
        execution_proof=None,
    )
    assert proof_status(problem, unminted, report) == NO_PROOF

    # Forged proof object cannot elevate to PROVEN_OPTIMAL
    forged = SolverResult(
        problem_id=problem.problem_id,
        problem_type=problem.problem_type,
        solver_id=CP_SAT_SOLVER_ID,
        solver_status="OPTIMAL",
        assignment=assignment,
        solver_reported_objective=3.0,
        recalculated_objective=3.0,
        is_feasible=True,
        resource_usage={"R1": 1},
        validation_status="VALID",
        validation_report=report,
        metadata={"origin": "solver_execution", "optimality_gap": 0.0},
        execution_proof=object(),
    )
    assert proof_status(problem, forged, report) == NO_PROOF
    assert PROVEN_OPTIMAL != NO_PROOF


def test_worker_verify_rejects_invalid_and_tampered_objective():
    problem = _tiny_ra_problem()
    with pytest.raises(SolutionValidationError):
        http_worker._verify(problem, {"validation_status": "INVALID", "assignment": {"T1": "R1"}, "objective_value": 3.0})
    with pytest.raises(SolutionValidationError):
        http_worker._verify(problem, {"validation_status": "VALID", "assignment": {"T1": "R1"}, "objective_value": 999.0})


# ---------------------------------------------------------------------------
# 4. Bounded memory / timeout / 503-504-507 policy preservation (pure + mock)
# ---------------------------------------------------------------------------


def test_execution_config_enforces_rlimit_and_timeout_bounds(monkeypatch):
    for key in (
        "QIT_HTTP_SOLVER_TIMEOUT_SECONDS",
        "QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS",
        "QIT_HTTP_SOLVER_MEMORY_MB",
        "QIT_HTTP_SOLVER_MAX_ACTIVE",
    ):
        monkeypatch.delenv(key, raising=False)

    cfg = ExecutionConfig.from_environment()
    assert cfg.memory_mb == 1024  # #448
    assert cfg.timeout_seconds == 30.0
    assert cfg.max_timeout_seconds == 40.0
    assert cfg.max_active == 2

    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "127")
    with pytest.raises(ValueError):
        ExecutionConfig.from_environment()

    monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "128")
    assert ExecutionConfig.from_environment().memory_mb == 128

    # #412: sert tavan 40 s; tam sınır kabul edilir, üstü ve eski 120 s reddedilir.
    monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS", "40")
    assert ExecutionConfig.from_environment().max_timeout_seconds == 40.0
    for too_high in ("40.5", "120"):
        monkeypatch.setenv("QIT_HTTP_SOLVER_MAX_TIMEOUT_SECONDS", too_high)
        with pytest.raises(ValueError):
            ExecutionConfig.from_environment()


def test_solver_capacity_enforces_max_active_limit():
    cap = SolverCapacity()
    assert cap.acquire(2) is True
    assert cap.acquire(2) is True
    assert cap.acquire(2) is False
    cap.release()
    assert cap.acquire(2) is True
    cap.release()
    cap.release()
    assert cap.active == 0


class _FakeSubprocess:
    def __init__(self, returncode=0, stdout=b"", stderr=b"", raise_timeout=False):
        self.pid = 999999
        self.returncode = returncode
        self._stdout = stdout
        self._stderr = stderr
        self._raise_timeout = raise_timeout

    async def communicate(self, _input=None):
        if self._raise_timeout:
            raise asyncio.TimeoutError()
        return self._stdout, self._stderr

    async def wait(self):
        return self.returncode


def test_http_execution_mocked_busy_timeout_resource_limit_and_crash(monkeypatch):
    cap = SolverCapacity()
    monkeypatch.setattr(http_execution, "capacity", cap)
    stop_mock = AsyncMock()
    monkeypatch.setattr(http_execution, "_stop", stop_mock)

    # 1) Busy (503 path): fill both slots without spawning anything
    assert cap.acquire(2) and cap.acquire(2)
    with pytest.raises(ExecutionFailure) as exc_busy:
        asyncio.run(http_execution.execute("solve", {}))
    assert exc_busy.value.kind == "busy"
    cap.release()
    cap.release()

    # 2) Explicit memory failure marker -> resource_limit (507 path)
    async def _fake_exec_oom(*_args, **_kwargs):
        return _FakeSubprocess(returncode=1, stderr=b"ImportError: failed to map segment from shared object")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_exec_oom)
    with pytest.raises(ExecutionFailure) as exc_oom:
        asyncio.run(http_execution.execute("solve", {}))
    assert exc_oom.value.kind == "resource_limit"
    assert cap.active == 0

    # 3) Unexplained non-zero exit -> crash (fail-closed 500 path, never misclassified as 507)
    async def _fake_exec_crash(*_args, **_kwargs):
        return _FakeSubprocess(returncode=-9, stderr=b"")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_exec_crash)
    with pytest.raises(ExecutionFailure) as exc_crash:
        asyncio.run(http_execution.execute("solve", {}))
    assert exc_crash.value.kind == "crash"
    assert cap.active == 0

    # 4) Timeout -> timeout (504 path) + cleanup invoked + slot released
    async def _fake_exec_timeout(*_args, **_kwargs):
        return _FakeSubprocess(returncode=None, raise_timeout=True)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_exec_timeout)
    with pytest.raises(ExecutionFailure) as exc_to:
        asyncio.run(http_execution.execute("solve", {}))
    assert exc_to.value.kind == "timeout"
    assert stop_mock.await_count >= 1
    assert cap.active == 0


def test_api_execution_error_maps_503_504_507_and_500():
    err_503 = _execution_error(ExecutionFailure("busy"))
    assert err_503.status == 503 and err_503.code == "solver_busy"

    err_504 = _execution_error(ExecutionFailure("timeout"))
    assert err_504.status == 504 and err_504.code == "solver_timeout"

    err_504_solver = _execution_error(ExecutionFailure("solver_timeout"))
    assert err_504_solver.status == 504 and err_504_solver.code == "solver_timeout"

    err_507 = _execution_error(ExecutionFailure("resource_limit"))
    assert err_507.status == 507 and err_507.code == "solver_resource_limit"

    err_500 = _execution_error(ExecutionFailure("crash"))
    assert err_500.status == 500
