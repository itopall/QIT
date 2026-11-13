"""QIT P5/S1: koşu bazlı alt-süreç ölçümü ve ortak sonuç şeması (CP-SAT + klasik, duman ölçeği).

Kapsam (Issue #166):
- Çözücüler: ``cp_sat`` (üretim çözücüsü), ``exact_reference`` (klasik kesin enumerasyon, yalnız küçük
  tek-operasyonlu örnekler), ``classical_heuristic`` (deterministik liste çizelgeleme, yalnız makespan,
  kurulum süresi yok). Kuantum ve LNS kolları P5/S2'ye bırakılmıştır.
- Her koşu AYRI bir alt-süreçte çalışır; süre/CPU/bellek ebeveyn tarafında ``os.wait4`` ile çocuğun
  kendi ``rusage`` değerinden, bellek ise çocuğun kendi ``VmHWM`` değerinden okunur (süreç-kümülatif değildir).
- Ölçülemeyen kanal ``NOT_MEASURED``; çözücünün desteklemediği örnek ``NOT_SUPPORTED`` yazılır.

Bu modül üretim çözücülerini, H4.2 protokolünü veya ``experiments/m3`` harness'ını DEĞİŞTİRMEZ;
yalnız mevcut genel fonksiyonları çağırır. Sonuçlar yalnız ölçülen sentetik örnekler için geçerlidir.
"""
from __future__ import annotations

import csv
import json
import math
import os
import platform
import random
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SCHEMA_VERSION = "p5_s1.v1"
SCHEMA_VERSION_S2 = "p5_s2.v1"  # P5/S2-a: S1 şemasına ek alanlar (S1 çıktıları p5_s1.v1 olarak değişmez)
NOT_MEASURED = "NOT_MEASURED"
NOT_SUPPORTED = "NOT_SUPPORTED"
NOT_APPLICABLE = "NOT_APPLICABLE"

PROBLEM_FAMILY_SCHEDULING = "parallel_machine_scheduling"
PROBLEM_FAMILY_RESOURCE_ALLOCATION = "constrained_resource_allocation"
PROBLEM_FAMILIES: Tuple[str, ...] = (PROBLEM_FAMILY_SCHEDULING, PROBLEM_FAMILY_RESOURCE_ALLOCATION)
BUDGET_KIND_SECONDS = "seconds"  # çözücü zaman sınırı (CP-SAT time_limit)
BUDGET_KIND_STEPS = "steps"      # LNS komşuluk değerlendirme adedi (saniye değildir)
BUDGET_KIND_NONE = "none"        # çözücünün kendi bütçesi yok (örn. kapsamlı enumerasyon)
BUDGET_KINDS: Tuple[str, ...] = (BUDGET_KIND_SECONDS, BUDGET_KIND_STEPS, BUDGET_KIND_NONE)

SOLVER_CP_SAT = "cp_sat"
SOLVER_EXACT = "exact_reference"
SOLVER_HEURISTIC = "classical_heuristic"
DEFAULT_SOLVERS: Tuple[str, ...] = (SOLVER_CP_SAT, SOLVER_EXACT, SOLVER_HEURISTIC)

SMOKE_TIERS: Tuple[str, ...] = ("small", "medium")
SMOKE_SEEDS: Tuple[int, ...] = (42, 101, 20261104)
SMOKE_REPETITIONS = 2
SMOKE_BUDGET_SECONDS = 0.5  # "tight" bütçe
DEFAULT_ORDER_SEED = 20261113  # koşu sırasını karıştıran sabit tohum (tekrarlanabilir)
# Alt-süreç başlatma + içe aktarma payı; çözücü bütçesinin üstüne eklenir.
DEFAULT_GRACE_SECONDS = 10.0
SMALL_SAMPLE_THRESHOLD = 100  # n < 100 ise p95 kararlı bir kuyruk tahmini değildir (n < 20 ise p95 = maksimum)

ERROR_NONE = "NONE"
ERROR_INPUT_REJECTED = "INPUT_REJECTED"
ERROR_TIMEOUT = "TIMEOUT"
ERROR_OOM = "OOM"
ERROR_CRASH = "CRASH"
ERROR_VALIDATION_MISMATCH = "VALIDATION_MISMATCH"
ERROR_SOLVER_ERROR = "SOLVER_ERROR"

CSV_COLUMNS: Tuple[str, ...] = (
    "schema_version", "run_id", "instance_id", "scale_tier", "seed", "solver", "repetition",
    "budget_seconds", "objective_name", "status", "objective", "best_bound", "optimality_gap",
    "optimality_evidence", "validation_status", "wall_seconds", "solve_seconds",
    "cpu_user_seconds", "cpu_system_seconds", "peak_rss_mb", "memory_scope", "execution_order",
    "error_class", "error_message", "exit_code", "notes",
)


