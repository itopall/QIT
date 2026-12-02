"""P5/S4-m: Bağımsız Son Denetim ve Doğrulama Motoru (Issue #166).

Bu modül:
1. AGENTS.md, PROJECT_STATE.md, main ve PR #186/#187/#188 HEAD SHA'larını ve PR zincirini doğrular.
2. PR #188'in 0.5s ilk adım tahminini 0.01-1.0s bütçelerde, 4/6/8/12/16 qubit komşuluklarda
   ve sıfır-adım fallback durumunda test eder.
3. Deterministik sahte saat / gecikme enjeksiyonuyla ani CPU yavaşlaması (2x, 5x, 10x),
   değişken adım maliyeti ve tahmin aşımı karşı örneklerini üretir.
4. 3s ve 10s küçük gerçek testlerde CP-SAT, Adaptive LNS ve QAOA sürelerini karşılaştırır;
   solve_seconds, proc_wall, startup_overhead, budget_overshoot ve guard bayraklarını doğrular.
5. Her çözüm için bağımsız VALID kontrolü, objective tutarlılığı, seed determinizmi ve
   fallback doğruluğunu denetler.
6. WARN-01..04 için nihai RESOLVED / MITIGATED / OPEN kararlarını verir.
7. Sonuçları reports/p5_s4m_final_audit.json, csv ve md olarak üretir.
"""
from __future__ import annotations

import csv
import dataclasses
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import qit_solver.decomposition as decomp
from qit_solver.decomposition import (
    DEFAULT_QAOA_INITIAL_STEP_ESTIMATE,
    compute_conservative_step_estimate,
    extract_neighborhood,
    run_adaptive_decomposition_harness,
    run_decomposition_harness,
    DecompositionCampaignResult,
)
from qit_solver.model import ResourceAllocationProblem
import qit_solver.p5_ext_benchmark as ext
import qit_solver.p5_s4c_prep as s4c
import qit_solver.p5_s4f_timing as s4f
from qit_solver.quantum_subproblem import (
    encode_problem,
    solve_subproblem_qaoa,
)
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

SCHEMA_VERSION = "p5_s4m.v1"

# Beklenen Kanonik SHA Değerleri
EXPECTED_MAIN_HEAD = "2925b6c694a5598687a7182fb067ca6237b67945"
EXPECTED_PR186_HEAD = "2260b4e847ad9f83979a6dfca54806d0c0c5080f"
EXPECTED_PR187_HEAD = "f8bc8c4350e2a3defd51cbf1ec6c16559a572314"
EXPECTED_PR188_HEAD = "1dbce18ef4a82257625642f517838018cfb01d88"


