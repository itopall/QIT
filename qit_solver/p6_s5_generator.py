"""
QIT P6/S5/S1 — İki Eksenli Deterministik CRA Problem Üreteci.

Bu modül, CP-SAT ve Adaptive LNS (Matched) algoritmalarını gerçekten bağımsız
problem örnekleri üzerinde karşılaştırmak amacıyla iki eksenli deterministik
problem üretim mantığını sağlar:
  - Eksen 1: Problem Örneği Tohumu (S_instance) -> problem matrisleri, maliyetler,
    kapasiteler, uygunluk kısıtları.
  - Eksen 2: Çözücü Tohumu (S_solver) -> çözücü algoritmasının dahili arama rassallığı
    (CP-SAT random_seed, Adaptive LNS seed).

Kapsam ve İlkeler:
1. Determinizm: Aynı (num_tasks, profile, instance_seed) üçlüsü bit düzeyinde aynı sözlüğü
   ve kanonik JSON üzerinden birebir aynı SHA-256 özetini üretir.
2. Çeşitlilik: Farklı instance_seed değerleri gerçekten farklı maliyet matrisleri, farklı
   uygunluk eşleşmeleri ve farklı SHA-256 özetleri oluşturur.
3. Eşleşen Örnek (Matched Instance) İlkesi: Üretilen problem örneği dondurulur; hem CP-SAT
   hem de Adaptive LNS birebir aynı problem örneğini çözer.
4. Koruma: Üretim API'sine, mevcut çözücü çekirdeğine, P6/S4 deneylerine ve dondurulmuş M3
   kayıtlarına dokunmaz.
"""

from __future__ import annotations

import hashlib
import json
import random
from typing import Any, Dict, List, Optional, Tuple

from qit_solver.constants import (
    ADAPTIVE_LNS_MATCHED_SOLVER_ID,
    CP_SAT_SOLVER_ID,
)


