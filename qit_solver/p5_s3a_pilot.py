"""QIT P5/S3-a: 80 koşuluk deterministik eşleştirilmiş pilot (Issue #166).

S2-d/S2-e/S2-f altyapısını DEĞİŞTİRMEDEN kullanır (``p5_ext_benchmark`` alt-süreç işçisi, ``p5_s2e_design`` istatistikleri).
Üretim çözücüleri, H4.2 ve ``experiments/m3`` değişmez. Saniye/adım/shot bütçeleri eşdeğer sayılmaz.
Kuantum üstünlüğü, üretim hazırlığı veya ölçek iddiası yoktur.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from qit_solver import p5_ext_benchmark as ext
from qit_solver import p5_s2e_design as d
from qit_solver.p5_support import SUPPORTED

SCHEMA_VERSION = "p5_s3a.v1"
CORE_SEEDS = (42, 101)
QUANTUM_SEEDS = (42, 20261104)  # n=4 HIGH seed 101 üreteçte kalibre edilemez (RuntimeError) → S2-d ile aynı seed çifti
PILOT_SEEDS = tuple(sorted(set(CORE_SEEDS) | set(QUANTUM_SEEDS)))
PILOT_REPETITIONS = 4
PILOT_RUNS = 80
TOTAL_WALL_CAP_SECONDS = 120.0     # tahmini toplam süre bu sınırı aşarsa BLOCKED
SAFETY_FACTOR = 1.5
CORE_SOLVERS = (d.SOLVER_CP_SAT, d.SOLVER_HEURISTIC, d.SOLVER_LNS_MATCHED, d.SOLVER_LNS_QAOA)
QUANTUM_SOLVERS = (d.SOLVER_CP_SAT, d.SOLVER_HEURISTIC, d.SOLVER_QUANTUM_LOCAL)
# (kol, katman, n, band, çözücüler, seed'ler)
ARM_SPECS = (
    ("A2_core", "core_med", 10, "MED", CORE_SOLVERS, CORE_SEEDS),
    ("B_quantum_small", "small_low", 4, "LOW", QUANTUM_SOLVERS, QUANTUM_SEEDS),
    ("B_quantum_small", "small_high", 4, "HIGH", QUANTUM_SOLVERS, QUANTUM_SEEDS),
)
FALLBACK_SECONDS = 30.0  # smoke verisi olmayan çözücü için ihtiyatlı koşu başı tahmin


def build_groups() -> Dict[str, Dict[str, Any]]:
    groups: Dict[str, Dict[str, Any]] = {}
    for arm, tier, n, band, solvers, seeds in ARM_SPECS:
        g = groups.setdefault(arm, {"instances": [], "solvers": ()})
        g["instances"] += [ext.ExtInstanceConfig(d.instance_id(tier, s), tier, n, band, s) for s in seeds]
        g["solvers"] = tuple(dict.fromkeys(g["solvers"] + tuple(solvers)))
    return groups


def build_matrix(repetitions: int = PILOT_REPETITIONS) -> List[Dict[str, Any]]:
    """Deterministik hücre×tekrar listesi (sıra: kol, örnek, çözücü, tekrar)."""
    rows = []
    for arm, tier, n, band, solvers, seeds in ARM_SPECS:
        for s in seeds:
            for sv in solvers:
                for rep in range(1, repetitions + 1):
                    rows.append({"arm": arm, "tier": tier, "n_tasks": n, "band": band, "seed": s, "instance_id": d.instance_id(tier, s),
                                 "solver": sv, "repetition": rep, "budget_kind": d.BUDGETS[sv]["kind"]})
    return rows


def validate_matrix(matrix: Sequence[Dict[str, Any]], expected_runs: int = PILOT_RUNS) -> Dict[str, Any]:
    """Denge ve eşleştirme denetimi: her (örnek, tekrar) için kol çözücülerinin TAMAMI var; CP-SAT referansı her yerde."""
    problems: List[str] = []
    if len(matrix) != expected_runs:
        problems.append(f"koşu sayısı {len(matrix)} != {expected_runs}")
    keys = [(r["instance_id"], r["solver"], r["repetition"]) for r in matrix]
    if len(set(keys)) != len(keys):
        problems.append("yinelenen (örnek, çözücü, tekrar)")
    per_inst: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in matrix:
        per_inst[r["instance_id"]].append(r)
    arm_solvers = {a: set(sv) for a, _, _, _, sv, _ in ARM_SPECS}
    for iid, rs in per_inst.items():
        arm = rs[0]["arm"]
        reps = {r["repetition"] for r in rs}
        for sv in arm_solvers[arm]:
            got = {r["repetition"] for r in rs if r["solver"] == sv}
            if got != reps:
                problems.append(f"{iid}/{sv}: tekrar kümesi eşleşmiyor")
        if d.SOLVER_CP_SAT not in {r["solver"] for r in rs}:
            problems.append(f"{iid}: CP-SAT referansı yok")
    by = lambda k: dict(sorted(Counter(r[k] for r in matrix).items()))  # noqa: E731
    return {"ok": not problems, "problems": problems, "total": len(matrix), "by_arm": by("arm"), "by_solver": by("solver"),
            "by_tier": by("tier"), "by_seed": {str(k): v for k, v in by("seed").items()}, "by_repetition": {str(k): v for k, v in by("repetition").items()},
            "by_budget_kind": by("budget_kind")}


def unsupported_cells(matrix: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Çalıştırmadan önce S2-d/S2-f ön kontrolüyle desteklenmeyen/uygulanamaz hücreler."""
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    out, cache = [], {}
    for r in matrix:
        if r["repetition"] != 1:
            continue
        p = cache.get(r["instance_id"])
        if p is None:
            p = cache[r["instance_id"]] = parse_problem_dict(
                generate_scaling_instance(r["n_tasks"], r["band"], r["seed"], r["instance_id"]))
        decision, reason, _ = ext.preflight(r["solver"], p)
        if decision != SUPPORTED:
            out.append({"instance_id": r["instance_id"], "solver": r["solver"], "decision": decision, "reason": reason})
    return out


