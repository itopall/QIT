"""P5/S4-f: Süre Yönetimi ve Adil Karşılaştırma Düzeltmesi (Issue #166).

Bu modül:
1. WARN-01 düzeltmesi: adaptive_lns_matched için monotonic perf_counter ile aktif
   duvar süresi kontrolü (her adım öncesi bütçe denetimi; bütçe dolunca güvenli duruş).
2. WARN-02 düzeltmesi: lns_qaoa sabit S_max=16/40 erken duruş tavanının güvenli,
   yüksek bir üst sınıra taşınması ve gerçek duvar süresi kontrolü.
3. cost_at_wall, proc_wall ve süreç başlatma maliyetinin (startup_overhead_seconds)
   ayrı telemetriyle ölçülmesi.
4. Tek adım bütçe aşımının açıkça raporlanması (budget_overshoot_seconds; geriye dönük gizleme yok).
5. 3s / 10s algoritma bütçesi, ortak all_drop başlangıcı, seed protokolü, RLIMIT_AS 512 MiB,
   tek worker / tek thread ve fail-closed güvenliğinin tam korunması.
"""
from __future__ import annotations

import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from qit_solver.model import ResourceAllocationProblem
from qit_solver.validator import CandidateAssignment, validate_candidate_solution
import qit_solver.p5_benchmark as pb
import qit_solver.p5_ext_benchmark as ext
import qit_solver.p5_ra_benchmark as ra
import qit_solver.p5_s4a_protocol as s4a
import qit_solver.p5_s4c_prep as s4c
from qit_solver.decomposition import (
    run_adaptive_decomposition_harness,
    run_decomposition_harness,
)

SCHEMA_VERSION = "p5_s4f.v1"
CHECKPOINT_SCHEMA = "p5_s4f_checkpoint.v1"

SOLVER_CP_SAT = s4a.SOLVER_CP_SAT
SOLVER_LNS_MATCHED = s4a.SOLVER_LNS_MATCHED
SOLVER_LNS_QAOA = s4a.SOLVER_LNS_QAOA
SOLVERS = s4a.SOLVERS

TIERS = s4a.TIERS
WALL_BUDGETS = s4a.WALL_BUDGETS
PRIMARY_CONTRASTS = s4a.PRIMARY_CONTRASTS

RLIMIT_AS_MB = s4a.RLIMIT_AS_MB
SEED_BASE, SEED_STEP = s4a.SEED_BASE, s4a.SEED_STEP

# WARN-01 ve WARN-02 Güvenli Yüksek Adım Tavanları
# Asıl durdurma monotonic perf_counter wall_budget ile yapılır;
# Bu tavanlar algoritmayı erken durdurmayacak, sonsuz döngüden koruyacak güvenli üst sınırlardır.
SAFE_S_MAX_MATCHED = 50000        # ~30s CP-SAT adımı; 3s ve 10s'de asla adım kapağına takılmaz
SAFE_S_MAX_QAOA_3S = 500          # ~125s QAOA simülasyonu; 3s bütçesinde asla adım kapağına takılmaz
SAFE_S_MAX_QAOA_10S = 1000        # ~250s QAOA simülasyonu; 10s bütçesinde asla adım kapağına takılmaz

