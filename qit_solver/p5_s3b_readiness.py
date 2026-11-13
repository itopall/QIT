"""QIT P5/S3-b: 720 koşuluk ana deney için hazırlık denetimi ve kesinti-güvenli orkestrasyon (Issue #166).

Yalnız deney ORKESTRASYONU: S2-d/S2-e/S2-f/S3-a altyapısı, üretim çözücüleri, H4.2 ve ``experiments/m3`` DEĞİŞMEZ.
Bu modül 720 koşuluk ana deneyi kendiliğinden ÇALIŞTIRMAZ; ``run_resumable`` yalnız açıkça çağrılırsa koşturur.
Saniye/adım/shot bütçeleri eşdeğer sayılmaz. Kuantum üstünlüğü, üretim hazırlığı veya ölçek iddiası yoktur.

İçerik:
  1. Manifest SHA-256 doğrulaması, 720 koşuluk matrisin açılımı ve tutarlılık denetimi.
  2. Örnek üretilebilirliği ve çözücü destek/uygunluk sınırları denetimi.
  3. Ölçülmüş pilot/probe kayıtlarından kaynak (süre/CPU/bellek/disk) tahmini ve belirsizliği.
  4. ``CheckpointStore``: JSONL günlük (kayıt başına SHA-256 + fsync), atomik başlık, tekilleştirme, kuyruk onarımı, tek yazar kilidi.
  5. ``run_resumable``: kaldığı yerden devam eden, yeniden çalıştırmaya güvenli sıralı yürütücü (tek worker).
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import random
import statistics
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ext_benchmark as ext
from qit_solver import p5_s2e_design as d
from qit_solver.p5_support import SUPPORTED, check_extended_support

SCHEMA_VERSION = "p5_s3b.v1"
CHECKPOINT_SCHEMA = "p5_s3b_checkpoint.v1"
EXPECTED_RUNS = 720
RLIMIT_AS_MB = ext.DEFAULT_RLIMIT_AS_MB
CHILD_ERROR_FATAL = ext.ERROR_RLIMIT_UNAPPLIED   # fail-closed: kayıt edilmez, yürütme durur

# Çözücü destek/uygunluk sınırları (bağımsız beyan; ``ext.preflight`` sonucu ile çapraz denetlenir).
SUPPORT_LIMITS: Dict[str, Dict[str, Any]] = {
    d.SOLVER_CP_SAT: {"family": "constrained_resource_allocation", "min_tasks": 1, "max_tasks": None, "max_qubits": None,
                      "budget": "seconds=2.0, num_workers=1"},
    d.SOLVER_HEURISTIC: {"family": "constrained_resource_allocation", "min_tasks": 1, "max_tasks": None, "max_qubits": None,
                         "budget": "steps=5x500"},
    d.SOLVER_LNS: {"family": "constrained_resource_allocation", "min_tasks": 5, "max_tasks": None, "max_qubits": None,
                   "budget": f"steps={ext.LNS_STEP_BUDGET}, k=4, alt-çözücü CP-SAT 1 s"},
    d.SOLVER_LNS_MATCHED: {"family": "constrained_resource_allocation", "min_tasks": 5, "max_tasks": None, "max_qubits": None,
                           "budget": f"steps={ext.LNS_QAOA_STEP_BUDGET}, k=4, alt-çözücü CP-SAT 1 s"},
    d.SOLVER_LNS_QAOA: {"family": "constrained_resource_allocation", "min_tasks": 5, "max_tasks": None, "max_qubits": 16,
                        "budget": f"steps={ext.LNS_QAOA_STEP_BUDGET}, shots={ext.QUANTUM_SHOTS}/alt-problem, alt-problem ≤4 görev/≤16 qubit"},
    d.SOLVER_QUANTUM_LOCAL: {"family": "constrained_resource_allocation", "min_tasks": 1, "max_tasks": 4, "max_qubits": 16,
                             "budget": f"shots={ext.QUANTUM_SHOTS}"},
}
SIZE_PILOT_TIERS = {"small_low", "small_high", "core_med"}   # S3-a'da ölçülmüş katmanlar


# --------------------------------------------------------------------------------------
# 1. Manifest ve matris
# --------------------------------------------------------------------------------------

def manifest_digest(manifest: Dict[str, Any]) -> str:
    """S2-e ile aynı kanonik SHA-256 (``manifest_sha256`` alanı hariç)."""
    return hashlib.sha256(json.dumps({k: v for k, v in manifest.items() if k != "manifest_sha256"},
                                     sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def load_manifest(path: str | Path) -> Dict[str, Any]:
    """Manifesti okur; kayıtlı SHA-256 yeniden hesaplananla eşleşmezse ValueError (fail-closed)."""
    m = json.loads(Path(path).read_text(encoding="utf-8"))
    if m.get("manifest_sha256") != manifest_digest(m):
        raise ValueError("Manifest SHA-256 uyuşmuyor: dosya değiştirilmiş olabilir.")
    return m


def expand_matrix(manifest: Dict[str, Any], exclude_instances: Iterable[str] = ()) -> List[Dict[str, Any]]:
    """Manifest hücrelerini tekrarlarla koşu satırlarına açar (PROPOSED_NOT_RUN kolları hariç).

    ``run_key`` KOL içerir: aynı (örnek, çözücü, tekrar) farklı kollarda ayrı koşudur (cp_sat her kolda koşar).
    """
    excl = set(exclude_instances)
    reps = int(manifest["design"]["repetitions"])
    rows: List[Dict[str, Any]] = []
    for arm in manifest["arms"]:
        if arm["status"] == "PROPOSED_NOT_RUN":
            continue
        for c in arm["cell_list"]:
            if c["instance_id"] in excl:
                continue
            for rep in range(1, reps + 1):
                rows.append({"arm": arm["name"], "tier": c["tier"], "n_tasks": c["n_tasks"], "band": c["band"], "seed": c["seed"],
                             "instance_id": c["instance_id"], "solver": c["solver"], "repetition": rep,
                             "seed_slot": c.get("seed_slot", c["seed"]),
                             "budget_kind": c["budget_kind"],
                             "run_key": f"{arm['name']}|{c['instance_id']}|{c['solver']}|r{rep}"})
    return rows


def matrix_digest(rows: Sequence[Dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps([r["run_key"] for r in rows], ensure_ascii=False).encode()).hexdigest()


def execution_order(rows: Sequence[Dict[str, Any]], order_seed: int) -> List[Dict[str, Any]]:
    """Deterministik tohumlu karıştırma; devam eden koşu aynı sırayı üretir (anahtara göre sıralanıp karıştırılır)."""
    ordered = sorted(rows, key=lambda r: r["run_key"])
    random.Random(order_seed).shuffle(ordered)
    return ordered


def audit_matrix(manifest: Dict[str, Any], rows: Sequence[Dict[str, Any]], expected_runs: int = EXPECTED_RUNS) -> Dict[str, Any]:
    """Örnek/seed/tekrar/çözücü/problem ailesi/amaç/bütçe türü/eşleştirme anahtarı tutarlılık denetimi."""
    problems: List[str] = []
    design = manifest["design"]
    tiers = {t["name"]: t for t in design["tiers"]}
    slots, reps = set(design["seeds"]), int(design["repetitions"])
    repl = {(x["tier"], x["slot_seed"]): x for x in design.get("seed_replacements", [])}
    seeds = slots | {x["actual_seed"] for x in repl.values()}
    for (t, sl), x in repl.items():
        if x["selection"]["selected"] != x["actual_seed"] or sl not in slots or x["actual_seed"] in slots:
            problems.append(f"seed değişimi {t}/{sl}: seçim izi/yuva tutarsız")
    if len(rows) != expected_runs:
        problems.append(f"koşu sayısı {len(rows)} != {expected_runs}")
    keys = [r["run_key"] for r in rows]
    if len(set(keys)) != len(keys):
        problems.append("yinelenen run_key")
    for r in rows:
        t = tiers.get(r["tier"])
        if t is None:
            problems.append(f"{r['run_key']}: bilinmeyen katman")
            continue
        if (r["n_tasks"], r["band"]) != (t["n"], t["band"]):
            problems.append(f"{r['run_key']}: n/band katmanla uyuşmuyor")
        if r["instance_id"] != d.instance_id(r["tier"], r["seed"]):
            problems.append(f"{r['run_key']}: instance_id seed/katmanla uyuşmuyor")
        if r["seed"] not in seeds:
            problems.append(f"{r['run_key']}: seed manifestte yok")
        exp_seed = repl[(r["tier"], r["seed_slot"])]["actual_seed"] if (r["tier"], r["seed_slot"]) in repl else r["seed_slot"]
        if r["seed"] != exp_seed or r["seed_slot"] not in slots:
            problems.append(f"{r['run_key']}: seed/seed_slot değişim tablosuyla uyuşmuyor")
        if not 1 <= r["repetition"] <= reps:
            problems.append(f"{r['run_key']}: tekrar aralık dışı")
        if r["solver"] not in d.BUDGETS or r["budget_kind"] != d.BUDGETS[r["solver"]]["kind"]:
            problems.append(f"{r['run_key']}: bütçe türü çözücüyle uyuşmuyor")
    # Eşleştirme: her kolda her (örnek, tekrar) için kolun TÜM çözücüleri ve CP-SAT referansı olmalı.
    arm_solvers = {a["name"]: set(a["solvers"]) for a in manifest["arms"] if a["status"] != "PROPOSED_NOT_RUN"}
    by_inst: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_inst[(r["arm"], r["instance_id"])].append(r)
    for (arm, iid), rs in sorted(by_inst.items()):
        for sv in arm_solvers[arm]:
            got = {r["repetition"] for r in rs if r["solver"] == sv}
            if got != set(range(1, reps + 1)):
                problems.append(f"{arm}/{iid}/{sv}: tekrar kümesi eksik/fazla ({sorted(got)})")
        if d.SOLVER_CP_SAT not in {r["solver"] for r in rs}:
            problems.append(f"{arm}/{iid}: CP-SAT referansı yok")
    # Aynı örnek kimliği kollar arasında aynı (n, band, seed) içeriğini göstermeli.
    spec: Dict[str, Tuple[Any, ...]] = {}
    for r in rows:
        sig = (r["tier"], r["n_tasks"], r["band"], r["seed"])
        if spec.setdefault(r["instance_id"], sig) != sig:
            problems.append(f"{r['instance_id']}: kollar arasında farklı (katman,n,band,seed)")
    # Bütçe türleri: çözücü başına TEK tür; eşdeğerlik iddiası yok.
    kinds: Dict[str, set] = defaultdict(set)
    for r in rows:
        kinds[r["solver"]].add(r["budget_kind"])
    if any(len(v) != 1 for v in kinds.values()):
        problems.append("bir çözücü birden çok bütçe türüyle koşuyor")
    if design.get("budget_equivalence", "").split(" ")[0] != "YOK":
        problems.append("manifest bütçe eşdeğerliği reddini içermiyor")
    by = lambda k: dict(sorted(Counter(r[k] for r in rows).items()))  # noqa: E731
    return {"ok": not problems, "problems": problems, "total": len(rows), "unique_instances": len(spec),
            "by_arm": by("arm"), "by_solver": by("solver"), "by_tier": by("tier"),
            "by_seed": {str(k): v for k, v in by("seed").items()}, "by_seed_slot": {str(k): v for k, v in by("seed_slot").items()},
            "seed_replacements": [{"tier": t, "slot": sl, "actual": x["actual_seed"]} for (t, sl), x in sorted(repl.items())], "by_repetition": {str(k): v for k, v in by("repetition").items()},
            "by_budget_kind": by("budget_kind"), "problem_family": "constrained_resource_allocation",
            "objective": ext.OBJECTIVE_NAME}


# --------------------------------------------------------------------------------------
# 2. Üretilebilirlik ve destek/uygunluk
# --------------------------------------------------------------------------------------

def _build_problem(row: Dict[str, Any]) -> Tuple[Optional[Any], Optional[str]]:
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    try:
        return parse_problem_dict(generate_scaling_instance(row["n_tasks"], row["band"], row["seed"], row["instance_id"])), None
    except Exception as exc:  # noqa: BLE001 - üretici RuntimeError/ValueError/ProblemValidationError fırlatabilir
        return None, f"{type(exc).__name__}: {str(exc)[:160]}"


def audit_support(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Her hücre için örnek üretilebilirliği + ``ext.preflight`` kararı + bağımsız sınır denetimi; negatif problar."""
    cache: Dict[str, Tuple[Optional[Any], Optional[str]]] = {}
    ungeneratable: Dict[str, str] = {}
    instance_info: Dict[str, Dict[str, Any]] = {}
    cells: Dict[Tuple[str, str], Dict[str, Any]] = {}
    violations: List[str] = []
    for r in rows:
        iid = r["instance_id"]
        if iid not in cache:
            cache[iid] = _build_problem(r)
            if cache[iid][0] is None:
                ungeneratable[iid] = cache[iid][1] or "?"
        problem, err = cache[iid]
        if problem is not None and iid not in instance_info:
            from qit_solver.scaling_generator import generate_scaling_instance
            gd = generate_scaling_instance(r["n_tasks"], r["band"], r["seed"], iid)
            instance_info[iid] = {"sha256": gd["sha256"], "num_variables": gd["num_variables"], "pressure_band": gd["pressure_band"],
                                  "problem_type": gd["problem_type"], "num_tasks": gd["num_tasks"]}
            i = instance_info[iid]
            if i["pressure_band"] != r["band"] or i["num_tasks"] != r["n_tasks"] or i["problem_type"] != "constrained_resource_allocation":
                violations.append(f"{iid}: üretilen bant/n/aile hedefle uyuşmuyor ({i['pressure_band']}, n={i['num_tasks']})")
            if r["n_tasks"] <= 4 and i["num_variables"] > 16:
                violations.append(f"{iid}: {i['num_variables']} değişken > 16 qubit")
        cell = cells.setdefault((iid, r["solver"]), {"instance_id": iid, "solver": r["solver"], "runs": 0})
        cell["runs"] += 1
        lim = SUPPORT_LIMITS[r["solver"]]
        if r["n_tasks"] < lim["min_tasks"] or (lim["max_tasks"] is not None and r["n_tasks"] > lim["max_tasks"]):
            violations.append(f"{iid}/{r['solver']}: n={r['n_tasks']} bildirilen sınır dışı")
        if problem is None:
            cell.update(decision="GENERATION_FAILED", reason=err, qubits=None)
            continue
        if "decision" not in cell:
            dec, why, q = ext.preflight(r["solver"], problem)
            cell.update(decision=dec, reason=why, qubits=q if isinstance(q, int) else None)
    if ext.QUANTUM_SHOTS > ext.MAX_SHOTS:
        violations.append(f"matris shot sayısı {ext.QUANTUM_SHOTS} > MAX_SHOTS {ext.MAX_SHOTS}")
    dec_counts = Counter(c["decision"] for c in cells.values())
    runs_by_dec: Counter = Counter()
    for c in cells.values():
        runs_by_dec[c["decision"]] += c["runs"]
    unsupported = [c for c in cells.values() if c["decision"] not in (SUPPORTED, "GENERATION_FAILED")]
    gen_failed_runs = sum(r["instance_id"] in ungeneratable for r in rows)
    return {"ok": not ungeneratable and not unsupported and not violations,
            "ungeneratable_instances": ungeneratable, "ungeneratable_runs": gen_failed_runs,
            "executable_runs": len(rows) - gen_failed_runs - sum(c["runs"] for c in unsupported),
            "cell_decisions": dict(dec_counts), "run_decisions": dict(runs_by_dec),
            "unsupported_cells": unsupported, "limit_violations": violations,
            "instances": instance_info, "generated_instances": len(instance_info),
            "max_qubits_observed": max((c["qubits"] or 0 for c in cells.values()), default=0),
            "negative_probes": negative_probes(), "limits": SUPPORT_LIMITS}


