"""P5/S4-d: 828 koşuluk ana deney yürütücüsü, istatistiksel analiz ve raporlama (Issue #166).

S4-a protokolü, S4-b pilotu ve S4-c manifest/tasarım dondurmasını temel alır:
- 120 bağımsız problem (3 katman × 40 seed), 3 algoritma (cp_sat, adaptive_lns_matched, lns_qaoa),
  2 duvar saati bütçesi (3s, 10s), 720 birincil koşu ve 108 süre gürültüsü tekrarı = 828 koşu.
- Başlamadan önce 8 kritik kontrol (RLIMIT_AS 512 MiB, tek worker, tek thread, disk alanı,
  checkpoint/resume, süre sınırı, bağımsız validatör ve S_max eşlemesi) doğrulanır; hata durumunda BLOCKED durulur.
- JSONL kilitli CheckpointStore ile atomik yazma, kesintiden sonra kaldığı yerden devam (resume).
- Çift kayıt üretilmez; başarısız koşular silinmez, gizlenmez veya seçilerek tekrar çalıştırılmaz.
- cost_at_wall ile gerçek proc_wall süreleri ayrı tutulur.
- 120 bağımsız problem istatistiksel birim kabul edilir; tekrarlar bağımsız sayılmaz.
- Wilson %95 GA, eşleşik Wilcoxon işaretli sıra testi, %95 bootstrap medyan farkı GA, Holm-Bonferroni FWER α=0.05.
- Kuantum avantajı veya üretime hazırlık iddiası KESİNLİKLE YOKTUR.
- lns_qaoa yerel CPU durum-vektörü simülatörüdür (QPU değildir).
- H4.2, experiments/m3 ve önceki ham deney verileri korunur.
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
from qit_solver.model import parse_problem_dict
from qit_solver.scaling_generator import generate_scaling_instance
from qit_solver.validator import CandidateAssignment, validate_candidate_solution

SCHEMA_VERSION = "p5_s4d.v1"

# Dondurulmuş SHA-256 değerleri (S4-c dondurması ile birebir aynı)
FROZEN_MANIFEST_SHA256 = "99b447798e65b440b010bb59f79b8fd8df361e9318863d0533db8a08c0407878"
FROZEN_MATRIX_SHA256 = "9ee06c1cbb15ce2c6dfceeae853c6ba9a1ca943ac307bc120ffe39d04d668ad1"
FROZEN_DESIGN_SHA256 = "b1c68cce1bd72261921d6619a424e15427530b35b40462ff96b00fda4a7afef6"

SOLVER_CP_SAT = s4c.SOLVER_CP_SAT
SOLVER_LNS_MATCHED = s4c.SOLVER_LNS_MATCHED
SOLVER_LNS_QAOA = s4c.SOLVER_LNS_QAOA
SOLVERS = s4c.SOLVERS

TIERS = s4c.TIERS
WALL_BUDGETS = s4c.WALL_BUDGETS
PRIMARY_CONTRASTS = s4c.PRIMARY_CONTRASTS

RLIMIT_AS_MB = s4c.RLIMIT_AS_MB
TOTAL_RUNS = s4c.TOTAL_RUNS
TOTAL_PRIMARY_RUNS = s4c.TOTAL_PRIMARY_RUNS
TOTAL_TIMING_REPLICATES = s4c.TOTAL_TIMING_REPLICATES

MAX_EXPERIMENT_WALL_SECONDS = 86400.0  # 24 saat üst sınır
MIN_REQUIRED_DISK_BYTES = 1024 * 1024 * 1024  # 1.0 GB

ALLOWED_VERDICTS = s4a.ALLOWED_VERDICTS
NO_ADVANTAGE_NOTE = s4c.NO_ADVANTAGE_NOTE


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# --------------------------------------------------------------------------------------
# 1. Manifest ve Tasarım Bütünlüğü Doğrulaması
# --------------------------------------------------------------------------------------

def verify_frozen_artifacts(
    manifest_path: Path | str,
    design_path: Path | str,
) -> Dict[str, Any]:
    """S4-c dondurulmuş manifest ve tasarım belirtiminin SHA-256 bütünlüğünü doğrular."""
    manifest_p = Path(manifest_path)
    design_p = Path(design_path)

    if not manifest_p.exists():
        raise FileNotFoundError(f"Manifest dosyası bulunamadı: {manifest_p}")
    if not design_p.exists():
        raise FileNotFoundError(f"Design dosyası bulunamadı: {design_p}")

    with open(manifest_p, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    with open(design_p, "r", encoding="utf-8") as f:
        design = json.load(f)

    # Manifest SHA doğrulaması
    m_clean = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    calc_manifest_sha = _sha(m_clean)

    # Matrix SHA doğrulaması
    calc_matrix_sha = _sha([r["run_key"] for r in manifest["runs"]])

    # Design SHA doğrulaması
    d_clean = {k: v for k, v in design.items() if k != "design_sha256"}
    calc_design_sha = _sha(d_clean)

    checks = {
        "manifest_sha_matches_frozen": calc_manifest_sha == FROZEN_MANIFEST_SHA256,
        "manifest_sha_matches_file": manifest.get("manifest_sha256") == FROZEN_MANIFEST_SHA256,
        "matrix_sha_matches_frozen": calc_matrix_sha == FROZEN_MATRIX_SHA256,
        "matrix_sha_matches_file": manifest.get("matrix_sha256") == FROZEN_MATRIX_SHA256,
        "design_sha_matches_frozen": calc_design_sha == FROZEN_DESIGN_SHA256,
        "design_sha_matches_file": design.get("design_sha256") == FROZEN_DESIGN_SHA256,
        "total_runs_count": len(manifest.get("runs", [])) == TOTAL_RUNS,
        "primary_runs_count": sum(1 for r in manifest.get("runs", []) if not r.get("is_timing_replicate")) == TOTAL_PRIMARY_RUNS,
        "timing_replicates_count": sum(1 for r in manifest.get("runs", []) if r.get("is_timing_replicate")) == TOTAL_TIMING_REPLICATES,
        "unique_instances_count": len({r["instance_id"] for r in manifest.get("runs", [])}) == 120,
    }

    all_passed = all(checks.values())
    return {
        "all_passed": all_passed,
        "status": "PASS" if all_passed else "FAIL",
        "checks": checks,
        "manifest_sha256": calc_manifest_sha,
        "matrix_sha256": calc_matrix_sha,
        "design_sha256": calc_design_sha,
        "manifest": manifest,
        "design": design,
    }


# --------------------------------------------------------------------------------------
# 2. Başlama Öncesi Kritik Kontroller (Preflight Gates)
# --------------------------------------------------------------------------------------

def run_preflight_checks(
    manifest_path: Path | str,
    design_path: Path | str,
    checkpoint_dir: Path | str,
) -> Dict[str, Any]:
    """Başlamadan önce 8 kritik kontrolü yapar. Herhangi biri başarısızsa BLOCKED."""
    t0 = time.perf_counter()
    gates: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    # 1. Manifest / Tasarım SHA Bütünlüğü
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

    # 3. RLIMIT_AS 512 MiB Fail-Closed ve Tek Worker/Thread İzolasyonu
    probe_rlimit = s4c.run_isolated_task(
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

    # 5. CheckpointStore Atomik Kilit ve Resume Testi
    try:
        resume_res = s4c.run_interruption_resume_test(chk_dir)
        gates["checkpoint_resume_verified"] = resume_res.get("status") == "PASS" and resume_res.get("resume_successful", False)
        details["checkpoint_test"] = resume_res
    except Exception as exc:  # noqa: BLE001
        gates["checkpoint_resume_verified"] = False
        details["checkpoint_test"] = {"error": str(exc)}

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
    p_matched = s4c.run_isolated_task(
        {"solver": SOLVER_LNS_MATCHED, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 1.5, "s_max": 2500},
        timeout=15.0,
    )
    p_qaoa = s4c.run_isolated_task(
        {"solver": SOLVER_LNS_QAOA, "n": 60, "band": "LOW", "seed": 20261200, "wall_budget": 1.5, "s_max": 6},
        timeout=20.0,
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
    }

    # 8. S_max Adım Sınırının Erken Durdurmadığı ve cost_at_wall Denetimi
    matched_cap_check = p_matched.get("step_cap_check", {})
    stopped_by_wall = matched_cap_check.get("stopped_by_wall_clock", False)
    overshoot_excluded = matched_cap_check.get("overshoot_excluded_steps", 0) > 0
    cap_ok = stopped_by_wall or overshoot_excluded
    gates["s_max_cap_verified"] = cap_ok
    details["step_cap"] = matched_cap_check

    elapsed = time.perf_counter() - t0
    all_passed = all(gates.values())
    decision = "PASS" if all_passed else "BLOCKED"

    return {
        "schema_version": SCHEMA_VERSION,
        "stage": "P5/S4-d Preflight",
        "decision": decision,
        "all_passed": all_passed,
        "gates": gates,
        "details": details,
        "preflight_duration_seconds": round(elapsed, 2),
        "no_claims": NO_ADVANTAGE_NOTE,
    }


# --------------------------------------------------------------------------------------
# 3. 828 Koşuluk Ana Deney Yürütücüsü (Execution Engine with Resume)
# --------------------------------------------------------------------------------------

def run_main_experiment(
    manifest_path: Path | str,
    checkpoint_path: Path | str,
    max_wall_seconds: float = MAX_EXPERIMENT_WALL_SECONDS,
    progress_callback: Optional[Any] = None,
) -> Dict[str, Any]:
    """828 koşuluk ana deneyi deterministik manifest sırasıyla çalıştırır.

    - Kesintiden sonra kaldığı yerden devam eder (resume).
    - Çift kayıt üretmez.
    - Başarısız koşuları silmez, gizlemez veya seçerek tekrar çalıştırmaz.
    - cost_at_wall ve proc_wall ayrı kaydedilir.
    - Toplam süre sınırı max_wall_seconds (24 saat) aşılınca güvenle durur.
    """
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    runs = manifest["runs"]
    store = s4c.CheckpointStore(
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

    print(f"=== P5/S4-d Ana Deney Başlatılıyor ===")
    print(f"Toplam Koşu: {total_runs} | Tamamlanmış: {already_done} | Kalan: {len(pending_runs)}")
    print(f"Checkpoint Dosyası: {checkpoint_path}")

    for idx, run_meta in enumerate(pending_runs, start=already_done + 1):
        # Toplam süre kontrolü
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

        # Süreç timeout tavanı: min(3·W, 120s)
        timeout = min(3.0 * wall_budget, 120.0)

        # Alt-süreçte izole koşu
        pay = s4c.run_isolated_task(spec, timeout=timeout)

        # Başarı durumu
        is_success = (
            pay.get("status") in ("OPTIMAL", "FEASIBLE")
            and pay.get("validation_status") == "VALID"
            and not pay.get("timed_out")
            and pay.get("exit_code") == 0
        )

        # Checkpoint kaydı
        rec = {
            "run_key": run_key,
            "execution_order": run_meta["execution_order"],
            "instance_id": run_meta["instance_id"],
            "scale_tier": run_meta["scale_tier"],
            "n": run_meta["n"],
            "band": run_meta["band"],
            "seed": run_meta["seed"],
            "solver": solver,
            "budget_name": run_meta["budget_name"],
            "wall_budget": wall_budget,
            "replicate_index": run_meta["replicate_index"],
            "is_timing_replicate": run_meta["is_timing_replicate"],
            "s_max": s_max,
            "status": pay.get("status", "UNKNOWN"),
            "validation_status": pay.get("validation_status", "UNKNOWN"),
            "objective": pay.get("objective"),
            "full_run_objective": pay.get("full_run_objective"),
            "initial_objective": pay.get("initial_objective"),
            "initial_assignment_sha256": pay.get("initial_assignment_sha256"),
            "neighborhood_trace_sha256": pay.get("neighborhood_trace_sha256"),
            "generation_seconds": pay.get("generation_seconds"),
            "init_wall": pay.get("init_wall"),
            "solve_seconds": pay.get("solve_seconds"),
            "proc_wall": pay.get("proc_wall"),
            "timed_out": pay.get("timed_out", False),
            "exit_code": pay.get("exit_code"),
            "error_class": pay.get("error_class"),
            "error_message": pay.get("error_message"),
            "cost_at_wall": pay.get("cost_at_wall"),
            "step_cap_check": pay.get("step_cap_check"),
            "computation_cost": pay.get("computation_cost"),
            "vm": pay.get("vm"),
            "max_rss_mb": pay.get("max_rss_mb"),
            "is_success": is_success,
            "timestamp": time.time(),
        }

        # Atomik append
        store.append(rec)
        runs_executed_in_this_session += 1
        if not is_success:
            errors_in_this_session += 1

        cost_val = rec.get("objective")
        c_wall = rec.get("cost_at_wall") or {}
        used_t = c_wall.get("used_time", rec.get("solve_seconds"))
        proc_w = rec.get("proc_wall")

        if progress_callback:
            progress_callback(idx, total_runs, rec)
        elif idx % 20 == 0 or idx == total_runs or not is_success:
            print(
                f"[{idx}/{total_runs}] {run_key} | {solver} | b={wall_budget}s | "
                f"st={rec['status']} val={rec['validation_status']} obj={cost_val} "
                f"used={round(used_t, 3) if used_t else '-'}s proc={round(proc_w, 3) if proc_w else '-'}s"
            )

    total_elapsed = time.perf_counter() - t_start
    all_records = store.all_records()

    return {
        "total_manifest_runs": total_runs,
        "completed_runs": len(all_records),
        "executed_in_this_session": runs_executed_in_this_session,
        "errors_in_this_session": errors_in_this_session,
        "total_elapsed_seconds": round(total_elapsed, 2),
        "is_fully_completed": len(all_records) == total_runs,
    }


# --------------------------------------------------------------------------------------
# 4. İstatistiksel Analiz ve Hipotez Testleri
# --------------------------------------------------------------------------------------

def compute_experiment_statistics(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """120 bağımsız problemi birincil istatistiksel birim kabul ederek analiz yapar.

    - Replicate index == 0 birincil analiz için kullanılır (720 koşu).
    - Replicate index > 0 (108 koşu) süre gürültüsü ve tekrarlanabilirlik için analiz edilir.
    - Başarısız koşular ITT yaklaşımıyla ortak başlangıç çözümü maliyetine impute edilir.
    - Göreli maliyet farkı: Δ = (cost_yöntem − cost_ref) / cost_ref.
    - Holm-Bonferroni FWER α=0.05 düzeltmesi uygulanır (m=9 birincil hipotez).
    - Wilson %95 GA başarı oranları için hesaplanır.
    - Bootstrap %95 medyan farkı GA hesaplanır.
    """
    primary_records = [r for r in records if not r.get("is_timing_replicate")]
    timing_records = [r for r in records if r.get("is_timing_replicate")]

    # 1. Başarı Oranları
    solver_success: Dict[str, Any] = {}
    for solver in SOLVERS:
        s_recs = [r for r in primary_records if r["solver"] == solver]
        succ = [r for r in s_recs if r.get("is_success")]
        ci = s4a.wilson_ci(len(succ), len(s_recs))
        solver_success[solver] = {
            "total_runs": len(s_recs),
            "successful_runs": len(succ),
            "success_rate": round(len(succ) / len(s_recs), 4) if s_recs else 0.0,
            "wilson_ci_95": [round(ci[0], 4), round(ci[1], 4)] if ci else None,
        }

    # 2. Problem Başına Eşleştirme (Primary 720 runs)
    # Key: (instance_id, budget_name) -> {solver: record}
    paired_grid: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]] = {}
    for r in primary_records:
        k = (r["instance_id"], r["budget_name"])
        if k not in paired_grid:
            paired_grid[k] = {}
        paired_grid[k][r["solver"]] = r

    # 3. Hücre Bazında Karşılaştırmalı Analiz
    # primary_contrasts: (lns_qaoa, cp_sat), (adaptive_lns_matched, cp_sat), (lns_qaoa, adaptive_lns_matched)
    cells_analysis: List[Dict[str, Any]] = []

    for budget_info in WALL_BUDGETS:
        b_name = budget_info["name"]
        b_sec = budget_info["seconds"]
        for tier_info in TIERS:
            t_name = tier_info["name"]

            # Bu katman ve bütçeye ait örnekler (40 bağımsız örnek)
            tier_instances = [
                (inst_id, b_name)
                for (inst_id, b), _ in paired_grid.items()
                if b == b_name and inst_id.startswith(f"{t_name}_")
            ]

            for s_test, s_ref in PRIMARY_CONTRASTS:
                diffs: List[float] = []
                abs_diffs: List[float] = []
                ties = 0

                for pair_key in tier_instances:
                    solvers_data = paired_grid[pair_key]
                    rec_test = solvers_data.get(s_test, {})
                    rec_ref = solvers_data.get(s_ref, {})

                    # ITT İmputasyonu: Başarısız koşu başlangıç maliyeti (initial_objective) alır
                    init_cost = rec_test.get("initial_objective") or rec_ref.get("initial_objective") or 1000.0
                    cost_test = s4a.impute_failure(rec_test, init_cost)
                    cost_ref = s4a.impute_failure(rec_ref, init_cost)

                    # Göreli maliyet farkı: Δ = (cost_test - cost_ref) / cost_ref
                    if cost_ref > 0:
                        delta = (cost_test - cost_ref) / cost_ref
                    else:
                        delta = 0.0

                    diffs.append(delta)
                    abs_diffs.append(cost_test - cost_ref)
                    if abs(cost_test - cost_ref) < 1e-9:
                        ties += 1

                n_samples = len(diffs)
                tie_r = ties / n_samples if n_samples else 0.0

                # İstatistiksel Testler
                wilc_p = s4a.wilcoxon_signed_rank_p(diffs)
                boot_ci = s4a.bootstrap_median_ci(diffs)

                med_diff = d.percentile(diffs, 0.5)
                q1_diff = d.percentile(diffs, 0.25)
                q3_diff = d.percentile(diffs, 0.75)
                p95_diff = d.percentile(diffs, 0.95)

                cells_analysis.append({
                    "budget_name": b_name,
                    "wall_budget": b_sec,
                    "scale_tier": t_name,
                    "contrast": f"{s_test}_vs_{s_ref}",
                    "test_solver": s_test,
                    "ref_solver": s_ref,
                    "n_instances": n_samples,
                    "tie_count": ties,
                    "tie_rate": round(tie_r, 4),
                    "raw_p_value": wilc_p,
                    "relative_diff": {
                        "median": round(med_diff, 5) if med_diff is not None else None,
                        "iqr": round(q3_diff - q1_diff, 5) if q1_diff is not None and q3_diff is not None else None,
                        "q1": round(q1_diff, 5) if q1_diff is not None else None,
                        "q3": round(q3_diff, 5) if q3_diff is not None else None,
                        "p95": round(p95_diff, 5) if p95_diff is not None else None,
                    },
                    "bootstrap_median_ci_95": [round(boot_ci[0], 5), round(boot_ci[1], 5)] if boot_ci else None,
                })

    # 4. Çoklu Hipotez Düzeltmesi (Holm-Bonferroni)
    # Birincil aile: standard bütçe (10s) altındaki 9 test (3 katman × 3 karşıtlık)
    primary_family = [c for c in cells_analysis if c["budget_name"] == "standard"]
    primary_pvals = [c["raw_p_value"] for c in primary_family]
    holm_pvals = s4a.holm_adjust(primary_pvals)

    for cell, h_p in zip(primary_family, holm_pvals):
        cell["adjusted_p_value"] = h_p
        cell["adjustment_method"] = "Holm-Bonferroni (FWER alpha=0.05)"
        ci_upper = cell["bootstrap_median_ci_95"][1] if cell["bootstrap_median_ci_95"] else None
        # Hücre hükmü
        verdict = s4a.verdict_for_cell(
            diffs=[cell["relative_diff"]["median"]] if cell["relative_diff"]["median"] is not None else [],
            holm_p=h_p,
            ci_upper=ci_upper,
        )
        cell["verdict"] = verdict

    # İkincil aile: tight bütçe (3s) altındaki 9 test (BH FDR q=0.05)
    secondary_family = [c for c in cells_analysis if c["budget_name"] == "tight"]
    sec_pvals = [c["raw_p_value"] for c in secondary_family]
    bh_pvals = s4a.bh_adjust(sec_pvals)

    for cell, bh_p in zip(secondary_family, bh_pvals):
        cell["adjusted_p_value"] = bh_p
        cell["adjustment_method"] = "Benjamini-Hochberg (FDR q=0.05, exploratory)"
        ci_upper = cell["bootstrap_median_ci_95"][1] if cell["bootstrap_median_ci_95"] else None
        verdict = s4a.verdict_for_cell(
            diffs=[cell["relative_diff"]["median"]] if cell["relative_diff"]["median"] is not None else [],
            holm_p=bh_p,
            ci_upper=ci_upper,
        )
        cell["verdict"] = verdict

    # 5. Süre Gürültüsü Tekrar Analizi (Timing Replicates - 108 runs)
    # 6 seed × 3 katman × 3 algoritma × 3 tekrar (r0, r1, r2)
    timing_analysis: Dict[str, Any] = {}
    if timing_records:
        timing_by_group: Dict[str, List[float]] = {}
        for r in records:
            if r.get("budget_name") == "standard" and r.get("seed") in s4c.seed_list(s4c.TIMING_REPLICATE_SEEDS):
                grp_k = f"{r['solver']}__{r['scale_tier']}"
                c_wall = r.get("cost_at_wall") or {}
                used_t = c_wall.get("used_time") or r.get("solve_seconds") or r.get("proc_wall") or 0.0
                if grp_k not in timing_by_group:
                    timing_by_group[grp_k] = []
                timing_by_group[grp_k].append(float(used_t))

        grp_summary = {}
        for grp, times in timing_by_group.items():
            valid_times = [t for t in times if t is not None and not math.isnan(t)]
            mean_t = sum(valid_times) / len(valid_times) if valid_times else 0.0
            variance = sum((t - mean_t) ** 2 for t in valid_times) / (len(valid_times) - 1) if len(valid_times) > 1 else 0.0
            std_t = math.sqrt(variance)
            cv = (std_t / mean_t) if mean_t > 0 else 0.0
            grp_summary[grp] = {
                "n_runs": len(valid_times),
                "mean_seconds": round(mean_t, 3),
                "std_seconds": round(std_t, 3),
                "cv_percent": round(cv * 100, 2),
            }
        timing_analysis = {
            "total_timing_runs": len(timing_records),
            "groups": grp_summary,
            "conclusion": "Tekrarlar süre gürültüsü değerlendirmesi içindir; bağımsız örnek sayılmamıştır.",
        }

    # 6. Telemetri Özeti
    telemetry = format_solver_telemetry_safe(records)

    return {
        "schema_version": SCHEMA_VERSION,
        "total_runs_analyzed": len(records),
        "primary_runs_analyzed": len(primary_records),
        "timing_runs_analyzed": len(timing_records),
        "solver_success": solver_success,
        "cells_analysis": cells_analysis,
        "timing_analysis": timing_analysis,
        "telemetry": telemetry,
        "no_claims": NO_ADVANTAGE_NOTE,
    }


def format_solver_telemetry_safe(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """CP-SAT, klasik LNS ve LNS+QAOA için süre ve hesaplama maliyetlerini güvenle özetler."""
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
        solve_times = [float(r["solve_seconds"]) for r in recs if r.get("solve_seconds") is not None]
        used_times = []
        for r in recs:
            cw = r.get("cost_at_wall") or {}
            ut = cw.get("used_time") or r.get("solve_seconds") or r.get("proc_wall")
            if ut is not None:
                used_times.append(float(ut))
        proc_walls = [float(r["proc_wall"]) for r in recs if r.get("proc_wall") is not None]

        solver_data: Dict[str, Any] = {
            "total_runs": len(recs),
            "valid_runs": len(valid_recs),
            "validation_rate": round(len(valid_recs) / len(recs), 4) if recs else 0.0,
            "wall_time": {
                "used_time_mean": round(sum(used_times) / len(used_times), 3) if used_times else 0.0,
                "used_time_max": round(max(used_times), 3) if used_times else 0.0,
                "solve_seconds_mean": round(sum(solve_times) / len(solve_times), 3) if solve_times else 0.0,
                "proc_wall_mean": round(sum(proc_walls) / len(proc_walls), 3) if proc_walls else 0.0,
            },
        }

        if solver == SOLVER_CP_SAT:
            gaps = [r["optimality_gap"] for r in recs if r.get("optimality_gap") is not None]
            solver_data["computational_cost"] = {
                "mean_optimality_gap": round(sum(gaps) / len(gaps), 4) if gaps else None,
                "optimality_proven_rate": round(sum(1 for r in recs if r.get("status") == "OPTIMAL") / len(recs), 4),
                "subsolver_type": "cp_sat_native",
            }
        elif solver == SOLVER_LNS_MATCHED:
            steps_exec = [(r.get("computation_cost") or {}).get("steps_executed") or r.get("steps_executed") or 0 for r in recs]
            improved = [(r.get("computation_cost") or {}).get("improved_steps") or r.get("improved_steps") or 0 for r in recs]
            solver_data["computational_cost"] = {
                "mean_steps_executed": round(sum(steps_exec) / len(steps_exec), 1) if steps_exec else 0.0,
                "mean_improved_steps": round(sum(improved) / len(improved), 1) if improved else 0.0,
                "subsolver_type": "cp_sat_subproblems",
                "step_cap_not_stopping_early": all(
                    (r.get("step_cap_check") or {}).get("stopped_by_wall_clock", False)
                    for r in recs if r.get("step_cap_check") is not None
                ),
            }
        elif solver == SOLVER_LNS_QAOA:
            steps_exec = [(r.get("computation_cost") or {}).get("steps_executed") or r.get("steps_executed") or 0 for r in recs]
            improved = [(r.get("computation_cost") or {}).get("improved_steps") or r.get("improved_steps") or 0 for r in recs]
            solver_data["computational_cost"] = {
                "mean_steps_executed": round(sum(steps_exec) / len(steps_exec), 1) if steps_exec else 0.0,
                "mean_improved_steps": round(sum(improved) / len(improved), 1) if improved else 0.0,
                "subsolver_type": "qaoa_statevector_cpu_1024shots",
                "note": "Duvar süresi yerel CPU durum-vektörü simülasyon maliyetidir; QPU süresi değildir.",
            }

        summary[solver] = solver_data

    return summary


# --------------------------------------------------------------------------------------
# 5. CSV ve Rapor Çıktıları
# --------------------------------------------------------------------------------------

def export_results_to_csv(records: Sequence[Dict[str, Any]], csv_path: Path | str) -> None:
    """Koşu kayıtlarını düzleştirilmiş CSV tablosu olarak yazar."""
    fieldnames = [
        "run_key", "execution_order", "instance_id", "scale_tier", "n", "band", "seed",
        "solver", "budget_name", "wall_budget", "replicate_index", "is_timing_replicate",
        "status", "validation_status", "is_success", "objective", "initial_objective",
        "cost_at_wall_used_time", "proc_wall", "solve_seconds", "steps_executed",
        "improved_steps", "step_cap_stopped_by_wall", "initial_assignment_sha256",
        "neighborhood_trace_sha256",
    ]

    p = Path(csv_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            c_wall = r.get("cost_at_wall") or {}
            cap = r.get("step_cap_check") or {}
            row = {
                "run_key": r.get("run_key"),
                "execution_order": r.get("execution_order"),
                "instance_id": r.get("instance_id"),
                "scale_tier": r.get("scale_tier"),
                "n": r.get("n"),
                "band": r.get("band"),
                "seed": r.get("seed"),
                "solver": r.get("solver"),
                "budget_name": r.get("budget_name"),
                "wall_budget": r.get("wall_budget"),
                "replicate_index": r.get("replicate_index"),
                "is_timing_replicate": r.get("is_timing_replicate"),
                "status": r.get("status"),
                "validation_status": r.get("validation_status"),
                "is_success": r.get("is_success"),
                "objective": r.get("objective"),
                "initial_objective": r.get("initial_objective"),
                "cost_at_wall_used_time": c_wall.get("used_time"),
                "proc_wall": r.get("proc_wall"),
                "solve_seconds": r.get("solve_seconds"),
                "steps_executed": (r.get("computation_cost") or {}).get("steps_executed"),
                "improved_steps": (r.get("computation_cost") or {}).get("improved_steps"),
                "step_cap_stopped_by_wall": cap.get("stopped_by_wall_clock"),
                "initial_assignment_sha256": r.get("initial_assignment_sha256"),
                "neighborhood_trace_sha256": r.get("neighborhood_trace_sha256"),
            }
            writer.writerow(row)