def sha256_of_file(path: Path) -> str:
    """Dosyanın SHA-256 özetini döner."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# ---------------------------------------------------------------------------
# 1. SHA ve PR Zinciri Denetimi
# ---------------------------------------------------------------------------
def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )


def audit_sha_and_pr_chain() -> Dict[str, Any]:
    """PR #186, PR #187 ve PR #188 head commit'lerini ve PR zincirini doğrular.

    Kontroller dal adlarına değil sabit commit SHA'larına dayanır (Issue #314).
    Doğrulanamayan bir kontrol asla başarı sayılmaz: commit nesnesi yoksa ya da
    sığ klonda geçmiş kesikse ``chain_status`` ``UNVERIFIABLE`` olur ve ilgili
    alanlar ``None`` kalır. Gerçek bir kırık zincir ``CHAIN_BROKEN`` olur.
    """
    findings: Dict[str, Any] = {}

    def rev_parse(ref: str) -> Optional[str]:
        out = _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        return out.stdout.strip() if out.returncode == 0 else None

    shallow = _git("rev-parse", "--is-shallow-repository")
    is_shallow: Optional[bool] = (
        shallow.stdout.strip() == "true" if shallow.returncode == 0 else None
    )

    # Bilgi amaçlı; main sürekli ilerlediği için EXPECTED_MAIN_HEAD ile karşılaştırılmaz.
    findings["current_worktree_head"] = rev_parse("HEAD")
    findings["main_head"] = rev_parse("main")
    findings["is_shallow_repository"] = is_shallow

    expected = {
        "pr186": EXPECTED_PR186_HEAD,
        "pr187": EXPECTED_PR187_HEAD,
        "pr188": EXPECTED_PR188_HEAD,
    }
    missing: List[str] = []
    for key, sha in expected.items():
        present = _git("cat-file", "-e", f"{sha}^{{commit}}").returncode == 0
        findings[f"{key}_head"] = sha
        findings[f"{key}_match"] = present
        if not present:
            missing.append(key)
    findings["missing_commits"] = missing

    def is_ancestor(ancestor: str, descendant: str) -> Optional[bool]:
        out = _git("merge-base", "--is-ancestor", ancestor, descendant)
        if out.returncode == 0:
            return True
        if out.returncode == 1:
            return False
        return None  # git hatası: doğrulanamadı

    chain_186_187: Optional[bool] = None
    chain_187_188: Optional[bool] = None
    if not missing:
        # PR zinciri: #186 head -> #187 head -> #188 head ata ilişkisi
        chain_186_187 = is_ancestor(EXPECTED_PR186_HEAD, EXPECTED_PR187_HEAD)
        chain_187_188 = is_ancestor(EXPECTED_PR187_HEAD, EXPECTED_PR188_HEAD)

    findings["chain_pr186_to_pr187"] = chain_186_187
    findings["chain_pr187_to_pr188"] = chain_187_188

    if missing or chain_186_187 is None or chain_187_188 is None:
        status = "UNVERIFIABLE"
    elif chain_186_187 and chain_187_188:
        status = "VALID_CHAIN"
    elif is_shallow:
        # Sığ klonda kesik geçmiş ata ilişkisini yanlış "yok" gösterebilir.
        status = "UNVERIFIABLE"
    else:
        status = "CHAIN_BROKEN"
    findings["chain_status"] = status

    return findings


# ---------------------------------------------------------------------------
# 2. 0.5s İlk Adım Tahmini ve Qubit/Bütçe Analizi
# ---------------------------------------------------------------------------
def audit_initial_step_estimate_and_qubits() -> Dict[str, Any]:
    """0.01-1.0s bütçelerde ve 4/6/8/12/16 qubitlerde ilk adım tahminini ve fallback'i test eder."""
    results: Dict[str, Any] = {
        "budgets_tested": [0.01, 0.05, 0.1, 0.25, 0.4, 0.5, 0.6, 0.75, 1.0],
        "zero_step_fallback_tests": [],
        "qubit_benchmarks": [],
    }

    # Problem oluştur
    prob_dict = s4c.generate_scaling_instance(40, "LOW", 20261200, "audit_s4m_qubit")
    problem = s4c.parse_problem_dict(prob_dict)
    cand = s4c.construct_weak_initial_solution(problem, strategy="all_drop")

    # A. Bütçe aralığı testi (0.01 - 1.0s)
    for b in results["budgets_tested"]:
        res = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(cand.assignment),
            solver_type="qaoa",
            budget=5,
            seed=20261200,
            wall_budget=b,
            conservative_step_guard=True,
            initial_step_estimate=None,  # DEFAULT_QAOA_INITIAL_STEP_ESTIMATE (0.5s) otomatik devreye girer
        )
        is_val = (validate_candidate_solution(problem, res.final_assignment).validation_status == "VALID")

        results["zero_step_fallback_tests"].append({
            "wall_budget": b,
            "steps_executed": len(res.steps),
            "total_wall_clock_seconds": round(res.total_wall_clock_seconds, 6),
            "budget_overshoot_seconds": round(res.budget_overshoot_seconds, 6),
            "stopped_by_conservative_guard": res.stopped_by_conservative_guard,
            "stopped_by_wall_budget": res.stopped_by_wall_budget,
            "is_valid": is_val,
            "is_fallback_incumbent": (res.final_assignment == cand.assignment),
        })

    # B. Qubit Benchmarkları (4, 6, 8, 12, 16)
    qubit_configs = [
        {"name": "4_qubits", "tasks": ["t0", "t1", "t2", "t3"], "resources": ["r0"], "drop_enabled": False, "eligibility": None},
        {"name": "6_qubits", "tasks": ["t0", "t1", "t2", "t3"], "resources": ["r0", "r1"], "drop_enabled": False, "eligibility": {"t0": ["r0", "r1"], "t1": ["r0", "r1"], "t2": ["r0"], "t3": ["r0"]}},
        {"name": "8_qubits", "tasks": ["t0", "t1", "t2", "t3"], "resources": ["r0"], "drop_enabled": True, "eligibility": None},
        {"name": "12_qubits", "tasks": ["t0", "t1", "t2", "t3"], "resources": ["r0", "r1"], "drop_enabled": True, "eligibility": None},
        {"name": "16_qubits", "tasks": ["t0", "t1", "t2", "t3"], "resources": ["r0", "r1", "r2"], "drop_enabled": True, "eligibility": None},
    ]

    for qcfg in qubit_configs:
        tasks = qcfg["tasks"]
        resources = qcfg["resources"]
        caps = {r: 10 for r in resources}
        costs = {t: {r: 5.0 for r in resources} for t in tasks}
        p = ResourceAllocationProblem(
            problem_id=f"bench_{qcfg['name']}",
            problem_type="constrained_resource_allocation",
            tasks=tasks,
            resources=resources,
            capacities=caps,
            cost_matrix=costs,
            drop_enabled=qcfg["drop_enabled"],
            drop_penalties={t: 100.0 for t in tasks} if qcfg["drop_enabled"] else None,
            task_eligibility=qcfg["eligibility"],
        )
        c_sub = {t: resources[0] for t in tasks}
        sub = extract_neighborhood(p, c_sub, tasks)
        enc = encode_problem(sub.subproblem)

        # 3 tekrar ölçüm
        durs = []
        for _ in range(3):
            t0 = time.perf_counter()
            q_res = solve_subproblem_qaoa(sub)
            durs.append(time.perf_counter() - t0)

        min_dur = min(durs)
        avg_dur = sum(durs) / len(durs)
        max_dur = max(durs)

        # 0.5s tahmini ile karşılaştırma analitiği:
        # 0.5s'lik varsayılan tahmin bu qubit boyutundaki ilk adımı kapsıyor mu?
        covers_default = (max_dur <= DEFAULT_QAOA_INITIAL_STEP_ESTIMATE)
        potential_overshoot = max(0.0, max_dur - DEFAULT_QAOA_INITIAL_STEP_ESTIMATE)

        results["qubit_benchmarks"].append({
            "config_name": qcfg["name"],
            "logical_qubits": enc.num_logical_variables,
            "min_duration_s": round(min_dur, 6),
            "avg_duration_s": round(avg_dur, 6),
            "max_duration_s": round(max_dur, 6),
            "solver_status": q_res.solver_status,
            "is_covered_by_default_0_5s_estimate": covers_default,
            "worst_case_first_step_overshoot_at_0_5s": round(potential_overshoot, 6),
        })

    return results


