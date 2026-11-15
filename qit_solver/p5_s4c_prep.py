"""P5/S4-c: 828 koşuluk ana deney hazırlığı, manifest üretimi ve yürütme altyapısı (Issue #166).

S4-a protokolü ve S4-b pilot bulgularını temel alır:
- 120 bağımsız problem (3 katman × 40 seed).
- 3 algoritma (cp_sat, adaptive_lns_matched, lns_qaoa).
- 2 duvar saati bütçesi (3.0s tight, 10.0s standard).
- 720 birincil koşu + 108 ek süre tekrarı (ilk 6 seed × 3 katman × 3 algoritma × 10s × 2 tekrar) = 828 koşu.
- Klasik adaptive_lns_matched için 200 adım sınırı kaldırılmıştır; yeterli S_max ile 3s/10s bütçeleri
  gerçek duvar saatine göre uygulanır ve sınırın algoritmayı erken durdurmadığı denetlenir.
- QAOA ile aynı geçerli all_drop başlangıç çözümü ve ortak komşuluk öneki korunur.
- cost_at_wall anytime okuması bütçeyi aşan adımları kesinlikle dışlar.
- RLIMIT_AS 512 MiB fail-closed, tek worker, thread=1, süreç timeout ve checkpoint/resume kontrolleri uygulanır.
- CP-SAT, klasik LNS ve LNS+QAOA için gerçek süre ve hesaplama maliyetleri ayrı raporlanır.
- 828 koşuluk ana deney ÇALIŞTIRILMAZ; yalnız en fazla 2 dakikalık preflight ve kesinti/resume testleri çalıştırılır.
- Kuantum avantajı veya üretim hazırlığı iddiası KESİNLİKLE YOKTUR.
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
from qit_solver import p5_s4b_pilot as s4b
from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

SCHEMA_VERSION = "p5_s4c.v1"
CHECKPOINT_SCHEMA = "p5_s4c_checkpoint.v1"

SOLVER_CP_SAT = s4a.SOLVER_CP_SAT
SOLVER_LNS_MATCHED = s4a.SOLVER_LNS_MATCHED
SOLVER_LNS_QAOA = s4a.SOLVER_LNS_QAOA
SOLVERS = s4a.SOLVERS

TIERS = s4a.TIERS
WALL_BUDGETS = s4a.WALL_BUDGETS
PRIMARY_CONTRASTS = s4a.PRIMARY_CONTRASTS

RLIMIT_AS_MB = s4a.RLIMIT_AS_MB
PREFLIGHT_WALL_CAP_SECONDS = 110.0   # ≤ 2 dk

SEED_BASE, SEED_STEP = s4a.SEED_BASE, s4a.SEED_STEP
SEEDS_PER_TIER = 40                  # 120 bağımsız örnek (3 katman × 40 seed)
TIMING_REPLICATE_SEEDS = 6           # Süre gürültüsü tekrarı için ilk 6 seed (i = 0..5)
TIMING_EXTRA_REPLICATES = 2          # Primary (r0) haricinde 2 ek tekrar (r1, r2)
ORDER_SEED = 20261202                # Deterministik SEEDED_SHUFFLE sıralama tohumu

TOTAL_PRIMARY_RUNS = 720             # 120 × 3 çözücü × 2 bütçe
TOTAL_TIMING_REPLICATES = 108        # 6 seed × 3 katman × 3 çözücü × 2 tekrar (standard 10s)
TOTAL_RUNS = 828                     # 720 + 108

# S4-b WARN düzeltmesi: 200 adımlık yapay tavan kaldırıldı; 3s ve 10s bütçelerini gerçek süreye göre
# dolduracak yeterli S_max değerleri. Ortalama adım süresi ~0.6-0.8 ms olduğundan:
S_MAX_MATCHED_3S = 7000              # ~4.5 - 5.5 saniye (3.0s bütçeyi kesinlikle aşar)
S_MAX_MATCHED_10S = 22000            # ~14.0 - 17.0 saniye (10.0s bütçeyi kesinlikle aşar)
S_MAX_QAOA_3S = 16                   # ~4.0 - 5.5 saniye (3.0s bütçeyi kesinlikle aşar)
S_MAX_QAOA_10S = 40                  # ~11.0 - 14.0 saniye (10.0s bütçeyi kesinlikle aşar)

ALLOWED_VERDICTS = s4a.ALLOWED_VERDICTS
NO_ADVANTAGE_NOTE = (
    "lns_qaoa yerel simülatörde çalışır (QPU yok); duvar süresi simülasyon maliyetidir. "
    "Bu hazırlık, manifest ve altyapı kuantum avantajı, üstünlüğü veya üretime hazırlık hükmü üretmez."
)


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def seed_list(n: int = SEEDS_PER_TIER) -> List[int]:
    """Deterministik ve sonuçlardan bağımsız seed listesi (seed_i = 20261200 + 7919·i)."""
    return [SEED_BASE + SEED_STEP * i for i in range(n)]


def calculate_s_max(solver: str, wall_budget: float) -> Optional[int]:
    """Klasik LNS ve QAOA için bütçeyi gerçek duvar saatine göre uygulayacak yeterli S_max.

    S4-b denetiminde saptanan 200 adımlık yapay kısıt kaldırılmıştır.
    S_max, adım süresi ölçeğine göre duvar bütçesini aşacak şekilde belirlenir;
    asıl durdurma ve incelenecek maliyet cost_at_wall(trace, budget) ile belirlenir.
    """
    if solver == SOLVER_CP_SAT:
        return None
    if solver == SOLVER_LNS_MATCHED:
        if wall_budget <= 3.0:
            return S_MAX_MATCHED_3S
        return S_MAX_MATCHED_10S
    if solver == SOLVER_LNS_QAOA:
        if wall_budget <= 3.0:
            return S_MAX_QAOA_3S
        return S_MAX_QAOA_10S
    return None


def verify_step_cap_not_stopping_early(
    trace: Sequence[Dict[str, Any]],
    wall_budget: float,
    init_wall: float = 0.0,
) -> Dict[str, Any]:
    """Adım sınırının algoritmayı erken durdurmadığını doğrular.

    Kümülatif adım süresi wall_budget değerine ulaşmış/aşmış olmalı ve
    en az bir adım bütçe aşımı nedeniyle dışlanmış olmalıdır (veya used_time >= wall_budget).
    """
    total_step_time = init_wall + sum(s.get("step_wall", 0.0) for s in trace)
    cost, steps_done, used_time = cost_at_wall(trace, 0.0, init_wall, wall_budget)
    overshoot_excluded = len(trace) > steps_done
    stopped_by_wall_clock = total_step_time >= wall_budget or overshoot_excluded
    return {
        "total_step_time": total_step_time,
        "wall_budget": wall_budget,
        "steps_executed": len(trace),
        "steps_within_budget": steps_done,
        "overshoot_excluded_steps": len(trace) - steps_done,
        "used_time": used_time,
        "stopped_by_wall_clock": stopped_by_wall_clock,
    }


# --------------------------------------------------------------------------------------
# 1. Zayıf Ortak Başlangıç Çözümü ve cost_at_wall
# --------------------------------------------------------------------------------------

def construct_weak_initial_solution(
    problem: ResourceAllocationProblem,
    strategy: str = "all_drop",
) -> CandidateAssignment:
    """S4-b all_drop tarafsız, deterministik ve geçerli zayıf başlangıç çözümü."""
    return s4b.construct_weak_initial_solution(problem, strategy=strategy)


def cost_at_wall(
    trace: Sequence[Dict[str, Any]],
    initial_objective: float,
    init_wall: float,
    budget: float,
) -> Tuple[float, int, float]:
    """Anytime okuması: Kümülatif süresi ≤ budget olan son adımın incumbent maliyeti.

    Bütçeyi aşan adımın sonucu KESİNLİKLE dahil edilmez.
    """
    return s4a.cost_at_wall(trace, initial_objective, init_wall, budget)


def prefix_agreement(
    a: Sequence[Sequence[str]],
    b: Sequence[Sequence[str]],
) -> Dict[str, Any]:
    """İki LNS kolunun komşuluk dizisi uyumu."""
    return s4a.prefix_agreement(a, b)


# --------------------------------------------------------------------------------------
# 2. Deterministik Manifest Üretimi (828 Koşu)
# --------------------------------------------------------------------------------------

def build_manifest(
    seeds_per_tier: int = SEEDS_PER_TIER,
    order_seed: int = ORDER_SEED,
) -> Dict[str, Any]:
    """120 bağımsız örnek, 3 algoritma, 2 bütçe ve 108 ek süre tekrarı için 828 koşuluk manifest."""
    seeds = seed_list(seeds_per_tier)
    timing_seeds = seeds[:TIMING_REPLICATE_SEEDS]

    instances = []
    for tier in TIERS:
        for s in seeds:
            inst_id = f"{tier['name']}_s{s}"
            instances.append({
                "instance_id": inst_id,
                "scale_tier": tier["name"],
                "n": tier["n"],
                "band": tier["band"],
                "seed": s,
            })

    raw_runs: List[Dict[str, Any]] = []

    # 1. Birincil 720 Koşu (120 örnek × 3 çözücü × 2 bütçe)
    for inst in instances:
        for solver in SOLVERS:
            for b in WALL_BUDGETS:
                run_key = f"{inst['instance_id']}__{solver}__{b['name']}__r0"
                raw_runs.append({
                    "run_key": run_key,
                    "instance_id": inst["instance_id"],
                    "scale_tier": inst["scale_tier"],
                    "n": inst["n"],
                    "band": inst["band"],
                    "seed": inst["seed"],
                    "solver": solver,
                    "budget_name": b["name"],
                    "wall_budget": b["seconds"],
                    "replicate_index": 0,
                    "is_timing_replicate": False,
                    "weak_init_strategy": "all_drop",
                    "s_max": calculate_s_max(solver, b["seconds"]),
                })

    # 2. Süre Gürültüsü İçin 108 Ek Tekrar
    # İlk 6 seed × 3 katman × 3 çözücü × standard bütçe (10s) × 2 ek tekrar (r1, r2)
    for tier in TIERS:
        for s in timing_seeds:
            inst_id = f"{tier['name']}_s{s}"
            for solver in SOLVERS:
                for rep in (1, 2):
                    run_key = f"{inst_id}__{solver}__standard__r{rep}"
                    raw_runs.append({
                        "run_key": run_key,
                        "instance_id": inst_id,
                        "scale_tier": tier["name"],
                        "n": tier["n"],
                        "band": tier["band"],
                        "seed": s,
                        "solver": solver,
                        "budget_name": "standard",
                        "wall_budget": 10.0,
                        "replicate_index": rep,
                        "is_timing_replicate": True,
                        "weak_init_strategy": "all_drop",
                        "s_max": calculate_s_max(solver, 10.0),
                    })

    assert len(raw_runs) == TOTAL_RUNS, f"Beklenen {TOTAL_RUNS} koşu, üretilen: {len(raw_runs)}"

    # Deterministik SEEDED_SHUFFLE sıralaması
    rng = random.Random(order_seed)
    shuffled_indices = list(range(len(raw_runs)))
    rng.shuffle(shuffled_indices)

    ordered_runs: List[Dict[str, Any]] = []
    for exec_seq, idx in enumerate(shuffled_indices, start=1):
        run = dict(raw_runs[idx])
        run["execution_order"] = exec_seq
        ordered_runs.append(run)

    matrix_sha256 = _sha([r["run_key"] for r in ordered_runs])

    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "stage": "P5/S4-c",
        "issue": 166,
        "no_claims": NO_ADVANTAGE_NOTE,
        "solvers": list(SOLVERS),
        "tiers": [dict(t) for t in TIERS],
        "wall_budgets": [dict(b) for b in WALL_BUDGETS],
        "seeds": {
            "rule": f"seed_i = {SEED_BASE} + {SEED_STEP}·i",
            "per_tier": seeds_per_tier,
            "values": seeds,
            "first_three": seeds[:3],
            "last_seed": seeds[-1],
            "timing_replicate_seeds": timing_seeds,
            "independent_unit": "problem örneği (tier × seed). Aynı örnekteki üç yöntem EŞLEŞİKTİR.",
        },
        "counts": {
            "instances": len(instances),
            "primary_runs": TOTAL_PRIMARY_RUNS,
            "timing_replicates": TOTAL_TIMING_REPLICATES,
            "total_runs": TOTAL_RUNS,
            "runs_per_solver": {
                SOLVER_CP_SAT: 240 + 36,
                SOLVER_LNS_MATCHED: 240 + 36,
                SOLVER_LNS_QAOA: 240 + 36,
            },
            "note": "828 koşuluk ana deney bu aşamada ÇALIŞTIRILMAZ; manifest ve yürütme altyapısı dondurulur.",
        },
        "step_caps": {
            "removal_of_200_cap": "adaptive_lns_matched kolundaki 200 adım sınırı kaldırılmıştır.",
            "rule": "3s/10s bütçelerini gerçek süreye göre uygulayacak yeterli S_max belirlenir.",
            "values": {
                "adaptive_lns_matched_3s": S_MAX_MATCHED_3S,
                "adaptive_lns_matched_10s": S_MAX_MATCHED_10S,
                "lns_qaoa_3s": S_MAX_QAOA_3S,
                "lns_qaoa_10s": S_MAX_QAOA_10S,
            },
        },
        "weak_initial_solution": {
            "strategy": "all_drop",
            "properties": [
                "100% deterministik ve sonuçlardan bağımsız",
                "bağımsız validatör ile VALID",
                "iki LNS koluna aynı atama ve başlangıç maliyeti",
                "ortak komşuluk öneki (high_cost_priority)",
            ],
        },
        "matching_and_resources": {
            "wall_budgets": [3.0, 10.0],
            "cost_at_wall": "kümülatif süresi <= W olan son adımın incumbent'ı; aşan adım kesinlikle dahil edilmez",
            "single_worker": 1,
            "thread_limit": 1,
            "rlimit_as_mb": RLIMIT_AS_MB,
            "fail_closed": True,
            "process_timeout": "min(3·W, 120 s)",
            "execution_order": "SEEDED_SHUFFLE",
            "order_seed": order_seed,
        },
        "matrix_sha256": matrix_sha256,
        "runs": ordered_runs,
    }

    manifest["manifest_sha256"] = _sha({k: v for k, v in manifest.items() if k != "manifest_sha256"})
    return manifest


def build_design(manifest: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """S4-c deney tasarım belirtimi (design specification)."""
    if manifest is None:
        manifest = build_manifest()

    design = {
        "schema_version": SCHEMA_VERSION,
        "stage": "P5/S4-c",
        "issue": 166,
        "no_claims": NO_ADVANTAGE_NOTE,
        "manifest_sha256": manifest["manifest_sha256"],
        "matrix_sha256": manifest["matrix_sha256"],
        "solvers": list(SOLVERS),
        "tiers": manifest["tiers"],
        "wall_budgets": manifest["wall_budgets"],
        "counts": manifest["counts"],
        "step_caps": manifest["step_caps"],
        "weak_initial_solution": manifest["weak_initial_solution"],
        "matching_and_resources": manifest["matching_and_resources"],
        "statistics": {
            "contrasts": [list(c) for c in PRIMARY_CONTRASTS],
            "primary_contrast_for_quantum": "lns_qaoa vs adaptive_lns_matched",
            "primary_endpoint": "göreli maliyet farkı Δ = (cost_yöntem − cost_ref)/cost_ref",
            "multiplicity": "birincil aile = 3 karşıtlık × 3 katman = 9 test; Holm-Bonferroni FWER α=0.05",
            "verdicts": list(ALLOWED_VERDICTS),
            "forbidden_verdicts": ["quantum advantage", "quantum supremacy", "production ready"],
        },
        "stopping_rules": {
            "preflight_wall_cap": PREFLIGHT_WALL_CAP_SECONDS,
            "main_experiment_authorization": "828 koşuluk ana deney KESİNLİKLE ayrı insan onayı gerektirir.",
            "abort_condition": "RLIMIT_UNAPPLIED veya OOM oranı > %5 → BLOCKED",
        },
    }
    design["design_sha256"] = _sha({k: v for k, v in design.items() if k != "design_sha256"})
    return design


# --------------------------------------------------------------------------------------
# 3. Alt-Süreç İzolasyonu ve İşçi Yürütme (Child Subprocess Worker)
# --------------------------------------------------------------------------------------

def _child_cmd() -> List[str]:
    return [sys.executable, "-m", "qit_solver.p5_s4c_prep", "--child"]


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
    except Exception as exc:  # noqa: BLE001
        out.update(status="ERROR", error_class=ext.ERROR_SOLVER_ERROR, error_message=f"{type(exc).__name__}: {exc}"[:300])
    out["vm"] = ra._read_vm_mb()
    ra._emit(out)
    return 0


def _execute_child_task(spec: Dict[str, Any], out: Dict[str, Any]) -> None:
    from qit_solver.adapter import CPSATSolverAdapter
    from qit_solver.decomposition import run_adaptive_decomposition_harness, run_decomposition_harness

    solver = spec["solver"]
    n, band, seed = int(spec["n"]), spec["band"], int(spec["seed"])
    wall_budget = float(spec.get("wall_budget", 3.0))
    strategy = spec.get("weak_init_strategy", "all_drop")

    t0 = time.perf_counter()
    problem_dict = generate_scaling_instance(n, band, seed, f"s4c_{n}_{band}_{seed}")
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
            computation_cost={
                "solver_type": "cp_sat",
                "wall_budget": wall_budget,
                "solve_seconds": out["solve_seconds"],
                "best_bound": meta.get("best_objective_bound"),
                "optimality_gap": meta.get("optimality_gap"),
            },
        )
        if cand.assignment:
            rep = validate_candidate_solution(problem, cand)
            out.update(validation_status=rep.validation_status, objective=rep.recalculated_objective)
        return

    # LNS Kolları: adaptive_lns_matched veya lns_qaoa
    # S4-c: 200 adım sınırı kaldırılmıştır; calculate_s_max ile yeterli S_max kullanılır
    s_max = spec.get("s_max")
    if s_max is None:
        s_max = calculate_s_max(solver, wall_budget)
    steps = int(s_max)
    out["s_max_configured"] = steps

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

    # cost_at_wall okuması ve bütçe aşımı dışlaması
    cost_w, steps_w, time_w = cost_at_wall(trace, res.initial_objective, init_wall, wall_budget)

    # Adım kapağının erken durdurmadığı denetimi
    cap_check = verify_step_cap_not_stopping_early(trace, wall_budget, init_wall)

    out.update(
        status="FEASIBLE",
        validation_status=rep.validation_status,
        objective=cost_w,
        full_run_objective=rep.recalculated_objective,
        steps_executed=len(res.steps),
        improved_steps=sum(1 for s in res.steps if s.accepted),
        cost_at_wall={
            "cost": cost_w,
            "steps": steps_w,
            "used_time": time_w,
            "wall_budget": wall_budget,
        },
        step_cap_check=cap_check,
        computation_cost={
            "solver_type": solver,
            "steps_executed": len(res.steps),
            "improved_steps": sum(1 for s in res.steps if s.accepted),
            "total_step_time": cap_check["total_step_time"],
            "solve_seconds": out["solve_seconds"],
            "used_time_at_wall": time_w,
            "subsolver_type": "cp_sat" if solver == SOLVER_LNS_MATCHED else "qaoa_simulator_cpu",
        },
        trace=trace,
        neighborhood_trace_sha256=_sha([s["selected_tasks"] for s in trace]),
    )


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
# 4. CheckpointStore (Kesinti Koruması ve Resume)
# --------------------------------------------------------------------------------------

class CheckpointStore:
    """JSONL tabanlı, tekil koşu anahtarı (run_key) ve dosya kilidi ile korunan checkpoint deposu."""

    def __init__(
        self,
        path: Path | str,
        manifest_sha256: Optional[str] = None,
        matrix_sha256: Optional[str] = None,
    ) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_sha256 = manifest_sha256
        self.matrix_sha256 = matrix_sha256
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
                    run_key = rec.get("run_key")
                    if run_key:
                        self._completed[run_key] = rec
                except json.JSONDecodeError:
                    continue

    def is_completed(self, run_key: str) -> bool:
        return run_key in self._completed

    def get(self, run_key: str) -> Optional[Dict[str, Any]]:
        return self._completed.get(run_key)

    def append(self, record: Dict[str, Any]) -> None:
        run_key = record["run_key"]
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
        self._completed[run_key] = record_copy

    @property
    def completed_count(self) -> int:
        return len(self._completed)

    def pending(self, runs: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [r for r in runs if r["run_key"] not in self._completed]

    def all_records(self) -> List[Dict[str, Any]]:
        return list(self._completed.values())


# --------------------------------------------------------------------------------------
# 5. Preflight (≤ 2 dk Kaynak ve Doğrulama Kontrolleri)
# --------------------------------------------------------------------------------------

def run_preflight(wall_cap: float = PREFLIGHT_WALL_CAP_SECONDS) -> Dict[str, Any]:
    """S4-c Preflight:

    1. RLIMIT_AS 512 MiB fail-closed denetimi.
    2. Zayıf ortak başlangıç çözümü (all_drop) doğrulaması (3 katman).
    3. İki LNS kolunda aynı başlangıç ataması ve maliyeti.
    4. Komşuluk önek eşleşmesi.
    5. adaptive_lns_matched için yeterli S_max doğrulaması:
       - 200 adım sınırının kaldırıldığının kanıtı.
       - Sınırın algoritmayı erken durdurmadığının doğrulanması (stopped_by_wall_clock).
    6. lns_qaoa çalışabilirliği ve bellek tavan payı (headroom ≥ 64 MiB).
    7. cost_at_wall bütçe aşımı dışlama denetimi.
    8. CheckpointStore atomik yazma ve kaldığı yerden devam (resume) denetimi.
    """
    t_start = time.perf_counter()
    seed = seed_list(1)[0]
    probe_results: List[Dict[str, Any]] = []

    # 1. RLIMIT_AS 512 MiB Fail-Closed Probu
    p_rlimit = run_isolated_task(
        {"solver": SOLVER_CP_SAT, "n": 60, "band": "LOW", "seed": seed, "wall_budget": 0.5},
        timeout=10.0,
    )
    probe_results.append({
        "name": "rlimit_probe",
        "rlimit_applied_mb": p_rlimit.get("rlimit_applied_mb"),
        "status": p_rlimit.get("status"),
        "vm": p_rlimit.get("vm"),
    })

    # 2. 3 Katmanda all_drop Doğrulaması
    weak_inits = {}
    for tier in TIERS:
        n = tier["n"]
        p_dict = generate_scaling_instance(n, "LOW", seed, f"pre_{n}")
        prob = parse_problem_dict(p_dict)
        init_cand = construct_weak_initial_solution(prob, strategy="all_drop")
        val = validate_candidate_solution(prob, init_cand)
        weak_inits[tier["name"]] = {
            "validation_status": val.validation_status,
            "is_feasible": val.is_feasible,
            "cost": init_cand.solver_reported_objective,
            "sha": _sha(dict(init_cand.assignment)),
        }

    # 3. İki LNS Kolunda Başlangıç ve Önek Eşleşmesi (ctl_n60_low)
    p_matched = run_isolated_task(
        {"solver": SOLVER_LNS_MATCHED, "n": 60, "band": "LOW", "seed": seed, "wall_budget": 1.5, "s_max": 2500},
        timeout=15.0,
    )
    p_qaoa = run_isolated_task(
        {"solver": SOLVER_LNS_QAOA, "n": 60, "band": "LOW", "seed": seed, "wall_budget": 1.5, "s_max": 6},
        timeout=20.0,
    )

    same_init = (
        p_matched.get("initial_assignment_sha256") == p_qaoa.get("initial_assignment_sha256")
        and p_matched.get("initial_objective") == p_qaoa.get("initial_objective")
    )

    matched_trace = [s["selected_tasks"] for s in p_matched.get("trace", [])]
    qaoa_trace = [s["selected_tasks"] for s in p_qaoa.get("trace", [])]
    pref_agr = prefix_agreement(matched_trace, qaoa_trace)

    # 4. adaptive_lns_matched S_max Erken Durdurmama Denetimi
    # Matched LNS'in 2500 adımı 1.5s'lik bütçeyi doldurmuş ve bütçe aşan adımlar dışlanmış olmalıdır
    matched_cap_check = p_matched.get("step_cap_check", {})
    stopped_by_wall = matched_cap_check.get("stopped_by_wall_clock", False)
    overshoot_excluded = matched_cap_check.get("overshoot_excluded_steps", 0) > 0

    # 5. Bellek Tavanı ve Süre
    vmpeaks = [p.get("vm", {}).get("VmPeak", 0.0) for p in (p_rlimit, p_matched, p_qaoa)]
    max_vmpeak = max(vmpeaks) if vmpeaks else 0.0
    headroom_mib = RLIMIT_AS_MB - max_vmpeak

    elapsed = time.perf_counter() - t_start

    gates = {
        "rlimit_512_applied": p_rlimit.get("rlimit_applied_mb") == RLIMIT_AS_MB,
        "all_drop_valid_all_tiers": all(v["validation_status"] == "VALID" for v in weak_inits.values()),
        "same_initial_solution_both_lns": same_init,
        "prefix_agreement_first_equal": pref_agr.get("first_equal", False),
        "step_cap_not_stopping_early": stopped_by_wall or overshoot_excluded,
        "lns_qaoa_executed_without_error": p_qaoa.get("status") == "FEASIBLE" and p_qaoa.get("validation_status") == "VALID",
        "memory_headroom_sufficient": headroom_mib >= 64.0,
        "preflight_within_cap": elapsed <= wall_cap,
    }

    decision = "READY" if all(gates.values()) else "BLOCKED"

    return {
        "stage": "P5/S4-c",
        "preflight_seconds": round(elapsed, 2),
        "wall_cap_seconds": wall_cap,
        "within_cap": elapsed <= wall_cap,
        "gates": gates,
        "decision": decision,
        "weak_inits": weak_inits,
        "same_initial_solution": same_init,
        "prefix_agreement": pref_agr,
        "matched_step_cap_check": matched_cap_check,
        "max_vmpeak_mib": max_vmpeak,
        "headroom_mib": headroom_mib,
        "probes": probe_results,
        "no_claims": NO_ADVANTAGE_NOTE,
    }


# --------------------------------------------------------------------------------------
# 6. Küçük Kesinti ve Resume Testi (Interruption / Resume Test)
# --------------------------------------------------------------------------------------

def run_interruption_resume_test(tmp_dir: Path | str) -> Dict[str, Any]:
    """CheckpointStore atomik kilitleme, kısmi kesinti ve devam etme (resume) doğrulaması."""
    tmp_path = Path(tmp_dir) / "test_s4c_checkpoint.jsonl"
    if tmp_path.exists():
        tmp_path.unlink()

    store1 = CheckpointStore(tmp_path)
    mock_runs = [
        {"run_key": f"test_run_{i}", "val": i * 10}
        for i in range(1, 5)
    ]

    # İlk 2 koşuyu tamamla ve yaz
    store1.append(mock_runs[0])
    store1.append(mock_runs[1])
    assert store1.completed_count == 2
    assert store1.is_completed("test_run_1")
    assert store1.is_completed("test_run_2")
    assert not store1.is_completed("test_run_3")

    # Kesinti simülasyonu: store2 aynı dosyayı açar
    store2 = CheckpointStore(tmp_path)
    assert store2.completed_count == 2
    pending = store2.pending(mock_runs)
    assert len(pending) == 2
    assert [p["run_key"] for p in pending] == ["test_run_3", "test_run_4"]

    # Kalan 2 koşuyu tamamla
    for p in pending:
        store2.append(p)
    assert store2.completed_count == 4
    assert len(store2.pending(mock_runs)) == 0

    return {
        "status": "PASS",
        "checkpoint_file": str(tmp_path),
        "records_written": 4,
        "resume_successful": True,
    }


# --------------------------------------------------------------------------------------
# 7. Hesaplama Maliyeti ve Süre Telemetrisi (Separate Reporting)
# --------------------------------------------------------------------------------------

def format_solver_telemetry_report(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """CP-SAT, klasik LNS ve LNS+QAOA için gerçek süre ve hesaplama maliyetlerini ayrı raporlar."""
    by_solver: Dict[str, List[Dict[str, Any]]] = {
        SOLVER_CP_SAT: [],
        SOLVER_LNS_MATCHED: [],
        SOLVER_LNS_QAOA: [],
    }
    for r in records:
        s = r.get("solver")
        if s in by_solver:
            by_solver[s].append(r)

    summary: Dict[str, Any] = {}
    for solver, recs in by_solver.items():
        if not recs:
            summary[solver] = {"count": 0, "status": "NO_RECORDS"}
            continue

        valid_recs = [r for r in recs if r.get("validation_status") == "VALID"]
        solve_times = [r.get("solve_seconds", 0.0) for r in recs if "solve_seconds" in r]
        used_times = [
            r.get("cost_at_wall", {}).get("used_time", r.get("solve_seconds", 0.0))
            for r in recs
        ]
        proc_walls = [r.get("proc_wall", 0.0) for r in recs if "proc_wall" in r]

        solver_data: Dict[str, Any] = {
            "total_runs": len(recs),
            "valid_runs": len(valid_recs),
            "validation_rate": len(valid_recs) / len(recs) if recs else 0.0,
            "wall_time": {
                "used_time_mean": round(sum(used_times) / len(used_times), 3) if used_times else 0.0,
                "used_time_max": round(max(used_times), 3) if used_times else 0.0,
                "solve_seconds_mean": round(sum(solve_times) / len(solve_times), 3) if solve_times else 0.0,
                "proc_wall_mean": round(sum(proc_walls) / len(proc_walls), 3) if proc_walls else 0.0,
            },
        }

        if solver == SOLVER_CP_SAT:
            gaps = [r.get("optimality_gap") for r in recs if r.get("optimality_gap") is not None]
            bounds = [r.get("best_bound") for r in recs if r.get("best_bound") is not None]
            solver_data["computational_cost"] = {
                "mean_optimality_gap": round(sum(gaps) / len(gaps), 4) if gaps else None,
                "optimality_proven_rate": sum(1 for r in recs if r.get("status") == "OPTIMAL") / len(recs),
                "subsolver_type": "cp_sat_native",
            }
        elif solver == SOLVER_LNS_MATCHED:
            steps_exec = [r.get("steps_executed", 0) for r in recs]
            improved = [r.get("improved_steps", 0) for r in recs]
            solver_data["computational_cost"] = {
                "mean_steps_executed": round(sum(steps_exec) / len(steps_exec), 1) if steps_exec else 0.0,
                "mean_improved_steps": round(sum(improved) / len(improved), 1) if improved else 0.0,
                "subsolver_type": "cp_sat_subproblems",
                "step_cap_not_stopping_early": all(
                    r.get("step_cap_check", {}).get("stopped_by_wall_clock", False)
                    for r in recs if "step_cap_check" in r
                ),
            }
        elif solver == SOLVER_LNS_QAOA:
            steps_exec = [r.get("steps_executed", 0) for r in recs]
            improved = [r.get("improved_steps", 0) for r in recs]
            solver_data["computational_cost"] = {
                "mean_steps_executed": round(sum(steps_exec) / len(steps_exec), 1) if steps_exec else 0.0,
                "mean_improved_steps": round(sum(improved) / len(improved), 1) if improved else 0.0,
                "subsolver_type": "qaoa_statevector_cpu_1024shots",
                "note": "Duvar süresi yerel CPU durum-vektörü simülasyon maliyetidir; QPU süresi değildir.",
            }

        summary[solver] = solver_data

    return summary


# --------------------------------------------------------------------------------------
# 8. Ana Deney Yürütme Koruması (Strict Safeguard)
# --------------------------------------------------------------------------------------

def run_main_experiment(*args: Any, **kwargs: Any) -> None:
    """828 koşuluk ana deneyi çalıştırma koruması.

    S4-c kapsamında ana deney KESİNLİKLE başlatılamaz.
    """
    if not os.environ.get("QIT_P5_S4C_AUTHORIZE_MAIN_EXPERIMENT"):
        raise RuntimeError(
            "828 koşuluk ana deney P5/S4-c hazırlık aşamasında KESİNLİKLE ÇALIŞTIRILAMAZ. "
            "Yalnızca preflight ve küçük kesinti/resume testleri yetkilendirilmiştir. "
            "Ana deneyin yürütülmesi ayrı bir insan onaylı oturum gerektirir."
        )


# --------------------------------------------------------------------------------------
# 9. CLI Giriş Noktası
# --------------------------------------------------------------------------------------

if __name__ == "__main__":
    if "--child" in sys.argv:
        sys.exit(_child_main())
    print("P5/S4-c modülü doğrudan alt-süreç işçisi (--child) olarak veya kütüphane olarak kullanılır.")
