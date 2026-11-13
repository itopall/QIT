"""QIT P5/S2-d: ``quantum_local``, ``adaptive_lns`` ve ``lns_qaoa`` için alt-süreç benchmark işçisi (Issue #166).

Kapsam: ``constrained_resource_allocation``, amaç ``total_cost`` (min). Üç grup AYRI değerlendirilir:

- ``quantum_n4``   : n=4 (≤16 qubit) — ``quantum_local`` (yerel simülatör, QPU YOK) + CP-SAT referansı.
- ``lns_n10``      : n=10 — ``adaptive_lns`` (sabit k=4, CP-SAT alt-çözücü) + CP-SAT referansı.
- ``lns_qaoa_n10`` : n=10 — ``lns_qaoa`` (sabit k=4, QAOA alt-çözücü, yerel simülatör) + CP-SAT referansı.

Her koşudan ÖNCE ``p5_support.check_extended_support`` zorunlu ön kontrol olarak çalışır; ``NOT_SUPPORTED`` /
``NOT_APPLICABLE`` kombinasyonlar çözücü çalıştırılmadan kaydedilir (işçi de aynı denetimi tekrarlar).
CP-SAT referansı yalnız AYNI örnek ve AYNI ``total_cost`` amacı için kullanılır. Amaç her zaman bağımsız
``validate_candidate_solution`` ile yeniden hesaplanır.

Bütçeler ayrı alanlardadır: ``budget_seconds`` (CP-SAT ``time_limit``), ``budget_steps`` (LNS komşuluk
değerlendirme adedi), ``budget_shots`` (kuantum shot). Ebeveyn tarafındaki ``timeout_seconds`` (varsayılan 30 s,
üst sınır 120 s) çözücü bütçesi değil, süreç koruma zaman aşımıdır. Çocukta Linux ``RLIMIT_AS`` (varsayılan
512 MiB; içe aktarmadan ÖNCE uygulanır) ve ``OPENBLAS_NUM_THREADS=OMP_NUM_THREADS=1`` zorunludur (Issue #96).

Üretim çözücülerini, H4.2 protokolünü ve ``experiments/m3``'ü DEĞİŞTİRMEZ. Sonuçlar yalnız ölçülen sentetik
örnekler için geçerlidir; kuantum avantajı, üretim hazırlığı veya ölçek iddiası yoktur.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ra_benchmark as ra
from qit_solver.p5_benchmark import (
    BUDGET_KIND_NONE, BUDGET_KIND_SECONDS, BUDGET_KIND_STEPS, CSV_COLUMNS_S2, ERROR_INPUT_REJECTED,
    ERROR_NONE, ERROR_SOLVER_ERROR, ERROR_VALIDATION_MISMATCH, NOT_APPLICABLE, NOT_MEASURED,
    NOT_SUPPORTED, PROBLEM_FAMILY_RESOURCE_ALLOCATION, RunRecordS2,
)
from qit_solver.p5_support import (
    LNS_NEIGHBORHOOD_SIZE, MAX_SHOTS, SOLVER_LNS, SOLVER_LNS_QAOA, SOLVER_QUANTUM_LOCAL, SUPPORTED,
    check_extended_support, count_options,
)

SOLVER_CP_SAT = pb.SOLVER_CP_SAT
SOLVER_HEURISTIC = pb.SOLVER_HEURISTIC          # "classical_heuristic" (P5/S2-f: işçiye eklendi)
SOLVER_LNS_MATCHED = "adaptive_lns_matched"     # P5/S2-f: lns_qaoa ile AYNI başlangıç/k/politika/adım; alt-çözücü CP-SAT
OBJECTIVE_NAME = ra.OBJECTIVE_NAME
EXT_SOLVERS: Tuple[str, ...] = (SOLVER_QUANTUM_LOCAL, SOLVER_LNS, SOLVER_LNS_QAOA)  # S2-d kümesi (geriye uyumlu, değişmedi)
S2F_SOLVERS: Tuple[str, ...] = (SOLVER_HEURISTIC, SOLVER_LNS_MATCHED)
WORKER_SOLVERS: Tuple[str, ...] = (SOLVER_CP_SAT,) + EXT_SOLVERS + S2F_SOLVERS
LNS_FAMILY: Tuple[str, ...] = (SOLVER_LNS, SOLVER_LNS_MATCHED, SOLVER_LNS_QAOA)

GROUP_QUANTUM = "quantum_n4"
GROUP_LNS = "lns_n10"
GROUP_LNS_QAOA = "lns_qaoa_n10"

DEFAULT_TIMEOUT_SECONDS = 30.0
MAX_TIMEOUT_SECONDS = 120.0
DEFAULT_RLIMIT_AS_MB = 512
CP_SAT_BUDGET_SECONDS = 2.0
LNS_STEP_BUDGET = 20          # adaptive_lns (CP-SAT alt-çözücü) komşuluk değerlendirme adedi
LNS_QAOA_STEP_BUDGET = 8      # lns_qaoa: QAOA komşuluğu ≈0.5 s → ≤8 adım (Issue #166 önerisi)
QUANTUM_SHOTS = 1024          # quantum_local ve lns_qaoa alt-problem başına toplam shot (≤ MAX_SHOTS)
LNS_SUBSOLVER_TIME_LIMIT = 1.0
LNS_QAOA_POLICY = "high_cost_priority"
LNS_MATCHED_POLICY = LNS_QAOA_POLICY   # eşleştirilmiş LNS: lns_qaoa ile aynı komşuluk seçim politikası
HEURISTIC_MAX_RESTARTS = ra.HEURISTIC_MAX_RESTARTS
HEURISTIC_MAX_ITERATIONS = ra.HEURISTIC_MAX_ITERATIONS
THREAD_ENV = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
SMOKE_REPETITIONS = 2


@dataclass(frozen=True)
class ExtInstanceConfig:
    instance_id: str
    scale_tier: str       # = grup adı (özetleme anahtarı)
    num_tasks: int
    pressure_band: str
    seed: int

    @property
    def objective(self) -> str:
        return OBJECTIVE_NAME


@dataclass
class RunRecordS2d(RunRecordS2):
    """p5_s2.v1 kaydı + ayrı bütçe alanları (adım/shot), grup, adım sayacı, RLIMIT ve destek kararı."""
    group: str = NOT_APPLICABLE
    budget_steps: Any = NOT_APPLICABLE
    budget_shots: Any = NOT_APPLICABLE
    steps_executed: Any = NOT_APPLICABLE
    rlimit_as_mb: Any = NOT_MEASURED
    support_decision: str = NOT_MEASURED


S2D_EXTRA_COLUMNS: Tuple[str, ...] = ("group", "budget_steps", "budget_shots", "steps_executed", "rlimit_as_mb", "support_decision")
CSV_COLUMNS_S2D: Tuple[str, ...] = CSV_COLUMNS_S2 + S2D_EXTRA_COLUMNS


def build_smoke_groups(seeds_q: Sequence[int] = (42, 20261104), seeds_l: Sequence[int] = (42, 101)) -> Dict[str, Dict[str, Any]]:
    """Grup → {instances, solvers}. Her grupta CP-SAT referansı AYNI örneklerde koşar."""
    q = [ExtInstanceConfig(f"ra_{GROUP_QUANTUM}_{b.lower()}_s{s}", GROUP_QUANTUM, 4, b, s) for s in seeds_q for b in ("LOW", "HIGH")]
    l = [ExtInstanceConfig(f"ra_{GROUP_LNS}_med_s{s}", GROUP_LNS, 10, "MED", s) for s in seeds_l]
    lq = [ExtInstanceConfig(f"ra_{GROUP_LNS_QAOA}_med_s{s}", GROUP_LNS_QAOA, 10, "MED", s) for s in seeds_l]
    return {
        GROUP_QUANTUM: {"instances": q, "solvers": (SOLVER_CP_SAT, SOLVER_QUANTUM_LOCAL)},
        GROUP_LNS: {"instances": l, "solvers": (SOLVER_CP_SAT, SOLVER_LNS)},
        GROUP_LNS_QAOA: {"instances": lq, "solvers": (SOLVER_CP_SAT, SOLVER_LNS_QAOA)},
    }


# --------------------------------------------------------------------------------------
# Zorunlu ön kontrol + bütçe tanımları
# --------------------------------------------------------------------------------------

def worst_case_neighborhood(problem: Any, k: int = LNS_NEIGHBORHOOD_SIZE) -> Tuple[str, ...]:
    """En çok seçeneğe sahip k görev: gerçek problem verisinden k-görevlik komşuluğun en kötü qubit durumu."""
    names = sorted(problem.tasks, key=lambda t: (-len(problem.get_eligible_options(t)), t))
    return tuple(names[:k])


def preflight(solver: str, problem: Any, shots: int = QUANTUM_SHOTS) -> Tuple[str, str, Any]:
    """(karar, gerekçe, qubit). CP-SAT için her zaman SUPPORTED; diğerleri ``check_extended_support`` ile."""
    if solver == SOLVER_CP_SAT:
        return SUPPORTED, "cp_sat referansı", NOT_APPLICABLE
    if solver == SOLVER_HEURISTIC:
        fam = getattr(problem, "problem_type", None)
        if fam != PROBLEM_FAMILY_RESOURCE_ALLOCATION:
            return NOT_SUPPORTED, f"classical_heuristic: problem türü {fam!r} kaynak atama değil.", NOT_APPLICABLE
        return SUPPORTED, "classical_heuristic: kaynak atama; uygun (çalıştırılmadı).", NOT_APPLICABLE
    if solver == SOLVER_LNS_MATCHED:
        # Uygunluk kuralı adaptive_lns ile aynıdır (n > k=4); yalnız gerekçedeki ad değişir.
        dec = check_extended_support(SOLVER_LNS, problem, neighborhood_size=LNS_NEIGHBORHOOD_SIZE)
        return dec.decision, dec.reason.replace(SOLVER_LNS, SOLVER_LNS_MATCHED, 1), dec.qubits
    if solver == SOLVER_LNS_QAOA:
        names = worst_case_neighborhood(problem)
        dec = check_extended_support(
            solver, problem, subproblem_tasks=len(names), subproblem_qubits=count_options(problem, names),
            shots=shots, adaptive=False, neighborhood_size=LNS_NEIGHBORHOOD_SIZE, subproblem_task_names=names)
    elif solver in EXT_SOLVERS:
        dec = check_extended_support(solver, problem, neighborhood_size=LNS_NEIGHBORHOOD_SIZE)
    else:
        return NOT_SUPPORTED, f"Bilinmeyen çözücü: {solver!r}", NOT_APPLICABLE
    return dec.decision, dec.reason, dec.qubits


def budget_fields(solver: str, budget_seconds: float, shots: int = QUANTUM_SHOTS,
                  steps: Optional[int] = None) -> Dict[str, Any]:
    """Saniye / adım / shot bütçelerini AYRI alanlar olarak döndürür (karıştırılmaz)."""
    if solver == SOLVER_CP_SAT:
        return dict(budget_kind=BUDGET_KIND_SECONDS, budget_seconds=budget_seconds, budget_steps=NOT_APPLICABLE,
                    budget_shots=NOT_APPLICABLE, budget_detail=NOT_APPLICABLE)
    if solver == SOLVER_HEURISTIC:
        return dict(budget_kind=BUDGET_KIND_STEPS, budget_seconds=NOT_APPLICABLE,
                    budget_steps=HEURISTIC_MAX_RESTARTS * HEURISTIC_MAX_ITERATIONS, budget_shots=NOT_APPLICABLE,
                    budget_detail=ra.step_budget_detail(SOLVER_HEURISTIC))
    if solver == SOLVER_LNS_MATCHED:
        n = LNS_QAOA_STEP_BUDGET if steps is None else steps
        return dict(budget_kind=BUDGET_KIND_STEPS, budget_seconds=NOT_APPLICABLE, budget_steps=n, budget_shots=NOT_APPLICABLE,
                    budget_detail={"max_neighborhood_evaluations": n, "mode": "fixed_k4", "k": LNS_NEIGHBORHOOD_SIZE,
                                   "policy": LNS_MATCHED_POLICY, "subsolver": "cp_sat",
                                   "subsolver_time_limit_s": LNS_SUBSOLVER_TIME_LIMIT, "matched_to": SOLVER_LNS_QAOA})
    if solver == SOLVER_QUANTUM_LOCAL:
        return dict(budget_kind=BUDGET_KIND_NONE, budget_seconds=NOT_APPLICABLE, budget_steps=NOT_APPLICABLE,
                    budget_shots=shots, budget_detail={"quantum_strategy": "fixed", "p": 1, "shots": shots})
    if solver == SOLVER_LNS:
        n = LNS_STEP_BUDGET if steps is None else steps
        return dict(budget_kind=BUDGET_KIND_STEPS, budget_seconds=NOT_APPLICABLE, budget_steps=n, budget_shots=NOT_APPLICABLE,
                    budget_detail={"max_neighborhood_evaluations": n, "mode": "fixed_k4", "k": LNS_NEIGHBORHOOD_SIZE,
                                   "subsolver": "cp_sat", "subsolver_time_limit_s": LNS_SUBSOLVER_TIME_LIMIT})
    n = LNS_QAOA_STEP_BUDGET if steps is None else steps
    return dict(budget_kind=BUDGET_KIND_STEPS, budget_seconds=NOT_APPLICABLE, budget_steps=n, budget_shots=shots,
                budget_detail={"max_neighborhood_evaluations": n, "k": LNS_NEIGHBORHOOD_SIZE, "policy": LNS_QAOA_POLICY,
                               "subsolver": "qaoa_p1", "shots_per_subproblem": shots})


# --------------------------------------------------------------------------------------
# Alt-süreç (worker)
# --------------------------------------------------------------------------------------

ERROR_RLIMIT_UNAPPLIED = "RLIMIT_UNAPPLIED"   # istenen RLIMIT_AS uygulanamadı/doğrulanamadı → çözücü BAŞLATILMAZ (fail-closed)


def validate_rlimit_request(mb: Any) -> Optional[str]:
    """İstenen RLIMIT_AS (MiB) geçerli mi? None = limit istenmedi (geçerli). Geçersizse hata metni."""
    if mb is None:
        return None
    if isinstance(mb, bool) or not isinstance(mb, (int, float)) or not (0 < mb < float("inf")):
        return f"ValueError: rlimit_as_mb pozitif sonlu sayı olmalı: {mb!r}"
    return None


def _apply_rlimit(mb: Optional[float]) -> Optional[str]:
    """RLIMIT_AS'i uygular (içe aktarmalardan ÖNCE) ve getrlimit ile DOĞRULAR. Başarısızsa hata metni döner."""
    if mb is None:
        return None
    err = validate_rlimit_request(mb)
    if err:
        return err
    try:
        import resource
        limit = int(mb * 1024 * 1024)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        if soft != limit or hard != limit:
            return f"RuntimeError: RLIMIT_AS doğrulanamadı: istenen={limit} okunan=({soft}, {hard})"
    except (ImportError, ValueError, OSError) as exc:
        return f"{type(exc).__name__}: {exc}"
    return None


