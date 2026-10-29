"""Milestone P2-A (TASK_OPT_22A-S2): End-to-end P2-A business workflow integration.

Glues CSV/XLSX/JSON/ZIP business ingestion with CP-SAT and supported QIT solvers,
enforcing security limits, canonical hashing, bounded execution, and clean serialization.
"""

from __future__ import annotations

import io
import json
import math
import os
from pathlib import Path
from typing import Any, Mapping
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED

from qit_solver.business.p2a_ingestion import (
    ALL_TABLES,
    MANDATORY_TABLES,
    MAX_FILE_BYTES,
    MAX_ZIP_MEMBERS,
    MAX_ZIP_MEMBER_BYTES,
    MAX_ZIP_RATIO,
    P2AIngestionError,
    P2AIngestionResult,
    ingest_p2a,
    export_p2a_csv_bundle,
    export_p2a_xlsx_bytes,
)
from qit_solver.constants import AUTO_SOLVER_ID, CP_SAT_SOLVER_ID, SUPPORTED_SOLVER_IDS
from qit_solver.exceptions import (
    InfeasibleAllocationError,
    ProblemValidationError,
    SolutionValidationError,
    SolverExecutionError,
)
from qit_solver.model import DEFAULT_DROP_OPTION, ResourceAllocationProblem
from qit_solver.service import solve


def extract_zip_csv_bundle(
    source: bytes | bytearray | io.BytesIO | str | Path,
    zip_filename: str = "upload.zip",
) -> dict[str, tuple[str, bytes]]:
    """Securely extract a CSV bundle (resources, tasks, costs, metadata) from a ZIP archive.

    Enforces Zip Slip protection, member count limits, uncompressed byte limits,
    and compression ratio limits (zip bomb mitigation).
    """
    if isinstance(source, (str, Path)):
        zip_path = Path(source)
        zip_filename = zip_path.name
        if not zip_path.exists() or not zip_path.is_file():
            raise P2AIngestionError(
                "FILE_NOT_FOUND",
                f"Zip dosyası bulunamadı: {zip_path}",
                status=400,
                file=zip_filename,
            )
        file_size = zip_path.stat().st_size
        if file_size > MAX_FILE_BYTES:
            raise P2AIngestionError(
                "IMPORT_SIZE_LIMIT",
                f"Zip dosyası boyutu ({file_size} bayt) azami izin verilen {MAX_FILE_BYTES} bayt sınırını aşıyor.",
                status=413,
                file=zip_filename,
            )
        raw_bytes = zip_path.read_bytes()
    elif isinstance(source, io.BytesIO):
        raw_bytes = source.getvalue()
    elif isinstance(source, (bytes, bytearray)):
        raw_bytes = bytes(source)
    else:
        raise P2AIngestionError(
            "INVALID_IMPORT_SCHEMA",
            "Geçersiz ZIP girdi türü.",
            status=400,
            file=zip_filename,
        )

    if len(raw_bytes) > MAX_FILE_BYTES:
        raise P2AIngestionError(
            "IMPORT_SIZE_LIMIT",
            f"Zip verisi boyutu ({len(raw_bytes)} bayt) azami {MAX_FILE_BYTES} bayt sınırını aşıyor.",
            status=413,
            file=zip_filename,
        )

    try:
        zf = ZipFile(io.BytesIO(raw_bytes))
    except BadZipFile as exc:
        raise P2AIngestionError(
            "INVALID_ZIP_ARCHIVE",
            f"Geçersiz veya bozuk ZIP arşivi: {exc}",
            status=400,
            file=zip_filename,
        ) from exc

    infolist = zf.infolist()
    if len(infolist) > MAX_ZIP_MEMBERS:
        raise P2AIngestionError(
            "IMPORT_SIZE_LIMIT",
            f"Zip arşivi üye sayısı ({len(infolist)}) azami sınır olan {MAX_ZIP_MEMBERS} adedi aşıyor.",
            status=413,
            file=zip_filename,
        )

    total_uncompressed = 0
    extracted_tables: dict[str, tuple[str, bytes]] = {}

    for info in infolist:
        # Skip directories
        if info.is_dir():
            continue

        raw_name = info.filename
        # Path traversal / Zip Slip prevention: reject relative directory references or leading separators
        if ".." in raw_name or raw_name.startswith(("/", "\\")) or ":" in raw_name:
            raise P2AIngestionError(
                "INVALID_ZIP_ARCHIVE",
                f"Zip arşivinde güvensiz yol tespit edildi: {raw_name!r}",
                status=400,
                file=zip_filename,
            )

        total_uncompressed += info.file_size
        if total_uncompressed > MAX_ZIP_MEMBER_BYTES:
            raise P2AIngestionError(
                "IMPORT_SIZE_LIMIT",
                f"Zip açılmış toplam boyutu {MAX_ZIP_MEMBER_BYTES} bayt sınırını aşıyor.",
                status=413,
                file=zip_filename,
            )

        if info.compress_size > 0:
            ratio = info.file_size / info.compress_size
            if ratio > MAX_ZIP_RATIO:
                raise P2AIngestionError(
                    "INVALID_ZIP_ARCHIVE",
                    f"Şüpheli sıkıştırma oranı tespit edildi ({ratio:.1f} > {MAX_ZIP_RATIO}) in {raw_name!r}.",
                    status=413,
                    file=zip_filename,
                )

        clean_base = Path(raw_name).name
        stem = clean_base.lower()
        if stem.endswith(".csv"):
            table_name = stem[:-4]
        else:
            table_name = stem

        if table_name in ALL_TABLES:
            if table_name in extracted_tables:
                raise P2AIngestionError(
                    "CONFLICTING_INPUTS",
                    f"Zip arşivi birden fazla {table_name}.csv dosyası içeriyor.",
                    status=400,
                    file=zip_filename,
                )
            extracted_tables[table_name] = (clean_base, zf.read(info))

    for mandatory in MANDATORY_TABLES:
        if mandatory not in extracted_tables:
            raise P2AIngestionError(
                "MISSING_TABLE",
                f"Zip arşivi zorunlu {mandatory}.csv tablosunu içermiyor.",
                status=422,
                file=zip_filename,
            )

    return extracted_tables


