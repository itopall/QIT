"""P5/S4-b: Zayıf ortak başlangıç çözümü, LNS izleme, cost_at_wall ve pilot doğrulama (Issue #166).

S4-a protokolünü temel alır (CP-SAT / adaptive_lns_matched / lns_qaoa).
- Deterministik, sonuçlardan bağımsız ve geçerli zayıf ortak başlangıç çözümü (all_drop) sağlar.
- İki LNS koluna aynı atama, aynı başlangıç maliyeti ve başlangıç SHA-256 digest'i verir.
- Komşuluk dizisi ortak önekte eşleşir; adım bazında süre, incumbent maliyeti, başlangıç SHA ve komşuluk izi kaydedilir.
- Eşit 3 sn (tight) ve 10 sn (standard) duvar saati bütçesi için cost_at_wall hesaplanır; bütçeyi aşan adım dahil edilmez.
- En fazla 2 dakikalık kaynak preflight'ı ve ardından en fazla 5 dakikalık sınırlı pilot çalıştırılır.
- 828 koşuluk ana deney ÇALIŞTIRILMAZ.
- RLIMIT_AS 512 MiB fail-closed, tek worker, thread=1, süreç timeout ve checkpoint/resume korunur.
- Kuantum yolları (lns_qaoa) yerel simülatördür (QPU yok); kuantum avantajı veya üretim hazırlığı iddiası YOKTUR.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ext_benchmark as ext
from qit_solver import p5_ra_benchmark as ra
from qit_solver import p5_s2e_design as d
from qit_solver import p5_s4a_protocol as s4a
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

SCHEMA_VERSION = "p5_s4b.v1"
CHECKPOINT_SCHEMA = "p5_s4b_checkpoint.v1"

SOLVER_CP_SAT = s4a.SOLVER_CP_SAT
SOLVER_LNS_MATCHED = s4a.SOLVER_LNS_MATCHED
SOLVER_LNS_QAOA = s4a.SOLVER_LNS_QAOA
SOLVERS = s4a.SOLVERS

TIERS = s4a.TIERS
WALL_BUDGETS = s4a.WALL_BUDGETS
PRIMARY_CONTRASTS = s4a.PRIMARY_CONTRASTS

RLIMIT_AS_MB = s4a.RLIMIT_AS_MB
PREFLIGHT_WALL_CAP_SECONDS = 110.0   # ≤ 2 dk
PILOT_WALL_CAP_SECONDS = 270.0        # ≤ 4.5 dk (≤ 5 dk sınırı içinde)

SEED_BASE, SEED_STEP = s4a.SEED_BASE, s4a.SEED_STEP
PILOT_SEEDS_PER_TIER = 2  # Sınırlı pilot için katman başına 2 bağımsız seed: seed_0 ve seed_1

# Adım kapağı sınırları (preflight adım sürelerine göre bütçe W=10s'yi kapsayacak şekilde)
S_MAX_QAOA = 25          # adım başına ≈0.25-0.40s -> ~8-10s
S_MAX_MATCHED = 200      # adım başına ≈0.0006s -> ~0.15s

ALLOWED_VERDICTS = s4a.ALLOWED_VERDICTS
NO_ADVANTAGE_NOTE = s4a.NO_ADVANTAGE_NOTE


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def seed_list(n: int = PILOT_SEEDS_PER_TIER) -> List[int]:
    """Deterministik ve sonuçlardan bağımsız seed listesi (el ile seçilmez)."""
    return [SEED_BASE + SEED_STEP * i for i in range(n)]


# --------------------------------------------------------------------------------------
# 1. Zayıf Ortak Başlangıç Çözümü (Weak Common Initial Solution)
# --------------------------------------------------------------------------------------

def construct_weak_initial_solution(
    problem: ResourceAllocationProblem,
    strategy: str = "all_drop",
) -> CandidateAssignment:
    """İki LNS kolunun da iyileştirme yapabileceği, sonuçlardan bağımsız, deterministik ve geçerli zayıf başlangıç çözümü.

    Strateji 'all_drop':
      - Tüm görevleri DROP seçeneğine atar.
      - 0 gerçek kaynak kapasitesi kullanılır (0 <= c_r); DROP seçeneği her zaman uygundur.
      - Bağımsız validatör tarafından VALID olarak doğrulanır.
      - Hiçbir kaynak veya çözücü lehine yanlılık içermez (tarafsızdır).
      - İki LNS koluna da aynı başlangıç atamasını ve aynı başlangıç maliyetini sağlar.
      - LNS alt-çözücülerine (hem CP-SAT hem QAOA) geçerli görevleri gerçek kaynaklara aktararak
        büyük iyileştirme yapma alanı bırakır.
    """
    if strategy == "all_drop":
        assignment = {t: problem.drop_option for t in problem.tasks}
    elif strategy == "single_pass_greedy":
        from qit_solver.classical_heuristic import _construct_greedy_solution
        assignment = _construct_greedy_solution(problem, sorted(problem.tasks))
    else:
        raise ValueError(f"Bilinmeyen zayıf başlangıç stratejisi: {strategy}")

    cost = sum(problem.get_cost(t, assignment[t]) for t in problem.tasks)
    cand = CandidateAssignment(
        assignment=assignment,
        solver_reported_objective=cost,
        solver_id=f"weak_initial_{strategy}",
        solver_status="FEASIBLE",
        metadata={"strategy": strategy, "deterministic": True, "results_independent": True},
    )
    val = validate_candidate_solution(problem, cand)
    if not val.is_feasible or not val.is_structurally_valid or val.validation_status != "VALID":
        raise ValueError(f"Oluşturulan başlangıç çözümü geçersiz: {val.error_messages}")
    return cand


# --------------------------------------------------------------------------------------
# 2. İzleme, cost_at_wall ve Komşuluk Analizi
# --------------------------------------------------------------------------------------

def cost_at_wall(
    trace: Sequence[Dict[str, Any]],
    initial_objective: float,
    init_wall: float,
    budget: float,
) -> Tuple[float, int, float]:
    """Anytime okuması: Kümülatif süresi ≤ budget olan son adımın incumbent maliyeti.

    Döndürür: (maliyet, tamamlanan_adım_sayısı, kullanılan_duvar_süresi).
    Bütçeyi aşan adımın sonucu KESİNLİKLE dahil edilmez.
    """
    return s4a.cost_at_wall(trace, initial_objective, init_wall, budget)


def prefix_agreement(
    a: Sequence[Sequence[str]],
    b: Sequence[Sequence[str]],
) -> Dict[str, Any]:
    """İki LNS kolunun komşuluk dizisi uyumu: ilk komşuluk eşitliği, ortak önek uzunluğu, eşitlik oranı."""
    return s4a.prefix_agreement(a, b)


# --------------------------------------------------------------------------------------
# 3. Tasarım Belirtimi (Design Specification)
# --------------------------------------------------------------------------------------

def build_pilot_design(seeds_per_tier: int = PILOT_SEEDS_PER_TIER) -> Dict[str, Any]:
    seeds = seed_list(seeds_per_tier)
    n_inst = len(TIERS) * seeds_per_tier
    design = {
        "schema_version": SCHEMA_VERSION,
        "stage": "P5/S4-b",
        "issue": 166,
        "no_claims": NO_ADVANTAGE_NOTE,
        "solvers": list(SOLVERS),
        "tiers": [dict(t) for t in TIERS],
        "wall_budgets": [dict(b) for b in WALL_BUDGETS],
        "seeds": {
            "rule": f"seed_i = {SEED_BASE} + {SEED_STEP}·i",
            "per_tier": seeds_per_tier,
            "values": seeds,
            "independent_unit": "problem örneği (tier × seed)",
        },
        "counts": {
            "instances": n_inst,
            "pilot_seeds_per_tier": seeds_per_tier,
            "full_experiment_runs": 828,
            "note": "828 koşuluk ana deney bu aşamada ÇALIŞTIRILMAZ; yalnız sınırlı pilot yürütülür.",
        },
        "weak_initial_solution": {
            "strategy": "all_drop",
            "properties": [
                "100% deterministik",
                "sonuçlardan bağımsız (results-independent)",
                "bağımsız validatör ile VALID",
                "tarafsız (çözücü yanlılığı yok)",
                "her iki LNS koluna aynı atama ve maliyet",
                "hem CP-SAT hem QAOA alt-çözücüleri için kanıtlanmış iyileştirme alanı",
            ],
        },
        "matching": {
            "wall_clock": "her yöntem 3s ve 10s duvar bütçesi alır",
            "cost_at_wall": "kümülatif süresi <= W olan son adımın incumbent'ı; aşan adım dahil edilmez",
            "cost_at_wall_accounting": {
                "initial_preparation": "init_wall (başlangıç atama süresi) kümülatif süreye t=init_wall olarak eklenir.",
                "step_durations": "step_wall = solve_time + reintegration_time + selection_time her adımda kümülatif süreye eklenir.",
                "process_startup": "Süreç başlatma (fork/exec, Python import, stdin okuma) t'ye dahil edilmez (CP-SAT time_limit ile eşdeğer).",
                "validation": "Nihai validatör denetimi t'ye dahil edilmez (CP-SAT validation ile eşdeğer).",
                "budget_overshoot": "t + step_wall > budget olduğu anda döngü break ile kesilir; aşan adımın maliyeti ve adımı KESİNLİKLE dahil edilmez."
            },
            "step_caps": {
                "pilot_step_caps": {"lns_qaoa": S_MAX_QAOA, "adaptive_lns_matched": S_MAX_MATCHED},
                "full_experiment_recommended_caps": {"lns_qaoa": S_MAX_QAOA, "adaptive_lns_matched": 5000},
                "audit_finding_step_budget": (
                    "Teknik denetim bulgusu: 200 adımlık pilot kapağı matched LNS kolunun adım süresi (≈0.0006s) nedeniyle "
                    "bütçenin yalnız ~0.16s'sini kullanmasına yol açmış; 3s ve 10s duvar bütçesinin %95-98'i atıl kalmıştır. "
                    "1000 adımda matched LNS maliyeti 1496'dan 391'e inmektedir. Ana deneyde gerçek duvar saati eşleştirmesi "
                    "için S_max >= 5000 veya gerçek zamanlı duvar saati kesintisi kullanılmalıdır."
                ),
            },
            "resources": {
                "worker": 1,
                "threads": 1,
                "sequential": True,
                "rlimit_as_mb": RLIMIT_AS_MB,
                "fail_closed": True,
                "isolation": "her koşu ayrı alt-süreç",
                "process_timeout": "min(3·W, 120 s)",
            },
        },
        "statistical_limitations": {
            "sample_size": "Pilot n=6 örnek (3 katman x 2 seed) bir fizibilite çalışmasıdır; hipotez testi için istatistiksel güce sahip değildir.",
            "power": "n=2/katman ile asgari saptanabilir standartlaştırılmış etki d > 1.2'dir (yetersiz güç).",
            "confirmatory_rule": "Çıkarımsal testler ve Holm/BH çoklu test düzeltmeleri ancak tam 120 örnekli ana deneyde (katman başına n=40) geçerlidir.",
        },
        "stopping_rules": {
            "preflight_cap_seconds": PREFLIGHT_WALL_CAP_SECONDS,
            "pilot_cap_seconds": PILOT_WALL_CAP_SECONDS,
            "abort_condition": "RLIMIT_UNAPPLIED veya OOM oranı > %5 veya iyileşme yokluğu → BLOCKED",
        },
        "statistics": {
            "contrasts": [list(c) for c in PRIMARY_CONTRASTS],
            "verdicts": list(ALLOWED_VERDICTS),
            "forbidden_verdicts": ["quantum advantage", "quantum supremacy", "production ready"],
        },
    }
    design["design_sha256"] = _sha({k: v for k, v in design.items() if k != "design_sha256"})
    return design


# --------------------------------------------------------------------------------------
# 4. Alt-Süreç İzolasyonu ve İşçi Yürütme (Child Subprocess Worker)
# --------------------------------------------------------------------------------------

def _child_cmd() -> List[str]:
    return [sys.executable, "-m", "qit_solver.p5_s4b_pilot", "--child"]


def _child_main() -> int:
    """stdin: JSON spec → stdout: tek satır JSON. RLIMIT_AS fail-closed uygulanır."""
    spec = json.loads(sys.stdin.read())
    out: Dict[str, Any] = {}
    err = ext._apply_rlimit(spec.get("rlimit_as_mb", RLIMIT_AS_MB))
    if err:
        out.update(status="ERROR", error_class=ext.ERROR_RLIMIT_UNAPPLIED, error_message=err[:300])
        ra._emit(out)
        return 0
    out["rlimit_applied_mb"] = spec.get("rlimit_as_mb", RLIMIT_AS_MB)
    try:
        _execute_child_task(spec, out)
    except MemoryError as exc:
        out.update(status="ERROR", error_class=pb.ERROR_OOM, error_message=f"MemoryError: {exc}"[:300])
    except Exception as exc:  # noqa: BLE001 - alt-süreç çıktısı olarak yakalanır
        out.update(status="ERROR", error_class=ext.ERROR_SOLVER_ERROR, error_message=f"{type(exc).__name__}: {exc}"[:300])
    out["vm"] = ra._read_vm_mb()
    ra._emit(out)
    return 0


def _execute_child_task(spec: Dict[str, Any], out: Dict[str, Any]) -> None:
    from qit_solver.adapter import CPSATSolverAdapter
    from qit_solver.decomposition import run_adaptive_decomposition_harness, run_decomposition_harness

    solver = spec["solver"]
    n, band, seed = int(spec["n"]), spec["band"], int(spec["seed"])
    strategy = spec.get("weak_init_strategy", "all_drop")

    t0 = time.perf_counter()
    problem_dict = generate_scaling_instance(n, band, seed, f"s4b_{n}_{band}_{seed}")
    problem = parse_problem_dict(problem_dict)
    out["generation_seconds"] = time.perf_counter() - t0

    # Zayıf ortak başlangıç çözümü oluşturma ve doğrulama
    t0 = time.perf_counter()
    init_cand = construct_weak_initial_solution(problem, strategy=strategy)
    init_wall = time.perf_counter() - t0
    out["init_wall"] = init_wall
    out["initial_objective"] = init_cand.solver_reported_objective
    out["initial_assignment_sha256"] = _sha(dict(init_cand.assignment))

    if solver == SOLVER_CP_SAT:
        wall_budget = float(spec.get("wall_budget", 3.0))
        t0 = time.perf_counter()
        cand = CPSATSolverAdapter().solve(
            problem,
            {"time_limit": wall_budget, "random_seed": seed, "num_workers": 1},
        )
        out["solve_seconds"] = time.perf_counter() - t0
        meta = cand.metadata or {}
        out.update(
            status=cand.solver_status,
            best_bound=meta.get("best_objective_bound"),
            optimality_gap=meta.get("optimality_gap"),
        )
        if cand.assignment:
            rep = validate_candidate_solution(problem, cand)
            out.update(validation_status=rep.validation_status, objective=rep.recalculated_objective)
        return

    # LNS Kolları: adaptive_lns_matched veya lns_qaoa
    steps = int(spec.get("steps", S_MAX_MATCHED if solver == SOLVER_LNS_MATCHED else S_MAX_QAOA))
    t0 = time.perf_counter()
    if solver == SOLVER_LNS_MATCHED:
        res = run_adaptive_decomposition_harness(
            problem,
            dict(init_cand.assignment),
            mode="fixed_k4",
            base_policy=ext.LNS_MATCHED_POLICY,
            budget=steps,
            seed=seed,
            solver_type="cp_sat",
            solver_config={"time_limit": ext.LNS_SUBSOLVER_TIME_LIMIT, "num_workers": 1, "seed": seed},
        )
    else:  # SOLVER_LNS_QAOA
        res = run_decomposition_harness(
            problem,
            dict(init_cand.assignment),
            solver_type="qaoa",
            policy=ext.LNS_QAOA_POLICY,
            budget=steps,
            seed=seed,
            solver_config={"seed": seed},
        )
    out["solve_seconds"] = time.perf_counter() - t0

    cand = CandidateAssignment(
        assignment=dict(res.final_assignment),
        solver_reported_objective=res.final_objective,
        solver_id=solver,
        solver_status="FEASIBLE",
        metadata={},
    )
    rep = validate_candidate_solution(problem, cand)

    trace = [
        {
            "step_index": s.step_index,
            "selected_tasks": list(s.selected_tasks),
            "step_wall": s.solve_time_seconds + s.reintegration_time_seconds + s.selection_time_seconds,
            "objective_before": s.full_cost_before,
            "objective_after": s.full_cost_after,
            "accepted": s.accepted,
            "rejection_reason": s.rejection_reason,
        }
        for s in res.steps
    ]

    out.update(
        status="FEASIBLE",
        validation_status=rep.validation_status,
        objective=rep.recalculated_objective,
        steps_executed=len(res.steps),
        improved_steps=sum(1 for s in res.steps if s.accepted),
        trace=trace,
        neighborhood_trace_sha256=_sha([s["selected_tasks"] for s in trace]),
    )

    # 3s ve 10s için anytime cost_at_wall hesaplamaları
    cost_3s, steps_3s, time_3s = cost_at_wall(trace, res.initial_objective, init_wall, 3.0)
    cost_10s, steps_10s, time_10s = cost_at_wall(trace, res.initial_objective, init_wall, 10.0)
    out["cost_at_wall_3s"] = {"cost": cost_3s, "steps": steps_3s, "used_time": time_3s}
    out["cost_at_wall_10s"] = {"cost": cost_10s, "steps": steps_10s, "used_time": time_10s}


def run_isolated_task(spec: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    spec = dict(spec, rlimit_as_mb=RLIMIT_AS_MB)
    raw = pb.run_isolated(spec, timeout, worker_cmd=_child_cmd(), env_overrides=ext.THREAD_ENV)
    pay = raw.get("payload") or {}
    pay.update(
        proc_wall=raw["wall"],
        timed_out=raw["timed_out"],
        exit_code=raw["exit_code"],
        max_rss_mb=raw["max_rss_mb"],
    )
    return pay


# --------------------------------------------------------------------------------------
# 5. CheckpointStore (Kesinti Koruması ve Resume)
# --------------------------------------------------------------------------------------

class CheckpointStore:
    """JSONL tabanlı, tekil koşu anahtarı (run_id) ve dosya kilidi ile korunan checkpoint deposu."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._completed: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    run_id = rec.get("run_id")
                    if run_id:
                        self._completed[run_id] = rec
                except json.JSONDecodeError:
                    continue

    def is_completed(self, run_id: str) -> bool:
        return run_id in self._completed

    def get(self, run_id: str) -> Optional[Dict[str, Any]]:
        return self._completed.get(run_id)

    def append(self, record: Dict[str, Any]) -> None:
        run_id = record["run_id"]
        record_copy = dict(record)
        record_copy["record_sha256"] = _sha({k: v for k, v in record_copy.items() if k != "record_sha256"})
        line = json.dumps(record_copy, sort_keys=True, ensure_ascii=False) + "\n"

        with open(self.path, "a", encoding="utf-8") as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        self._completed[run_id] = record_copy

    @property
    def completed_count(self) -> int:
        return len(self._completed)

    def all_records(self) -> List[Dict[str, Any]]:
        return list(self._completed.values())