_MEMORY_MARKERS = ("failed to map segment", "Cannot allocate memory", "cannot allocate memory", "MemoryError", "bad_alloc")


def _worker_main() -> int:
    """stdin'den JSON spec okur, stdout'a tek satır JSON yazar. RLIMIT_AS önce uygulanır."""
    spec = json.loads(sys.stdin.read())
    out: Dict[str, Any] = {}
    rl_err = _apply_rlimit(spec.get("rlimit_as_mb"))
    out["rlimit_applied_mb"] = spec.get("rlimit_as_mb") if rl_err is None else None
    if rl_err:
        # Fail-closed: istenen bellek sınırı uygulanamadıysa çözücü KESİNLİKLE çalıştırılmaz.
        out["rlimit_error"] = rl_err
        out.update(status="ERROR", error_class=ERROR_RLIMIT_UNAPPLIED,
                   error_message=f"RLIMIT_AS uygulanamadı; çözücü başlatılmadı: {rl_err}"[:500])
        ra._emit(out)
        return 0
    try:
        _solve(spec, out)
    except MemoryError as exc:
        out.update(status="ERROR", error_class=pb.ERROR_OOM, error_message=f"MemoryError: {exc}")
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"[:500]
        # RLIMIT_AS altında paylaşımlı kitaplık eşlemesi/ayırma hatası bellek yetersizliğidir (içe aktarma sırasında ImportError olarak görünür).
        oom = out.get("rlimit_applied_mb") is not None and any(m in msg for m in _MEMORY_MARKERS)
        out.update(status="ERROR", error_class=pb.ERROR_OOM if oom else ERROR_SOLVER_ERROR, error_message=msg)
    ra._emit(out)
    return 0


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _alignment(initial_assignment: Dict[str, str], res: Any) -> Dict[str, Any]:
    """LNS kolları için denetim izi: başlangıç çözümü, k ve seçilen komşuluk dizisi (eşleştirme kanıtı)."""
    trace = [list(s.selected_tasks) for s in res.steps]
    return {"initial_assignment_sha256": _sha(dict(initial_assignment)), "initial_objective": res.initial_objective,
            "k_per_step": [s.neighborhood_size for s in res.steps], "neighborhood_trace": trace,
            "neighborhood_trace_sha256": _sha(trace), "steps_executed": len(res.steps)}


