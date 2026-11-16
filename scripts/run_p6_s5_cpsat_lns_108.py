#!/usr/bin/env python3
"""
QIT P6/S5/S2 — CP-SAT ve Adaptive LNS (Matched) 108 Koşuluk Karşılaştırma Altyapısı.

Kapsam ve İlkeler:
1. İki Eksenli Tohumlama Protokolü:
   - Eksen 1: Problem Örneği Tohumu (S_instance; 101, 102, 103). Problem matrislerini, maliyetleri,
     kapasiteleri ve uygunluk kısıtlarını deterministik olarak şekillendirir.
   - Eksen 2: Çözücü Tohumu (S_solver; 42, 52). CP-SAT (random_seed) ve Adaptive LNS (seed) dahili
     arama rassallığını kontrol eder.
2. Eşleşen Örnek (Matched Instance) İlkesi:
   - Her (ölçek, profil, instance_seed) üçlüsü için tek bir problem örneği üretilir ve SHA-256 özeti dondurulur.
   - Toplam 3 ölçek * 3 profil * 3 instance_seed = 27 tekil problem örneği.
   - Hem CP-SAT hem de Adaptive LNS birebir aynı girdi örneğini ve SHA-256 özetini çözer.
3. Deney Matrisi (108 Koşu):
   - Ölçekler: n = 20, 40, 60 (3 ölçek)
   - Zorluk Profilleri: "balanced", "tight_constrained", "heterogeneous_bottleneck" (3 profil)
   - Problem Tohumları: 101, 102, 103 (3 tohum)
   - Çözücü Tohumları: 42, 52 (2 tohum)
   - Çözücüler: CP-SAT, Adaptive LNS (Matched) (2 çözücü)
   - Toplam: 3 * 3 * 3 * 2 * 2 = 108 planlanan koşu.
4. Güvenlik ve Yetkilendirme Kapısı:
   - 108 koşuluk deney BLOCKED / AWAITING_HUMAN_APPROVAL durumundadır.
   - Mock ve dry-run dışındaki gerçek çalıştırma insan onayı ve --authorize-run bayrağı gerektirir.
   - Testler gerçek çözücü çalıştırmaz; sentetik ve mock mekanizmalarını kullanır.
   - Anti-elevation katı kuralı: Adaptive LNS asla PROVEN_OPTIMAL olamaz.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)
from qit_solver.p6_s5_generator import (
    P6_S5_S2_INSTANCE_SEEDS,
    P6_S5_S2_PROFILES,
    P6_S5_S2_SCALES,
    P6_S5_S2_SOLVER_SEEDS,
    P6_S5_S2_SOLVERS,
    compute_problem_sha256,
    generate_108_experiment_matrix,
    generate_108_problem_instances,
    make_cra_two_axis_problem,
)

# S2-01: Kanonik Gerçek vs Sentetik Mock Dosya Adları ve Kanıt Sınıfı Sabitleri
CANONICAL_REAL_JSON = "p6_s5_s2_108_benchmark.json"
CANONICAL_REAL_CSV = "p6_s5_s2_108_benchmark.csv"
CANONICAL_REAL_MD = "p6_s5_s2_108_benchmark.md"
CANONICAL_REAL_FILENAMES = (CANONICAL_REAL_JSON, CANONICAL_REAL_CSV, CANONICAL_REAL_MD)

CANONICAL_MOCK_JSON = "p6_s5_s2_108_benchmark_mock.json"
CANONICAL_MOCK_CSV = "p6_s5_s2_108_benchmark_mock.csv"
CANONICAL_MOCK_MD = "p6_s5_s2_108_benchmark_mock.md"
CANONICAL_MOCK_FILENAMES = (CANONICAL_MOCK_JSON, CANONICAL_MOCK_CSV, CANONICAL_MOCK_MD)

SYNTHETIC_MOCK_EVIDENCE_CLASS = "SYNTHETIC_MOCK / NO_REAL_NETWORK_EVIDENCE"


class ExperimentAuthorizationError(PermissionError):
    """108 koşuluk deney açık insan onayı olmadan çalıştırılamaz."""
    pass


def build_108_experiment_plan(
    scales: Tuple[int, ...] = P6_S5_S2_SCALES,
    profiles: Tuple[str, ...] = P6_S5_S2_PROFILES,
    instance_seeds: Tuple[int, ...] = P6_S5_S2_INSTANCE_SEEDS,
    solver_seeds: Tuple[int, ...] = P6_S5_S2_SOLVER_SEEDS,
    solvers: Tuple[Tuple[str, str], ...] = P6_S5_S2_SOLVERS,
) -> Dict[str, Any]:
    """108 koşuluk deney planını ve 27 problem örneğinin metaverilerini oluşturur."""
    instances: Dict[str, Dict[str, Any]] = {}
    for n in scales:
        for prof in profiles:
            for s_inst in instance_seeds:
                prob = make_cra_two_axis_problem(num_tasks=n, profile=prof, instance_seed=s_inst)
                prob_id = prob["problem_id"]
                instances[prob_id] = {
                    "problem_id": prob_id,
                    "n_tasks": n,
                    "profile": prof,
                    "instance_seed": s_inst,
                    "sha256": prob["sha256"],
                    "problem_dict": prob,
                }

    matrix: List[Dict[str, Any]] = []
    run_idx = 1
    for n in scales:
        for prof in profiles:
            for s_inst in instance_seeds:
                prob_id = f"cra_n{n:02d}_{prof}_inst{s_inst}"
                for s_solver in solver_seeds:
                    for s_id, s_lbl in solvers:
                        matrix.append({
                            "run_index": run_idx,
                            "problem_id": prob_id,
                            "n_tasks": n,
                            "difficulty_profile": prof,
                            "instance_seed": s_inst,
                            "solver": s_id,
                            "solver_label": s_lbl,
                            "solver_seed": s_solver,
                        })
                        run_idx += 1

    return {
        "num_scales": len(scales),
        "num_profiles": len(profiles),
        "num_instance_seeds": len(instance_seeds),
        "num_solver_seeds": len(solver_seeds),
        "num_solvers": len(solvers),
        "total_instances": len(instances),
        "total_runs": len(matrix),
        "instances": instances,
        "matrix": matrix,
    }


def generate_mock_run_result(
    record_plan: Dict[str, Any],
    problem_dict: Dict[str, Any],
    time_limit: float = 5.0,
    fail_injection: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministik sentetik mock sonucu üretir (gerçek çözücü çalıştırmaz).
    Regresyon testleri ve kuru çalışma kontrolleri için kullanılır.
    """
    prob_id = record_plan["problem_id"]
    n_tasks = record_plan["n_tasks"]
    prof = record_plan["difficulty_profile"]
    inst_seed = record_plan["instance_seed"]
    s_id = record_plan["solver"]
    s_lbl = record_plan["solver_label"]
    s_seed = record_plan["solver_seed"]
    inst_sha256 = problem_dict["sha256"]

    if fail_injection == "timeout":
        return {
            "problem_id": prob_id,
            "instance_seed": inst_seed,
            "instance_sha256": inst_sha256,
            "n_tasks": n_tasks,
            "difficulty_profile": prof,
            "solver": s_id,
            "solver_label": s_lbl,
            "solver_seed": s_seed,
            "status_code": 504,
            "is_feasible": False,
            "validation_status": "TIMEOUT",
            "solver_status": "TIMEOUT",
            "proof_status": "NONE",
            "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
            "cost": None,
            "solver_wall_seconds": time_limit,
            "http_latency_ms": (time_limit + 0.5) * 1000.0,
            "real_uvicorn_latency_ms": "NOT_RUN",
            "testclient_latency_ms": (time_limit + 0.5) * 1000.0,
            "timed_out": True,
            "error_code": "SOLVER_TIMEOUT",
            "memory_usage": "NOT_MEASURED",
            "primary_measurement_client": "MOCK (synthetic failure injection; no real solver run)",
            "http_latency_source": "synthetic mock dispatch",
            "solver_time_source": "synthetic mock wall-clock",
            "memory_source": "RLIMIT_AS 512 MiB enforced; marked NOT_MEASURED in mock mode",
        }

    if fail_injection == "500":
        return {
            "problem_id": prob_id,
            "instance_seed": inst_seed,
            "instance_sha256": inst_sha256,
            "n_tasks": n_tasks,
            "difficulty_profile": prof,
            "solver": s_id,
            "solver_label": s_lbl,
            "solver_seed": s_seed,
            "status_code": 500,
            "is_feasible": False,
            "validation_status": "ERROR",
            "solver_status": "FAILED",
            "proof_status": "NONE",
            "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
            "cost": None,
            "solver_wall_seconds": None,
            "http_latency_ms": 10.0,
            "real_uvicorn_latency_ms": "NOT_RUN",
            "testclient_latency_ms": 10.0,
            "timed_out": False,
            "error_code": "HTTP_500",
            "memory_usage": "NOT_MEASURED",
            "primary_measurement_client": "MOCK (synthetic failure injection; no real solver run)",
            "http_latency_source": "synthetic mock dispatch",
            "solver_time_source": "synthetic mock wall-clock",
            "memory_source": "RLIMIT_AS 512 MiB enforced; marked NOT_MEASURED in mock mode",
        }

    # Sentetik gerçekçi maliyet ve süre üretimi
    base_cost = n_tasks * 35.0 + (inst_seed % 10) * 12.0
    if prof == "tight_constrained":
        base_cost *= 1.35
    elif prof == "heterogeneous_bottleneck":
        base_cost *= 1.15

    if s_id == CP_SAT_SOLVER_ID:
        cost = round(base_cost, 2)
        solver_status = "OPTIMAL"
        proof_status = "PROVEN_OPTIMAL"
        wall_sec = round(0.01 + (n_tasks / 100.0) * 0.05, 4)
    else:
        # LNS: Sezgisel çözüm (optimumdan biraz daha yüksek maliyet, PROVEN_OPTIMAL ASLA olamaz)
        cost = round(base_cost * 1.03 + (s_seed % 5), 2)
        solver_status = "FEASIBLE"
        proof_status = "NONE"
        wall_sec = round(0.02 + (n_tasks / 100.0) * 0.08, 4)

    return {
        "problem_id": prob_id,
        "instance_seed": inst_seed,
        "instance_sha256": inst_sha256,
        "n_tasks": n_tasks,
        "difficulty_profile": prof,
        "solver": s_id,
        "solver_label": s_lbl,
        "solver_seed": s_seed,
        "status_code": 200,
        "is_feasible": True,
        "validation_status": "VALID",
        "solver_status": solver_status,
        "proof_status": proof_status,
        "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS,
        "cost": cost,
        "solver_wall_seconds": wall_sec,
        "http_latency_ms": round(wall_sec * 1000.0 + 5.0, 2),
        "real_uvicorn_latency_ms": "NOT_RUN",
        "testclient_latency_ms": round(wall_sec * 1000.0 + 5.0, 2),
        "timed_out": False,
        "error_code": None,
        "memory_usage": "NOT_MEASURED",
        "primary_measurement_client": "MOCK (deterministic synthetic harness; no real solver run)",
        "http_latency_source": "synthetic mock dispatch",
        "solver_time_source": "synthetic deterministic wall-clock",
        "memory_source": "RLIMIT_AS 512 MiB enforced; marked NOT_MEASURED in mock mode",
    }


