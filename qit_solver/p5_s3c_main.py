"""QIT P5/S3-c: 720 koşuluk ana deney yürütücüsü ve analizi (Issue #166).

S3-b altyapısını (manifest, checkpoint, ``run_one``) DEĞİŞTİRMEDEN kullanır. Üretim çözücüleri, H4.2 ve ``experiments/m3`` değişmez.
Kaynak sınırı/doğrulama hatası (OOM, CRASH, RLIMIT_UNAPPLIED, VALIDATION_MISMATCH, INVALID) → kayıt yazılır, yürütme DURUR (BLOCKED).
Zaman aşımı ve NO_FEASIBLE_SAMPLE meşru çözücü sonucudur: kaydedilir, devam edilir, başarısızlık olarak raporlanır.
"""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from typing import Any, Callable, Dict, List, Optional, Sequence

from qit_solver import p5_s2e_design as d
from qit_solver import p5_s3b_readiness as r

SCHEMA_VERSION = "p5_s3c.v1"
PINNED_MANIFEST_SHA256 = "ae74d83f34ea11b082f1fd0025f758f94a4226d8e0ab5aba77757ab6681d8c9d"
HALT_ERROR_CLASSES = ("OOM", "CRASH", "VALIDATION_MISMATCH", r.CHILD_ERROR_FATAL)


class HaltExperiment(RuntimeError):
    """Kaynak sınırı/doğrulama hatası: deney durdu (BLOCKED)."""


def halt_reason(rec: Dict[str, Any]) -> Optional[str]:
    if rec.get("error_class") in HALT_ERROR_CLASSES:
        return f"{rec['run_key']}: error_class={rec['error_class']} ({rec.get('error_message')})"
    if rec.get("validation_status") == "INVALID":
        return f"{rec['run_key']}: validation_status=INVALID"
    return None


def run_main(rows: Sequence[Dict[str, Any]], store: r.CheckpointStore, order_seed: int, *,
             runner: Callable[..., Dict[str, Any]] = r.run_one, progress: Optional[Callable[[int, int, Dict[str, Any]], None]] = None
             ) -> Dict[str, Any]:
    """Bekleyen koşuları sırayla yürütür; tamamlananları atlar. Halt koşulunda kaydı yazıp HaltExperiment fırlatır."""
    todo = store.pending(r.execution_order(rows, order_seed))
    cache: Dict[str, Any] = {}
    t0, done = time.perf_counter(), 0
    for row in todo:
        rec = runner(row, problem_cache=cache)
        reason = halt_reason(rec)
        if rec.get("error_class") == r.CHILD_ERROR_FATAL:      # RLIMIT uygulanamadı: kayıt yazılmaz
            raise HaltExperiment(reason)
        store.add(row["run_key"], rec)
        done += 1
        if progress:
            progress(done, len(todo), rec)
        if reason:
            raise HaltExperiment(reason)
    return {"executed": done, "elapsed_seconds": round(time.perf_counter() - t0, 3), "remaining": len(store.pending(rows))}


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def per_solver_summary(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Kol × çözücü: başarı (FEASIBLE/OPTIMAL + VALID), süre medyan/IQR/p95, bellek, durum dağılımı, bütçe türü."""
    g: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for x in records:
        g[(x["arm"], x["solver"])].append(x)
    out = []
    for (arm, sv), rs in sorted(g.items()):
        ok = [x for x in rs if x["status"] in d.SUCCESS_STATUSES and x.get("validation_status") == "VALID" and _num(x.get("objective"))]
        out.append({"arm": arm, "solver": sv, "runs": len(rs), "success": len(ok), "success_rate": len(ok) / len(rs),
                    "status": dict(Counter(x["status"] for x in rs)),
                    "failures": dict(Counter(f"{x['status']}|{x['error_class']}|{x.get('error_message')}" for x in rs if x not in ok)),
                    "wall_seconds": d.describe([x["wall_seconds"] for x in rs if _num(x.get("wall_seconds"))]),
                    "vmhwm_mb": d.describe([x["peak_rss_mb"] for x in rs if _num(x.get("peak_rss_mb"))]),
                    "vmpeak_mb": d.describe([x["peak_vm_mb"] for x in rs if _num(x.get("peak_vm_mb"))]),
                    "budget_kind": sorted({x["budget_kind"] for x in rs}),
                    "validation": dict(Counter(str(x.get("validation_status")) for x in rs))})
    return out


def paired_by_arm(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """CP-SAT referanslı eşleştirme KOL İÇİNDE (kollar karıştırılmaz); birim = örnek (tekrar medyanı)."""
    arms = sorted({x["arm"] for x in records})
    return {a: d.analyze([x for x in records if x["arm"] == a]) for a in arms}


def independence_audit(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Bağımsız birim sayısı: örnek sayısı; tekrarlar bağımsız örnek DEĞİLDİR."""
    inst = {x["instance_id"] for x in records}
    by_tier: Dict[str, set] = defaultdict(set)
    for x in records:
        by_tier[x["scale_tier"]].add(x["instance_id"])
    seeds: Dict[str, set] = defaultdict(set)
    for x in records:
        seeds[str(x["seed"])].add(x["instance_id"])
    # deterministik çözücülerde tekrarlar özdeş mi
    cells: Dict[Any, set] = defaultdict(set)
    for x in records:
        cells[(x["arm"], x["instance_id"], x["solver"])].add((x["status"], x["objective"]))
    return {"records": len(records), "unique_run_keys": len({x["run_key"] for x in records}), "unique_instances": len(inst),
            "instances_per_tier": {k: len(v) for k, v in sorted(by_tier.items())},
            "instances_per_seed": {k: len(v) for k, v in sorted(seeds.items())},
            "cells": len(cells), "cells_identical_across_repetitions": sum(len(v) == 1 for v in cells.values()),
            "non_identical_cells": [list(k) for k, v in sorted(cells.items(), key=str) if len(v) > 1][:20],
            "note": "İstatistiksel birim = örnek; 5 tekrar bağımsız örnek sayılmaz."}


def analyze_main(records: Sequence[Dict[str, Any]], rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    want = {x["run_key"] for x in rows}
    got = [x["run_key"] for x in records]
    return {"completeness": {"planned": len(want), "records": len(got), "unique": len(set(got)), "missing": sorted(want - set(got))[:20],
                             "outside_matrix": sorted(set(got) - want)[:20], "ok": set(got) == want and len(got) == len(set(got))},
            "distribution": {"by_status": dict(Counter(x["status"] for x in records)),
                             "by_error_class": dict(Counter(x["error_class"] for x in records)),
                             "by_validation": dict(Counter(str(x.get("validation_status")) for x in records)),
                             "by_budget_kind": dict(Counter(x["budget_kind"] for x in records)),
                             "by_arm": dict(Counter(x["arm"] for x in records)),
                             "no_feasible_sample": sorted(x["run_key"] for x in records if x.get("error_message") == "NO_FEASIBLE_SAMPLE")},
            "per_solver": per_solver_summary(records), "paired": paired_by_arm(records), "independence": independence_audit(records)}
