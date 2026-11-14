"""QIT P5/S3-d: S3-c sonuçlarının BAĞIMSIZ denetimi (Issue #166). Yalnız okur; ham ölçümleri/üretim kodunu değiştirmez.

S3-c analiz kodundan (``p5_s2e_design``) bağımsız, yalnız standart kütüphane ile yeniden hesaplar.
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Sequence

SUCCESS = ("OPTIMAL", "FEASIBLE")


def load_checkpoint(path: str | Path) -> tuple[Dict[str, Any], List[Dict[str, Any]], List[str]]:
    """Başlık, kayıtlar ve satır sırasındaki anahtarlar. Bozuk/yarım satırda ValueError fırlatır."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    head = json.loads(lines[0])
    body = [json.loads(x) for x in lines[1:]]
    for b in body:
        if b["k"] != b["r"]["run_key"]:
            raise ValueError(f"anahtar uyuşmazlığı: {b['k']}")
        if "sha" in b and hashlib.sha256(json.dumps([b["k"], b["r"]], sort_keys=True, ensure_ascii=False).encode()).hexdigest() != b["sha"]:
            raise ValueError(f"kayıt özeti uyuşmazlığı: {b['k']}")
    return head, [b["r"] for b in body], [b["k"] for b in body]


def quantile(v: Sequence[float], p: float) -> float:
    s = sorted(v)
    k = (len(s) - 1) * p
    lo = math.floor(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def sign_test_two_sided(diffs: Sequence[float]) -> float | None:
    """Tam iki yönlü işaret testi (sıfır farklar atılır). Hiç sıfırdışı fark yoksa None."""
    nz = [x for x in diffs if x != 0]
    n = len(nz)
    if n == 0:
        return None
    k = max(sum(x > 0 for x in nz), sum(x < 0 for x in nz))
    tail = sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def holm(pvals: Dict[str, float]) -> Dict[str, float]:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, run = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def paired(records: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Kol içinde, örnek başına tekrar medyanı, çözücü − CP-SAT. Eksik çift (çözücü başarısız) AYRICA raporlanır."""
    out = []
    for arm in sorted({r["arm"] for r in records}):
        rs = [r for r in records if r["arm"] == arm]
        def med(solver: str) -> Dict[str, float]:
            d: Dict[str, List[float]] = defaultdict(list)
            for r in rs:
                if r["solver"] == solver and r["status"] in SUCCESS:
                    d[r["instance_id"]].append(r["objective"])
            return {k: statistics.median(v) for k, v in d.items()}
        ref = med("cp_sat")
        for sv in sorted({r["solver"] for r in rs} - {"cp_sat"}):
            sm = med(sv)
            attempted = {r["instance_id"] for r in rs if r["solver"] == sv}
            common = sorted(set(sm) & set(ref))
            diffs = [sm[i] - ref[i] for i in common]
            dropped = sorted(attempted - set(common))
            nz = [x for x in diffs if x != 0]
            out.append({"arm": arm, "solver": sv, "pairs": len(diffs), "attempted_instances": len(attempted), "dropped_instances": dropped,
                        "median": statistics.median(diffs) if diffs else None,
                        "iqr": (quantile(diffs, .75) - quantile(diffs, .25)) if diffs else None,
                        "p95": quantile(diffs, .95) if diffs else None,
                        "ties": len(diffs) - len(nz), "worse": sum(x > 0 for x in diffs), "better": sum(x < 0 for x in diffs),
                        "sign_p": sign_test_two_sided(diffs),
                        # duyarlılık: düşen (başarısız) çiftler en kötü sayılırsa
                        "sign_p_dropped_as_worse": sign_test_two_sided(diffs + [1.0] * len(dropped)) if dropped else None})
    return out


def audit(header: Dict[str, Any], records: Sequence[Dict[str, Any]], keys: Sequence[str], planned_keys: Sequence[str],
          expected_order: Sequence[str], pinned_manifest_sha: str) -> Dict[str, Any]:
    pr = paired(records)
    fam = {f"{p['arm']}|{p['solver']}": p["sign_p"] if p["sign_p"] is not None else 1.0 for p in pr}
    adj = holm(fam)
    for p in pr:
        p["holm_p"] = adj[f"{p['arm']}|{p['solver']}"]
    g: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        g[(r["arm"], r["solver"])].append(r)
    solver = []
    for (arm, sv), rs in sorted(g.items()):
        w = [r["wall_seconds"] for r in rs]
        h = [r["peak_rss_mb"] for r in rs]
        ok = [r for r in rs if r["status"] in SUCCESS and r["validation_status"] == "VALID"]
        solver.append({"arm": arm, "solver": sv, "runs": len(rs), "success": len(ok), "rate": len(ok) / len(rs),
                       "wall_median": statistics.median(w), "wall_iqr": quantile(w, .75) - quantile(w, .25), "wall_p95": quantile(w, .95),
                       "vmhwm_median": statistics.median(h), "vmhwm_max": max(h), "vmpeak_max": max(r["peak_vm_mb"] for r in rs)})
    cells: Dict[Any, set] = defaultdict(set)
    for r in records:
        cells[(r["arm"], r["instance_id"], r["solver"])].add((r["status"], r["objective"]))
    inst_arms: Dict[str, set] = defaultdict(set)
    for r in records:
        inst_arms[r["instance_id"]].add(r["arm"])
    return {
        "records": len(records), "unique_keys": len(set(keys)), "planned": len(planned_keys), "set_equal": set(keys) == set(planned_keys),
        "file_order_equals_deterministic_order": list(keys) == list(expected_order),
        "manifest_sha_header": header.get("manifest_sha256"), "manifest_sha_pinned_equal": header.get("manifest_sha256") == pinned_manifest_sha,
        "status": dict(Counter(r["status"] for r in records)), "validation": dict(Counter(str(r["validation_status"]) for r in records)),
        "error_class": dict(Counter(r["error_class"] for r in records)),
        "rlimit_as_mb": dict(Counter(r["rlimit_as_mb"] for r in records)), "exit_code": dict(Counter(r["exit_code"] for r in records)),
        "unique_instances": len({r["instance_id"] for r in records}), "cells": len(cells),
        "cells_identical": sum(len(v) == 1 for v in cells.values()),
        "instances_in_multiple_arms": sum(len(v) > 1 for v in inst_arms.values()),
        "max_vmpeak_mb": max(r["peak_vm_mb"] for r in records), "max_wall_s": max(r["wall_seconds"] for r in records),
        "solver": solver, "paired": pr, "holm_family_size": len(fam),
    }