def _solve(spec: Dict[str, Any], out: Dict[str, Any]) -> None:
    from qit_solver.adapter import ClassicalHeuristicAdapter, CPSATSolverAdapter, QuantumLocalAdapter
    from qit_solver.classical_heuristic import solve_classical_heuristic
    from qit_solver.decomposition import run_adaptive_decomposition_harness, run_decomposition_harness
    from qit_solver.exceptions import InfeasibleAllocationError, ProblemValidationError, SolverExecutionError
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    from qit_solver.validator import CandidateAssignment, validate_candidate_solution

    cfg = ExtInstanceConfig(**spec["config"])
    solver = spec["solver"]
    budget = float(spec["budget_seconds"])
    shots = int(spec.get("shots", QUANTUM_SHOTS))
    steps = spec.get("steps")
    try:
        raw_problem = spec.get("problem_dict")
        if raw_problem is None:
            raw_problem = generate_scaling_instance(cfg.num_tasks, cfg.pressure_band, cfg.seed, cfg.instance_id)
        problem = parse_problem_dict(raw_problem)
    except (ProblemValidationError, ValueError, RuntimeError) as exc:
        out.update(status="VALIDATION_ERROR", error_class=ERROR_INPUT_REJECTED, error_message=str(exc)[:500])
        return
    # Savunma derinliği: ebeveyn ön kontrolü atlanmış olsa da desteklenmeyen kombinasyon ÇALIŞTIRILMAZ.
    decision, reason, _ = preflight(solver, problem, shots)
    if decision != SUPPORTED:
        out.update(status=decision, error_class=ERROR_NONE, error_message=reason, preflight_refused=True)
        return

    t0 = time.perf_counter()
    try:
        if solver == SOLVER_CP_SAT:
            cand = CPSATSolverAdapter().solve(problem, {"time_limit": budget, "random_seed": cfg.seed, "num_workers": 1})
        elif solver == SOLVER_HEURISTIC:
            cand = ClassicalHeuristicAdapter().solve(problem, {
                "max_restarts": HEURISTIC_MAX_RESTARTS, "max_iterations_per_restart": HEURISTIC_MAX_ITERATIONS})
        elif solver == SOLVER_QUANTUM_LOCAL:
            cand = QuantumLocalAdapter().solve(problem, {
                "seed": cfg.seed, "shots": shots, "quantum_strategy": "fixed", "enable_classical_repair": False})
        else:
            n_steps = int(steps if steps is not None else (LNS_STEP_BUDGET if solver == SOLVER_LNS else LNS_QAOA_STEP_BUDGET))
            init = solve_classical_heuristic(problem)  # deterministik başlangıç çözümü (üç LNS kolunda özdeş)
            if solver in (SOLVER_LNS, SOLVER_LNS_MATCHED):
                kw = {"base_policy": LNS_MATCHED_POLICY} if solver == SOLVER_LNS_MATCHED else {}  # adaptive_lns: S2-d varsayılanı
                res = run_adaptive_decomposition_harness(
                    problem, dict(init.assignment), mode="fixed_k4", budget=n_steps, seed=cfg.seed, solver_type="cp_sat",
                    solver_config={"time_limit": LNS_SUBSOLVER_TIME_LIMIT, "num_workers": 1, "seed": cfg.seed}, **kw)
            else:
                res = run_decomposition_harness(
                    problem, dict(init.assignment), solver_type="qaoa", policy=LNS_QAOA_POLICY, budget=n_steps,
                    seed=cfg.seed, solver_config={"seed": cfg.seed})
            out["steps_executed"] = len(res.steps)  # gerçekte değerlendirilen komşuluk (bütçeyi aşamaz)
            out["alignment"] = _alignment(init.assignment, res)
            out["initial_objective"] = res.initial_objective
            out["moves_accepted"] = res.moves_accepted
            cand = CandidateAssignment(
                assignment=dict(res.final_assignment), solver_reported_objective=res.final_objective,
                solver_id=solver, solver_status="FEASIBLE", metadata={})
    except InfeasibleAllocationError as exc:
        out["solve_seconds"] = time.perf_counter() - t0
        out.update(status="INFEASIBLE", error_class=ERROR_NONE, error_message=str(exc)[:500],
                   optimality_evidence="PROVEN_INFEASIBLE" if solver == SOLVER_CP_SAT else "NOT_PROVEN")
        return
    except SolverExecutionError as exc:
        out["solve_seconds"] = time.perf_counter() - t0
        out.update(status="ERROR", error_class=ERROR_SOLVER_ERROR, error_message=str(exc)[:500])
        return
    out["solve_seconds"] = time.perf_counter() - t0

    meta = getattr(cand, "metadata", None) or {}
    cstatus = cand.solver_status
    if not cand.assignment or cstatus in ("INFEASIBLE", "TIMEOUT", "UNKNOWN", "INCAPABLE", "NO_FEASIBLE_SAMPLE"):
        if cstatus == "INFEASIBLE":
            out.update(status="INFEASIBLE", error_class=ERROR_NONE, optimality_evidence="PROVEN_INFEASIBLE")
        elif cstatus in ("TIMEOUT", "UNKNOWN"):
            out.update(status="TIMEOUT_UNKNOWN", error_class=pb.ERROR_TIMEOUT, optimality_evidence="NOT_PROVEN")
        else:
            out.update(status="ERROR", error_class=ERROR_SOLVER_ERROR, optimality_evidence="NOT_PROVEN")
        out["error_message"] = str(meta.get("error") or cstatus)[:500]
        return

    report = validate_candidate_solution(problem, cand)
    out["validation_status"] = report.validation_status
    out["objective"] = report.recalculated_objective  # yalnız bağımsız doğrulayıcının yeniden hesapladığı total_cost
    out["solver_reported_objective"] = cand.solver_reported_objective
    if solver == SOLVER_CP_SAT:
        out["best_bound"] = meta.get("best_objective_bound")
        out["optimality_gap"] = meta.get("optimality_gap")
        status = cstatus
        out["optimality_evidence"] = "PROVEN_MODEL_OPTIMUM" if status == "OPTIMAL" else "NOT_PROVEN"
    else:
        status = "FEASIBLE"  # sezgisel/kuantum/LNS optimalite iddia etmez
        out["optimality_evidence"] = "NOT_PROVEN"
    out["status"] = status
    out["error_class"] = ERROR_NONE
    if report.validation_status != "VALID" or report.is_objective_consistent is False:
        out.update(status="VALIDATION_ERROR", error_class=ERROR_VALIDATION_MISMATCH, optimality_evidence="NOT_PROVEN",
                   error_message="; ".join(map(str, report.error_messages))[:500] or "Amaç/uygunluk uyuşmazlığı")


