#!/usr/bin/env python3
"""
QIT P6/S5 #335 — Süre bütçesi bağlayıcı CP-SAT / Adaptive LNS (Matched) karşılaştırma koşucusu.

Ön kayıt: docs/reports/P6_S5_335_LNS_WALL_BINDING_PROTOCOL.md (taslak, mühürlenmedi).

P6/S5/S2 108 koşucusundan (`scripts/run_p6_s5_cpsat_lns_108.py`) farkları:
1. LNS adım bütçesi sabit 50 değil, `LNS_STEP_BUDGET_CEILING` üst sınırıdır. Amaç, LNS'in 5 s süre
   bütçesine kadar çalışmasıdır (#330, #335).
2. Yeni ve ayrık örnek tohumları (104, 105, 106). 101–103 örnekleri 108 koşusunda ve keşif amaçlı
   `budget=5000` ölçümünde görüldü; bu deneyde kullanılmaz.
3. Her LNS koşusunda HTTP `evidence` içindeki durma alanları (`stop_reason`, `steps_evaluated`, ...)
   kayda yazılır. Alanlar #334 (PR #337) ile `qit_solver/http_worker.py` `_evidence` içine eklendi;
   alan eksikse koşu `LNS_STOP_REASON_MISSING` ile başarısız sayılır (fail-closed) ve ölçek durdurma
   kuralı işler.
4. Süre bütçesinin bağlayıcılığı (manipülasyon kontrolü) koşu sonunda `wall_binding` özetinde
   raporlanır: her geçerli LNS koşusu `WALL_BUDGET` veya `CONSERVATIVE_GUARD` ile durmalıdır.
5. Paket her durumda (başarılı, kısmi, başarısız) tekil `run_id` dizinine yazılır; kayıt atılmaz.

108 koşucusu ve raporları bu dosya tarafından değiştirilmez; yalnız kütüphane olarak kullanılır.
Bu betik gerçek koşuyu yalnız insan onayıyla, iki bayrak ve ortam değişkeni birlikteyken çalıştırır.
Anti-elevation: Adaptive LNS asla PROVEN_OPTIMAL olamaz (ayrıştırıcı ihlali başarısız sayar).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qit_solver.constants import ADAPTIVE_LNS_MATCHED_SOLVER_ID
from qit_solver.p6_s5_generator import (
    P6_S5_S2_PROFILES,
    P6_S5_S2_SCALES,
    P6_S5_S2_SOLVER_SEEDS,
    P6_S5_S2_SOLVERS,
)
from scripts.run_p6_s5_cpsat_lns_108 import (
    EXECUTION_ORDER_COUNTERBALANCED,
    REAL_NETWORK_EVIDENCE_CLASS,
    REAL_NETWORK_FAILURE_CLASS,
    RESULT_CLASS_FAILED,
    SYNTHETIC_MOCK_EVIDENCE_CLASS,
    ExperimentAuthorizationError,
    build_108_experiment_plan,
    build_execution_order,
    build_solve_payload,
    collect_run_provenance,
    http_post_solve_request,
    parse_solve_response,
    start_isolated_uvicorn_server,
)

EXPERIMENT_ID = "P6_S5_335_CPSAT_ADAPTIVE_LNS_WALL_BINDING_108_RUNS"
PROTOCOL_PATH = "docs/reports/P6_S5_335_LNS_WALL_BINDING_PROTOCOL.md"

# Ön kayıt kararları (protokol §3). Koşudan sonra değiştirilmez.
INSTANCE_SEEDS_335: Tuple[int, ...] = (104, 105, 106)
TIME_LIMIT_SEC: float = 5.0
LNS_STEP_BUDGET_CEILING: int = 1_000_000
LNS_MODE = "adaptive_k4_k6"
LNS_POLICY = "high_cost_priority"

REAL_RUN_ENV_KEY = "QIT_ALLOW_REAL_EXPERIMENT_335"
REAL_RUN_ENV_VALUE = "EXPLICIT_HUMAN_OPERATOR_AUTHORIZED"

# HTTP evidence durma alanları (#334; `qit_solver.http_worker.ADAPTIVE_LNS_STOP_EVIDENCE_KEYS` ile aynı
# olduğu testle sabitlenir). Kayıtta `lns_` önekiyle tutulur.
LNS_STOP_EVIDENCE_KEYS: Tuple[str, ...] = (
    "stop_reason",
    "steps_evaluated",
    "step_budget",
    "wall_budget_seconds",
    "step_budget_exhausted",
    "stopped_by_conservative_guard",
)
STOP_REASON_STEP_BUDGET = "STEP_BUDGET"
STOP_REASON_WALL_BUDGET = "WALL_BUDGET"
STOP_REASON_CONSERVATIVE_GUARD = "CONSERVATIVE_GUARD"
KNOWN_STOP_REASONS = frozenset(
    {STOP_REASON_STEP_BUDGET, STOP_REASON_WALL_BUDGET, STOP_REASON_CONSERVATIVE_GUARD}
)
WALL_BINDING_STOP_REASONS = frozenset({STOP_REASON_WALL_BUDGET, STOP_REASON_CONSERVATIVE_GUARD})
STOP_REASON_NOT_APPLICABLE = "NOT_APPLICABLE"
ERROR_STOP_REASON_MISSING = "LNS_STOP_REASON_MISSING"
ERROR_STOP_REASON_INVALID = "LNS_STOP_REASON_INVALID"

PACKAGE_JSON = "p6_s5_335_benchmark.json"

# 27 yeni örneğin SHA-256 değerleri: üreteç (`make_cra_two_axis_problem`) ile 2026-12-02'de,
# `origin/main` 78804ae üzerinde üretildi. Koşu anında biri farklıysa koşu başlamaz.
FROZEN_INSTANCE_SHA256: Dict[str, str] = {
    "cra_n20_balanced_inst104": "d3b94ec705d9c64be9aa0787c31aa698006876fa0b141804ee6363acc0cd49b0",
    "cra_n40_balanced_inst104": "48151097eba9532e6beff3c0cd484aca2578575f328113209d2ffed98dfb0189",
    "cra_n60_balanced_inst104": "b732fe8035dc74224accc414c14292645eccc4c3326f0d7f611a82eb1f4ceb3d",
    "cra_n20_balanced_inst105": "7fb9e4f509de0505df611b04259ccd0a23864a8bb76a6800cdd217e971a5ee8f",
    "cra_n40_balanced_inst105": "26d715fd3b6b149582ee12b5783343d0fb020d74c9f3255fcaa06e30ffa1f67d",
    "cra_n60_balanced_inst105": "3989ebea2348353c5cd84d335a3b9f8316ef83d44da29a06e202408339f4b99d",
    "cra_n20_balanced_inst106": "c015b54c00086e3308a7a64bf53793ec08454cfe5f07dd7dcc7fcafd6952026d",
    "cra_n40_balanced_inst106": "b7cb1c3059299c91c43b1860d5f89daf102172e7cb14f0911faf773dfe7516dd",
    "cra_n60_balanced_inst106": "93b0a18b9f8410bcd7122c6ac59bbe81a3284e84428dc1ec5a81f2d91e807d9d",
    "cra_n20_tight_constrained_inst104": "c741e64edbfd92749f2610b8b11cc0b02bc1a39e9960be9456d4d24a5fa942d1",
    "cra_n40_tight_constrained_inst104": "5850f2667cded288e7c54200b433702550e0650a62b4aad561675a4807fbe549",
    "cra_n60_tight_constrained_inst104": "204fd706e4ac0f29654a132760213cc541621d4d1a16a95b7292a8816e9037b5",
    "cra_n20_tight_constrained_inst105": "c586c9c18a4dc40a1e5631a335b6c4befb49829b2cd7b9c02eff0089c7145305",
    "cra_n40_tight_constrained_inst105": "98e3f87a2b7e6ff4306ae73dceda85a24fffcda54a89f9c69da9d50f55932748",
    "cra_n60_tight_constrained_inst105": "38f2cbfb51cfcccf7e3c62a461e190f33fd560da9f1cee88f118eede177fea29",
    "cra_n20_tight_constrained_inst106": "c6bf14e2ee67a1dcdc4c14cf1d54a712e4b7f4629e8dac80d007a0fbec82a611",
    "cra_n40_tight_constrained_inst106": "dac804a40caf0180be4924d0eadd7c1a22351893100bd0f2b0eaf09485c5e576",
    "cra_n60_tight_constrained_inst106": "da68d26cdcaf247a9e75dea71f36701579eda45c2d6dacc1b8277aae43d4d82c",
    "cra_n20_heterogeneous_bottleneck_inst104": "1fc14542b0c6ad48ebcb23899ae8bad4cf068fc1d159a1b85d9a937b777001dd",
    "cra_n40_heterogeneous_bottleneck_inst104": "f12307766ba70c3a0d3b0a1b60020941cc255aeacc9b74d8557a654ea18e2985",
    "cra_n60_heterogeneous_bottleneck_inst104": "58cae208a4935d158950545dbb403046748176a8f52d98c18e8eb07c1b80db38",
    "cra_n20_heterogeneous_bottleneck_inst105": "20fd70e7687d6652dc4f88f6878c94b6b7b1d240542f89b1232654cc69743c2d",
    "cra_n40_heterogeneous_bottleneck_inst105": "fdd456964c59c0b56ab5236842736556a2e6022097cc7b61978e71a4ce3e2e67",
    "cra_n60_heterogeneous_bottleneck_inst105": "cd57edcc0f96196f0bec962d519102fa511251106508dbe644cfe051f134e88f",
    "cra_n20_heterogeneous_bottleneck_inst106": "143916b5500679d686ca56518133af9f1dca0506da59a69e22b36129eeab15bb",
    "cra_n40_heterogeneous_bottleneck_inst106": "cc9a45eb00f1c50163041cfc09e4b0b355ae7048f32a4bc26a8c96ce213ca404",
    "cra_n60_heterogeneous_bottleneck_inst106": "a1956d6958057df70b9faeb3e23ec64d171aa10312a0fcb037be127158499d1b",
}

HttpPostFn = Callable[..., Tuple[Optional[int], Dict[str, Any], Optional[float], bool, Optional[str]]]


def build_335_plan() -> Dict[str, Any]:
    """3 ölçek × 3 profil × 3 yeni örnek tohumu × 2 çözücü tohumu × 2 çözücü = 108 koşu."""
    return build_108_experiment_plan(instance_seeds=INSTANCE_SEEDS_335)


def verify_frozen_instance_shas(plan: Dict[str, Any]) -> List[str]:
    """Planın 27 örneğini ön kayıtlı SHA tablosuyla karşılaştırır; uyuşmazlıkları döndürür."""
    errors: List[str] = []
    instances = plan["instances"]
    if set(instances) != set(FROZEN_INSTANCE_SHA256):
        missing = sorted(set(FROZEN_INSTANCE_SHA256) - set(instances))
        extra = sorted(set(instances) - set(FROZEN_INSTANCE_SHA256))
        errors.append(f"Örnek kümesi ön kayıttan farklı: eksik={missing}, fazla={extra}")
    for pid, expected in FROZEN_INSTANCE_SHA256.items():
        got = instances.get(pid, {}).get("sha256")
        if got is not None and got != expected:
            errors.append(f"{pid}: SHA {got} != ön kayıt {expected}")
    return errors


def build_solve_payload_335(
    problem_dict: Dict[str, Any],
    solver: str,
    solver_seed: int,
    time_limit: float = TIME_LIMIT_SEC,
) -> Dict[str, Any]:
    """CP-SAT yükü 108 koşucusuyla aynıdır; LNS yükünde adım bütçesi üst sınıra çekilir."""
    payload = build_solve_payload(problem_dict, solver, solver_seed, time_limit=time_limit)
    if solver == ADAPTIVE_LNS_MATCHED_SOLVER_ID:
        payload["adaptive_lns"] = {
            "budget": LNS_STEP_BUDGET_CEILING,
            "time_limit": time_limit,
            "mode": LNS_MODE,
            "policy": LNS_POLICY,
            "seed": solver_seed,
        }
    return payload


def extract_lns_stop_evidence(response_body: Dict[str, Any]) -> Dict[str, Any]:
    """HTTP `evidence` içindeki durma alanlarını `lns_` önekiyle döndürür; eksik alan None olur."""
    evidence = response_body.get("evidence") if isinstance(response_body, dict) else None
    if not isinstance(evidence, dict):
        evidence = {}
    return {f"lns_{key}": evidence.get(key) for key in LNS_STOP_EVIDENCE_KEYS}


def _not_applicable_stop_fields() -> Dict[str, Any]:
    fields: Dict[str, Any] = {f"lns_{key}": None for key in LNS_STOP_EVIDENCE_KEYS}
    fields["lns_stop_reason"] = STOP_REASON_NOT_APPLICABLE
    return fields


def attach_lns_stop_evidence(record: Dict[str, Any], response_body: Dict[str, Any]) -> Dict[str, Any]:
    """Kayda durma alanlarını ekler. Başarılı bir LNS yanıtında `stop_reason` yoksa ya da tanınmıyorsa
    koşu başarısız sayılır (fail-closed): bu deneyin her LNS koşusu durma nedenini kaydetmek zorundadır."""
    rec = dict(record)
    if rec.get("solver") != ADAPTIVE_LNS_MATCHED_SOLVER_ID:
        rec.update(_not_applicable_stop_fields())
        return rec

    rec.update(extract_lns_stop_evidence(response_body))
    rec["lns_step_budget_requested"] = LNS_STEP_BUDGET_CEILING
    if rec.get("validation_status") != "VALID" or not rec.get("is_feasible"):
        return rec  # zaten başarısız; asıl hata kodu korunur

    reason = rec.get("lns_stop_reason")
    if reason is None:
        error_code = ERROR_STOP_REASON_MISSING
    elif reason not in KNOWN_STOP_REASONS:
        error_code = ERROR_STOP_REASON_INVALID
    else:
        return rec

    rec.update(
        {
            "is_feasible": False,
            "validation_status": "ERROR",
            "solver_status": "FAILED",
            "proof_status": "NONE",
            "result_class": RESULT_CLASS_FAILED,
            "error_code": error_code,
        }
    )
    if rec.get("evidence_class") == REAL_NETWORK_EVIDENCE_CLASS:
        rec["evidence_class"] = REAL_NETWORK_FAILURE_CLASS
    return rec


def summarize_wall_binding(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Manipülasyon kontrolü: geçerli her LNS koşusu süre bütçesiyle mi durdu?"""
    lns_valid = [
        r
        for r in records
        if r.get("solver") == ADAPTIVE_LNS_MATCHED_SOLVER_ID and r.get("validation_status") == "VALID"
    ]
    counts: Dict[str, int] = {}
    for r in lns_valid:
        key = str(r.get("lns_stop_reason"))
        counts[key] = counts.get(key, 0) + 1
    binding = sum(1 for r in lns_valid if r.get("lns_stop_reason") in WALL_BINDING_STOP_REASONS)
    step_budget = counts.get(STOP_REASON_STEP_BUDGET, 0)
    steps: List[int] = [
        int(r["lns_steps_evaluated"]) for r in lns_valid if isinstance(r.get("lns_steps_evaluated"), int)
    ]
    return {
        "lns_valid_runs": len(lns_valid),
        "stop_reason_counts": dict(sorted(counts.items())),
        "wall_binding_runs": binding,
        "step_budget_runs": step_budget,
        "max_steps_evaluated": max(steps) if steps else None,
        "step_budget_ceiling": LNS_STEP_BUDGET_CEILING,
        "wall_binding_holds": bool(lns_valid) and binding == len(lns_valid),
    }