# --------------------------------------------------------------------------------------
# 6. Preflight (≤ 2 dk Kaynak ve Başlangıç Zayıflatma Doğrulaması)
# --------------------------------------------------------------------------------------

def run_preflight(wall_cap: float = PREFLIGHT_WALL_CAP_SECONDS) -> Dict[str, Any]:
    """S4-b Preflight:

    1. RLIMIT_AS 512 MiB fail-closed denetimi.
    2. Zayıf ortak başlangıç çözümü (all_drop) doğrulaması:
       - Validatör ile geçerlilik (VALID).
       - İki LNS koluna da AYNI atama ve AYNI başlangıç maliyeti verilmesi.
       - İlk komşuluk eşitliği ve ortak önek uyumu.
       - İKİ LNS KOLUNUN DA İYİLEŞTİRME YAPABİLMESİ (improvement > 0).
    3. anytime cost_at_wall doğrulaması (bütçeyi aşan adımın dahil edilmemesi).
    4. Önek özelliği (S=3 vs S=6 önek doğrulaması).
    5. Uzun eşleştirilmiş LNS (S=100) adım ölçeklenmesi.
    """
    t_start = time.perf_counter()
    seed = seed_list(1)[0]
    probes: List[Dict[str, Any]] = []
    skipped: List[str] = []

    budget_left = lambda: wall_cap - (time.perf_counter() - t_start)  # noqa: E731

    def go(name: str, spec: Dict[str, Any], reserve: float = 0.0) -> Optional[Dict[str, Any]]:
        if budget_left() < reserve + 5.0:
            skipped.append(name)
            return None
        res = run_isolated_task(spec, timeout=min(60.0, max(5.0, budget_left() - reserve)))
        res["probe"] = name
        probes.append(res)
        return res

    base = {"seed": seed, "weak_init_strategy": "all_drop"}
    for t in TIERS:
        g = dict(base, n=t["n"], band=t["band"])
        go(f"{t['name']}|cp_sat", dict(g, solver=SOLVER_CP_SAT, wall_budget=3.0))
        go(f"{t['name']}|{SOLVER_LNS_MATCHED}", dict(g, solver=SOLVER_LNS_MATCHED, steps=6))
        go(f"{t['name']}|{SOLVER_LNS_QAOA}", dict(g, solver=SOLVER_LNS_QAOA, steps=6))

    hard = TIERS[-1]
    # Önek özelliği probu (QAOA S=3)
    go("prefix|lns_qaoa_S3", dict(base, n=hard["n"], band=hard["band"], solver=SOLVER_LNS_QAOA, steps=3))
    # Uzun matched LNS probu
    go("long|lns_matched_S100", dict(base, n=hard["n"], band=hard["band"], solver=SOLVER_LNS_MATCHED, steps=100))

    elapsed = time.perf_counter() - t_start
    return summarize_preflight(probes, skipped, elapsed, wall_cap)