# --------------------------------------------------------------------------------------
# Ebeveyn
# --------------------------------------------------------------------------------------

def _worker_cmd() -> List[str]:
    return [sys.executable, "-m", "qit_solver.p5_ext_benchmark", "--worker"]


def clamp_timeout(timeout_seconds: float) -> Tuple[float, Optional[str]]:
    """Süreç zaman aşımı: varsayılan 30 s, üst sınır 120 s. (değer, uyarı)."""
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or timeout_seconds <= 0:
        raise ValueError(f"timeout_seconds pozitif sayı olmalı: {timeout_seconds!r}")
    if timeout_seconds > MAX_TIMEOUT_SECONDS:
        return MAX_TIMEOUT_SECONDS, f"istenen timeout {timeout_seconds}s > üst sınır; {MAX_TIMEOUT_SECONDS}s uygulandı"
    return float(timeout_seconds), None


def _to_d(s2: RunRecordS2, **extra: Any) -> RunRecordS2d:
    data = s2.to_dict()
    data.update(extra)
    return RunRecordS2d(**data)


def build_ext_record(cfg: Any, solver: str, repetition: int, budget_seconds: float, raw: Dict[str, Any], *,
                     shots: int = QUANTUM_SHOTS, steps: Optional[int] = None,
                     rlimit_as_mb: Optional[float] = DEFAULT_RLIMIT_AS_MB, qubits: Any = NOT_APPLICABLE,
                     note: str = "") -> RunRecordS2d:
    payload = raw.get("payload") or {}
    # Çocuk kendi ön kontrolünü reddettiyse: çalıştırılmadı kaydı.
    if payload.get("preflight_refused"):
        return build_ext_skipped_record(cfg, solver, repetition, budget_seconds, payload.get("status", NOT_SUPPORTED),
                                        payload.get("error_message", ""), shots=shots, steps=steps, rlimit_as_mb=rlimit_as_mb)
    s1 = pb.build_record(cfg, solver, repetition, budget_seconds, raw)
    bf = budget_fields(solver, budget_seconds, shots, steps)
    steps_exec = payload.get("steps_executed", NOT_APPLICABLE if solver in (SOLVER_CP_SAT, SOLVER_QUANTUM_LOCAL) else NOT_MEASURED)
    detail = bf["budget_detail"]
    if isinstance(detail, dict) and isinstance(payload.get("alignment"), dict):
        detail = {**detail, "alignment": payload["alignment"]}  # yalnız JSON; CSV sütunları değişmez
    notes = [n for n in (s1.notes, note, f"seed={cfg.seed}") if n]
    if payload.get("rlimit_error"):
        notes.append(f"RLIMIT_AS UYGULANAMADI: {payload['rlimit_error']}")
    if "initial_objective" in payload:
        notes.append(f"başlangıç(heuristic)={payload['initial_objective']}; kabul edilen hamle={payload.get('moves_accepted')}")
    s2 = pb.to_s2_record(
        s1, problem_family=PROBLEM_FAMILY_RESOURCE_ALLOCATION, budget_kind=bf["budget_kind"],
        budget_seconds=bf["budget_seconds"], peak_vm_mb=payload.get("peak_vm_mb_vmpeak", NOT_MEASURED) if payload.get("peak_vm_mb_vmpeak") is not None else NOT_MEASURED,
        qubits=qubits, objective_name=OBJECTIVE_NAME, budget_detail=detail, notes=" | ".join(notes))
    applied = payload.get("rlimit_applied_mb", NOT_MEASURED)
    return _to_d(s2, group=cfg.scale_tier, budget_steps=bf["budget_steps"], budget_shots=bf["budget_shots"],
                 steps_executed=steps_exec, rlimit_as_mb=applied if applied is not None else "NOT_APPLIED",
                 support_decision=SUPPORTED)