def negative_probes() -> Dict[str, Any]:
    """Sınırların gerçekten reddettiğini gösterir: n=10'da quantum_local, n=4'te LNS, MAX_SHOTS üstü shot."""
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    p10 = parse_problem_dict(generate_scaling_instance(10, "MED", 42, "probe10"))
    p4 = parse_problem_dict(generate_scaling_instance(4, "LOW", 42, "probe4"))
    out = {}
    out["quantum_local@n10"] = ext.preflight(d.SOLVER_QUANTUM_LOCAL, p10)[0]
    out["adaptive_lns@n4"] = ext.preflight(d.SOLVER_LNS, p4)[0]
    out["adaptive_lns_matched@n4"] = ext.preflight(d.SOLVER_LNS_MATCHED, p4)[0]
    out["lns_qaoa@n4"] = ext.preflight(d.SOLVER_LNS_QAOA, p4)[0]
    out["quantum_local@shots_over_max"] = check_extended_support(d.SOLVER_QUANTUM_LOCAL, p4, shots=ext.MAX_SHOTS + 1).decision
    out["lns_qaoa@shots_over_max"] = ext.preflight(d.SOLVER_LNS_QAOA, p10, shots=ext.MAX_SHOTS + 1)[0]
    # Bilinen boşluk: p5_support, quantum_local için shot üst sınırını denetlemez (yalnız lns_qaoa yolunda). Matris sabit
    # 1024 shot kullandığından etkisi yok; orkestratör ``audit_support`` içinde ayrıca denetler.
    out["quantum_local_shot_cap_gap"] = out["quantum_local@shots_over_max"] == SUPPORTED
    out["all_rejected"] = all(v != SUPPORTED for k, v in out.items() if k not in ("quantum_local@shots_over_max", "quantum_local_shot_cap_gap"))
    return out