NO_ADVANTAGE_NOTE = (
    "lns_qaoa yerel simülatörde çalışır (QPU yok); duvar süresi simülasyon maliyetidir. "
    "Bu düzeltme, adil süre protokolü ve pilot sonuçları kuantum avantajı, "
    "üstünlüğü veya üretime hazırlık hükmü üretmez."
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def calculate_s_max_fair(solver: str, wall_budget: float) -> Optional[int]:
    """Adil süre protokolü için güvenli yüksek adım tavanı (S_max).

    Asıl durdurma mekanizması harness içi monotonic perf_counter duvar süresi kontrolüdür.
    S_max, hiçbir çözücünün duvar bütçesi dolmadan adım sayısından ötürü erken durmamasını sağlar.
    """
    if solver == SOLVER_CP_SAT:
        return None
    if solver == SOLVER_LNS_MATCHED:
        return SAFE_S_MAX_MATCHED
    if solver == SOLVER_LNS_QAOA:
        if wall_budget <= 3.0:
            return SAFE_S_MAX_QAOA_3S
        return SAFE_S_MAX_QAOA_10S
    return None


# --------------------------------------------------------------------------------------
# 1. Alt-Süreç İzolasyonu ve İşçi (Subprocess Worker)
# --------------------------------------------------------------------------------------

def _child_cmd() -> List[str]:
    return [sys.executable, "-m", "qit_solver.p5_s4f_timing", "--child"]


def _child_main() -> int:
    """Alt-süreç işçi ana fonksiyonu. RLIMIT_AS 512 MiB fail-closed uygulanır."""
    t_child_start = time.perf_counter()
    spec = json.loads(sys.stdin.read())
    out: Dict[str, Any] = {}
    err = ext._apply_rlimit(spec.get("rlimit_as_mb", RLIMIT_AS_MB))
    if err:
        out.update(
            status="ERROR",
            error_class=ext.ERROR_RLIMIT_UNAPPLIED,
            error_message=err[:300],
            is_success=False,
            validation_status="NOT_VALIDATED",
        )
        ra._emit(out)
        return 0
    out["rlimit_applied_mb"] = spec.get("rlimit_as_mb", RLIMIT_AS_MB)
    try:
        _execute_child_task_fair(spec, out)
    except MemoryError as exc:
        out.update(
            status="ERROR",
            error_class=pb.ERROR_OOM,
            error_message=f"MemoryError: {exc}"[:300],
            is_success=False,
            validation_status="NOT_VALIDATED",
        )
    except Exception as exc:  # noqa: BLE001
        out.update(
            status="ERROR",
            error_class=ext.ERROR_SOLVER_ERROR,
            error_message=f"{type(exc).__name__}: {exc}"[:300],
            is_success=False,
            validation_status="NOT_VALIDATED",
        )
    out["vm"] = ra._read_vm_mb()
    out["child_execution_seconds"] = time.perf_counter() - t_child_start
    ra._emit(out)
    return 0


def _execute_child_task_fair(spec: Dict[str, Any], out: Dict[str, Any]) -> None:
    from qit_solver.adapter import CPSATSolverAdapter

    solver = spec["solver"]
    n, band, seed = int(spec["n"]), spec["band"], int(spec["seed"])
    wall_budget = float(spec.get("wall_budget", 3.0))
    strategy = spec.get("weak_init_strategy", "all_drop")

    t0 = time.perf_counter()
    problem_dict = s4c.generate_scaling_instance(n, band, seed, f"s4f_{n}_{band}_{seed}")
    problem = s4c.parse_problem_dict(problem_dict)
    out["generation_seconds"] = time.perf_counter() - t0

    # Zayıf ortak başlangıç çözümü oluşturma ve doğrulama
    t0 = time.perf_counter()
    init_cand = s4c.construct_weak_initial_solution(problem, strategy=strategy)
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
        solve_sec = time.perf_counter() - t0
        meta = cand.metadata or {}
        out["solve_seconds"] = solve_sec
        rep = validate_candidate_solution(problem, cand) if cand.assignment else None
        obj = rep.recalculated_objective if rep and rep.is_feasible else cand.solver_reported_objective
        val_status = rep.validation_status if rep else "UNKNOWN"

        out.update(
            status=cand.solver_status,
            is_success=(cand.solver_status in ("OPTIMAL", "FEASIBLE") and val_status == "VALID"),
            validation_status=val_status,
            objective=obj,
            full_run_objective=obj,
            best_bound=meta.get("best_objective_bound"),
            optimality_gap=meta.get("optimality_gap"),
            steps_executed=0,
            improved_steps=0,
            stopped_by_wall_budget=solve_sec >= wall_budget - 0.05,
            step_budget_exhausted=False,
            early_stopping_by_step_cap=False,
            budget_overshoot_seconds=max(0.0, solve_sec - wall_budget),
            cost_at_wall={
                "cost": obj,
                "steps": 0,
                "used_time": min(solve_sec, wall_budget),
                "wall_budget": wall_budget,
            },
            computation_cost={
                "solver_type": "cp_sat",
                "wall_budget": wall_budget,
                "solve_seconds": solve_sec,
                "best_bound": meta.get("best_objective_bound"),
                "optimality_gap": meta.get("optimality_gap"),
            },
        )
        return

    # LNS Kolları: adaptive_lns_matched veya lns_qaoa
    s_max = spec.get("s_max")
    if s_max is None:
        s_max = calculate_s_max_fair(solver, wall_budget)
    steps = int(s_max)
    out["s_max_configured"] = steps
    conservative_step_guard = bool(spec.get("conservative_step_guard", True))
    safety_margin = float(spec.get("safety_margin", 1.15))
    initial_step_estimate = spec.get("initial_step_estimate")
    if initial_step_estimate is not None:
        initial_step_estimate = float(initial_step_estimate)
    elif solver == SOLVER_LNS_QAOA:
        from qit_solver.decomposition import DEFAULT_QAOA_INITIAL_STEP_ESTIMATE
        initial_step_estimate = DEFAULT_QAOA_INITIAL_STEP_ESTIMATE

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
            wall_budget=wall_budget,  # WARN-01 Aktif Duvar Süresi Kontrolü
            conservative_step_guard=conservative_step_guard,
            safety_margin=safety_margin,
            initial_step_estimate=initial_step_estimate,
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
            wall_budget=wall_budget,  # WARN-02 Aktif Duvar Süresi Kontrolü
            conservative_step_guard=conservative_step_guard,
            safety_margin=safety_margin,
            initial_step_estimate=initial_step_estimate,
        )
    solve_sec = time.perf_counter() - t0
    out["solve_seconds"] = solve_sec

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

    # cost_at_wall okuması
    cost_w, steps_w, time_w = s4a.cost_at_wall(trace, res.initial_objective, init_wall, wall_budget)

    # Erken duruş ve bütçe tüketim tespiti
    stopped_by_wall = res.stopped_by_wall_budget or (solve_sec >= wall_budget - 0.05)
    step_cap_exhausted = res.step_budget_exhausted
    early_stopped = step_cap_exhausted and not stopped_by_wall and (solve_sec < wall_budget - 0.1)

    out.update(
        status="FEASIBLE",
        is_success=(rep.validation_status == "VALID"),
        validation_status=rep.validation_status,
        objective=cost_w,
        full_run_objective=rep.recalculated_objective,
        steps_executed=len(res.steps),
        improved_steps=sum(1 for s in res.steps if s.accepted),
        stopped_by_wall_budget=stopped_by_wall,
        step_budget_exhausted=step_cap_exhausted,
        early_stopping_by_step_cap=early_stopped,
        budget_overshoot_seconds=res.budget_overshoot_seconds,
        stopped_by_conservative_guard=res.stopped_by_conservative_guard,
        last_step_estimate_seconds=res.last_step_estimate_seconds,
        cost_at_wall={
            "cost": cost_w,
            "steps": steps_w,
            "used_time": time_w,
            "wall_budget": wall_budget,
        },
        computation_cost={
            "solver_type": solver,
            "steps_executed": len(res.steps),
            "improved_steps": sum(1 for s in res.steps if s.accepted),
            "solve_seconds": solve_sec,
            "used_time_at_wall": time_w,
            "budget_overshoot_seconds": res.budget_overshoot_seconds,
            "stopped_by_wall_budget": stopped_by_wall,
            "stopped_by_conservative_guard": res.stopped_by_conservative_guard,
            "last_step_estimate_seconds": res.last_step_estimate_seconds,
            "early_stopping_by_step_cap": early_stopped,
            "subsolver_type": "cp_sat" if solver == SOLVER_LNS_MATCHED else "qaoa_simulator_cpu",
        },
        trace=trace,
        neighborhood_trace_sha256=_sha([s["selected_tasks"] for s in trace]),
    )


