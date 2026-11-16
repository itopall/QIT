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
from typing import Any, Dict, List, Optional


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
    """
    if not isinstance(num_tasks, int) or num_tasks < 1:
        raise ValueError(f"num_tasks pozitif bir tamsayı olmalıdır, alınan: {num_tasks}")

    if not isinstance(instance_seed, int):
        raise ValueError(f"instance_seed tamsayı olmalıdır, alınan: {instance_seed}")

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
        + (17 if profile == "balanced" else 37) * 1009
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
