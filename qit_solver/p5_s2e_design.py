"""QIT P5/S2-e: eşleştirilmiş deney tasarımı, karşılaştırılabilirlik denetimi ve küçük ön doğrulama (Issue #166).

Bu modül S2-d altyapısını (``p5_ext_benchmark``, ``p5_benchmark``) DEĞİŞTİRMEZ; yalnız onu kullanır.
Üretim çözücülerini, H4.2'yi ve ``experiments/m3``'ü değiştirmez. Ağır deney çalıştırmaz: ``run_prevalidation``
bütçe tavanı (varsayılan 110 s) aşılırsa kalan koşuları ATLAR ve bunu raporlar.

Temel ilke: saniye, adım ve shot bütçeleri EŞDEĞER KABUL EDİLMEZ. Her kol kendi bütçe türünü taşır;
duvar-saati eşitliği gerekiyorsa ayrı bir kol (``C_walltime``) olarak önerilir ve burada ÇALIŞTIRILMAZ.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import time
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver import p5_ext_benchmark as ext
from qit_solver.p5_support import (
    SOLVER_LNS, SOLVER_LNS_QAOA, SOLVER_QUANTUM_LOCAL, SUPPORTED,
)

SCHEMA_VERSION = "p5_s2e.v1"
SOLVER_CP_SAT = ext.SOLVER_CP_SAT
SOLVER_HEURISTIC = "classical_heuristic"
SOLVER_LNS_MATCHED = "adaptive_lns_matched"  # yalnız S2-e: lns_qaoa ile AYNI politika ve adım bütçesi (CP-SAT alt-çözücü)

SEEDS: Tuple[int, ...] = (42, 101, 20261104)
MIN_REPETITIONS = 5
MIN_SEEDS = 3
PREVALIDATION_WALL_CAP_SECONDS = 110.0  # ≤ 2 dk

# Zorluk katmanları: (ad, n_görev, baskı bandı, ağır mı)
TIERS: Tuple[Tuple[str, int, str, bool], ...] = (
    ("small_low", 4, "LOW", False), ("small_high", 4, "HIGH", False),
    ("core_low", 10, "LOW", False), ("core_med", 10, "MED", False), ("core_high", 10, "HIGH", False),
    ("large_med", 14, "MED", True), ("large_high", 14, "HIGH", True), ("xl_med", 20, "MED", True),
)
# NOT: n=4 için MED bandı üreteçte kalibre edilemez (S2-d notu); bu yüzden küçük katmanda yalnız LOW/HIGH.

# Bütçe tanımları: türler AYRI tutulur; eşdeğerlik iddiası yoktur.
BUDGETS: Dict[str, Dict[str, Any]] = {
    SOLVER_CP_SAT: {"kind": "seconds", "value": 2.0, "num_workers": 1, "note": "time_limit; kanıtlı OPTIMAL ise erken biter"},
    SOLVER_HEURISTIC: {"kind": "steps", "value": 5 * 500, "note": "max_restarts=5 × max_iterations=500 (RA kolu ile aynı)"},
    SOLVER_LNS: {"kind": "steps", "value": ext.LNS_STEP_BUDGET, "policy": "cross_resource_diverse", "k": 4,
                 "subsolver": "cp_sat(1 s, 1 worker)", "note": "S2-d varsayılanı (geriye uyumlu)"},
    SOLVER_LNS_MATCHED: {"kind": "steps", "value": ext.LNS_QAOA_STEP_BUDGET, "policy": ext.LNS_QAOA_POLICY, "k": 4,
                         "subsolver": "cp_sat(1 s, 1 worker)", "note": "lns_qaoa ile aynı politika/adım; yalnız alt-çözücü farklı"},
    SOLVER_LNS_QAOA: {"kind": "steps+shots", "value": ext.LNS_QAOA_STEP_BUDGET, "shots": ext.QUANTUM_SHOTS,
                      "policy": ext.LNS_QAOA_POLICY, "k": 4, "subsolver": "qaoa_p1 yerel simülatör"},
    SOLVER_QUANTUM_LOCAL: {"kind": "shots", "value": ext.QUANTUM_SHOTS, "max_qubits": 16, "note": "tek atış fixed strateji, onarımsız"},
}
MEMORY = {"rlimit_as_mb": ext.DEFAULT_RLIMIT_AS_MB, "fail_closed": True, "thread_env": ext.THREAD_ENV,
          "timeout_seconds": ext.DEFAULT_TIMEOUT_SECONDS, "timeout_max": ext.MAX_TIMEOUT_SECONDS}


# P5/S3-b: (katman, mantıksal seed) → gerçek seed. n=4 HIGH üreteçte seed 101 kalibre edilemez (kapasite tabanı 1/1/1'de
# φ=0.3125 > 0.30 ve kapasite 1'in altına inemez → 50 adımda RuntimeError). Yalnız bu hücre değişir; diğer örnekler aynıdır.
# Seçim ``select_replacement_seed`` ile sabit sırayla yapıldı ve izi manifestte saklanır.
SEED_REPLACEMENTS: Dict[Tuple[str, int], int] = {("small_high", 101): 8020}
REPLACEMENT_CANDIDATE_STEP = 7919   # asal adım: aday_k = engellenen_seed + 7919·k, k=1,2,… (sabit sıra)
REPLACEMENT_MAX_CANDIDATES = 20
MAX_QUBITS = 16


def actual_seed(tier: str, slot_seed: int) -> int:
    """Mantıksal seed yuvasının (42/101/20261104) bu katmandaki gerçek seed'i."""
    return SEED_REPLACEMENTS.get((tier, slot_seed), slot_seed)


