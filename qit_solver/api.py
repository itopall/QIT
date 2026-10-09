"""Stateless HTTP boundary for the accepted QIT product services."""

from __future__ import annotations

import asyncio
import json
import math
from typing import Any

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import UploadFile
from pathlib import Path

from qit_solver.constants import SUPPORTED_SOLVER_IDS
from qit_solver.exceptions import ProblemValidationError, SolutionValidationError, SolverExecutionError
from qit_solver.intake import IntakeError, OBJECTIVES, intake
from qit_solver.model import SUPPORTED_PROBLEM_FAMILIES, parse_problem_dict
from qit_solver.quantum_search import DEFAULT_MAX_PARAMETER_EVALUATIONS, DEFAULT_MAX_TOTAL_SHOTS
from qit_solver.registry import create_default_registry
from qit_solver.service import solve
from qit_solver.draft import DeterministicProblemInterpreter, DraftError, preview as draft_preview, draft_to_intake
from qit_solver.llm_interpreter import LLMProblemInterpreter, InterpretationFailure, configured_llm_providers
from qit_solver.decision import solve_and_analyze, compare_solvers, scenario
from qit_solver.http_execution import execute, ExecutionFailure
from qit_solver.business.workforce import WorkforceInputError, build_workforce_model
from qit_solver.business.import_files import ImportError as WorkforceImportError, MAX_FILE_BYTES, import_workforce, template_bytes
from qit_solver.business.production_import import import_production, template_bytes as production_template_bytes
from qit_solver.version import __version__

app = FastAPI(title="QIT Solver", version=__version__)
_WEB = Path(__file__).resolve().parent / "web"
app.mount("/static", StaticFiles(directory=_WEB), name="static")


@app.get("/", include_in_schema=False)
def web_app() -> FileResponse:
    return FileResponse(_WEB / "index.html", media_type="text/html")


class APIError(Exception):
    def __init__(self, code: str, message: str, status: int, details: dict[str, Any] | None = None):
        self.code, self.message, self.status, self.details = code, message, status, details or {}


def _error(code: str, message: str, status: int, details: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "details": details or {}}}, status_code=status)


@app.exception_handler(APIError)
async def api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    return _error(exc.code, exc.message, exc.status, exc.details)


@app.exception_handler(Exception)
async def unexpected_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return _error("INTERNAL_ERROR", "Internal service error", 500)


def _reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON value {value} is not allowed")


def _finite(value: Any) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(_finite(k) and _finite(v) for k, v in value.items())
    if isinstance(value, list):
        return all(_finite(v) for v in value)
    return True


async def _envelope(request: Request, allowed: set[str]) -> dict[str, Any]:
    try:
        body = json.loads(await request.body(), parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError) as exc:
        raise APIError("INVALID_REQUEST", f"Malformed JSON body: {exc}", 400) from exc
    if not isinstance(body, dict) or not _finite(body):
        raise APIError("INVALID_REQUEST", "Request must be a finite JSON object", 400)
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise APIError("INVALID_REQUEST", "Unknown request fields", 400, {"fields": unknown})
    if "problem" not in body or not isinstance(body["problem"], dict):
        raise APIError("INVALID_REQUEST", "problem must be an object", 400)
    if "strict" in body and type(body["strict"]) is not bool:
        raise APIError("INVALID_REQUEST", "strict must be a boolean", 400)
    if "solver" in body:
        if not isinstance(body["solver"], str):
            raise APIError("INVALID_REQUEST", "solver must be a supported string ID", 400)
        if body["solver"] not in SUPPORTED_SOLVER_IDS:
            raise APIError("UNSUPPORTED_SOLVER", f"Unsupported solver {body['solver']!r}", 422)
    if "quantum" in body:
        body["quantum"] = _quantum_config(body["quantum"])
        if body.get("solver", "auto") != "quantum_local":
            raise APIError("INVALID_REQUEST", "quantum settings require solver quantum_local", 400)
    return body