def summarize_preflight(
    probes: Sequence[Dict[str, Any]],
    skipped: Sequence[str],
    elapsed: float,
    wall_cap: float,
) -> Dict[str, Any]:
    by = {p["probe"]: p for p in probes}
    per_tier: List[Dict[str, Any]] = []
    prefix_ok: Optional[bool] = None

    for t in TIERS:
        cp = by.get(f"{t['name']}|cp_sat")
        lm = by.get(f"{t['name']}|{SOLVER_LNS_MATCHED}")
        lq = by.get(f"{t['name']}|{SOLVER_LNS_QAOA}")
        row: Dict[str, Any] = {"tier": t["name"], "n": t["n"], "band": t["band"]}
        if cp:
            row["cp_sat"] = {
                k: cp.get(k) for k in ("status", "objective", "optimality_gap", "solve_seconds", "generation_seconds")
            }
        for key, p in (("lns_matched", lm), ("lns_qaoa", lq)):
            if p and p.get("trace") is not None:
                sw = [s["step_wall"] for s in p["trace"]]
                row[key] = {
                    "objective": p.get("objective"),
                    "initial_objective": p.get("initial_objective"),
                    "steps": len(sw),
                    "improved_steps": p.get("improved_steps", 0),
                    "cost_improvement": (p["initial_objective"] - p["objective"]) if p.get("initial_objective") and p.get("objective") else 0.0,
                    "step_wall_median": d.percentile(sw, 0.5),
                    "solve_seconds": p.get("solve_seconds"),
                    "init_wall": p.get("init_wall"),
                    "cost_at_wall_3s": p.get("cost_at_wall_3s"),
                    "cost_at_wall_10s": p.get("cost_at_wall_10s"),
                }
            elif p:
                row[key] = {
                    "status": p.get("status"),
                    "error_class": p.get("error_class"),
                    "error_message": p.get("error_message"),
                }
        if lm and lq and lm.get("trace") is not None and lq.get("trace") is not None:
            same_init = lm["initial_assignment_sha256"] == lq["initial_assignment_sha256"]
            same_cost = lm.get("initial_objective") == lq.get("initial_objective")
            row["alignment"] = {
                "same_initial_solution": same_init and same_cost,
                "initial_sha_matched": lm["initial_assignment_sha256"],
                "initial_sha_qaoa": lq["initial_assignment_sha256"],
                **prefix_agreement([s["selected_tasks"] for s in lm["trace"]], [s["selected_tasks"] for s in lq["trace"]]),
            }
        per_tier.append(row)

    s3 = by.get("prefix|lns_qaoa_S3")
    hard_q = by.get(f"{TIERS[-1]['name']}|{SOLVER_LNS_QAOA}")
    if s3 and hard_q and s3.get("trace") is not None and hard_q.get("trace") is not None:
        a = [(s["selected_tasks"], round(s["objective_after"], 9)) for s in s3["trace"]]
        b = [(s["selected_tasks"], round(s["objective_after"], 9)) for s in hard_q["trace"][: len(a)]]
        prefix_ok = a == b

    lg = by.get("long|lns_matched_S100")
    long_row: Optional[Dict[str, Any]] = None
    if lg and lg.get("trace") is not None:
        sw = [x["step_wall"] for x in lg["trace"]]
        objs = [x["objective_after"] for x in lg["trace"]]
        long_row = {
            "steps": len(sw),
            "solve_seconds": lg.get("solve_seconds"),
            "step_wall_median": d.percentile(sw, 0.5),
            "initial_objective": lg.get("initial_objective"),
            "final_objective": lg.get("objective"),
            "improved_steps": sum(1 for a, b in zip([lg.get("initial_objective")] + objs, objs) if b < a),
            "distinct_neighborhoods": len({tuple(sorted(x["selected_tasks"])) for x in lg["trace"]}),
        }

    vm = [p["vm"]["VmPeak"] for p in probes if isinstance(p.get("vm"), dict) and p["vm"].get("VmPeak")]
    errs = [p["probe"] for p in probes if p.get("status") == "ERROR" or p.get("timed_out") or p.get("exit_code") not in (0, None)]
    rl_ok = all(p.get("rlimit_applied_mb") == RLIMIT_AS_MB for p in probes) and bool(probes)

    # İki kolun da iyileştirme yapıp yapmadığı
    both_lns_improved_all_tiers = all(
        (t.get("lns_matched", {}).get("cost_improvement", 0) > 0) and
        (t.get("lns_qaoa", {}).get("cost_improvement", 0) > 0)
        for t in per_tier
    )

    same_init_all_tiers = all(t.get("alignment", {}).get("same_initial_solution") for t in per_tier)

    return {
        "schema_version": SCHEMA_VERSION,
        "rlimit_as_mb": RLIMIT_AS_MB,
        "rlimit_verified_all_probes": rl_ok,
        "probes_run": len(probes),
        "probes_skipped_for_wall_cap": list(skipped),
        "probe_errors": errs,
        "elapsed_seconds": elapsed,
        "wall_cap_seconds": wall_cap,
        "within_cap": elapsed <= wall_cap,
        "vmpeak_max_mib": max(vm) if vm else None,
        "vmpeak_headroom_mib": (RLIMIT_AS_MB - max(vm)) if vm else None,
        "tiers": per_tier,
        "prefix_property_holds": prefix_ok,
        "both_lns_improved_all_tiers": both_lns_improved_all_tiers,
        "same_initial_solution_all_tiers": same_init_all_tiers,
        "matched_long_run": long_row,
        "probes": [{k: v for k, v in p.items() if k not in ("trace",)} for p in probes],
    }