def load_p2a_source_from_path(
    path: str | Path,
) -> Mapping[str, Any] | tuple[str, bytes] | bytes | str:
    """Detect format and load P2-A data from a filesystem path (file or directory)."""
    p = Path(path)
    if not p.exists():
        raise P2AIngestionError(
            "FILE_NOT_FOUND",
            f"Belirtilen girdi yolu bulunamadı: {p}",
            status=400,
            file=p.name,
        )

    if p.is_dir():
        # Directory of CSV files
        bundle: dict[str, tuple[str, bytes]] = {}
        for kind in ALL_TABLES:
            csv_path = p / f"{kind}.csv"
            if csv_path.exists() and csv_path.is_file():
                bundle[kind] = (csv_path.name, csv_path.read_bytes())
        for mandatory in MANDATORY_TABLES:
            if mandatory not in bundle:
                raise P2AIngestionError(
                    "MISSING_TABLE",
                    f"Girdi dizininde zorunlu {mandatory}.csv tablosu bulunamadı: {p}",
                    status=422,
                    file=p.name,
                )
        return bundle

    suffix = p.suffix.lower()
    if suffix == ".zip":
        return extract_zip_csv_bundle(p)
    elif suffix == ".xlsx":
        return (p.name, p.read_bytes())
    elif suffix == ".json":
        return p.read_text(encoding="utf-8")
    elif suffix == ".csv":
        raise P2AIngestionError(
            "INVALID_IMPORT_SCHEMA",
            f"Tek başına bir CSV dosyası ({p.name}) yeterli değildir; "
            "resources, tasks ve costs tablolarını içeren bir dizin, ZIP veya --resources/--tasks/--costs parametreleri gereklidir.",
            status=400,
            file=p.name,
        )
    else:
        # Attempt fallback to raw bytes or text
        content = p.read_bytes()
        if content.startswith(b"PK\x03\x04"):
            return (p.name, content)
        return content.decode("utf-8")