def _quantum_config(value: Any) -> dict[str, Any]:
    keys = {"quantum_strategy", "shots", "seed", "gamma", "beta", "gamma_grid", "beta_grid",
            "max_parameter_evaluations", "max_total_shots"}
    if not isinstance(value, dict) or set(value) - keys:
        raise APIError("INVALID_REQUEST", "Malformed quantum configuration", 400)
    strategy = value.get("quantum_strategy", "fixed")
    if strategy not in ("fixed", "parameter_search"):
        raise APIError("INVALID_REQUEST", "Invalid quantum_strategy", 400)
    for key in ("shots", "seed", "max_parameter_evaluations", "max_total_shots"):
        if key in value and type(value[key]) is not int:
            raise APIError("INVALID_REQUEST", f"{key} must be an integer", 400)
    for key in ("shots", "max_parameter_evaluations", "max_total_shots"):
        if key in value and value[key] <= 0:
            raise APIError("INVALID_REQUEST", f"{key} must be positive", 400)
    if value.get("max_parameter_evaluations", 1) > DEFAULT_MAX_PARAMETER_EVALUATIONS:
        raise APIError("INVALID_REQUEST", "parameter evaluation limit cannot exceed service bound", 400)
    if value.get("max_total_shots", 1) > DEFAULT_MAX_TOTAL_SHOTS:
        raise APIError("INVALID_REQUEST", "total shot limit cannot exceed service bound", 400)
    if strategy == "fixed" and ("gamma_grid" in value or "beta_grid" in value):
        raise APIError("INVALID_REQUEST", "Grids require parameter_search", 400)
    if strategy == "parameter_search" and ("gamma" in value or "beta" in value):
        raise APIError("INVALID_REQUEST", "Scalar parameters require fixed strategy", 400)
    for key in ("gamma", "beta"):
        if key in value and (type(value[key]) not in (int, float) or not math.isfinite(value[key])):
            raise APIError("INVALID_REQUEST", f"{key} must be finite numeric", 400)
    for key in ("gamma_grid", "beta_grid"):
        if key in value and (not isinstance(value[key], list) or not value[key] or
                             any(type(x) not in (int, float) or not math.isfinite(x) for x in value[key])):
            raise APIError("INVALID_REQUEST", f"{key} must be a nonempty finite numeric list", 400)
    # Enforce the hard service ceilings even when callers request a larger grid or shot count.
    grid_size = len(value.get("gamma_grid", [0.2, 0.7])) * len(value.get("beta_grid", [0.4, 0.8])) if strategy == "parameter_search" else 1
    if grid_size > min(value.get("max_parameter_evaluations", DEFAULT_MAX_PARAMETER_EVALUATIONS), DEFAULT_MAX_PARAMETER_EVALUATIONS):
        raise APIError("INVALID_REQUEST", "parameter evaluation budget exceeded", 400)
    if grid_size * value.get("shots", 1024) > min(value.get("max_total_shots", DEFAULT_MAX_TOTAL_SHOTS), DEFAULT_MAX_TOTAL_SHOTS):
        raise APIError("INVALID_REQUEST", "total quantum shot budget exceeded", 400)
    return dict(value)


def _service_error(exc: Exception) -> APIError:
    if isinstance(exc, IntakeError):
        status = exc.result.status
        code = {"NEEDS_CLARIFICATION": "INTAKE_NEEDS_CLARIFICATION", "AMBIGUOUS": "INTAKE_AMBIGUOUS",
                "UNSUPPORTED": "INTAKE_UNSUPPORTED", "INVALID": "INTAKE_INVALID"}[status]
        return APIError(code, str(exc), 409 if status in ("NEEDS_CLARIFICATION", "AMBIGUOUS") else 422,
                        {"intake": exc.result.to_dict()})
    if isinstance(exc, ProblemValidationError):
        return APIError("INVALID_PROBLEM", str(exc), 400)
    if isinstance(exc, SolutionValidationError):
        return APIError("SOLUTION_VALIDATION_FAILED", str(exc), 422)
    if isinstance(exc, SolverExecutionError):
        msg = str(exc)
        if msg.startswith('NO_FEASIBLE_SCHEDULE'):
            return APIError('NO_FEASIBLE_SCHEDULE', msg, 422)
        if msg.startswith('HEURISTIC_NO_SCHEDULE'):
            return APIError('HEURISTIC_NO_SCHEDULE', msg, 422)
        if "safety guard" in msg or "safety bound" in msg:
            return APIError("EXACT_SAFETY_BOUND", msg, 422)
        if "Unsupported capability" in msg or "capability limit" in msg or "Unsupported problem type" in msg:
            return APIError("UNSUPPORTED_CAPABILITY", msg, 422)
        return APIError("SOLVER_EXECUTION_FAILED", msg, 422)
    return APIError("INTERNAL_ERROR", "Internal service error", 500)