# --------------------------------------------------------------------------------------
# 7. Sınırlı Pilot (≤ 5 dk Kesinti-Korumalı Pilot Koşusu)
# --------------------------------------------------------------------------------------

def run_pilot(
    checkpoint_path: Path | str,
    seeds_per_tier: int = PILOT_SEEDS_PER_TIER,
    wall_cap: float = PILOT_WALL_CAP_SECONDS,
) -> Dict[str, Any]:
    """Sınırlı pilot deneyi:

    - 3 katman (n=60, 100, 120) × 2 tohum (seed_0, seed_1) = 6 örnek.
    - 3 çözücü kolu (cp_sat, adaptive_lns_matched, lns_qaoa).
    - CP-SAT 3s ve 10s duvar bütçeleri için çalıştırılır.
    - LNS kolları S_max ile tek koşuda koşturulur, 3s ve 10s sonuçları anytime cost_at_wall ile okunur.
    - Kesinti korumalı CheckpointStore ile resume edilebilir.
    - Süre tavanı: PILOT_WALL_CAP_SECONDS (≤ 5 dk).
    """
    t_start = time.perf_counter()
    store = CheckpointStore(checkpoint_path)
    seeds = seed_list(seeds_per_tier)
    budget_left = lambda: wall_cap - (time.perf_counter() - t_start)  # noqa: E731

    for t in TIERS:
        for s in seeds:
            inst_id = f"{t['name']}_s{s}"
            base_spec = {"n": t["n"], "band": t["band"], "seed": s, "weak_init_strategy": "all_drop"}

            # 1. CP-SAT koşuları (3s ve 10s)
            for b in WALL_BUDGETS:
                run_id = f"{inst_id}|cp_sat|{b['name']}"
                if not store.is_completed(run_id):
                    if budget_left() < b["seconds"] + 5.0:
                        break
                    spec = dict(base_spec, solver=SOLVER_CP_SAT, wall_budget=b["seconds"])
                    res = run_isolated_task(spec, timeout=min(60.0, max(10.0, 3.0 * b["seconds"])))
                    res["run_id"] = run_id
                    res["instance_id"] = inst_id
                    res["tier"] = t["name"]
                    res["solver"] = SOLVER_CP_SAT
                    res["budget"] = b["name"]
                    res["budget_seconds"] = b["seconds"]
                    store.append(res)

            # 2. LNS Matched koşusu (S_max=200)
            run_id_lm = f"{inst_id}|{SOLVER_LNS_MATCHED}"
            if not store.is_completed(run_id_lm):
                if budget_left() < 10.0:
                    break
                spec = dict(base_spec, solver=SOLVER_LNS_MATCHED, steps=S_MAX_MATCHED)
                res = run_isolated_task(spec, timeout=30.0)
                res["run_id"] = run_id_lm
                res["instance_id"] = inst_id
                res["tier"] = t["name"]
                res["solver"] = SOLVER_LNS_MATCHED
                store.append(res)

            # 3. LNS QAOA koşusu (S_max=25)
            run_id_lq = f"{inst_id}|{SOLVER_LNS_QAOA}"
            if not store.is_completed(run_id_lq):
                if budget_left() < 20.0:
                    break
                spec = dict(base_spec, solver=SOLVER_LNS_QAOA, steps=S_MAX_QAOA)
                res = run_isolated_task(spec, timeout=45.0)
                res["run_id"] = run_id_lq
                res["instance_id"] = inst_id
                res["tier"] = t["name"]
                res["solver"] = SOLVER_LNS_QAOA
                store.append(res)

    elapsed = time.perf_counter() - t_start
    return summarize_pilot(store.all_records(), elapsed, wall_cap)