@dataclass
class RunRecord:
    """Ortak koşu kaydı. Sayısal alanlar ölçülemediyse ``NOT_MEASURED`` metni taşır."""
    schema_version: str
    run_id: str
    instance_id: str
    scale_tier: str
    seed: int
    solver: str
    repetition: int
    budget_seconds: float
    objective_name: str
    status: str                  # OPTIMAL | FEASIBLE | INFEASIBLE | TIMEOUT_UNKNOWN | VALIDATION_ERROR | ERROR | NOT_SUPPORTED
    objective: Any               # float | NOT_MEASURED | NOT_SUPPORTED
    best_bound: Any
    optimality_gap: Any
    optimality_evidence: str     # PROVEN_MODEL_OPTIMUM | EXHAUSTIVE_REFERENCE_OPTIMUM | NOT_PROVEN | PROVEN_INFEASIBLE | NOT_MEASURED | NOT_SUPPORTED
    validation_status: str       # VALID | INVALID | NOT_MEASURED | NOT_SUPPORTED
    wall_seconds: Any            # ebeveyn duvar saati (başlatma dahil)
    solve_seconds: Any           # çocuğun çözücü çağrısı süresi
    cpu_user_seconds: Any        # çocuk rusage (başlatma dahil)
    cpu_system_seconds: Any
    peak_rss_mb: Any             # çocuk VmHWM (MiB); yorumlayıcı + içe aktarma dahil
    memory_scope: str            # CHILD_PROCESS_VMHWM | CHILD_RU_MAXRSS_UPPER_BOUND_MAY_INCLUDE_PARENT | NOT_MEASURED
    error_class: str
    error_message: Optional[str]
    exit_code: Any
    notes: str = ""
    execution_order: int = 0     # 1-tabanlı gerçek yürütme sırası (karıştırılmış plan)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# S2 ek sütunları (S1 CSV_COLUMNS'un sonuna eklenir; S1 sütun düzeni değişmez).
S2_EXTRA_COLUMNS: Tuple[str, ...] = ("problem_family", "budget_kind", "peak_vm_mb", "qubits")
CSV_COLUMNS_S2: Tuple[str, ...] = CSV_COLUMNS + S2_EXTRA_COLUMNS


@dataclass
class RunRecordS2(RunRecord):
    """P5/S2 koşu kaydı: S1 alanları + problem ailesi, bütçe türü, sanal bellek ve qubit sayısı.

    Varsayılanlar S1 davranışını yansıtır (çizelgeleme, saniye bütçesi, ölçülmemiş VM, qubit uygulanamaz).
    ``peak_vm_mb``: çocuğun VmPeak değeri (RLIMIT_AS sanal adresi sınırladığı için ayrı kanal).
    ``qubits``: mantıksal qubit sayısı; kuantum olmayan çözücülerde ``NOT_APPLICABLE``.
    """
    problem_family: str = PROBLEM_FAMILY_SCHEDULING
    budget_kind: str = BUDGET_KIND_SECONDS
    peak_vm_mb: Any = NOT_MEASURED
    qubits: Any = NOT_APPLICABLE
    # P5/S2-c: yapılandırılmış bütçe ayrıntısı (yalnız JSON; CSV_COLUMNS_S2'ye EKLENMEZ → CSV/S1 uyumu korunur).
    # steps için {"max_restarts", "max_iterations_per_restart", "max_total_steps"}; aksi NOT_APPLICABLE.
    budget_detail: Any = NOT_APPLICABLE

    def __post_init__(self) -> None:
        if self.problem_family not in PROBLEM_FAMILIES:
            raise ValueError(f"Bilinmeyen problem ailesi: {self.problem_family!r}")
        if self.budget_kind not in BUDGET_KINDS:
            raise ValueError(f"Bilinmeyen bütçe türü: {self.budget_kind!r}")


def to_s2_record(record: RunRecord, **extra: Any) -> RunRecordS2:
    """S1 kaydını S2 kaydına yükseltir (``schema_version`` = ``p5_s2.v1``); S1 alanları aynen taşınır."""
    data = record.to_dict()
    data["schema_version"] = SCHEMA_VERSION_S2
    data.update(extra)
    return RunRecordS2(**data)


# --------------------------------------------------------------------------------------
# Destek denetimi (çözücü çağrılmadan, ebeveynde)
# --------------------------------------------------------------------------------------