def run_108_benchmark(
    mock: bool = False,
    authorize_run: bool = False,
    time_limit: float = 5.0,
    fail_injection_map: Optional[Dict[int, str]] = None,
    progress_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """
    108 koşuluk deney matrisini çalıştırır.

    Güvenlik Kuralı:
    mock=False ve authorize_run=False ise yürütme kesinlikle reddedilir
    (ExperimentAuthorizationError).
    """
    if not mock and not authorize_run:
        raise ExperimentAuthorizationError(
            "P6/S5/S2 108 koşuluk deney BLOCKED / AWAITING_HUMAN_APPROVAL durumundadır.\n"
            "Ajanlar gerçek deneyi otomatik olarak çalıştıramaz.\n"
            "Gerçek çalıştırma için insanın açık onayı ve --authorize-run bayrağı zorunludur.\n"
            "Kod altyapısı ve test doğrulaması için --mock veya --dry-run kullanın."
        )

    plan = build_108_experiment_plan()
    matrix = plan["matrix"]
    instances = plan["instances"]
    total_runs = len(matrix)

    records: List[Dict[str, Any]] = []

    for idx, item in enumerate(matrix, start=1):
        prob_id = item["problem_id"]
        prob_entry = instances[prob_id]
        problem_dict = prob_entry["problem_dict"]

        fail_inj = fail_injection_map.get(idx) if fail_injection_map else None

        if mock:
            rec = generate_mock_run_result(
                record_plan=item,
                problem_dict=problem_dict,
                time_limit=time_limit,
                fail_injection=fail_inj,
            )
        else:
            # Gerçek çözücü koşusu (yalnız insan yetkilendirmesi verildiğinde)
            # Şu anki aşamada insan onayı verilmediği için bu blok tetiklenemez.
            raise NotImplementedError("Gerçek çözücü koşusu insan deney onayı sonrasına bırakılmıştır.")

        rec["run_index"] = idx
        records.append(rec)

        if progress_callback:
            progress_callback(idx, total_runs, rec)

    return {
        "metadata": {
            "experiment_id": "P6_S5_S2_CPSAT_ADAPTIVE_LNS_108_RUNS",
            "protocol": "P6/S5/S2 Controlled Scale Benchmark",
            "status": "MOCK_VERIFIED" if mock else "COMPLETED",
            "evidence_class": SYNTHETIC_MOCK_EVIDENCE_CLASS if mock else "REAL_NETWORK_EVIDENCE",
            "scales": list(P6_S5_S2_SCALES),
            "difficulty_profiles": list(P6_S5_S2_PROFILES),
            "instance_seeds": list(P6_S5_S2_INSTANCE_SEEDS),
            "solver_seeds": list(P6_S5_S2_SOLVER_SEEDS),
            "solvers": [s[0] for s in P6_S5_S2_SOLVERS],
            "total_instances": len(instances),
            "total_runs": len(records),
            "time_limit_sec": time_limit,
            "memory_limit": "512 MiB RLIMIT_AS",
            "is_mock": mock,
            "instances": {
                k: {
                    "problem_id": v["problem_id"],
                    "n_tasks": v["n_tasks"],
                    "profile": v["profile"],
                    "instance_seed": v["instance_seed"],
                    "sha256": v["sha256"],
                }
                for k, v in instances.items()
            },
        },
        "records": records,
    }


def validate_108_matrix_integrity(
    benchmark_result: Dict[str, Any],
    require_execution_success: bool = True,
) -> Dict[str, Any]:
    """
    108 koşuluk deney sonuçlarının eksiksizlik, determinizm, anti-elevation ve
    yürütme başarısı güvencelerini denetler (S2-02).

    İskelet Bütünlüğü (MOCK_VERIFIED):
    - 108 koşunun tamamının mevcudiyeti.
    - 27 tekil problem örneğinin metaveride bulunması.
    - Beklenen 108 tekil (n, profil, instance_seed, solver_seed, solver) kombinasyonunun
      eksiksiz ve tekrarsız olması.
    - Her kaydın instance SHA-256 özetinin metadata ile ve kanonik üreteçle birebir eşleşmesi.
    - Anti-elevation kontrolü (Adaptive LNS asla PROVEN_OPTIMAL olamaz).

    Yürütme Başarısı (GERÇEK_DENEY_BAŞARI):
    - status_code == 200, is_feasible is True, validation_status == "VALID",
      timed_out is False, solver_status in ("OPTIMAL", "FEASIBLE").
    - Hata enjeksiyonları veya başarısız koşular açıkça FAIL/NOT_RUN olarak sınıflandırılır.
    """
    records = benchmark_result.get("records", [])
    metadata = benchmark_result.get("metadata", {})
    is_mock = metadata.get("is_mock", False)

    structural_errors: List[str] = []
    execution_errors: List[str] = []
    failed_runs: List[Dict[str, Any]] = []

    # 1. Koşu sayısı denetimi
    if len(records) != 108:
        structural_errors.append(f"Beklenen 108 koşu, bulunan: {len(records)}")

    # 2. Tekil örnek sayısı denetimi
    instances = metadata.get("instances", {})
    if len(instances) != 27:
        structural_errors.append(f"Beklenen 27 tekil problem örneği, bulunan: {len(instances)}")

    # 3. 108 benzersiz kombinasyonun eksiksizliği ve tekrarsızlığı
    expected_combinations = set()
    for n in P6_S5_S2_SCALES:
        for prof in P6_S5_S2_PROFILES:
            for s_inst in P6_S5_S2_INSTANCE_SEEDS:
                for s_solver in P6_S5_S2_SOLVER_SEEDS:
                    for s_id, _ in P6_S5_S2_SOLVERS:
                        expected_combinations.add((n, prof, s_inst, s_solver, s_id))

    seen_combinations = set()
    duplicate_combinations = set()

    for r in records:
        combo = (
            r.get("n_tasks"),
            r.get("difficulty_profile"),
            r.get("instance_seed"),
            r.get("solver_seed"),
            r.get("solver"),
        )
        if combo in seen_combinations:
            duplicate_combinations.add(combo)
        seen_combinations.add(combo)

    if duplicate_combinations:
        structural_errors.append(
            f"Tekrarlanan koşu kombinasyonu tespit edildi ({len(duplicate_combinations)} adet): {list(duplicate_combinations)[:3]}"
        )

    missing_combos = expected_combinations - seen_combinations
    if missing_combos:
        structural_errors.append(
            f"Eksik koşu kombinasyonları ({len(missing_combos)} adet): {list(missing_combos)[:3]}"
        )

    unexpected_combos = seen_combinations - expected_combinations
    if unexpected_combos:
        structural_errors.append(
            f"Beklenmeyen koşu kombinasyonları ({len(unexpected_combos)} adet): {list(unexpected_combos)[:3]}"
        )

    # 4. Metaveri ve Kanonik SHA-256 Eşitliği
    for pid, inst_meta in instances.items():
        n = inst_meta.get("n_tasks")
        prof = inst_meta.get("profile")
        s_inst = inst_meta.get("instance_seed")
        meta_sha = inst_meta.get("sha256")
        try:
            canon_prob = make_cra_two_axis_problem(num_tasks=n, profile=prof, instance_seed=s_inst)
            if canon_prob["sha256"] != meta_sha:
                structural_errors.append(
                    f"Metadata SHA uyumsuzluğu! {pid}: metadata={meta_sha} != kanonik={canon_prob['sha256']}"
                )
        except Exception as ex:
            structural_errors.append(f"Kanonik problem doğrulama hatası {pid}: {ex}")

    # 5. Koşu düzeyinde SHA ve Anti-elevation kontrolleri
    sha_by_instance: Dict[str, str] = {}
    runs_by_instance: Dict[str, List[Dict[str, Any]]] = {}

    for r in records:
        pid = r.get("problem_id")
        sha = r.get("instance_sha256")
        run_idx = r.get("run_index")

        if pid not in instances:
            structural_errors.append(f"Koşu {run_idx}: Problem {pid} metadata içinde bulunamadı.")
        elif instances[pid].get("sha256") != sha:
            structural_errors.append(
                f"Koşu {run_idx}: Record SHA-256 ile metadata SHA-256 eşleşmiyor ({pid}): {sha} != {instances[pid].get('sha256')}"
            )

        if pid not in sha_by_instance:
            sha_by_instance[pid] = sha
        elif sha_by_instance[pid] != sha:
            structural_errors.append(f"Problem {pid} için koşular arası SHA-256 uyumsuzluğu: {sha} != {sha_by_instance[pid]}")

        runs_by_instance.setdefault(pid, []).append(r)

        # Anti-elevation kontrolü: LNS asla PROVEN_OPTIMAL olamaz
        if "lns" in str(r.get("solver")) and r.get("proof_status") == "PROVEN_OPTIMAL":
            structural_errors.append(
                f"Anti-elevation ihlali! Koşu {run_idx}: {r.get('solver_label')} PROVEN_OPTIMAL olamaz."
            )

        # 6. Yürütme Başarısı ve Hata Sınıflandırması
        is_fail = False
        fail_reasons: List[str] = []

        if r.get("status_code") != 200:
            is_fail = True
            fail_reasons.append(f"status_code={r.get('status_code')}")
        if r.get("timed_out") is True:
            is_fail = True
            fail_reasons.append("timed_out=True")
        if r.get("is_feasible") is not True:
            is_fail = True
            fail_reasons.append(f"is_feasible={r.get('is_feasible')}")
        if r.get("validation_status") != "VALID":
            is_fail = True
            fail_reasons.append(f"validation_status={r.get('validation_status')}")
        if r.get("solver_status") not in ("OPTIMAL", "FEASIBLE"):
            is_fail = True
            fail_reasons.append(f"solver_status={r.get('solver_status')}")

        if is_fail:
            failed_runs.append({
                "run_index": run_idx,
                "problem_id": pid,
                "solver": r.get("solver"),
                "solver_seed": r.get("solver_seed"),
                "status_code": r.get("status_code"),
                "validation_status": r.get("validation_status"),
                "solver_status": r.get("solver_status"),
                "error_code": r.get("error_code") or "EXECUTION_FAILURE",
                "timed_out": r.get("timed_out", False),
                "classification": "FAIL/NOT_RUN",
                "reasons": fail_reasons,
            })
            execution_errors.append(
                f"Koşu {run_idx} ({pid}, {r.get('solver')}): {', '.join(fail_reasons)}"
            )

    for pid, p_runs in runs_by_instance.items():
        if len(p_runs) != 4:
            structural_errors.append(f"Problem {pid} için beklenen 4 koşu (2 tohum x 2 çözücü), bulunan: {len(p_runs)}")

    # Genel Hatalar ve Statü Belirleme
    if require_execution_success:
        all_errors = structural_errors + execution_errors
    else:
        all_errors = structural_errors

    structural_valid = len(structural_errors) == 0
    execution_valid = len(failed_runs) == 0
    overall_valid = len(all_errors) == 0

    if not structural_valid:
        verdict_status = "INVALID_STRUCTURE"
    elif not execution_valid:
        verdict_status = "FAIL"
    else:
        verdict_status = "MOCK_VERIFIED" if is_mock else "COMPLETED"

    return {
        "valid": overall_valid,
        "structural_valid": structural_valid,
        "execution_valid": execution_valid,
        "status": verdict_status,
        "evidence_classification": SYNTHETIC_MOCK_EVIDENCE_CLASS if is_mock else "REAL_NETWORK_EVIDENCE",
        "total_runs": len(records),
        "total_instances": len(instances),
        "success_count": len(records) - len(failed_runs),
        "failed_count": len(failed_runs),
        "failed_runs": failed_runs,
        "errors": all_errors,
        "structural_errors": structural_errors,
        "execution_errors": execution_errors,
    }


def save_108_reports(
    benchmark_result: Dict[str, Any],
    output_dir: Path,
    allow_mock_overwrite_real: bool = False,
) -> Tuple[Path, Path, Path]:
    """
    Sonuçları JSON, CSV ve Markdown formatlarında kaydeder.

    Güvenlik ve Ayrım Kuralı (S2-01):
    - Sentetik mock verileri (*is_mock=True*) daima *_mock.{json,csv,md} adları altında kaydedilir.
    - Hiçbir mock çağrısı gerçek kanonik deney dosyalarını (p6_s5_s2_108_benchmark.{json,csv,md}) ezemez!
    - Kanonik dosyaların bulunduğu bir dizine mock kaydı yapılmaya çalışılırsa fail-closed ValueError fırlatılır.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = benchmark_result.get("metadata", {})
    is_mock = metadata.get("is_mock", False)

    if is_mock:
        json_name = CANONICAL_MOCK_JSON
        csv_name = CANONICAL_MOCK_CSV
        md_name = CANONICAL_MOCK_MD

        # Kanonik gerçek dosya koruması
        canonical_conflicts = [
            output_dir / f for f in CANONICAL_REAL_FILENAMES if (output_dir / f).exists()
        ]
        if canonical_conflicts and not allow_mock_overwrite_real:
            raise ValueError(
                f"Güvenlik İhlali (S2-01): Sentetik mock verileri kanonik gerçek deney dosyalarının "
                f"bulunduğu dizine yazılarak gerçek kanıtları ezemez!\n"
                f"Çakışan gerçek kanıtlar: {[c.name for c in canonical_conflicts]}\n"
                f"Mock verilerini ayrı bir dizinde (örn. reports/mock/) saklayın."
            )
    else:
        json_name = CANONICAL_REAL_JSON
        csv_name = CANONICAL_REAL_CSV
        md_name = CANONICAL_REAL_MD

    json_path = output_dir / json_name
    csv_path = output_dir / csv_name
    md_path = output_dir / md_name

    # 1. JSON
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(benchmark_result, f, indent=2, ensure_ascii=False)

    # 2. CSV
    records = benchmark_result.get("records", [])
    if records:
        fieldnames = list(records[0].keys())
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                writer.writerow(r)

    # 3. MD
    with open(md_path, "w", encoding="utf-8") as f:
        if is_mock:
            f.write("# QIT P6/S5/S2 — 108 Koşuluk Sentetik Mock Simülasyon Raporu\n\n")
            f.write("> [!WARNING] SENTETİK MOCK RAPORU — NO REAL NETWORK EVIDENCE\n")
            f.write("> Bu dosyadaki tüm sonuçlar deterministik sentetik mock üreteci tarafından simüle edilmiştir.\n")
            f.write("> Gerçek çözücü, gerçek HTTP çağrısı veya ağ benchmark'ı ÇALIŞTIRILMAMIŞTIR.\n")
            f.write("> Bu dosya kanonik gerçek deney sonucu yerine geçemez.\n\n")
        else:
            f.write("# QIT P6/S5/S2 — 108 Koşuluk Karşılaştırma Raporu\n\n")

        f.write(f"- **Durum:** {metadata.get('status')}\n")
        f.write(f"- **Kanıt Sınıfı:** {metadata.get('evidence_class', 'UNKNOWN')}\n")
        f.write(f"- **Toplam Koşu:** {len(records)}\n")
        f.write(f"- **Tekil Örnek Sayısı:** {metadata.get('total_instances')}\n")
        f.write(f"- **Ölçekler:** {metadata.get('scales')}\n")
        f.write(f"- **Profiller:** {metadata.get('difficulty_profiles')}\n")
        f.write(f"- **Problem Tohumları:** {metadata.get('instance_seeds')}\n")
        f.write(f"- **Çözücü Tohumları:** {metadata.get('solver_seeds')}\n\n")
        f.write("## Örnek Özeti\n\n")
        f.write("| Problem ID | Ölçek | Profil | Tohum | SHA-256 (ilk 12) |\n")
        f.write("|---|---|---|---|---|\n")
        for inst in metadata.get("instances", {}).values():
            f.write(f"| `{inst['problem_id']}` | {inst['n_tasks']} | {inst['profile']} | {inst['instance_seed']} | `{inst['sha256'][:12]}...` |\n")

    return json_path, csv_path, md_path


def main() -> int:
    parser = argparse.ArgumentParser(description="QIT P6/S5/S2 108 Koşuluk Deney Altyapısı")
    parser.add_argument("--dry-run", action="store_true", help="Yalnız matris ve örnekleri listele, çözme")
    parser.add_argument("--mock", action="store_true", help="Sentetik mock çözücü sonuçlarıyla 108 koşuyu simüle et")
    parser.add_argument("--authorize-run", action="store_true", help="Gerçek deney çalıştırma izni (yalnız insan onayı)")
    parser.add_argument("--output-dir", type=str, default=None, help="Rapor çıktı dizini (mock için varsayılan reports/mock, gerçek için reports)")
    parser.add_argument("--time-limit", type=float, default=5.0, help="Çözücü süre limiti (saniye)")

    args = parser.parse_args()

    if args.dry_run:
        plan = build_108_experiment_plan()
        print("=" * 80)
        print("QIT P6/S5/S2 — 108 KOŞULUK DENEY MATRİSİ PLANI (DRY-RUN)")
        print("=" * 80)
        print(f"Ölçekler: {list(P6_S5_S2_SCALES)}")
        print(f"Profiller: {list(P6_S5_S2_PROFILES)}")
        print(f"Problem Tohumları (S_instance): {list(P6_S5_S2_INSTANCE_SEEDS)}")
        print(f"Çözücü Tohumları (S_solver): {list(P6_S5_S2_SOLVER_SEEDS)}")
        print(f"Çözücüler: {[s[1] for s in P6_S5_S2_SOLVERS]}")
        print(f"Toplam Tekil Örnek: {plan['total_instances']}")
        print(f"Toplam Koşu: {plan['total_runs']}")
        print("-" * 80)
        print("27 Tekil Problem Örneği:")
        for pid, pdata in plan["instances"].items():
            print(f"  {pid:45s} | SHA: {pdata['sha256'][:16]}... | n={pdata['n_tasks']} | {pdata['profile']}")
        print("-" * 80)
        print("[OK] Kuru çalışma başarıyla tamamlandı. Hiçbir çözücü çalıştırılmadı.")
        return 0

    if args.mock:
        print("[MOCK] 108 koşuluk deney sentetik mock verilerle simüle ediliyor...")
        result = run_108_benchmark(mock=True, time_limit=args.time_limit)
        gate = validate_108_matrix_integrity(result)
        if not gate["valid"]:
            print(f"[HATA] Matris doğrulama başarısız: {gate['errors']}", file=sys.stderr)
            return 1

        out_dir = Path(args.output_dir) if args.output_dir else (REPO_ROOT / "reports" / "mock")
        save_108_reports(result, out_dir)
        print(f"[OK] 108 koşu mock simülasyonu başarıyla tamamlandı ve raporlar kaydedildi: {out_dir}")
        return 0

    if not args.authorize_run:
        print(
            "[HATA] P6/S5/S2 108 koşuluk deney BLOCKED / AWAITING_HUMAN_APPROVAL durumundadır.\n"
            "Gerçek deney çalıştırma yetkisi bulunmamaktadır.\n"
            "Kullanım:\n"
            "  python3 scripts/run_p6_s5_cpsat_lns_108.py --dry-run\n"
            "  python3 scripts/run_p6_s5_cpsat_lns_108.py --mock\n",
            file=sys.stderr,
        )
        return 2

    print("[HATA] Gerçek deney çalıştırma insan onayı sonrasına ertelenmiştir.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
