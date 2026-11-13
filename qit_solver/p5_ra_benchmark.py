"""QIT P5/S2-b: ``constrained_resource_allocation`` için koşu bazlı alt-süreç benchmark işçisi (p5_s2.v1).

Kapsam (Issue #166): ``cp_sat``, ``classical_heuristic`` ve yalnız küçük örneklerde ``exact_reference``.
LNS ve ``quantum_local`` BU modülde çalıştırılmaz (sonraki S2 adımları). Ortak amaç: ``total_cost`` (min).

S1 mekanizmaları (``run_isolated``, ``build_record``, ``wait4`` ile çocuk rusage, VmHWM) aynen yeniden
kullanılır; S1 çıktıları ve ``p5_s1.v1`` şeması değişmez. Her koşu AYRI alt-süreçtedir. Bellek: çocuğun
kendi ``VmHWM`` (``peak_rss_mb``) ve ``VmPeak`` (``peak_vm_mb``, sanal adres) değerleri. Ölçülemeyen
kanal ``NOT_MEASURED``; desteklenmeyen kombinasyon ``NOT_SUPPORTED`` yazılır.

Bütçeler karıştırılmaz: ``cp_sat`` → ``budget_kind=seconds`` (``time_limit``); ``classical_heuristic`` →
``steps`` (yeniden başlatma × yineleme; saniye alanı ``NOT_APPLICABLE``); ``exact_reference`` → ``none``.
Ebeveyn tarafındaki ``bütçe + pay`` süresi yalnız süreç koruma zaman aşımıdır, çözücü bütçesi değildir.

Üretim çözücülerini, H4.2 protokolünü ve ``experiments/m3``'ü DEĞİŞTİRMEZ. Sonuçlar yalnız ölçülen
sentetik örnekler için geçerlidir.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver import p5_benchmark as pb
from qit_solver.p5_benchmark import (
    BUDGET_KIND_NONE, BUDGET_KIND_SECONDS, BUDGET_KIND_STEPS, CSV_COLUMNS_S2, ERROR_INPUT_REJECTED,
    ERROR_NONE, ERROR_SOLVER_ERROR, ERROR_VALIDATION_MISMATCH, NOT_APPLICABLE, NOT_MEASURED,
    NOT_SUPPORTED, PROBLEM_FAMILY_RESOURCE_ALLOCATION, SCHEMA_VERSION_S2, RunRecordS2,
    run_isolated, to_s2_record,
)

SOLVER_CP_SAT = pb.SOLVER_CP_SAT
SOLVER_EXACT = pb.SOLVER_EXACT
SOLVER_HEURISTIC = pb.SOLVER_HEURISTIC
RA_SOLVERS: Tuple[str, ...] = (SOLVER_CP_SAT, SOLVER_HEURISTIC, SOLVER_EXACT)  # LNS / quantum_local YOK
OBJECTIVE_NAME = "total_cost"

SMOKE_SEEDS: Tuple[int, ...] = (42, 101, 20261104)
SMOKE_REPETITIONS = 2
SMOKE_BUDGET_SECONDS = 0.5
RA_SMOKE_TIER = "small"
# (n_görev, basınç bandı): n=4/LOW 16 değişken (ileride ≤16 qubit uygunluğu); n=6/MED 22–24 değişken.
# n=4 MED/HIGH üretici kalibrasyonu seed'e bağlı başarısız olabildiğinden n=4 için yalnız LOW seçildi.
SMALL_RA_SHAPES: Tuple[Tuple[int, str], ...] = ((4, "LOW"), (6, "MED"))
HEURISTIC_MAX_RESTARTS = 5
HEURISTIC_MAX_ITERATIONS = 500


@dataclass(frozen=True)
class RAInstanceConfig:
    """Üretici tabanlı RA örnek tanımı (``build_record`` ile uyumlu alan adları)."""
    instance_id: str
    scale_tier: str
    num_tasks: int
    pressure_band: str
    seed: int

    @property
    def objective(self) -> str:  # build_record uyumu
        return OBJECTIVE_NAME


def build_small_ra_matrix(seeds: Sequence[int] = SMOKE_SEEDS) -> List[RAInstanceConfig]:
    return [
        RAInstanceConfig(f"ra_small_n{n}_{band.lower()}_s{seed}", RA_SMOKE_TIER, n, band, seed)
        for seed in seeds for (n, band) in SMALL_RA_SHAPES
    ]


# --------------------------------------------------------------------------------------
# Destek denetimi (ebeveyn)
# --------------------------------------------------------------------------------------

def check_ra_solver_support(solver: str, problem: Any) -> Optional[str]:
    """Çözücü örneği desteklemiyorsa gerekçe, destekliyorsa ``None``."""
    if solver not in RA_SOLVERS:
        return f"Bu modülde desteklenmeyen çözücü: {solver} (LNS ve quantum_local S2-b kapsamı dışıdır)."
    if getattr(problem, "problem_type", None) != PROBLEM_FAMILY_RESOURCE_ALLOCATION:
        return f"Problem türü {getattr(problem, 'problem_type', None)!r} kaynak atama değil."
    if solver == SOLVER_EXACT:
        from qit_solver.constants import DEFAULT_EXACT_SEARCH_SPACE_LIMIT
        space = 1
        for t in problem.tasks:
            space *= max(1, len(problem.get_eligible_options(t)))
        if space > DEFAULT_EXACT_SEARCH_SPACE_LIMIT:
            return f"Arama uzayı {space:,} > exact_reference sınırı {DEFAULT_EXACT_SEARCH_SPACE_LIMIT:,}."
    return None


def budget_descriptor(solver: str, budget_seconds: float) -> Tuple[Any, str, str]:
    """(budget_seconds alanı, budget_kind, not) — saniye ve adım bütçelerini ayrı tutar."""
    if solver == SOLVER_CP_SAT:
        return budget_seconds, BUDGET_KIND_SECONDS, f"cp_sat time_limit={budget_seconds}s, num_workers=1"
    if solver == SOLVER_HEURISTIC:
        return (NOT_APPLICABLE, BUDGET_KIND_STEPS,
                f"adım bütçesi: max_restarts={HEURISTIC_MAX_RESTARTS} × max_iterations_per_restart="
                f"{HEURISTIC_MAX_ITERATIONS}; saniye bütçesi yok")
    return NOT_APPLICABLE, BUDGET_KIND_NONE, "kapsamlı enumerasyon; bütçe yok"


def step_budget_detail(solver: str) -> Any:
    """Klasik sezgiselin gerçek adım bütçesi (üst sınır); diğer çözücüler için NOT_APPLICABLE."""
    if solver != SOLVER_HEURISTIC:
        return NOT_APPLICABLE
    return {"max_restarts": HEURISTIC_MAX_RESTARTS, "max_iterations_per_restart": HEURISTIC_MAX_ITERATIONS,
            "max_total_steps": HEURISTIC_MAX_RESTARTS * HEURISTIC_MAX_ITERATIONS}


# --------------------------------------------------------------------------------------
# Alt-süreç (worker)
# --------------------------------------------------------------------------------------

def _read_vm_mb() -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {"VmHWM": None, "VmPeak": None}
    try:
        with open("/proc/self/status", encoding="ascii") as fh:
            for line in fh:
                key = line.split(":", 1)[0]
                if key in out:
                    out[key] = int(line.split()[1]) / 1024.0
    except (OSError, ValueError, IndexError):
        pass
    return out


def _emit(out: Dict[str, Any]) -> None:
    vm = _read_vm_mb()
    out["peak_rss_mb_vmhwm"] = vm["VmHWM"]
    out["peak_vm_mb_vmpeak"] = vm["VmPeak"]
    print(json.dumps(out))


def _worker_main() -> int:
    """stdin'den JSON spec okur (``config``/``problem_dict``, ``solver``, ``budget_seconds``), stdout'a tek satır JSON yazar."""
    spec = json.loads(sys.stdin.read())
    out: Dict[str, Any] = {}
    try:
        from qit_solver.adapter import ClassicalHeuristicAdapter, CPSATSolverAdapter, ExactReferenceAdapter
        from qit_solver.exceptions import InfeasibleAllocationError, ProblemValidationError, SolverExecutionError
        from qit_solver.model import parse_problem_dict
        from qit_solver.scaling_generator import generate_scaling_instance
        from qit_solver.validator import validate_candidate_solution

        cfg = RAInstanceConfig(**spec["config"])
        solver = spec["solver"]
        budget = float(spec["budget_seconds"])
        try:
            raw_problem = spec.get("problem_dict")
            if raw_problem is None:
                raw_problem = generate_scaling_instance(cfg.num_tasks, cfg.pressure_band, cfg.seed, cfg.instance_id)
            problem = parse_problem_dict(raw_problem)
        except (ProblemValidationError, ValueError) as exc:
            out.update(status="VALIDATION_ERROR", error_class=ERROR_INPUT_REJECTED, error_message=str(exc)[:500])
            _emit(out)
            return 0

        t0 = time.perf_counter()
        try:
            if solver == SOLVER_CP_SAT:
                cand = CPSATSolverAdapter().solve(problem, {"time_limit": budget, "random_seed": cfg.seed, "num_workers": 1})
            elif solver == SOLVER_HEURISTIC:
                cand = ClassicalHeuristicAdapter().solve(problem, {
                    "max_restarts": HEURISTIC_MAX_RESTARTS, "max_iterations_per_restart": HEURISTIC_MAX_ITERATIONS})
            elif solver == SOLVER_EXACT:
                cand = ExactReferenceAdapter().solve(problem, {})
            else:
                raise ValueError(f"Bilinmeyen çözücü: {solver}")
        except InfeasibleAllocationError as exc:
            out["solve_seconds"] = time.perf_counter() - t0
            out.update(status="INFEASIBLE", error_class=ERROR_NONE, error_message=str(exc)[:500],
                       optimality_evidence="PROVEN_INFEASIBLE" if solver != SOLVER_HEURISTIC else "NOT_PROVEN")
            _emit(out)
            return 0
        except SolverExecutionError as exc:
            out["solve_seconds"] = time.perf_counter() - t0
            out.update(status="ERROR", error_class=ERROR_SOLVER_ERROR, error_message=str(exc)[:500])
            _emit(out)
            return 0
        out["solve_seconds"] = time.perf_counter() - t0

        meta = getattr(cand, "metadata", None) or {}
        cstatus = cand.solver_status
        if cand.assignment is None or cstatus in ("INFEASIBLE", "TIMEOUT", "UNKNOWN", "INCAPABLE"):
            if cstatus == "INFEASIBLE":
                out.update(status="INFEASIBLE", error_class=ERROR_NONE,
                           optimality_evidence="PROVEN_INFEASIBLE")
            elif cstatus in ("TIMEOUT", "UNKNOWN"):
                out.update(status="TIMEOUT_UNKNOWN", error_class=pb.ERROR_TIMEOUT, optimality_evidence="NOT_PROVEN")
            else:
                out.update(status="ERROR", error_class=ERROR_SOLVER_ERROR)
            out["error_message"] = str(meta.get("error") or cstatus)[:500]
            _emit(out)
            return 0

        report = validate_candidate_solution(problem, cand)
        out["validation_status"] = report.validation_status
        # Amaç: yalnız bağımsız doğrulayıcının yeniden hesapladığı total_cost (çözücü raporuyla çapraz kontrol).
        out["objective"] = report.recalculated_objective
        out["solver_reported_objective"] = cand.solver_reported_objective
        if solver == SOLVER_CP_SAT:
            out["best_bound"] = meta.get("best_objective_bound")
            out["optimality_gap"] = meta.get("optimality_gap")
        status = "FEASIBLE" if solver == SOLVER_HEURISTIC else cstatus  # sezgisel optimalite iddia etmez
        out["status"] = status
        out["error_class"] = ERROR_NONE
        if report.validation_status != "VALID" or report.is_objective_consistent is False:
            out.update(status="VALIDATION_ERROR", error_class=ERROR_VALIDATION_MISMATCH,
                       optimality_evidence="NOT_PROVEN",
                       error_message="; ".join(map(str, report.error_messages))[:500] or "Amaç/uygunluk uyuşmazlığı")
        elif solver == SOLVER_CP_SAT:
            out["optimality_evidence"] = "PROVEN_MODEL_OPTIMUM" if status == "OPTIMAL" else "NOT_PROVEN"
        elif solver == SOLVER_EXACT:
            out["optimality_evidence"] = "EXHAUSTIVE_REFERENCE_OPTIMUM" if status == "OPTIMAL" else "NOT_PROVEN"
        else:
            out["optimality_evidence"] = "NOT_PROVEN"
    except MemoryError as exc:
        out.update(status="ERROR", error_class=pb.ERROR_OOM, error_message=f"MemoryError: {exc}")
    except Exception as exc:
        out.update(status="ERROR", error_class=ERROR_SOLVER_ERROR, error_message=f"{type(exc).__name__}: {exc}"[:500])
    _emit(out)
    return 0


# --------------------------------------------------------------------------------------
# Ebeveyn
# --------------------------------------------------------------------------------------

def _worker_cmd() -> List[str]:
    return [sys.executable, "-m", "qit_solver.p5_ra_benchmark", "--worker"]


def build_ra_record(cfg: Any, solver: str, repetition: int, budget_seconds: float, raw: Dict[str, Any]) -> RunRecordS2:
    """Ham alt-süreç çıktısını p5_s2.v1 kaydına çevirir (S1 sınıflandırma kuralları + RA alanları)."""
    s1 = pb.build_record(cfg, solver, repetition, budget_seconds, raw)
    b_seconds, b_kind, b_note = budget_descriptor(solver, budget_seconds)
    payload = raw.get("payload") or {}
    vm = payload.get("peak_vm_mb_vmpeak")
    notes = [n for n in (s1.notes, b_note, f"seed={cfg.seed}") if n]
    if solver == SOLVER_CP_SAT:
        notes.append(f"cp_sat random_seed={cfg.seed}")
    return to_s2_record(
        s1, problem_family=PROBLEM_FAMILY_RESOURCE_ALLOCATION, budget_kind=b_kind, budget_seconds=b_seconds,
        peak_vm_mb=vm if vm is not None else NOT_MEASURED, qubits=NOT_APPLICABLE, objective_name=OBJECTIVE_NAME,
        budget_detail=step_budget_detail(solver), notes=" | ".join(notes),
    )


def build_ra_unsupported_record(cfg: Any, solver: str, repetition: int, budget_seconds: float, reason: str) -> RunRecordS2:
    s1 = pb.build_unsupported_record(cfg, solver, repetition, budget_seconds, reason)
    b_seconds, b_kind, _ = budget_descriptor(solver, budget_seconds)
    return to_s2_record(s1, problem_family=PROBLEM_FAMILY_RESOURCE_ALLOCATION, budget_kind=b_kind,
                        budget_seconds=b_seconds, objective_name=OBJECTIVE_NAME, qubits=NOT_APPLICABLE,
                        budget_detail=step_budget_detail(solver))


def run_ra_benchmark(
    matrix: Optional[Sequence[RAInstanceConfig]] = None,
    solvers: Sequence[str] = RA_SOLVERS,
    repetitions: int = SMOKE_REPETITIONS,
    budget_seconds: float = SMOKE_BUDGET_SECONDS,
    grace_seconds: float = pb.DEFAULT_GRACE_SECONDS,
    worker_cmd: Optional[Sequence[str]] = None,
    order_seed: int = pb.DEFAULT_ORDER_SEED,
) -> Dict[str, Any]:
    from qit_solver.exceptions import ProblemValidationError
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance

    cfgs = list(matrix) if matrix is not None else build_small_ra_matrix()
    problems: Dict[str, Any] = {}
    for cfg in cfgs:
        try:
            problems[cfg.instance_id] = parse_problem_dict(
                generate_scaling_instance(cfg.num_tasks, cfg.pressure_band, cfg.seed, cfg.instance_id))
        except (ProblemValidationError, ValueError):
            problems[cfg.instance_id] = None  # worker aynı reddi INPUT_REJECTED olarak kaydeder
    plan = pb.build_execution_plan(cfgs, solvers, repetitions, order_seed)
    records: List[RunRecordS2] = []
    t_suite = time.perf_counter()
    for order, (rep, cfg, solver) in enumerate(plan, start=1):
        problem = problems[cfg.instance_id]
        reason = check_ra_solver_support(solver, problem) if problem is not None else None
        if reason is not None:
            rec = build_ra_unsupported_record(cfg, solver, rep, budget_seconds, reason)
        else:
            spec = {"config": asdict(cfg), "solver": solver, "budget_seconds": budget_seconds}
            raw = run_isolated(spec, budget_seconds + grace_seconds, worker_cmd=worker_cmd or _worker_cmd())
            rec = build_ra_record(cfg, solver, rep, budget_seconds, raw)
        rec.execution_order = order
        records.append(rec)
    suite_wall = time.perf_counter() - t_suite
    return {
        "metadata": {
            "schema_version": SCHEMA_VERSION_S2,
            "title": "QIT P5/S2-b: kaynak atama alt-süreç duman benchmark (CP-SAT + klasik)",
            "issue": 166,
            "problem_family": PROBLEM_FAMILY_RESOURCE_ALLOCATION,
            "objective_name": OBJECTIVE_NAME,
            "suite_wall_seconds": round(suite_wall, 3),
            "solvers": list(solvers),
            "repetitions": repetitions,
            "cp_sat_budget_seconds": budget_seconds,
            "order_seed": order_seed,
            "run_order": "SEEDED_SHUFFLE",
            "seeds": sorted({c.seed for c in cfgs}),
            "tiers": sorted({c.scale_tier for c in cfgs}),
            "instances": [asdict(c) for c in cfgs],
            "environment": pb.environment_fingerprint(),
            "small_sample_threshold": pb.SMALL_SAMPLE_THRESHOLD,
            "scope_notes": [
                "Yalnız ölçülen sentetik küçük RA örnekleri için geçerlidir; üretim hazırlığı veya ölçek garantisi iddiası yoktur.",
                "Bütçe türleri ayrıdır: cp_sat saniye (time_limit); classical_heuristic adım (yeniden başlatma × yineleme); exact_reference bütçesiz.",
                "Bellek: çocuğun kendi VmHWM (peak_rss_mb) ve VmPeak (peak_vm_mb, sanal adres); RLIMIT_AS uygulanmadı.",
                "LNS ve quantum_local bu çalışmada ÇALIŞTIRILMADI (sonraki S2 adımları); QPU kullanılmaz.",
                "Amaç alanı bağımsız doğrulayıcının yeniden hesapladığı total_cost'tur; FEASIBLE asla OPTIMAL sayılmaz.",
                "H4.2 hükmü (SUPPORTED / NOT SUPPORTED / INCONCLUSIVE) üretilmez.",
            ],
        },
        "summary": summarize_ra(records),
        "reference_comparison": reference_comparison(records),
        "repeatability": pb.repeatability(records),
        "results": [r.to_dict() for r in records],
    }


# --------------------------------------------------------------------------------------
# Özet, referans karşılaştırması, dışa aktarım
# --------------------------------------------------------------------------------------

def summarize_ra(records: Sequence[RunRecordS2]) -> Dict[str, Any]:
    """S1 özeti + çözücü/katman başına VmPeak istatistiği."""
    base = pb.summarize(records)
    vm: Dict[str, List[float]] = {}
    for r in records:
        if r.status != NOT_SUPPORTED and pb._is_num(r.peak_vm_mb):
            vm.setdefault(f"{r.solver}|{r.scale_tier}", []).append(float(r.peak_vm_mb))
    for g in base["groups"]:
        g["peak_vm_mb"] = pb._stats(vm.get(f"{g['solver']}|{g['scale_tier']}", []))
    return base


def reference_comparison(records: Sequence[RunRecordS2]) -> Dict[str, Any]:
    """Her örnek için kanıtlı referans (exact OPTIMAL, yoksa CP-SAT OPTIMAL) ve çözücü amaç farkı.

    Referans yoksa ``NOT_MEASURED``; fark yalnız doğrulanmış (VALID) sayısal amaçlar için hesaplanır.
    """
    refs: Dict[str, Tuple[float, str]] = {}
    for src, label in ((SOLVER_CP_SAT, "cp_sat_PROVEN_OPTIMAL"), (SOLVER_EXACT, "exact_EXHAUSTIVE_OPTIMAL")):
        for r in records:
            if r.solver == src and r.status == "OPTIMAL" and r.validation_status == "VALID" and pb._is_num(r.objective):
                refs[r.instance_id] = (float(r.objective), label)  # exact, cp_sat'ı geçersiz kılar (daha sonra yazılır)
    rows, mismatches = [], []
    for r in records:
        if r.status == NOT_SUPPORTED:
            continue
        ref = refs.get(r.instance_id)
        if ref is None or not pb._is_num(r.objective) or r.validation_status != "VALID":
            diff: Any = NOT_MEASURED
        else:
            diff = float(r.objective) - ref[0]
        rows.append({"run_id": r.run_id, "solver": r.solver, "reference": ref[1] if ref else NOT_MEASURED,
                     "reference_objective": ref[0] if ref else NOT_MEASURED, "objective": r.objective,
                     "objective_minus_reference": diff})
        if pb._is_num(diff) and r.status == "OPTIMAL" and abs(diff) > 1e-9:
            mismatches.append(r.run_id)  # OPTIMAL iddia eden ama referanstan farklı → ciddi uyarı
    return {"rows": rows, "optimal_claim_mismatches": mismatches}


def export_json(results: Dict[str, Any], path: str | Path) -> None:
    pb.export_json(results, path)


def export_csv(records: Sequence[Dict[str, Any]], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(CSV_COLUMNS_S2), extrasaction="ignore")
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
    env = meta["environment"]
    f = pb._fmt
    lines = [
        f"# {meta['title']}", "",
        f"- Şema: `{meta['schema_version']}` · Issue #{meta['issue']} · problem ailesi `{meta['problem_family']}` · amaç `{meta['objective_name']}`",
        f"- Matris: katmanlar {meta['tiers']}, seed {meta['seeds']}, {len(meta['instances'])} örnek, {meta['repetitions']} tekrar, "
        f"cp_sat bütçesi {meta['cp_sat_budget_seconds']} s, çözücüler {meta['solvers']}",
        f"- Koşu sırası: sabit tohumla (`order_seed={meta['order_seed']}`) karıştırılmış; gerçek sıra `execution_order` sütunundadır",
        f"- Toplam koşu kaydı: {summ['total_runs']} · süre: {meta['suite_wall_seconds']} s",
        f"- Ortam: {env['os']} {env['platform_release']} · Python {env['python_version']} · "
        f"OR-Tools {env['ortools_version']} · {env['cpu_count_logical']} mantıksal CPU", "",
        "## Örneklem uyarısı", "",
        f"Her grupta n < {pb.SMALL_SAMPLE_THRESHOLD}; n < 20 gruplarda **p95 (nearest-rank) maksimuma eşittir**. Bir gruptaki koşular "
        "farklı örnek ve tekrarlardan birleştirilmiştir (bağımsız örneklem değil). Sonuçlar gürültü tabanı, ölçek veya üretim "
        "performansı iddiası taşımaz.", "",
        "## Medyan / p95 (NOT_SUPPORTED hariç)", "",
        "| Çözücü | Katman | Koşu | NOT_SUPPORTED | Durumlar | Hata sınıfları | wall med | wall p95 | solve med | RSS med (MiB) | VmPeak med (MiB) |",
        "|---|---|---:|---:|---|---|---:|---:|---:|---:|---:|",
    ]
    for g in summ["groups"]:
        lines.append(
            f"| {g['solver']} | {g['scale_tier']} | {g['executed_runs']} | {g['not_supported']} | "
            f"{g['status_counts'] or '-'} | {g['error_class_counts'] or '-'} | {f(g['wall_seconds']['median'])} | "
            f"{f(g['wall_seconds']['p95'])} | {f(g['solve_seconds']['median'])} | {f(g['peak_rss_mb']['median'], 1)} | "
            f"{f(g['peak_vm_mb']['median'], 1)} |")
    lines += ["", "## Referansa göre amaç farkı (total_cost)", "",
              f"- Referans: örnek başına kanıtlı OPTIMAL (exact_reference, yoksa CP-SAT). Satır sayısı: {len(ref['rows'])}.",
              f"- OPTIMAL iddia eden ama referanstan farklı koşu: **{len(ref['optimal_claim_mismatches'])}**"]
    for rid in ref["optimal_claim_mismatches"]:
        lines.append(f"  - `{rid}`")
    gaps: Dict[str, List[float]] = {}
    for row in ref["rows"]:
        if pb._is_num(row["objective_minus_reference"]):
            gaps.setdefault(row["solver"], []).append(row["objective_minus_reference"])
    for s, vals in sorted(gaps.items()):
        lines.append(f"- `{s}`: n={len(vals)}, sıfır fark={sum(1 for v in vals if abs(v) < 1e-9)}, azami fark={max(vals):.3f}")
    lines += ["", "## Tekrarlanabilirlik (durum + amaç, süre hariç)", "",
              f"- Karşılaştırılan çift: {rep['pairs_compared']}; özdeş: {rep['identical_status_and_objective']}; farklı: {len(rep['differing'])}"]
    for d in rep["differing"]:
        lines.append(f"  - `{d['instance_id']}` / `{d['solver']}`: {d['observed']}")
    lines += ["", "## Ölçüm kapsamı ve sınırlar", ""] + [f"- {n}" for n in meta["scope_notes"]]
    lines += ["", "- `wall_seconds` alt-süreç başlatma + içe aktarmayı içerir; yalnız çözücü süresi için `solve_seconds` bakın.",
              "- `NOT_MEASURED`: kanal ölçülemedi (tahmin edilmez). `NOT_APPLICABLE`: alan o çözücü için anlamsız (örn. sezgisel için saniye bütçesi). "
              "`NOT_SUPPORTED`: örnek desteklenmiyor, çalıştırılmadı."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--worker" in sys.argv:
        sys.exit(_worker_main())
    print("Kullanım: scripts/run_p5_s2b_ra_benchmark.py (worker modu iç kullanım içindir: --worker)", file=sys.stderr)
    sys.exit(2)