# ---------------------------------------------------------------------------
# 3. Deterministik Karşı Örnekler (CPU Yavaşlaması 2x, 5x, 10x ve Sıçrama)
# ---------------------------------------------------------------------------
def audit_counter_examples_and_slowdown() -> Dict[str, Any]:
    """Deterministik gecikme enjeksiyonuyla CPU yavaşlaması (2x, 5x, 10x) ve adım sıçramalarını test eder."""
    prob_dict = s4c.generate_scaling_instance(30, "LOW", 20261200, "audit_s4m_slowdown")
    problem = s4c.parse_problem_dict(prob_dict)
    cand = s4c.construct_weak_initial_solution(problem, strategy="all_drop")

    orig_extract = decomp.extract_neighborhood
    results: Dict[str, Any] = {"slowdown_tests": [], "spike_tests": []}

    # A. CPU Ani Yavaşlaması: Adım 1 ve 2 normal (0.03s), Adım 3'te yavaşlama (2x, 5x, 10x)
    # Bütçe = 0.12s.
    # Adım 1: 0.03s (kalan 0.09s)
    # Adım 2: 0.03s (kalan 0.06s)
    # Guard Adım 3 için ~0.0345s tahmin eder. Kalan bütçe 0.06s > 0.0345s olduğu için Adım 3'e izin verir!
    # Adım 3 yavaşlama faktörüne göre sürer:
    # 2x -> 0.06s. Toplam = 0.12s <= 0.12s (Aşım: 0.00s)
    # 5x -> 0.15s. Toplam = 0.21s > 0.12s (Aşım: +0.09s)
    # 10x -> 0.30s. Toplam = 0.36s > 0.12s (Aşım: +0.24s)
    for factor in [2, 5, 10]:
        step_counter = 0

        def mock_extract_slowdown(*args, **kwargs):
            nonlocal step_counter
            step_counter += 1
            res = orig_extract(*args, **kwargs)
            if step_counter <= 2:
                time.sleep(0.03)
            else:
                time.sleep(0.03 * factor)
            return res

        with patch("qit_solver.decomposition.extract_neighborhood", side_effect=mock_extract_slowdown):
            res = run_decomposition_harness(
                problem=problem,
                initial_incumbent=dict(cand.assignment),
                solver_type="enumeration",
                budget=10,
                seed=20261200,
                wall_budget=0.12,
                conservative_step_guard=True,
                safety_margin=1.15,
                initial_step_estimate=0.03,
            )

        results["slowdown_tests"].append({
            "slowdown_factor": f"{factor}x",
            "steps_executed": len(res.steps),
            "wall_budget": 0.12,
            "total_wall_clock_seconds": round(res.total_wall_clock_seconds, 6),
            "budget_overshoot_seconds": round(res.budget_overshoot_seconds, 6),
            "overshoot_occurred": (res.budget_overshoot_seconds > OVERSHOOT_THRESHOLD_S),
            "stopped_by_conservative_guard": res.stopped_by_conservative_guard,
            "stopped_by_wall_budget": res.stopped_by_wall_budget,
            "is_valid": (validate_candidate_solution(problem, res.final_assignment).validation_status == "VALID"),
        })

    # B. Karmaşıklık Sıçraması Karşı Örneği
    # Adım 1: 0.01s, Adım 2: 0.01s.
    # Guard Adım 3 için ~0.01 * 1.15 = 0.0115s tahmin eder.
    # Kalan bütçe = 0.03s. Guard izin verir.
    # Adım 3 beklenmedik şekilde 0.08s sürer (büyük Hamiltonian/komşuluk karmaşıklığı).
    step_idx = 0

    def mock_extract_spike(*args, **kwargs):
        nonlocal step_idx
        step_idx += 1
        res = orig_extract(*args, **kwargs)
        if step_idx <= 2:
            time.sleep(0.01)
        else:
            time.sleep(0.08)
        return res

    with patch("qit_solver.decomposition.extract_neighborhood", side_effect=mock_extract_spike):
        res_spike = run_decomposition_harness(
            problem=problem,
            initial_incumbent=dict(cand.assignment),
            solver_type="enumeration",
            budget=10,
            seed=20261200,
            wall_budget=0.05,
            conservative_step_guard=True,
            safety_margin=1.15,
            initial_step_estimate=0.01,
        )

    results["spike_tests"].append({
        "scenario": "complexity_spike_step3",
        "steps_executed": len(res_spike.steps),
        "wall_budget": 0.09,
        "total_wall_clock_seconds": round(res_spike.total_wall_clock_seconds, 6),
        "budget_overshoot_seconds": round(res_spike.budget_overshoot_seconds, 6),
        "overshoot_occurred": (res_spike.budget_overshoot_seconds > OVERSHOOT_THRESHOLD_S),
        "stopped_by_conservative_guard": res_spike.stopped_by_conservative_guard,
        "stopped_by_wall_budget": res_spike.stopped_by_wall_budget,
        "is_valid": (validate_candidate_solution(problem, res_spike.final_assignment).validation_status == "VALID"),
    })

    return results


