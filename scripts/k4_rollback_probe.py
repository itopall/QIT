"""QIT #372 (K4) — rollback provası yoklayıcısı ve zaman çizelgesi (yalnız stdlib).

Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md (DRAFT — NOT SEALED), §13 ve §6.

Üç alt komut; hepsi `--dry-run` destekler (ağ açmaz, dosya yazmaz):

- `probe`     : `/ready` adresini sabit aralıkla (varsayılan 1 s) yoklar; her yoklamayı
                `<out-dir>/poll.jsonl` dosyasına tek JSONL satırı yazar. Gerçek koşu, `run_k4_load.py` ile
                aynı kapılara bağlıdır: `--authorize-run --confirm-real-run`,
                `QIT_ALLOW_K4_ROLLBACK=EXPLICIT_HUMAN_OPERATOR_AUTHORIZED`, `https://` ve kimlik bilgisi
                (0600/0400 dosya veya `QIT_K4_CREDENTIALS`). Yalnız GET gönderir; yanıt gövdesinden yalnız
                `status` ve `saturated` alanları kayda geçer.
- `mark`      : operatörün karar anını ve adım zaman damgalarını `<out-dir>/marks.jsonl` dosyasına ekler.
                Adım adları SERBESTTİR (K3 rollback prosedürü adlarını koyar); betik adları bilmez.
                Ağ gerekmez; kapı yoktur (yerel dosya ekleme).
- `summarize` : `poll.jsonl` + `marks.jsonl` → `<out-dir>/timeline.json`: karar anı, adım süreleri, kesinti
                pencereleri, karardan kalıcı `/ready` 200'e süre ve eşik hükümleri. Eşikler
                `--thresholds` dosyasından (`rollback_recovery_s_max`, `rollback_outage_s_max`) okunur;
                boş (`null`) eşik veya eksik ölçüm `INCONCLUSIVE` olur, asla `PASS` değildir.
                Var olan `timeline.json` ezilmez.

Ölçüm kuralları (fail-closed):
- Yoklayıcı kesintisi: ardışık iki yoklama arası `gap-factor × interval`'den uzunsa aralık `unobserved`
  sayılır; süreklilik denetimi `INCONCLUSIVE` olur (aralıkta ne olduğu bilinmez).
- Kesinti süresi üst sınırla ölçülür: son 200 yoklamasından sonraki ilk 200 yoklamasına kadar.
- "Hazır" = HTTP 200 (`degraded` de 200'dür ve ayrıca raporlanır); 503 `not_ready`, hata ve zaman aşımı hazır değildir.
- Karardan sonra hiç 200 yoksa: gözlem süresi eşiği aştıysa `FAIL`, aşmadıysa `INCONCLUSIVE`.

Kapsam dışı (ayrı kayıt): `RELEASE`/`pip freeze` SHA eşitliği, nginx reload hata sayısı, duman çözümü ve
alarm olguları; bunlar operatör olgusu/komut kaydıdır (`commands.log`) ve bu betik onları ölçmez.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

try:  # `import scripts.k4_rollback_probe` (depo kökü yolda): tek modül kimliği, aynı istisna sınıfları
    from scripts import run_k4_load as rk
except ImportError:  # `python3 -I scripts/k4_rollback_probe.py`: -I betik dizinini yola koymaz
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run_k4_load as rk  # type: ignore[no-redef]

POLL_SCHEMA = "qit.k4.rollback_poll.v1"
MARK_SCHEMA = "qit.k4.rollback_mark.v1"
TIMELINE_SCHEMA = "qit.k4.rollback_timeline.v1"
REAL_RUN_ENV_KEY = "QIT_ALLOW_K4_ROLLBACK"
REAL_RUN_ENV_VALUE = "EXPLICIT_HUMAN_OPERATOR_AUTHORIZED"
MARK_KINDS = ("decision", "step_start", "step_end", "note")
NAME_ALLOWED = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-.:")
PASS, FAIL, INCONCLUSIVE = "PASS", "FAIL", "INCONCLUSIVE"
READY_STATES = ("ready", "degraded", "not_ready")


class ProbeError(RuntimeError):
    """Kapı reddi veya geçersiz girdi (çıkış kodu 2)."""


# ---------------------------------------------------------------------------------------
# Yoklama
# ---------------------------------------------------------------------------------------

def _body_fields(body: bytes) -> Tuple[Optional[str], Optional[bool]]:
    """Kimliksiz `/ready` gövdesinden yalnız `status` ve `saturated` (K3 beyaz liste); gerisi atılır."""
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return None, None
    if not isinstance(data, dict):
        return None, None
    status = data.get("status") if data.get("status") in READY_STATES else None
    saturated = data.get("saturated") if type(data.get("saturated")) is bool else None
    return status, saturated


def poll_once(transport: rk.Transport, url: str, headers: Dict[str, str], timeout_s: float,
              *, seq: int, clock: Callable[[], float], now: Callable[[], float]) -> Dict[str, Any]:
    t_epoch = now()
    start = clock()
    status: Optional[int] = None
    ready_status: Optional[str] = None
    saturated: Optional[bool] = None
    request_id: Optional[str] = None
    client_error: Optional[str] = None
    try:
        status, resp_headers, body = transport("GET", url, headers, None, timeout_s)
        ready_status, saturated = _body_fields(body)
        request_id = rk.response_request_id(resp_headers)
    except rk.ClientAbort:
        client_error = "CLIENT_TIMEOUT"
    except Exception as exc:  # ağ hatası kayda geçer, yoklama sürer
        client_error = exc.__class__.__name__
    return {
        "schema": POLL_SCHEMA, "seq": seq, "t_epoch": t_epoch,
        "latency_ms": round((clock() - start) * 1000.0, 3),
        "http_status": status, "ready_status": ready_status, "saturated": saturated,
        "request_id": request_id, "client_error": client_error,
        "up": status == 200,
    }


def run_probe(transport: rk.Transport, url: str, headers: Dict[str, str], *, out_path: Path,
              interval_s: float, duration_s: float, timeout_s: float,
              stop_file: Optional[Path] = None,
              clock: Callable[[], float] = time.monotonic, now: Callable[[], float] = time.time,
              sleep: Callable[[float], None] = time.sleep) -> int:
    """Sabit aralıklı yoklama. Gecikmeyi aralıktan düşer (kayma birikmez). Yazılan yoklama sayısını döner."""
    writer = rk.JsonlWriter(out_path)
    t0 = clock()
    seq = 0
    try:
        while True:
            tick = clock()
            seq += 1
            writer.write(poll_once(transport, url, headers, timeout_s, seq=seq, clock=clock, now=now))
            if clock() - t0 >= duration_s or (stop_file is not None and stop_file.exists()):
                break
            remaining = interval_s - (clock() - tick)
            if remaining > 0:
                sleep(remaining)
    finally:
        writer.close()
    return writer.count


# ---------------------------------------------------------------------------------------
# Karar ve adım işaretleri
# ---------------------------------------------------------------------------------------

def check_name(name: str) -> str:
    if not name or len(name) > 64 or any(c not in NAME_ALLOWED for c in name):
        raise ProbeError("ad 1–64 karakter olmalı; yalnız harf, rakam ve _ - . : kullanılır")
    return name


def make_mark(kind: str, name: Optional[str], *, now: Callable[[], float] = time.time) -> Dict[str, Any]:
    if kind not in MARK_KINDS:
        raise ProbeError(f"kind {MARK_KINDS} içinden olmalı")
    if kind in ("step_start", "step_end"):
        if name is None:
            raise ProbeError(f"{kind} için --name zorunlu")
        check_name(name)
    elif name is not None:
        check_name(name)
    t = now()
    return {"schema": MARK_SCHEMA, "kind": kind, "name": name, "t_epoch": t,
            "t_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))}


# ---------------------------------------------------------------------------------------
# Özet (zaman çizelgesi)
# ---------------------------------------------------------------------------------------

def read_jsonl(path: Path) -> Optional[List[Dict[str, Any]]]:
    if not path.is_file():
        return None
    out: List[Dict[str, Any]] = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                raise ProbeError(f"{path.name}:{n} geçersiz JSON") from None
            if not isinstance(rec, dict):
                raise ProbeError(f"{path.name}:{n} nesne değil")
            out.append(rec)
    return out


def _chk(name: str, verdict: str, detail: Any = None) -> Dict[str, Any]:
    return {"check": name, "verdict": verdict, "detail": detail}


def _steps(marks: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """`step_start`/`step_end` çiftlerini adlarına göre eşler; eşleşmeyenler `problems` listesine girer."""
    open_: Dict[str, float] = {}
    steps: List[Dict[str, Any]] = []
    problems: List[str] = []
    for m in sorted((m for m in marks if m.get("kind") in ("step_start", "step_end")), key=lambda m: m["t_epoch"]):
        name = str(m.get("name") or "")
        if m["kind"] == "step_start":
            if name in open_:
                problems.append(f"{name}: ikinci step_start")
            open_[name] = m["t_epoch"]
        elif name not in open_:
            problems.append(f"{name}: step_start olmadan step_end")
        else:
            start = open_.pop(name)
            steps.append({"name": name, "start_epoch": start, "end_epoch": m["t_epoch"],
                          "duration_s": round(m["t_epoch"] - start, 3)})
    problems += [f"{n}: step_end yok" for n in sorted(open_)]
    return steps, problems


def summarize(polls: Optional[List[Dict[str, Any]]], marks: Optional[List[Dict[str, Any]]],
              thresholds: Dict[str, Any], *, interval_s: float = 1.0, gap_factor: float = 3.0,
              expected_steps: Optional[List[str]] = None) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    polls = sorted(polls or [], key=lambda p: p["t_epoch"])
    marks = marks or []
    steps, problems = _steps(marks)
    decisions = [m for m in marks if m.get("kind") == "decision"]
    decision = decisions[0]["t_epoch"] if len(decisions) == 1 else None
    out: Dict[str, Any] = {
        "schema": TIMELINE_SCHEMA, "interval_s": interval_s, "gap_factor": gap_factor,
        "poll_count": len(polls), "decision_epoch": decision, "steps": steps,
        "step_problems": problems, "outages": [], "unobserved_gaps": [],
    }

    # --- süreklilik ve kesintiler ---
    gaps = [{"from_epoch": a["t_epoch"], "to_epoch": b["t_epoch"], "gap_s": round(b["t_epoch"] - a["t_epoch"], 3)}
            for a, b in zip(polls, polls[1:]) if b["t_epoch"] - a["t_epoch"] > gap_factor * interval_s]
    out["unobserved_gaps"] = gaps
    if not polls:
        checks.append(_chk("poll_continuity", INCONCLUSIVE, "poll.jsonl boş veya yok"))
    else:
        checks.append(_chk("poll_continuity", INCONCLUSIVE if gaps else PASS, {"gaps": len(gaps)}))

    outages: List[Dict[str, Any]] = []
    last_up: Optional[float] = None
    first_down: Optional[float] = None
    for p in polls:
        if p.get("up"):
            if first_down is not None:
                # Üst sınır: son 200 yoklamasından bu 200 yoklamasına kadar (arada ne olduğu bilinmez).
                bound_start = last_up if last_up is not None else first_down
                outages.append({"first_down_epoch": first_down, "recovered_epoch": p["t_epoch"],
                                "observed_s": round(p["t_epoch"] - first_down, 3),
                                "upper_bound_s": round(p["t_epoch"] - bound_start, 3), "recovered": True})
                first_down = None
            last_up = p["t_epoch"]
        elif first_down is None:
            first_down = p["t_epoch"]
    if first_down is not None:
        end = polls[-1]["t_epoch"]
        bound_start = last_up if last_up is not None else first_down
        outages.append({"first_down_epoch": first_down, "recovered_epoch": None,
                        "observed_s": round(end - first_down, 3), "upper_bound_s": round(end - bound_start, 3),
                        "recovered": False})
    out["outages"] = outages
    out["degraded_polls"] = sum(1 for p in polls if p.get("ready_status") == "degraded")

    # --- eşik: en uzun kesinti ---
    limit_out = thresholds.get("rollback_outage_s_max")
    if not polls:
        checks.append(_chk("outage_s", INCONCLUSIVE, "yoklama yok"))
    elif limit_out is None:
        checks.append(_chk("outage_s", INCONCLUSIVE, "eşik rollback_outage_s_max boş"))
    else:
        worst = max((o["upper_bound_s"] for o in outages), default=0.0)
        checks.append(_chk("outage_s", PASS if worst <= limit_out else FAIL,
                           {"worst_upper_bound_s": worst, "limit": limit_out, "outages": len(outages)}))

    # --- eşik: karardan kalıcı /ready 200'e süre ---
    limit_rec = thresholds.get("rollback_recovery_s_max")
    if len(decisions) != 1:
        checks.append(_chk("recovery_from_decision_s", INCONCLUSIVE,
                           "tam bir decision işareti gerekir" + f" (bulunan {len(decisions)})"))
    elif not polls:
        checks.append(_chk("recovery_from_decision_s", INCONCLUSIVE, "yoklama yok"))
    elif limit_rec is None:
        checks.append(_chk("recovery_from_decision_s", INCONCLUSIVE, "eşik rollback_recovery_s_max boş"))
    else:
        after = [p for p in polls if p["t_epoch"] >= decision]
        last_down = max((p["t_epoch"] for p in after if not p.get("up")), default=None)
        if not after or polls[-1]["t_epoch"] < decision:
            checks.append(_chk("recovery_from_decision_s", INCONCLUSIVE, "karardan sonra yoklama yok"))
        elif not polls[-1].get("up"):
            observed = polls[-1]["t_epoch"] - decision
            checks.append(_chk("recovery_from_decision_s", FAIL if observed >= limit_rec else INCONCLUSIVE,
                               {"recovered": False, "observed_since_decision_s": round(observed, 3), "limit": limit_rec}))
        else:
            # Kalıcı dönüş: son 200 olmayan yoklamadan sonraki ilk 200 yoklaması (hiç düşüş yoksa karar anı).
            stable = min((p["t_epoch"] for p in after if p.get("up") and (last_down is None or p["t_epoch"] > last_down)))
            recovery = max(0.0, stable - decision)
            checks.append(_chk("recovery_from_decision_s", PASS if recovery <= limit_rec else FAIL,
                               {"recovery_s": round(recovery, 3), "limit": limit_rec}))

    # --- adımlar ---
    checks.append(_chk("step_pairs", FAIL if problems else PASS, problems or {"steps": len(steps)}))
    if expected_steps is not None:
        got = {s["name"] for s in steps}
        absent = [n for n in expected_steps if n not in got]
        checks.append(_chk("expected_steps", INCONCLUSIVE if absent else PASS, {"absent": absent}))
    out["checks"] = checks
    verdicts = [c["verdict"] for c in checks]
    out["verdict"] = FAIL if FAIL in verdicts else (INCONCLUSIVE if INCONCLUSIVE in verdicts else PASS)
    return out


# ---------------------------------------------------------------------------------------
# Komut satırı
# ---------------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="QIT K4 rollback provası yoklayıcısı (#372). Varsayılan: --dry-run.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("probe", help="/ready yoklaması → poll.jsonl")
    pr.add_argument("--ready-url", required=True, help="https://<sunucu>/ready")
    pr.add_argument("--out-dir", type=Path, required=True)
    pr.add_argument("--interval-s", type=float, default=1.0)
    pr.add_argument("--duration-s", type=float, required=True)
    pr.add_argument("--timeout-s", type=float, default=2.0)
    pr.add_argument("--stop-file", type=Path, default=None, help="Bu dosya oluşunca yoklama biter")
    pr.add_argument("--alias", default=None, help="Kimlik dosyasındaki takma ad (Basic Auth)")
    pr.add_argument("--credentials-file", type=Path, default=None)
    pr.add_argument("--ca-file", default=None)
    pr.add_argument("--dry-run", action="store_true", help="Varsayılan kip; ağ açmaz, dosya yazmaz")
    pr.add_argument("--authorize-run", action="store_true")
    pr.add_argument("--confirm-real-run", action="store_true")

    mk = sub.add_parser("mark", help="karar anı / adım zaman damgası → marks.jsonl")
    mk.add_argument("--out-dir", type=Path, required=True)
    mk.add_argument("kind", choices=MARK_KINDS)
    mk.add_argument("--name", default=None, help="Adım adı (serbest; K3 prosedüründeki ad)")
    mk.add_argument("--dry-run", action="store_true")

    sm = sub.add_parser("summarize", help="poll.jsonl + marks.jsonl → timeline.json")
    sm.add_argument("--out-dir", type=Path, required=True)
    sm.add_argument("--thresholds", type=Path, required=True)
    sm.add_argument("--interval-s", type=float, default=1.0)
    sm.add_argument("--gap-factor", type=float, default=3.0)
    sm.add_argument("--expected-step", action="append", default=None, help="Beklenen adım adı; tekrarlanabilir")
    sm.add_argument("--dry-run", action="store_true")
    return p


def _gate(args: argparse.Namespace, environ: Dict[str, str]) -> None:
    if not (args.authorize_run and args.confirm_real_run):
        raise ProbeError("gerçek yoklama için --authorize-run ve --confirm-real-run gerekir; yalnız --dry-run serbesttir")
    if environ.get(REAL_RUN_ENV_KEY) != REAL_RUN_ENV_VALUE:
        raise ProbeError(f"gerçek yoklama için {REAL_RUN_ENV_KEY}={REAL_RUN_ENV_VALUE} gerekir")
    if not args.ready_url.startswith("https://"):
        raise ProbeError("gerçek yoklama yalnız https:// adresiyle yapılır")


def cmd_probe(args, transport, environ, clock, now, sleep) -> int:
    if args.interval_s <= 0 or args.duration_s <= 0 or args.timeout_s <= 0:
        raise ProbeError("interval-s, duration-s ve timeout-s pozitif olmalı")
    real = args.authorize_run or args.confirm_real_run
    plan = {"mode": "DRY_RUN", "network": "NOT_OPENED", "ready_url_host": urlsplit(args.ready_url).netloc,
            "interval_s": args.interval_s, "duration_s": args.duration_s, "timeout_s": args.timeout_s,
            "out": str(args.out_dir / "poll.jsonl"),
            "planned_polls": int(args.duration_s / args.interval_s) + 1}
    if args.dry_run or not real:
        print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
        return 0
    _gate(args, environ)
    headers = {"Accept": "application/json", "x-qit-tab-id": str(uuid.uuid4())}
    if args.alias or args.credentials_file:
        if not args.alias:
            raise ProbeError("--credentials-file için --alias gerekir")
        creds = rk.load_credentials(args.credentials_file, environ)
        if args.alias not in creds:
            raise ProbeError("takma ad için kimlik bilgisi yok")
        headers["Authorization"] = creds[args.alias].authorization()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / "poll.jsonl"
    if out_path.exists():
        raise ProbeError("poll.jsonl zaten var; kanıt dosyası yeniden kullanılmaz")
    count = run_probe(transport or rk.make_http_transport(args.ca_file), args.ready_url, headers, out_path=out_path,
                      interval_s=args.interval_s, duration_s=args.duration_s, timeout_s=args.timeout_s,
                      stop_file=args.stop_file, clock=clock, now=now, sleep=sleep)
    print(json.dumps({**plan, "mode": "REAL_RUN", "network": "OPENED", "polls": count}, ensure_ascii=False, sort_keys=True))
    return 0


def cmd_mark(args, now) -> int:
    mark = make_mark(args.kind, args.name, now=now)
    if args.dry_run:
        print(json.dumps({"mode": "DRY_RUN", "would_write": mark, "to": str(args.out_dir / "marks.jsonl")},
                         ensure_ascii=False, sort_keys=True))
        return 0
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with open(args.out_dir / "marks.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(mark, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps(mark, ensure_ascii=False, sort_keys=True))
    return 0


def cmd_summarize(args) -> int:
    thresholds = json.loads(args.thresholds.read_text(encoding="utf-8"))
    result = summarize(read_jsonl(args.out_dir / "poll.jsonl"), read_jsonl(args.out_dir / "marks.jsonl"), thresholds,
                       interval_s=args.interval_s, gap_factor=args.gap_factor, expected_steps=args.expected_step)
    target = args.out_dir / "timeline.json"
    if args.dry_run:
        print(json.dumps({"mode": "DRY_RUN", "would_write": str(target), "verdict": result["verdict"]},
                         ensure_ascii=False, sort_keys=True))
        return 0
    try:
        with open(target, "x", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
    except FileExistsError:
        raise ProbeError("timeline.json zaten var; ezilmez") from None
    print(json.dumps({"verdict": result["verdict"], "checks": {c["check"]: c["verdict"] for c in result["checks"]}},
                     ensure_ascii=False, sort_keys=True))
    return 0


def main(argv: Optional[List[str]] = None, *, transport: Optional[rk.Transport] = None,
         environ: Optional[Dict[str, str]] = None, clock: Callable[[], float] = time.monotonic,
         now: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> int:
    args = build_parser().parse_args(argv)
    env = os.environ if environ is None else environ
    try:
        if args.cmd == "probe":
            return cmd_probe(args, transport, env, clock, now, sleep)
        if args.cmd == "mark":
            return cmd_mark(args, now)
        return cmd_summarize(args)
    except (ProbeError, rk.K4GateError) as exc:
        print(f"K4 rollback yoklayıcısı reddetti: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"K4 rollback yoklayıcısı durdu (fail-closed): {exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