def build_ext_skipped_record(cfg: Any, solver: str, repetition: int, budget_seconds: float, decision: str, reason: str, *,
                             shots: int = QUANTUM_SHOTS, steps: Optional[int] = None,
                             rlimit_as_mb: Optional[float] = None, qubits: Any = NOT_APPLICABLE) -> RunRecordS2d:
    """Çalıştırılmayan (NOT_SUPPORTED | NOT_APPLICABLE) koşu. Ölçüm kanalları NOT_MEASURED; çözücü ÇALIŞTIRILMADI."""
    if decision not in (NOT_SUPPORTED, NOT_APPLICABLE):
        raise ValueError(f"Atlanan koşu kararı NOT_SUPPORTED/NOT_APPLICABLE olmalı: {decision!r}")
    s1 = pb.build_unsupported_record(cfg, solver, repetition, budget_seconds, reason)
    bf = budget_fields(solver, budget_seconds, shots, steps)
    s1.status = s1.objective = s1.best_bound = s1.optimality_gap = decision
    s1.optimality_evidence = s1.validation_status = decision
    s2 = pb.to_s2_record(s1, problem_family=PROBLEM_FAMILY_RESOURCE_ALLOCATION, budget_kind=bf["budget_kind"],
                         budget_seconds=bf["budget_seconds"], objective_name=OBJECTIVE_NAME, qubits=qubits,
                         budget_detail=bf["budget_detail"])
    return _to_d(s2, group=cfg.scale_tier, budget_steps=bf["budget_steps"], budget_shots=bf["budget_shots"],
                 steps_executed=NOT_APPLICABLE, rlimit_as_mb=NOT_APPLICABLE, support_decision=decision)