# --------------------------------------------------------------------------------------
# 3. Kaynak tahmini (ölçülmüş kayıtlardan)
# --------------------------------------------------------------------------------------

def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _stats(vals: Sequence[float]) -> Optional[Dict[str, float]]:
    if not vals:
        return None
    return {"n": len(vals), "median": statistics.median(vals), "max": max(vals), "min": min(vals)}


def estimate_resources(rows: Sequence[Dict[str, Any]], pilot: Sequence[Dict[str, Any]],
                       probes: Sequence[Dict[str, Any]] = (), safety: float = 1.5) -> Dict[str, Any]:
    """Süre/CPU/bellek/disk tahmini. Pilot (n=4, n=10 core_med) ve ağır-katman probe ölçümlerinden.

    Katman çarpanı: probe (solver, katman) medyanı / pilot (solver, core_med) medyanı. Ölçüm yoksa çarpan 1 ve katman
    ``EXTRAPOLATED`` işaretlenir. Üç senaryo: tipik (medyan), ihtiyatlı (maks × güvenlik katsayısı × tahmin çarpanı),
    yapısal en kötü (her koşu 30 s zaman aşımı).
    """
    def wall(rec: Dict[str, Any]) -> Optional[float]:
        return rec["wall_seconds"] if _num(rec.get("wall_seconds")) else None

    meas: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for rec in list(pilot) + list(probes):
        if rec.get("status") not in ("NOT_SUPPORTED", "NOT_APPLICABLE") and wall(rec) is not None:
            meas[(rec["solver"], rec["scale_tier"])].append(rec)
    base: Dict[str, Dict[str, Any]] = {}
    for sv in sorted({r["solver"] for r in rows}):
        pool = [rec for (s, t), v in meas.items() if s == sv and t in SIZE_PILOT_TIERS for rec in v]
        probe_only = not pool
        if probe_only:   # pilotta hiç ölçülmemiş çözücü (adaptive_lns): yalnız probe ölçümleri taban olur
            pool = [rec for (s, t), v in meas.items() if s == sv for rec in v]
        base[sv] = {"wall": _stats([wall(x) for x in pool]), "cpu": _stats([x["cpu_user_seconds"] + x["cpu_system_seconds"]
                                    for x in pool if _num(x.get("cpu_user_seconds")) and _num(x.get("cpu_system_seconds"))]),
                    "vm_peak": _stats([x["peak_vm_mb"] for x in pool if _num(x.get("peak_vm_mb"))]), "n": len(pool),
                    "source": "PROBE_ONLY" if probe_only else "PILOT"}

    def core_ref(sv: str) -> Optional[float]:
        v = [wall(x) for x in meas.get((sv, "core_med"), [])]
        return statistics.median(v) if v else None

    # Katman çarpanı (probe'dan); n=14 katmanları large_high probe'unu, n=20 xl_med'i, core_low/high core_high'ı kullanır.
    proxy = {"core_low": "core_high", "core_high": "core_high", "large_med": "large_high", "large_high": "large_high", "xl_med": "xl_med"}
    probe_tiers = {t for (_, t) in meas} - SIZE_PILOT_TIERS

    def factor(sv: str, tier: str) -> Tuple[float, str, float]:
        """(çarpan medyan, durum, çarpan maks)"""
        if tier in SIZE_PILOT_TIERS:
            return 1.0, "MEASURED", 1.0
        src = proxy.get(tier, tier)
        ref = core_ref(sv)
        v = [wall(x) for x in meas.get((sv, src), [])]
        if v and ref:
            return statistics.median(v) / ref, ("MEASURED_PROBE" if src == tier else f"PROXY_{src}"), max(v) / ref
        return 1.0, "EXTRAPOLATED", 1.0

    typical = worst = 0.0
    cpu_typ = 0.0
    per_tier: Dict[str, Dict[str, float]] = defaultdict(lambda: {"typical": 0.0, "conservative": 0.0, "runs": 0})
    status_tier: Dict[Tuple[str, str], str] = {}
    for r in rows:
        b = base[r["solver"]]
        if b["wall"] is None:
            typ_run, max_run, cpu_run = ext.DEFAULT_TIMEOUT_SECONDS, ext.DEFAULT_TIMEOUT_SECONDS, ext.DEFAULT_TIMEOUT_SECONDS
            st = "NO_DATA"
        else:
            if b["source"] == "PROBE_ONLY":   # katman çarpanı için pilot referansı yok: taban medyan, ihtiyatlı ×2
                f_med, st, f_max = 1.0, "PROBE_ONLY", 1.0
            else:
                f_med, st, f_max = factor(r["solver"], r["tier"])
            # Ölçüm yoksa (EXTRAPOLATED/PROBE_ONLY) ihtiyatlı senaryoda ek ×2 belirsizlik çarpanı uygulanır.
            unc = 2.0 if st in ("EXTRAPOLATED", "PROBE_ONLY") else 1.0
            typ_run = b["wall"]["median"] * f_med
            max_run = b["wall"]["max"] * max(f_max, f_med) * safety * unc
            cpu_run = (b["cpu"]["median"] if b["cpu"] else b["wall"]["median"]) * f_med
        status_tier[(r["solver"], r["tier"])] = st
        typical += typ_run
        worst += max_run
        cpu_typ += cpu_run
        pt = per_tier[r["tier"]]
        pt["typical"] += typ_run
        pt["conservative"] += max_run
        pt["runs"] += 1
    vm_all = [x["peak_vm_mb"] for v in meas.values() for x in v if _num(x.get("peak_vm_mb"))]
    vm_max = max(vm_all) if vm_all else None
    rec_bytes = [len(json.dumps(x, ensure_ascii=False)) for x in pilot] or [1500]
    ckpt_mb = len(rows) * (statistics.mean(rec_bytes) + 160) / 2**20
    disk_mb = ckpt_mb * 3.5 + 0.5   # checkpoint + JSON/CSV/MD çıktıları (pilot oranına göre) + pay
    n = len(rows)
    return {
        "runs": n, "basis_runs": {"pilot": len(pilot), "probe": len(probes)}, "per_solver_baseline": base,
        "tier_status": {f"{s}@{t}": v for (s, t), v in sorted(status_tier.items())},
        "extrapolated_cells": sorted(f"{sv}@{t}" for (sv, t), v in status_tier.items() if v == "EXTRAPOLATED"),
        "probe_only_solvers": sorted(sv for sv, v in base.items() if v.get("source") == "PROBE_ONLY"),
        "wall_seconds": {"typical": round(typical, 1), "conservative": round(worst, 1),
                         "structural_worst_all_timeouts": n * ext.DEFAULT_TIMEOUT_SECONDS},
        "wall_hours": {"typical": round(typical / 3600, 2), "conservative": round(worst / 3600, 2),
                       "structural_worst_all_timeouts": round(n * ext.DEFAULT_TIMEOUT_SECONDS / 3600, 2)},
        "cpu_seconds_typical": round(cpu_typ, 1), "cpu_cores_in_use": 1,
        "cpu_note": "tek worker ve thread=1: aynı anda en çok 1 çekirdek; toplam CPU ≈ toplam wall (alt-süreç başlatma dahil).",
        "memory": {"vm_peak_max_observed_mb": vm_max, "rlimit_as_mb": RLIMIT_AS_MB,
                   "headroom_mb": None if vm_max is None else round(RLIMIT_AS_MB - vm_max, 1)},
        "disk_mb_estimate": round(disk_mb, 2), "checkpoint_mb_estimate": round(ckpt_mb, 2),
        "per_tier": {k: {kk: round(vv, 1) for kk, vv in v.items()} for k, v in sorted(per_tier.items())},
        "uncertainty": [
            "Pilot yalnız n=4 (small) ve n=10 core_med katmanlarını ölçtü; core_low/core_high/large/xl wall-time'ı probe ile "
            "kısmen ölçüldü, ölçülmeyenler core_med'den çarpan=1 ile (ihtiyatlı senaryoda ×2) tahmindir.",
            "Pilot koşu başına yalnız 4 tekrar × 2 seed; tek makine (20 CPU, Linux 6.8); başka donanımda süre değişir.",
            "CP-SAT zorluk bandı HIGH/n≥14'te 2 s sınırına dayanabilir (yapısal üst sınır koşu başına ≈2.5 s).",
            "lns_qaoa süresi alt-problem qubit sayısına bağlıdır; n=14/20'de en kötü komşuluk ≤16 qubit sınırındadır (preflight ile doğrulandı).",
            "VmPeak (RLIMIT_AS ile aynı ölçüt) n=20'de probe ile yalnız 1-2 örnekte ölçüldü; aşım fail-closed (OOM kaydı) olur.",
        ],
    }