def format_business_solution(
    problem: ResourceAllocationProblem,
    ingestion_res: P2AIngestionResult,
    solver_data: dict[str, Any],
    requested_solver: str = AUTO_SOLVER_ID,
) -> dict[str, Any]:
    """Format canonical problem, ingestion metadata, and solver result into standard P2-A business contract.

    Enforces strict verification without synthetic fail-open defaults:
    - Rejects missing or non-matching solvers.
    - Rejects missing, invalid, or non-finite objectives (no 0.0 fallback).
    - Rejects missing or invalid validation status (no synthetic VALID fallback).
    - Rejects non-feasible solutions as successful allocations.
    - Rejects missing or non-bijective task assignments.
    """
    if not isinstance(solver_data, dict):
        raise SolutionValidationError("Çözücü sonucu geçerli bir sözlük (dict) olmalıdır.")

    # 1. Selected solver verification
    selected_solver = solver_data.get("selected_solver") or solver_data.get("solver_id")
    if not selected_solver or not isinstance(selected_solver, str):
        raise SolutionValidationError("Çözücü sonucunda 'selected_solver' veya 'solver_id' alanı eksik.")

    if requested_solver not in (AUTO_SOLVER_ID, "compare") and selected_solver != requested_solver:
        raise SolutionValidationError(
            f"Çözücü uyumsuzluğu: Talep edilen '{requested_solver}', dönen '{selected_solver}'."
        )

    # 2. Validation status verification (fail-closed, no synthetic 'VALID')
    validation_status = solver_data.get("validation_status")
    if validation_status != "VALID":
        raise SolutionValidationError(
            f"Çözücü doğrulaması başarısız: validation_status={validation_status!r}."
        )

    # 3. Feasibility verification
    is_feasible = solver_data.get("is_feasible")
    if is_feasible is not True:
        raise SolutionValidationError("Çözüm bağımsız doğrulayıcı tarafından uygulanabilir (feasible) bulunmadı.")

    # 4. Solver status verification
    solver_status = solver_data.get("solver_status")
    if not solver_status or not isinstance(solver_status, str):
        raise SolutionValidationError("Çözücü sonucunda 'solver_status' alanı eksik.")

    # 5. Objective / Total Cost verification (fail-closed, no synthetic 0.0)
    total_cost = solver_data.get("recalculated_objective")
    if total_cost is None:
        total_cost = solver_data.get("objective_value")
    if total_cost is None or not isinstance(total_cost, (int, float)) or not math.isfinite(total_cost):
        raise SolutionValidationError("Doğrulanmış maliyet (recalculated_objective / objective_value) eksik veya geçersiz.")
    total_cost = float(total_cost)

    # 6. Assignment verification
    raw_assignment = solver_data.get("assignment")
    if not isinstance(raw_assignment, dict):
        raise SolutionValidationError("Çözücü sonucunda 'assignment' bir sözlük olmalıdır.")

    assignment: dict[str, str] = {str(k): str(v) for k, v in raw_assignment.items()}

    # Check assignment completeness: every problem task must be assigned
    problem_tasks = set(problem.tasks)
    assigned_tasks = set(assignment.keys())
    if problem_tasks and not assigned_tasks:
        raise SolutionValidationError("Problem görevleri mevcut olmasına rağmen atama (assignment) boş döndü.")
    if problem_tasks != assigned_tasks:
        missing = sorted(problem_tasks - assigned_tasks)
        extra = sorted(assigned_tasks - problem_tasks)
        err_parts = []
        if missing:
            err_parts.append(f"eksik görevler: {missing}")
        if extra:
            err_parts.append(f"tanımsız görevler: {extra}")
        raise SolutionValidationError(f"Görev atama uyuşmazlığı: {', '.join(err_parts)}.")

    drop_option = getattr(problem, "drop_option", DEFAULT_DROP_OPTION)
    dropped_tasks = sorted([task for task, res in assignment.items() if res == drop_option])

    # Compute resource usage (count of assigned tasks)
    resource_usage: dict[str, int] = {res: 0 for res in problem.resources}
    for task, res in assignment.items():
        if res in resource_usage:
            resource_usage[res] += 1

    # Compute resource workload (total workload hours per resource)
    task_workload = problem.task_workload or {}
    resource_workload: dict[str, int] = {res: 0 for res in problem.resources}
    for task, res in assignment.items():
        if res in resource_workload:
            resource_workload[res] += task_workload.get(task, 1)

    return {
        "problem_id": problem.problem_id,
        "schema_version": ingestion_res.schema_version,
        "canonical_sha256": ingestion_res.canonical_sha256,
        "canonical_digest": ingestion_res.canonical_digest,
        "hash_domain": ingestion_res.hash_domain,
        "counts": dict(ingestion_res.counts),
        "canonical_tables": dict(getattr(ingestion_res, "canonical_tables", {})),
        "solver_id": selected_solver,
        "requested_solver_mode": requested_solver,
        "solver_status": solver_status,
        "is_feasible": True,
        "validation_status": "VALID",
        "total_cost": total_cost,
        "assignment": assignment,
        "dropped_tasks": dropped_tasks,
        "resource_usage": resource_usage,
        "resource_workload": resource_workload,
        "solver_result": dict(solver_data),
    }