def _result(result: Any) -> JSONResponse:
    payload = result if isinstance(result, dict) else result.to_dict()
    try:
        json.dumps(payload, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise APIError("INTERNAL_ERROR", "Service returned non-JSON result", 500) from exc
    if payload.get("validation_status") != "VALID":
        raise APIError("SOLUTION_VALIDATION_FAILED", "Service returned an invalid solution", 422)
    return JSONResponse(payload)


def _execution_error(exc: ExecutionFailure) -> APIError:
    errors = {
        "timeout": ("solver_timeout", "Çözüm için ayrılan süre doldu. Yeniden deneyin.", 504),
        "resource_limit": ("solver_resource_limit", "Çözüm bellek sınırını aştı.", 507),
        "busy": ("solver_busy", "Çözücü kapasitesi dolu. Lütfen tekrar deneyin.", 503),
        "validation_failed": ("solver_validation_failed", "Çözüm bağımsız doğrulamadan geçemedi.", 422),
        "safety_bound": ("EXACT_SAFETY_BOUND", "Kesin çözüm güvenlik sınırını aşıyor.", 422),
        "unsupported_capability": ("UNSUPPORTED_CAPABILITY", "Seçilen çözücü bu problemi desteklemiyor.", 422),
        "invalid_problem": ("INVALID_PROBLEM", "Problem verileri geçersiz.", 400),
        "no_feasible_schedule": ("NO_FEASIBLE_SCHEDULE", "Tam arama uygulanabilir çizelge bulamadı.", 422),
        "heuristic_no_schedule": ("HEURISTIC_NO_SCHEDULE", "Sezgisel yöntem çizelge bulamadı; çözümsüzlük kanıtlanmadı.", 422),
        "unsupported_platform": ("solver_execution_failed", "Bu sunucuda güvenli çözücü yürütmesi desteklenmiyor.", 503),
        "configuration": ("solver_execution_failed", "Çözücü yapılandırması geçersiz.", 503),
    }
    code, message, status = errors.get(exc.kind, ("solver_execution_failed", "Çözücü işlemi tamamlanamadı.", 500))
    result_status = {"timeout": "TIMEOUT", "resource_limit": "RESOURCE_LIMIT",
                     "validation_failed": "VALIDATION_FAILED", "solver_error": "SOLVER_ERROR",
                     "crash": "SOLVER_ERROR"}.get(exc.kind)
    return APIError(code, message, status, {"status": result_status} if result_status else {})


async def _execute(request: Request, kind: str, problem: Any, *, solver: str = "auto", operation: dict | None = None,
                   quantum: dict | None = None) -> dict:
    async def disconnected() -> None:
        # The request body has already been read by each caller. ASGI receive
        # now yields the connection close event without consuming request data.
        while (await request.receive())["type"] != "http.disconnect":
            await asyncio.sleep(0.05)

    solver_task = asyncio.create_task(execute(kind, problem.to_dict(), solver=solver,
                                              operation=operation, quantum=quantum))
    disconnect_task = asyncio.create_task(disconnected())
    try:
        done, _ = await asyncio.wait((solver_task, disconnect_task), return_when=asyncio.FIRST_COMPLETED)
        if disconnect_task in done and solver_task not in done:
            solver_task.cancel()
            await asyncio.gather(solver_task, return_exceptions=True)
            raise asyncio.CancelledError
        return await solver_task
    except ExecutionFailure as exc:
        raise _execution_error(exc) from exc
    finally:
        if not solver_task.done():
            solver_task.cancel()
            await asyncio.gather(solver_task, return_exceptions=True)
        disconnect_task.cancel()
        await asyncio.gather(disconnect_task, return_exceptions=True)


def _solve_options(body: dict[str, Any], problem: Any) -> dict[str, Any]:
    solver_id = body.get("solver", "auto")
    if solver_id == "quantum_local":
        capability = create_default_registry().get(solver_id).can_solve(problem)
        if not capability.can_solve:
            raise APIError("UNSUPPORTED_CAPABILITY", capability.reason or "Unsupported capability", 422)
    return {"solver_id": solver_id, "quantum_config": body.get("quantum")}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "qit-solver"}