def check_solver_support(solver: str, problem: Any, objective: str) -> Optional[str]:
    """Çözücü örneği desteklemiyorsa gerekçe, destekliyorsa ``None`` döndürür."""
    if solver == SOLVER_CP_SAT:
        return None
    if solver == SOLVER_EXACT:
        from qit_solver.scheduling import EXACT_SAFETY_BOUND, estimate_exact_complexity
        if problem.has_multi_operations():
            return "Çok-operasyonlu DAG exact_reference kapsamı dışında."
        try:
            complexity = estimate_exact_complexity(problem)
        except Exception as exc:  # pragma: no cover - savunmacı
            return f"Karmaşıklık tahmini başarısız: {exc}"
        if complexity > EXACT_SAFETY_BOUND:
            return f"Tahmini arama karmaşıklığı {complexity:,} > güvenlik sınırı {EXACT_SAFETY_BOUND:,}."
        return None
    if solver == SOLVER_HEURISTIC:
        if problem.has_multi_operations():
            return "classical_heuristic tek-operasyonlu işleri varsayar."
        if objective != "makespan":
            return f"classical_heuristic yalnız makespan üretir; '{objective}' desteklenmez."
        if problem.has_setup_times():
            return "classical_heuristic kurulum sürelerini modellemez."
        return None
    return f"Bilinmeyen çözücü: {solver}"


# --------------------------------------------------------------------------------------
# Alt-süreç (worker) tarafı
# --------------------------------------------------------------------------------------

def _read_vmhwm_mb() -> Optional[float]:
    """Çocuğun KENDİ bellek tepe değeri (/proc/self/status VmHWM, MiB).

    ``ru_maxrss`` exec sonrası fork anındaki ebeveyn RSS'ini devralabildiğinden (Linux:
    exec_mmap eski mm'in hiwater'ını signal->maxrss'a katar) birincil kanal VmHWM'dir.
    """
    try:
        with open("/proc/self/status", encoding="ascii") as fh:
            for line in fh:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) / 1024.0
    except (OSError, ValueError, IndexError):
        pass
    return None


def _emit(out: Dict[str, Any]) -> None:
    out["peak_rss_mb_vmhwm"] = _read_vmhwm_mb()
    print(json.dumps(out))


def _worker_main() -> int:
    """stdin'den JSON spec okur, tek çözücü koşar, stdout'a tek satır JSON yazar."""
    spec = json.loads(sys.stdin.read())
    out: Dict[str, Any] = {}
    try:
        from qit_solver.exceptions import ProblemValidationError, SolverExecutionError
        from qit_solver.model import parse_problem_dict
        from qit_solver.scale_benchmark import ScaleInstanceConfig, generate_scale_problem_dict
        from qit_solver import scheduling as sched

        cfg = ScaleInstanceConfig(**spec["config"])
        solver = spec["solver"]
        budget = float(spec["budget_seconds"])
        objective = cfg.objective
        try:
            problem = parse_problem_dict(generate_scale_problem_dict(cfg))
        except ProblemValidationError as exc:
            out.update(status="VALIDATION_ERROR", error_class=ERROR_INPUT_REJECTED, error_message=str(exc))
            _emit(out)
            return 0

        t0 = time.perf_counter()
        try:
            if solver == SOLVER_CP_SAT:
                cand = sched.solve_scheduling_cp_sat(problem, config={
                    "time_limit": budget, "random_seed": cfg.seed, "objective": objective, "num_workers": 1,
                })
            elif solver == SOLVER_EXACT:
                cand = sched.solve_scheduling_exact(problem, objective=objective)
            elif solver == SOLVER_HEURISTIC:
                cand = sched.solve_scheduling_heuristic(problem)
            else:
                raise ValueError(f"Bilinmeyen çözücü: {solver}")
        except SolverExecutionError as exc:
            text = str(exc)
            out["solve_seconds"] = time.perf_counter() - t0
            if "NO_FEASIBLE_SCHEDULE" in text:
                out.update(status="INFEASIBLE", error_class=ERROR_NONE, error_message=text,
                           optimality_evidence="PROVEN_INFEASIBLE" if solver != SOLVER_HEURISTIC else "NOT_PROVEN")
            elif "TIMEOUT_UNKNOWN" in text:
                out.update(status="TIMEOUT_UNKNOWN", error_class=ERROR_TIMEOUT, error_message=text,
                           optimality_evidence="NOT_PROVEN")
            else:
                out.update(status="ERROR", error_class=ERROR_SOLVER_ERROR, error_message=text)
            _emit(out)
            return 0
        out["solve_seconds"] = time.perf_counter() - t0

        report = sched.validate_scheduling_candidate(problem, cand, objective=objective)
        out["validation_status"] = report.validation_status
        meta = getattr(cand, "metadata", {}) or {}
        out["objective"] = cand.reported_objective
        bound = meta.get("best_objective_bound") if solver == SOLVER_CP_SAT else None
        out["best_bound"] = bound
        out["optimality_gap"] = meta.get("optimality_gap") if solver == SOLVER_CP_SAT else None
        status = cand.solver_status
        if solver == SOLVER_HEURISTIC:
            status = "FEASIBLE"  # sezgisel hiçbir zaman optimalite iddia etmez
        out["status"] = status
        out["error_class"] = ERROR_NONE
        if report.validation_status != "VALID":
            out.update(status="VALIDATION_ERROR", error_class=ERROR_VALIDATION_MISMATCH,
                       optimality_evidence="NOT_PROVEN",
                       error_message="; ".join(map(str, getattr(report, "errors", []) or []))[:500] or None)
        elif solver == SOLVER_CP_SAT:
            out["optimality_evidence"] = "PROVEN_MODEL_OPTIMUM" if status == "OPTIMAL" else "NOT_PROVEN"
        elif solver == SOLVER_EXACT:
            out["optimality_evidence"] = "EXHAUSTIVE_REFERENCE_OPTIMUM" if status == "OPTIMAL" else "NOT_PROVEN"
        else:
            out["optimality_evidence"] = "NOT_PROVEN"
    except MemoryError as exc:
        out.update(status="ERROR", error_class=ERROR_OOM, error_message=f"MemoryError: {exc}")
    except Exception as exc:  # worker içi beklenmeyen hata; ebeveyn CRASH sınıflamaz, SOLVER_ERROR yazar
        out.update(status="ERROR", error_class=ERROR_SOLVER_ERROR, error_message=f"{type(exc).__name__}: {exc}"[:500])
    _emit(out)
    return 0


