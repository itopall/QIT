"""TASK_OPT_21A: Deterministic synthetic pilot dataset generator.

Generates 36 primary pilot instances across 3 scales, 4 scenarios, and 3 seeds.
Constructs and verifies independent feasibility witnesses for all instances.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
from typing import Any, Dict, List, Tuple

from qit_solver.model import ResourceAllocationProblem, parse_problem_dict
from qit_solver.validator import validate_candidate_solution

SKILL_VOCABULARY = [
    "backend",
    "frontend",
    "devops",
    "security",
    "database",
    "data_engineering",
    "cloud_arch",
    "ml_ops",
    "qa_automation",
    "mobile",
]

RARE_SKILLS = ["security", "cloud_arch"]
STANDARD_SKILLS = [s for s in SKILL_VOCABULARY if s not in RARE_SKILLS]

SCALES = {
    "small": {"n_tasks": 100, "n_resources": 20},
    "medium": {"n_tasks": 250, "n_resources": 50},
    "large": {"n_tasks": 500, "n_resources": 100},
}

SCENARIOS = [
    "s1_balanced",
    "s2_skill_scarcity",
    "s3_workload_pressure",
    "s4_mixed_stress",
]

SEEDS = [20261021, 20261022, 20261023]


def generate_scenario_instance(
    scale_name: str,
    scenario_name: str,
    seed: int,
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    """Generate a single deterministic instance and its constructive witness assignment."""
    rng = random.Random(seed)
    n_tasks = SCALES[scale_name]["n_tasks"]
    n_resources = SCALES[scale_name]["n_resources"]
    tasks = [f"T_{i:03d}" for i in range(n_tasks)]
    resources = [f"R_{j:03d}" for j in range(n_resources)]
    k_per_res = n_tasks // n_resources  # 5 tasks per resource

    task_workload: Dict[str, int] = {}
    required_skills: Dict[str, List[str]] = {}
    available_skills: Dict[str, List[str]] = {}
    capacities: Dict[str, int] = {}
    min_workload: Dict[str, int] = {}
    max_workload: Dict[str, int] = {}
    witness: Dict[str, str] = {}

    if scenario_name == "s1_balanced":
        # Ample skills, moderate utilization, realistic workload spread
        for r in resources:
            available_skills[r] = sorted(rng.sample(SKILL_VOCABULARY, k=rng.randint(3, 5)))
            capacities[r] = 8
            min_workload[r] = 2
            max_workload[r] = 28

        for r_idx, r in enumerate(resources):
            r_tasks = tasks[r_idx * k_per_res : (r_idx + 1) * k_per_res]
            for t in r_tasks:
                w = rng.randint(1, 4)
                task_workload[t] = w
                # Required skills subset of resource's skills (0 to 2 skills)
                n_req = rng.randint(0, min(2, len(available_skills[r])))
                required_skills[t] = sorted(rng.sample(available_skills[r], n_req))
                witness[t] = r

    elif scenario_name == "s2_skill_scarcity":
        # Rare skills on only 10% of resources; 25% of tasks require rare skills
        n_rare_res = max(1, int(n_resources * 0.10))
        rare_resources = set(resources[:n_rare_res])

        for r in resources:
            if r in rare_resources:
                # possesses rare skill(s) + some standard
                skills_r = set(rng.sample(RARE_SKILLS, k=rng.randint(1, 2)))
                skills_r.update(rng.sample(STANDARD_SKILLS, k=2))
                available_skills[r] = sorted(skills_r)
            else:
                available_skills[r] = sorted(rng.sample(STANDARD_SKILLS, k=rng.randint(2, 4)))
            capacities[r] = 6
            min_workload[r] = 0
            max_workload[r] = 25

        # Rare tasks (25%)
        n_rare_tasks = int(n_tasks * 0.25)
        rare_tasks = set(tasks[:n_rare_tasks])
        std_tasks = tasks[n_rare_tasks:]

        # Witness construction: assign up to capacity to rare resources, drop excess rare tasks
        rare_res_list = sorted(rare_resources)
        rare_task_list = sorted(rare_tasks)
        curr_rare_idx = 0
        for r in rare_res_list:
            for _ in range(capacities[r]):
                if curr_rare_idx < len(rare_task_list):
                    t = rare_task_list[curr_rare_idx]
                    req_rare = [s for s in available_skills[r] if s in RARE_SKILLS]
                    required_skills[t] = [rng.choice(req_rare)]
                    task_workload[t] = rng.randint(1, 4)
                    witness[t] = r
                    curr_rare_idx += 1

        while curr_rare_idx < len(rare_task_list):
            t = rare_task_list[curr_rare_idx]
            required_skills[t] = [rng.choice(RARE_SKILLS)]
            task_workload[t] = rng.randint(1, 4)
            witness[t] = "DROP"
            curr_rare_idx += 1

        # Standard tasks assigned to standard resources
        std_res_list = [r for r in resources if r not in rare_resources]
        tasks_per_std = len(std_tasks) // len(std_res_list)
        std_idx = 0
        for r in std_res_list:
            for _ in range(tasks_per_std):
                if std_idx < len(std_tasks):
                    t = std_tasks[std_idx]
                    req_k = rng.randint(0, min(2, len(available_skills[r])))
                    required_skills[t] = sorted(rng.sample(available_skills[r], req_k))
                    task_workload[t] = rng.randint(1, 4)
                    witness[t] = r
                    std_idx += 1
        while std_idx < len(std_tasks):
            t = std_tasks[std_idx]
            required_skills[t] = []
            task_workload[t] = rng.randint(1, 4)
            witness[t] = "DROP"
            std_idx += 1

    elif scenario_name == "s3_workload_pressure":
        # Tight workload bounds, uneven weights (1 to 5)
        for r in resources:
            available_skills[r] = sorted(rng.sample(SKILL_VOCABULARY, k=rng.randint(3, 5)))
            capacities[r] = 10
            min_workload[r] = 10
            max_workload[r] = 18

        for r_idx, r in enumerate(resources):
            r_tasks = tasks[r_idx * k_per_res : (r_idx + 1) * k_per_res]
            w_pool = [rng.randint(2, 4) for _ in range(k_per_res)]
            cur_sum = sum(w_pool)
            while cur_sum < 11:
                w_pool[rng.randint(0, k_per_res - 1)] += 1
                cur_sum = sum(w_pool)
            while cur_sum > 17:
                idx = rng.randint(0, k_per_res - 1)
                if w_pool[idx] > 1:
                    w_pool[idx] -= 1
                    cur_sum = sum(w_pool)

            for t, w in zip(r_tasks, w_pool):
                task_workload[t] = w
                req_k = rng.randint(1, min(2, len(available_skills[r])))
                required_skills[t] = sorted(rng.sample(available_skills[r], req_k))
                witness[t] = r

    elif scenario_name == "s4_mixed_stress":
        # Mixed stress: 15% rare resources, tight capacity (6), tight workload bounds (5-20)
        n_rare_res = max(1, int(n_resources * 0.15))
        rare_resources = set(resources[:n_rare_res])

        for r in resources:
            if r in rare_resources:
                skills_r = set(rng.sample(RARE_SKILLS, k=1))
                skills_r.update(rng.sample(STANDARD_SKILLS, k=3))
                available_skills[r] = sorted(skills_r)
            else:
                available_skills[r] = sorted(rng.sample(STANDARD_SKILLS, k=rng.randint(2, 4)))
            capacities[r] = 6
            min_workload[r] = 5
            max_workload[r] = 20

        # Assign 4 tasks per resource to satisfy min_workload 5 (load ~11-13)
        for r_idx, r in enumerate(resources):
            r_tasks = tasks[r_idx * 4 : (r_idx + 1) * 4]
            for t in r_tasks:
                w = rng.randint(2, 4)
                task_workload[t] = w
                req_k = rng.randint(1, min(2, len(available_skills[r])))
                required_skills[t] = sorted(rng.sample(available_skills[r], req_k))
                witness[t] = r

        # Remaining tasks are dropped or require rare skills
        dropped_tasks = tasks[n_resources * 4 :]
        for t in dropped_tasks:
            task_workload[t] = rng.randint(1, 5)
            required_skills[t] = [rng.choice(RARE_SKILLS)]
            witness[t] = "DROP"

    # Cost matrix: realistic assignment costs 10.0 - 50.0; drop penalty 500.0
    cost_matrix: Dict[str, Dict[str, float]] = {}
    for t in tasks:
        cost_matrix[t] = {r: round(rng.uniform(10.0, 50.0), 1) for r in resources}
        cost_matrix[t]["DROP"] = 500.0

    problem_id = f"PILOT_{scale_name.upper()}_{scenario_name.upper()}_SEED_{seed}"
    problem_dict: Dict[str, Any] = {
        "problem_id": problem_id,
        "problem_type": "constrained_resource_allocation",
        "tasks": tasks,
        "resources": resources,
        "capacities": capacities,
        "cost_matrix": cost_matrix,
        "drop_enabled": True,
        "drop_option": "DROP",
        "required_skills": required_skills,
        "available_skills": available_skills,
        "task_workload": task_workload,
        "min_workload": min_workload,
        "max_workload": max_workload,
        "metadata": {
            "scale": scale_name,
            "scenario": scenario_name,
            "seed": seed,
            "task_count": n_tasks,
            "resource_count": n_resources,
            "skill_vocabulary": SKILL_VOCABULARY,
        },
    }

    return problem_dict, witness


def compute_instance_metrics(problem: ResourceAllocationProblem) -> Dict[str, Any]:
    """Compute structural metrics: compatibility pairs, density, workloads, capacities."""
    total_pairs = len(problem.tasks) * len(problem.resources)
    compatible_pairs = 0
    for t in problem.tasks:
        for r in problem.resources:
            if problem.is_skill_compatible(t, r):
                compatible_pairs += 1

    density = compatible_pairs / total_pairs if total_pairs > 0 else 0.0

    workloads = [problem.get_task_workload(t) for t in problem.tasks]
    capacities = [problem.capacities[r] for r in problem.resources]
    min_workloads = [problem.get_min_workload(r) or 0 for r in problem.resources]
    max_workloads = [problem.get_max_workload(r) or 0 for r in problem.resources]

    return {
        "task_count": len(problem.tasks),
        "resource_count": len(problem.resources),
        "compatible_pairs": compatible_pairs,
        "total_pairs": total_pairs,
        "skill_compatibility_density": round(density, 4),
        "task_workload_min": min(workloads),
        "task_workload_max": max(workloads),
        "task_workload_mean": round(sum(workloads) / len(workloads), 2),
        "task_workload_sum": sum(workloads),
        "capacity_total": sum(capacities),
        "capacity_mean": round(sum(capacities) / len(capacities), 2),
        "min_workload_mean": round(sum(min_workloads) / len(min_workloads), 2),
        "max_workload_mean": round(sum(max_workloads) / len(max_workloads), 2),
    }


def generate_all_pilot_instances(output_dir: str) -> List[Dict[str, Any]]:
    """Generate all 36 instances, verify witness feasibility, and save to output_dir."""
    os.makedirs(output_dir, exist_ok=True)
    manifest = []

    for scale_name in SCALES:
        for scenario_name in SCENARIOS:
            for seed in SEEDS:
                p_dict, witness = generate_scenario_instance(scale_name, scenario_name, seed)
                problem = parse_problem_dict(p_dict)

                # Validate witness independently
                witness_report = validate_candidate_solution(problem, witness)
                if not witness_report.is_feasible or witness_report.validation_status != "VALID":
                    raise RuntimeError(
                        f"Constructive witness failed validation for {p_dict['problem_id']}: {witness_report.error_messages}"
                    )

                # JSON string and hash
                json_bytes = json.dumps(p_dict, indent=2, sort_keys=True).encode("utf-8")
                sha256 = hashlib.sha256(json_bytes).hexdigest()

                filename = f"{p_dict['problem_id']}.json"
                filepath = os.path.join(output_dir, filename)
                with open(filepath, "wb") as f:
                    f.write(json_bytes)

                metrics = compute_instance_metrics(problem)

                record = {
                    "problem_id": p_dict["problem_id"],
                    "scale": scale_name,
                    "scenario": scenario_name,
                    "seed": seed,
                    "filename": filename,
                    "filepath": filepath,
                    "sha256": sha256,
                    "witness_feasible": witness_report.is_feasible,
                    "witness_validation_status": witness_report.validation_status,
                    "witness_recalculated_objective": witness_report.recalculated_objective,
                    "witness_dropped_tasks": sum(1 for v in witness.values() if v == "DROP"),
                    "metrics": metrics,
                }
                manifest.append(record)

    manifest_path = os.path.join(output_dir, "pilot_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return manifest


if __name__ == "__main__":
    out_dir = os.path.join(os.path.dirname(__file__), "instances")
    manifest = generate_all_pilot_instances(out_dir)
    print(f"Successfully generated and validated {len(manifest)} pilot instances in {out_dir}")