SKIPPED = (NOT_SUPPORTED, NOT_APPLICABLE)


def run_ext_benchmark(
    groups: Optional[Dict[str, Dict[str, Any]]] = None,
    repetitions: int = SMOKE_REPETITIONS,
    budget_seconds: float = CP_SAT_BUDGET_SECONDS,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    rlimit_as_mb: Optional[float] = DEFAULT_RLIMIT_AS_MB,
    shots: int = QUANTUM_SHOTS,
    steps: Optional[Dict[str, int]] = None,
    worker_cmd: Optional[Sequence[str]] = None,
    order_seed: int = pb.DEFAULT_ORDER_SEED,
) -> Dict[str, Any]:
    from qit_solver.exceptions import ProblemValidationError
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance

    groups = groups if groups is not None else build_smoke_groups()
    timeout, timeout_warning = clamp_timeout(timeout_seconds)
    steps = steps or {}
    plan_items: List[Tuple[int, Any, str]] = []
    problems: Dict[str, Any] = {}
    for gname, g in groups.items():
        cfgs = list(g["instances"])
        for cfg in cfgs:
            try:
                problems[cfg.instance_id] = parse_problem_dict(
                    generate_scaling_instance(cfg.num_tasks, cfg.pressure_band, cfg.seed, cfg.instance_id))
            except (ProblemValidationError, ValueError, RuntimeError):
                problems[cfg.instance_id] = None  # işçi aynı reddi INPUT_REJECTED olarak kaydeder
        plan_items += pb.build_execution_plan(cfgs, g["solvers"], repetitions, order_seed)
    # Gruplar arası sıra da sabit tohumla karıştırılır (grup içi plan zaten karıştırılmış).
    import random
    random.Random(order_seed).shuffle(plan_items)

    records: List[RunRecordS2d] = []
    t_suite = time.perf_counter()
    for order, (rep, cfg, solver) in enumerate(plan_items, start=1):
        problem = problems[cfg.instance_id]
        n_steps = steps.get(solver)
        if problem is not None:
            decision, reason, qubits = preflight(solver, problem, shots)
        else:
            decision, reason, qubits = SUPPORTED, "", NOT_APPLICABLE  # işçi INPUT_REJECTED üretir
        if decision != SUPPORTED:
            rec = build_ext_skipped_record(cfg, solver, rep, budget_seconds, decision, reason, shots=shots, steps=n_steps, qubits=qubits)
        else:
            spec = {"config": asdict(cfg), "solver": solver, "budget_seconds": budget_seconds, "shots": shots,
                    "steps": n_steps, "rlimit_as_mb": rlimit_as_mb}
            rl_bad = validate_rlimit_request(rlimit_as_mb)
            if rl_bad:  # ebeveyn tarafı fail-closed: alt-süreç hiç başlatılmaz
                raw = {"wall": None, "cpu_user": None, "cpu_system": None, "max_rss_mb": None, "exit_code": None,
                       "signal": None, "timed_out": False, "stderr_tail": "", "returncode": None,
                       "payload": {"status": "ERROR", "error_class": ERROR_RLIMIT_UNAPPLIED, "rlimit_error": rl_bad,
                                   "rlimit_applied_mb": None,
                                   "error_message": f"RLIMIT_AS isteği geçersiz; çözücü başlatılmadı: {rl_bad}"}}
            else:
                raw = pb.run_isolated(spec, timeout, worker_cmd=worker_cmd or _worker_cmd(), env_overrides=THREAD_ENV)
            rec = build_ext_record(cfg, solver, rep, budget_seconds, raw, shots=shots, steps=n_steps,
                                   rlimit_as_mb=rlimit_as_mb, qubits=qubits)
        rec.execution_order = order
        records.append(rec)
    suite_wall = time.perf_counter() - t_suite
    all_cfgs = [c for g in groups.values() for c in g["instances"]]
    return {
        "metadata": {
            "schema_version": pb.SCHEMA_VERSION_S2,
            "title": "QIT P5/S2-d: kaynak atama quantum_local / adaptive_lns / lns_qaoa alt-süreç duman benchmark",
            "issue": 166,
            "problem_family": PROBLEM_FAMILY_RESOURCE_ALLOCATION,
            "objective_name": OBJECTIVE_NAME,
            "suite_wall_seconds": round(suite_wall, 3),
            "groups": {k: {"solvers": list(v["solvers"]), "instances": [asdict(c) for c in v["instances"]]} for k, v in groups.items()},
            "repetitions": repetitions,
            "budgets": {
                "cp_sat_seconds": budget_seconds,
                "adaptive_lns_steps": steps.get(SOLVER_LNS, LNS_STEP_BUDGET),
                "lns_qaoa_steps": steps.get(SOLVER_LNS_QAOA, LNS_QAOA_STEP_BUDGET),
                "adaptive_lns_matched_steps": steps.get(SOLVER_LNS_MATCHED, LNS_QAOA_STEP_BUDGET),
                "classical_heuristic_steps": HEURISTIC_MAX_RESTARTS * HEURISTIC_MAX_ITERATIONS,
                "quantum_shots": shots,
                "max_shots": MAX_SHOTS,
            },
            "limits": {"timeout_seconds": timeout, "timeout_default": DEFAULT_TIMEOUT_SECONDS,
                       "timeout_max": MAX_TIMEOUT_SECONDS, "timeout_warning": timeout_warning,
                       "rlimit_as_mb_requested": rlimit_as_mb, "thread_env": THREAD_ENV},
            "order_seed": order_seed,
            "run_order": "SEEDED_SHUFFLE",
            "seeds": sorted({c.seed for c in all_cfgs}),
            "environment": pb.environment_fingerprint(),
            "small_sample_threshold": pb.SMALL_SAMPLE_THRESHOLD,
            "scope_notes": [
                "Yalnız ölçülen sentetik küçük RA örnekleri için geçerlidir; üretim hazırlığı, ölçek garantisi veya kuantum avantajı iddiası yoktur.",
                "Kuantum yolları YEREL simülatördür (qiskit-aer, ideal statevector); gerçek QPU kullanılmadı.",
                "Bütçe türleri ayrıdır: cp_sat saniye; adaptive_lns / lns_qaoa komşuluk-değerlendirme adımı; kuantum shot. Süreç timeout'u çözücü bütçesi değildir.",
                "CP-SAT referansı yalnız AYNI örnek ve AYNI total_cost amacı için kullanılır; gruplar arası karşılaştırma yapılmaz.",
                "Çalıştırılmayan kombinasyonlar NOT_SUPPORTED (sınır dışı) veya NOT_APPLICABLE (anlamsız) olarak kaydedilir; ölçüm kanalları NOT_MEASURED.",
                "Bellek: çocuğun VmHWM (peak_rss_mb) ve VmPeak (peak_vm_mb); RLIMIT_AS çocukta uygulanır ve OPENBLAS/OMP_NUM_THREADS=1 zorunludur.",
                "Amaç alanı bağımsız doğrulayıcının yeniden hesapladığı total_cost'tur; LNS/kuantum FEASIBLE asla OPTIMAL sayılmaz.",
                "H4.2 hükmü (SUPPORTED / NOT SUPPORTED / INCONCLUSIVE) üretilmez.",
            ],
        },
        "summary": summarize_ext(records),
        "reference_comparison": reference_comparison_ext(records),
        "repeatability": repeatability_ext(records),
        "results": [r.to_dict() for r in records],
    }