@app.get("/v1/capabilities")
def capabilities() -> dict[str, Any]:
    registry = create_default_registry()
    matrix = {family: [sid for sid in registry.list_solver_ids()
                       if family in registry.get(sid).supported_problem_families]
              for family in SUPPORTED_PROBLEM_FAMILIES}
    return {"api_version": "v1", "product_version": __version__, "problem_families": list(SUPPORTED_PROBLEM_FAMILIES),
            "solver_modes": list(SUPPORTED_SOLVER_IDS), "family_solver_capabilities": matrix,
            "objectives": {family: sorted(set(aliases.values())) for family, aliases in OBJECTIVES.items()},
            "intake_supported": True, "quantum_status": "EXPERIMENTAL_ONLY",
            "natural_language_draft": True, "natural_language_auto_solve": False,
            "human_approval_required": True, "problem_draft_interpretation": "deterministic_mvp",
            "deterministic_interpreter": True, "llm_interpreter_boundary": True,
            "configured_llm_providers": configured_llm_providers()}


@app.post('/v1/business/workforce/model')
async def workforce_business_model(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem'})
    try:
        result = await run_in_threadpool(build_workforce_model, body['problem'])
    except WorkforceInputError as exc:
        raise APIError(exc.code, str(exc), 422, {'recovery': exc.recovery}) from exc
    return JSONResponse(result)


@app.post('/v1/business/workforce/import')
async def workforce_import(request: Request) -> JSONResponse:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 4 * MAX_FILE_BYTES + 100_000:
            raise APIError('IMPORT_TOO_LARGE', 'Yükleme boyutu sınırı aşıldı.', 413)

    async def receive() -> dict:
        return {'type': 'http.request', 'body': bytes(body), 'more_body': False}

    bounded_request = Request(request.scope, receive)
    try:
        async with bounded_request.form(max_files=4, max_fields=0) as form:
            if len(form) != len(set(form.keys())) or set(form) not in ({'employees', 'tasks'}, {'workbook'}):
                raise APIError('INVALID_IMPORT', 'İki CSV dosyası veya tek Excel dosyası seçin.', 400)
            files = {}
            for key, value in form.items():
                if not isinstance(value, UploadFile):
                    raise APIError('INVALID_IMPORT', 'Dosya alanı bekleniyor.', 400)
                data = await value.read(MAX_FILE_BYTES + 1)
                files[key] = (value.filename or 'dosya', data)
        result = await run_in_threadpool(import_workforce, **files)
    except WorkforceImportError as exc:
        return JSONResponse({'valid': False, 'facts': None, 'employees': [], 'tasks': [],
                             'issues': exc.issues, 'counts': {'employees': 0, 'tasks': 0}}, status_code=422)
    return JSONResponse(result, status_code=200 if result['valid'] else 422)


@app.get('/v1/business/workforce/template/{kind}')
def workforce_template(kind: str) -> Response:
    if kind not in ('employees', 'tasks', 'excel'):
        raise APIError('INVALID_TEMPLATE', 'Şablon bulunamadı.', 404)
    filename = f'qit-{kind}.xlsx' if kind == 'excel' else f'qit-{kind}.csv'
    return Response(template_bytes(kind), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if kind == 'excel' else 'text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', 'X-Content-Type-Options': 'nosniff'})