def summarize_pilot(
    records: Sequence[Dict[str, Any]],
    elapsed: float,
    wall_cap: float,
) -> Dict[str, Any]:
    by_inst: Dict[str, Dict[str, Any]] = {}
    for r in records:
        inst = r.get("instance_id")
        if not inst:
            continue
        g = by_inst.setdefault(inst, {"tier": r["tier"], "seed": r.get("seed")})
        solv = r["solver"]
        if solv == SOLVER_CP_SAT:
            b = r.get("budget", "standard")
            g[f"cp_sat_{b}"] = r
        else:
            g[solv] = r

    instance_summaries: List[Dict[str, Any]] = []
    success_counts: Dict[str, int] = {s: 0 for s in SOLVERS}
    total_evals: Dict[str, int] = {s: 0 for s in SOLVERS}
    cost_improvements: Dict[str, List[float]] = {s: [] for s in (SOLVER_LNS_MATCHED, SOLVER_LNS_QAOA)}

    alignment_ok_count = 0
    total_lns_pairs = 0

    for inst_id, d_inst in sorted(by_inst.items()):
        lm = d_inst.get(SOLVER_LNS_MATCHED)
        lq = d_inst.get(SOLVER_LNS_QAOA)
        cp_tight = d_inst.get("cp_sat_tight")
        cp_std = d_inst.get("cp_sat_standard")

        summary_row: Dict[str, Any] = {"instance_id": inst_id, "tier": d_inst["tier"]}

        for s_key, s_obj, solv_name in (
            ("cp_sat_tight", cp_tight, SOLVER_CP_SAT),
            ("cp_sat_standard", cp_std, SOLVER_CP_SAT),
            ("lns_matched", lm, SOLVER_LNS_MATCHED),
            ("lns_qaoa", lq, SOLVER_LNS_QAOA),
        ):
            if s_obj:
                total_evals[solv_name] += 1
                ok = s_obj.get("status") in d.SUCCESS_STATUSES and s_obj.get("validation_status") == "VALID"
                if ok:
                    success_counts[solv_name] += 1
                summary_row[s_key] = {
                    "status": s_obj.get("status"),
                    "objective": s_obj.get("objective"),
                    "solve_seconds": s_obj.get("solve_seconds"),
                    "proc_wall": s_obj.get("proc_wall"),
                }
                if solv_name in cost_improvements and s_obj.get("initial_objective") and s_obj.get("objective"):
                    c_init = s_obj["initial_objective"]
                    c_final = s_obj["objective"]
                    rel_imp = (c_init - c_final) / c_init
                    cost_improvements[solv_name].append(rel_imp)
                    summary_row[s_key]["initial_objective"] = c_init
                    summary_row[s_key]["cost_improvement"] = rel_imp
                    summary_row[s_key]["cost_at_wall_3s"] = s_obj.get("cost_at_wall_3s")
                    summary_row[s_key]["cost_at_wall_10s"] = s_obj.get("cost_at_wall_10s")

        if lm and lq:
            total_lns_pairs += 1
            same_init = (
                lm.get("initial_assignment_sha256") == lq.get("initial_assignment_sha256") and
                lm.get("initial_objective") == lq.get("initial_objective")
            )
            agr = prefix_agreement(
                [s["selected_tasks"] for s in lm.get("trace", [])],
                [s["selected_tasks"] for s in lq.get("trace", [])],
            )
            if same_init and agr.get("first_equal"):
                alignment_ok_count += 1
            summary_row["alignment"] = {
                "same_initial_solution": same_init,
                "first_neighborhood_equal": agr.get("first_equal"),
                "common_prefix": agr.get("common_prefix"),
            }

        instance_summaries.append(summary_row)

    vm_peaks = [r["vm"]["VmPeak"] for r in records if isinstance(r.get("vm"), dict) and r["vm"].get("VmPeak")]
    max_rss = [r["max_rss_mb"] for r in records if r.get("max_rss_mb") is not None]

    success_rates = {
        s: {
            "success_count": success_counts[s],
            "total_count": total_evals[s],
            "rate": (success_counts[s] / total_evals[s]) if total_evals[s] else 0.0,
            "wilson_ci": s4a.wilson_ci(success_counts[s], total_evals[s]),
        }
        for s in SOLVERS
    }

    improvement_summary = {
        s: {
            "median": d.percentile(vals, 0.5),
            "iqr": (d.percentile(vals, 0.75) - d.percentile(vals, 0.25)) if len(vals) >= 2 else 0.0,
            "all": vals,
        }
        for s, vals in cost_improvements.items()
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "total_records": len(records),
        "instances_evaluated": len(by_inst),
        "elapsed_seconds": elapsed,
        "wall_cap_seconds": wall_cap,
        "within_cap": elapsed <= wall_cap,
        "success_rates": success_rates,
        "cost_improvements": improvement_summary,
        "alignment_summary": {
            "total_lns_pairs": total_lns_pairs,
            "alignment_ok_count": alignment_ok_count,
            "all_aligned": (alignment_ok_count == total_lns_pairs and total_lns_pairs > 0),
        },
        "memory": {
            "rlimit_as_mb": RLIMIT_AS_MB,
            "vmpeak_max_mib": max(vm_peaks) if vm_peaks else None,
            "vmpeak_headroom_mib": (RLIMIT_AS_MB - max(vm_peaks)) if vm_peaks else None,
            "max_rss_mb_max": max(max_rss) if max_rss else None,
        },
        "instance_summaries": instance_summaries,
    }