# --------------------------------------------------------------------------------------
# Özet / referans / tekrarlanabilirlik (NOT_APPLICABLE ve NOT_SUPPORTED istatistiğe girmez)
# --------------------------------------------------------------------------------------

def _executed(records: Sequence[RunRecordS2]) -> List[RunRecordS2]:
    return [r for r in records if r.status not in SKIPPED]


def summarize_ext(records: Sequence[RunRecordS2]) -> Dict[str, Any]:
    base = ra.summarize_ra(_executed(records))
    groups: Dict[Tuple[str, str], Dict[str, Any]] = {(g["solver"], g["scale_tier"]): g for g in base["groups"]}
    for r in records:
        g = groups.setdefault((r.solver, r.scale_tier), {
            "solver": r.solver, "scale_tier": r.scale_tier, "status_counts": {}, "error_class_counts": {},
            "executed_runs": 0, "wall_seconds": pb._stats([]), "solve_seconds": pb._stats([]),
            "peak_rss_mb": pb._stats([]), "peak_vm_mb": pb._stats([])})
        g.setdefault("not_supported", 0)
        g.setdefault("not_applicable", 0)
        g.setdefault("total_runs", g["executed_runs"])
        if r.status == NOT_SUPPORTED:
            g["not_supported"] += 1
        elif r.status == NOT_APPLICABLE:
            g["not_applicable"] += 1
    for g in groups.values():
        g["total_runs"] = g["executed_runs"] + g["not_supported"] + g["not_applicable"]
    out = sorted(groups.values(), key=lambda x: (x["scale_tier"], x["solver"]))
    return {"total_runs": len(records), "groups": out}


def reference_comparison_ext(records: Sequence[RunRecordS2]) -> Dict[str, Any]:
    """CP-SAT kanıtlı OPTIMAL referansı yalnız AYNI örnek (instance_id) ve aynı total_cost amacı için."""
    same_obj = [r for r in _executed(records) if r.objective_name == OBJECTIVE_NAME]
    res = ra.reference_comparison(same_obj)
    res["rows"] = [row for row in res["rows"] if row["solver"] != "exact_reference"]
    return res


def repeatability_ext(records: Sequence[RunRecordS2]) -> Dict[str, Any]:
    return pb.repeatability(_executed(records))


# --------------------------------------------------------------------------------------
# Dışa aktarım
# --------------------------------------------------------------------------------------

def export_json(results: Dict[str, Any], path: str | Path) -> None:
    pb.export_json(results, path)


def export_csv(records: Sequence[Dict[str, Any]], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(CSV_COLUMNS_S2D), extrasaction="ignore")
        w.writeheader()
        for rec in records:
            row = dict(rec)
            for k in ("error_message", "notes"):
                v = row.get(k)
                if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
                    row[k] = "'" + v  # CSV formül enjeksiyonu önlemi
            w.writerow(row)