@app.post('/v1/business/production/import')
async def production_import(request: Request) -> JSONResponse:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 2 * MAX_FILE_BYTES + 100_000:
            raise APIError('IMPORT_TOO_LARGE', 'Yükleme boyutu sınırı aşıldı.', 413)
    async def receive() -> dict:
        return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
    bounded_request = Request(request.scope, receive)
    try:
        async with bounded_request.form(max_files=3, max_fields=0) as form:
            if set(form) & {'calendar', 'metadata'}:
                raise APIError('UNSUPPORTED_CALENDAR_INPUT', 'Takvimli CSV v2 henüz desteklenmiyor.', 422)
            if len(form) != len(set(form.keys())) or set(form) not in ({'machines', 'jobs'}, {'workbook'}):
                raise APIError('INVALID_IMPORT', 'İki CSV dosyası veya tek Excel dosyası seçin.', 400)
            files = {}
            for key, value in form.items():
                if not isinstance(value, UploadFile):
                    raise APIError('INVALID_IMPORT', 'Dosya alanı bekleniyor.', 400)
                files[key] = (value.filename or 'dosya', await value.read(MAX_FILE_BYTES + 1))
        result = await run_in_threadpool(import_production, **files)
    except WorkforceImportError as exc:
        return JSONResponse({'valid': False, 'machines': [], 'jobs': [], 'issues': exc.issues,
                             'counts': {'machines': 0, 'jobs': 0},
                             'code': 'UNSUPPORTED_CALENDAR_INPUT' if any('UNSUPPORTED_CALENDAR_INPUT' in x.get('message', '') for x in exc.issues) else 'INVALID_IMPORT'}, status_code=422)
    if not result['valid'] and any('UNSUPPORTED_CALENDAR_INPUT' in x.get('message', '') for x in result['issues']):
        result['code'] = 'UNSUPPORTED_CALENDAR_INPUT'
    return JSONResponse(result, status_code=200 if result['valid'] else 422)


@app.get('/v1/business/production/template/{kind}')
def production_template(kind: str) -> Response:
    if kind not in ('machines', 'jobs', 'excel'):
        raise APIError('INVALID_TEMPLATE', 'Şablon bulunamadı.', 404)
    filename = f'qit-production-{kind}.xlsx' if kind == 'excel' else f'qit-production-{kind}.csv'
    return Response(production_template_bytes(kind), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if kind == 'excel' else 'text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', 'X-Content-Type-Options': 'nosniff'})


@app.post("/v1/interpret")
async def interpret_request(request: Request) -> JSONResponse:
    try:
        body = json.loads(await request.body(), parse_constant=_reject_constant)
        if not isinstance(body, dict) or set(body) - {"text", "data", "interpreter", "provider"} or not _finite(body):
            raise ValueError("Expected finite object with text and optional data")
        interpreter = body.get("interpreter", "deterministic")
        if interpreter == "deterministic":
            if "provider" in body:
                raise ValueError("provider requires llm interpreter")
            draft = DeterministicProblemInterpreter().interpret(body.get("text"), body.get("data"))
        elif interpreter == "llm":
            if not isinstance(body.get("provider"), str):
                raise APIError("INTERPRETER_UNAVAILABLE", "An available provider must be selected", 422)
            draft = LLMProblemInterpreter(body["provider"]).interpret(body.get("text"), body.get("data"))
        else:
            raise APIError("INTERPRETER_UNAVAILABLE", "Requested interpreter is unavailable", 422)
        return JSONResponse({"draft": draft.to_dict(), "preview": draft_preview(draft)})
    except InterpretationFailure as exc:
        raise APIError(exc.code, str(exc), 422 if exc.code != "PROVIDER_FAILURE" else 502) from exc
    except (ValueError, UnicodeDecodeError, DraftError) as exc:
        raise APIError("INVALID_REQUEST", str(exc), 400) from exc