# ---------------------------------------------------------------------------
# 4. 3s ve 10s Küçük Gerçek Testler (CP-SAT, Adaptive LNS, QAOA)
# ---------------------------------------------------------------------------
def audit_real_3s_and_10s_benchmarks() -> Dict[str, Any]:
    """CP-SAT, Adaptive LNS ve QAOA için 3s ve 10s bütçelerde alt-süreç benchmarklarını çalıştırır."""
    tasks = [
        {"scenario": "cp_sat_3s", "solver": s4f.SOLVER_CP_SAT, "wall_budget": 3.0, "n": 40},
        {"scenario": "cp_sat_10s", "solver": s4f.SOLVER_CP_SAT, "wall_budget": 10.0, "n": 40},
        {"scenario": "adaptive_lns_3s", "solver": s4f.SOLVER_LNS_MATCHED, "wall_budget": 3.0, "n": 40},
        {"scenario": "adaptive_lns_10s", "solver": s4f.SOLVER_LNS_MATCHED, "wall_budget": 10.0, "n": 40},
        {"scenario": "qaoa_3s_guarded", "solver": s4f.SOLVER_LNS_QAOA, "wall_budget": 3.0, "n": 40},
        {"scenario": "qaoa_10s_guarded", "solver": s4f.SOLVER_LNS_QAOA, "wall_budget": 10.0, "n": 40},
    ]

    runs: List[Dict[str, Any]] = []

    for t in tasks:
        task_cfg = {
            "solver": t["solver"],
            "n": t["n"],
            "band": "LOW",
            "seed": 20261200,
            "wall_budget": t["wall_budget"],
        }
        res = s4f.run_isolated_fair_task(task_cfg, timeout=max(25.0, t["wall_budget"] * 2.5))
        
        solve_sec = res.get("solve_seconds", 0.0)
        proc_wall = res.get("proc_wall", 0.0)
        startup_ovh = res.get("startup_overhead_seconds", 0.0)
        overshoot = res.get("budget_overshoot_seconds", 0.0)

        # Telemetri formülü kontrolü: proc_wall == solve_seconds + startup_overhead_seconds
        telemetry_diff = abs(proc_wall - (solve_sec + startup_ovh))
        telemetry_valid = (telemetry_diff < 1e-4)

        runs.append({
            "scenario": t["scenario"],
            "solver": t["solver"],
            "wall_budget": t["wall_budget"],
            "solve_seconds": round(solve_sec, 6),
            "proc_wall": round(proc_wall, 6),
            "startup_overhead_seconds": round(startup_ovh, 6),
            "budget_overshoot_seconds": round(overshoot, 6),
            "telemetry_formula_valid": telemetry_valid,
            "telemetry_discrepancy": round(telemetry_diff, 8),
            "stopped_by_conservative_guard": res.get("stopped_by_conservative_guard", False),
            "stopped_by_wall_budget": res.get("stopped_by_wall_budget", False),
            "status": res.get("status"),
            "validation_status": res.get("validation_status"),
            "is_valid": (res.get("validation_status") == "VALID"),
            "final_objective": res.get("objective") if res.get("objective") is not None else res.get("full_run_objective"),
            "steps_executed": res.get("steps_executed", 0),
        })

    return {"benchmarks": runs}


# ---------------------------------------------------------------------------
# 5. Tohum Determinizmi ve Objective Bütünlüğü
# ---------------------------------------------------------------------------
def audit_determinism_and_objective() -> Dict[str, Any]:
    """Tohum determinizmini, objective tutarlılığını ve fallback doğruluğunu test eder."""
    prob_dict = s4c.generate_scaling_instance(40, "LOW", 20261200, "audit_s4m_det")
    problem = s4c.parse_problem_dict(prob_dict)
    cand = s4c.construct_weak_initial_solution(problem, strategy="all_drop")

    # Seed 99999 ile 2 kez çalıştır
    res1 = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(cand.assignment),
        solver_type="qaoa",
        budget=4,
        seed=99999,
        wall_budget=2.0,
        conservative_step_guard=True,
    )
    res2 = run_decomposition_harness(
        problem=problem,
        initial_incumbent=dict(cand.assignment),
        solver_type="qaoa",
        budget=4,
        seed=99999,
        wall_budget=2.0,
        conservative_step_guard=True,
    )

    steps_match = (len(res1.steps) == len(res2.steps))
    obj_match = abs(res1.final_objective - res2.final_objective) < 1e-9
    assign_match = (res1.final_assignment == res2.final_assignment)

    # Objective tutarlılığı kontrolü: sum of costs == final_objective
    calc_obj1 = sum(problem.get_cost(t, res1.final_assignment[t]) for t in problem.tasks)
    obj_consistent = abs(calc_obj1 - res1.final_objective) < 1e-9

    val1 = (validate_candidate_solution(problem, res1.final_assignment).validation_status == "VALID")
    val2 = (validate_candidate_solution(problem, res2.final_assignment).validation_status == "VALID")

    return {
        "seed_tested": 99999,
        "steps_match": steps_match,
        "final_objective_match": obj_match,
        "assignment_match": assign_match,
        "objective_consistency": obj_consistent,
        "run1_valid": val1,
        "run2_valid": val2,
        "deterministic_pass": (steps_match and obj_match and assign_match and obj_consistent and val1 and val2),
    }