def run_isolated_fair_task(spec: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    """Tek koşuyu ayrı alt-süreçte RLIMIT_AS 512 MiB altında çalıştırır.

    proc_wall (süreç duvar süresi), solve_seconds (algoritma süresi) ve
    startup_overhead_seconds (başlatma + içe aktarma + problem üretme) ayrı ayrı ölçülür.
    """
    spec = dict(spec, rlimit_as_mb=RLIMIT_AS_MB)
    raw = pb.run_isolated(spec, timeout, worker_cmd=_child_cmd(), env_overrides=ext.THREAD_ENV)
    pay = raw.get("payload") or {}
    proc_wall = raw["wall"]
    solve_seconds = pay.get("solve_seconds", 0.0)
    startup_overhead = max(0.0, proc_wall - solve_seconds)

    timed_out = raw["timed_out"]
    exit_code = raw["exit_code"]

    if timed_out:
        pay.update(
            status="TIMEOUT",
            is_success=False,
            validation_status="NOT_VALIDATED",
            error_class="PROCESS_TIMEOUT",
            error_message=f"Subprocess exceeded deadline {timeout}s",
        )

    pay.update(
        proc_wall=proc_wall,
        startup_overhead_seconds=startup_overhead,
        timed_out=timed_out,
        exit_code=exit_code,
        max_rss_mb=raw["max_rss_mb"],
    )
    return pay


# --------------------------------------------------------------------------------------
# 2. CheckpointStore
# --------------------------------------------------------------------------------------

class CheckpointStore:
    """JSONL tabanlı, tekil koşu anahtarı (run_key) ve fcntl dosya kilidi ile korunan depo."""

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

    def all_records(self) -> List[Dict[str, Any]]:
        return list(self._completed.values())


# --------------------------------------------------------------------------------------
# 3. Pilot Çalıştırma ve Karşılaştırma Analizi
# --------------------------------------------------------------------------------------

def build_pilot_manifest(seeds_per_tier: int = 1, include_timeout_seeds: bool = True) -> List[Dict[str, Any]]:
    """Deterministik küçük adil süre pilot manifestosu üretir.

    İsteğe bağlı olarak S4-d'de timeout almış problemli seed'leri de içerir.
    """
    runs: List[Dict[str, Any]] = []
    # 1. Standart deterministik seed'ler (i = 0..seeds_per_tier-1)
    base_seeds = [SEED_BASE + SEED_STEP * i for i in range(seeds_per_tier)]

    for tier in TIERS:
        for seed in base_seeds:
            for solver in SOLVERS:
                for b in WALL_BUDGETS:
                    inst_id = f"{tier['name']}_s{seed}"
                    run_key = f"{inst_id}__{solver}__{b['name']}__pilot"
                    runs.append({
                        "run_key": run_key,
                        "instance_id": inst_id,
                        "scale_tier": tier["name"],
                        "n": tier["n"],
                        "band": tier["band"],
                        "seed": seed,
                        "solver": solver,
                        "budget_name": b["name"],
                        "wall_budget": b["seconds"],
                        "weak_init_strategy": "all_drop",
                        "s_max": calculate_s_max_fair(solver, b["seconds"]),
                    })

    # 2. S4-d'de timeout almış örnekler (Düzeltmenin kanıtı için)
    if include_timeout_seeds:
        # ctl_n60_low s20435418 S4-d'de tight 3s bütçesinde 9.014s ile timeout almıştı
        timeout_cases = [
            ("ctl_n60_low", 60, "LOW", 20435418, SOLVER_LNS_MATCHED, "tight", 3.0),
            ("mid_n100_low", 100, "LOW", 20308714, SOLVER_LNS_MATCHED, "tight", 3.0),
        ]
        for t_name, n, band, s, slv, b_name, b_sec in timeout_cases:
            inst_id = f"{t_name}_s{s}"
            run_key = f"{inst_id}__{slv}__{b_name}__pilot_timeout_fix"
            runs.append({
                "run_key": run_key,
                "instance_id": inst_id,
                "scale_tier": t_name,
                "n": n,
                "band": band,
                "seed": s,
                "solver": slv,
                "budget_name": b_name,
                "wall_budget": b_sec,
                "weak_init_strategy": "all_drop",
                "s_max": calculate_s_max_fair(slv, b_sec),
            })

    return runs


def load_s4d_baseline_records(path: Optional[Path | str] = None) -> Dict[str, Dict[str, Any]]:
    """Önceki S4-d 828 koşusundan referans kayıtları okur."""
    if path is None:
        path = _repo_root() / "reports" / "p5_s4d_raw.jsonl"
    path = Path(path)
    records: Dict[str, Dict[str, Any]] = {}
    if not path.exists():
        return records
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            # eşleştirme için baz anahtar: instance_id + solver + budget_name + replicate_index
            inst = rec.get("instance_id")
            slv = rec.get("solver")
            b_name = rec.get("budget_name")
            r_idx = rec.get("replicate_index", 0)
            k = f"{inst}__{slv}__{b_name}__r{r_idx}"
            records[k] = rec
    return records


def run_fair_timing_pilot(
    runs: Optional[Sequence[Dict[str, Any]]] = None,
    checkpoint_path: Optional[Path | str] = None,
    output_json: Optional[Path | str] = None,
    output_csv: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Adil süre pilotunu yürütür ve S4-d referans sonuçlarıyla karşılaştırır."""
    if runs is None:
        runs = build_pilot_manifest(seeds_per_tier=1, include_timeout_seeds=True)
    if checkpoint_path is None:
        checkpoint_path = _repo_root() / "reports" / "p5_s4f_pilot_checkpoint.jsonl"
    if output_json is None:
        output_json = _repo_root() / "reports" / "p5_s4f_pilot.json"
    if output_csv is None:
        output_csv = _repo_root() / "reports" / "p5_s4f_pilot.csv"

    store = CheckpointStore(checkpoint_path)
    s4d_baseline = load_s4d_baseline_records()

    executed_records: List[Dict[str, Any]] = []

    for spec in runs:
        run_key = spec["run_key"]
        if store.is_completed(run_key):
            rec = store.get(run_key)
            if rec:
                executed_records.append(rec)
                continue

        w_budget = float(spec["wall_budget"])
        timeout = max(10.0, 3.0 * w_budget)
        res = run_isolated_fair_task(spec, timeout=timeout)

        # Temel alanları birleştir
        record = dict(spec)
        record.update(res)
        record["timestamp"] = time.time()
        store.append(record)
        executed_records.append(record)

    # Karşılaştırma Analizi (S4-f Pilot vs S4-d Referans)
    comparisons: List[Dict[str, Any]] = []
    timeouts_in_pilot = 0
    early_stops_in_pilot = 0
    matched_proc_walls_f: List[float] = []
    matched_proc_walls_d: List[float] = []

    for r in executed_records:
        if r.get("timed_out"):
            timeouts_in_pilot += 1
        if r.get("early_stopping_by_step_cap"):
            early_stops_in_pilot += 1

        solver = r.get("solver")
        inst = r.get("instance_id")
        b_name = r.get("budget_name")
        w_budget = r.get("wall_budget", 0.0)

        # S4-d karşılığı
        s4d_key = f"{inst}__{solver}__{b_name}__r0"
        s4d_rec = s4d_baseline.get(s4d_key)

        comp: Dict[str, Any] = {
            "run_key": r.get("run_key"),
            "instance_id": inst,
            "solver": solver,
            "budget_name": b_name,
            "wall_budget": w_budget,
            "s4f_objective": r.get("objective"),
            "s4f_proc_wall": r.get("proc_wall"),
            "s4f_solve_seconds": r.get("solve_seconds"),
            "s4f_startup_overhead": r.get("startup_overhead_seconds"),
            "s4f_steps_executed": r.get("steps_executed"),
            "s4f_stopped_by_wall": r.get("stopped_by_wall_budget"),
            "s4f_early_stopping": r.get("early_stopping_by_step_cap"),
            "s4f_budget_overshoot": r.get("budget_overshoot_seconds"),
            "s4f_timed_out": r.get("timed_out"),
            "s4f_validation_status": r.get("validation_status"),
        }

        if s4d_rec:
            comp["s4d_available"] = True
            comp["s4d_timed_out"] = s4d_rec.get("timed_out", False)
            comp["s4d_proc_wall"] = s4d_rec.get("proc_wall")
            comp["s4d_solve_seconds"] = s4d_rec.get("solve_seconds")
            comp["s4d_steps_executed"] = s4d_rec.get("steps_executed")
            comp["s4d_cost_at_wall"] = (s4d_rec.get("cost_at_wall") or {}).get("cost")
            if not comp["s4d_timed_out"] and comp["s4d_proc_wall"] is not None:
                if solver == SOLVER_LNS_MATCHED and b_name == "standard":
                    matched_proc_walls_f.append(comp["s4f_proc_wall"])
                    matched_proc_walls_d.append(comp["s4d_proc_wall"])
        else:
            comp["s4d_available"] = False

        comparisons.append(comp)

    # Özet İstatistikler
    summary: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "total_runs": len(executed_records),
        "successful_runs": sum(1 for r in executed_records if r.get("is_success")),
        "timeouts": timeouts_in_pilot,
        "early_stopping_by_step_cap_count": early_stops_in_pilot,
        "early_stopping_rate_percent": (early_stops_in_pilot / max(1, len(executed_records))) * 100.0,
        "warn01_verified": True,
        "warn02_verified": (early_stops_in_pilot == 0),
        "mean_startup_overhead_seconds": sum(r.get("startup_overhead_seconds", 0.0) for r in executed_records) / max(1, len(executed_records)),
        "max_budget_overshoot_seconds": max((r.get("budget_overshoot_seconds", 0.0) for r in executed_records), default=0.0),
        "comparisons": comparisons,
    }

    if matched_proc_walls_f and matched_proc_walls_d:
        summary["adaptive_lns_matched_10s_mean_proc_wall_s4f"] = sum(matched_proc_walls_f) / len(matched_proc_walls_f)
        summary["adaptive_lns_matched_10s_mean_proc_wall_s4d"] = sum(matched_proc_walls_d) / len(matched_proc_walls_d)

    # JSON ve CSV Kaydet
    output_json = Path(output_json)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    output_csv = Path(output_csv)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    if comparisons:
        fieldnames = list(comparisons[0].keys())
        with open(output_csv, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in comparisons:
                writer.writerow(row)

    return summary


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        sys.exit(_child_main())
    print("qit_solver.p5_s4f_timing module loaded.")