@app.post("/v1/solve-draft")
async def solve_from_draft(request: Request) -> JSONResponse:
    try:
        body = json.loads(await request.body(), parse_constant=_reject_constant)
        if not isinstance(body, dict) or set(body) - {"draft", "approval", "solver", "quantum"} or not _finite(body):
            raise APIError("INVALID_REQUEST", "Malformed draft solve request", 400)
        if body.get("approval") is not True:
            raise APIError("APPROVAL_REQUIRED", "Explicit approval is required", 409)
        if not isinstance(body.get("draft"), dict):
            raise APIError("INVALID_REQUEST", "draft must be an object", 400)
        solver_id = body.get("solver", "auto")
        if solver_id not in SUPPORTED_SOLVER_IDS:
            raise APIError("UNSUPPORTED_SOLVER", "Unsupported solver", 422)
        modeled = draft_to_intake(body["draft"], approval=True)
        options = _solve_options({"solver": solver_id, **({"quantum": _quantum_config(body["quantum"])} if "quantum" in body else {})}, modeled.canonical_problem)
        if "quantum" in body and solver_id != "quantum_local":
            raise APIError("INVALID_REQUEST", "quantum settings require solver quantum_local", 400)
        result = await _execute(request, "solve", modeled.canonical_problem, solver=options["solver_id"], quantum=options["quantum_config"])
        return _result(result)
    except (ValueError, UnicodeDecodeError, DraftError) as exc:
        raise APIError("INVALID_DRAFT", str(exc), 422) from exc
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post("/v1/model")
async def model(request: Request) -> JSONResponse:
    body = await _envelope(request, {"problem", "strict"})
    result = await run_in_threadpool(intake, body["problem"], strict=body.get("strict", False))
    return JSONResponse(result.to_dict())


@app.post("/v1/solve")
async def solve_canonical(request: Request) -> JSONResponse:
    body = await _envelope(request, {"problem", "solver", "quantum"})
    try:
        problem = parse_problem_dict(body["problem"])
        options = _solve_options(body, problem)
        result = await _execute(request, "solve", problem, solver=options["solver_id"], quantum=options["quantum_config"])
        return _result(result)
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post("/v1/solve-intake")
async def solve_from_intake(request: Request) -> JSONResponse:
    body = await _envelope(request, {"problem", "solver", "strict", "quantum"})
    try:
        modeled = intake(body["problem"], strict=body.get("strict", False))
        if modeled.status != "READY":
            raise IntakeError(modeled)
        options = _solve_options(body, modeled.canonical_problem)
        result = await _execute(request, "solve", modeled.canonical_problem, solver=options["solver_id"], quantum=options["quantum_config"])
        return _result(result)
    except (IntakeError, ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post('/v1/decision/solve')
async def decision_solve(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem', 'solver'})
    try:
        problem = parse_problem_dict(body['problem'])
        _solve_options(body, problem)
        return JSONResponse(await _execute(request, "decision_solve", problem, solver=body.get('solver', 'auto')))
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post('/v1/decision/compare')
async def decision_compare(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem'})
    try:
        return JSONResponse(await _execute(request, "decision_compare", parse_problem_dict(body['problem'])))
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc


@app.post('/v1/decision/scenario')
async def decision_scenario(request: Request) -> JSONResponse:
    body = await _envelope(request, {'problem', 'solver', 'operation'})
    operation = body.get('operation')
    if not isinstance(operation, dict) or set(operation) - {'type', 'resource', 'capacity', 'machine'}:
        raise APIError('INVALID_REQUEST', 'Malformed scenario operation', 400)
    try:
        problem = parse_problem_dict(body['problem'])
        _solve_options(body, problem)
        return JSONResponse(await _execute(request, "decision_scenario", problem, operation=operation, solver=body.get('solver', 'auto')))
    except (ProblemValidationError, SolutionValidationError, SolverExecutionError) as exc:
        raise _service_error(exc) from exc
