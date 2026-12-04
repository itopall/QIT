"""QIT #372 (K4) — ham kayıtlardan senaryo hükmü türetir (fail-closed, yalnız stdlib).

Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md (DRAFT — NOT SEALED), §6–§7.

Girdi (`--run-dir reports/k4/<run_id>`):
- `client/requests.jsonl`  (scripts/run_k4_load.py)
- `server/cgroup.jsonl`    (scripts/k4_server_sampler.py; örnek + başlangıç/bitiş anlık görüntüsü)
- `operator/events.jsonl`  (operatörün kaydettiği olgular: `nginx_t_ok`, `manual_stop`, ...)
- `nginx/access_k4.jsonl`  (K4 `log_format`, `escape=json`; S3 için)
- `--thresholds`           (qit.k4.thresholds.v1; mühürde dondurulur)

Kurallar (#372):
- Her denetim `PASS`, `FAIL` veya `INCONCLUSIVE` üretir. Eksik ölçüm veya boş eşik
  (`null`, K1/K2/sahip kararı bekleyen) her zaman `INCONCLUSIVE`; asla `PASS` değildir.
- Senaryo hükmü: herhangi bir `FAIL` → `FAIL`; yoksa herhangi bir `INCONCLUSIVE` → `INCONCLUSIVE`;
  hiç kayıt yoksa `NOT_RUN`; aksi hâlde `PASS`.
- S0 `PASS` değilse S1–S11 `NOT_RUN` olur.
- Genel hüküm: S0–S11 hepsi `PASS` → `PASS`; herhangi bir `FAIL` → `REWORK`; aksi hâlde `INCONCLUSIVE`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

PASS, FAIL, INCONCLUSIVE, NOT_RUN = "PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN"
SKIPPED_BY_PROTOCOL = "SKIPPED_BY_PROTOCOL"
SCENARIOS = tuple(f"S{i}" for i in range(12))
THRESHOLDS_SCHEMA = "qit.k4.thresholds.v1"
VERDICT_SCHEMA = "qit.k4.verdicts.v1"


# ---------------------------------------------------------------------------------------
# Okuma
# ---------------------------------------------------------------------------------------

def read_jsonl(path: Path) -> Optional[List[Dict[str, Any]]]:
    """Dosya yoksa `None` (ölçüm yok). Bozuk satır fail-closed: `ValueError`."""
    if not path.is_file():
        return None
    out: List[Dict[str, Any]] = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                raise ValueError(f"{path.name}:{n} geçersiz JSON") from None
            if not isinstance(rec, dict):
                raise ValueError(f"{path.name}:{n} nesne değil")
            out.append(rec)
    return out


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------------------

def check(name: str, verdict: str, detail: Any = None) -> Dict[str, Any]:
    return {"check": name, "verdict": verdict, "detail": detail}


def missing(name: str, what: str) -> Dict[str, Any]:
    return check(name, INCONCLUSIVE, f"eksik ölçüm/eşik: {what}")


def p95(values: Sequence[float]) -> Optional[float]:
    """En yakın sıra (nearest-rank) yöntemi; boş dizide `None`."""
    vals = sorted(v for v in values if isinstance(v, (int, float)))
    if not vals:
        return None
    rank = max(1, math.ceil(0.95 * len(vals)))
    return float(vals[rank - 1])


def slope_per_hour(points: Sequence[tuple]) -> Optional[float]:
    """(t_epoch, değer) noktalarından en küçük kareler eğimi (değer/saat)."""
    pts = [(t, v) for t, v in points if isinstance(t, (int, float)) and isinstance(v, (int, float))]
    if len(pts) < 2:
        return None
    n = len(pts)
    mt = sum(t for t, _ in pts) / n
    mv = sum(v for _, v in pts) / n
    den = sum((t - mt) ** 2 for t, _ in pts)
    if den == 0:
        return None
    return sum((t - mt) * (v - mv) for t, v in pts) / den * 3600.0


def is_solve(rec: Dict[str, Any]) -> bool:
    return str(rec.get("label", "")).startswith("solve")


def ok_valid(rec: Dict[str, Any]) -> bool:
    return rec.get("http_status") == 200 and rec.get("result_status") == "VALID"


def by_label(recs: Iterable[Dict[str, Any]], label: str) -> List[Dict[str, Any]]:
    return [r for r in recs if r.get("label") == label]


def fact(events: Optional[List[Dict[str, Any]]], scenario: str, kind: str) -> Any:
    """Operatör olgusu; yoksa `None`. Aynı türden birden çok kayıt varsa sonuncusu."""
    if events is None:
        return None
    value = None
    for e in events:
        if e.get("scenario") == scenario and e.get("kind") == kind:
            value = e.get("value")
    return value


def all_expected(name: str, recs: List[Dict[str, Any]], pred: Callable[[Dict[str, Any]], bool], what: str) -> Dict[str, Any]:
    if not recs:
        return missing(name, what)
    bad = [r.get("seq") for r in recs if not pred(r)]
    return check(name, FAIL if bad else PASS, {"n": len(recs), "failed_seq": bad})


def threshold_le(name: str, value: Optional[float], limit: Optional[float], what: str, strict: bool = True) -> Dict[str, Any]:
    if value is None:
        return missing(name, what)
    if limit is None:
        return missing(name, f"eşik ({name})")
    ok = value < limit if strict else value <= limit
    return check(name, PASS if ok else FAIL, {"value": value, "limit": limit, "strict": strict})


# ---------------------------------------------------------------------------------------
# Ortak senaryo denetimleri
# ---------------------------------------------------------------------------------------

def common_checks(sc: str, samples: Optional[List[Dict[str, Any]]], events: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if fact(events, sc, "manual_stop"):
        out.append(check("manual_stop", FAIL, "operatör senaryoyu elle durdurdu"))
    if samples is None:
        return out + [missing("start_idle", "server/cgroup.jsonl"), missing("end_orphans", "server/cgroup.jsonl")]
    snaps = [s for s in samples if s.get("scenario") == sc and s.get("kind") == "snapshot"]
    start = [s for s in snaps if s.get("point") == "start"]
    end = [s for s in snaps if s.get("point") == "end"]
    if not start or start[0].get("oom_kill") is None or start[0].get("worker_count") is None:
        out.append(missing("start_idle", "başlangıç anlık görüntüsü (oom_kill, worker_count)"))
    else:
        s0 = start[0]
        # Başlangıç koşulu sağlanmadıysa ölçüm geçersizdir: FAIL değil INCONCLUSIVE.
        ok = s0["oom_kill"] == 0 and s0["worker_count"] == 0
        out.append(check("start_idle", PASS if ok else INCONCLUSIVE,
                         {"oom_kill": s0["oom_kill"], "worker_count": s0["worker_count"]}))
    if not end or end[-1].get("orphan_count") is None or end[-1].get("worker_count") is None:
        out.append(missing("end_orphans", "bitiş anlık görüntüsü (orphan_count, worker_count)"))
    else:
        e = end[-1]
        ok = e["orphan_count"] == 0 and e["worker_count"] == 0
        out.append(check("end_orphans", PASS if ok else FAIL, {"orphan_count": e["orphan_count"], "worker_count": e["worker_count"]}))
    return out


def scenario_samples(samples: Optional[List[Dict[str, Any]]], sc: str, phase: Optional[str] = None) -> Optional[List[Dict[str, Any]]]:
    if samples is None:
        return None
    return [s for s in samples if s.get("scenario") == sc and s.get("kind") == "sample"
            and (phase is None or s.get("phase") == phase)]


def health_p95_check(recs: List[Dict[str, Any]], th: Dict[str, Any], name: str = "health_p95") -> Dict[str, Any]:
    health = by_label(recs, "health")
    if not health:
        return missing(name, "health yoklaması")
    if any(r.get("http_status") != 200 for r in health):
        return check(name, FAIL, "health yoklamasında 200 dışı yanıt")
    return threshold_le(name, p95([r["latency_ms"] for r in health]), th.get("health_p95_ms"), "health gecikmesi")


# ---------------------------------------------------------------------------------------
# Senaryo değerlendiricileri
# ---------------------------------------------------------------------------------------

def eval_s0(recs, samples, events, nginx, th):
    out = [
        all_expected("unauth_401", by_label(recs, "unauth"), lambda r: r.get("http_status") == 401, "kimliksiz istek"),
        all_expected("auth_200", by_label(recs, "auth"), lambda r: r.get("http_status") == 200, "kimlikli istek"),
        all_expected("bad_origin_400", by_label(recs, "bad_origin"), lambda r: r.get("http_status") == 400, "Host/Origin reddi"),
    ]
    for kind in ("nginx_t_ok", "port_8000_external_closed"):
        v = fact(events, "S0", kind)
        out.append(missing(kind, f"operatör olgusu {kind}") if v is None else check(kind, PASS if v is True else FAIL, v))
    if fact(events, "S0", "manual_stop"):
        out.append(check("manual_stop", FAIL, "operatör senaryoyu elle durdurdu"))
    return out


def eval_s1(recs, samples, events, nginx, th):
    out = common_checks("S1", samples, events)
    m = th.get("max_active")
    if m is None:
        return out + [missing("concurrency_ladder", "eşik max_active (K1)")]
    solves = [r for r in recs if is_solve(r)]
    for k in sorted({1, 2, m, m + 2}):
        group = [r for r in solves if r.get("concurrency") == k]
        name = f"k={k}"
        if len(group) != k:
            out.append(missing(name, f"{k} eşzamanlı çözüm kaydı (bulunan {len(group)})"))
            continue
        if k <= m:
            out.append(all_expected(name, group, ok_valid, name))
        else:
            n_ok = sum(1 for r in group if ok_valid(r))
            n_busy = sum(1 for r in group if r.get("http_status") == 503 and r.get("error_code") == "solver_busy")
            ok = n_ok == m and n_busy == 2
            out.append(check(name, PASS if ok else FAIL, {"valid_200": n_ok, "busy_503": n_busy}))
    out.append(health_p95_check(recs, th))
    return out


def eval_s2(recs, samples, events, nginx, th):
    out = common_checks("S2", samples, events)
    min_dur = th.get("s2_min_duration_s")
    span = max(r.get("t_end_mono", 0) for r in recs) - min(r.get("t_start_mono", 0) for r in recs)
    if min_dur is None:
        out.append(missing("duration_s", "eşik s2_min_duration_s"))
    else:
        # Kısa koşu kararlılığı göstermez: ölçüm yetersiz → INCONCLUSIVE (PASS değil).
        out.append(check("duration_s", PASS if span >= min_dur else INCONCLUSIVE, {"duration_s": span, "min": min_dur}))
    ss = scenario_samples(samples, "S2")
    if not ss:
        out.append(missing("server_samples", "S2 örnekleri"))
    else:
        peaks = [s.get("memory_peak") for s in ss]
        mmax = ss[0].get("memory_max")
        if None in peaks or mmax is None:
            out.append(missing("memory_peak_ratio", "memory.peak / memory.max"))
        else:
            out.append(threshold_le("memory_peak_ratio", max(peaks) / mmax, th.get("memory_peak_ratio_max"), "memory.peak"))
        ooms = [s.get("oom_kill") for s in ss]
        out.append(missing("oom_kill", "memory.events oom_kill") if None in ooms
                   else check("oom_kill", PASS if max(ooms) == 0 else FAIL, max(ooms)))
        rss = [(s.get("t_epoch"), (s.get("main_rss_kib") / 1024.0) if s.get("main_rss_kib") is not None else None) for s in ss]
        out.append(threshold_le("main_rss_slope_mib_per_h", slope_per_hour(rss), th.get("main_rss_slope_mib_per_h_max"), "ana RSS"))
        pk = [s.get("pids_peak") for s in ss]
        pmax = ss[0].get("pids_max")
        if None in pk or pmax is None:
            out.append(missing("pids_peak_ratio", "pids.peak / pids.max"))
        else:
            out.append(threshold_le("pids_peak_ratio", max(pk) / pmax, th.get("pids_peak_ratio_max"), "pids.peak"))
        nr = [s.get("nrestarts") for s in ss]
        out.append(missing("nrestarts", "NRestarts") if None in nr
                   else check("nrestarts", PASS if len(set(nr)) == 1 else FAIL, sorted(set(nr))))
    solves = [r for r in recs if is_solve(r)]
    if not solves:
        out.append(missing("solve_503_ratio", "çözüm istekleri"))
        out.append(missing("solve_p95", "çözüm istekleri"))
    else:
        ratio = sum(1 for r in solves if r.get("http_status") == 503) / len(solves)
        out.append(threshold_le("solve_503_ratio", ratio, th.get("s2_503_ratio_max"), "503 oranı", strict=False))
        bad = [r.get("seq") for r in solves if r.get("http_status") not in (200, 503) or r.get("client_error")]
        out.append(check("solve_unexpected_status", FAIL if bad else PASS, {"failed_seq": bad}))
        limit = th.get("solve_time_limit_s")
        factor = th.get("solve_p95_factor")
        ok200 = [r["latency_ms"] for r in solves if r.get("http_status") == 200]
        out.append(threshold_le("solve_p95", p95(ok200), limit * factor * 1000.0 if limit and factor else None,
                                "çözüm gecikmesi", strict=False))
    non = [r for r in recs if not is_solve(r)]
    out.append(threshold_le("non_solve_p95", p95([r["latency_ms"] for r in non if r.get("http_status") == 200]) if non else None,
                            th.get("non_solve_p95_ms"), "çözüm dışı gecikme"))
    return out


def eval_s3(recs, samples, events, nginx, th):
    out = common_checks("S3", samples, events)
    users = {r.get("user") for r in recs}
    exp = th.get("s3_expected_users")
    out.append(missing("user_count", "eşik s3_expected_users") if exp is None
               else check("user_count", PASS if len(users) >= exp else INCONCLUSIVE, len(users)))
    if nginx is None:
        out.append(missing("nginx_429", "nginx/access_k4.jsonl"))
    else:
        rows = [n for n in nginx if n.get("scenario", "S3") == "S3"]
        if not rows:
            out.append(missing("nginx_429", "S3 nginx satırı"))
        else:
            n429 = sum(1 for n in rows if str(n.get("status")) == "429" and str(n.get("upstream_status", "")) in ("", "-"))
            out.append(check("nginx_429", PASS if n429 == 0 else FAIL, n429))
    return out


def eval_s4(recs, samples, events, nginx, th):
    out = common_checks("S4", samples, events)
    codes = th.get("s4_reject_statuses")
    for label in ("cross_cookie", "cross_approval"):
        group = by_label(recs, label)
        if codes is None:
            out.append(missing(label, "eşik s4_reject_statuses (K2)"))
        else:
            out.append(all_expected(label, group, lambda r: r.get("http_status") in codes, label))
    return out


def eval_s5(recs, samples, events, nginx, th):
    out = common_checks("S5", samples, events)
    busy = set(th.get("s5_import_busy_codes") or [])
    out.append(all_expected("imports", by_label(recs, "import"),
                            lambda r: r.get("http_status") == 200 or r.get("error_code") in busy, "içe aktarma"))
    out.append(all_expected("solves", [r for r in recs if is_solve(r)], ok_valid, "eşzamanlı çözüm"))
    m = th.get("max_active")
    ss = scenario_samples(samples, "S5")
    if m is None:
        out.append(missing("child_ceiling", "eşik max_active (K1)"))
    elif not ss or any(s.get("worker_count") is None for s in ss):
        out.append(missing("child_ceiling", "worker_count örnekleri"))
    else:
        peak = max(s["worker_count"] for s in ss)
        out.append(check("child_ceiling", PASS if peak <= m + 2 else FAIL, {"peak": peak, "limit": m + 2}))
    return out


def eval_s6(recs, samples, events, nginx, th):
    out = common_checks("S6", samples, events)
    t = th.get("solver_timeout_s")
    grace = th.get("s6_grace_s")
    group = by_label(recs, "timeout_solve")
    if t is None or grace is None:
        out.append(missing("timeout_504", "eşik solver_timeout_s (K1)"))
    else:
        out.append(all_expected("timeout_504", group, lambda r: r.get("http_status") == 504 and r.get("latency_ms", math.inf) <= (t + grace) * 1000.0, "zaman aşımı"))
    out.append(all_expected("after_200", by_label(recs, "after"), lambda r: r.get("http_status") == 200, "sonraki istek"))
    return out


def eval_s7(recs, samples, events, nginx, th):
    out = common_checks("S7", samples, events)
    out.append(all_expected("rlimit_507", by_label(recs, "rlimit"), lambda r: r.get("http_status") == 507, "RLIMIT_AS aşımı"))
    out.append(all_expected("other_solve", [r for r in recs if is_solve(r) and r.get("phase") != "s7b"], ok_valid, "diğer çözüm"))
    req = th.get("s7b_required")
    if req is False:
        out.append(check("s7b_cgroup_oom", SKIPPED_BY_PROTOCOL, "sahip kararı: S7(b) koşulmaz (sapma kaydı gerekir)"))
        return out
    if req is None:
        out.append(missing("s7b_cgroup_oom", "sahip kararı s7b_required"))
        return out
    ss = scenario_samples(samples, "S7", "s7b")
    if not ss or any(s.get(k) is None for s in ss for k in ("oom_kill", "main_pid", "nrestarts")):
        out.append(missing("s7b_cgroup_oom", "S7(b) örnekleri"))
    else:
        ok = (max(s["oom_kill"] for s in ss) > min(s["oom_kill"] for s in ss)
              and len({s["main_pid"] for s in ss}) == 1 and len({s["nrestarts"] for s in ss}) == 1)
        out.append(check("s7b_cgroup_oom", PASS if ok else FAIL, "oom_kill arttı, ana süreç ve NRestarts sabit" if ok else "koşul sağlanmadı"))
    out.append(all_expected("s7b_survivor", by_label(recs, "survivor"), lambda r: r.get("http_status") == 200, "diğer oturum"))
    return out


def eval_s8(recs, samples, events, nginx, th):
    out = common_checks("S8", samples, events)
    out.append(all_expected("abort", by_label(recs, "abort"), lambda r: r.get("client_error") == "ABORTED_BY_CLIENT", "istemci kesmesi"))
    out.append(all_expected("after_200", by_label(recs, "after"), lambda r: r.get("http_status") == 200, "sonraki istek"))
    return out


def eval_s9(recs, samples, events, nginx, th):
    out = common_checks("S9", samples, events)
    limit = th.get("s9_child_vmhwm_kib_max")
    accept = set(th.get("s9_accept_result_statuses") or [])
    types = th.get("s9_problem_types") or []
    if not types:
        return out + [missing("problem_types", "eşik s9_problem_types")]
    for ptype in types:
        group = [r for r in recs if is_solve(r) and r.get("problem_type") == ptype]
        out.append(all_expected(f"{ptype}:status", group,
                                lambda r: r.get("http_status") == 200 and r.get("result_status") in accept, ptype))
        hwm = [r.get("child_vmhwm_kib") for r in group]
        if not group or None in hwm:
            out.append(missing(f"{ptype}:child_vmhwm", "çocuk VmHWM (K1 yürütücü raporu)"))
        else:
            out.append(threshold_le(f"{ptype}:child_vmhwm", float(max(hwm)), limit, "çocuk VmHWM"))
    return out


def eval_s10(recs, samples, events, nginx, th):
    out = common_checks("S10", samples, events)
    rto = th.get("s10_rto_s")
    fault = fact(events, "S10", "fault_injected_epoch")
    health = sorted(by_label(recs, "health"), key=lambda r: r.get("t_start_epoch", 0))
    if rto is None:
        out.append(missing("rto", "eşik s10_rto_s (HA kararı)"))
    elif fault is None or not health:
        out.append(missing("rto", "arıza anı veya health yoklaması"))
    else:
        back = [r["t_start_epoch"] for r in health if r.get("t_start_epoch", 0) > fault and r.get("http_status") == 200]
        recovery = (back[0] - fault) if back else None
        out.append(check("rto", FAIL, "hizmet dönmedi") if recovery is None else threshold_le("rto", recovery, rto, "RTO", strict=False))
    lost = fact(events, "S10", "lost_sessions")
    lost_max = th.get("s10_expected_lost_sessions_max")
    out.append(threshold_le("lost_sessions", lost, lost_max, "kaybolan oturum", strict=False))
    alarm = fact(events, "S10", "alarm_fired")
    out.append(missing("alarm", "operatör olgusu alarm_fired") if alarm is None else check("alarm", PASS if alarm is True else FAIL, alarm))
    out.append(all_expected("other_instance", by_label(recs, "other_instance"), lambda r: r.get("http_status") == 200, "diğer örnek"))
    return out


def eval_s11(recs, samples, events, nginx, th):
    out = common_checks("S11", samples, events)
    out.append(health_p95_check([r for r in recs if r.get("phase") == "llm_load"], th))
    outage = [r for r in recs if r.get("phase") == "provider_outage"]
    out.append(all_expected("provider_failure_502", by_label(outage, "interpret"),
                            lambda r: r.get("http_status") == 502 and r.get("error_code") == "PROVIDER_FAILURE", "sağlayıcı kesintisi"))
    out.append(all_expected("outage_solves", [r for r in outage if is_solve(r)], ok_valid, "kesinti sırasında çözüm"))
    cap = th.get("s11_llm_cap_reject_status")
    caps = by_label([r for r in recs if r.get("phase") == "llm_cap"], "interpret")
    if cap is None:
        out.append(missing("llm_cap", "eşik s11_llm_cap_reject_status (K1)"))
    elif not caps:
        out.append(missing("llm_cap", "LLM tavanı istekleri"))
    else:
        n = sum(1 for r in caps if r.get("http_status") == cap)
        bad = [r.get("seq") for r in caps if r.get("http_status") not in (200, cap)]
        out.append(check("llm_cap", PASS if n > 0 and not bad else FAIL, {"rejected": n, "unexpected_seq": bad}))
    return out


EVALUATORS = {"S0": eval_s0, "S1": eval_s1, "S2": eval_s2, "S3": eval_s3, "S4": eval_s4, "S5": eval_s5,
              "S6": eval_s6, "S7": eval_s7, "S8": eval_s8, "S9": eval_s9, "S10": eval_s10, "S11": eval_s11}


def fold(checks: List[Dict[str, Any]]) -> str:
    verdicts = [c["verdict"] for c in checks if c["verdict"] != SKIPPED_BY_PROTOCOL]
    if FAIL in verdicts:
        return FAIL
    if not verdicts or INCONCLUSIVE in verdicts:
        return INCONCLUSIVE
    return PASS


def analyze(client: Optional[List[Dict[str, Any]]], samples: Optional[List[Dict[str, Any]]],
            events: Optional[List[Dict[str, Any]]], nginx: Optional[List[Dict[str, Any]]],
            thresholds: Dict[str, Any]) -> Dict[str, Any]:
    if thresholds.get("schema") != THRESHOLDS_SCHEMA:
        raise ValueError(f"eşik şeması {THRESHOLDS_SCHEMA} olmalı")
    scenarios: Dict[str, Any] = {}
    s0_pass = False
    for sc in SCENARIOS:
        recs = [r for r in (client or []) if r.get("scenario") == sc]
        if sc != "S0" and not s0_pass:
            scenarios[sc] = {"verdict": NOT_RUN, "reason": "S0 PASS değil", "records": len(recs), "checks": []}
            continue
        if not recs:
            scenarios[sc] = {"verdict": NOT_RUN, "reason": "istemci kaydı yok", "records": 0, "checks": []}
            continue
        checks = EVALUATORS[sc](recs, samples, events, nginx, thresholds)
        verdict = fold(checks)
        scenarios[sc] = {"verdict": verdict, "records": len(recs), "checks": checks}
        if sc == "S0":
            s0_pass = verdict == PASS
    verdicts = [v["verdict"] for v in scenarios.values()]
    if all(v == PASS for v in verdicts):
        overall = PASS
    elif FAIL in verdicts:
        overall = "REWORK"
    else:
        overall = INCONCLUSIVE
    return {"schema": VERDICT_SCHEMA, "overall": overall, "scenarios": scenarios,
            "thresholds_status": thresholds.get("status")}


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="QIT K4 hüküm analizi (#372); fail-closed.")
    p.add_argument("--run-dir", type=Path, required=True)
    p.add_argument("--thresholds", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, default=None, help="Varsayılan <run-dir>/derived; var olan dosya ezilmez")
    args = p.parse_args(argv)
    try:
        thresholds = json.loads(args.thresholds.read_text(encoding="utf-8"))
        rd = args.run_dir
        inputs = {
            "client": rd / "client" / "requests.jsonl",
            "samples": rd / "server" / "cgroup.jsonl",
            "events": rd / "operator" / "events.jsonl",
            "nginx": rd / "nginx" / "access_k4.jsonl",
        }
        loaded = {k: read_jsonl(v) for k, v in inputs.items()}
        result = analyze(loaded["client"], loaded["samples"], loaded["events"], loaded["nginx"], thresholds)
    except (OSError, ValueError) as exc:
        print(f"analiz durdu (fail-closed): {exc}", file=sys.stderr)
        return 2
    result["inputs_sha256"] = {k: (sha256_file(v) if v.is_file() else None) for k, v in inputs.items()}
    result["thresholds_sha256"] = sha256_file(args.thresholds)
    out = args.out_dir or (args.run_dir / "derived")
    out.mkdir(parents=True, exist_ok=True)
    summary = {"overall": result["overall"],
               "scenarios": {k: v["verdict"] for k, v in result["scenarios"].items()},
               "thresholds_status": result["thresholds_status"]}
    try:
        with open(out / "verdicts.json", "x", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        with open(out / "summary.json", "x", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
    except FileExistsError:
        print("analiz durdu: derived/ çıktısı zaten var; ezilmez", file=sys.stderr)
        return 2
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