# ---------------------------------------------------------------------------
# 6. WARN-01..04 Nihai Kararları (Issue #321: WARN-01/02 ölçümden türetilir)
# ---------------------------------------------------------------------------
# Aşım eşiği: overshoot_occurred tanımıyla aynı (> 1 ms).
OVERSHOOT_THRESHOLD_S = 0.001

WARN_BASIS_MEASURED = "measured"  # Bu koşunun ölçümlerinden türetildi
WARN_BASIS_DESIGN = "design"      # Tasarım özelliği; ölçümle değişmez
WARN_BASIS_EXTERNAL = "external"  # Bu denetimin dışında doğrulanan iddia


def _evaluate_warn01(qubit_audit: Dict[str, Any]) -> Dict[str, Any]:
    """WARN-01: dar bütçede fallback aşımı ve 0.5s ilk adım tahmininin qubit kapsaması."""
    overshoots = [
        (fb["wall_budget"], fb["budget_overshoot_seconds"])
        for fb in qubit_audit.get("zero_step_fallback_tests", [])
        if fb["budget_overshoot_seconds"] > OVERSHOOT_THRESHOLD_S
    ]
    uncovered = [
        (q["config_name"], q["max_duration_s"])
        for q in qubit_audit.get("qubit_benchmarks", [])
        if q.get("is_covered_by_default_0_5s_estimate") is not True
    ]
    base = (
        f"DEFAULT_QAOA_INITIAL_STEP_ESTIMATE = {DEFAULT_QAOA_INITIAL_STEP_ESTIMATE}s varsayılan başlangıç tahmini "
        "ile tahminden küçük bütçelerde döngüye başlanmadan 0 adımda geçerli fallback incumbent döndürülür. "
    )
    if not overshoots and not uncovered:
        return {
            "status": "RESOLVED",
            "justification": base + (
                "Bu koşuda hiçbir fallback bütçesinde aşım ölçülmedi ve tüm qubit yapılandırmalarının ilk adımı "
                f"{DEFAULT_QAOA_INITIAL_STEP_ESTIMATE}s tahmininin içinde kaldı."
            ),
        }
    details = []
    if overshoots:
        details.append(
            "ölçülen fallback bütçe aşımları: "
            + ", ".join(f"W={b}s -> +{o:.4f}s" for b, o in overshoots)
        )
    if uncovered:
        details.append(
            f"{DEFAULT_QAOA_INITIAL_STEP_ESTIMATE}s tahminini aşan ilk adım: "
            + ", ".join(f"{n} ({d:.4f}s)" for n, d in uncovered)
        )
    return {
        "status": "PARTIALLY_RESOLVED",
        "justification": base + "Ancak " + "; ".join(details) + ". İlk adım süresi koşudan koşuya değişir.",
    }


def _evaluate_warn02(slowdown_audit: Dict[str, Any]) -> Dict[str, Any]:
    """WARN-02: yavaşlama/sıçrama karşı örnekleri aşımı yeniden üretiyor mu?"""
    reproduced = [
        f"slowdown_{s['slowdown_factor']} (+{s['budget_overshoot_seconds']:.4f}s)"
        for s in slowdown_audit.get("slowdown_tests", [])
        if s.get("overshoot_occurred") is True
    ] + [
        f"spike_{s['scenario']} (+{s['budget_overshoot_seconds']:.4f}s)"
        for s in slowdown_audit.get("spike_tests", [])
        if s.get("overshoot_occurred") is True
    ]
    base = (
        "compute_conservative_step_estimate fonksiyonuna büyüme trendi (trend_ratio <= 1.5) ve yayılım payı eklendi. "
        "Tahmin tabanlı koruma, ani CPU yavaşlamasında veya komşuluk karmaşıklığı sıçramasında bütçe aşımını "
        "matematiksel olarak önleyemez. "
    )
    if reproduced:
        return {
            "status": "MITIGATED",
            "justification": base + "Bu koşuda karşı örnekler aşımı yeniden üretti: " + ", ".join(reproduced) + ".",
        }
    return {
        "status": "OPEN",
        "justification": base + (
            "Bu koşuda hiçbir karşı örnek aşım üretmedi; bu sorunun çözüldüğünü değil, karşı örneğin "
            "bu koşuda çalışmadığını gösterir. Karşı örnek yeniden üretilmeden MITIGATED denemez."
        ),
    }