def _load_average() -> Optional[List[float]]:
    """1/5/15 dk yük ortalaması. LNS duvar bütçesine kadar çalıştığı için makine yükü sonucu etkiler."""
    try:
        return [round(v, 2) for v in os.getloadavg()]
    except (AttributeError, OSError):
        return None


def _new_run_id() -> str:
    return f"run_{int(time.time() * 1000)}_{os.getpid()}"


def run_335_benchmark(
    authorize_run: bool = False,
    confirm_real_run: bool = False,
    time_limit: float = TIME_LIMIT_SEC,
    server_url: Optional[str] = None,
    http_post_fn: Optional[HttpPostFn] = None,
    provenance_fn: Optional[Callable[[], Dict[str, Any]]] = None,
    stop_on_scale_failure: bool = True,
    progress_callback: Optional[Callable[[int, int, Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """108 koşuyu çözücü tohumuna göre dengelenmiş sırayla yürütür.

    `http_post_fn` enjekte edilirse koşu sentetik sayılır (gerçek ağ kanıtı üretmez). Gerçek koşu
    iki onay bayrağı olmadan reddedilir.
    """
    if not authorize_run or not confirm_real_run:
        raise ExperimentAuthorizationError(
            "P6/S5 #335 deneyi AWAITING_HUMAN_APPROVAL durumundadır; --authorize-run ve "
            "--confirm-real-run olmadan çalıştırılamaz."
        )

    plan = build_335_plan()
    sha_errors = verify_frozen_instance_shas(plan)
    if sha_errors:
        raise ValueError("Ön kayıtlı örnek SHA'ları tutmuyor: " + "; ".join(sha_errors))

    matrix = plan["matrix"]
    instances = plan["instances"]
    is_synthetic = http_post_fn is not None
    post_fn = http_post_fn or http_post_solve_request

    provenance: Optional[Dict[str, Any]] = None
    if not is_synthetic or provenance_fn is not None:
        try:
            provenance = (provenance_fn or collect_run_provenance)()
        except Exception as exc:  # köken toplanamazsa hata kayda geçer
            provenance = {"collection_error": f"{type(exc).__name__}: {exc}"}

    execution_order = build_execution_order(matrix, counterbalance=True)
    server_startup: Optional[Dict[str, Any]] = None
    if server_url is None and http_post_fn is None:
        server_startup = {}
        server_cm = start_isolated_uvicorn_server(diagnostics_collector=server_startup)
    else:
        server_cm = contextlib.nullcontext(server_url or "http://127.0.0.1:8000")

    load_start = _load_average()
    records: List[Dict[str, Any]] = []
    with server_cm as active_url:
        scale_blocked = active_url is None
        blocked_at_scale: Optional[int] = 0 if active_url is None else None
        blocked_code = "UVICORN_STARTUP_FAILED" if active_url is None else "BLOCKED_BY_PREVIOUS_FAILURE"

        for pos, matrix_idx in enumerate(execution_order, start=1):
            item = matrix[matrix_idx]
            problem_dict = instances[item["problem_id"]]["problem_dict"]
            body: Dict[str, Any] = {}
            blocked = scale_blocked and (
                active_url is None or (stop_on_scale_failure and item["n_tasks"] >= blocked_at_scale)
            )
            if blocked:
                rec = parse_solve_response(
                    response_status=None,
                    response_body={},
                    record_plan=item,
                    problem_dict=problem_dict,
                    latency_ms=None,
                    timed_out=False,
                    error_code=blocked_code,
                    is_mock=is_synthetic,
                    is_blocked=True,
                )
            else:
                assert active_url is not None  # sunucu yoksa her koşu yukarıda engellenir
                payload = build_solve_payload_335(
                    problem_dict, item["solver"], item["solver_seed"], time_limit=time_limit
                )
                status_code, body, lat_ms, timed_out, err_code = post_fn(
                    active_url, payload, timeout=time_limit + 10.0
                )
                rec = parse_solve_response(
                    response_status=status_code,
                    response_body=body,
                    record_plan=item,
                    problem_dict=problem_dict,
                    latency_ms=lat_ms,
                    timed_out=timed_out,
                    error_code=err_code,
                    is_mock=is_synthetic,
                )
            rec = attach_lns_stop_evidence(rec, body if not blocked else {})
            if not blocked and (
                not rec["is_feasible"] or rec["validation_status"] != "VALID" or rec["status_code"] != 200
            ):
                if stop_on_scale_failure and not scale_blocked:
                    scale_blocked = True
                    blocked_at_scale = item["n_tasks"]
            rec["run_index"] = matrix_idx + 1
            rec["execution_position"] = pos
            records.append(rec)
            if progress_callback:
                progress_callback(pos, len(matrix), rec)

    records.sort(key=lambda r: r["run_index"])
    all_ok = all(r.get("validation_status") == "VALID" and r.get("is_feasible") for r in records)
    if is_synthetic:
        status = "MOCK_VERIFIED" if all_ok else "MOCK_FAIL"
        evidence_class = SYNTHETIC_MOCK_EVIDENCE_CLASS
    elif all(r.get("validation_status") == "NOT_RUN" for r in records):
        status, evidence_class = "NOT_RUN", REAL_NETWORK_FAILURE_CLASS
    elif all_ok:
        status, evidence_class = "COMPLETED", REAL_NETWORK_EVIDENCE_CLASS
    else:
        status, evidence_class = "FAIL", REAL_NETWORK_FAILURE_CLASS

    if provenance is not None:
        provenance = dict(provenance)
        provenance["finished_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    return {
        "metadata": {
            "experiment_id": EXPERIMENT_ID,
            "protocol": PROTOCOL_PATH,
            "status": status,
            "evidence_class": evidence_class,
            "evidence_provenance": "INJECTED_HTTP_POST_MOCK" if is_synthetic else "REAL_UVICORN_HTTP",
            "is_mock": is_synthetic,
            "execution_order": EXECUTION_ORDER_COUNTERBALANCED,
            "provenance": provenance,
            "server_startup": server_startup if server_startup is not None else "NOT_APPLICABLE_EXTERNAL_OR_INJECTED",
            "host_load_average": {"start": load_start, "finish": _load_average()},
            "scales": list(P6_S5_S2_SCALES),
            "difficulty_profiles": list(P6_S5_S2_PROFILES),
            "instance_seeds": list(INSTANCE_SEEDS_335),
            "solver_seeds": list(P6_S5_S2_SOLVER_SEEDS),
            "solvers": [s[0] for s in P6_S5_S2_SOLVERS],
            "time_limit_sec": time_limit,
            "lns_config": {
                "budget": LNS_STEP_BUDGET_CEILING,
                "mode": LNS_MODE,
                "policy": LNS_POLICY,
                "time_limit": time_limit,
            },
            "memory_limit": "512 MiB RLIMIT_AS (worker)",
            "total_instances": len(instances),
            "total_runs": len(records),
            "wall_binding": summarize_wall_binding(records),
            "instances": {
                k: {kk: v[kk] for kk in ("problem_id", "n_tasks", "profile", "instance_seed", "sha256")}
                for k, v in instances.items()
            },
        },
        "records": records,
    }


def save_335_package(result: Dict[str, Any], output_dir: Path, run_id: Optional[str] = None) -> Path:
    """Paketi `output_dir/<run_id>/` altına yazar. Durumdan bağımsızdır (başarısız koşu da yazılır);
    var olan dizinin üzerine yazmaz."""
    run_id = run_id or _new_run_id()
    target = Path(output_dir) / run_id
    target.mkdir(parents=True, exist_ok=False)
    result = dict(result)
    result["metadata"] = {**result["metadata"], "run_id": run_id}
    (target / PACKAGE_JSON).write_text(
        json.dumps(result, indent=2, ensure_ascii=False, sort_keys=False), encoding="utf-8"
    )
    return target


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="QIT P6/S5 #335 süre bütçesi bağlayıcı CP-SAT/LNS koşucusu")
    parser.add_argument("--dry-run", action="store_true", help="Matrisi ve SHA kapısını göster; çözücü çalıştırma")
    parser.add_argument("--authorize-run", action="store_true", help="Gerçek koşu izni (yalnız insan onayı)")
    parser.add_argument("--confirm-real-run", action="store_true", help="Gerçek koşu teyidi (yalnız insan onayı)")
    parser.add_argument("--output-dir", type=str, default=None, help="Çıktı kökü (varsayılan reports/p6_s5_335)")
    args = parser.parse_args(argv)

    if args.dry_run:
        plan = build_335_plan()
        errors = verify_frozen_instance_shas(plan)
        print(f"{EXPERIMENT_ID} — DRY-RUN")
        print(f"Örnek: {plan['total_instances']}, koşu: {plan['total_runs']}, örnek tohumları: {list(INSTANCE_SEEDS_335)}")
        print(f"LNS: budget={LNS_STEP_BUDGET_CEILING}, time_limit={TIME_LIMIT_SEC}, mode={LNS_MODE}, policy={LNS_POLICY}")
        for pid, pdata in plan["instances"].items():
            print(f"  {pid:45s} | SHA: {pdata['sha256'][:16]}")
        if errors:
            print("[HATA] SHA kapısı: " + "; ".join(errors), file=sys.stderr)
            return 1
        print("[OK] 27 SHA ön kayıtla eşleşti. Hiçbir çözücü çalıştırılmadı.")
        return 0

    if not args.authorize_run or not args.confirm_real_run:
        print(
            "[HATA] P6/S5 #335 deneyi AWAITING_HUMAN_APPROVAL. Gerçek koşu için insan onayı, "
            "--authorize-run ve --confirm-real-run gerekir. Yalnız --dry-run serbesttir.",
            file=sys.stderr,
        )
        return 2

    if os.environ.get(REAL_RUN_ENV_KEY) != REAL_RUN_ENV_VALUE:
        print(f"[HATA] {REAL_RUN_ENV_KEY} ayarlı değil; gerçek koşu insan onayına bağlıdır.", file=sys.stderr)
        return 1

    result = run_335_benchmark(authorize_run=True, confirm_real_run=True)
    out_root = Path(args.output_dir) if args.output_dir else (REPO_ROOT / "reports" / "p6_s5_335")
    target = save_335_package(result, out_root)
    meta = result["metadata"]
    print(f"[KAYIT] {target / PACKAGE_JSON} — durum {meta['status']}, wall_binding {meta['wall_binding']}")
    return 0 if meta["status"] == "COMPLETED" else 1


if __name__ == "__main__":
    sys.exit(main())