# --------------------------------------------------------------------------------------
# Ebeveyn tarafı: izole koşu
# --------------------------------------------------------------------------------------

def _default_worker_cmd() -> List[str]:
    return [sys.executable, "-m", "qit_solver.p5_benchmark", "--worker"]


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def run_isolated(
    spec: Dict[str, Any],
    deadline_seconds: float,
    worker_cmd: Optional[Sequence[str]] = None,
    env_overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Tek koşuyu ayrı alt-süreçte çalıştırır.

    ``env_overrides`` (P5/S2-d): çocuğa ek ortam değişkenleri (örn. ``OPENBLAS_NUM_THREADS=1``); varsayılan ``None`` →
    S1/S2-b davranışı aynen korunur.

    Döner: ``{"wall", "cpu_user", "cpu_system", "max_rss_mb", "exit_code", "signal", "timed_out",
    "payload", "stderr_tail", "returncode"}``. Kaynak ölçümü ``os.wait4`` ile yalnız bu çocuğa aittir.
    """
    cmd = list(worker_cmd) if worker_cmd is not None else _default_worker_cmd()
    env = dict(os.environ)
    if env_overrides:
        env.update(env_overrides)
    env["PYTHONPATH"] = str(_repo_root()) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    with tempfile.TemporaryFile() as fin, tempfile.TemporaryFile() as fout, tempfile.TemporaryFile() as ferr:
        fin.write(json.dumps(spec).encode())
        fin.seek(0)
        t0 = time.perf_counter()
        proc = subprocess.Popen(cmd, stdin=fin, stdout=fout, stderr=ferr, env=env, cwd=str(_repo_root()))
        timed_out = False
        usage = None
        status = 0
        while True:
            pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
            if pid == proc.pid:
                break
            if time.perf_counter() - t0 > deadline_seconds:
                timed_out = True
                proc.kill()
                _, status, usage = os.wait4(proc.pid, 0)
                break
            time.sleep(0.005)
        wall = time.perf_counter() - t0
        # wait4 ile toplandı; Popen yeniden beklemesin ama gerçek çıkış durumunu taşısın
        # (>=0: çıkış kodu, <0: -sinyal numarası; Popen sözleşmesiyle aynı).
        proc.returncode = os.waitstatus_to_exitcode(status)
        fout.seek(0)
        ferr.seek(0)
        stdout = fout.read().decode(errors="replace")
        stderr = ferr.read().decode(errors="replace")

    payload: Optional[Dict[str, Any]] = None
    for line in reversed(stdout.strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except ValueError:
            continue
    sig = os.WTERMSIG(status) if os.WIFSIGNALED(status) else None
    code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else None
    return {
        "wall": wall,
        "cpu_user": usage.ru_utime if usage else None,
        "cpu_system": usage.ru_stime if usage else None,
        "max_rss_mb": (usage.ru_maxrss / 1024.0) if usage else None,  # Linux: KiB
        "exit_code": code,
        "returncode": proc.returncode,
        "signal": sig,
        "timed_out": timed_out,
        "payload": payload,
        "stderr_tail": stderr[-400:],
    }


def _num(value: Any) -> Any:
    return NOT_MEASURED if value is None else value


def build_record(
    cfg: Any,
    solver: str,
    repetition: int,
    budget: float,
    raw: Dict[str, Any],
) -> RunRecord:
    """Ham alt-süreç çıktısını ortak şemaya çevirir; sınıflandırma kurallarını uygular."""
    payload = raw["payload"] or {}
    error_class = payload.get("error_class", ERROR_NONE)
    status = payload.get("status", "ERROR")
    message = payload.get("error_message")
    notes = ""
    if raw["timed_out"]:
        status, error_class = "ERROR", ERROR_TIMEOUT
        message = f"Alt-süreç {raw['wall']:.2f}s sonunda zorla sonlandırıldı (bütçe + pay aşıldı)."
        payload = {}
    elif raw["payload"] is None:
        status, error_class = "ERROR", ERROR_CRASH
        sig = raw["signal"]
        message = (f"Alt-süreç sinyal {sig} ile sonlandı" if sig else f"Alt-süreç çıktı vermeden çıktı (kod {raw['exit_code']})")
        tail = raw["stderr_tail"].strip()
        if tail:
            message += f"; stderr: {tail[-200:]}"
        if "MemoryError" in raw["stderr_tail"]:
            error_class = ERROR_OOM
        elif sig == signal.SIGKILL:
            notes = "SIGKILL kaynağı (OOM-killer olabilir) doğrulanamadı; CRASH olarak sınıflandı."

    measured = not raw["timed_out"] or raw["max_rss_mb"] is not None
    if payload.get("peak_rss_mb_vmhwm") is not None:
        rss_value, rss_scope = payload["peak_rss_mb_vmhwm"], "CHILD_PROCESS_VMHWM"
    elif raw["max_rss_mb"] is not None:
        # Yedek kanal: çocuk raporlayamadı (çökme/timeout). ru_maxrss ebeveyn RSS'ini içerebilir → üst sınır.
        rss_value, rss_scope = raw["max_rss_mb"], "CHILD_RU_MAXRSS_UPPER_BOUND_MAY_INCLUDE_PARENT"
    else:
        rss_value, rss_scope = NOT_MEASURED, NOT_MEASURED
    return RunRecord(
        schema_version=SCHEMA_VERSION,
        run_id=f"{cfg.instance_id}|{solver}|r{repetition}",
        instance_id=cfg.instance_id,
        scale_tier=cfg.scale_tier,
        seed=cfg.seed,
        solver=solver,
        repetition=repetition,
        budget_seconds=budget,
        objective_name=cfg.objective,
        status=status,
        objective=_num(payload.get("objective")),
        best_bound=_num(payload.get("best_bound")),
        optimality_gap=_num(payload.get("optimality_gap")),
        optimality_evidence=payload.get("optimality_evidence", NOT_MEASURED),
        validation_status=payload.get("validation_status", NOT_MEASURED),
        wall_seconds=raw["wall"],
        solve_seconds=_num(payload.get("solve_seconds")),
        cpu_user_seconds=_num(raw["cpu_user"]) if measured else NOT_MEASURED,
        cpu_system_seconds=_num(raw["cpu_system"]) if measured else NOT_MEASURED,
        peak_rss_mb=rss_value,
        memory_scope=rss_scope,
        error_class=error_class,
        error_message=message,
        exit_code=_num(raw["exit_code"]) if raw["exit_code"] is not None else (f"SIGNAL_{raw['signal']}" if raw["signal"] else NOT_MEASURED),
        notes=notes,
    )


def build_unsupported_record(cfg: Any, solver: str, repetition: int, budget: float, reason: str) -> RunRecord:
    return RunRecord(
        schema_version=SCHEMA_VERSION,
        run_id=f"{cfg.instance_id}|{solver}|r{repetition}",
        instance_id=cfg.instance_id, scale_tier=cfg.scale_tier, seed=cfg.seed, solver=solver,
        repetition=repetition, budget_seconds=budget, objective_name=cfg.objective,
        status=NOT_SUPPORTED, objective=NOT_SUPPORTED, best_bound=NOT_SUPPORTED, optimality_gap=NOT_SUPPORTED,
        optimality_evidence=NOT_SUPPORTED, validation_status=NOT_SUPPORTED,
        wall_seconds=NOT_MEASURED, solve_seconds=NOT_MEASURED, cpu_user_seconds=NOT_MEASURED,
        cpu_system_seconds=NOT_MEASURED, peak_rss_mb=NOT_MEASURED, memory_scope=NOT_MEASURED,
        error_class=ERROR_NONE, error_message=None, exit_code=NOT_MEASURED, notes=reason,
    )


# --------------------------------------------------------------------------------------
# Matris, özet, dışa aktarım
# --------------------------------------------------------------------------------------

def build_smoke_matrix(
    seeds: Sequence[int] = SMOKE_SEEDS, tiers: Sequence[str] = SMOKE_TIERS,
) -> List[Any]:
    from qit_solver.scale_benchmark import build_default_benchmark_matrix
    return [c for c in build_default_benchmark_matrix(seeds) if c.scale_tier in tiers]


def build_execution_plan(
    cfgs: Sequence[Any], solvers: Sequence[str], repetitions: int, order_seed: int,
) -> List[Tuple[int, Any, str]]:
    """(tekrar, cfg, çözücü) üçlülerinin sabit tohumla karıştırılmış, tekrarlanabilir sırası."""
    plan = [(rep, cfg, solver) for rep in range(1, repetitions + 1) for cfg in cfgs for solver in solvers]
    random.Random(order_seed).shuffle(plan)
    return plan


def run_p5_benchmark(
    matrix: Optional[Sequence[Any]] = None,
    solvers: Sequence[str] = DEFAULT_SOLVERS,
    repetitions: int = SMOKE_REPETITIONS,
    budget_seconds: float = SMOKE_BUDGET_SECONDS,
    grace_seconds: float = DEFAULT_GRACE_SECONDS,
    worker_cmd: Optional[Sequence[str]] = None,
    order_seed: int = DEFAULT_ORDER_SEED,
) -> Dict[str, Any]:
    """Matrisi koşar. Tüm (tekrar, örnek, çözücü) üçlüleri sabit ``order_seed`` ile karıştırılır."""
    from qit_solver.model import parse_problem_dict
    from qit_solver.exceptions import ProblemValidationError
    from qit_solver.scale_benchmark import generate_scale_problem_dict

    cfgs = list(matrix) if matrix is not None else build_smoke_matrix()
    problems: Dict[str, Any] = {}
    for cfg in cfgs:
        try:
            problems[cfg.instance_id] = parse_problem_dict(generate_scale_problem_dict(cfg))
        except ProblemValidationError:
            problems[cfg.instance_id] = None  # girdi reddi worker'da INPUT_REJECTED olarak kaydedilir
    plan = build_execution_plan(cfgs, solvers, repetitions, order_seed)
    records: List[RunRecord] = []
    t_suite = time.perf_counter()
    for order, (rep, cfg, solver) in enumerate(plan, start=1):
        problem = problems[cfg.instance_id]
        reason = check_solver_support(solver, problem, cfg.objective) if problem is not None else None
        if reason is not None:
            rec = build_unsupported_record(cfg, solver, rep, budget_seconds, reason)
        else:
            spec = {"config": asdict(cfg), "solver": solver, "budget_seconds": budget_seconds}
            raw = run_isolated(spec, budget_seconds + grace_seconds, worker_cmd=worker_cmd)
            rec = build_record(cfg, solver, rep, budget_seconds, raw)
        rec.execution_order = order
        records.append(rec)
    suite_wall = time.perf_counter() - t_suite
    return {
        "metadata": {
            "schema_version": SCHEMA_VERSION,
            "title": "QIT P5/S1: alt-süreç duman benchmark (CP-SAT + klasik)",
            "issue": 166,
            "suite_wall_seconds": round(suite_wall, 3),
            "solvers": list(solvers),
            "repetitions": repetitions,
            "budget_seconds": budget_seconds,
            "order_seed": order_seed,
            "run_order": "SEEDED_SHUFFLE",
            "seeds": sorted({c.seed for c in cfgs}),
            "tiers": sorted({c.scale_tier for c in cfgs}),
            "environment": environment_fingerprint(),
            "small_sample_threshold": SMALL_SAMPLE_THRESHOLD,
            "scope_notes": [
                "Yalnız ölçülen sentetik örnekler için geçerlidir; üretim hazırlığı veya ölçek garantisi iddiası yoktur.",
                "Bellek: çocuğun kendi VmHWM değeri (yorumlayıcı + içe aktarma tabanı dahil; ru_maxrss exec sonrası ebeveyn RSS'ini devralabildiği için yalnız çökme/timeout yedeğidir); RLIMIT_AS uygulanmadı.",
                "Kuantum ve LNS kolları P5/S2 kapsamındadır; bu çalışmada ölçülmedi.",
                "H4.2 hükmü (SUPPORTED / NOT SUPPORTED / INCONCLUSIVE) üretilmez.",
            ],
        },
        "summary": summarize(records),
        "repeatability": repeatability(records),
        "results": [r.to_dict() for r in records],
    }


def environment_fingerprint() -> Dict[str, Any]:
    try:
        import ortools
        ort = getattr(ortools, "__version__", NOT_MEASURED)
    except Exception:
        ort = NOT_MEASURED
    return {
        "os": platform.system(), "platform_release": platform.release(), "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count() or NOT_MEASURED, "python_version": sys.version.split()[0],
        "ortools_version": ort, "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def percentile_nearest_rank(values: Sequence[float], q: float) -> float:
    """Nearest-rank yüzdelik (q in (0,100]). n küçükken p95 = maksimuma yakınsar."""
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100.0 * len(ordered)))
    return ordered[rank - 1]


def _stats(values: List[float]) -> Dict[str, Any]:
    if not values:
        return {"n": 0, "median": NOT_MEASURED, "p95": NOT_MEASURED, "min": NOT_MEASURED, "max": NOT_MEASURED,
                "small_sample": True}
    return {
        "n": len(values),
        "median": statistics.median(values),
        "p95": percentile_nearest_rank(values, 95),
        "min": min(values),
        "max": max(values),
        "small_sample": len(values) < SMALL_SAMPLE_THRESHOLD,
    }


def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def summarize(records: Sequence[RunRecord]) -> Dict[str, Any]:
    """(çözücü, katman) başına durum/hata sayıları ile medyan/p95. NOT_SUPPORTED istatistiğe girmez."""
    groups: Dict[str, Dict[str, Any]] = {}
    for r in records:
        g = groups.setdefault(f"{r.solver}|{r.scale_tier}", {
            "solver": r.solver, "scale_tier": r.scale_tier, "total_runs": 0, "not_supported": 0,
            "status_counts": {}, "error_class_counts": {}, "_wall": [], "_solve": [], "_rss": [],
        })
        g["total_runs"] += 1
        if r.status == NOT_SUPPORTED:
            g["not_supported"] += 1
            continue
        g["status_counts"][r.status] = g["status_counts"].get(r.status, 0) + 1
        g["error_class_counts"][r.error_class] = g["error_class_counts"].get(r.error_class, 0) + 1
        for key, val in (("_wall", r.wall_seconds), ("_solve", r.solve_seconds), ("_rss", r.peak_rss_mb)):
            if _is_num(val):
                g[key].append(float(val))
    out = []
    for g in groups.values():
        g["wall_seconds"] = _stats(g.pop("_wall"))
        g["solve_seconds"] = _stats(g.pop("_solve"))
        g["peak_rss_mb"] = _stats(g.pop("_rss"))
        g["executed_runs"] = g["total_runs"] - g["not_supported"]
        out.append(g)
    out.sort(key=lambda x: (x["solver"], x["scale_tier"]))
    return {"total_runs": len(records), "groups": out}


def repeatability(records: Sequence[RunRecord]) -> Dict[str, Any]:
    """Aynı (örnek, çözücü) için tekrarlar arasında durum + amaç eşitliği (süre hariç)."""
    by_key: Dict[Tuple[str, str], List[RunRecord]] = {}
    for r in records:
        if r.status != NOT_SUPPORTED:
            by_key.setdefault((r.instance_id, r.solver), []).append(r)
    compared, same, diffs = 0, 0, []
    for (inst, solver), runs in sorted(by_key.items()):
        if len(runs) < 2:
            continue
        compared += 1
        sig = {(r.status, r.objective) for r in runs}
        if len(sig) == 1:
            same += 1
        else:
            diffs.append({"instance_id": inst, "solver": solver,
                          "observed": sorted([f"{s}/{o}" for s, o in sig])})
    return {
        "pairs_compared": compared, "identical_status_and_objective": same, "differing": diffs,
        "note": ("Süre-sınırlı (0.5 s) CP-SAT koşularında FEASIBLE amaç değeri, işlemci zamanlamasına bağlı "
                 "olarak tekrarlar arasında değişebilir; fark varsa aşağıda açıkça listelenir."),
    }


def export_json(results: Dict[str, Any], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(results, indent=2, ensure_ascii=False, sort_keys=False) + "\n", encoding="utf-8")


def export_csv(records: Sequence[Dict[str, Any]], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(CSV_COLUMNS), extrasaction="ignore")
        w.writeheader()
        for rec in records:
            row = dict(rec)
            for k in ("error_message", "notes"):
                v = row.get(k)
                # CSV formül enjeksiyonu önlemi (proje kuralı)
                if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
                    row[k] = "'" + v
            w.writerow(row)


def _fmt(v: Any, digits: int = 3) -> str:
    return f"{v:.{digits}f}" if _is_num(v) else str(v)


def generate_markdown_report(results: Dict[str, Any]) -> str:
    meta, summ, rep = results["metadata"], results["summary"], results["repeatability"]
    env = meta["environment"]
    lines = [
        f"# {meta['title']}", "",
        f"- Şema: `{meta['schema_version']}` · Issue #{meta['issue']}",
        f"- Matris: katmanlar {meta['tiers']}, seed {meta['seeds']}, {meta['repetitions']} tekrar, "
        f"{meta['budget_seconds']} s bütçe, çözücüler {meta['solvers']}",
        f"- Koşu sırası: sabit tohumla (`order_seed={meta['order_seed']}`) karıştırılmış; gerçek sıra `execution_order` sütunundadır",
        f"- Toplam koşu kaydı: {summ['total_runs']} · süre: {meta['suite_wall_seconds']} s",
        f"- Ortam: {env['os']} {env['platform_release']} · Python {env['python_version']} · "
        f"OR-Tools {env['ortools_version']} · {env['cpu_count_logical']} mantıksal CPU", "",
        "## Örneklem uyarısı", "",
        f"Her (çözücü, katman) grubunda n < {SMALL_SAMPLE_THRESHOLD} olduğundan tüm gruplar `small_sample=true` "
        "sayılır. n < 20 gruplarda **p95 (nearest-rank) maksimuma eşittir**; diğerlerinde de kuyruk tahmini "
        "kararlı değildir. Bir gruptaki koşular birkaç farklı örnek ve tekrar üzerinden birleştirilmiştir "
        "(bağımsız örneklem değildir); medyan/p95 yalnız bu duman koşusunu tanımlar. Sonuçlar gürültü tabanı, "
        "ölçek veya üretim performansı iddiası taşımaz.", "",
        "## Medyan / p95 (yalnız çalıştırılan koşular; NOT_SUPPORTED hariç)", "",
        "| Çözücü | Katman | Koşu | NOT_SUPPORTED | Durumlar | Hata sınıfları | wall med | wall p95 | solve med | RSS med (MiB) | RSS p95 (MiB) | küçük örneklem |",
        "|---|---|---:|---:|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for g in summ["groups"]:
        lines.append(
            f"| {g['solver']} | {g['scale_tier']} | {g['executed_runs']} | {g['not_supported']} | "
            f"{g['status_counts'] or '-'} | {g['error_class_counts'] or '-'} | "
            f"{_fmt(g['wall_seconds']['median'])} | {_fmt(g['wall_seconds']['p95'])} | "
            f"{_fmt(g['solve_seconds']['median'])} | {_fmt(g['peak_rss_mb']['median'], 1)} | "
            f"{_fmt(g['peak_rss_mb']['p95'], 1)} | {'evet' if g['wall_seconds']['small_sample'] else 'hayır'} |")
    lines += ["", "## Tekrarlanabilirlik (durum + amaç, süre hariç)", "",
              f"- Karşılaştırılan çift: {rep['pairs_compared']}; özdeş: {rep['identical_status_and_objective']}; "
              f"farklı: {len(rep['differing'])}", f"- {rep['note']}"]
    for d in rep["differing"]:
        lines.append(f"  - `{d['instance_id']}` / `{d['solver']}`: {d['observed']}")
    lines += ["", "## Ölçüm kapsamı ve sınırlar", ""] + [f"- {n}" for n in meta["scope_notes"]]
    lines += ["", "- `wall_seconds` alt-süreç başlatma + içe aktarmayı içerir; yalnız çözücü süresi için `solve_seconds` bakın.",
              "- `NOT_MEASURED`: kanal ölçülemedi/uygulanamadı (tahmin edilmez). `NOT_SUPPORTED`: çözücü örneği desteklemiyor (çalıştırılmadı).",
              "- FEASIBLE hiçbir koşuda OPTIMAL sayılmaz; `exact_reference` kanıtı CP-SAT kanıtından ayrı etiketlidir (`EXHAUSTIVE_REFERENCE_OPTIMUM`)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--worker" in sys.argv:
        sys.exit(_worker_main())
    print("Kullanım: scripts/run_p5_s1_benchmark.py (worker modu iç kullanım içindir: --worker)", file=sys.stderr)
    sys.exit(2)