def evaluate_warnings(
    qubit_audit: Dict[str, Any],
    slowdown_audit: Dict[str, Any],
    real_benchmarks: Dict[str, Any],
) -> Dict[str, Any]:
    """WARN-01..04 durumlarını belirler.

    WARN-01 ve WARN-02 bu koşunun ölçümlerinden türetilir (``basis = measured``).
    WARN-03 bir tasarım özelliğidir (``design``); WARN-04 bu denetimin dışında doğrulanan
    test kararlılığı iddiasıdır (``external``). İkisi ölçümle değişmez.
    """
    real_max_overshoot = max(b["budget_overshoot_seconds"] for b in real_benchmarks["benchmarks"])
    slowdown_max_overshoot = max(s["budget_overshoot_seconds"] for s in slowdown_audit["slowdown_tests"])
    spike_max_overshoot = max(s["budget_overshoot_seconds"] for s in slowdown_audit["spike_tests"])
    # Ad tarihsel şema için korunur; değer yalnız 16 qubit değil, tüm qubit yapılandırmalarının maksimumudur.
    qubit_max_overshoot = max(q["worst_case_first_step_overshoot_at_0_5s"] for q in qubit_audit["qubit_benchmarks"])
    fallback_max_overshoot = max(
        (fb["budget_overshoot_seconds"] for fb in qubit_audit.get("zero_step_fallback_tests", [])),
        default=0.0,
    )

    warn01 = _evaluate_warn01(qubit_audit)
    warn02 = _evaluate_warn02(slowdown_audit)

    warnings_disposition = {
        "WARN-01": {
            "title": "İlk QAOA Adımı Aşımı Riski (Initial Step Overshoot)",
            "status": warn01["status"],
            "basis": WARN_BASIS_MEASURED,
            "justification": warn01["justification"],
        },
        "WARN-02": {
            "title": "Ani CPU Yavaşlaması ve Değişken Komşuluk Maliyetleri",
            "status": warn02["status"],
            "basis": WARN_BASIS_MEASURED,
            "justification": warn02["justification"],
        },
        "WARN-03": {
            "title": "Tahmin Tabanlı Guard'ın Hard Real-Time Garantisi Vermemesi",
            "status": "MITIGATED",
            "basis": WARN_BASIS_DESIGN,
            "justification": (
                "Kuantum durum-vektörü simülasyonu C++ çekirdeğinde atomik olarak yürütülür. Dışarıdan zorla kesme "
                "(forceful kill / SIGKILL) incumbent veri kaybına ve fail-closed çökmelere yol açtığından "
                "uygulanmamıştır. Sistem soft real-time en iyi çaba muhafazakâr korumasıdır; hard real-time iddiası kesinlikle yoktur."
            ),
        },
        "WARN-04": {
            "title": "CPU Jitter Kaynaklı Kırılgan Testler (Flaky Tests)",
            "status": "RESOLVED",
            "basis": WARN_BASIS_EXTERNAL,
            "justification": (
                "Deterministik sahte saat ve kontrollü gecikme enjeksiyonu entegre edilmiş; "
                "guard tetiklenmesi ile bütçe aşımı birbirinden bağımsız assert edilmiştir. "
                "Bu durum test paketinin kararlılığına dayanır ve bu denetim çalıştırmasında ölçülmez."
            ),
        },
    }

    return {
        "warnings": warnings_disposition,
        "overshoot_threshold_s": OVERSHOOT_THRESHOLD_S,
        "max_real_benchmark_overshoot_s": real_max_overshoot,
        "max_counter_example_slowdown_overshoot_s": slowdown_max_overshoot,
        "max_counter_example_spike_overshoot_s": spike_max_overshoot,
        "max_qubit_16_potential_first_step_overshoot_s": qubit_max_overshoot,
        "max_fallback_budget_overshoot_s": fallback_max_overshoot,
    }


# ---------------------------------------------------------------------------
# 6b. Nihai Karar Türetimi (Issue #317)
# ---------------------------------------------------------------------------
VERDICT_PASS = "PASS"
VERDICT_PASS_WITH_WARNINGS = "PASS_WITH_WARNINGS"
VERDICT_FAIL = "FAIL"


def collect_validity_records(
    qubit_audit: Dict[str, Any],
    slowdown_audit: Dict[str, Any],
    real_benchmarks: Dict[str, Any],
) -> List[Tuple[str, Dict[str, Any]]]:
    """``is_valid`` alanı taşıyan bütün çözüm kayıtlarını (kategori, kayıt) olarak toplar."""
    records: List[Tuple[str, Dict[str, Any]]] = []
    for rec in qubit_audit.get("zero_step_fallback_tests", []):
        records.append((f"fallback_budget_{rec.get('wall_budget')}s", rec))
    for rec in slowdown_audit.get("slowdown_tests", []):
        records.append((f"slowdown_{rec.get('slowdown_factor')}", rec))
    for rec in slowdown_audit.get("spike_tests", []):
        records.append((f"spike_{rec.get('scenario')}", rec))
    for rec in real_benchmarks.get("benchmarks", []):
        records.append((f"real_{rec.get('scenario')}", rec))
    return records


