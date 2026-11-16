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
            "evidence_class": "NONE",
            "cost": None,
            "solver_wall_seconds": time_limit,
            "http_latency_ms": (time_limit + 0.5) * 1000.0,
            "real_uvicorn_latency_ms": "NOT_RUN",
            "testclient_latency_ms": (time_limit + 0.5) * 1000.0,
            "timed_out": True,
            "error_code": "SOLVER_TIMEOUT",
            "memory_usage": "NOT_MEASURED",
            "primary_measurement_client": "MOCK (synthetic failure injection)",
            "http_latency_source": "mock",
            "solver_time_source": "mock",
            "memory_source": "mock",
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
            "evidence_class": "NONE",
            "cost": None,
            "solver_wall_seconds": None,
            "http_latency_ms": 10.0,
            "real_uvicorn_latency_ms": "NOT_RUN",
            "testclient_latency_ms": 10.0,
            "timed_out": False,
            "error_code": "HTTP_500",
            "memory_usage": "NOT_MEASURED",
            "primary_measurement_client": "MOCK (synthetic failure injection)",
            "http_latency_source": "mock",
            "solver_time_source": "mock",
            "memory_source": "mock",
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
        evidence_class = "EXACT_MODEL_OPTIMAL"
        wall_sec = round(0.01 + (n_tasks / 100.0) * 0.05, 4)
    else:
        # LNS: Sezgisel çözüm (optimumdan biraz daha yüksek maliyet, PROVEN_OPTIMAL ASLA olamaz)
        cost = round(base_cost * 1.03 + (s_seed % 5), 2)
        solver_status = "FEASIBLE"
        proof_status = "NONE"
        evidence_class = "HEURISTIC_FEASIBLE"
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
        "evidence_class": evidence_class,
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


def validate_108_matrix_integrity(benchmark_result: Dict[str, Any]) -> Dict[str, Any]:
    """108 koşuluk deney sonuçlarının eksiksizlik, determinizm ve anti-elevation güvencelerini denetler."""
    records = benchmark_result.get("records", [])
    metadata = benchmark_result.get("metadata", {})

    errors: List[str] = []

    if len(records) != 108:
        errors.append(f"Beklenen 108 koşu, bulunan: {len(records)}")

    instances = metadata.get("instances", {})
    if len(instances) != 27:
        errors.append(f"Beklenen 27 tekil problem örneği, bulunan: {len(instances)}")

    # Eşleşen örnek doğrulaması: Her problem örneğinde 2 çözücü de aynı instance SHA-256'yı görmeli
    sha_by_instance: Dict[str, str] = {}
    runs_by_instance: Dict[str, List[Dict[str, Any]]] = {}

    for r in records:
        pid = r["problem_id"]
        sha = r["instance_sha256"]
        if pid not in sha_by_instance:
            sha_by_instance[pid] = sha
        elif sha_by_instance[pid] != sha:
            errors.append(f"Problem {pid} için SHA-256 uyumsuzluğu: {sha} != {sha_by_instance[pid]}")

        runs_by_instance.setdefault(pid, []).append(r)

        # Anti-elevation kontrolü
        if "lns" in r["solver"] and r.get("proof_status") == "PROVEN_OPTIMAL":
            errors.append(f"Anti-elevation ihlali! Koşu {r.get('run_index')}: {r['solver_label']} PROVEN_OPTIMAL olamaz.")

    for pid, p_runs in runs_by_instance.items():
        if len(p_runs) != 4:
            errors.append(f"Problem {pid} için beklenen 4 koşu (2 tohum x 2 çözücü), bulunan: {len(p_runs)}")

    return {
        "valid": len(errors) == 0,
        "total_runs": len(records),
        "total_instances": len(instances),
        "errors": errors,
    }


def save_108_reports(
    benchmark_result: Dict[str, Any],
    output_dir: Path,
) -> Tuple[Path, Path, Path]:
    """Sonuçları JSON, CSV ve Markdown formatlarında kaydeder."""
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = output_dir / "p6_s5_s2_108_benchmark.json"
    csv_path = output_dir / "p6_s5_s2_108_benchmark.csv"
    md_path = output_dir / "p6_s5_s2_108_benchmark.md"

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
    metadata = benchmark_result.get("metadata", {})
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# QIT P6/S5/S2 — 108 Koşuluk Karşılaştırma Raporu\n\n")
        f.write(f"- **Durum:** {metadata.get('status')}\n")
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
    parser.add_argument("--output-dir", type=str, default=str(REPO_ROOT / "reports"), help="Rapor çıktı dizini")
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

        out_dir = Path(args.output_dir)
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