def compute_problem_sha256(problem: Dict[str, Any]) -> str:
    """Problem sözlüğünün kanonik JSON serileştirmesinden SHA-256 özetini üretir."""
    cleaned = {k: v for k, v in problem.items() if k != "sha256"}
    serialized = json.dumps(cleaned, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def make_cra_two_axis_problem(
    num_tasks: int,
    profile: str,
    instance_seed: int = 101,
) -> Dict[str, Any]:
    """
    Belirtilen ölçek, zorluk profili ve problem tohumunda deterministik CRA problemi üretir.

    Eksen 1: instance_seed problem matrislerini (maliyet, kapasite, uygunluk) şekillendirir.

    Zorluk Profilleri:
    - "balanced":
      * Kaynak sayısı: n=20 -> 4, n=40 -> 8, n=60 -> 10, n=80 -> 12.
      * Kapasite: Her kaynak c = int((n / M) * 1.4) + 1 (Toplam kapasite ~ %140-%160 n).
      * Uygunluk: Tüm işler tüm kaynaklara ve DROP seçeneğine uygundur (Tam serbestlik).
      * Maliyet: rng.randint(5, 45), DROP = 250.0.
    - "tight_constrained":
      * Kaynak sayısı: n=20 -> 4, n=40 -> 8, n=60 -> 10, n=80 -> 12.
      * Kapasite: Toplam kapasite tam olarak n'e eşittir (sum(capacities) == n).
      * Uygunluk: Her iş yalnızca 2 kaynağa atanabilir (kısıtlı seçenek).
      * Maliyet: Uygun kaynaklar rng.randint(10, 60), uygun olmayanlar rng.randint(60, 110),
        DROP = 500.0.
    - "heterogeneous_bottleneck":
      * Kaynak sayısı: n=20 -> 4, n=40 -> 8, n=60 -> 10, n=80 -> 12.
      * Kapasite: R1 birincil darboğaz kaynağıdır (düşük kapasite, yüksek talep); diğer kaynaklar
        artan ve heterojen kapasitelere sahiptir (toplam kapasite ~ %105-%110 n).
      * Uygunluk: Tüm işler darboğaz kaynağı R1'e ve rastgele seçilen 1-2 ikincil kaynağa uygundur.
      * Maliyet: R1 için düşük maliyet (5-20), ikincil uygun kaynaklar için orta maliyet (30-80),
        uygun olmayanlar için yüksek maliyet (80-150), DROP = 450.0.
    """
    if not isinstance(num_tasks, int) or num_tasks < 1:
        raise ValueError(f"num_tasks pozitif bir tamsayı olmalıdır, alınan: {num_tasks}")

    if not isinstance(instance_seed, int):
        raise ValueError(f"instance_seed tamsayı olmalıdır, alınan: {instance_seed}")

    profile_multipliers = {
        "balanced": 17,
        "tight_constrained": 37,
        "heterogeneous_bottleneck": 59,
    }
    if profile not in profile_multipliers:
        raise ValueError(f"Bilinmeyen zorluk profili: {profile}")

    if num_tasks == 20:
        num_resources = 4
    elif num_tasks == 40:
        num_resources = 8
    elif num_tasks == 60:
        num_resources = 10
    elif num_tasks == 80:
        num_resources = 12
    else:
        num_resources = max(3, num_tasks // 6)

    tasks = [f"T{i:02d}" for i in range(1, num_tasks + 1)]
    resources = [f"R{j}" for j in range(1, num_resources + 1)]

    # Deterministik PRNG tohumlama (çapraz platform uyumlu Mersenne Twister)
    seed_int = (
        instance_seed * 1000003
        + profile_multipliers[profile] * 1009
        + num_tasks
    ) & 0xFFFFFFFF
    rng = random.Random(seed_int)

    cost_matrix: Dict[str, Dict[str, float]] = {}
    task_eligibility: Dict[str, List[str]] = {}

    if profile == "balanced":
        cap_per_res = int((num_tasks / num_resources) * 1.4) + 1
        capacities = {r: cap_per_res for r in resources}
        drop_cost = 250.0

        for t in tasks:
            t_costs: Dict[str, float] = {}
            for r in resources:
                t_costs[r] = float(rng.randint(5, 45))
            t_costs["DROP"] = drop_cost
            cost_matrix[t] = t_costs
            task_eligibility[t] = list(resources) + ["DROP"]

    elif profile == "tight_constrained":
        base_cap = num_tasks // num_resources
        rem = num_tasks % num_resources
        capacities = {r: base_cap + (1 if j < rem else 0) for j, r in enumerate(resources)}
        drop_cost = 500.0

        for t in tasks:
            # Her iş deterministik olarak yalnızca 2 kaynağa atanabilir
            r_cands = sorted(rng.sample(resources, 2))
            t_costs = {}
            for r in resources:
                if r in r_cands:
                    t_costs[r] = float(rng.randint(10, 60))
                else:
                    t_costs[r] = float(rng.randint(60, 110))
            t_costs["DROP"] = drop_cost
            cost_matrix[t] = t_costs
            task_eligibility[t] = list(r_cands) + ["DROP"]

    elif profile == "heterogeneous_bottleneck":
        # R1 darboğaz kaynağı: en düşük kapasite (katı darboğaz)
        bottleneck_cap = max(1, (num_tasks // num_resources) // 2)
        other_count = num_resources - 1
        target_total = num_tasks + max(1, num_tasks // 10)
        rem_cap = target_total - bottleneck_cap

        # Her ikincil kaynağa en az (bottleneck_cap + 1) taban kapasite verilir
        base_other = bottleneck_cap + 1
        variable_cap = max(0, rem_cap - base_other * other_count)

        weights = [j for j in range(1, num_resources)]
        total_w = sum(weights)
        other_caps = []
        for j in range(1, num_resources):
            extra = int(round(variable_cap * (j / total_w)))
            other_caps.append(base_other + extra)
        other_caps[-1] += (rem_cap - sum(other_caps))

        capacities = {"R1": bottleneck_cap}
        for j, c in enumerate(other_caps, start=2):
            capacities[f"R{j}"] = c

        drop_cost = 450.0

        for t in tasks:
            # Darboğaz kaynağı R1 + rastgele seçilen 1-2 ikincil kaynak
            secondary = sorted(rng.sample(resources[1:], k=min(2, num_resources - 1)))
            task_eligibility[t] = ["R1"] + secondary + ["DROP"]

            t_costs = {}
            # R1 darboğaz kaynağı yüksek talep görmesi için en ucuz seçenektir
            t_costs["R1"] = float(rng.randint(5, 20))
            for r in resources[1:]:
                if r in secondary:
                    t_costs[r] = float(rng.randint(30, 80))
                else:
                    t_costs[r] = float(rng.randint(80, 150))
            t_costs["DROP"] = drop_cost
            cost_matrix[t] = t_costs

    else:
        raise ValueError(f"Bilinmeyen zorluk profili: {profile}")

    prob_dict = {
        "problem_id": f"cra_n{num_tasks:02d}_{profile}_inst{instance_seed}",
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "resources": resources,
        "capacities": capacities,
        "cost_matrix": cost_matrix,
        "task_eligibility": task_eligibility,
        "drop_enabled": True,
        "drop_option": "DROP",
        "instance_seed": instance_seed,
    }
    prob_dict["sha256"] = compute_problem_sha256(prob_dict)
    return prob_dict


def make_cra_scale_problem(
    num_tasks: int,
    profile: str,
    instance_seed: int = 101,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """
    P6/S4 arayüzü ile uyumlu takma ad fonksiyonu.
    `seed` argümanı verilirse `instance_seed` yerine geçer.
    """
    effective_seed = seed if seed is not None else instance_seed
    return make_cra_two_axis_problem(num_tasks=num_tasks, profile=profile, instance_seed=effective_seed)


def make_negative_pms_problem() -> Dict[str, Any]:
    """Fail-closed negatif test: PMS problemi."""
    return {
        "problem_id": "pms_negative_p6_s5",
        "problem_type": "parallel_machine_scheduling",
        "jobs": ["J1", "J2", "J3", "J4", "J5"],
        "machines": ["M1", "M2"],
        "processing_times": {
            "J1": {"M1": 3, "M2": 4},
            "J2": {"M1": 2, "M2": 3},
            "J3": {"M1": 4, "M2": 2},
            "J4": {"M1": 5, "M2": 4},
            "J5": {"M1": 3, "M2": 3},
        },
        "instance_seed": 999,
    }


def make_negative_small_cra_problem() -> Dict[str, Any]:
    """Fail-closed negatif test: n <= 4 küçük CRA problemi (Adaptive LNS için yetersiz ölçek)."""
    return {
        "problem_id": "cra_negative_small_n3_p6_s5",
        "problem_type": "constrained_resource_allocation",
        "tasks": ["T1", "T2", "T3"],
        "resources": ["R1", "R2"],
        "capacities": {"R1": 2, "R2": 2},
        "cost_matrix": {
            "T1": {"R1": 10.0, "R2": 20.0, "DROP": 100.0},
            "T2": {"R1": 15.0, "R2": 10.0, "DROP": 100.0},
            "T3": {"R1": 12.0, "R2": 18.0, "DROP": 100.0},
        },
        "task_eligibility": {
            "T1": ["R1", "R2", "DROP"],
            "T2": ["R1", "R2", "DROP"],
            "T3": ["R1", "R2", "DROP"],
        },
        "drop_enabled": True,
        "drop_option": "DROP",
        "instance_seed": 999,
    }


# ============================================================================
# P6/S5/S2 — 108 Koşuluk Deney Matrisi ve Yapılandırma Sabitleri
# ============================================================================

P6_S5_S2_SCALES: Tuple[int, ...] = (20, 40, 60)
P6_S5_S2_PROFILES: Tuple[str, ...] = ("balanced", "tight_constrained", "heterogeneous_bottleneck")
P6_S5_S2_INSTANCE_SEEDS: Tuple[int, ...] = (101, 102, 103)
P6_S5_S2_SOLVER_SEEDS: Tuple[int, ...] = (42, 52)
P6_S5_S2_SOLVERS: Tuple[Tuple[str, str], ...] = (
    (CP_SAT_SOLVER_ID, "OR-Tools CP-SAT"),
    (ADAPTIVE_LNS_MATCHED_SOLVER_ID, "Adaptive LNS (Matched)"),
)


def generate_108_problem_instances() -> Dict[str, Dict[str, Any]]:
    """
    P6/S5/S2 için planlanan 27 tekil problem örneğini (3 ölçek x 3 profil x 3 tohum) üretir.
    Dönen sözlük problem_id -> problem sözlüğü biçimindedir.
    """
    instances: Dict[str, Dict[str, Any]] = {}
    for n in P6_S5_S2_SCALES:
        for prof in P6_S5_S2_PROFILES:
            for s_inst in P6_S5_S2_INSTANCE_SEEDS:
                prob = make_cra_two_axis_problem(num_tasks=n, profile=prof, instance_seed=s_inst)
                instances[prob["problem_id"]] = prob
    return instances


def generate_108_experiment_matrix() -> List[Dict[str, Any]]:
    """
    P6/S5/S2 108 koşuluk deney matrisinin tüm konfigürasyon kayıtlarını döner.
    Toplam 3 ölçek * 3 profil * 3 tohum * 2 çözücü tohumu * 2 çözücü = 108 koşu.
    """
    matrix: List[Dict[str, Any]] = []
    run_idx = 1
    for n in P6_S5_S2_SCALES:
        for prof in P6_S5_S2_PROFILES:
            for s_inst in P6_S5_S2_INSTANCE_SEEDS:
                prob_id = f"cra_n{n:02d}_{prof}_inst{s_inst}"
                for s_solver in P6_S5_S2_SOLVER_SEEDS:
                    for s_id, s_lbl in P6_S5_S2_SOLVERS:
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
    return matrix