def derive_verdict(
    sha_audit: Dict[str, Any],
    det_audit: Dict[str, Any],
    validity_records: List[Tuple[str, Dict[str, Any]]],
    warn_audit: Dict[str, Any],
) -> Dict[str, Any]:
    """Nihai kararı ölçüm sonuçlarından türetir.

    Başarısızlık koşulları (herhangi biri ``FAIL`` verir):
    - ``chain_status`` ``VALID_CHAIN`` değil (``UNVERIFIABLE`` dahil; rapor tam klonda üretilir),
    - ``deterministic_pass`` ``True`` değil,
    - herhangi bir çözüm kaydında ``is_valid`` ``True`` değil.

    Başarısızlık yoksa en az bir WARN ``RESOLVED`` dışındaysa ``PASS_WITH_WARNINGS``,
    aksi halde ``PASS``. WARN durumları ``evaluate_warnings`` çıktısından olduğu gibi okunur.
    """
    reasons: List[str] = []
    failed = False

    chain_status = sha_audit.get("chain_status")
    if chain_status != "VALID_CHAIN":
        failed = True
        detail = f"chain_status={chain_status}"
        missing = sha_audit.get("missing_commits")
        if missing:
            detail += f" (eksik commit'ler: {missing})"
        reasons.append(detail)

    if det_audit.get("deterministic_pass") is not True:
        failed = True
        reasons.append(f"deterministic_pass={det_audit.get('deterministic_pass')}")

    invalid = [label for label, rec in validity_records if rec.get("is_valid") is not True]
    if invalid:
        failed = True
        reasons.append(f"is_valid=False: {invalid}")

    open_warnings = [
        code for code, info in warn_audit.get("warnings", {}).items()
        if info.get("status") != "RESOLVED"
    ]

    if failed:
        verdict = VERDICT_FAIL
    elif open_warnings:
        verdict = VERDICT_PASS_WITH_WARNINGS
        reasons.append(
            "Tüm teknik kontroller geçti; RESOLVED olmayan uyarılar: "
            + ", ".join(f"{c}={warn_audit['warnings'][c]['status']}" for c in open_warnings)
        )
    else:
        verdict = VERDICT_PASS
        reasons.append("Tüm teknik kontroller geçti; bütün uyarılar RESOLVED")

    return {
        "verdict": verdict,
        "verdict_reasons": reasons,
        "validity_records_checked": len(validity_records),
        "invalid_records": invalid,
    }


