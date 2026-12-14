"""QIT #372 (K4) — sunucu tarafı salt okur örnekleyici (yalnız stdlib).

Protokol: docs/reports/K4_PRODUCTION_READINESS_EVIDENCE_PROTOCOL.md (DRAFT — NOT SEALED).

Okunanlar (hiçbir şey yazılmaz, sıfırlanmaz, sinyal gönderilmez):
- cgroup v2: `memory.current`, `memory.peak`, `memory.max`, `memory.events`, `pids.current`,
  `pids.peak`, `pids.max`, `cgroup.procs` (yol `--cgroup-dir` ile verilir).
- `/proc/<pid>/status` VmRSS/VmHWM ve PPid; `/proc/<pid>/cmdline` (yalnız eşleşme için; kayda
  yazılmaz). `--proc-root` ile değiştirilebilir (testte sahte dizin).
- `systemctl show <unit> -p MainPID,NRestarts,MemoryMax,TasksMax,InvocationID,ActiveEnterTimestamp`.

İki örnekli HA (K1, #396): şablon birim `qit-pilot@<örnek>.service` (örnekler `a`, `b`). Her örneğin
birimi ve cgroup'u AYRI okunur; her satıra `instance` alanı yazılır. `--instance` verilmezse ve
`--unit`/`--cgroup-dir` de verilmezse iki örnek de örneklenir. Eski tek birim kipi (`--unit`,
`--cgroup-dir`) `instance: null` ile korunur. cgroup yolu systemd'nin kaçış kuralını izler:
`system.slice/system-qit\\x2dpilot.slice/qit-pilot@<örnek>.service` (kaynak: PR #396 notu).

Okunamayan her alan `null` yazılır; tahmin edilmez. Analiz (`scripts/analyze_k4.py`) `null`
değeri eksik ölçüm sayar ve ilgili denetimi `INCONCLUSIVE` yapar.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

SAMPLE_SCHEMA = "qit.k4.server_sample.v1"
# Eski tek birim kipi (PR #396 öncesi); yalnız `--unit`/`--cgroup-dir` ile açıkça seçilir.
DEFAULT_UNIT = "qit-pilot.service"
DEFAULT_CGROUP_DIR = "/sys/fs/cgroup/system.slice/qit-pilot.service"
# İki örnekli dağıtım (PR #396): şablon birim ve cgroup düzeni.
DEFAULT_INSTANCES = ("a", "b")
INSTANCE_UNIT_TEMPLATE = "qit-pilot@{instance}.service"
DEFAULT_CGROUP_ROOT = "/sys/fs/cgroup"
INSTANCE_CGROUP_TEMPLATE = "system.slice/system-qit\\x2dpilot.slice/qit-pilot@{instance}.service"
INSTANCE_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,16}")
WORKER_CMDLINE_MARKER = b"qit_solver.http_worker"
SYSTEMCTL_PROPERTIES = ("MainPID", "NRestarts", "MemoryMax", "TasksMax", "InvocationID", "ActiveEnterTimestamp")


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="ascii", errors="replace")
    except OSError:
        return None


def _read_int(path: Path) -> Optional[int]:
    text = _read_text(path)
    if text is None:
        return None
    value = text.strip()
    if value == "max":
        return None  # sınırsız: eşik oranı hesaplanamaz, eksik sayılır
    try:
        return int(value)
    except ValueError:
        return None


def _read_kv(path: Path) -> Optional[Dict[str, int]]:
    text = _read_text(path)
    if text is None:
        return None
    out: Dict[str, int] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            try:
                out[parts[0]] = int(parts[1])
            except ValueError:
                continue
    return out


def read_cgroup(cgroup_dir: Path) -> Dict[str, Any]:
    d = Path(cgroup_dir)
    procs_text = _read_text(d / "cgroup.procs")
    procs: Optional[List[int]] = None
    if procs_text is not None:
        procs = [int(x) for x in procs_text.split() if x.isdigit()]
    return {
        "memory_current": _read_int(d / "memory.current"),
        "memory_peak": _read_int(d / "memory.peak"),
        "memory_max": _read_int(d / "memory.max"),
        "memory_events": _read_kv(d / "memory.events"),
        "pids_current": _read_int(d / "pids.current"),
        "pids_peak": _read_int(d / "pids.peak"),
        "pids_max": _read_int(d / "pids.max"),
        "cgroup_procs": procs,
    }


def read_proc_status(proc_root: Path, pid: int) -> Dict[str, Optional[int]]:
    out: Dict[str, Optional[int]] = {"vmrss_kib": None, "vmhwm_kib": None, "ppid": None}
    text = _read_text(Path(proc_root) / str(pid) / "status")
    if text is None:
        return out
    keys = {"VmRSS:": "vmrss_kib", "VmHWM:": "vmhwm_kib", "PPid:": "ppid"}
    for line in text.splitlines():
        for prefix, key in keys.items():
            if line.startswith(prefix):
                try:
                    out[key] = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
    return out


def find_workers(proc_root: Path, parent_pid: Optional[int],
                 only_pids: Optional[set] = None) -> List[Dict[str, Any]]:
    """Örneğin `qit_solver.http_worker` çocuklarını bulur (alt sınır VmHWM; birincil kanal K1).

    `only_pids` (örneğin `cgroup.procs` üyeleri) verilirse yalnız onlar taranır: iki örnekte öbür örneğin
    çocukları bu örneğin yetimi sayılmaz. Verilmezse (eski tek birim kipi, cgroup okunamadı) tüm `/proc` taranır.
    """
    if parent_pid is None:
        return []
    root = Path(proc_root)
    workers: List[Dict[str, Any]] = []
    try:
        entries = list(root.iterdir())
    except OSError:
        return []
    for entry in entries:
        if not entry.name.isdigit():
            continue
        if only_pids is not None and int(entry.name) not in only_pids:
            continue
        try:
            cmdline = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if WORKER_CMDLINE_MARKER not in cmdline:
            continue
        st = read_proc_status(root, int(entry.name))
        workers.append({"pid": int(entry.name), "ppid": st["ppid"], "vmhwm_kib": st["vmhwm_kib"],
                        "orphan": st["ppid"] != parent_pid})
    return sorted(workers, key=lambda w: w["pid"])


Runner = Callable[[List[str]], Optional[str]]


def _default_runner(cmd: List[str]) -> Optional[str]:
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout if res.returncode == 0 else None


def read_systemd(unit: str, runner: Runner = _default_runner, systemctl: str = "/usr/bin/systemctl",
                 user_manager: bool = False) -> Dict[str, Any]:
    # `user_manager`: yerel ön prova birimleri `systemd --user` altında çalışır (sudo yok); sunucuda kullanılmaz.
    scope = ["--user"] if user_manager else []
    text = runner([systemctl, *scope, "show", unit, "-p", ",".join(SYSTEMCTL_PROPERTIES)])
    out: Dict[str, Any] = {k: None for k in SYSTEMCTL_PROPERTIES}
    if text is None:
        return out
    for line in text.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key not in out:
            continue
        if key in ("MainPID", "NRestarts"):
            try:
                out[key] = int(value)
            except ValueError:
                out[key] = None
        else:
            out[key] = value
    return out


def take_sample(*, cgroup_dir: Path, proc_root: Path, unit: str, runner: Runner = _default_runner,
                kind: str = "sample", scenario: Optional[str] = None, phase: Optional[str] = None,
                point: Optional[str] = None, now: Callable[[], float] = time.time,
                instance: Optional[str] = None, user_manager: bool = False) -> Dict[str, Any]:
    systemd = read_systemd(unit, runner, user_manager=user_manager)
    cg = read_cgroup(cgroup_dir)
    main_pid = systemd.get("MainPID") or None
    main = read_proc_status(proc_root, main_pid) if main_pid else {"vmrss_kib": None, "vmhwm_kib": None}
    procs = cg["cgroup_procs"]
    # Şablon örnekte (instance verilmiş) cgroup.procs okunamıyorsa çocuk kümesi bilinemez: eksik ölçüm.
    unknown_children = instance is not None and procs is None
    workers = find_workers(proc_root, main_pid, set(procs) if procs is not None else None)
    events = cg["memory_events"]
    return {
        "schema": SAMPLE_SCHEMA,
        "instance": instance,
        "unit": unit,
        "kind": kind,
        "point": point,
        "scenario": scenario,
        "phase": phase,
        "t_epoch": now(),
        **cg,
        "oom_kill": events.get("oom_kill") if isinstance(events, dict) else None,
        "main_pid": main_pid,
        "main_rss_kib": main.get("vmrss_kib"),
        "nrestarts": systemd.get("NRestarts"),
        "invocation_id": systemd.get("InvocationID"),
        "systemd_memory_max": systemd.get("MemoryMax"),
        "systemd_tasks_max": systemd.get("TasksMax"),
        "worker_count": len(workers) if main_pid and not unknown_children else None,
        "orphan_count": sum(1 for w in workers if w["orphan"]) if main_pid and not unknown_children else None,
        "workers": workers,
    }


def resolve_targets(args: argparse.Namespace) -> List[Dict[str, Any]]:
    """Örneklenecek (instance, unit, cgroup_dir) listesi.

    `--instance` verilmişse (veya hiçbir birim seçeneği yoksa) şablon birimler; yoksa eski tek birim.
    İkisini karıştırmak belirsizdir ve reddedilir.
    """
    legacy = args.unit is not None or args.cgroup_dir is not None
    if args.instance and legacy:
        raise ValueError("--instance ile --unit/--cgroup-dir birlikte verilmez")
    if legacy:
        return [{"instance": None, "unit": args.unit or DEFAULT_UNIT,
                 "cgroup_dir": args.cgroup_dir or Path(DEFAULT_CGROUP_DIR)}]
    names = args.instance or list(DEFAULT_INSTANCES)
    if len(set(names)) != len(names):
        raise ValueError("--instance tekrarlanamaz")
    for name in names:
        if INSTANCE_PATTERN.fullmatch(name) is None:
            raise ValueError(f"geçersiz örnek adı: {name!r}")
    root = Path(args.cgroup_root)
    return [{"instance": n, "unit": INSTANCE_UNIT_TEMPLATE.format(instance=n),
             "cgroup_dir": root / INSTANCE_CGROUP_TEMPLATE.format(instance=n)} for n in names]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="QIT K4 sunucu örnekleyicisi (#372); yalnız okur.")
    p.add_argument("--instance", action="append", default=None,
                   help="Şablon birim örneği (qit-pilot@<ad>.service); tekrarlanabilir. Varsayılan: a ve b")
    p.add_argument("--cgroup-root", type=Path, default=Path(DEFAULT_CGROUP_ROOT),
                   help="cgroup v2 bağlama noktası (şablon örnek yolları bunun altındadır)")
    p.add_argument("--cgroup-dir", type=Path, default=None, help="Eski tek birim kipi (--instance ile birlikte verilmez)")
    p.add_argument("--proc-root", type=Path, default=Path("/proc"))
    p.add_argument("--unit", default=None, help="Eski tek birim kipi (--instance ile birlikte verilmez)")
    p.add_argument("--out", type=Path, required=True, help="Ekleme kipinde JSONL (server/cgroup.jsonl)")
    p.add_argument("--scenario", default=None)
    p.add_argument("--phase", default=None)
    p.add_argument("--snapshot", choices=("start", "end"), default=None,
                   help="Tek anlık görüntü (senaryo başı/sonu); verilmezse süreli örnekleme")
    p.add_argument("--user-manager", action="store_true",
                   help="Birimleri `systemctl --user` ile okur (yalnız yerel ön prova; sunucu koşusunda verilmez)")
    p.add_argument("--interval-s", type=float, default=1.0)
    p.add_argument("--duration-s", type=float, default=60.0)
    return p


def main(argv: Optional[List[str]] = None, *, runner: Runner = _default_runner,
         sleep: Callable[[float], None] = time.sleep) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        targets = resolve_targets(args)
    except ValueError as exc:
        parser.error(str(exc))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "a", encoding="utf-8") as fh:
        def emit(rec: Dict[str, Any]) -> None:
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
            fh.flush()

        def common(t: Dict[str, Any]) -> Dict[str, Any]:
            return dict(cgroup_dir=t["cgroup_dir"], proc_root=args.proc_root, unit=t["unit"], runner=runner,
                        scenario=args.scenario, phase=args.phase, instance=t["instance"],
                        user_manager=args.user_manager)

        if args.snapshot:
            for t in targets:
                emit(take_sample(kind="snapshot", point=args.snapshot, **common(t)))
            return 0
        n = max(1, int(args.duration_s / args.interval_s)) if args.interval_s > 0 else 1
        for i in range(n):
            for t in targets:
                emit(take_sample(**common(t)))
            if i + 1 < n:
                sleep(args.interval_s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
