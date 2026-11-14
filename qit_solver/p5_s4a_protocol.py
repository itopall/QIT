"""P5/S4-a: bağımsız örneklerde CP-SAT / adaptive_lns_matched / lns_qaoa karşılaştırma PROTOKOLÜ (Issue #166).

Yalnız tasarım + istatistik yardımcıları + ≤2 dk fizibilite preflight'ı. Tam deney ÇALIŞTIRILMAZ. Üretim çözücüleri,
S3-c ham kayıtları/manifesti, H4.2 ve ``experiments/m3`` değiştirilmez. Kuantum yolları (lns_qaoa) yerel SİMÜLATÖRDÜR (QPU yok);
hiçbir çıktı kuantum avantajı hükmü üretmez.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from qit_solver import p5_benchmark as pb
from qit_solver import p5_ext_benchmark as ext
from qit_solver import p5_ra_benchmark as ra
from qit_solver import p5_s2e_design as d

SCHEMA_VERSION = "p5_s4a.v1"
SOLVER_CP_SAT, SOLVER_LNS_MATCHED, SOLVER_LNS_QAOA = d.SOLVER_CP_SAT, d.SOLVER_LNS_MATCHED, d.SOLVER_LNS_QAOA
SOLVERS = (SOLVER_CP_SAT, SOLVER_LNS_MATCHED, SOLVER_LNS_QAOA)
RLIMIT_AS_MB = ext.DEFAULT_RLIMIT_AS_MB
PREFLIGHT_WALL_CAP_SECONDS = 110.0           # ≤ 2 dk
ALPHA = 0.05
EQUIVALENCE_MARGIN = 0.01                    # göreli maliyette %1 ("kötü değil" için eşdeğerlik/ters-aşağılık sınırı)
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED = 20261201
SEED_BASE, SEED_STEP = 20261200, 7919        # seed_i = SEED_BASE + SEED_STEP·i (el ile seçilmez; sonuçtan bağımsız)
SEEDS_PER_TIER = 40
LONG_MATCHED_STEPS = 300
MAX_TIE_RATE = 0.8
ALLOWED_VERDICTS = ("NOT_WORSE", "WORSE", "INCONCLUSIVE")   # "ADVANTAGE" kasıtlı olarak YOK
NO_ADVANTAGE_NOTE = ("lns_qaoa yerel simülatörde çalışır (QPU yok); duvar süresi simülasyon maliyetidir. Bu protokol kuantum avantajı, "
                     "üstünlüğü veya üretime hazırlık hükmü üretmez.")

# Zorluk katmanları: S3-c örnekleri CP-SAT için önemsizdi (tümü <0.2 s OPTIMAL). Preflight: yalnız LOW bandı n≥80'de zorlaşır.
TIERS: Tuple[Dict[str, Any], ...] = (
    {"name": "ctl_n60_low", "n": 60, "band": "LOW", "role": "kontrol (CP-SAT kanıtlı OPTIMAL beklenir; beraberlik doğrulaması)"},
    {"name": "mid_n100_low", "n": 100, "band": "LOW", "role": "orta (CP-SAT sınırda: ≈1–2 s)"},
    {"name": "hard_n120_low", "n": 120, "band": "LOW", "role": "zor (CP-SAT 3 s'de FEASIBLE, büyük boşluk)"},
)
# Duvar saati bütçeleri: tüm yöntemler için AYNI W (yöntem-içi eşdeğer birim: saniye; adım/shot'a çevrilmez).
WALL_BUDGETS = ({"name": "tight", "seconds": 3.0}, {"name": "standard", "seconds": 10.0})
PRIMARY_CONTRASTS = ((SOLVER_LNS_QAOA, SOLVER_CP_SAT), (SOLVER_LNS_MATCHED, SOLVER_CP_SAT), (SOLVER_LNS_QAOA, SOLVER_LNS_MATCHED))


def seed_list(n: int = SEEDS_PER_TIER) -> List[int]:
    return [SEED_BASE + SEED_STEP * i for i in range(n)]


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# --------------------------------------------------------------------------------------
# Tasarım
# --------------------------------------------------------------------------------------

def build_design(seeds_per_tier: int = SEEDS_PER_TIER) -> Dict[str, Any]:
    seeds = seed_list(seeds_per_tier)
    n_inst = len(TIERS) * seeds_per_tier
    runs_per_budget = n_inst * len(SOLVERS)
    holm_m = len(PRIMARY_CONTRASTS) * len(TIERS)
    design = {
        "schema_version": SCHEMA_VERSION, "stage": "P5/S4-a", "issue": 166, "no_claims": NO_ADVANTAGE_NOTE,
        "solvers": list(SOLVERS), "tiers": [dict(t) for t in TIERS], "wall_budgets": [dict(b) for b in WALL_BUDGETS],
        "seeds": {"rule": f"seed_i = {SEED_BASE} + {SEED_STEP}·i", "per_tier": seeds_per_tier, "first": seeds[:3], "last": seeds[-1],
                  "independent_unit": "problem örneği (tier × seed). Aynı örnekteki üç yöntem EŞLEŞİKTİR; tekrarlar bağımsız sayılmaz",
                  "replacement": "üretici hata verirse S3-b kuralı: aday_k = seed + 7919·k, çözücü sonucundan bağımsız; yedekler manifestte"},
        "counts": {"instances": n_inst, "runs_per_budget": runs_per_budget, "primary_runs": runs_per_budget * len(WALL_BUDGETS),
                   "timing_replicates": "ilk 6 seed × 3 katman × 3 yöntem × standard bütçe × 2 ek tekrar (yalnız süre gürültüsü)",
                   "holm_family_size": holm_m},
        "matching": {
            "wall_clock": "her yöntem AYNI W saniye duvar bütçesi alır (başlangıç sezgiseli + çözüm dahil; örnek üretimi/doğrulama hariç)",
            "cp_sat": "time_limit=W, num_workers=1, random_seed=örnek seed'i; OPTIMAL ile erken biterse gerçek süre raporlanır",
            "lns": "adaptive_lns_matched ve lns_qaoa AYNI classical_heuristic başlangıcı, k=4, high_cost_priority politikası, seed; adım kapağı "
                   "S_max ile bir kez koşulur; maliyet W anındaki kayıt noktasından okunur (anytime izi: kümülatif adım süresi ≤ W)",
            "prefix_property": "S_max'ın seçimi sonucu değiştirmemelidir (budget=4 koşusu budget=8'in önekidir) — preflight'ta doğrulanır",
            "resources": {"worker": 1, "threads": 1, "sequential": True, "rlimit_as_mb": RLIMIT_AS_MB, "fail_closed": True,
                          "run_order": "SEEDED_SHUFFLE", "isolation": "her koşu ayrı alt-süreç", "process_timeout": "min(3·W, 120 s)"},
            "wall_tolerance": {"reported": "wall_i / W", "flag_outside": [0.5, 1.25],
                               "note": "LNS adım kuantizasyonu nedeniyle gerçek süre W'yi aşabilir; anytime okuması ≤W ile sınırlıdır"},
            "alignment_controls": ["initial_assignment_sha256 üç/iki LNS kolunda eşit", "ilk komşuluk eşit; önek uyum oranı raporlanır",
                                   "adım başına k", "neighborhood_trace_sha256 kaydı"],
            "caveat": "wall-clock eşleşmesi adil kaynak eşleşmesi DEĞİLDİR: QAOA simülasyonu CPU'da state-vector hesabıdır; QPU süresi değil",
        },
        "stopping_rules": {"per_run": "süreç timeout'u kesin; zaman aşımı/OOM/hata nihai sonuçtur, YENİDEN DENENMEZ",
                           "experiment": "sabit örneklem; ara bakış/erken durdurma YOK (sonuca bakarak seed eklenmez/çıkarılmaz)",
                           "abort": "RLIMIT_UNAPPLIED veya OOM oranı >%5 → dur, BLOCKED raporla (kısmi sonuç yayınlanmaz)",
                           "resume": "checkpoint + manifest/matris SHA denetimi (S3-b altyapısı)"},
        "failure_handling": {
            "success": "status ∈ {OPTIMAL, FEASIBLE} ∧ bağımsız doğrulama VALID ∧ W içinde sonuç",
            "primary_imputation": "başarısız koşunun maliyeti = ortak başlangıç çözümü (classical_heuristic) maliyeti (ITT; hiçbir yöntem bundan kötü "
                                  "sonuçla ödüllendirilmez)",
            "sensitivity": ["tam-vaka (başarısız çiftler düşer; hayatta kalma yanlılığı uyarısı)", "en kötü durum (örnekteki en yüksek maliyet)"],
            "never": "başarısızlık gizlenmez/yeniden denenmez; dağılım ve nedenler raporlanır"},
        "statistics": {
            "primary_endpoint": "göreli maliyet farkı Δ = (cost_yöntem − cost_ref)/cost_ref, örnek başına eşleşik (ref: paired contrast ikinci elemanı)",
            "contrasts": [list(c) for c in PRIMARY_CONTRASTS],
            "primary_contrast_for_quantum": "lns_qaoa vs adaptive_lns_matched (yalnız alt-çözücü farkını izole eder; CP-SAT karşılaştırması bağlam)",
            "descriptive": ["başarı oranı (Wilson %95 GA)", "maliyet farkı: medyan / IQR / p95", "süre: medyan / IQR / p95"],
            "inference": {"test": "Wilcoxon işaretli sıra (eşleşik, sıfırlar atılır; n≤25 tam, aksi normal+süreklilik/bağ düzeltmesi) + tam işaret testi duyarlılık",
                          "ci": f"yüzdelik bootstrap medyan farkı %95 GA ({BOOTSTRAP_RESAMPLES} yeniden örnekleme, seed {BOOTSTRAP_SEED}); örnek birimi",
                          "success_rate_pairs": "McNemar tam testi (eşleşik başarı)",
                          "multiplicity": f"birincil aile = {len(PRIMARY_CONTRASTS)} karşıtlık × {len(TIERS)} katman = {holm_m} test (budget=standard); "
                                          "Holm-Bonferroni FWER α=0.05. tight bütçe ve ikincil uç noktalar: Benjamini–Hochberg FDR 0.05, KEŞİFSEL",
                          "equivalence": f"'kötü değil' ancak Holm-düzeltmeli GA üst sınırı < +{EQUIVALENCE_MARGIN:.0%} ise; aksi INCONCLUSIVE"},
            "tie_rule": {"max_informative_tie_rate": MAX_TIE_RATE,
                         "rule": "bir (katman, karşıtlık) hücresinde Δ=0 oranı > %80 ise hücre BİLGİ TAŞIMAZ: verdict INCONCLUSIVE (NOT_WORSE verilmez); "
                                 "beraberlik oranı ayrıca raporlanır. Wilcoxon/işaret testleri sıfırları attığından n_etkin raporlanır",
                         "preflight_evidence": "greedy+yerel arama başlangıcı 4'lü komşuluklara göre zaten yerel-optimal görünür (300 adımda iyileşme 0) → LNS-LNS beraberliği bekleniyor"},
            "verdicts": list(ALLOWED_VERDICTS), "forbidden_verdicts": ["quantum advantage", "quantum supremacy", "production ready"]},
        "power": power_summary(seeds_per_tier, holm_m),
    }
    design["design_sha256"] = _sha({k: v for k, v in design.items() if k != "design_sha256"})
    return design


# --------------------------------------------------------------------------------------
# İstatistik yardımcıları (yalnız standart kütüphane)
# --------------------------------------------------------------------------------------

def _z(p: float) -> float:
    """Standart normal ters CDF (Acklam yaklaşımı yerine ikili arama: bağımlılıksız, yeterince kesin)."""
    lo, hi = -10.0, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if 0.5 * math.erfc(-mid / math.sqrt(2)) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def mde_standardized(n: int, alpha: float, power: float = 0.8) -> float:
    """Eşleşik test için yaklaşık asgari saptanabilir standartlaştırılmış fark (d = ortalama fark / fark SS'si)."""
    return (_z(1 - alpha / 2) + _z(power)) / math.sqrt(n)


def power_summary(n: int, m: int) -> Dict[str, Any]:
    return {"n_pairs_per_test": n, "mde_d_unadjusted": round(mde_standardized(n, ALPHA), 3),
            "mde_d_holm_worst": round(mde_standardized(n, ALPHA / m), 3), "power": 0.8,
            "note": "yaklaşık (normal kuramı); Holm en kötü durum α/m. d = ortalama Δ / Δ'nın SS'si. d<MDE olan etkiler güvenle saptanamaz",
            "min_two_sided_exact_sign_p": 2.0 / 2 ** n if n > 0 else None}


def wilson_ci(k: int, n: int, z: float = 1.959964) -> Optional[Tuple[float, float]]:
    if n <= 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar_exact_p(b: int, c: int) -> Optional[float]:
    """Eşleşik başarı için tam iki yönlü McNemar (b: yalnız A başarılı, c: yalnız B başarılı)."""
    n = b + c
    if n == 0:
        return None
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def wilcoxon_signed_rank_p(diffs: Sequence[float]) -> Optional[float]:
    """İki yönlü Wilcoxon işaretli sıra (sıfırlar atılır). n≤25 ve bağ yoksa tam; aksi normal yaklaşım (bağ + süreklilik düzeltmeli)."""
    nz = [x for x in diffs if x != 0]
    n = len(nz)
    if n == 0:
        return None
    ab = sorted(abs(x) for x in nz)
    ranks: Dict[float, float] = {}
    i = 0
    tie_term = 0.0
    while i < n:
        j = i
        while j + 1 < n and ab[j + 1] == ab[i]:
            j += 1
        ranks[ab[i]] = (i + j) / 2 + 1
        t = j - i + 1
        tie_term += t ** 3 - t
        i = j + 1
    w_plus = sum(ranks[abs(x)] for x in nz if x > 0)
    total = n * (n + 1) / 2
    if n <= 25 and tie_term == 0:
        counts = [0] * (int(total) + 1)
        counts[0] = 1
        for r in range(1, n + 1):
            for s in range(int(total), r - 1, -1):
                counts[s] += counts[s - r]
        wp = int(round(w_plus))
        tail = sum(counts[: min(wp, int(total) - wp) + 1]) / 2 ** n
        return min(1.0, 2 * tail)
    mu = total / 2
    var = n * (n + 1) * (2 * n + 1) / 24 - tie_term / 48
    if var <= 0:
        return 1.0
    zv = (abs(w_plus - mu) - 0.5) / math.sqrt(var)
    return min(1.0, math.erfc(max(zv, 0.0) / math.sqrt(2)))


def bootstrap_median_ci(diffs: Sequence[float], n_boot: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED) -> Optional[Tuple[float, float]]:
    if not diffs:
        return None
    rng = random.Random(seed)
    meds = sorted(d.percentile([rng.choice(diffs) for _ in diffs], 0.5) for _ in range(n_boot))
    return (meds[int(0.025 * n_boot)], meds[int(0.975 * n_boot) - 1])


def holm_adjust(pvals: Sequence[Optional[float]]) -> List[Optional[float]]:
    """Holm–Bonferroni düzeltilmiş p (None korunur, aileye sayılmaz)."""
    idx = [i for i, p in enumerate(pvals) if p is not None]
    m = len(idx)
    out: List[Optional[float]] = [None] * len(pvals)
    run = 0.0
    for rank, i in enumerate(sorted(idx, key=lambda i: pvals[i])):
        run = max(run, min(1.0, (m - rank) * pvals[i]))
        out[i] = run
    return out


def bh_adjust(pvals: Sequence[Optional[float]]) -> List[Optional[float]]:
    """Benjamini–Hochberg FDR düzeltilmiş p (None korunur)."""
    idx = [i for i, p in enumerate(pvals) if p is not None]
    m = len(idx)
    out: List[Optional[float]] = [None] * len(pvals)
    order = sorted(idx, key=lambda i: pvals[i], reverse=True)
    prev = 1.0
    for pos, i in enumerate(order):
        rank = m - pos
        prev = min(prev, pvals[i] * m / rank)
        out[i] = min(1.0, prev)
    return out


def tie_rate(diffs: Sequence[float]) -> Optional[float]:
    return (sum(1 for x in diffs if x == 0) / len(diffs)) if diffs else None


def verdict_for_cell(diffs: Sequence[float], holm_p: Optional[float], ci_upper: Optional[float]) -> str:
    """Hücre hükmü (yalnız NOT_WORSE / WORSE / INCONCLUSIVE; avantaj hükmü YOK). diffs = Δ (pozitif = yöntem daha kötü)."""
    tr = tie_rate(diffs)
    if tr is None or tr > MAX_TIE_RATE or holm_p is None and ci_upper is None:
        return "INCONCLUSIVE"
    med = d.percentile(diffs, 0.5)
    if holm_p is not None and holm_p < ALPHA and med is not None and med > 0:
        return "WORSE"
    if ci_upper is not None and ci_upper < EQUIVALENCE_MARGIN:
        return "NOT_WORSE"
    return "INCONCLUSIVE"


def relative_diff(cost: float, ref: float) -> Optional[float]:
    return None if not ref else (cost - ref) / ref


def impute_failure(rec: Dict[str, Any], initial_cost: float) -> float:
    """Birincil (ITT) analiz: başarısız koşu = ortak başlangıç çözümü maliyeti."""
    ok = rec.get("status") in d.SUCCESS_STATUSES and rec.get("validation_status") == "VALID" and isinstance(rec.get("objective"), (int, float))
    return float(rec["objective"]) if ok else float(initial_cost)


def cost_at_wall(trace: Sequence[Dict[str, Any]], initial_objective: float, init_wall: float, budget: float) -> Tuple[float, int, float]:
    """Anytime okuması: kümülatif süresi ≤ budget olan son adımın incumbent maliyeti. (maliyet, tamamlanan adım, kullanılan süre).

    ``trace`` öğeleri: {"step_wall": s, "objective_after": c}. Başlangıç sezgisi süresi ``init_wall`` her yönteme eşit yüklenir.
    """
    t, obj, k = init_wall, float(initial_objective), 0
    for step in trace:
        t2 = t + float(step["step_wall"])
        if t2 > budget:
            break
        t, obj, k = t2, float(step["objective_after"]), k + 1
    return obj, k, t


def prefix_agreement(a: Sequence[Sequence[str]], b: Sequence[Sequence[str]]) -> Dict[str, Any]:
    """İki LNS kolunun komşuluk dizisi uyumu: ilk komşuluk eşit mi, ortak öneğin uzunluğu, adım başına eşitlik oranı."""
    m = min(len(a), len(b))
    eq = [sorted(a[i]) == sorted(b[i]) for i in range(m)]
    pre = 0
    for e in eq:
        if not e:
            break
        pre += 1
    return {"compared_steps": m, "first_equal": bool(eq and eq[0]), "common_prefix": pre, "step_equal_rate": (sum(eq) / m) if m else None}


# --------------------------------------------------------------------------------------
# Preflight (≤2 dk, 512 MiB RLIMIT_AS, her probe ayrı alt-süreç)
# --------------------------------------------------------------------------------------

def _child_cmd() -> List[str]:
    return [sys.executable, "-m", "qit_solver.p5_s4a_protocol", "--child"]


def _child_main() -> int:
    """stdin: JSON spec → stdout: tek satır JSON. RLIMIT_AS ÖNCE uygulanır (fail-closed). Probe amaçlıdır; üretim kodu değişmez."""
    spec = json.loads(sys.stdin.read())
    out: Dict[str, Any] = {}
    err = ext._apply_rlimit(spec.get("rlimit_as_mb"))
    if err:
        out.update(status="ERROR", error_class=ext.ERROR_RLIMIT_UNAPPLIED, error_message=err[:300])
        ra._emit(out)
        return 0
    out["rlimit_applied_mb"] = spec.get("rlimit_as_mb")
    try:
        _probe(spec, out)
    except MemoryError as exc:
        out.update(status="ERROR", error_class=pb.ERROR_OOM, error_message=f"MemoryError: {exc}"[:300])
    except Exception as exc:  # noqa: BLE001 - probe sonucu olarak kaydedilir
        out.update(status="ERROR", error_class=ext.ERROR_SOLVER_ERROR, error_message=f"{type(exc).__name__}: {exc}"[:300])
    out["vm"] = ra._read_vm_mb()
    ra._emit(out)
    return 0


def _probe(spec: Dict[str, Any], out: Dict[str, Any]) -> None:
    from qit_solver.adapter import CPSATSolverAdapter
    from qit_solver.classical_heuristic import solve_classical_heuristic
    from qit_solver.decomposition import run_adaptive_decomposition_harness, run_decomposition_harness
    from qit_solver.model import parse_problem_dict
    from qit_solver.scaling_generator import generate_scaling_instance
    from qit_solver.validator import CandidateAssignment, validate_candidate_solution

    solver, n, band, seed = spec["solver"], int(spec["n"]), spec["band"], int(spec["seed"])
    t0 = time.perf_counter()
    problem = parse_problem_dict(generate_scaling_instance(n, band, seed, f"s4a_{n}_{band}_{seed}"))
    out["generation_seconds"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    init = solve_classical_heuristic(problem)
    init_wall = time.perf_counter() - t0
    out["init_wall"] = init_wall
    if solver == SOLVER_CP_SAT:
        t0 = time.perf_counter()
        cand = CPSATSolverAdapter().solve(problem, {"time_limit": float(spec["wall_budget"]), "random_seed": seed, "num_workers": 1})
        out["solve_seconds"] = time.perf_counter() - t0
        meta = cand.metadata or {}
        out.update(status=cand.solver_status, best_bound=meta.get("best_objective_bound"), optimality_gap=meta.get("optimality_gap"))
        if cand.assignment:
            rep = validate_candidate_solution(problem, cand)
            out.update(validation_status=rep.validation_status, objective=rep.recalculated_objective)
        return
    steps = int(spec["steps"])
    t0 = time.perf_counter()
    if solver == SOLVER_LNS_MATCHED:
        res = run_adaptive_decomposition_harness(
            problem, dict(init.assignment), mode="fixed_k4", base_policy=ext.LNS_MATCHED_POLICY, budget=steps, seed=seed,
            solver_type="cp_sat", solver_config={"time_limit": ext.LNS_SUBSOLVER_TIME_LIMIT, "num_workers": 1, "seed": seed})
    else:
        res = run_decomposition_harness(problem, dict(init.assignment), solver_type="qaoa", policy=ext.LNS_QAOA_POLICY, budget=steps,
                                        seed=seed, solver_config={"seed": seed})
    out["solve_seconds"] = time.perf_counter() - t0
    cand = CandidateAssignment(assignment=dict(res.final_assignment), solver_reported_objective=res.final_objective,
                               solver_id=solver, solver_status="FEASIBLE", metadata={})
    rep = validate_candidate_solution(problem, cand)
    out.update(status="FEASIBLE", validation_status=rep.validation_status, objective=rep.recalculated_objective,
               initial_objective=res.initial_objective, steps_executed=len(res.steps),
               trace=[{"step_wall": s.solve_time_seconds + s.reintegration_time_seconds + s.selection_time_seconds,
                       "objective_after": s.full_cost_after, "tasks": list(s.selected_tasks)} for s in res.steps],
               initial_assignment_sha256=_sha(dict(init.assignment)))


def run_probe(spec: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    spec = dict(spec, rlimit_as_mb=RLIMIT_AS_MB)
    raw = pb.run_isolated(spec, timeout, worker_cmd=_child_cmd(), env_overrides=ext.THREAD_ENV)
    pay = raw.get("payload") or {}
    pay.update(proc_wall=raw["wall"], timed_out=raw["timed_out"], exit_code=raw["exit_code"], max_rss_mb=raw["max_rss_mb"])
    return pay


def run_preflight(wall_cap: float = PREFLIGHT_WALL_CAP_SECONDS) -> Dict[str, Any]:
    """Küçük bütünleşik probe: katman başına 1 örnek (seed_0), CP-SAT(3 s) + her iki LNS kolu (S_max=6) + önek özelliği (QAOA S=3 vs S=6)."""
    t_start = time.perf_counter()
    seed = seed_list(1)[0]
    probes: List[Dict[str, Any]] = []
    budget_left = lambda: wall_cap - (time.perf_counter() - t_start)  # noqa: E731
    skipped: List[str] = []

    def go(name: str, spec: Dict[str, Any], reserve: float = 0.0) -> Optional[Dict[str, Any]]:
        if budget_left() < reserve + 5:
            skipped.append(name)
            return None
        res = run_probe(spec, timeout=min(60.0, max(5.0, budget_left() - reserve)))
        res["probe"] = name
        probes.append(res)
        return res

    base = {"seed": seed}
    for t in TIERS:
        g = dict(base, n=t["n"], band=t["band"])
        go(f"{t['name']}|cp_sat", dict(g, solver=SOLVER_CP_SAT, wall_budget=3.0))
        go(f"{t['name']}|{SOLVER_LNS_MATCHED}", dict(g, solver=SOLVER_LNS_MATCHED, steps=6))
        go(f"{t['name']}|{SOLVER_LNS_QAOA}", dict(g, solver=SOLVER_LNS_QAOA, steps=6))
    hard = TIERS[-1]
    go("prefix|lns_qaoa_S3", dict(base, n=hard["n"], band=hard["band"], solver=SOLVER_LNS_QAOA, steps=3))
    # Eşit duvar saatinde adaptive_lns_matched çok daha fazla adım atar (adım ≈ ms); uzun adım kapağının ölçeklenmesini ölç
    go("long|lns_matched_S%d" % LONG_MATCHED_STEPS, dict(base, n=hard["n"], band=hard["band"], solver=SOLVER_LNS_MATCHED, steps=LONG_MATCHED_STEPS))
    return summarize_preflight(probes, skipped, time.perf_counter() - t_start, wall_cap)


def summarize_preflight(probes: Sequence[Dict[str, Any]], skipped: Sequence[str], elapsed: float, wall_cap: float) -> Dict[str, Any]:
    by = {p["probe"]: p for p in probes}
    per_tier: List[Dict[str, Any]] = []
    prefix_ok: Optional[bool] = None
    for t in TIERS:
        cp, lm, lq = (by.get(f"{t['name']}|{s}") for s in SOLVERS)
        row: Dict[str, Any] = {"tier": t["name"], "n": t["n"], "band": t["band"]}
        if cp:
            row["cp_sat"] = {k: cp.get(k) for k in ("status", "objective", "optimality_gap", "solve_seconds", "generation_seconds")}
        for key, p in (("lns_matched", lm), ("lns_qaoa", lq)):
            if p and p.get("trace") is not None:
                sw = [s["step_wall"] for s in p["trace"]]
                row[key] = {"objective": p.get("objective"), "initial_objective": p.get("initial_objective"), "steps": len(sw),
                            "step_wall_median": d.percentile(sw, 0.5), "step_wall_max": max(sw) if sw else None,
                            "solve_seconds": p.get("solve_seconds"), "init_wall": p.get("init_wall")}
            elif p:
                row[key] = {"status": p.get("status"), "error_class": p.get("error_class"), "error_message": p.get("error_message")}
        if lm and lq and lm.get("trace") is not None and lq.get("trace") is not None:
            row["alignment"] = {"same_initial_solution": lm["initial_assignment_sha256"] == lq["initial_assignment_sha256"],
                                **prefix_agreement([s["tasks"] for s in lm["trace"]], [s["tasks"] for s in lq["trace"]])}
        per_tier.append(row)
    s3, hard_q = by.get("prefix|lns_qaoa_S3"), by.get(f"{TIERS[-1]['name']}|{SOLVER_LNS_QAOA}")
    if s3 and hard_q and s3.get("trace") is not None and hard_q.get("trace") is not None:
        a = [(s["tasks"], round(s["objective_after"], 9)) for s in s3["trace"]]
        b = [(s["tasks"], round(s["objective_after"], 9)) for s in hard_q["trace"][: len(a)]]
        prefix_ok = a == b
    lg = by.get("long|lns_matched_S%d" % LONG_MATCHED_STEPS)
    long_row: Optional[Dict[str, Any]] = None
    if lg and lg.get("trace") is not None:
        sw = [x["step_wall"] for x in lg["trace"]]
        objs = [x["objective_after"] for x in lg["trace"]]
        long_row = {"steps": len(sw), "solve_seconds": lg.get("solve_seconds"), "step_wall_median": d.percentile(sw, 0.5),
                    "step_wall_p95": d.percentile(sw, 0.95), "initial_objective": lg.get("initial_objective"), "final_objective": lg.get("objective"),
                    "improved_steps": sum(1 for a, b in zip([lg.get("initial_objective")] + objs, objs) if b < a),
                    "distinct_neighborhoods": len({tuple(sorted(x["tasks"])) for x in lg["trace"]})}
    vm = [p["vm"]["VmPeak"] for p in probes if isinstance(p.get("vm"), dict) and p["vm"].get("VmPeak")]
    errs = [p["probe"] for p in probes if p.get("status") == "ERROR" or p.get("timed_out") or p.get("exit_code") not in (0, None)]
    rl_ok = all(p.get("rlimit_applied_mb") == RLIMIT_AS_MB for p in probes) and bool(probes)
    qstep = [r["lns_qaoa"]["step_wall_median"] for r in per_tier if isinstance(r.get("lns_qaoa"), dict) and r["lns_qaoa"].get("step_wall_median")]
    mstep = [r["lns_matched"]["step_wall_median"] for r in per_tier if isinstance(r.get("lns_matched"), dict) and r["lns_matched"].get("step_wall_median")]
    return {"schema_version": SCHEMA_VERSION, "rlimit_as_mb": RLIMIT_AS_MB, "rlimit_verified_all_probes": rl_ok, "probes_run": len(probes),
            "probes_skipped_for_wall_cap": list(skipped), "probe_errors": errs, "elapsed_seconds": elapsed, "wall_cap_seconds": wall_cap,
            "within_cap": elapsed <= wall_cap, "vmpeak_max_mib": max(vm) if vm else None,
            "vmpeak_headroom_mib": (RLIMIT_AS_MB - max(vm)) if vm else None, "tiers": per_tier,
            "prefix_property_holds": prefix_ok, "matched_long_run": long_row, "qaoa_step_wall_median": d.percentile(qstep, 0.5), "matched_step_wall_median": d.percentile(mstep, 0.5),
            "probes": [{k: v for k, v in p.items() if k not in ("trace",)} for p in probes]}


def estimate_full_run(design: Dict[str, Any], pre: Dict[str, Any]) -> Dict[str, Any]:
    """Ölçülmüş probe'lardan tam deney süresi tahmini (üst sınır: her yöntem tam W kullanır). Tahmin ölçüm DEĞİLDİR."""
    n_inst = design["counts"]["instances"]
    per_inst = len(SOLVERS)
    out: Dict[str, Any] = {"basis": "preflight probe'ları; tek worker sıralı", "budgets": []}
    gen = [t.get("cp_sat", {}).get("generation_seconds") or 0.0 for t in pre.get("tiers", [])]
    gen_mean = sum(gen) / len(gen) if gen else 0.0
    total_hi = 0.0
    for b in design["wall_budgets"]:
        w = b["seconds"]
        # üst sınır: her çözücü W + süreç başlatma/üretim/doğrulama yükü (≈ üretim süresi ×3 yöntem)
        hi = n_inst * per_inst * (w + 1.0) + n_inst * per_inst * gen_mean
        out["budgets"].append({"name": b["name"], "W": w, "upper_bound_seconds": round(hi, 1)})
        total_hi += hi
    reps = 6 * len(TIERS) * per_inst * 2 * (design["wall_budgets"][-1]["seconds"] + 1.0)
    out["timing_replicates_upper_bound_seconds"] = round(reps, 1)
    out["total_upper_bound_seconds"] = round(total_hi + reps, 1)
    out["total_upper_bound_hours"] = round((total_hi + reps) / 3600, 2)
    out["note"] = "Üst sınır; CP-SAT OPTIMAL ile erken bitebilir (kontrol katmanı), gerçek süre daha kısa olur. Paralel koşu wall ölçümünü bozacağından yok."
    return out


def decide(*, pre: Dict[str, Any], design: Dict[str, Any]) -> Dict[str, Any]:
    """READY / BLOCKED. Tam deney bu aşamada çalıştırılmaz; READY = protokol uygulanabilir ve kaynaklar yeterli."""
    gates: Dict[str, bool] = {
        "rlimit_512_verified": bool(pre.get("rlimit_verified_all_probes")),
        "preflight_within_2min": bool(pre.get("within_cap")),
        "no_probe_errors": not pre.get("probe_errors"),
        "all_probes_ran": not pre.get("probes_skipped_for_wall_cap") and pre.get("probes_run", 0) >= 11,
        "matched_long_run_ok": bool(pre.get("matched_long_run")) and pre["matched_long_run"]["steps"] >= 1,
        "memory_headroom_ge_64MiB": (pre.get("vmpeak_headroom_mib") or 0) >= 64,
        "prefix_property": pre.get("prefix_property_holds") is True,
        "same_initial_solution_all_tiers": all(t.get("alignment", {}).get("same_initial_solution") for t in pre.get("tiers", [])) and bool(pre.get("tiers")),
        "no_advantage_verdict_possible": "ADVANTAGE" not in design["statistics"]["verdicts"],
    }
    blockers = [k for k, v in gates.items() if not v]
    est = estimate_full_run(design, pre)
    gates["full_run_estimate_le_24h"] = est["total_upper_bound_hours"] <= 24
    if not gates["full_run_estimate_le_24h"]:
        blockers.append("full_run_estimate_le_24h")
    return {"decision": "READY" if not blockers else "BLOCKED", "gates": gates, "blockers": blockers, "estimate": est}


if __name__ == "__main__":
    if "--child" in sys.argv:
        raise SystemExit(_child_main())
    raise SystemExit("kullanım: scripts/run_p5_s4a_protocol.py")