def solve_p2a_business(
    source: Any,
    solver_id: str = AUTO_SOLVER_ID,
    cp_sat_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Synchronous in-process workflow executing ingestion, validation, and solving."""
    ingestion_res = ingest_p2a(source)
    problem = ingestion_res.canonical_problem

    solver_res = solve(
        problem,
        solver_id=solver_id,
        cp_sat_config=cp_sat_config,
    )
    return format_business_solution(
        problem,
        ingestion_res,
        solver_res.to_dict(),
        requested_solver=solver_id,
    )


SAMPLE_P2A_TEMPLATE: dict[str, Any] = {
    "resources": [
        {"resource_id": "res_1", "capacity": 10, "skills": "python, opt", "min_workload": 0, "max_workload": 10},
        {"resource_id": "res_2", "capacity": 10, "skills": "python", "min_workload": 0, "max_workload": 10},
    ],
    "tasks": [
        {"task_id": "task_1", "workload": 4, "required_skills": "opt", "allow_drop": True, "drop_penalty": 100.0, "eligible_resources": "res_1"},
        {"task_id": "task_2", "workload": 5, "required_skills": "python", "allow_drop": True, "drop_penalty": 100.0, "eligible_resources": "res_1, res_2"},
    ],
    "costs": [
        {"task_id": "task_1", "resource_id": "res_1", "cost": 15.0},
        {"task_id": "task_2", "resource_id": "res_1", "cost": 25.0},
        {"task_id": "task_2", "resource_id": "res_2", "cost": 20.0},
    ],
    "metadata": {
        "schema_version": "QITBusinessIngestionV1",
        "problem_id": "p2a-minimal-sample",
        "drop_enabled": True,
        "drop_option": "__drop__",
    },
}


def export_zip_csv_bundle(payload: Mapping[str, Any]) -> bytes:
    """Create a ZIP archive containing deterministic CSV tables (resources, tasks, costs, metadata)."""
    csv_files = export_p2a_csv_bundle(payload)
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as zf:
        for table in ALL_TABLES:
            if table in csv_files:
                name, data = csv_files[table]
                zf.writestr(name, data)
    return buf.getvalue()


def get_template_bytes(kind: str) -> tuple[bytes, str, str]:
    """Retrieve template bytes, media type, and suggested filename for a given template format kind."""
    normalized_kind = kind.lower().strip()
    if normalized_kind in ("resources", "tasks", "costs", "metadata"):
        csv_files = export_p2a_csv_bundle(SAMPLE_P2A_TEMPLATE)
        if normalized_kind not in csv_files:
            raise P2AIngestionError("INVALID_TEMPLATE", f"Şablon tablosu bulunamadı: {normalized_kind}", status=404)
        name, data = csv_files[normalized_kind]
        return data, "text/csv; charset=utf-8", name
    elif normalized_kind in ("excel", "xlsx"):
        xlsx_bytes = export_p2a_xlsx_bytes(SAMPLE_P2A_TEMPLATE)
        return (
            xlsx_bytes,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "allocation-template.xlsx",
        )
    elif normalized_kind == "zip":
        zip_bytes = export_zip_csv_bundle(SAMPLE_P2A_TEMPLATE)
        return zip_bytes, "application/zip", "allocation-template.zip"
    elif normalized_kind == "json":
        json_bytes = json.dumps(SAMPLE_P2A_TEMPLATE, indent=2, ensure_ascii=False).encode("utf-8")
        return json_bytes, "application/json; charset=utf-8", "allocation-template.json"
    else:
        raise P2AIngestionError(
            "INVALID_TEMPLATE",
            f"Desteklenmeyen şablon türü: {kind!r}. Desteklenen türler: resources, tasks, costs, metadata, excel, zip, json.",
            status=404,
        )