def generate_markdown_report(results: Dict[str, Any]) -> str:
    meta, summ, rep, ref = results["metadata"], results["summary"], results["repeatability"], results["reference_comparison"]
    env, lim, bud = meta["environment"], meta["limits"], meta["budgets"]
    f = pb._fmt
    lines = [
        f"# {meta['title']}", "",
        f"- Şema: `{meta['schema_version']}` · Issue #{meta['issue']} · problem ailesi `{meta['problem_family']}` · amaç `{meta['objective_name']}`",
        f"- Tekrar: {meta['repetitions']} · seed {meta['seeds']} · sıra `order_seed={meta['order_seed']}` (sabit tohumlu karıştırma)",
        f"- Bütçeler (ayrı): CP-SAT {bud['cp_sat_seconds']} s · adaptive_lns {bud['adaptive_lns_steps']} adım · "
        f"lns_qaoa {bud['lns_qaoa_steps']} adım · kuantum {bud['quantum_shots']} shot (≤ {bud['max_shots']})",
        f"- Sınırlar: süreç timeout {lim['timeout_seconds']} s (varsayılan {lim['timeout_default']}, üst {lim['timeout_max']}) · "
        f"RLIMIT_AS istenen {lim['rlimit_as_mb_requested']} MiB · iplik ortamı {lim['thread_env']}",
        f"- Toplam koşu kaydı: {summ['total_runs']} · süre: {meta['suite_wall_seconds']} s",
        f"- Ortam: {env['os']} {env['platform_release']} · Python {env['python_version']} · OR-Tools {env['ortools_version']} · "
        f"{env['cpu_count_logical']} mantıksal CPU", "",
    ]
    if lim.get("timeout_warning"):
        lines += [f"> UYARI: {lim['timeout_warning']}", ""]
    lines += [
        "## Örneklem uyarısı", "",
        f"Her grupta n < {pb.SMALL_SAMPLE_THRESHOLD}; n < 20 gruplarda **p95 (nearest-rank) maksimuma eşittir**. Sonuçlar gürültü tabanı, "
        "ölçek veya üretim performansı iddiası taşımaz.", "",
        "## Gruplar (kuantum / LNS / LNS+QAOA ayrı) — medyan / p95", "",
        "| Grup | Çözücü | Koşu | NOT_SUPPORTED | NOT_APPLICABLE | Durumlar | Hata sınıfları | wall med | wall p95 | solve med | RSS med (MiB) | VmPeak med (MiB) |",
        "|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|",
    ]
    for g in summ["groups"]:
        lines.append(
            f"| {g['scale_tier']} | {g['solver']} | {g['executed_runs']} | {g['not_supported']} | {g['not_applicable']} | "
            f"{g['status_counts'] or '-'} | {g['error_class_counts'] or '-'} | {f(g['wall_seconds']['median'])} | "
            f"{f(g['wall_seconds']['p95'])} | {f(g['solve_seconds']['median'])} | {f(g['peak_rss_mb']['median'], 1)} | "
            f"{f(g['peak_vm_mb']['median'], 1)} |")
    recs = results["results"]
    lines += ["", "## Koşu bazlı ayrıntı (bütçe, adım, exit code)", "",
              "| run_id | durum | amaç | adım(kullanılan/bütçe) | shot | qubit | exit | hata |", "|---|---|---:|---|---:|---:|---|---|"]
    for r in recs:
        if r["solver"] == SOLVER_CP_SAT:
            continue
        lines.append(f"| `{r['run_id']}` | {r['status']} | {f(r['objective']) if pb._is_num(r['objective']) else r['objective']} | "
                     f"{r['steps_executed']}/{r['budget_steps']} | {r['budget_shots']} | {r['qubits']} | {r['exit_code']} | {r['error_class']} |")
    lines += ["", "## Aynı örnekte CP-SAT referansına göre amaç farkı (total_cost)", "",
              f"- Referans: AYNI örnekte kanıtlı CP-SAT OPTIMAL. Satır sayısı: {len(ref['rows'])}.",
              f"- OPTIMAL iddia eden ama referanstan farklı koşu: **{len(ref['optimal_claim_mismatches'])}**"]
    gaps: Dict[str, List[float]] = {}
    for row in ref["rows"]:
        if pb._is_num(row["objective_minus_reference"]) and row["solver"] != SOLVER_CP_SAT:
            gaps.setdefault(row["solver"], []).append(row["objective_minus_reference"])
    for s, vals in sorted(gaps.items()):
        lines.append(f"- `{s}`: n={len(vals)}, sıfır fark={sum(1 for v in vals if abs(v) < 1e-9)}, azami fark={max(vals):.3f}")
    lines += ["", "## Tekrarlanabilirlik (durum + amaç, süre hariç)", "",
              f"- Karşılaştırılan çift: {rep['pairs_compared']}; özdeş: {rep['identical_status_and_objective']}; farklı: {len(rep['differing'])}"]
    for d in rep["differing"]:
        lines.append(f"  - `{d['instance_id']}` / `{d['solver']}`: {d['observed']}")
    lines += ["", "## Ölçüm kapsamı ve sınırlar", ""] + [f"- {n}" for n in meta["scope_notes"]]
    lines += ["", "- `wall_seconds` alt-süreç başlatma + içe aktarmayı içerir; yalnız çözücü süresi için `solve_seconds` bakın.",
              "- `NOT_MEASURED`: kanal ölçülemedi. `NOT_APPLICABLE`: kombinasyon anlamsız (örn. n ≤ k için LNS) veya alan o çözücüye uygulanmaz. "
              "`NOT_SUPPORTED`: sınır dışı (örn. >16 qubit), çalıştırılmadı."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--worker" in sys.argv:
        sys.exit(_worker_main())
    print("Kullanım: scripts/run_p5_s2d_ext_benchmark.py (worker modu iç kullanım içindir: --worker)", file=sys.stderr)
    sys.exit(2)