def _content_signature(problem_dict: Dict[str, Any]) -> str:
    return json.dumps({k: v for k, v in problem_dict.items() if k not in ("problem_id", "sha256", "seed")}, sort_keys=True)


def select_replacement_seed(tier: str, blocked_seed: int, taken: Sequence[int],
                            candidates: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """Üretilemeyen örnek için sabit sırayla ilk uygun seed'i seçer ve denenen adayların izini döndürür.

    Kabul ölçütleri: (1) aynı (n, band) için üretici hatasız çalışır ve gerçek bant hedef banttır; (2) ≤16 mantıksal değişken
    (qubit); (3) ``quantum_local`` ön kontrolü SUPPORTED; (4) seed diğer seed'lerle çakışmaz; (5) aynı katmandaki mevcut
    örneklerle içerik (maliyet/uygunluk) özdeş değildir.
    """
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    n, band, _ = _tier_info(tier)
    existing = set()
    for s in SEEDS:
        if s == blocked_seed:
            continue
        try:
            existing.add(_content_signature(generate_scaling_instance(n, band, s, "sig")))
        except (ValueError, RuntimeError):
            pass
    cands = list(candidates) if candidates is not None else [blocked_seed + REPLACEMENT_CANDIDATE_STEP * k
                                                             for k in range(1, REPLACEMENT_MAX_CANDIDATES + 1)]
    trace: List[Dict[str, Any]] = []
    selected: Optional[int] = None
    for c in cands:
        row: Dict[str, Any] = {"seed": c}
        if c in taken or c == blocked_seed:
            row.update(accepted=False, reason="seed çakışması")
        else:
            try:
                d = generate_scaling_instance(n, band, c, instance_id(tier, c))
                prob = parse_problem_dict(d)
                dec, _, q = ext.preflight(SOLVER_QUANTUM_LOCAL, prob)
                if d["pressure_band"] != band:
                    row.update(accepted=False, reason=f"gerçek bant {d['pressure_band']} != {band}")
                elif d["num_variables"] > MAX_QUBITS or dec != SUPPORTED:
                    row.update(accepted=False, reason=f"qubit/destek: {d['num_variables']} / {dec}")
                elif _content_signature(d) in existing:
                    row.update(accepted=False, reason="içerik mevcut örnekle özdeş")
                else:
                    row.update(accepted=True, reason="tüm ölçütler sağlandı", num_variables=d["num_variables"], qubits=q,
                               exact_feasible_fraction=d["exact_feasible_fraction"], capacities=d["capacities"])
            except (ValueError, RuntimeError) as exc:
                row.update(accepted=False, reason=f"üretilemedi: {str(exc)[:70]}")
        trace.append(row)
        if row["accepted"]:
            selected = c
            break
    return {"tier": tier, "blocked_seed": blocked_seed, "rule": f"aday_k = {blocked_seed} + {REPLACEMENT_CANDIDATE_STEP}·k (k=1..)",
            "selected": selected, "trace": trace}


@dataclass(frozen=True)
class Arm:
    name: str
    purpose: str
    solvers: Tuple[str, ...]
    tiers: Tuple[str, ...]
    status: str  # PLANNED_HEAVY | PLANNED_SMALL | PROPOSED_NOT_RUN
    paired_reference: str = SOLVER_CP_SAT


def _tier_names(heavy: Optional[bool] = None, small: Optional[bool] = None) -> Tuple[str, ...]:
    return tuple(t[0] for t in TIERS
                 if (heavy is None or t[3] == heavy) and (small is None or (t[1] <= 4) == small))


ARMS: Tuple[Arm, ...] = (
    Arm("A_core", "CP-SAT / klasik sezgisel / adaptive_lns / lns_qaoa — S2-d varsayılan bütçeleriyle",
        (SOLVER_CP_SAT, SOLVER_HEURISTIC, SOLVER_LNS, SOLVER_LNS_QAOA), _tier_names(small=False), "PLANNED_HEAVY"),
    Arm("A2_matched_lns", "lns_qaoa vs adaptive_lns_matched: AYNI başlangıç, politika, k ve adım; fark yalnız alt-çözücü",
        (SOLVER_CP_SAT, SOLVER_LNS_MATCHED, SOLVER_LNS_QAOA), _tier_names(small=False), "PLANNED_HEAVY"),
    Arm("B_quantum_small", "quantum_local ≤16 qubit küçük-problem kolu (n=4); aynı örneklerde CP-SAT ve klasik",
        (SOLVER_CP_SAT, SOLVER_HEURISTIC, SOLVER_QUANTUM_LOCAL), _tier_names(small=True), "PLANNED_SMALL"),
    Arm("C_walltime", "Duvar-saati eşit kol (örn. her çözücüye 10 s). Adım/shot bütçesiyle EŞDEĞER DEĞİLDİR; ayrı rapor",
        (SOLVER_CP_SAT, SOLVER_LNS, SOLVER_LNS_QAOA), ("core_med", "core_high"), "PROPOSED_NOT_RUN"),
)


# --------------------------------------------------------------------------------------
# Manifest
# --------------------------------------------------------------------------------------

def instance_id(tier: str, seed: int) -> str:
    """Tüm kollarda AYNI örnek kimliği (S2-d'de grup adı kimliğe giriyordu → eşleştirme yalnız seed ile yapılıyordu)."""
    return f"ra_s2e_{tier}_s{seed}"


def _tier_info(name: str) -> Tuple[int, str, bool]:
    for t in TIERS:
        if t[0] == name:
            return t[1], t[2], t[3]
    raise KeyError(name)


def build_manifest(repetitions: int = MIN_REPETITIONS, seeds: Sequence[int] = SEEDS) -> Dict[str, Any]:
    if repetitions < MIN_REPETITIONS or len(set(seeds)) < MIN_SEEDS:
        raise ValueError(f"En az {MIN_REPETITIONS} tekrar ve {MIN_SEEDS} seed gerekir.")
    arms_out: List[Dict[str, Any]] = []
    total_runs = 0
    for arm in ARMS:
        cells = []
        for tier in arm.tiers:
            n, band, heavy = _tier_info(tier)
            for s in seeds:
                a_s = actual_seed(tier, s)
                for sv in arm.solvers:
                    cells.append({"instance_id": instance_id(tier, a_s), "tier": tier, "n_tasks": n, "band": band, "seed": a_s,
                                  "seed_slot": s, "solver": sv, "budget_kind": BUDGETS[sv]["kind"]})
        runs = len(cells) * repetitions
        if arm.status != "PROPOSED_NOT_RUN":
            total_runs += runs
        arms_out.append({**asdict(arm), "cells": len(cells), "runs": runs, "cell_list": cells})
    manifest = {
        "schema_version": SCHEMA_VERSION, "issue": 166, "stage": "P5/S2-e",
        "design": {
            "repetitions": repetitions, "seeds": list(seeds),
            "seed_replacements": [{"tier": t, "slot_seed": sl, "actual_seed": a, "reason": "n=4 HIGH üreteçte kalibre edilemez",
                                   "selection": select_replacement_seed(t, sl, list(seeds) + [v for v in SEED_REPLACEMENTS.values() if v != a])}
                                  for (t, sl), a in sorted(SEED_REPLACEMENTS.items()) if sl in seeds], "tiers": [dict(zip(("name", "n", "band", "heavy"), t)) for t in TIERS],
            "pairing": "instance_id (tier × seed) tüm kollarda aynı; deterministik çözücülerde tekrarlar örnek içinde medyanlanır, "
                       "eşleştirilmiş fark örnek başına hesaplanır",
            "run_order": "SEEDED_SHUFFLE, her koşu ayrı alt-süreç", "order_seed": ext.pb.DEFAULT_ORDER_SEED,
            "budgets": BUDGETS, "budget_equivalence": "YOK — saniye/adım/shot birbirine çevrilmez",
            "memory": MEMORY,
            "statistics": ["median", "iqr", "p95", "paired_cost_diff_vs_cp_sat", "success_rate", "match_rate_vs_cp_sat",
                           "sign_test_p", "bootstrap_ci_median_diff"],
            "success_definition": "status ∈ {OPTIMAL, FEASIBLE} ∧ validation=VALID; zaman aşımı/OOM/hata başarısızdır",
            "limits": ["quantum_local ≤16 qubit, ≤1024 shot", "lns_qaoa alt-problem ≤4 görev, ≤16 qubit", "adaptive_lns n>k=4",
                       "RLIMIT_AS 512 MiB fail-closed (uygulanamazsa çözücü BAŞLATILMAZ)"],
            "no_claims": "Kuantum avantajı, üretim hazırlığı veya ölçek iddiası yoktur; H4.2 hükmü üretilmez.",
        },
        "arms": arms_out, "total_planned_runs_excluding_proposed": total_runs,
        "resource_estimate": estimate_heavy_run(repetitions, seeds),
    }
    manifest["manifest_sha256"] = hashlib.sha256(
        json.dumps({k: v for k, v in manifest.items() if k != "manifest_sha256"}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return manifest


# Ön doğrulamada ölçülen sıra büyüklüğü (s/koşu, alt-süreç başlatma dahil); ağır katmanlar için ÜST TAHMİN katsayısı.
_EST_SECONDS = {SOLVER_CP_SAT: 2.5, SOLVER_HEURISTIC: 1.0, SOLVER_LNS: 6.0, SOLVER_LNS_MATCHED: 4.0,
                SOLVER_LNS_QAOA: 4.0, SOLVER_QUANTUM_LOCAL: 1.5}
_HEAVY_FACTOR = 2.0


def estimate_heavy_run(repetitions: int, seeds: Sequence[int]) -> Dict[str, Any]:
    """KABA tahmin (ölçülmüş ön doğrulama sürelerinden); doğrulanmış değildir, yalnız kaynak planlaması içindir."""
    secs = 0.0
    for arm in ARMS:
        if arm.status == "PROPOSED_NOT_RUN":
            continue
        for tier in arm.tiers:
            _, _, heavy = _tier_info(tier)
            for sv in arm.solvers:
                secs += _EST_SECONDS[sv] * (_HEAVY_FACTOR if heavy else 1.0) * len(seeds) * repetitions
    return {"sequential_seconds": round(secs), "sequential_hours": round(secs / 3600, 2),
            "peak_vmpeak_mb_per_run": "≈331 (lns_qaoa, S2-d ölçümü); RLIMIT_AS 512 MiB altında",
            "cpu": "1 çekirdek/koşu; N çekirdekte paralel koşu süreyi ≈N'e böler (ancak wall-time ölçümü bozulur → ayrı çalıştır)",
            "disk": "< 5 MiB JSON/CSV/MD", "basis": "tahmindir; ölçülmemiş ağır katmanlar için ×2 katsayı varsayılmıştır"}


# --------------------------------------------------------------------------------------
# İstatistik
# --------------------------------------------------------------------------------------

def percentile(values: Sequence[float], q: float) -> Optional[float]:
    """Doğrusal enterpolasyonlu yüzdelik (numpy 'linear' ile aynı). Boşsa None (uydurma yok)."""
    v = sorted(float(x) for x in values)
    if not v:
        return None
    if len(v) == 1:
        return v[0]
    pos = (len(v) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def describe(values: Sequence[float]) -> Dict[str, Any]:
    q1, q3 = percentile(values, 0.25), percentile(values, 0.75)
    return {"n": len(values), "median": percentile(values, 0.5), "iqr": None if q1 is None else q3 - q1,
            "q1": q1, "q3": q3, "p95": percentile(values, 0.95),
            "min": min(values) if values else None, "max": max(values) if values else None}


def sign_test_p(diffs: Sequence[float]) -> Optional[float]:
    """İki yönlü tam işaret testi (sıfır farklar atılır). n=0 → None."""
    nz = [d for d in diffs if d != 0]
    n = len(nz)
    if n == 0:
        return None
    k = min(sum(d > 0 for d in nz), sum(d < 0 for d in nz))
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n * 2
    return min(1.0, p)


def bootstrap_ci_median(diffs: Sequence[float], n_boot: int = 2000, seed: int = 20261113) -> Optional[Tuple[float, float]]:
    if not diffs:
        return None
    rng = random.Random(seed)
    meds = sorted(percentile([rng.choice(diffs) for _ in diffs], 0.5) for _ in range(n_boot))
    return (meds[int(0.025 * n_boot)], meds[int(0.975 * n_boot) - 1])


SUCCESS_STATUSES = ("OPTIMAL", "FEASIBLE")


def analyze(records: Sequence[Dict[str, Any]], reference: str = SOLVER_CP_SAT) -> Dict[str, Any]:
    """Kayıt sözlüklerinden (p5_s2 şeması) çözücü×katman özeti + CP-SAT'a göre EŞLEŞTİRİLMİŞ maliyet farkı.

    Eşleştirme birimi örnek (instance_id): tekrarların medyanı alınır; fark = çözücü − referans (pozitif = daha kötü).
    Yalnız referansın OPTIMAL kanıtladığı örneklerde "optimale uzaklık" yorumu yapılır.
    """
    ex = [r for r in records if r.get("status") not in ("NOT_SUPPORTED", "NOT_APPLICABLE")]
    by: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in ex:
        by.setdefault((r["solver"], r["scale_tier"]), []).append(r)
    rows = []
    for (sv, tier), rs in sorted(by.items()):
        ok = [r for r in rs if r["status"] in SUCCESS_STATUSES and r.get("validation_status") in (None, "VALID", "NOT_MEASURED")
              and isinstance(r.get("objective"), (int, float))]
        rows.append({"solver": sv, "tier": tier, "runs": len(rs), "success_rate": len(ok) / len(rs),
                     "wall_seconds": describe([r["wall_seconds"] for r in rs if isinstance(r.get("wall_seconds"), (int, float))]),
                     "objective": describe([r["objective"] for r in ok])})

    def inst_median(rs: Sequence[Dict[str, Any]]) -> Dict[str, float]:
        d: Dict[str, List[float]] = {}
        for r in rs:
            if r["status"] in SUCCESS_STATUSES and isinstance(r.get("objective"), (int, float)):
                d.setdefault(r["instance_id"], []).append(float(r["objective"]))
        return {k: percentile(v, 0.5) for k, v in d.items()}

    ref_by_inst = inst_median([r for r in ex if r["solver"] == reference])
    ref_opt = {r["instance_id"] for r in ex if r["solver"] == reference and r["status"] == "OPTIMAL"}
    paired = []
    for sv in sorted({r["solver"] for r in ex} - {reference}):
        sm = inst_median([r for r in ex if r["solver"] == sv])
        common = sorted(set(sm) & set(ref_by_inst))
        diffs = [sm[i] - ref_by_inst[i] for i in common]
        paired.append({"solver": sv, "reference": reference, "pairs": len(diffs), "paired_diff": describe(diffs),
                       "match_rate_vs_reference": (sum(d <= 0 for d in diffs) / len(diffs)) if diffs else None,
                       "pairs_vs_proven_optimal": sum(i in ref_opt for i in common),
                       "sign_test_p": sign_test_p(diffs), "bootstrap_ci_median_diff": bootstrap_ci_median(diffs),
                       "small_sample_warning": len(diffs) < 10})
    return {"per_solver_tier": rows, "paired": paired}


# --------------------------------------------------------------------------------------
# Karşılaştırılabilirlik denetimi
# --------------------------------------------------------------------------------------

def audit_comparability(cp: Dict[str, Any]) -> List[Dict[str, str]]:
    """Ön doğrulama kanıtından (``cp``) bulguları üretir. Seviye: OK | WARN | FAIL."""
    out: List[Dict[str, str]] = []

    def add(level: str, code: str, msg: str) -> None:
        out.append({"level": level, "code": code, "message": msg})

    ids = cp.get("instance_payload_equal_modulo_id")
    add("OK" if ids else "FAIL", "SAME_INSTANCE_CONTENT",
        "S2-d'de farklı grup kimlikli örnekler aynı (n, band, seed) içeriğini üretir; S2-e tek ortak instance_id kullanır." if ids
        else "Aynı (n, band, seed) için örnek içeriği kimlik dışında farklı!")
    add("OK" if cp.get("initial_solution_identical") else "FAIL", "SAME_INITIAL_SOLUTION",
        "adaptive_lns, adaptive_lns_matched ve lns_qaoa aynı deterministik classical_heuristic başlangıç çözümünü kullanır "
        f"(başlangıç amacı {cp.get('initial_objective')})." if cp.get("initial_solution_identical")
        else "Başlangıç çözümleri ÖZDEŞ DEĞİL; LNS karşılaştırması geçersiz.")
    d = BUDGETS
    if d[SOLVER_LNS]["policy"] != d[SOLVER_LNS_QAOA]["policy"]:
        add("WARN", "POLICY_MISMATCH", f"S2-d varsayılanında komşuluk politikası farklı: adaptive_lns={d[SOLVER_LNS]['policy']}, "
            f"lns_qaoa={d[SOLVER_LNS_QAOA]['policy']} → doğrudan kıyas karıştırıcı; A2 kolunda {SOLVER_LNS_MATCHED} ile giderildi.")
    if d[SOLVER_LNS]["value"] != d[SOLVER_LNS_QAOA]["value"]:
        add("WARN", "STEP_BUDGET_MISMATCH", f"S2-d varsayılan adım bütçesi farklı: adaptive_lns={d[SOLVER_LNS]['value']}, "
            f"lns_qaoa={d[SOLVER_LNS_QAOA]['value']}; A2 kolunda her ikisi {d[SOLVER_LNS_MATCHED]['value']}.")
    add("WARN", "SUBSOLVER_DIFFERS", "Alt-çözücü bilerek farklıdır (CP-SAT vs QAOA p=1); duvar-saati ve shot bütçesi eşdeğer değildir → C kolu ayrı.")
    if cp.get("matched_vs_qaoa_same_policy_steps"):
        add("OK", "MATCHED_ARM_ALIGNED", "adaptive_lns_matched ile lns_qaoa aynı politika/k/adım ile koştu; başlangıç amacı özdeş.")
    else:
        add("FAIL", "MATCHED_ARM_NOT_ALIGNED", "Eşleştirilmiş LNS kolu hizalanamadı.")
    return out


# --------------------------------------------------------------------------------------
# Küçük ön doğrulama (≤ 2 dk)
# --------------------------------------------------------------------------------------

def _matched_inprocess(problem: Any, seed: int, steps: int) -> Dict[str, Any]:
    """Aynı başlangıç + aynı politika + aynı adım ile CP-SAT alt-çözücülü LNS (S2-e kolu; üretim kodu değişmez)."""
    from qit_solver.classical_heuristic import solve_classical_heuristic
    from qit_solver.decomposition import run_adaptive_decomposition_harness
    init = solve_classical_heuristic(problem)
    t0 = time.perf_counter()
    res = run_adaptive_decomposition_harness(
        problem, dict(init.assignment), mode="fixed_k4", base_policy=ext.LNS_QAOA_POLICY, budget=steps, seed=seed,
        solver_type="cp_sat", solver_config={"time_limit": ext.LNS_SUBSOLVER_TIME_LIMIT, "num_workers": 1, "seed": seed})
    return {"initial_assignment": dict(init.assignment), "initial_objective": res.initial_objective,
            "final_objective": res.final_objective, "steps": res.neighborhoods_evaluated, "wall": time.perf_counter() - t0}


def _qaoa_inprocess(problem: Any, seed: int, steps: int) -> Dict[str, Any]:
    from qit_solver.classical_heuristic import solve_classical_heuristic
    from qit_solver.decomposition import run_decomposition_harness
    init = solve_classical_heuristic(problem)
    res = run_decomposition_harness(problem, dict(init.assignment), solver_type="qaoa", policy=ext.LNS_QAOA_POLICY,
                                    budget=steps, seed=seed, solver_config={"seed": seed})
    return {"initial_assignment": dict(init.assignment), "initial_objective": res.initial_objective,
            "final_objective": res.final_objective, "steps": res.neighborhoods_evaluated}


def run_prevalidation(wall_cap: float = PREVALIDATION_WALL_CAP_SECONDS, repetitions: int = 2,
                      seeds: Sequence[int] = (42, 101)) -> Dict[str, Any]:
    """Küçük ön doğrulama: core_med (A) + small_low/high (B) + LNS hizalama denetimi. Ağır katman YOK."""
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance

    t_start = time.perf_counter()
    skipped: List[str] = []

    def left() -> float:
        return wall_cap - (time.perf_counter() - t_start)

    # 1) Hizalama denetimi (alt-süreçsiz, küçük): içerik eşitliği + başlangıç çözümü eşitliği
    chk: Dict[str, Any] = {"cases": []}
    same_content = True
    init_same = True
    matched_aligned = True
    init_obj = None
    for s in seeds:
        a = generate_scaling_instance(10, "MED", s, "audit_a")
        b = generate_scaling_instance(10, "MED", s, "audit_b")
        strip = lambda d: {k: v for k, v in d.items() if k not in ("problem_id", "sha256")}  # noqa: E731
        same_content &= strip(a) == strip(b)
        pa, pb_ = parse_problem_dict(a), parse_problem_dict(b)
        m, q = _matched_inprocess(pa, s, 2), _qaoa_inprocess(pb_, s, 2) if left() > 20 else None
        if q is None:
            skipped.append(f"qaoa hizalama seed={s}")
            continue
        init_same &= m["initial_assignment"] == q["initial_assignment"] and m["initial_objective"] == q["initial_objective"]
        matched_aligned &= m["steps"] == q["steps"] == 2
        init_obj = m["initial_objective"]
        chk["cases"].append({"seed": s, "initial_objective_matched": m["initial_objective"], "initial_objective_qaoa": q["initial_objective"],
                             "final_matched": m["final_objective"], "final_qaoa": q["final_objective"], "steps": m["steps"]})
    chk.update(instance_payload_equal_modulo_id=same_content, initial_solution_identical=init_same and bool(chk["cases"]),
               matched_vs_qaoa_same_policy_steps=matched_aligned and bool(chk["cases"]), initial_objective=init_obj)

    # 2) Alt-süreç koşuları (S2-d işçisi, değiştirilmeden): ortak instance_id, tek grup
    records: List[Dict[str, Any]] = []
    plan = [
        ("A_core_prevalidation", [ext.ExtInstanceConfig(instance_id("core_med", s), "core_med", 10, "MED", s) for s in seeds],
         (SOLVER_CP_SAT, SOLVER_LNS, SOLVER_LNS_QAOA)),
        ("B_small_prevalidation", [ext.ExtInstanceConfig(instance_id(t, 42), t, 4, t.split("_")[1].upper(), 42) for t in ("small_low", "small_high")],
         (SOLVER_CP_SAT, SOLVER_QUANTUM_LOCAL)),
    ]
    for name, cfgs, solvers in plan:
        if left() < 30:
            skipped.append(name)
            continue
        res = ext.run_ext_benchmark({name: {"instances": cfgs, "solvers": solvers}}, repetitions=repetitions)
        records += res["results"]

    # 3) Klasik sezgisel: süreç içi (izole değil) — sınırlama olarak raporlanır
    heur = _heuristic_inprocess(seeds)
    suite = time.perf_counter() - t_start
    stats = analyze(records)
    return {
        "schema_version": SCHEMA_VERSION, "kind": "prevalidation", "issue": 166,
        "suite_wall_seconds": round(suite, 2), "wall_cap_seconds": wall_cap, "within_cap": suite <= wall_cap,
        "skipped": skipped, "repetitions": repetitions, "seeds": list(seeds),
        "comparability_evidence": chk, "comparability_audit": audit_comparability(chk),
        "heuristic_inprocess": heur, "analysis": stats, "records": records,
        "limitations": [
            "Tekrar=2 ve 2 seed: yalnız boru hattı/karşılaştırılabilirlik doğrulaması; istatistiksel çıkarım için YETERSİZ.",
            "classical_heuristic süreç içinde (izole değil) ölçüldü; ağır koşuda alt-süreç + RLIMIT_AS altında koşacak.",
            "adaptive_lns_matched ve hizalama denetimi süreç içi; RLIMIT_AS altında ölçülmedi.",
            "Kuantum avantajı, üretim hazırlığı veya ölçek iddiası yoktur; H4.2 hükmü üretilmez.",
        ],
    }


def _heuristic_inprocess(seeds: Sequence[int]) -> List[Dict[str, Any]]:
    from qit_solver.classical_heuristic import solve_classical_heuristic
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    from qit_solver.validator import validate_candidate_solution
    rows = []
    for s in seeds:
        p = parse_problem_dict(generate_scaling_instance(10, "MED", s, instance_id("core_med", s)))
        t0 = time.perf_counter()
        cand = solve_classical_heuristic(p)
        w = time.perf_counter() - t0
        rep = validate_candidate_solution(p, cand)
        rows.append({"instance_id": instance_id("core_med", s), "solver": SOLVER_HEURISTIC, "objective": rep.recalculated_objective,
                     "validation_status": rep.validation_status, "wall_seconds": round(w, 4), "isolated": False})
    return rows


def generate_markdown(manifest: Dict[str, Any], pre: Optional[Dict[str, Any]] = None) -> str:
    L = ["# P5/S2-e deney tasarımı ve ön doğrulama (Issue #166)", "",
         "> Kuantum avantajı, üretime hazırlık veya ölçek iddiası YOKTUR. H4.2 hükmü üretilmez.", ""]
    L += ["## Manifest", f"- SHA-256: `{manifest['manifest_sha256']}`",
          f"- Tekrar ≥ {manifest['design']['repetitions']}, seed: {manifest['design']['seeds']}, "
          f"planlı koşu (C hariç): {manifest['total_planned_runs_excluding_proposed']}", ""]
    L += ["| Kol | Durum | Hücre | Koşu |", "|---|---|---|---|"]
    for a in manifest["arms"]:
        L.append(f"| {a['name']} | {a['status']} | {a['cells']} | {a['runs']} |")
    est = manifest["resource_estimate"]
    L += ["", f"Ağır koşu kaba tahmini: ≈{est['sequential_hours']} saat sıralı, 1 çekirdek/koşu (tahmin; ölçülmedi).", ""]
    if pre:
        L += ["## Ön doğrulama", f"- Süre: {pre['suite_wall_seconds']} s (tavan {pre['wall_cap_seconds']} s, tavan içinde: {pre['within_cap']})",
              f"- Atlanan: {pre['skipped'] or 'yok'}", "", "### Karşılaştırılabilirlik denetimi", "| Seviye | Kod | Bulgu |", "|---|---|---|"]
        for f in pre["comparability_audit"]:
            L.append(f"| {f['level']} | {f['code']} | {f['message']} |")
        L += ["", "### CP-SAT'a göre eşleştirilmiş maliyet farkı (pozitif = daha kötü)", "| Çözücü | Çift | Medyan fark | IQR | Eşleşme oranı | İşaret testi p |", "|---|---|---|---|---|---|"]
        for p in pre["analysis"]["paired"]:
            d = p["paired_diff"]
            L.append(f"| {p['solver']} | {p['pairs']} | {d['median']} | {d['iqr']} | {p['match_rate_vs_reference']} | {p['sign_test_p']} |")
        L += ["", "### Sınırlamalar"] + [f"- {x}" for x in pre["limitations"]]
    return "\n".join(L) + "\n"
