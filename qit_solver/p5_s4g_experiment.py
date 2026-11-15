"""P5/S4-g: Düzeltilmiş Süre Yönetimi, Manifest Hazırlığı ve Ön Kontrol Altyapısı (Issue #166).

Bu modül:
1. S4-f adil süre yönetimini (WARN-01 ve WARN-02 düzeltmeleri) 828 koşuluk ana deney yürütücüsüne bağlar.
2. 120 bağımsız problem, 3 algoritma, 3s/10s bütçeleri ve 108 zaman tekrarı için yeni deney manifestini oluşturur ve dondurur.
3. Eski deneyin (S4-c/S4-d) seed ve problem eşleşmelerini ve SEEDED_SHUFFLE sıralamasını %100 korur.
4. Yeni sonuçları ayrı dosyalara (reports/p5_s4g_raw.jsonl, reports/p5_s4g_results.csv vb.) yönlendirir; önceki verilere dokunmaz.
5. 9 kritik başlangıç öncesi (preflight) kapısını ve hafif, deterministik smoke testini çalıştırır.
6. Tam 828 koşuyu çalıştırmaz; insan operatör onayına hazır preflight raporu ve telemetri kanıtlarını üretir.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import shutil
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
from qit_solver import p5_s4c_prep as s4c
from qit_solver import p5_s4d_experiment as s4d
from qit_solver.model import parse_problem_dict
from qit_solver.p5_s4c_prep import CheckpointStore
from qit_solver.p5_s4f_timing import (
    SAFE_S_MAX_MATCHED,
    SAFE_S_MAX_QAOA_10S,
    SAFE_S_MAX_QAOA_3S,
    calculate_s_max_fair,
    run_isolated_fair_task,
)
from qit_solver.scaling_generator import generate_scaling_instance
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

SCHEMA_VERSION = "p5_s4g.v1"
STAGE = "P5/S4-g"

FROZEN_MANIFEST_SHA256 = "0a797ca986a7844f61aa2776737efdc3753ccb37d81447e2e38e601b821dd1c5"
FROZEN_MATRIX_SHA256 = "9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1"
FROZEN_DESIGN_SHA256 = "c0bf1aabf4c976fd045c88cb431426aa9f1ca30195610eaa1f09cc928eb4a712"

SOLVERS = s4c.SOLVERS
SOLVER_CP_SAT = s4c.SOLVER_CP_SAT
SOLVER_LNS_MATCHED = s4c.SOLVER_LNS_MATCHED
SOLVER_LNS_QAOA = s4c.SOLVER_LNS_QAOA

TIERS = s4c.TIERS
WALL_BUDGETS = s4c.WALL_BUDGETS
TOTAL_RUNS = s4c.TOTAL_RUNS
TOTAL_PRIMARY_RUNS = s4c.TOTAL_PRIMARY_RUNS
TOTAL_TIMING_REPLICATES = s4c.TOTAL_TIMING_REPLICATES

RLIMIT_AS_MB = 512
MIN_REQUIRED_DISK_BYTES = 1024 * 1024 * 1024  # 1 GiB
MAX_EXPERIMENT_WALL_SECONDS = 86400.0  # 24 saat

NO_ADVANTAGE_NOTE = (
    "lns_qaoa yerel simülatörde çalışır (QPU yok); duvar süresi simülasyon maliyetidir. "
    "Bu hazırlık, manifest ve altyapı kuantum avantajı, üstünlüğü veya üretime hazırlık hükmü üretmez."
)


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# --------------------------------------------------------------------------------------
# 1. S4-g Deney Manifesti ve Tasarım Oluşturucu (Eski Eşleşmeleri Birebir Korur)
# --------------------------------------------------------------------------------------

def build_manifest(
    reference_manifest_path: Path | str = "reports/p5_s4c_manifest.json",
) -> Dict[str, Any]:
    """120 bağımsız örnek, 3 algoritma, 2 bütçe ve 108 ek süre tekrarı için 828 koşuluk yeni S4-g manifestini hazırlar.

    Eski deneyin (S4-c) tüm instance_id, scale_tier, n, band, seed, solver, budget_name,
    wall_budget, replicate_index, is_timing_replicate ve SEEDED_SHUFFLE execution_order
    özelliklerini birebir korur.
    Yalnızca:
    1. s_max değerleri calculate_s_max_fair (50000 matched, 500/1000 QAOA, None CP-SAT) ile güncellenir.
    2. Yeni çıktı dosyaları (reports/p5_s4g_*) belirtilir.
    3. stage P5/S4-g olarak ayarlanır.
    """
    ref_path = Path(reference_manifest_path)
    with open(ref_path, "r", encoding="utf-8") as f:
        ref_manifest = json.load(f)

    new_runs: List[Dict[str, Any]] = []
    for r in ref_manifest["runs"]:
        item = dict(r)
        slv = item["solver"]
        wb = float(item["wall_budget"])
        item["s_max"] = calculate_s_max_fair(slv, wb)
        new_runs.append(item)

    matrix_sha = hashlib.sha256(json.dumps([r["run_key"] for r in new_runs], sort_keys=True).encode()).hexdigest()

    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "stage": STAGE,
        "issue": 166,
        "no_claims": NO_ADVANTAGE_NOTE,
        "solvers": list(ref_manifest["solvers"]),
        "tiers": ref_manifest["tiers"],
        "wall_budgets": ref_manifest["wall_budgets"],
        "seeds": ref_manifest["seeds"],
        "counts": ref_manifest["counts"],
        "step_caps": {
            "rule": "Monotonic perf_counter wall_budget ile aktif durdurma; S_max erken duruşu engelleyecek güvenli yüksek tavanlardır.",
            "values": {
                "adaptive_lns_matched": SAFE_S_MAX_MATCHED,
                "lns_qaoa_3s": SAFE_S_MAX_QAOA_3S,
                "lns_qaoa_10s": SAFE_S_MAX_QAOA_10S,
                "cp_sat": None,
            },
            "note": "Eski 16/40 QAOA erken duruş sınırı ve budama kaynaklı LNS süre aşımı kaldırılmıştır.",
        },
        "weak_initial_solution": ref_manifest["weak_initial_solution"],
        "matching_and_resources": {
            "wall_budgets": [3.0, 10.0],
            "timing_protocol": "Aktif duvar süresi kontrolü (perf_counter) + cost_at_wall telemetrisi",
            "single_worker": 1,
            "thread_limit": 1,
            "rlimit_as_mb": RLIMIT_AS_MB,
            "fail_closed": True,
            "process_timeout": "min(3·W, 120 s)",
            "execution_order": "SEEDED_SHUFFLE",
            "order_seed": s4c.ORDER_SEED,
        },
        "output_paths": {
            "checkpoint_raw": "reports/p5_s4g_raw.jsonl",
            "results_csv": "reports/p5_s4g_results.csv",
            "results_json": "reports/p5_s4g_results.json",
            "preflight_json": "reports/p5_s4g_preflight.json",
            "report_md": "docs/p5/S4G_PREFLIGHT_REPORT.md",
        },
        "matrix_sha256": matrix_sha,
        "runs": new_runs,
    }

    manifest_sha = hashlib.sha256(
        json.dumps({k: v for k, v in manifest.items() if k != "manifest_sha256"}, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    manifest["manifest_sha256"] = manifest_sha

    return manifest


def build_design(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Manifest verisinden dondurulabilir S4-g deney tasarımı dosyasını üretir."""
    design: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "stage": STAGE,
        "issue": 166,
        "no_claims": NO_ADVANTAGE_NOTE,
        "manifest_sha256": manifest["manifest_sha256"],
        "matrix_sha256": manifest["matrix_sha256"],
        "solvers": manifest["solvers"],
        "tiers": manifest["tiers"],
        "wall_budgets": manifest["wall_budgets"],
        "counts": manifest["counts"],
        "step_caps": manifest["step_caps"],
        "weak_initial_solution": manifest["weak_initial_solution"],
        "matching_and_resources": manifest["matching_and_resources"],
        "statistics": {
            "contrasts": [
                ["lns_qaoa", "cp_sat"],
                ["adaptive_lns_matched", "cp_sat"],
                ["lns_qaoa", "adaptive_lns_matched"],
            ],
            "primary_contrast_for_quantum": "lns_qaoa vs adaptive_lns_matched",
            "primary_endpoint": "göreli maliyet farkı Δ = (cost_yöntem − cost_ref)/cost_ref",
            "multiplicity": "birincil aile = 3 karşıtlık × 3 katman = 9 test; Holm-Bonferroni FWER α=0.05",
            "verdicts": ["NOT_WORSE", "WORSE", "INCONCLUSIVE"],
            "forbidden_verdicts": ["quantum advantage", "quantum supremacy", "production ready"],
        },
        "stopping_rules": {
            "preflight_wall_cap": 110.0,
            "main_experiment_authorization": "828 koşuluk ana deney KESİNLİKLE ayrı insan onayı gerektirir.",
            "abort_condition": "RLIMIT_UNAPPLIED veya OOM oranı > %5 -> BLOCKED",
        },
    }
    design_sha = hashlib.sha256(json.dumps(design, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    design["design_sha256"] = design_sha
    return design


def verify_frozen_artifacts(
    manifest_path: Path | str,
    design_path: Path | str,
) -> Dict[str, Any]:
    """Dondurulmuş S4-g manifest ve design dosyalarını bit düzeyinde denetler."""
    m_path, d_path = Path(manifest_path), Path(design_path)
    if not m_path.exists():
        raise FileNotFoundError(f"Manifest dosyası bulunamadı: {m_path}")
    if not d_path.exists():
        raise FileNotFoundError(f"Design dosyası bulunamadı: {d_path}")

    with open(m_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    with open(d_path, "r", encoding="utf-8") as f:
        design = json.load(f)

    # Matrix SHA hesapla
    runs = manifest.get("runs", [])
    run_keys = [r["run_key"] for r in runs]
    calc_matrix_sha = hashlib.sha256(json.dumps(run_keys, sort_keys=True).encode()).hexdigest()

    # Manifest SHA hesapla
    manifest_copy = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    calc_manifest_sha = hashlib.sha256(
        json.dumps(manifest_copy, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()

    # Design SHA hesapla
    design_copy = {k: v for k, v in design.items() if k != "design_sha256"}
    calc_design_sha = hashlib.sha256(
        json.dumps(design_copy, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()

    checks = {
        "manifest_sha_matches_frozen": (manifest.get("manifest_sha256") == FROZEN_MANIFEST_SHA256 == calc_manifest_sha),
        "matrix_sha_matches_frozen": (manifest.get("matrix_sha256") == FROZEN_MATRIX_SHA256 == calc_matrix_sha),
        "design_sha_matches_frozen": (design.get("design_sha256") == FROZEN_DESIGN_SHA256 == calc_design_sha),
        "design_references_correct_manifest": (design.get("manifest_sha256") == manifest.get("manifest_sha256")),
        "design_references_correct_matrix": (design.get("matrix_sha256") == manifest.get("matrix_sha256")),
        "total_runs_count": len(runs) == TOTAL_RUNS,
        "unique_run_keys": len(set(run_keys)) == TOTAL_RUNS,
        "primary_runs_count": sum(1 for r in runs if not r.get("is_timing_replicate")) == TOTAL_PRIMARY_RUNS,
        "timing_replicates_count": sum(1 for r in runs if r.get("is_timing_replicate")) == TOTAL_TIMING_REPLICATES,
        "fair_s_max_all_runs": all(
            r.get("s_max") == calculate_s_max_fair(r["solver"], float(r["wall_budget"]))
            for r in runs
        ),
        "no_old_16_40_caps": not any(
            r["solver"] == SOLVER_LNS_QAOA and r.get("s_max") in (16, 40)
            for r in runs
        ),
        "no_old_7000_22000_caps": not any(
            r["solver"] == SOLVER_LNS_MATCHED and r.get("s_max") in (7000, 22000)
            for r in runs
        ),
    }

    all_passed = all(checks.values())
    return {
        "all_passed": all_passed,
        "status": "PASS" if all_passed else "FAIL",
        "checks": checks,
        "manifest_sha256": calc_manifest_sha,
        "matrix_sha256": calc_matrix_sha,
        "design_sha256": calc_design_sha,
    }


# --------------------------------------------------------------------------------------
# 2. Deney Kaynak ve Süre İhtiyacı Tahmini (Resource Estimation)
# --------------------------------------------------------------------------------------

def estimate_experiment_resources(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """S4-f pilotunda doğrulanmış telemetriye dayanarak tam 828 koşunun kaynak ve süre ihtiyacını hesaplar."""
    runs = manifest.get("runs", [])
    total_runs = len(runs)

    # S4-f pilotunda ampirik ölçülen ortalama proc_wall süreleri:
    # cp_sat: tight=2.76s, standard=6.78s
    # adaptive_lns_matched: tight=3.66s, standard=10.72s (S4-d'de 20.30s idi; %47 tasarruf)
    # lns_qaoa: tight=3.81s, standard=10.99s (tam bütçe, 0 erken duruş)
    unit_seconds = {
        ("cp_sat", "tight"): 2.76,
        ("cp_sat", "standard"): 6.78,
        ("adaptive_lns_matched", "tight"): 3.66,
        ("adaptive_lns_matched", "standard"): 10.72,
        ("lns_qaoa", "tight"): 3.81,
        ("lns_qaoa", "standard"): 10.99,
    }

    by_solver_budget: Dict[Tuple[str, str], int] = {}
    for r in runs:
        k = (r["solver"], r["budget_name"])
        by_solver_budget[k] = by_solver_budget.get(k, 0) + 1

    total_est_seconds = 0.0
    breakdown: Dict[str, Any] = {}

    for (slv, b_name), count in sorted(by_solver_budget.items()):
        unit = unit_seconds.get((slv, b_name), 10.0)
        tot = count * unit
        total_est_seconds += tot
        breakdown[f"{slv}__{b_name}"] = {
            "count": count,
            "mean_proc_wall_seconds": unit,
            "subtotal_seconds": round(tot, 1),
            "subtotal_minutes": round(tot / 60.0, 1),
        }

    # S4-d ile karşılaştırma: S4-d toplam proc_wall süresi ~8,700s idi.
    s4d_total_seconds = 8700.0
    savings_seconds = s4d_total_seconds - total_est_seconds
    savings_pct = (savings_seconds / s4d_total_seconds) * 100.0

    return {
        "total_runs": total_runs,
        "estimated_proc_wall_seconds": round(total_est_seconds, 1),
        "estimated_proc_wall_minutes": round(total_est_seconds / 60.0, 1),
        "estimated_proc_wall_hours": round(total_est_seconds / 3600.0, 2),
        "s4d_baseline_proc_wall_hours": round(s4d_total_seconds / 3600.0, 2),
        "estimated_time_savings_pct": round(savings_pct, 1),
        "cpu_requirement": "Tek çekirdek / tek thread (single worker, single thread; OMP/OPENBLAS=1)",
        "memory_requirement_per_process": f"RLIMIT_AS {RLIMIT_AS_MB} MiB (peak RSS ~90 MiB; 422 MiB güvenlik payı)",
        "disk_requirement_mb": "< 5 MB (JSONL raw ~1.5 MB, CSV ~200 KB, JSON ~500 KB)",
        "min_disk_free_required_gib": round(MIN_REQUIRED_DISK_BYTES / (1024 ** 3), 1),
        "breakdown": breakdown,
    }


# --------------------------------------------------------------------------------------
# 3. Otomatik Ön Kontrol Kapıları (Preflight Gates)
# --------------------------------------------------------------------------------------

def run_preflight_checks(
    manifest_path: Path | str,
    design_path: Path | str,
    checkpoint_dir: Path | str,
) -> Dict[str, Any]:
    """Başlamadan önce 9 kritik kontrolü yapar. Herhangi biri başarısızsa BLOCKED."""
    t0 = time.perf_counter()
    gates: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    # 1. Manifest / Tasarım SHA Bütünlüğü ve s_max Değerleri
    try:
        art_check = verify_frozen_artifacts(manifest_path, design_path)
        gates["frozen_artifacts_verified"] = art_check["all_passed"]
        details["artifacts"] = art_check["checks"]
    except Exception as exc:  # noqa: BLE001
        gates["frozen_artifacts_verified"] = False
        details["artifacts"] = {"error": str(exc)}

    # 2. Disk Alanı Kontrolü (≥ 1 GB)
    chk_dir = Path(checkpoint_dir)
    chk_dir.mkdir(parents=True, exist_ok=True)
    disk_usage = shutil.disk_usage(chk_dir)
    has_disk = disk_usage.free >= MIN_REQUIRED_DISK_BYTES
    gates["disk_space_sufficient"] = has_disk
    details["disk_space"] = {
        "free_bytes": disk_usage.free,
        "free_gib": round(disk_usage.free / (1024 ** 3), 2),
        "required_bytes": MIN_REQUIRED_DISK_BYTES,
        "passed": has_disk,
    }

    # 3. RLIMIT_AS 512 MiB Fail-Closed ve Bellek İzolasyonu
    probe_rlimit = run_isolated_fair_task(
        {"solver": SOLVER_CP_SAT, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5},
        timeout=10.0,
    )
    rlimit_applied = probe_rlimit.get("rlimit_applied_mb") == RLIMIT_AS_MB
    gates["rlimit_512_applied"] = rlimit_applied
    details["rlimit"] = {
        "rlimit_applied_mb": probe_rlimit.get("rlimit_applied_mb"),
        "expected_mb": RLIMIT_AS_MB,
        "status": probe_rlimit.get("status"),
        "vm": probe_rlimit.get("vm"),
    }

    # 4. Tek Worker & Tek Thread Çevre Değişkenleri
    thread_env_ok = (
        ext.THREAD_ENV.get("OPENBLAS_NUM_THREADS") == "1"
        and ext.THREAD_ENV.get("OMP_NUM_THREADS") == "1"
    )
    gates["single_worker_single_thread"] = thread_env_ok
    details["thread_env"] = ext.THREAD_ENV

    # 5. CheckpointStore Atomik Kilit ve Resume Testi (flock ve mükerrer önleme)
    test_chk_file = chk_dir / "_s4g_test_checkpoint.jsonl"
    try:
        if test_chk_file.exists():
            test_chk_file.unlink()
        store = CheckpointStore(test_chk_file)
        test_rec = {
            "run_key": "test_run_01",
            "solver": "cp_sat",
            "is_success": True,
            "objective": 100.0,
        }
        store.append(test_rec)
        # İkinci kez yükle ve oku
        store2 = CheckpointStore(test_chk_file)
        is_completed = store2.is_completed("test_run_01")
        pending = store2.pending([{"run_key": "test_run_01"}, {"run_key": "test_run_02"}])
        rec1 = store2.get("test_run_01")
        record_sha = rec1.get("record_sha256") if rec1 else None
        chk_ok = is_completed and len(pending) == 1 and pending[0]["run_key"] == "test_run_02" and record_sha is not None
        gates["checkpoint_resume_verified"] = chk_ok
        details["checkpoint_test"] = {
            "loaded_completed": is_completed,
            "pending_count": len(pending),
            "record_sha256": record_sha,
            "passed": chk_ok,
        }
    except Exception as exc:  # noqa: BLE001
        gates["checkpoint_resume_verified"] = False
        details["checkpoint_test"] = {"error": str(exc)}
    finally:
        if test_chk_file.exists():
            test_chk_file.unlink()

    # 6. Bağımsız Çözüm Doğrulayıcısı (VALID ve INFEASIBLE testleri)
    p_dict = generate_scaling_instance(60, "LOW", 20261200, "val_test")
    prob = parse_problem_dict(p_dict)
    valid_cand = s4c.construct_weak_initial_solution(prob, strategy="all_drop")
    val_rep = validate_candidate_solution(prob, valid_cand)

    # Geçersiz aday (bilinmeyen kaynak)
    invalid_cand = CandidateAssignment(
        assignment={t: "non_existent_resource" for t in prob.tasks},
        solver_reported_objective=0.0,
        solver_id="bad",
        solver_status="FEASIBLE",
        metadata={},
    )
    inval_rep = validate_candidate_solution(prob, invalid_cand)
    val_ok = (
        val_rep.validation_status == "VALID"
        and val_rep.is_feasible
        and inval_rep.validation_status != "VALID"
    )
    gates["independent_validator_verified"] = val_ok
    details["validator"] = {
        "valid_candidate_status": val_rep.validation_status,
        "invalid_candidate_status": inval_rep.validation_status,
        "passed": val_ok,
    }

    # 7. Zayıf Ortak Başlangıç Çözümü ve LNS Eşleşmesi
    p_matched = run_isolated_fair_task(
        {"solver": SOLVER_LNS_MATCHED, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5, "s_max": 50000},
        timeout=15.0,
    )
    p_qaoa = run_isolated_fair_task(
        {"solver": SOLVER_LNS_QAOA, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5, "s_max": 500},
        timeout=15.0,
    )
    same_init = (
        p_matched.get("initial_assignment_sha256") == p_qaoa.get("initial_assignment_sha256")
        and p_matched.get("initial_objective") == p_qaoa.get("initial_objective")
    )
    gates["weak_initial_solution_matched"] = same_init
    details["initial_solution"] = {
        "matched_sha": p_matched.get("initial_assignment_sha256"),
        "qaoa_sha": p_qaoa.get("initial_assignment_sha256"),
        "matched_cost": p_matched.get("initial_objective"),
        "qaoa_cost": p_qaoa.get("initial_objective"),
        "passed": same_init,
    }

    # 8. Düzeltilmiş Süre Yönetimi ve S_max Entegrasyonu (Adil Duvar Süresi Kontrolü)
    # LNS'in wall_budget dolunca durduğu, adımları bütçeyi aşmadan sonlandırdığı denetlenir
    matched_stopped_wall = p_matched.get("stopped_by_wall_budget", False)
    matched_solve_sec = p_matched.get("solve_seconds", 0.0)
    matched_wall_ok = matched_stopped_wall and (matched_solve_sec <= 0.5 + 0.1)

    # QAOA'nın 16/40 adım kapağına takılmadığı ve wall_budget ile durduğu denetlenir
    qaoa_s_max = p_qaoa.get("s_max_configured", 0)
    qaoa_no_early = not p_qaoa.get("early_stopping_by_step_cap", True)
    qaoa_wall_ok = (qaoa_s_max == SAFE_S_MAX_QAOA_3S) and qaoa_no_early

    timing_wiring_ok = matched_wall_ok and qaoa_wall_ok
    gates["fair_timing_wiring_verified"] = timing_wiring_ok
    details["fair_timing"] = {
        "matched_stopped_by_wall": matched_stopped_wall,
        "matched_solve_seconds": matched_solve_sec,
        "matched_steps_executed": p_matched.get("steps_executed"),
        "matched_budget_overshoot": p_matched.get("budget_overshoot_seconds"),
        "qaoa_s_max_configured": qaoa_s_max,
        "qaoa_early_stopping_by_step_cap": p_qaoa.get("early_stopping_by_step_cap"),
        "qaoa_solve_seconds": p_qaoa.get("solve_seconds"),
        "passed": timing_wiring_ok,
    }

    # 9. Deterministik Tekrarlanabilirlik Testi
    probe1 = run_isolated_fair_task(
        {"solver": SOLVER_CP_SAT, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5},
        timeout=5.0,
    )
    probe2 = run_isolated_fair_task(
        {"solver": SOLVER_CP_SAT, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 0.5},
        timeout=5.0,
    )
    det_ok = (
        probe1.get("objective") == probe2.get("objective")
        and probe1.get("assignment_sha256") == probe2.get("assignment_sha256")
        and probe1.get("is_success") and probe2.get("is_success")
    )
    gates["deterministic_reproducibility"] = det_ok
    details["determinism"] = {
        "obj1": probe1.get("objective"),
        "obj2": probe2.get("objective"),
        "passed": det_ok,
    }

    elapsed = time.perf_counter() - t0
    all_passed = all(gates.values())
    decision = "PASS" if all_passed else "BLOCKED"

    # Kaynak tahminini ekle
    with open(manifest_path, "r", encoding="utf-8") as f:
        mf = json.load(f)
    resource_est = estimate_experiment_resources(mf)

    return {
        "schema_version": SCHEMA_VERSION,
        "stage": STAGE,
        "decision": decision,
        "all_passed": all_passed,
        "gates": gates,
        "details": details,
        "resource_estimation": resource_est,
        "preflight_duration_seconds": round(elapsed, 2),
        "no_claims": NO_ADVANTAGE_NOTE,
    }


# --------------------------------------------------------------------------------------
# 4. Deterministik Hafif Smoke Test (Lightweight Smoke Test)
# --------------------------------------------------------------------------------------

def run_smoke_test(work_dir: Path | str) -> Dict[str, Any]:
    """Her 3 algoritma için 1'er kısa (0.5s) deterministik koşu yaparak uçtan uca hattı doğrular."""
    wdir = Path(work_dir)
    wdir.mkdir(parents=True, exist_ok=True)
    smoke_chk_file = wdir / "_s4g_smoke_raw.jsonl"
    if smoke_chk_file.exists():
        smoke_chk_file.unlink()

    store = CheckpointStore(smoke_chk_file)
    results = []
    t0 = time.perf_counter()

    for solver in (SOLVER_CP_SAT, SOLVER_LNS_MATCHED, SOLVER_LNS_QAOA):
        spec = {
            "solver": solver,
            "n": 60,
            "band": "LOW",
            "seed": 20261200,
            "wall_budget": 0.5,
            "s_max": calculate_s_max_fair(solver, 0.5),
            "weak_init_strategy": "all_drop",
            "run_key": f"smoke_60_LOW_20261200__{solver}__tight__r0",
        }
        res = run_isolated_fair_task(spec, timeout=10.0)
        rec = {
            "run_key": spec["run_key"],
            "solver": solver,
            "is_success": res.get("is_success"),
            "status": res.get("status"),
            "validation_status": res.get("validation_status"),
            "objective": res.get("objective"),
            "solve_seconds": res.get("solve_seconds"),
            "proc_wall": res.get("proc_wall"),
            "startup_overhead_seconds": res.get("startup_overhead_seconds"),
            "budget_overshoot_seconds": res.get("budget_overshoot_seconds"),
        }
        store.append(rec)
        results.append(rec)

    all_valid = all(r.get("validation_status") == "VALID" and r.get("is_success") for r in results)
    elapsed = time.perf_counter() - t0

    if smoke_chk_file.exists():
        smoke_chk_file.unlink()

    return {
        "status": "PASS" if all_valid else "FAIL",
        "smoke_runs_count": len(results),
        "all_valid": all_valid,
        "elapsed_seconds": round(elapsed, 2),
        "results": results,
    }


# --------------------------------------------------------------------------------------
# 5. 828 Koşuluk Ana Deney Yürütücüsü (Execution Engine with Fair Timing)
# --------------------------------------------------------------------------------------

def run_main_experiment(
    manifest_path: Path | str,
    checkpoint_path: Path | str,
    max_wall_seconds: float = MAX_EXPERIMENT_WALL_SECONDS,
    progress_callback: Optional[Any] = None,
) -> Dict[str, Any]:
    """828 koşuluk ana deneyi deterministik manifest sırasıyla ve adil süre yönetimiyle çalıştırır.

    - S4-f adil süre altyapısı (run_isolated_fair_task) kullanır.
    - proc_wall, solve_seconds ve startup_overhead_seconds ayrı telemetri olarak kaydedilir.
    - CheckpointStore flock kilidi ile kesintiden sonra kaldığı yerden devam eder (resume).
    - Çift kayıt üretmez.
    - Başarısız koşuları silmez, gizlemez veya seçerek tekrar çalıştırmaz.
    - Toplam süre sınırı max_wall_seconds aşılınca güvenle durur.
    """
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    runs = manifest["runs"]
    store = CheckpointStore(
        checkpoint_path,
        manifest_sha256=manifest.get("manifest_sha256"),
        matrix_sha256=manifest.get("matrix_sha256"),
    )

    pending_runs = store.pending(runs)
    total_runs = len(runs)
    already_done = total_runs - len(pending_runs)

    t_start = time.perf_counter()
    runs_executed_in_this_session = 0
    errors_in_this_session = 0

    print(f"=== P5/S4-g Ana Deney Başlatılıyor (Adil Süre Yönetimi) ===")
    print(f"Toplam Koşu: {total_runs} | Tamamlanmış: {already_done} | Kalan: {len(pending_runs)}")
    print(f"Checkpoint Dosyası: {checkpoint_path}")

    for idx, run_meta in enumerate(pending_runs, start=already_done + 1):
        elapsed = time.perf_counter() - t_start
        if elapsed >= max_wall_seconds:
            print(f"[UYARI] Maksimum toplam süre ({max_wall_seconds}s) aşıldı! Güvenle durduruluyor.")
            break

        run_key = run_meta["run_key"]
        solver = run_meta["solver"]
        wall_budget = float(run_meta["wall_budget"])
        s_max = run_meta.get("s_max")

        spec = {
            "solver": solver,
            "n": run_meta["n"],
            "band": run_meta["band"],
            "seed": run_meta["seed"],
            "wall_budget": wall_budget,
            "s_max": s_max,
            "weak_init_strategy": "all_drop",
            "run_key": run_key,
        }

        timeout = min(3.0 * wall_budget, 120.0)

        # Alt-süreçte adil süre yönetimiyle koşu
        pay = run_isolated_fair_task(spec, timeout=timeout)

        is_success = (
            pay.get("status") in ("OPTIMAL", "FEASIBLE")
            and pay.get("validation_status") == "VALID"
            and not pay.get("timed_out")
            and pay.get("exit_code") == 0
        )

        rec = {
            "run_key": run_key,
            "instance_id": run_meta["instance_id"],
            "scale_tier": run_meta["scale_tier"],
            "n": run_meta["n"],
            "band": run_meta["band"],
            "seed": run_meta["seed"],
            "solver": solver,
            "budget_name": run_meta["budget_name"],
            "wall_budget": wall_budget,
            "replicate_index": run_meta.get("replicate_index", 0),
            "is_timing_replicate": run_meta.get("is_timing_replicate", False),
            "execution_order": run_meta.get("execution_order", idx),
            "is_success": is_success,
            "status": pay.get("status", "ERROR"),
            "validation_status": pay.get("validation_status", "UNKNOWN"),
            "objective": pay.get("objective"),
            "full_run_objective": pay.get("full_run_objective"),
            "initial_objective": pay.get("initial_objective"),
            "best_bound": pay.get("best_bound"),
            "optimality_gap": pay.get("optimality_gap"),
            "cost_at_wall": pay.get("cost_at_wall"),
            "proc_wall": pay.get("proc_wall"),
            "solve_seconds": pay.get("solve_seconds"),
            "startup_overhead_seconds": pay.get("startup_overhead_seconds"),
            "budget_overshoot_seconds": pay.get("budget_overshoot_seconds"),
            "steps_executed": pay.get("steps_executed", 0),
            "improved_steps": pay.get("improved_steps", 0),
            "s_max_configured": pay.get("s_max_configured"),
            "stopped_by_wall_budget": pay.get("stopped_by_wall_budget", False),
            "step_budget_exhausted": pay.get("step_budget_exhausted", False),
            "early_stopping_by_step_cap": pay.get("early_stopping_by_step_cap", False),
            "rlimit_applied_mb": pay.get("rlimit_applied_mb"),
            "max_rss_mb": pay.get("max_rss_mb"),
            "vm": pay.get("vm"),
            "timed_out": pay.get("timed_out", False),
            "exit_code": pay.get("exit_code", -1),
            "error_class": pay.get("error_class"),
            "error_message": pay.get("error_message"),
        }

        store.append(rec)
        runs_executed_in_this_session += 1
        if not is_success:
            errors_in_this_session += 1

        if progress_callback:
            progress_callback(rec, idx, total_runs)

    all_completed = store.all_records()
    total_elapsed = time.perf_counter() - t_start

    return {
        "status": "COMPLETED" if len(all_completed) == total_runs else "PARTIAL",
        "total_runs": total_runs,
        "completed_runs": len(all_completed),
        "executed_in_this_session": runs_executed_in_this_session,
        "errors_in_this_session": errors_in_this_session,
        "session_wall_seconds": round(total_elapsed, 2),
        "records": all_completed,
    }


# --------------------------------------------------------------------------------------
# 6. İstatistiksel Analiz ve CSV Dışa Aktarımı
# --------------------------------------------------------------------------------------

def compute_experiment_statistics(
    records: Sequence[Dict[str, Any]],
    manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """S4-d istatistik analiz motorunu çalıştırır (Wilcoxon, Bootstrap CI, Holm-Bonferroni)."""
    return s4d.compute_experiment_statistics(records)


def export_results_to_csv(
    records: Sequence[Dict[str, Any]],
    output_path: Path | str,
) -> None:
    """Sonuçları deterministik CSV formatında dışa aktarır."""
    s4d.export_results_to_csv(records, output_path)