# --------------------------------------------------------------------------------------
# 4. Checkpoint (JSONL günlük)
# --------------------------------------------------------------------------------------

class CheckpointError(RuntimeError):
    """Checkpoint bütünlüğü/uyumu bozuk: yürütme durur (sessiz üzerine yazma YOK)."""


def _line_sha(key: str, record: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps([key, record], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _fsync_dir(path: Path) -> None:
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class CheckpointStore:
    """Kesinti-güvenli kayıt günlüğü.

    Dosya: ilk satır başlık (``manifest_sha256``, ``matrix_sha256``, dışlamalar, sınırlar), sonra her satır
    ``{"k": run_key, "sha": sha256, "r": kayıt}``. Başlık ``tmp + fsync + os.replace`` ile atomik yazılır; her kayıt
    satırı ``flush + fsync`` ile işlenir. Yükleme: son satır yırtık/bozuksa (kesinti) KIRPILIR ve yalnız o satır kaybolur;
    ortadaki bozuk satır, SHA uyuşmazlığı, manifest/matris uyuşmazlığı → ``CheckpointError`` (fail-closed).
    Aynı ``run_key`` ikinci kez eklenirse yok sayılır (ilk kayıt kazanır; tekilleştirme) ve sayılır.
    Tek yazar: ``flock`` ile ikinci süreç reddedilir.
    """

    def __init__(self, path: str | Path, manifest_sha256: str, matrix_sha256: str, *, exclusions: Sequence[str] = (),
                 limits: Optional[Dict[str, Any]] = None) -> None:
        self.path = Path(path)
        self.manifest_sha256 = manifest_sha256
        self.matrix_sha256 = matrix_sha256
        self.exclusions = sorted(exclusions)
        self.limits = limits or {"workers": 1, "rlimit_as_mb": RLIMIT_AS_MB, "timeout_default": ext.DEFAULT_TIMEOUT_SECONDS,
                                 "timeout_max": ext.MAX_TIMEOUT_SECONDS, "thread_env": ext.THREAD_ENV}
        self.records: Dict[str, Dict[str, Any]] = {}
        self.duplicates_ignored = 0
        self.truncated_tail = False
        self._fh: Any = None
        self._lock_fh: Any = None

    # -- yaşam döngüsü ------------------------------------------------------------------
    def open(self) -> "CheckpointStore":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_fh = open(str(self.path) + ".lock", "a+")
        try:
            fcntl.flock(self._lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self._lock_fh.close()
            self._lock_fh = None
            raise CheckpointError("Checkpoint başka bir süreç tarafından kilitli (tek worker kuralı).") from exc
        try:
            if self.path.exists() and self.path.stat().st_size > 0:
                self._load()
            else:
                self._write_header()
            self._fh = open(self.path, "a", encoding="utf-8")
        except BaseException:
            self.close()
            raise
        return self

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None
        if self._lock_fh:
            try:
                fcntl.flock(self._lock_fh, fcntl.LOCK_UN)
            finally:
                self._lock_fh.close()
                self._lock_fh = None

    def __enter__(self) -> "CheckpointStore":
        return self.open()

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- G/Ç ----------------------------------------------------------------------------
    def _header(self) -> Dict[str, Any]:
        return {"schema": CHECKPOINT_SCHEMA, "manifest_sha256": self.manifest_sha256, "matrix_sha256": self.matrix_sha256,
                "exclusions": self.exclusions, "limits": self.limits, "created_unix": round(time.time(), 3)}

    def _write_header(self) -> None:
        tmp = self.path.with_name(self.path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(self._header(), sort_keys=True, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.path)
        _fsync_dir(self.path.parent)

    def _load(self) -> None:
        raw = self.path.read_bytes()
        lines = raw.split(b"\n")
        clean_tail = raw.endswith(b"\n")
        if lines and lines[-1] == b"":
            lines = lines[:-1]
        if not lines:
            raise CheckpointError("Checkpoint boş/başlıksız.")
        try:
            head = json.loads(lines[0])
        except json.JSONDecodeError as exc:
            raise CheckpointError("Checkpoint başlığı bozuk.") from exc
        if head.get("schema") != CHECKPOINT_SCHEMA:
            raise CheckpointError(f"Checkpoint şeması uyuşmuyor: {head.get('schema')!r}")
        if head.get("manifest_sha256") != self.manifest_sha256:
            raise CheckpointError("Checkpoint manifest SHA-256 değeri geçerli manifestle uyuşmuyor (başka deney).")
        if head.get("matrix_sha256") != self.matrix_sha256 or head.get("exclusions") != self.exclusions:
            raise CheckpointError("Checkpoint matris/dışlama kümesi geçerli matrisle uyuşmuyor.")
        good_len = len(lines[0]) + 1
        for i, ln in enumerate(lines[1:], start=1):
            last = i == len(lines) - 1
            try:
                obj = json.loads(ln)
                key, rec, sha = obj["k"], obj["r"], obj["sha"]
                if sha != _line_sha(key, rec):
                    raise ValueError("sha")
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                if last:   # kesinti: yırtık son satır → kırp
                    self.truncated_tail = True
                    break
                raise CheckpointError(f"Checkpoint satır {i + 1} bozuk (ortada): fail-closed.") from exc
            if key in self.records:
                self.duplicates_ignored += 1
            else:
                self.records[key] = rec
            good_len += len(ln) + 1
        if self.truncated_tail:
            with open(self.path, "r+b") as fh:
                fh.truncate(good_len)
                fh.flush()
                os.fsync(fh.fileno())
        elif not clean_tail:   # son satır sağlam ama "\n" eksik: yeni kayıt bitişmesin
            with open(self.path, "ab") as fh:
                fh.write(b"\n")
                fh.flush()
                os.fsync(fh.fileno())

    # -- API ----------------------------------------------------------------------------
    def has(self, key: str) -> bool:
        return key in self.records

    def add(self, key: str, record: Dict[str, Any]) -> bool:
        """Kaydı ekler. Aynı anahtar varsa False (yok sayıldı; ilk kayıt korunur)."""
        if self._fh is None:
            raise CheckpointError("Checkpoint açık değil.")
        if key in self.records:
            self.duplicates_ignored += 1
            return False
        self._fh.write(json.dumps({"k": key, "sha": _line_sha(key, record), "r": record}, sort_keys=True, ensure_ascii=False) + "\n")
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self.records[key] = record
        return True

    def pending(self, ordered_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [r for r in ordered_rows if r["run_key"] not in self.records]

    def verify_against(self, rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        keys = {r["run_key"] for r in rows}
        extra = sorted(set(self.records) - keys)
        return {"ok": not extra, "done": len(set(self.records) & keys), "pending": len(keys - set(self.records)),
                "outside_matrix": extra[:10], "duplicates_ignored": self.duplicates_ignored}


# --------------------------------------------------------------------------------------
# 5. Yürütücü
# --------------------------------------------------------------------------------------

def run_one(row: Dict[str, Any], *, timeout_seconds: float = ext.DEFAULT_TIMEOUT_SECONDS, rlimit_as_mb: Optional[float] = RLIMIT_AS_MB,
            worker_cmd: Optional[Sequence[str]] = None, problem_cache: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Tek koşu: S2-d işçisi alt-süreçte (RLIMIT_AS fail-closed, thread=1, timeout kenetli). S2-d mantığını yansıtır."""
    timeout, _ = ext.clamp_timeout(timeout_seconds)
    cfg = ext.ExtInstanceConfig(row["instance_id"], row["tier"], row["n_tasks"], row["band"], row["seed"])
    cache = problem_cache if problem_cache is not None else {}
    if row["instance_id"] not in cache:
        cache[row["instance_id"]] = _build_problem(row)[0]
    problem = cache[row["instance_id"]]
    budget = ext.CP_SAT_BUDGET_SECONDS
    if problem is not None:
        decision, reason, qubits = ext.preflight(row["solver"], problem)
    else:
        decision, reason, qubits = SUPPORTED, "", ext.NOT_APPLICABLE   # işçi INPUT_REJECTED üretir
    if decision != SUPPORTED:
        rec = ext.build_ext_skipped_record(cfg, row["solver"], row["repetition"], budget, decision, reason, qubits=qubits)
    else:
        bad = ext.validate_rlimit_request(rlimit_as_mb)
        if bad:   # ebeveyn tarafı fail-closed
            raw = {"wall": None, "cpu_user": None, "cpu_system": None, "max_rss_mb": None, "exit_code": None, "signal": None,
                   "timed_out": False, "stderr_tail": "", "returncode": None,
                   "payload": {"status": "ERROR", "error_class": ext.ERROR_RLIMIT_UNAPPLIED, "rlimit_error": bad,
                               "rlimit_applied_mb": None, "error_message": f"RLIMIT_AS isteği geçersiz; çözücü başlatılmadı: {bad}"}}
        else:
            spec = {"config": asdict(cfg), "solver": row["solver"], "budget_seconds": budget, "shots": ext.QUANTUM_SHOTS,
                    "steps": None, "rlimit_as_mb": rlimit_as_mb}
            raw = pb.run_isolated(spec, timeout, worker_cmd=worker_cmd or ext._worker_cmd(), env_overrides=ext.THREAD_ENV)
        rec = ext.build_ext_record(cfg, row["solver"], row["repetition"], budget, raw, rlimit_as_mb=rlimit_as_mb, qubits=qubits)
    out = rec.to_dict()
    out["arm"], out["run_key"] = row["arm"], row["run_key"]
    return out


def run_resumable(rows: Sequence[Dict[str, Any]], store: CheckpointStore, order_seed: int, *, max_runs: Optional[int] = None,
                  wall_cap_seconds: Optional[float] = None, runner: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None
                  ) -> Dict[str, Any]:
    """Bekleyen koşuları deterministik sırayla, tek tek ve her biri sonrası checkpoint'leyerek yürütür.

    Yeniden çağrıldığında tamamlanmışları ATLAR (tekrar çalıştırma güvenli). ``max_runs``/``wall_cap_seconds`` kontrollü
    durdurma içindir. ``RLIMIT_UNAPPLIED`` kaydı checkpoint'e yazılmaz ve yürütme durur (fail-closed).
    """
    runner = runner or run_one
    order = execution_order(rows, order_seed)
    todo = store.pending(order)
    t0, executed = time.perf_counter(), 0
    stopped = "COMPLETED"
    cache: Dict[str, Any] = {}
    for row in todo:
        if max_runs is not None and executed >= max_runs:
            stopped = "MAX_RUNS"
            break
        if wall_cap_seconds is not None and time.perf_counter() - t0 >= wall_cap_seconds:
            stopped = "WALL_CAP"
            break
        rec = runner(row) if runner is not run_one else run_one(row, problem_cache=cache)
        if rec.get("error_class") == CHILD_ERROR_FATAL:
            raise CheckpointError(f"{row['run_key']}: RLIMIT_AS uygulanamadı; fail-closed durduruldu (kayıt yazılmadı).")
        store.add(row["run_key"], rec)
        executed += 1
    left = len(store.pending(order))
    return {"executed": executed, "remaining": left, "stopped": stopped if left else "COMPLETED",
            "elapsed_seconds": round(time.perf_counter() - t0, 3), "duplicates_ignored": store.duplicates_ignored}


# --------------------------------------------------------------------------------------
# 6. Karar
# --------------------------------------------------------------------------------------

def rlimit_probe() -> Tuple[bool, str]:
    """RLIMIT_AS 512 MiB'in alt-süreçte işçi ile aynı kod yoluyla uygulanıp doğrulandığını dener."""
    import subprocess
    import sys
    if not sys.platform.startswith("linux"):
        return False, "Linux değil"
    p = subprocess.run([sys.executable, "-c", "from qit_solver import p5_ext_benchmark as e; r=e._apply_rlimit(512); print('OK' if r is None else r)"],
                       capture_output=True, text=True, timeout=30, cwd=str(Path(__file__).resolve().parent.parent))
    out = p.stdout.strip()
    return out == "OK", out or p.stderr.strip()[:200]


def decide(*, manifest_ok: bool, matrix_audit: Dict[str, Any], support: Dict[str, Any], estimate: Dict[str, Any],
           rlimit_ok: bool, resume_ok: bool, probe_errors: Sequence[str] = (), max_hours: float = 12.0) -> Dict[str, Any]:
    """READY yalnız TÜM engeller yoksa; her engel gerekçeyle listelenir."""
    b: List[str] = []
    if not manifest_ok:
        b.append("manifest SHA-256 doğrulanamadı")
    if not matrix_audit["ok"]:
        b += [f"matris denetimi: {p}" for p in matrix_audit["problems"][:5]]
    if support["ungeneratable_instances"]:
        b.append(f"{len(support['ungeneratable_instances'])} örnek üretilemiyor ({support['ungeneratable_runs']} koşu çalıştırılamaz): "
                 + ", ".join(sorted(support["ungeneratable_instances"])))
    if support["unsupported_cells"]:
        b.append(f"{len(support['unsupported_cells'])} hücre desteklenmiyor/uygulanamaz")
    if support["limit_violations"]:
        b.append("bildirilen çözücü sınırları ihlal ediliyor")
    if not support["negative_probes"]["all_rejected"]:
        b.append("sınır negatif probları reddetmedi")
    if not rlimit_ok:
        b.append("RLIMIT_AS 512 MiB uygulanamadı (fail-closed)")
    vm = estimate["memory"]["vm_peak_max_observed_mb"]
    if vm is None or vm >= RLIMIT_AS_MB:
        b.append(f"VmPeak {vm} MiB ≥ {RLIMIT_AS_MB} MiB veya ölçülmedi")
    if not resume_ok:
        b.append("checkpoint/devam/tekrar çalıştırma testi başarısız")
    if probe_errors:
        b.append("probe koşuları hata verdi: " + "; ".join(list(probe_errors)[:3]))
    if estimate["wall_hours"]["conservative"] > max_hours:
        b.append(f"ihtiyatlı süre {estimate['wall_hours']['conservative']} sa > {max_hours} sa")
    return {"decision": "BLOCKED" if b else "READY", "blockers": b}
