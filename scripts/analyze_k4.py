"""QIT #372 (K4) — ham kayıtlardan senaryo hükmü türetir (fail-closed, yalnız stdlib).

Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md (DRAFT — NOT SEALED), §6–§7.

Girdi (`--run-dir reports/k4/<run_id>`):
- `client/requests.jsonl`  (scripts/run_k4_load.py)
- `server/cgroup.jsonl`    (scripts/k4_server_sampler.py; örnek + başlangıç/bitiş anlık görüntüsü)
- `operator/events.jsonl`  (operatörün kaydettiği olgular: `nginx_t_ok`, `outside_wireguard_tcp_closed`, `manual_stop`, ...)
- `nginx/access_k4.jsonl`  (K4 `log_format`, `escape=json`; S3 için) YA DA `nginx/access.log`
  (K3 `qit_pilot` metin biçimi: `... rt=$request_time us=$upstream_status rid=$request_id`); ikisi birden
  verilirse belirsizlik nedeniyle analiz durur.
- `server/app_events_<örnek>.jsonl` (K3 uygulama olay günlüğü, örnek başına; `journalctl -u
  qit-pilot@<örnek> -o cat` çıktısı, JSON olmayan satırlar atlanır ve sayılır). `request_id` ile
  istemci kaydı ve nginx satırıyla eşleşir.
- `--thresholds`           (qit.k4.thresholds.v1; mühürde dondurulur)

Kurallar (#372):
- Her denetim `PASS`, `FAIL` veya `INCONCLUSIVE` üretir. Eksik ölçüm veya boş eşik
  (`null`, K1/K2/sahip kararı bekleyen) her zaman `INCONCLUSIVE`; asla `PASS` değildir.
- Senaryo hükmü: herhangi bir `FAIL` → `FAIL`; yoksa herhangi bir `INCONCLUSIVE` → `INCONCLUSIVE`;
  hiç kayıt yoksa `NOT_RUN`; aksi hâlde `PASS`.
- S0 `PASS` değilse S1–S11 `NOT_RUN` olur.
- Eşik dosyasının `out_of_scope_scenarios` nesnesindeki senaryolar (sahip kararı; ör. pilotta LLM kapalı → S11)
  `OUT_OF_SCOPE` olur, değerlendirilmez ve genel hükme girmez.
- Genel hüküm: kapsamdaki senaryoların hepsi `PASS` → `PASS`; herhangi bir `FAIL` → `REWORK`; aksi hâlde `INCONCLUSIVE`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

PASS, FAIL, INCONCLUSIVE, NOT_RUN = "PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN"
SKIPPED_BY_PROTOCOL = "SKIPPED_BY_PROTOCOL"
OUT_OF_SCOPE = "OUT_OF_SCOPE"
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


NGINX_LINE = re.compile(
    r'^(?P<remote_addr>\S+) - (?P<remote_user>\S*) \[(?P<time_local>[^\]]+)\] "(?P<request>(?:[^"\\]|\\.)*)" '
    r'(?P<status>\d{3}) (?P<body_bytes>\d+) "(?:[^"\\]|\\.)*" "(?:[^"\\]|\\.)*" '
    r'rt=(?P<rt>[0-9.]+|-) us=(?P<us>.*?) rid=(?P<rid>\S+)$')
_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}
_TIME_LOCAL = re.compile(r"^(\d{2})/([A-Za-z]{3})/(\d{4}):(\d{2}):(\d{2}):(\d{2}) ([+-])(\d{2})(\d{2})$")
APP_EVENT_FILE = re.compile(r"^app_events_([A-Za-z0-9_-]{1,16})\.jsonl$")


def parse_nginx_time(text: str) -> Optional[float]:
    """`$time_local` (`05/Dec/2026:21:00:00 +0300`) → epoch; ayrıştırılamazsa `None`. Yerel ayardan bağımsızdır."""
    m = _TIME_LOCAL.match(text)
    if not m or m.group(2) not in _MONTHS:
        return None
    day, mon, year, hh, mm, ss, sign, oh, om = m.groups()
    offset = timedelta(hours=int(oh), minutes=int(om)) * (1 if sign == "+" else -1)
    try:
        dt = datetime(int(year), _MONTHS[mon], int(day), int(hh), int(mm), int(ss), tzinfo=timezone(offset))
    except ValueError:
        return None
    return dt.timestamp()


def parse_nginx_text(path: Path) -> Optional[List[Dict[str, Any]]]:
    """K3 `qit_pilot` günlük biçimini satırlara ayırır. Dosya yoksa `None`; bozuk satır fail-closed `ValueError`."""
    if not path.is_file():
        return None
    rows: List[Dict[str, Any]] = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line.strip():
                continue
            m = NGINX_LINE.match(line)
            if not m:
                raise ValueError(f"{path.name}:{n} qit_pilot günlük biçimine uymuyor")
            epoch = parse_nginx_time(m.group("time_local"))
            if epoch is None:
                raise ValueError(f"{path.name}:{n} zaman damgası ayrıştırılamadı")
            rt = m.group("rt")
            rows.append({"remote_addr": m.group("remote_addr"), "remote_user": m.group("remote_user"), "time_epoch": epoch, "status": int(m.group("status")),
                         "upstream_status": m.group("us").strip(), "request_id": m.group("rid"),
                         "request_time_s": None if rt == "-" else float(rt)})
    return rows


def read_app_events(server_dir: Path) -> Optional[Dict[str, Dict[str, Any]]]:
    """`server/app_events_<örnek>.jsonl` dosyalarını okur: {örnek: {"events": [...], "skipped_lines": n}}.

    journald çıktısında olay dışı satırlar bulunabilir; `{` ile başlamayan veya `event` anahtarı olmayan
    satırlar atlanır ve sayılır. Hiç dosya yoksa `None` (ölçüm yok).
    """
    if not server_dir.is_dir():
        return None
    out: Dict[str, Dict[str, Any]] = {}
    for path in sorted(server_dir.iterdir()):
        m = APP_EVENT_FILE.match(path.name)
        if not m or not path.is_file():
            continue
        events: List[Dict[str, Any]] = []
        skipped = 0
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line) if line.startswith("{") else None
                except ValueError:
                    rec = None
                if isinstance(rec, dict) and isinstance(rec.get("event"), str):
                    events.append(rec)
                else:
                    skipped += 1
        out[m.group(1)] = {"events": events, "skipped_lines": skipped}
    return out or None


def index_app_solves(app_events: Optional[Dict[str, Dict[str, Any]]]) -> Optional[Dict[str, Dict[str, Any]]]:
    """`solve` olaylarını `request_id` ile dizinler; örnek adı olaya eklenir. Aynı kimlik iki kez görünürse `None` değeri."""
    if app_events is None:
        return None
    index: Dict[str, Dict[str, Any]] = {}
    for instance, blob in app_events.items():
        for ev in blob["events"]:
            rid = ev.get("request_id")
            if ev.get("event") != "solve" or not isinstance(rid, str):
                continue
            index[rid] = {**ev, "instance": instance} if rid not in index else {"duplicate": True}
    return index


def sample_groups(rows: List[Dict[str, Any]], th: Dict[str, Any]) -> Dict[Optional[str], List[Dict[str, Any]]]:
    """Sunucu örneklerini `instance` alanına göre gruplar (iki örnekli HA, K1 #396).

    Eşikte `instances` varsa her beklenen örnek için bir grup döner (kaydı olmayan örnek boş grup:
    çağıran `INCONCLUSIVE` yazar). Yoksa görülen örnekler; `instance` alanı olmayan eski kayıtlar `None` grubudur.
    """
    expected = th.get("instances")
    if expected:
        return {i: [r for r in rows if r.get("instance") == i] for i in expected}
    groups: Dict[Optional[str], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r.get("instance"), []).append(r)
    return groups or {None: []}


def iname(base: str, instance: Optional[str]) -> str:
    return base if instance is None else f"{base}:{instance}"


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

def common_checks(sc: str, samples: Optional[List[Dict[str, Any]]], events: Optional[List[Dict[str, Any]]],
                  th: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    th = th or {}
    out: List[Dict[str, Any]] = []
    if fact(events, sc, "manual_stop"):
        out.append(check("manual_stop", FAIL, "operatör senaryoyu elle durdurdu"))
    if samples is None:
        return out + [missing("start_idle", "server/cgroup.jsonl"), missing("end_orphans", "server/cgroup.jsonl")]
    snaps = [s for s in samples if s.get("scenario") == sc and s.get("kind") == "snapshot"]
    for inst, group in sample_groups(snaps, th).items():
        start = [s for s in group if s.get("point") == "start"]
        end = [s for s in group if s.get("point") == "end"]
        if not start or start[0].get("oom_kill") is None or start[0].get("worker_count") is None:
            out.append(missing(iname("start_idle", inst), f"başlangıç anlık görüntüsü (oom_kill, worker_count){_who(inst)}"))
        else:
            s0 = start[0]
            # Başlangıç koşulu sağlanmadıysa ölçüm geçersizdir: FAIL değil INCONCLUSIVE.
            ok = s0["oom_kill"] == 0 and s0["worker_count"] == 0
            out.append(check(iname("start_idle", inst), PASS if ok else INCONCLUSIVE,
                             {"oom_kill": s0["oom_kill"], "worker_count": s0["worker_count"]}))
        if not end or end[-1].get("orphan_count") is None or end[-1].get("worker_count") is None:
            out.append(missing(iname("end_orphans", inst), f"bitiş anlık görüntüsü (orphan_count, worker_count){_who(inst)}"))
        else:
            e = end[-1]
            ok = e["orphan_count"] == 0 and e["worker_count"] == 0
            out.append(check(iname("end_orphans", inst), PASS if ok else FAIL,
                             {"orphan_count": e["orphan_count"], "worker_count": e["worker_count"]}))
    return out


def _who(inst: Optional[str]) -> str:
    return "" if inst is None else f", örnek {inst}"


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

def eval_s0(recs, samples, events, nginx, th, ctx=None):
    out = [
        all_expected("unauth_401", by_label(recs, "unauth"), lambda r: r.get("http_status") == 401, "kimliksiz istek"),
        all_expected("auth_200", by_label(recs, "auth"), lambda r: r.get("http_status") == 200, "kimlikli istek"),
        all_expected("bad_origin_400", by_label(recs, "bad_origin"), lambda r: r.get("http_status") == 400, "Host/Origin reddi"),
    ]
    # #409: WireGuard dışından (sunucunun genel adresinden) TCP 22, 443 ve 8000 kapalı olmalı.
    for kind in ("nginx_t_ok", "port_8000_external_closed", "outside_wireguard_tcp_closed"):
        v = fact(events, "S0", kind)
        out.append(missing(kind, f"operatör olgusu {kind}") if v is None else check(kind, PASS if v is True else FAIL, v))
    if fact(events, "S0", "manual_stop"):
        out.append(check("manual_stop", FAIL, "operatör senaryoyu elle durdurdu"))
    return out


def eval_s1(recs, samples, events, nginx, th, ctx=None):
    """Kademeli eşzamanlılık (#408 kuyruğuyla): 1, 2, `MAX_ACTIVE`, `MAX_ACTIVE+QUEUE_MAX`, `MAX_ACTIVE+QUEUE_MAX+2`.

    k ≤ `MAX_ACTIVE+QUEUE_MAX`: hepsi 200 `VALID`; k > `MAX_ACTIVE` ise uygulama olayında tam k−`MAX_ACTIVE`
    `queue_outcome=queued` ve bekleme ≤ `queue_wait_s`. En üst kademe: `MAX_ACTIVE+QUEUE_MAX` × 200 ve 2 × 503
    `solver_busy` (`queue_outcome=queue_full`), hepsi tek örnekte. Kullanıcı sınırı: `solve_same_user` etiketli eşzamanlı
    iki çözümden biri 200 `VALID`, diğeri belirlenen ret durumu/kodu.
    """
    out = common_checks("S1", samples, events, th)
    m = th.get("max_active")
    q = th.get("queue_max")
    if m is None:
        return out + [missing("concurrency_ladder", "eşik max_active (K1)")]
    if q is None:
        return out + [missing("concurrency_ladder", "eşik queue_max (#408)")]
    solves = [r for r in recs if is_solve(r) and r.get("label") != "solve_same_user"]
    top = m + q + 2
    for k in sorted({1, 2, m, m + q, top}):
        group = [r for r in solves if r.get("concurrency") == k]
        name = f"k={k}"
        if len(group) != k:
            out.append(missing(name, f"{k} eşzamanlı çözüm kaydı (bulunan {len(group)})"))
            continue
        if k <= m + q:
            out.append(all_expected(name, group, ok_valid, name))
            if k > m:
                out.append(s1_queue_check(group, k - m, th, ctx, f"{name}:queued"))
        else:
            n_ok = sum(1 for r in group if ok_valid(r))
            n_busy = sum(1 for r in group if r.get("http_status") == 503 and r.get("error_code") == "solver_busy")
            ok = n_ok == m + q and n_busy == 2
            out.append(check(name, PASS if ok else FAIL, {"valid_200": n_ok, "busy_503": n_busy}))
            out.append(s1_single_instance_check(group, m, ctx))
    out.append(s1_user_limit_check(by_label(recs, "solve_same_user"), th))
    out.append(health_p95_check(recs, th))
    return out


def _app_events_for(group: List[Dict[str, Any]], ctx: Optional[Dict[str, Any]]):
    """Kayıtların uygulama olayları; eksikse (None, neden)."""
    index = (ctx or {}).get("app_solves")
    if index is None:
        return None, "server/app_events_<örnek>.jsonl (K3 olay günlüğü)"
    rids = [r.get("request_id") for r in group]
    if any(not rid for rid in rids):
        return None, "istemci kaydında X-Request-ID"
    events = [index.get(rid) for rid in rids]
    if any(e is None or e.get("duplicate") for e in events):
        return None, "her istek için tek eşleşen uygulama olayı"
    return events, None


def s1_queue_check(group: List[Dict[str, Any]], expected_queued: int, th: Dict[str, Any],
                   ctx: Optional[Dict[str, Any]], name: str) -> Dict[str, Any]:
    """Kuyruk kademesi (#408): tam `expected_queued` istek sıraya girmiş ve her bekleme ≤ `queue_wait_s`."""
    events, why = _app_events_for(group, ctx)
    if events is None:
        return missing(name, why)
    wait_s = th.get("queue_wait_s")
    if wait_s is None:
        return missing(name, "eşik queue_wait_s (#408)")
    queued = [e for e in events if e.get("queue_outcome") == "queued"]
    over = [e.get("request_id") for e in queued if (e.get("queue_wait_ms") or 0) > wait_s * 1000.0]
    instances = sorted({e["instance"] for e in events})
    ok = len(queued) == expected_queued and not over and len(instances) == 1
    return check(name, PASS if ok else FAIL, {"queued": len(queued), "expected": expected_queued,
                                              "wait_over_limit": over, "instances": instances})


def s1_user_limit_check(group: List[Dict[str, Any]], th: Dict[str, Any]) -> Dict[str, Any]:
    """Aynı kullanıcıdan eşzamanlı iki çözüm (#408): biri 200 `VALID`, diğeri kullanıcı sınırı reddi."""
    name = "same_user_limit"
    status, code = th.get("s1_user_limit_status"), th.get("s1_user_limit_error_code")
    if status is None or code is None:
        return missing(name, "eşik s1_user_limit_status / s1_user_limit_error_code (#408)")
    if len(group) != 2:
        return missing(name, f"2 `solve_same_user` çözüm kaydı (bulunan {len(group)})")
    n_ok = sum(1 for r in group if ok_valid(r))
    n_rej = sum(1 for r in group if r.get("http_status") == status and r.get("error_code") == code)
    return check(name, PASS if n_ok == 1 and n_rej == 1 else FAIL, {"valid_200": n_ok, "user_limit": n_rej})


def s1_single_instance_check(group: List[Dict[str, Any]], max_active: int, ctx: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """En üst kademenin tek örneğe gittiğini ve 503'lerin `outcome=busy`, `queue_outcome=queue_full` olduğunu doğrular.

    `max_active` ve kuyruk örnek başınadır (K1, #396, #408; yönlendirme `hash $remote_user`): istekler iki örneğe
    dağılırsa merdiven `MAX_ACTIVE`'i sınamaz. Olay günlüğü yoksa kanıt yoktur → `INCONCLUSIVE`.
    """
    name = "k_top:single_instance_busy_outcome"
    events, why = _app_events_for(group, ctx)
    if events is None:
        return missing(name, why)
    instances = sorted({e["instance"] for e in events})
    busy_bad = [r.get("seq") for r, e in zip(group, events)
                if r.get("http_status") == 503 and (e.get("outcome") != "busy" or e.get("queue_outcome") != "queue_full")]
    cap_bad = [r.get("seq") for r, e in zip(group, events) if e.get("max_active") != max_active]
    ok = len(instances) == 1 and not busy_bad and not cap_bad
    return check(name, PASS if ok else FAIL, {"instances": instances, "non_busy_503_seq": busy_bad,
                                              "max_active_mismatch_seq": cap_bad})


def s2_queue_wait_check(solves: List[Dict[str, Any]], th: Dict[str, Any], ctx: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Kuyrukta bekleme p95'i (#408), uygulama olayının `queue_wait_ms` alanından; eşik boşsa `INCONCLUSIVE`."""
    name = "queue_wait_p95"
    index = (ctx or {}).get("app_solves")
    if index is None:
        return missing(name, "server/app_events_<örnek>.jsonl (K3 olay günlüğü)")
    waits = [index[r["request_id"]].get("queue_wait_ms") for r in solves
             if r.get("request_id") in index and not index[r["request_id"]].get("duplicate")]
    waits = [w / 1000.0 for w in waits if isinstance(w, (int, float))]
    return threshold_le(name, p95(waits), th.get("s2_queue_wait_p95_s"), "kuyruk beklemesi (s)", strict=False)


def eval_s2(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S2", samples, events, th)
    min_dur = th.get("s2_min_duration_s")
    span = max(r.get("t_end_mono", 0) for r in recs) - min(r.get("t_start_mono", 0) for r in recs)
    if min_dur is None:
        out.append(missing("duration_s", "eşik s2_min_duration_s"))
    else:
        # Kısa koşu kararlılığı göstermez: ölçüm yetersiz → INCONCLUSIVE (PASS değil).
        out.append(check("duration_s", PASS if span >= min_dur else INCONCLUSIVE, {"duration_s": span, "min": min_dur}))
    ss_all = scenario_samples(samples, "S2")
    if not ss_all:
        out.append(missing("server_samples", "S2 örnekleri"))
    else:
        for inst, ss in sample_groups(ss_all, th).items():
            n = lambda base: iname(base, inst)  # noqa: E731
            if not ss:
                out.append(missing(n("server_samples"), f"S2 örnekleri{_who(inst)}"))
                continue
            peaks = [s.get("memory_peak") for s in ss]
            mmax = ss[0].get("memory_max")
            if None in peaks or mmax is None:
                out.append(missing(n("memory_peak_ratio"), "memory.peak / memory.max"))
            else:
                out.append(threshold_le(n("memory_peak_ratio"), max(peaks) / mmax, th.get("memory_peak_ratio_max"), "memory.peak"))
            ooms = [s.get("oom_kill") for s in ss]
            out.append(missing(n("oom_kill"), "memory.events oom_kill") if None in ooms
                       else check(n("oom_kill"), PASS if max(ooms) == 0 else FAIL, max(ooms)))
            rss = [(s.get("t_epoch"), (s.get("main_rss_kib") / 1024.0) if s.get("main_rss_kib") is not None else None) for s in ss]
            out.append(threshold_le(n("main_rss_slope_mib_per_h"), slope_per_hour(rss), th.get("main_rss_slope_mib_per_h_max"), "ana RSS"))
            pk = [s.get("pids_peak") for s in ss]
            pmax = ss[0].get("pids_max")
            if None in pk or pmax is None:
                out.append(missing(n("pids_peak_ratio"), "pids.peak / pids.max"))
            else:
                out.append(threshold_le(n("pids_peak_ratio"), max(pk) / pmax, th.get("pids_peak_ratio_max"), "pids.peak"))
            nr = [s.get("nrestarts") for s in ss]
            out.append(missing(n("nrestarts"), "NRestarts") if None in nr
                       else check(n("nrestarts"), PASS if len(set(nr)) == 1 else FAIL, sorted(set(nr))))
    solves = [r for r in recs if is_solve(r)]
    if not solves:
        out.append(missing("solve_503_ratio", "çözüm istekleri"))
        out.append(missing("solve_p95", "çözüm istekleri"))
    else:
        ratio = sum(1 for r in solves if r.get("http_status") == 503) / len(solves)
        out.append(threshold_le("solve_503_ratio", ratio, th.get("s2_503_ratio_max"), "503 oranı", strict=False))
        # #408: kullanıcı döngüsü ardışıktır; 409 (kullanıcı sınırı) beklenmez ve burada FAIL sayılır.
        bad = [r.get("seq") for r in solves if r.get("http_status") not in (200, 503) or r.get("client_error")]
        out.append(check("solve_unexpected_status", FAIL if bad else PASS, {"failed_seq": bad}))
        out.append(s2_queue_wait_check(solves, th, ctx))
        limit = th.get("solve_time_limit_s")
        factor = th.get("solve_p95_factor")
        ok200 = [r["latency_ms"] for r in solves if r.get("http_status") == 200]
        out.append(threshold_le("solve_p95", p95(ok200), limit * factor * 1000.0 if limit and factor else None,
                                "çözüm gecikmesi", strict=False))
    non = [r for r in recs if not is_solve(r)]
    out.append(threshold_le("non_solve_p95", p95([r["latency_ms"] for r in non if r.get("http_status") == 200]) if non else None,
                            th.get("non_solve_p95_ms"), "çözüm dışı gecikme"))
    return out


def nginx_rows_for_scenario(nginx: List[Dict[str, Any]], recs: List[Dict[str, Any]], sc: str,
                            tolerance_s: float = 2.0) -> List[Dict[str, Any]]:
    """nginx satırlarını senaryoya atfeder.

    Sırayla: satırın kendi `scenario` alanı; `request_id` ile eşleşen istemci kaydı; senaryonun istemci
    zaman penceresi (± `tolerance_s`; nginx'in kendi 429'u `X-Request-ID` taşımadığı için). Hiçbir atıf
    anahtarı (scenario, request_id, time_epoch) olmayan eski biçim satırlar S3 sayılır.
    """
    rids = {r.get("request_id") for r in recs if r.get("request_id")}
    starts = [r["t_start_epoch"] for r in recs if isinstance(r.get("t_start_epoch"), (int, float))]
    ends = [r["t_start_epoch"] + (r.get("latency_ms") or 0.0) / 1000.0 for r in recs
            if isinstance(r.get("t_start_epoch"), (int, float))]
    window = (min(starts) - tolerance_s, max(ends) + tolerance_s) if starts else None
    out = []
    for n in nginx:
        if "scenario" in n:
            if n["scenario"] == sc:
                out.append(n)
        elif n.get("request_id") in rids:
            out.append(n)
        elif isinstance(n.get("time_epoch"), (int, float)):
            if window and window[0] <= n["time_epoch"] <= window[1]:
                out.append(n)
        elif "request_id" not in n and sc == "S3":
            out.append(n)
    return out


def s3_source_address_check(recs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """S3 (#418): her sanal kullanıcı tam bir kaynak adresten, her adres tam bir kullanıcıdan gelmeli.

    Yük istemcisi `--source-addresses` ile koşmadıysa kayıtlarda `source_address` yoktur (`null`): ayrı adresler
    kanıtlanamaz → `INCONCLUSIVE`. Bir kullanıcı birden çok adres kullandıysa veya iki kullanıcı aynı adresi
    paylaştıysa eşleme bire bir değildir → `INCONCLUSIVE` (nginx IP başına hız sınırı kullanıcıları ayırmaz,
    ölçüm S3'ün iddiasını taşımaz).
    """
    name = "source_address_per_user"
    if not recs:
        return check(name, INCONCLUSIVE, "S3 istemci kaydı yok")
    unrecorded = sorted({str(r.get("user")) for r in recs
                         if not isinstance(r.get("source_address"), str) or not r.get("source_address")})
    if unrecorded:
        return check(name, INCONCLUSIVE, {"source_address_missing_for_users": unrecorded})
    by_user: Dict[str, set] = {}
    by_addr: Dict[str, set] = {}
    for r in recs:
        user, addr = str(r.get("user")), r["source_address"]
        by_user.setdefault(user, set()).add(addr)
        by_addr.setdefault(addr, set()).add(user)
    multi_addr = sorted(u for u, a in by_user.items() if len(a) > 1)
    shared = sorted(a for a, u in by_addr.items() if len(u) > 1)
    if multi_addr or shared:
        return check(name, INCONCLUSIVE, {"users_with_multiple_addresses": multi_addr,
                                          "addresses_shared_by_users": shared})
    return check(name, PASS, {"users": len(by_user), "distinct_addresses": len(by_addr)})


def s3_nginx_address_check(recs: List[Dict[str, Any]], nginx: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
    """S3: istemcinin bağlandığı `source_address`, nginx'in gördüğü `$remote_addr` ile aynı olmalı.

    Eşleşme `request_id` ile yapılır (uygulamanın yankıladığı `X-Request-ID`; nginx'in kendi 429'u kimliği istemciye
    döndürmez, o kayıtlar bu denetime girmez). Kaynak adres kayıtlı olmayan, `request_id`'si nginx satırında
    bulunmayan veya satırında `remote_addr` olmayan kayıt varsa ölçüm iddiayı taşımaz → `INCONCLUSIVE`. Eşleşen
    satırda adresler farklıysa (ör. araya NAT girdi, bağlama tutmadı) nginx'in IP başına sınırı kullanıcıları
    ayırmamıştır → `FAIL` (eksik kayıt olsa bile uyuşmazlık hükmü belirler). Hepsi aynıysa `PASS`.
    """
    name = "nginx_remote_addr_matches_source"
    if nginx is None:
        return missing(name, "nginx/access_k4.jsonl veya nginx/access.log")
    with_rid = [r for r in recs if r.get("request_id")]
    if not with_rid:
        return check(name, INCONCLUSIVE, "request_id taşıyan S3 istemci kaydı yok")
    rows = {n["request_id"]: n for n in nginx if n.get("request_id")}
    no_source, unmatched, no_addr, mismatched = [], [], [], []
    nginx_addr_by_user: Dict[str, set] = {}
    for r in with_rid:
        src = r.get("source_address")
        row = rows.get(r["request_id"])
        if not isinstance(src, str) or not src:
            no_source.append(r.get("seq"))
        elif row is None:
            unmatched.append(r.get("seq"))
        elif not isinstance(row.get("remote_addr"), str) or not row.get("remote_addr"):
            no_addr.append(r.get("seq"))
        elif row["remote_addr"] != src:
            mismatched.append({"seq": r.get("seq"), "source_address": src, "remote_addr": row["remote_addr"]})
        else:
            nginx_addr_by_user.setdefault(str(r.get("user")), set()).add(row["remote_addr"])
    detail: Dict[str, Any] = {"checked": len(with_rid),
                              "distinct_nginx_addresses": len(set().union(*nginx_addr_by_user.values()))
                              if nginx_addr_by_user else 0}
    for key, value in (("source_address_missing_seq", no_source), ("not_in_nginx_seq", unmatched),
                       ("nginx_remote_addr_missing_seq", no_addr), ("mismatched", mismatched)):
        if value:
            detail[key] = value
    if mismatched:
        return check(name, FAIL, detail)
    if no_source or unmatched or no_addr:
        return check(name, INCONCLUSIVE, detail)
    return check(name, PASS, detail)


def eval_s3(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S3", samples, events, th)
    users = {r.get("user") for r in recs}
    exp = th.get("s3_expected_users")
    out.append(missing("user_count", "eşik s3_expected_users") if exp is None
               else check("user_count", PASS if len(users) >= exp else INCONCLUSIVE, len(users)))
    out.append(s3_source_address_check(recs))
    out.append(s3_nginx_address_check(recs, nginx))
    if nginx is None:
        out.append(missing("nginx_429", "nginx/access_k4.jsonl veya nginx/access.log"))
    else:
        rows = nginx_rows_for_scenario(nginx, recs, "S3")
        if not rows:
            out.append(missing("nginx_429", "S3 nginx satırı"))
        else:
            n429 = sum(1 for n in rows if str(n.get("status")) == "429" and str(n.get("upstream_status", "")) in ("", "-"))
            out.append(check("nginx_429", PASS if n429 == 0 else FAIL, n429))
    return out


def eval_s4(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S4", samples, events, th)
    codes = th.get("s4_reject_statuses")
    for label in ("cross_cookie", "cross_approval"):
        group = by_label(recs, label)
        if codes is None:
            out.append(missing(label, "eşik s4_reject_statuses (K2)"))
        else:
            out.append(all_expected(label, group, lambda r: r.get("http_status") in codes, label))
    return out


def eval_s5(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S5", samples, events, th)
    busy = set(th.get("s5_import_busy_codes") or [])
    out.append(all_expected("imports", by_label(recs, "import"),
                            lambda r: r.get("http_status") == 200 or r.get("error_code") in busy, "içe aktarma"))
    out.append(all_expected("solves", [r for r in recs if is_solve(r)], ok_valid, "eşzamanlı çözüm"))
    m = th.get("max_active")
    ss = scenario_samples(samples, "S5")
    if m is None:
        out.append(missing("child_ceiling", "eşik max_active (K1)"))
    elif not ss:
        out.append(missing("child_ceiling", "worker_count örnekleri"))
    else:
        for inst, group in sample_groups(ss, th).items():  # sınır örnek başınadır (K1, #396)
            if not group or any(s.get("worker_count") is None for s in group):
                out.append(missing(iname("child_ceiling", inst), f"worker_count örnekleri{_who(inst)}"))
                continue
            peak = max(s["worker_count"] for s in group)
            out.append(check(iname("child_ceiling", inst), PASS if peak <= m + 2 else FAIL, {"peak": peak, "limit": m + 2}))
    return out


def eval_s6(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S6", samples, events, th)
    t = th.get("solver_timeout_s")
    grace = th.get("s6_grace_s")
    group = by_label(recs, "timeout_solve")
    if t is None or grace is None:
        out.append(missing("timeout_504", "eşik solver_timeout_s (K1)"))
    else:
        out.append(all_expected("timeout_504", group, lambda r: r.get("http_status") == 504 and r.get("latency_ms", math.inf) <= (t + grace) * 1000.0, "zaman aşımı"))
    out.append(all_expected("after_200", by_label(recs, "after"), lambda r: r.get("http_status") == 200, "sonraki istek"))
    return out


def eval_s7(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S7", samples, events, th)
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
    groups = sample_groups(ss, th) if ss else {}
    if not ss or not groups or any(not g or any(s.get(k) is None for s in g for k in ("oom_kill", "main_pid", "nrestarts"))
                                   for g in groups.values()):
        out.append(missing("s7b_cgroup_oom", "S7(b) örnekleri (her örnek için)"))
    else:
        # Düşük MemoryMax drop-in yalnız hedef örnekte olur: oom_kill en az bir örnekte artar; hiçbir
        # örnekte ana süreç veya NRestarts değişmez.
        oom_up = [i for i, g in groups.items() if max(s["oom_kill"] for s in g) > min(s["oom_kill"] for s in g)]
        stable = all(len({s["main_pid"] for s in g}) == 1 and len({s["nrestarts"] for s in g}) == 1 for g in groups.values())
        ok = bool(oom_up) and stable
        out.append(check("s7b_cgroup_oom", PASS if ok else FAIL,
                         {"oom_kill_increased_in": oom_up, "main_and_nrestarts_stable_everywhere": stable}))
    out.append(all_expected("s7b_survivor", by_label(recs, "survivor"), lambda r: r.get("http_status") == 200, "diğer oturum"))
    return out


def eval_s8(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S8", samples, events, th)
    out.append(all_expected("abort", by_label(recs, "abort"), lambda r: r.get("client_error") == "ABORTED_BY_CLIENT", "istemci kesmesi"))
    out.append(all_expected("after_200", by_label(recs, "after"), lambda r: r.get("http_status") == 200, "sonraki istek"))
    return out


def eval_s9(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S9", samples, events, th)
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


def eval_s10(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S10", samples, events, th)
    rto = th.get("s10_rto_s")
    fault = fact(events, "S10", "fault_injected_epoch")
    # D7: RTO ölçütü, arızadan sonra gönderilen YENİ bir çözüm isteğinin başarılı (200 VALID) tamamlanmasıdır;
    # `/health` nginx'te sağlam örnekten hemen yanıtlanabileceği için ölçüt değildir. Başarı anı = isteğin bitişi.
    solves = sorted(by_label(recs, "recovery_solve"), key=lambda r: r.get("t_start_epoch", 0))
    effect = s10_fault_effect_check(samples, events, fault)
    out.append(effect)
    if rto is None:
        out.append(missing("rto", "eşik s10_rto_s (HA kararı)"))
    elif fault is None or not solves:
        out.append(missing("rto", "arıza anı veya recovery_solve kayıtları"))
    else:
        done = [r["t_start_epoch"] + r.get("latency_ms", 0.0) / 1000.0 for r in solves
                if r.get("t_start_epoch", 0) > fault and ok_valid(r)]
        recovery = (min(done) - fault) if done else None
        rto_check = (check("rto", FAIL, "arızadan sonra başarılı çözüm yok") if recovery is None
                     else threshold_le("rto", recovery, rto, "RTO", strict=False))
        if effect["verdict"] != PASS:
            # Arıza uygulanmadıysa ölçülen süre bir geçiş süresi değildir: hüküm verilmez (FAIL da PASS da değil).
            rto_check = check("rto", INCONCLUSIVE, {"reason": "arıza kanıtlanmadı (fault_effect)",
                                                    "measured": rto_check["detail"]})
        out.append(rto_check)
    lost = fact(events, "S10", "lost_sessions")
    lost_max = th.get("s10_expected_lost_sessions_max")
    out.append(threshold_le("lost_sessions", lost, lost_max, "kaybolan oturum", strict=False))
    alarm = fact(events, "S10", "alarm_fired")
    out.append(missing("alarm", "operatör olgusu alarm_fired") if alarm is None else check("alarm", PASS if alarm is True else FAIL, alarm))
    out.append(all_expected("other_instance", by_label(recs, "other_instance"), lambda r: r.get("http_status") == 200, "diğer örnek"))
    return out


def s10_fault_effect_check(samples: Optional[List[Dict[str, Any]]], events: Optional[List[Dict[str, Any]]],
                           fault: Optional[float]) -> Dict[str, Any]:
    """S10 arızasının gerçekten uygulandığını sunucu örneklerinden doğrular (`fault_effect`).

    Operatör olgusu `fault_instance` öldürülen örneği (ör. "a") adlandırır. O örneğin `server/cgroup.jsonl`
    kayıtlarında (anlık görüntü ve örnek) arıza anına kadarki son `main_pid`/`nrestarts` taban alınır; arıza
    anından sonra `nrestarts` artışı veya boş olmayan farklı bir `main_pid` görülürse `PASS`. Olgu, örnek veya
    taban eksikse ya da değişim görülmezse `INCONCLUSIVE`: etkisiz bir arıza komutu RTO `PASS` üretemez.
    """
    name = "fault_effect"
    inst = fact(events, "S10", "fault_instance")
    if fault is None:
        return missing(name, "operatör olgusu fault_injected_epoch")
    if inst is None:
        return missing(name, "operatör olgusu fault_instance (öldürülen örnek)")
    if samples is None:
        return missing(name, "server/cgroup.jsonl")
    rows = sorted((s for s in samples if s.get("scenario") == "S10" and s.get("instance") == inst
                   and isinstance(s.get("t_epoch"), (int, float))), key=lambda s: s["t_epoch"])
    before = [s for s in rows if s["t_epoch"] <= fault]
    after = [s for s in rows if s["t_epoch"] > fault]
    base_pid = next((s["main_pid"] for s in reversed(before) if s.get("main_pid") is not None), None)
    base_nr = next((s["nrestarts"] for s in reversed(before) if s.get("nrestarts") is not None), None)
    if (base_pid is None and base_nr is None) or not after:
        return missing(name, f"arıza öncesi taban (main_pid/nrestarts) ve arıza sonrası örnekler, örnek {inst}")
    for s in after:
        pid, nr = s.get("main_pid"), s.get("nrestarts")
        restarted = base_nr is not None and nr is not None and nr > base_nr
        replaced = base_pid is not None and pid is not None and pid != base_pid
        if restarted or replaced:
            return check(name, PASS, {"instance": inst, "base_main_pid": base_pid, "base_nrestarts": base_nr,
                                      "t_epoch": s["t_epoch"], "main_pid": pid, "nrestarts": nr})
    return check(name, INCONCLUSIVE, {"reason": "arıza sonrası nrestarts artışı veya main_pid değişimi yok",
                                      "instance": inst, "base_main_pid": base_pid, "base_nrestarts": base_nr,
                                      "n_after": len(after)})


def eval_s11(recs, samples, events, nginx, th, ctx=None):
    out = common_checks("S11", samples, events, th)
    out.append(health_p95_check([r for r in recs if r.get("phase") == "llm_load"], th))
    outage = [r for r in recs if r.get("phase") == "provider_outage"]
    out.append(all_expected("provider_failure_502", by_label(outage, "interpret"),
                            lambda r: r.get("http_status") == 502 and r.get("error_code") == "PROVIDER_FAILURE", "sağlayıcı kesintisi"))
    out.append(all_expected("outage_solves", [r for r in outage if is_solve(r)], ok_valid, "kesinti sırasında çözüm"))
    out.extend(s11_consent_checks(by_label(recs, "interpret")))
    cap = th.get("s11_llm_cap_reject_status")
    cap_code = th.get("s11_llm_cap_reject_error_code")  # isteğe bağlı (K3/#398: 503 LLM_BUSY); null = yalnız durum kodu
    caps = by_label([r for r in recs if r.get("phase") == "llm_cap"], "interpret")
    if cap is None:
        out.append(missing("llm_cap", "eşik s11_llm_cap_reject_status (K1)"))
    elif not caps:
        out.append(missing("llm_cap", "LLM tavanı istekleri"))
    else:
        def rejected(r: Dict[str, Any]) -> bool:
            return r.get("http_status") == cap and (cap_code is None or r.get("error_code") == cap_code)

        n = sum(1 for r in caps if rejected(r))
        bad = [r.get("seq") for r in caps if r.get("http_status") != 200 and not rejected(r)]
        out.append(check("llm_cap", PASS if n > 0 and not bad else FAIL, {"rejected": n, "unexpected_seq": bad}))
    return out


def s11_consent_checks(interprets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """K2 (#395) veri onayı: her `/v1/interpret` isteği onayı açıkça bildirir; onaysız istekte veri sağlayıcıya gitmez.

    - `llm_consent_declared`: kayıtlarda `llm_data_consent` bool değilse (plan bildirmedi) `INCONCLUSIVE`.
    - `llm_consent_no_leak`: 200 yanıtta `data_sent_to_provider` yoksa `INCONCLUSIVE`; onay `false` iken
      `true` ise `FAIL` (gizlilik ihlali). Onay `true` iken `false` (gövdede veri yoktu) kabul edilir.
    """
    if not interprets:
        return [missing("llm_consent_declared", "interpret kayıtları")]
    undeclared = [r.get("seq") for r in interprets if type(r.get("llm_data_consent")) is not bool]
    out = [check("llm_consent_declared", INCONCLUSIVE if undeclared else PASS,
                 {"undeclared_seq": undeclared} if undeclared else {"n": len(interprets)})]
    ok200 = [r for r in interprets if r.get("http_status") == 200]
    if not ok200:
        out.append(missing("llm_consent_no_leak", "200 yanıtlı interpret kaydı (data_sent_to_provider)"))
        return out
    unknown = [r.get("seq") for r in ok200 if type(r.get("data_sent_to_provider")) is not bool]
    leaked = [r.get("seq") for r in ok200
              if r.get("llm_data_consent") is not True and r.get("data_sent_to_provider") is True]
    if leaked:
        out.append(check("llm_consent_no_leak", FAIL, {"leaked_seq": leaked}))
    elif unknown:
        out.append(check("llm_consent_no_leak", INCONCLUSIVE, {"no_data_sent_field_seq": unknown}))
    else:
        out.append(check("llm_consent_no_leak", PASS, {"n_200": len(ok200)}))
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


def correlate(client: Optional[List[Dict[str, Any]]], nginx: Optional[List[Dict[str, Any]]],
              app_events: Optional[Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """İstemci kaydı ↔ nginx satırı ↔ uygulama olayı eşleşmesi (`request_id`). Betimleyicidir; tek başına hüküm vermez.

    Yalnız çözüm yolundaki istekler uygulama olayı üretir (K3); bu yüzden uygulama eşleşmesi çözüm
    kayıtları üzerinden sayılır. nginx'in kendi ürettiği yanıtlar (429/504) `X-Request-ID` taşımaz.
    """
    recs = client or []
    with_rid = [r for r in recs if r.get("request_id")]
    nginx_rids = {n.get("request_id") for n in (nginx or []) if n.get("request_id")}
    index = index_app_solves(app_events)
    solves = [r for r in recs if is_solve(r)]
    out: Dict[str, Any] = {
        "client_records": len(recs), "client_with_request_id": len(with_rid),
        "nginx_rows": None if nginx is None else len(nginx),
        "client_matched_in_nginx": None if nginx is None else sum(1 for r in with_rid if r["request_id"] in nginx_rids),
        "app_events_by_instance": None if app_events is None else {i: len(b["events"]) for i, b in sorted(app_events.items())},
        "app_skipped_lines": None if app_events is None else {i: b["skipped_lines"] for i, b in sorted(app_events.items())},
        "solve_records": len(solves),
        "solve_matched_in_app_events": None,
        "solve_status_mismatch_seq": None,
        "solve_by_instance": None,
    }
    if index is not None:
        matched = [(r, index.get(r.get("request_id"))) for r in solves]
        hits = [(r, e) for r, e in matched if e is not None and not e.get("duplicate")]
        out["solve_matched_in_app_events"] = len(hits)
        out["solve_status_mismatch_seq"] = [r.get("seq") for r, e in hits if e.get("status") != r.get("http_status")]
        by_inst: Dict[str, int] = {}
        for _r, e in hits:
            by_inst[e["instance"]] = by_inst.get(e["instance"], 0) + 1
        out["solve_by_instance"] = dict(sorted(by_inst.items()))
    return out


def analyze(client: Optional[List[Dict[str, Any]]], samples: Optional[List[Dict[str, Any]]],
            events: Optional[List[Dict[str, Any]]], nginx: Optional[List[Dict[str, Any]]],
            thresholds: Dict[str, Any], app_events: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    if thresholds.get("schema") != THRESHOLDS_SCHEMA:
        raise ValueError(f"eşik şeması {THRESHOLDS_SCHEMA} olmalı")
    ctx = {"app_solves": index_app_solves(app_events)}
    out_of_scope = thresholds.get("out_of_scope_scenarios") or {}
    if not isinstance(out_of_scope, dict) or not set(out_of_scope) <= set(SCENARIOS) - {"S0"}:
        raise ValueError("out_of_scope_scenarios S1–S11 anahtarlı bir nesne olmalı")
    scenarios: Dict[str, Any] = {}
    s0_pass = False
    for sc in SCENARIOS:
        recs = [r for r in (client or []) if r.get("scenario") == sc]
        if sc in out_of_scope:
            scenarios[sc] = {"verdict": OUT_OF_SCOPE, "reason": str(out_of_scope[sc]), "records": len(recs), "checks": []}
            continue
        if sc != "S0" and not s0_pass:
            scenarios[sc] = {"verdict": NOT_RUN, "reason": "S0 PASS değil", "records": len(recs), "checks": []}
            continue
        if not recs:
            scenarios[sc] = {"verdict": NOT_RUN, "reason": "istemci kaydı yok", "records": 0, "checks": []}
            continue
        checks = EVALUATORS[sc](recs, samples, events, nginx, thresholds, ctx)
        verdict = fold(checks)
        scenarios[sc] = {"verdict": verdict, "records": len(recs), "checks": checks}
        if sc == "S0":
            s0_pass = verdict == PASS
    verdicts = [v["verdict"] for v in scenarios.values() if v["verdict"] != OUT_OF_SCOPE]
    if all(v == PASS for v in verdicts):
        overall = PASS
    elif FAIL in verdicts:
        overall = "REWORK"
    else:
        overall = INCONCLUSIVE
    return {"schema": VERDICT_SCHEMA, "overall": overall, "scenarios": scenarios,
            "thresholds_status": thresholds.get("status"), "correlation": correlate(client, nginx, app_events)}


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="QIT K4 hüküm analizi (#372); fail-closed.")
    p.add_argument("--run-dir", type=Path, required=True)
    p.add_argument("--thresholds", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, default=None, help="Varsayılan <run-dir>/derived; var olan dosya ezilmez")
    args = p.parse_args(argv)
    try:
        thresholds = json.loads(args.thresholds.read_text(encoding="utf-8"))
        rd = args.run_dir
        json_input = rd / "nginx" / "access_k4.jsonl"
        text_input = rd / "nginx" / "access.log"
        if json_input.is_file() and text_input.is_file():
            raise ValueError("nginx/access_k4.jsonl ve nginx/access.log birlikte var; tek kaynak kullanılır")
        inputs = {
            "client": rd / "client" / "requests.jsonl",
            "samples": rd / "server" / "cgroup.jsonl",
            "events": rd / "operator" / "events.jsonl",
            "nginx": json_input if json_input.is_file() or not text_input.is_file() else text_input,
        }
        loaded = {k: read_jsonl(v) for k, v in inputs.items() if k != "nginx"}
        loaded["nginx"] = parse_nginx_text(text_input) if inputs["nginx"] == text_input else read_jsonl(json_input)
        app_events = read_app_events(rd / "server")
        result = analyze(loaded["client"], loaded["samples"], loaded["events"], loaded["nginx"], thresholds, app_events)
    except (OSError, ValueError) as exc:
        print(f"analiz durdu (fail-closed): {exc}", file=sys.stderr)
        return 2
    result["inputs_sha256"] = {k: (sha256_file(v) if v.is_file() else None) for k, v in inputs.items()}
    result["inputs_sha256"]["app_events"] = {
        i: sha256_file(args.run_dir / "server" / f"app_events_{i}.jsonl") for i in sorted(app_events or {})}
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
