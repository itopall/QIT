"""Zero-NumPy, zero-Pandas CP-SAT adapter over OR-Tools C++ pybind11 helpers.

Why this exists (Issue #96 / #155):
Importing ``ortools.sat.python.cp_model`` unconditionally imports ``numpy`` and
``pandas``, which dynamically loads ``libscipy_openblas64_``. Under Linux
``RLIMIT_AS`` (around 80-104 MiB), OpenBLAS's C ELF constructor
(``gotoblas_init -> blas_memory_alloc``) can deadlock on its pthread spin/init
path when internal allocation falls back across threads/buffers. QIT's CP-SAT
adapters only need pure integer/scheduling primitives provided directly by
``ortools.sat.python.cp_model_helper`` and
``ortools.util.python.sorted_interval_list``, neither of which links OpenBLAS or
NumPy. Constructing ``CpModelProto`` directly avoids ``CpBaseModel`` (whose
C++ constructor calls ``PyImport_ImportModule("numpy")``) while preserving full
CP-SAT protobuf and solver fidelity.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Sequence, Tuple, Union

from ortools.sat.python import cp_model_helper as cmh
from ortools.util.python import sorted_interval_list as sil

Domain = sil.Domain
IntVar = cmh.IntVar
IntervalVar = cmh.IntervalVar
LinearExpr = cmh.LinearExpr
BoundedLinearExpression = cmh.BoundedLinearExpression

OPTIMAL = cmh.OPTIMAL
FEASIBLE = cmh.FEASIBLE
INFEASIBLE = cmh.INFEASIBLE
UNKNOWN = cmh.UNKNOWN
MODEL_INVALID = cmh.MODEL_INVALID


def _literal_index(literal: Any, model: Any = None) -> int:
    if isinstance(literal, bool):
        if model is not None:
            return int(model._get_or_make_boolean_index(literal))
        raise TypeError(f"Expected CP-SAT literal, got raw bool {literal!r}")
    if isinstance(literal, (cmh.IntVar, cmh.NotBooleanVariable, cmh.Literal)):
        return int(literal.index)
    if isinstance(literal, int) and model is not None and literal in (0, 1):
        return int(model._get_or_make_boolean_index(bool(literal)))
    raise TypeError(f"Expected CP-SAT literal, got {type(literal).__name__!r}")


def _fill_linear_expr_proto(target_proto: Any, expr: Any) -> None:
    if isinstance(expr, bool):
        target_proto.offset = 1 if expr else 0
        return
    if isinstance(expr, int):
        target_proto.offset = int(expr)
        return
    flat = cmh.FlatIntExpr(expr)
    if not flat.ok:
        raise TypeError(f"Unsupported CP-SAT linear expression: {expr!r}")
    for var in flat.vars:
        target_proto.vars.append(var.index)
    target_proto.coeffs.extend(flat.coeffs)
    target_proto.offset = int(flat.offset)


class Constraint:
    """Lightweight handle to a constraint inside ``CpModelProto``."""

    def __init__(self, model_proto: Any, index: int, model: Any = None) -> None:
        self._model_proto = model_proto
        self._index = index
        self._model = model

    @property
    def index(self) -> int:
        return self._index

    def Index(self) -> int:
        return self._index

    @property
    def proto(self) -> Any:
        return self._model_proto.constraints[self._index]

    def Proto(self) -> Any:
        return self._model_proto.constraints[self._index]

    def OnlyEnforceIf(self, boolvar: Union[Any, Iterable[Any]]) -> "Constraint":
        items = boolvar if isinstance(boolvar, (list, tuple)) else (boolvar,)
        enf = self.proto.enforcement_literal
        for lit in items:
            enf.append(_literal_index(lit, self._model))
        return self

    only_enforce_if = OnlyEnforceIf

    def WithName(self, name: str) -> "Constraint":
        if name:
            self.proto.name = str(name)
        else:
            self.proto.clear_name()
        return self

    with_name = WithName


class CpModel:
    """Minimal zero-NumPy builder producing standard ``CpModelProto`` instances."""

    def __init__(self) -> None:
        self.model_proto = cmh.CpModelProto()
        self._constants: Dict[int, cmh.IntVar] = {}

    @property
    def proto(self) -> Any:
        return self.model_proto

    def Proto(self) -> Any:
        return self.model_proto

    def _add_constraint(self) -> Tuple[Constraint, Any]:
        idx = len(self.model_proto.constraints)
        ct_proto = self.model_proto.constraints.add()
        return Constraint(self.model_proto, idx, self), ct_proto

    def _get_or_make_boolean_index(self, literal: Any) -> int:
        if isinstance(literal, (cmh.IntVar, cmh.NotBooleanVariable, cmh.Literal)):
            return int(literal.index)
        if isinstance(literal, bool):
            return int(self.NewConstant(1 if literal else 0).index)
        if isinstance(literal, int) and literal in (0, 1):
            return int(self.NewConstant(int(literal)).index)
        raise TypeError(f"Expected CP-SAT literal, got {type(literal).__name__!r}")

    def NewBoolVar(self, name: str = "") -> cmh.IntVar:
        var = cmh.IntVar(self.model_proto).with_domain(Domain(0, 1))
        return var.with_name(name) if name else var

    new_bool_var = NewBoolVar

    def NewIntVar(self, lb: int, ub: int, name: str = "") -> cmh.IntVar:
        var = cmh.IntVar(self.model_proto).with_domain(Domain(int(lb), int(ub)))
        return var.with_name(name) if name else var

    new_int_var = NewIntVar

    def NewIntVarFromDomain(self, domain: Domain, name: str = "") -> cmh.IntVar:
        var = cmh.IntVar(self.model_proto).with_domain(domain)
        return var.with_name(name) if name else var

    new_int_var_from_domain = NewIntVarFromDomain

    def NewConstant(self, value: int) -> cmh.IntVar:
        val = int(value)
        cached = self._constants.get(val)
        if cached is None:
            cached = cmh.IntVar(self.model_proto).with_domain(Domain(val, val))
            self._constants[val] = cached
        return cached

    new_constant = NewConstant

    def Add(self, ct: Union[cmh.BoundedLinearExpression, bool]) -> Constraint:
        if isinstance(ct, cmh.BoundedLinearExpression):
            if not ct.ok:
                raise ValueError("Cannot add invalid BoundedLinearExpression to CpModel")
            wrap, ct_proto = self._add_constraint()
            for var in ct.vars:
                ct_proto.linear.vars.append(var.index)
            ct_proto.linear.coeffs.extend(ct.coeffs)
            bounds = ct.bounds
            if ct.offset:
                shift = -int(ct.offset)
                bounds = bounds.addition_with(Domain(shift, shift))
            ct_proto.linear.domain.extend(bounds.flattened_intervals())
            return wrap
        if isinstance(ct, bool):
            wrap, ct_proto = self._add_constraint()
            if ct:
                # Empty bool_and is trivially satisfied.
                ct_proto.bool_and.literals.extend(())
            else:
                # Empty bool_or is unsatisfiable.
                ct_proto.bool_or.literals.extend(())
            return wrap
        raise TypeError(f"Unsupported CpModel constraint type: {type(ct).__name__!r}")

    add = Add

    def NewIntervalVar(self, start: Any, size: Any, end: Any, name: str = "") -> cmh.IntervalVar:
        wrap, ct_proto = self._add_constraint()
        if name:
            ct_proto.name = str(name)
        _fill_linear_expr_proto(ct_proto.interval.start, start)
        _fill_linear_expr_proto(ct_proto.interval.size, size)
        _fill_linear_expr_proto(ct_proto.interval.end, end)
        return cmh.IntervalVar(self.model_proto, wrap.index)

    new_interval_var = NewIntervalVar

    def NewOptionalIntervalVar(
        self, start: Any, size: Any, end: Any, is_present: Any, name: str = ""
    ) -> cmh.IntervalVar:
        wrap, ct_proto = self._add_constraint()
        if name:
            ct_proto.name = str(name)
        ct_proto.enforcement_literal.append(_literal_index(is_present, self))
        _fill_linear_expr_proto(ct_proto.interval.start, start)
        _fill_linear_expr_proto(ct_proto.interval.size, size)
        _fill_linear_expr_proto(ct_proto.interval.end, end)
        return cmh.IntervalVar(self.model_proto, wrap.index)

    new_optional_interval_var = NewOptionalIntervalVar

    def AddNoOverlap(self, interval_vars: Iterable[cmh.IntervalVar]) -> Constraint:
        wrap, ct_proto = self._add_constraint()
        for iv in interval_vars:
            ct_proto.no_overlap.intervals.append(iv.index)
        return wrap

    add_no_overlap = AddNoOverlap

    def AddCircuit(self, arcs: Sequence[Tuple[int, int, Any]]) -> Constraint:
        arc_list = list(arcs)
        if not arc_list:
            raise ValueError("AddCircuit expects a non-empty sequence of arcs")
        wrap, ct_proto = self._add_constraint()
        for tail, head, lit in arc_list:
            ct_proto.circuit.tails.append(int(tail))
            ct_proto.circuit.heads.append(int(head))
            ct_proto.circuit.literals.append(_literal_index(lit, self))
        return wrap

    add_circuit = AddCircuit

    def AddMultipleCircuit(self, arcs: Sequence[Tuple[int, int, Any]]) -> Constraint:
        """Routes constraint: node 0 is the depot of any number of routes covering all other nodes."""
        arc_list = list(arcs)
        if not arc_list:
            raise ValueError("AddMultipleCircuit expects a non-empty sequence of arcs")
        wrap, ct_proto = self._add_constraint()
        for tail, head, lit in arc_list:
            ct_proto.routes.tails.append(int(tail))
            ct_proto.routes.heads.append(int(head))
            ct_proto.routes.literals.append(_literal_index(lit, self))
        return wrap

    add_multiple_circuit = AddMultipleCircuit

    def _add_bool_literals(self, attr: str, literals: Iterable[Any]) -> Constraint:
        wrap, ct_proto = self._add_constraint()
        target = getattr(ct_proto, attr).literals
        for lit in literals:
            target.append(_literal_index(lit, self))
        return wrap

    def AddBoolOr(self, literals: Iterable[Any]) -> Constraint:
        return self._add_bool_literals("bool_or", literals)

    add_bool_or = AddBoolOr

    def AddBoolAnd(self, literals: Iterable[Any]) -> Constraint:
        return self._add_bool_literals("bool_and", literals)

    add_bool_and = AddBoolAnd

    def AddAtMostOne(self, literals: Iterable[Any]) -> Constraint:
        return self._add_bool_literals("at_most_one", literals)

    add_at_most_one = AddAtMostOne

    def AddExactlyOne(self, literals: Iterable[Any]) -> Constraint:
        return self._add_bool_literals("exactly_one", literals)

    add_exactly_one = AddExactlyOne

    def AddImplication(self, a: Any, b: Any) -> Constraint:
        return self.AddBoolAnd([b]).OnlyEnforceIf(a)

    add_implication = AddImplication

    def AddMaxEquality(self, target: Any, *expressions: Any) -> Constraint:
        wrap, ct_proto = self._add_constraint()
        _fill_linear_expr_proto(ct_proto.lin_max.target, target)
        items = (
            expressions[0]
            if (len(expressions) == 1 and isinstance(expressions[0], Iterable))
            else expressions
        )
        for expr in items:
            item = ct_proto.lin_max.exprs.add()
            _fill_linear_expr_proto(item, expr)
        return wrap

    add_max_equality = AddMaxEquality

    def _set_objective(self, obj: Any, *, maximize: bool) -> None:
        self.model_proto.clear_objective()
        self.model_proto.clear_floating_point_objective()
        obj_proto = self.model_proto.objective
        if isinstance(obj, bool):
            obj_proto.offset = float(1 if obj else 0)
            obj_proto.scaling_factor = 1.0
            return
        if isinstance(obj, int):
            obj_proto.offset = float(int(obj))
            obj_proto.scaling_factor = 1.0
            return
        sign = -1 if maximize else 1
        obj_proto.scaling_factor = float(sign)
        flat = cmh.FlatIntExpr(obj)
        if not flat.ok:
            raise TypeError(f"Unsupported CP-SAT objective expression: {obj!r}")
        for var in flat.vars:
            obj_proto.vars.append(var.index)
        obj_proto.coeffs.extend(sign * int(c) for c in flat.coeffs)
        obj_proto.offset = float(sign * int(flat.offset))

    def Minimize(self, obj: Any) -> None:
        self._set_objective(obj, maximize=False)

    minimize = Minimize

    def Maximize(self, obj: Any) -> None:
        self._set_objective(obj, maximize=True)

    maximize = Maximize

    def has_objective(self) -> bool:
        return bool(
            self.model_proto.has_objective()
            or self.model_proto.has_floating_point_objective()
        )

    HasObjective = has_objective

    def clear_objective(self) -> None:
        self.model_proto.clear_objective()
        self.model_proto.clear_floating_point_objective()

    ClearObjective = clear_objective

    def add_hint(self, var: Any, value: int) -> None:
        """Suggest a starting value for ``var`` (a solution hint, not a constraint)."""
        self.model_proto.solution_hint.vars.append(int(var.index))
        self.model_proto.solution_hint.values.append(int(value))

    AddHint = add_hint

    def clear_hints(self) -> None:
        self.model_proto.clear_solution_hint()

    ClearHints = clear_hints

    def validate(self) -> str:
        return str(cmh.CpSatHelper.validate_model(self.model_proto))

    Validate = validate

    def model_stats(self) -> str:
        return str(cmh.CpSatHelper.model_stats(self.model_proto))

    ModelStats = model_stats


class CpSolver:
    """Minimal CP-SAT solver wrapper using ``SolveWrapper`` and ``SatParameters``."""

    def __init__(self) -> None:
        self.parameters = cmh.SatParameters()
        self.__response: Any = None

    def _checked_response(self) -> Any:
        if self.__response is None:
            raise RuntimeError("solve() has not been called.")
        return self.__response

    def Solve(self, model: CpModel) -> Any:
        wrapper = cmh.SolveWrapper()
        wrapper.set_parameters(self.parameters)
        self.__response = wrapper.solve(model.proto)
        return self.__response.status

    solve = Solve

    def StatusName(self, status: Any = None) -> str:
        if status is None:
            status = self._checked_response().status
        return getattr(status, "name", str(status).rsplit(".", 1)[-1])

    status_name = StatusName

    @property
    def objective_value(self) -> float:
        return float(self._checked_response().objective_value)

    def ObjectiveValue(self) -> float:
        return self.objective_value

    @property
    def best_objective_bound(self) -> float:
        return float(self._checked_response().best_objective_bound)

    def BestObjectiveBound(self) -> float:
        return self.best_objective_bound

    def Value(self, expr: Any) -> int:
        return cmh.ResponseHelper.value(self._checked_response(), expr)

    value = Value

    def BooleanValue(self, lit: Any) -> bool:
        return cmh.ResponseHelper.boolean_value(self._checked_response(), lit)

    boolean_value = BooleanValue

    @property
    def wall_time(self) -> float:
        return float(self._checked_response().wall_time)

    def WallTime(self) -> float:
        return self.wall_time

    def ResponseStats(self) -> str:
        return cmh.CpSatHelper.solver_response_stats(self._checked_response())

    response_stats = ResponseStats