# --------------------------------------------------------------------------------------
# 8. Karar Mantığı (Decision Gate)
# --------------------------------------------------------------------------------------

def decide_pilot(
    *,
    preflight: Dict[str, Any],
    pilot: Dict[str, Any],
    design: Dict[str, Any],
) -> Dict[str, Any]:
    """S4-b pilot karar kapısı (READY / BLOCKED).

    Başlangıç zayıflatma yöntemi geçerli ve tarafsız değilse veya algoritmalar iyileştirme
    yapamıyorsa sonuç BLOCKED raporlanır.
    """
    gates: Dict[str, bool] = {
        "rlimit_512_verified": bool(preflight.get("rlimit_verified_all_probes")),
        "preflight_within_2min": bool(preflight.get("within_cap")),
        "preflight_no_errors": not preflight.get("probe_errors"),
        "preflight_memory_headroom": (preflight.get("vmpeak_headroom_mib") or 0) >= 64,
        "weak_init_same_all_tiers": bool(preflight.get("same_initial_solution_all_tiers")),
        "both_lns_improved_preflight": bool(preflight.get("both_lns_improved_all_tiers")),
        "prefix_property_holds": preflight.get("prefix_property_holds") is True,
        "pilot_within_5min": bool(pilot.get("within_cap")),
        "pilot_instances_evaluated": pilot.get("instances_evaluated", 0) >= 6,
        "pilot_lns_alignment_holds": bool(pilot.get("alignment_summary", {}).get("all_aligned")),
        "both_lns_improved_pilot": all(
            (pilot.get("cost_improvements", {}).get(s, {}).get("median") or 0) > 0
            for s in (SOLVER_LNS_MATCHED, SOLVER_LNS_QAOA)
        ),
        "no_advantage_verdicts": "ADVANTAGE" not in design.get("statistics", {}).get("verdicts", []),
    }
    blockers = [k for k, v in gates.items() if not v]
    decision = "READY" if not blockers else "BLOCKED"

    return {
        "decision": decision,
        "gates": gates,
        "blockers": blockers,
        "no_advantage_confirmed": True,
        "no_production_readiness_confirmed": True,
    }