# ---------------------------------------------------------------------------
# 7. Ana Denetim Yürütücü ve Raporlayıcı
# ---------------------------------------------------------------------------
def run_full_audit() -> Dict[str, Any]:
    print("=== QIT P5/S4-m Bağımsız Son Denetim Başlatılıyor ===")
    t0 = time.time()

    # 1. SHA ve PR Zinciri
    print("1/6 SHA ve PR zinciri denetleniyor...")
    sha_audit = audit_sha_and_pr_chain()

    # 2. İlk Adım Tahmini ve Qubit/Bütçe
    print("2/6 İlk adım tahmini, 0.01-1s bütçeler ve 4/6/8/12/16 qubit analizi yürütülüyor...")
    qubit_audit = audit_initial_step_estimate_and_qubits()

    # 3. Yavaşlama ve Sıçrama Karşı Örnekleri
    print("3/6 2x/5x/10x CPU yavaşlaması ve adım sıçraması karşı örnekleri oluşturuluyor...")
    slowdown_audit = audit_counter_examples_and_slowdown()

    # 4. 3s ve 10s Küçük Gerçek Benchmarklar
    print("4/6 3s ve 10s CP-SAT, Adaptive LNS ve QAOA süreleri ölçülüyor...")
    real_benchmarks = audit_real_3s_and_10s_benchmarks()

    # 5. Tohum Determinizmi ve Objective
    print("5/6 Tohum determinizmi ve bağımsız çözüm doğrulaması yapılıyor...")
    det_audit = audit_determinism_and_objective()

    # 6. Uyarılar ve Karar
    print("6/6 Bilimsel uyarılar (WARN-01..04) ve nihai karar hesaplanıyor...")
    warn_audit = evaluate_warnings(qubit_audit, slowdown_audit, real_benchmarks)

    dur = time.time() - t0

    # Nihai Karar Belirleme: ölçümlerden türetilir (Issue #317)
    validity_records = collect_validity_records(qubit_audit, slowdown_audit, real_benchmarks)
    verdict_info = derive_verdict(sha_audit, det_audit, validity_records, warn_audit)
    verdict = verdict_info["verdict"]

    summary: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "timestamp_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "audit_duration_seconds": round(dur, 2),
        "verdict": verdict,
        "verdict_reasons": verdict_info["verdict_reasons"],
        "sha_and_pr_chain": sha_audit,
        "initial_step_and_qubit_audit": qubit_audit,
        "counter_examples_audit": slowdown_audit,
        "real_benchmarks_audit": real_benchmarks,
        "determinism_audit": det_audit,
        "warnings_evaluation": warn_audit,
        "scientific_disclaimer": (
            "Bu çalışma P5/S4-m bağımsız son denetim raporudur. Kuantum avantajı, kuantum üstünlüğü veya "
            "üretim hazırlığı iddiası kesinlikle yoktur. İncelenen lns_qaoa yöntemi fiziksel QPU değil, "
            "yerel CPU durum-vektörü simülatörüdür (qaoa_statevector_cpu_1024shots, 1024 shot, p=1). "
            "H4.2 protokolü, experiments/m3 ve önceki S3/S4 828 koşuluk ham verileri korunmuştur. "
            "Yeni 828 koşuluk deney çalıştırılmamıştır. PR #186/#187/#188 merge edilmemiştir. "
            "Issue #166 ve Issue #66 açık (OPEN) bırakılmıştır."
        ),
    }

    # Dosyalara kaydet
    reports_dir = ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    json_path = reports_dir / "p5_s4m_final_audit.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"-> JSON kanıtı kaydedildi: {json_path}")

    # CSV Raporu Kaydet (Tüm test koşularının özet tablosu)
    csv_path = reports_dir / "p5_s4m_final_audit.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "category", "scenario", "solver", "wall_budget",
            "solve_seconds", "proc_wall", "startup_overhead_seconds",
            "budget_overshoot_seconds", "steps_executed",
            "stopped_by_conservative_guard", "stopped_by_wall_budget", "is_valid"
        ])
        for b in real_benchmarks["benchmarks"]:
            writer.writerow([
                "real_benchmark", b["scenario"], b["solver"], b["wall_budget"],
                b["solve_seconds"], b["proc_wall"], b["startup_overhead_seconds"],
                b["budget_overshoot_seconds"], b["steps_executed"],
                b["stopped_by_conservative_guard"], b["stopped_by_wall_budget"], b["is_valid"]
            ])
        for fb in qubit_audit["zero_step_fallback_tests"]:
            writer.writerow([
                "fallback_budget_test", f"budget_{fb['wall_budget']}s", "lns_qaoa", fb["wall_budget"],
                fb["total_wall_clock_seconds"], fb["total_wall_clock_seconds"], 0.0,
                fb["budget_overshoot_seconds"], fb["steps_executed"],
                fb["stopped_by_conservative_guard"], fb["stopped_by_wall_budget"], fb["is_valid"]
            ])
        for sl in slowdown_audit["slowdown_tests"]:
            writer.writerow([
                "slowdown_counter_example", f"slowdown_{sl['slowdown_factor']}", "enumeration", sl["wall_budget"],
                sl["total_wall_clock_seconds"], sl["total_wall_clock_seconds"], 0.0,
                sl["budget_overshoot_seconds"], sl["steps_executed"],
                sl["stopped_by_conservative_guard"], sl["stopped_by_wall_budget"], sl["is_valid"]
            ])
        for sp in slowdown_audit["spike_tests"]:
            writer.writerow([
                "spike_counter_example", sp["scenario"], "enumeration", sp["wall_budget"],
                sp["total_wall_clock_seconds"], sp["total_wall_clock_seconds"], 0.0,
                sp["budget_overshoot_seconds"], sp["steps_executed"],
                sp["stopped_by_conservative_guard"], sp["stopped_by_wall_budget"], sp["is_valid"]
            ])
    print(f"-> CSV kanıtı kaydedildi: {csv_path}")

    # MD Özeti Kaydet
    md_path = reports_dir / "p5_s4m_final_audit.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# P5/S4-m Bağımsız Son Denetim Özeti\n\n")
        f.write(f"- **Nihai Karar:** `{verdict}`\n")
        for reason in verdict_info["verdict_reasons"]:
            f.write(f"  - {reason}\n")
        f.write(f"- **Tarih:** `{summary['timestamp_iso']}`\n")
        f.write(f"- **Denetlenen PR Zinciri:** PR #186 (`{EXPECTED_PR186_HEAD[:7]}`) -> PR #187 (`{EXPECTED_PR187_HEAD[:7]}`) -> PR #188 (`{EXPECTED_PR188_HEAD[:7]}`)\n")
        f.write(f"- **Zincir Durumu:** `{sha_audit['chain_status']}`\n")
        f.write(f"- **En Yüksek Gerçek Test Aşımı:** `+{warn_audit['max_real_benchmark_overshoot_s']:.4f}s`\n")
        f.write(f"- **En Yüksek Karşı Örnek Aşımı (10x yavaşlama):** `+{warn_audit['max_counter_example_slowdown_overshoot_s']:.4f}s`\n")
        f.write(f"- **En Yüksek Fallback Bütçe Aşımı (0.01-1.0s):** `+{warn_audit['max_fallback_budget_overshoot_s']:.4f}s`\n")
        f.write(f"- **Qubit Yapılandırmalarında Potansiyel İlk Adım Aşımı (en yüksek):** `+{warn_audit['max_qubit_16_potential_first_step_overshoot_s']:.4f}s`\n")
        n_checked = verdict_info["validity_records_checked"]
        n_invalid = len(verdict_info["invalid_records"])
        f.write(f"- **Çözüm Geçerliliği:** {n_checked - n_invalid}/{n_checked} VALID ({n_invalid} INVALID)\n\n")
        f.write("## Bilimsel Uyarılar (WARN-01..04) Durumu\n\n")
        for w_code, w_info in warn_audit["warnings"].items():
            f.write(
                f"- **[{w_code}] {w_info['title']}:** `{w_info['status']}` (dayanak: `{w_info['basis']}`)\n"
                f"  - {w_info['justification']}\n"
            )
    print(f"-> MD özeti kaydedildi: {md_path}")

    return summary


if __name__ == "__main__":
    run_full_audit()