def _meminfo_available_mb() -> Optional[float]:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1024
    except OSError:
        return None
    return None


def estimate_resources(matrix: Sequence[Dict[str, Any]], smoke_records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Ölçülmüş S2-f smoke kayıtlarından (çözücü başına medyan/maks wall, maks VmPeak) toplam süre ve bellek tahmini."""
    per: Dict[str, Dict[str, Any]] = {}
    for sv in sorted({r["solver"] for r in matrix}):
        ws = sorted(float(x["wall_seconds"]) for x in smoke_records if x["solver"] == sv and isinstance(x.get("wall_seconds"), (int, float)))
        vm = [float(x["peak_vm_mb"]) for x in smoke_records if x["solver"] == sv and isinstance(x.get("peak_vm_mb"), (int, float))]
        per[sv] = {"n_smoke": len(ws), "median_wall": ws[len(ws) // 2] if ws else None, "max_wall": ws[-1] if ws else None,
                   "max_vm_peak_mb": max(vm) if vm else None}
    typical = sum((per[r["solver"]]["median_wall"] or FALLBACK_SECONDS) for r in matrix)
    worst_obs = sum((per[r["solver"]]["max_wall"] or FALLBACK_SECONDS) for r in matrix)
    conservative = worst_obs * SAFETY_FACTOR
    vm_max = max((v["max_vm_peak_mb"] or 0.0) for v in per.values())
    free = shutil.disk_usage(".").free / 2**20
    return {"per_solver": per, "runs": len(matrix), "typical_seconds": round(typical, 1), "worst_observed_seconds": round(worst_obs, 1),
            "conservative_seconds": round(conservative, 1), "safety_factor": SAFETY_FACTOR,
            "per_run_timeout_seconds": ext.DEFAULT_TIMEOUT_SECONDS, "timeout_hard_max_seconds": ext.MAX_TIMEOUT_SECONDS,
            "timeout_worst_case_seconds": len(matrix) * ext.DEFAULT_TIMEOUT_SECONDS,
            "max_vm_peak_mb_observed": vm_max, "rlimit_as_mb": ext.DEFAULT_RLIMIT_AS_MB,
            "est_disk_mb": round(len(matrix) * 0.01 + 0.5, 2), "disk_free_mb": round(free),
            "mem_available_mb": _meminfo_available_mb(), "workers": 1, "threads": ext.THREAD_ENV}


def preflight(matrix: Sequence[Dict[str, Any]], smoke_records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Pilot başlamadan önce kısa denetim. ``decision`` ∈ {RUN, BLOCKED}."""
    est = estimate_resources(matrix, smoke_records)
    blockers: List[str] = []
    if not sys.platform.startswith("linux"):
        blockers.append("Linux değil: RLIMIT_AS fail-closed sağlanamaz")
    # RLIMIT_AS'in alt-süreçte gerçekten uygulanıp doğrulandığını işçi ile aynı kod yoluyla dene.
    probe = subprocess.run([sys.executable, "-c",
                            "from qit_solver import p5_ext_benchmark as e; r=e._apply_rlimit(512); print('OK' if r is None else r)"],
                           capture_output=True, text=True, timeout=30, cwd=str(Path(__file__).resolve().parent.parent))
    rlimit_ok = probe.stdout.strip() == "OK"
    if not rlimit_ok:
        blockers.append(f"RLIMIT_AS 512 MiB uygulanamadı: {(probe.stdout + probe.stderr).strip()[:200]}")
    if est["conservative_seconds"] > TOTAL_WALL_CAP_SECONDS:
        blockers.append(f"tahmini süre {est['conservative_seconds']} s > {TOTAL_WALL_CAP_SECONDS} s")
    if est["max_vm_peak_mb_observed"] >= ext.DEFAULT_RLIMIT_AS_MB:
        blockers.append(f"gözlenen VmPeak {est['max_vm_peak_mb_observed']:.0f} MiB ≥ {ext.DEFAULT_RLIMIT_AS_MB} MiB")
    if est["mem_available_mb"] is not None and est["mem_available_mb"] < ext.DEFAULT_RLIMIT_AS_MB * 2:
        blockers.append(f"kullanılabilir bellek yetersiz: {est['mem_available_mb']:.0f} MiB")
    if est["disk_free_mb"] < 50:
        blockers.append(f"disk yetersiz: {est['disk_free_mb']} MiB")
    if any(v["n_smoke"] == 0 for v in est["per_solver"].values()):
        blockers.append("bazı çözücüler için ölçülmüş smoke süresi yok (ihtiyatlı varsayım kullanıldı)")
    return {"decision": "BLOCKED" if blockers else "RUN", "blockers": blockers, "rlimit_probe_ok": rlimit_ok, "estimate": est,
            "platform": platform.platform(), "python": sys.version.split()[0], "cpu_count": os.cpu_count()}


# --------------------------------------------------------------------------------------
# Doğrulama ve çalıştırma
# --------------------------------------------------------------------------------------

def _is_num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def validate_pairing(records: Sequence[Dict[str, Any]], matrix: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Her (örnek, çözücü, tekrar) için tam bir kayıt var mı; seed/örnek kimliği eşleşiyor mu; LNS hizalama SHA'ları eşit mi."""
    problems: List[str] = []
    idx: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        idx[(r["instance_id"], r["solver"], r["repetition"])].append(r)
    for m in matrix:
        rs = idx.get((m["instance_id"], m["solver"], m["repetition"]), [])
        if len(rs) != 1:
            problems.append(f"{m['instance_id']}/{m['solver']}/rep{m['repetition']}: {len(rs)} kayıt")
        elif rs[0]["seed"] != m["seed"]:
            problems.append(f"{m['instance_id']}/{m['solver']}: seed uyuşmuyor")
    extra = set(idx) - {(m["instance_id"], m["solver"], m["repetition"]) for m in matrix}
    if extra:
        problems.append(f"matris dışı {len(extra)} kayıt")
    align = []
    for (iid, sv, rep), rs in sorted(idx.items()):
        if sv != d.SOLVER_LNS_MATCHED or not rs:
            continue
        q = idx.get((iid, d.SOLVER_LNS_QAOA, rep))
        a = (rs[0].get("budget_detail") or {}).get("alignment")
        b = ((q[0].get("budget_detail") or {}).get("alignment")) if q else None
        if not a or not b:
            align.append({"instance_id": iid, "repetition": rep, "initial_sha_equal": None, "neighborhood_sha_equal": None,
                          "note": "hizalama kaydı yok"})
            continue
        align.append({"instance_id": iid, "repetition": rep,
                      "initial_sha_equal": a["initial_assignment_sha256"] == b["initial_assignment_sha256"],
                      "neighborhood_sha_equal": a["neighborhood_trace_sha256"] == b["neighborhood_trace_sha256"],
                      "steps_matched": a["steps_executed"], "steps_qaoa": b["steps_executed"]})
    bad_align = [x for x in align if x["initial_sha_equal"] is False or x["neighborhood_sha_equal"] is False]
    if bad_align:
        problems.append(f"{len(bad_align)} LNS hizalama uyuşmazlığı")
    return {"ok": not problems, "problems": problems, "records": len(records), "lns_alignment": align}


def repeatability(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Aynı (örnek, çözücü) için tekrarlar arasında durum+amaç özdeş mi (süre hariç)."""
    g: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        if r["status"] not in ("NOT_SUPPORTED", "NOT_APPLICABLE"):
            g[(r["instance_id"], r["solver"])].append(r)
    cells = []
    for (iid, sv), rs in sorted(g.items()):
        sig = {(r["status"], r["objective"]) for r in rs}
        cells.append({"instance_id": iid, "solver": sv, "reps": len(rs), "identical": len(sig) == 1,
                      "signatures": sorted(map(str, sig)) if len(sig) > 1 else None})
    return {"cells": len(cells), "identical": sum(c["identical"] for c in cells),
            "non_identical": [c for c in cells if not c["identical"]]}


def distribution(records: Sequence[Dict[str, Any]], matrix: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
    arm_of = {m["instance_id"]: m["arm"] for m in matrix}
    def c(f):
        return dict(sorted(Counter(str(f(r)) for r in records).items()))
    return {"total": len(records), "by_arm": c(lambda r: arm_of.get(r["instance_id"], r["group"])), "by_solver": c(lambda r: r["solver"]),
            "by_tier": c(lambda r: r["scale_tier"]), "by_seed": c(lambda r: r["seed"]), "by_repetition": c(lambda r: r["repetition"]),
            "by_status": c(lambda r: r["status"]), "by_error_class": c(lambda r: r["error_class"]),
            "by_exit_code": c(lambda r: r["exit_code"]),
            "by_solver_status": c(lambda r: f"{r['solver']}|{r['status']}")}


def resource_stats(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    g: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        if r["status"] not in ("NOT_SUPPORTED", "NOT_APPLICABLE"):
            g[(r["solver"], r["scale_tier"])].append(r)
    for (sv, tier), rs in sorted(g.items()):
        def col(f):
            return d.describe([f(r) for r in rs if _is_num(f(r))])
        rows.append({"solver": sv, "tier": tier, "runs": len(rs),
                     "wall_seconds": col(lambda r: r["wall_seconds"]),
                     "cpu_seconds": col(lambda r: (r["cpu_user_seconds"] + r["cpu_system_seconds"])
                                        if _is_num(r["cpu_user_seconds"]) and _is_num(r["cpu_system_seconds"]) else None),
                     "vmhwm_mb": col(lambda r: r["peak_rss_mb"]), "vmpeak_mb": col(lambda r: r["peak_vm_mb"])})
    return rows


def run_pilot(preflight_result: Dict[str, Any], matrix: Sequence[Dict[str, Any]], timeout_seconds: float = ext.DEFAULT_TIMEOUT_SECONDS,
              runner=ext.run_ext_benchmark) -> Dict[str, Any]:
    if preflight_result["decision"] != "RUN":
        raise RuntimeError("preflight BLOCKED: pilot çalıştırılmaz")
    res = runner(groups=build_groups(), repetitions=PILOT_REPETITIONS, timeout_seconds=timeout_seconds,
                 rlimit_as_mb=ext.DEFAULT_RLIMIT_AS_MB)
    records = res["results"]
    analysis = d.analyze(records)
    return {
        "schema_version": SCHEMA_VERSION, "issue": 166, "stage": "P5/S3-a", "status": "COMPLETED",
        "metadata": {**res["metadata"], "title": "QIT P5/S3-a: 80 koşuluk eşleştirilmiş pilot", "pilot_seeds": list(PILOT_SEEDS),
                     "repetitions": PILOT_REPETITIONS, "workers": 1,
                     "budget_equivalence": "YOK — saniye/adım/shot çevrilmez",
                     "no_claims": "Kuantum avantajı/üstünlüğü, üretim hazırlığı veya ölçek iddiası yoktur; H4.2 hükmü üretilmez."},
        "preflight": preflight_result, "matrix": list(matrix), "matrix_validation": validate_matrix(matrix),
        "pairing_validation": validate_pairing(records, matrix), "repeatability": repeatability(records),
        "distribution": distribution(records, matrix), "resource_stats": resource_stats(records), "analysis": analysis,
        "unsupported": [r for r in records if r["status"] in ("NOT_SUPPORTED", "NOT_APPLICABLE")],
        "results": records,
    }


def blocked_report(preflight_result: Dict[str, Any], matrix: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "issue": 166, "stage": "P5/S3-a", "status": "BLOCKED",
            "preflight": preflight_result, "matrix": list(matrix), "matrix_validation": validate_matrix(matrix), "results": []}


# --------------------------------------------------------------------------------------
# Rapor
# --------------------------------------------------------------------------------------

def _f(x: Any, nd: int = 3) -> str:
    return "—" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def generate_markdown(rep: Dict[str, Any]) -> str:
    pf, est = rep["preflight"], rep["preflight"]["estimate"]
    L = ["# P5/S3-a pilot raporu (Issue #166)", "",
         "> Kuantum üstünlüğü/avantajı, üretime hazırlık veya ölçek iddiası YOKTUR. H4.2 hükmü üretilmez. "
         "Saniye, adım ve shot bütçeleri eşdeğer sayılmaz.", "",
         f"**Durum:** {rep['status']} · **Preflight:** {pf['decision']}", "", "## Preflight (pilot öncesi)",
         f"- Koşu: {est['runs']} · tek worker · thread=1 · RLIMIT_AS {est['rlimit_as_mb']} MiB fail-closed (probe: {'OK' if pf['rlimit_probe_ok'] else 'BAŞARISIZ'})",
         f"- Tahmini toplam süre (smoke ölçümünden): tipik {est['typical_seconds']} s · en kötü gözlenen {est['worst_observed_seconds']} s · "
         f"ihtiyatlı (×{est['safety_factor']}) {est['conservative_seconds']} s · sınır {TOTAL_WALL_CAP_SECONDS:.0f} s",
         f"- Zaman aşımı: koşu başı {est['per_run_timeout_seconds']:.0f} s (üst sınır {est['timeout_hard_max_seconds']:.0f} s); "
         f"yapısal en kötü durum {est['timeout_worst_case_seconds']:.0f} s (yalnız her koşu zaman aşımına uğrarsa)",
         f"- Bellek: gözlenen maks VmPeak {_f(est['max_vm_peak_mb_observed'], 1)} MiB (< 512); boş bellek {_f(est['mem_available_mb'], 0)} MiB",
         f"- Disk: tahmini {est['est_disk_mb']} MiB; boş {est['disk_free_mb']} MiB",
         f"- Ortam: {pf['platform']} · Python {pf['python']} · {pf['cpu_count']} CPU"]
    if pf["blockers"]:
        L += ["- **Engeller:**"] + [f"  - {b}" for b in pf["blockers"]]
    mv = rep["matrix_validation"]
    L += ["", "## Matris", f"- Planlı koşu: {mv['total']} · denge/eşleştirme denetimi: {'OK' if mv['ok'] else 'BAŞARISIZ ' + str(mv['problems'])}",
          f"- Kol: {mv['by_arm']} · çözücü: {mv['by_solver']}", f"- Katman: {mv['by_tier']} · seed: {mv['by_seed']} · tekrar: {mv['by_repetition']}",
          f"- Bütçe türü: {mv['by_budget_kind']}"]
    if rep["status"] != "COMPLETED":
        return "\n".join(L) + f"\n\n**Pilot ÇALIŞTIRILMADI ({rep['status']}).**\n"
    ds, pv, rp = rep["distribution"], rep["pairing_validation"], rep["repeatability"]
    L += ["", "## 80 koşunun dağılımı (gerçekleşen)", f"- Gerçek toplam süre: {rep['metadata'].get('suite_wall_seconds')} s", f"- Toplam kayıt: {ds['total']} · kol: {ds['by_arm']}", f"- Çözücü: {ds['by_solver']}",
          f"- Durum: {ds['by_status']} · error_class: {ds['by_error_class']} · exit code: {ds['by_exit_code']}",
          f"- Desteklenmeyen/uygulanamaz koşu: {len(rep['unsupported'])}"]
    for u in rep["unsupported"]:
        L.append(f"  - {u['instance_id']} / {u['solver']}: {u['status']} — {u.get('error_message') or u.get('notes')}")
    L += ["", "## Eşleştirme ve tekrarlanabilirlik",
          f"- Eşleştirme denetimi: {'OK' if pv['ok'] else 'BAŞARISIZ ' + str(pv['problems'])} ({pv['records']} kayıt)",
          f"- LNS hizalama (matched ↔ lns_qaoa): {sum(1 for a in pv['lns_alignment'] if a['initial_sha_equal'] and a['neighborhood_sha_equal'])}/{len(pv['lns_alignment'])} "
          "(başlangıç çözümü SHA + komşuluk dizisi SHA özdeş)",
          f"- Tekrarlanabilirlik (aynı örnek+çözücü, tekrarlar arası durum+amaç): {rp['identical']}/{rp['cells']} hücre özdeş"]
    for c in rp["non_identical"]:
        L.append(f"  - ÖZDEŞ DEĞİL: {c['instance_id']} / {c['solver']}: {c['signatures']}")
    L += ["", "## Kaynak ve amaç istatistikleri (çözücü × katman; medyan / IQR / p95)",
          "| Çözücü | Katman | Koşu | Wall s (med/IQR/p95) | CPU s (med) | VmHWM MiB (med/maks) | VmPeak MiB (maks) | Amaç (med/IQR/p95) |", "|---|---|---|---|---|---|---|---|"]
    obj = {(r["solver"], r["tier"]): r["objective"] for r in rep["analysis"]["per_solver_tier"]}
    for r in rep["resource_stats"]:
        w, c, h, v, o = r["wall_seconds"], r["cpu_seconds"], r["vmhwm_mb"], r["vmpeak_mb"], obj.get((r["solver"], r["tier"]), {})
        L.append(f"| {r['solver']} | {r['tier']} | {r['runs']} | {_f(w['median'])}/{_f(w['iqr'])}/{_f(w['p95'])} | {_f(c['median'])} | "
                 f"{_f(h['median'], 1)}/{_f(h['max'], 1)} | {_f(v['max'], 1)} | {_f(o.get('median'), 2)}/{_f(o.get('iqr'), 2)}/{_f(o.get('p95'), 2)} |")
    L += ["", "## CP-SAT'a göre eşleştirilmiş maliyet farkı (çözücü − CP-SAT; pozitif = daha kötü)",
          "Örnek başına tekrar medyanı; küçük örneklem (çift sayısı <10) uyarılıdır.",
          "| Çözücü | Çift | Medyan fark | IQR | p95 | CP-SAT'a eşit/iyi oranı | OPTIMAL kanıtlı çift | İşaret testi p |", "|---|---|---|---|---|---|---|---|"]
    for p in rep["analysis"]["paired"]:
        x = p["paired_diff"]
        L.append(f"| {p['solver']} | {p['pairs']} | {_f(x['median'], 2)} | {_f(x['iqr'], 2)} | {_f(x['p95'], 2)} | {_f(p['match_rate_vs_reference'], 2)} | "
                 f"{p['pairs_vs_proven_optimal']} | {_f(p['sign_test_p'])} |")
    L += ["", "## Sınırlamalar",
          "- 2 seed × 4 tekrar: boru hattı/eşleştirme pilotu; istatistiksel çıkarım için YETERSİZ (örneklem ≪ 10).",
          "- `lns_qaoa` ile `adaptive_lns_matched` yalnız alt-çözücüde farklıdır (QAOA p=1/1024 shot yerel simülatör ↔ CP-SAT); bütçe türleri (adım+shot ↔ adım) eşdeğer değildir.",
          "- `quantum_local` yalnız n=4 (≤16 qubit) kolunda; yerel simülasyondur, QPU değildir. Klasik kanıtla karıştırılmaz.",
          "- `classical_heuristic` adım sayacı raporlamaz (`steps_executed=NOT_MEASURED`).",
          "- CP-SAT OPTIMAL yalnız kanıtlanan örneklerde 'optimale uzaklık' sayılır; FEASIBLE asla OPTIMAL değildir.",
          "- Kuantum üstünlüğü/avantajı, üretim hazırlığı veya ölçek garantisi iddiası yoktur."]
    return "\n".join(L) + "\n"