def audit_pilot(
    *,
    preflight: Dict[str, Any],
    pilot: Dict[str, Any],
    design: Dict[str, Any],
) -> Dict[str, Any]:
    """S4-b teknik denetim kararı: PASS / WARN / BLOCKED.

    - BLOCKED: Başlangıç yöntemi geçersiz/yanlı ise veya algoritmalar iyileşme yapamadıysa veya kaynak sınırları aşıldıysa.
    - WARN: Güvenlik ve geçerlilik kapıları tam geçti; ancak ana deney öncesi giderilmesi gereken asimetri veya kısıtlar var.
    - PASS: Kusursuz doğrulama ve ana deney için tam eşitlik sağlandı.
    """
    dec = decide_pilot(preflight=preflight, pilot=pilot, design=design)
    if dec["decision"] == "BLOCKED":
        return {
            "verdict": "BLOCKED",
            "decision": "BLOCKED",
            "blockers": dec["blockers"],
            "warnings": [],
            "gates": dec["gates"],
            "no_advantage_confirmed": True,
            "no_production_readiness_confirmed": True,
        }

    warnings: List[str] = []

    # 1. Klasik yöntem adım kapağı asimetrisi uyarısı
    matched_caps = design.get("matching", {}).get("step_caps", {}).get("pilot_step_caps", {})
    if matched_caps.get("adaptive_lns_matched", 0) <= 500:
        warnings.append(
            "STEP_BUDGET_ASYMMETRY: adaptive_lns_matched kolu pilotta S_max=200 adım ile sınırlandığından duvar bütçesinin "
            "yalnız ~0.16s'sini kullanabilmiş, 3s ve 10s bütçesinin %95-98'i atıl kalmıştır. 1000 adımda maliyet 1496'dan "
            "391'e indiğinden, ana deneyde gerçek duvar saati eşleştirmesi için S_max >= 5000 önerilir."
        )

    # 2. Pilot örneklem büyüklüğü istatistiksel güç uyarısı
    inst_cnt = pilot.get("instances_evaluated", 0)
    if inst_cnt < 40:
        warnings.append(
            f"PILOT_SAMPLE_UNDERPOWERED: Pilot örneklem büyüklüğü (n={inst_cnt}) fizibilite doğrulaması içindir; "
            "çıkarımsal hipotez testleri ve Holm/BH düzeltmeleri için yeterli istatistiksel güce sahip değildir."
        )

    verdict = "WARN" if warnings else "PASS"

    return {
        "verdict": verdict,
        "decision": "READY",
        "blockers": [],
        "warnings": warnings,
        "gates": dec["gates"],
        "no_advantage_confirmed": True,
        "no_production_readiness_confirmed": True,
    }


if __name__ == "__main__":
    if "--child" in sys.argv:
        raise SystemExit(_child_main())
    raise SystemExit("kullanım: scripts/run_p5_s4b_pilot.py")
