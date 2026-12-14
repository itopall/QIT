"""#460 teşhis ölçümlerinin özeti: docs/reports/460_MODEL_SIZE_LIMIT_DIAGNOSIS.md tablolarını üretir.

Girdi: reports/460_model_size_limit/ altındaki JSONL dosyaları (measure_460_model_size.py ve
probe_460_cp_sat_params.py çıktıları). `shrink_*` dosyaları küçültülmüş modelin ölçümleridir
(docs/reports/460_M6_MODEL_SHRINK.md); önceki tablolar #463 katsayılarıyla basılır. Ayrıca her örnek için S = Σ_m k_m (k_m − 1) (ortak uygun makineli
sıralı operasyon çifti sayısı) üreticiden yeniden hesaplanır ve 1 iş parçacıklı tepe `VmPeak` ile
karşılaştırılır. Yalnız sentetik veri; sonuçlar bir iyileşme iddiasını desteklemez.

Kullanım:
    /usr/bin/python3 -E -B /abs/scripts/analyze_460_model_size.py /abs/reports/460_model_size_limit
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen_430_r4_instances import generate_instance  # noqa: E402


def _load(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.exists() else []


def _improved(tardy: Any, hint: Any) -> bool:
    return tardy is not None and hint is not None and tardy < hint


def measurement_table(rows: List[Dict[str, Any]], title: str) -> None:
    print(f"\n## {title} ({len(rows)} koşu)")
    print("| m | takvim | iş p. | `RLIMIT_AS` | n | çöküş | değişken (ortanca) | tahmin@1 GiB ortanca [en az–en çok] "
          "| `VmPeak` ortanca [en çok] | `VmHWM` en çok | tahmin/gerçek ortanca [en az–en çok] | arama / plan | iyileşme |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["m"], r["calendar"], r["workers"], r["limit_mib"]), []).append(r)
    for key in sorted(groups):
        g = groups[key]
        ok = [r for r in g if not r["crashed"] and r.get("vm_peak_kb")]
        est = [r["estimate_at_1gib"]["estimated_peak_address_space_mib"] for r in g if r.get("estimate_at_1gib")]
        peak = [r["vm_peak_kb"] / 1024 for r in ok]
        hwm = [r["vm_hwm_kb"] / 1024 for r in ok]
        ratio = [r["estimate_at_1gib"]["estimated_peak_address_space_mib"] / (r["vm_peak_kb"] / 1024)
                 for r in ok if r.get("estimate_at_1gib")]
        vars_ = [r["model_variables"] for r in g if r.get("model_variables")]
        search = sum(1 for r in ok if r.get("solution_source") == "CP_SAT_SEARCH")
        imp = sum(1 for r in ok if r.get("solution_source") == "CP_SAT_SEARCH"
                  and _improved(r.get("tardy_jobs_count"), r.get("warm_rule_objective")))
        crash = sum(1 for r in g if r["crashed"])
        limit = "sınırsız" if key[3] == 0 else f"{key[3]} MiB"
        cells = [
            str(key[0]), "var" if key[1] else "yok", str(key[2]), limit, str(len(g)), str(crash),
            f"{st.median(vars_):.0f}" if vars_ else "–",
            f"{st.median(est):.0f} [{min(est):.0f}–{max(est):.0f}]" if est else "–",
            f"{st.median(peak):.0f} [{max(peak):.0f}]" if peak else "–",
            f"{max(hwm):.0f}" if hwm else "–",
            f"{st.median(ratio):.2f} [{min(ratio):.2f}–{max(ratio):.2f}]" if ratio else "–",
            f"{search} / {len(ok) - search}", str(imp),
        ]
        print("| " + " | ".join(cells) + " |")
    for r in rows:
        if r["crashed"]:
            print(f"  ÇÖKÜŞ m={r['m']} takvim={int(r['calendar'])} w={r['workers']} limit={r['limit_mib']} "
                  f"tohum={r['seed']} rc={r['returncode']} {r['stderr_tail'][:60]}")


def probe_table(rows: List[Dict[str, Any]]) -> None:
    print(f"\n## Süre / presolve denemeleri ({len(rows)} koşu)")
    print("| deneme | m | takvim | n | rc≠0 | arama | iyileşme | `VmPeak` en çok | geçersiz |")
    print("|---|---|---|---|---|---|---|---|---|")
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["tag"], r["m"], r["cal"]), []).append(r)
    for key in sorted(groups):
        g = groups[key]
        print(f"| {key[0]} | {key[1]} | {'var' if key[2] else 'yok'} | {len(g)} | {sum(r['rc'] != 0 for r in g)} | "
              f"{sum(r.get('src') == 'CP_SAT_SEARCH' for r in g)} | {sum(_improved(r.get('tardy'), r.get('hint')) for r in g)} | "
              f"{max(r.get('peak', 0) for r in g)} | {sum(r.get('valid') != 'VALID' for r in g)} |")


def pair_envelope(baseline: List[Dict[str, Any]], probes: List[Dict[str, Any]]) -> None:
    from qit_solver.scheduling import parse_scheduling_dict, shared_machine_pair_count

    pairs: Dict[Tuple[int, bool, int], int] = {}
    for m in (3, 6):
        for cal in (False, True):
            for seed in range(41, 51):
                p = parse_scheduling_dict(generate_instance(100, m, True, 2, cal, seed))
                pairs[m, cal, seed] = shared_machine_pair_count([op.eligible(p.machines) for op in p.get_operations()])
    points = [(pairs[r["m"], r["calendar"], r["seed"]], r["vm_peak_kb"] / 1024, r["m"], r["calendar"])
              for r in baseline if r["workers"] == 1 and not r["crashed"] and r.get("vm_peak_kb")]
    points += [(pairs[r["m"], r["cal"], r["seed"]], r["peak"], r["m"], r["cal"])
               for r in probes if r.get("w") == 1 and r["rc"] == 0 and r.get("peak")]
    print(f"\n## 1 iş parçacıklı tepe `VmPeak` ve S ({len(points)} koşu)")
    print("| m | takvim | S en az–en çok | `VmPeak` en çok (MiB) | yeni tahmin en az–en çok (MiB) |")
    print("|---|---|---|---|---|")
    def single(pairs: int, _limit: Any) -> Dict[str, float]:
        # #463 coefficients (model before the #460 shrink); the shrunk model's estimate is in shrink_envelope.
        return {"estimated_peak_address_space_mib": 320.0 + 4.5 * pairs / 1024.0}

    for m in (3, 6):
        for cal in (False, True):
            g = [p for p in points if p[2] == m and p[3] == cal]
            s_lo, s_hi = min(p[0] for p in g), max(p[0] for p in g)
            print(f"| {m} | {'var' if cal else 'yok'} | {s_lo}–{s_hi} | {max(p[1] for p in g):.0f} | "
                  f"{single(s_lo, None)['estimated_peak_address_space_mib']:.0f}–{single(s_hi, None)['estimated_peak_address_space_mib']:.0f} |")
    for slope in (4.0, 4.5):
        need = max(p[1] - slope * p[0] / 1024 for p in points)
        print(f"  eğim {slope} KiB/çift: tüm noktaları kapsayan en küçük taban {need:.0f} MiB")
    worst = min(single(p[0], None)["estimated_peak_address_space_mib"] / p[1] for p in points)
    print(f"  yeni tahmin / gerçek en küçük oran: {worst:.2f}")


def region_table(rows: List[Dict[str, Any]]) -> None:
    """#463: production path (guard on, 1 GiB, 2 workers requested, 30 s) on m=3, n in {94, 96, 100}."""
    print(f"\n## Bölge ölçümü: koruma açık, 1 GiB, 2 iş p. istendi, 30 s ({len(rows)} koşu)")
    print("| n | takvim | koşu | çöküş | bölgede / kabul | S en az–en çok (kabul) | değişken en çok (kabul) "
          "| `VmPeak` en çok (kabul) | tahmin/gerçek en küçük (kabul) | arama / plan (kabul) | bölge dışı nedenleri |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["n"], r["calendar"]), []).append(r)
    worst = None
    for key in sorted(groups):
        g = groups[key]
        admitted, reasons = [], {}
        for r in g:
            single = ((r.get("model_size_check") or {}).get("route_setup_single_worker")) or {}
            reason = single.get("outside_calibrated_region")
            if single and reason is None and not single.get("exceeds"):
                admitted.append(r)
            elif reason:
                reasons[reason] = reasons.get(reason, 0) + 1
        ok = [r for r in admitted if not r["crashed"] and r.get("vm_peak_kb")]
        ratios = [r["model_size_check"]["route_setup_single_worker"]["estimated_peak_address_space_mib"]
                  / (r["vm_peak_kb"] / 1024) for r in ok]
        if ratios:
            worst = min(ratios) if worst is None else min(worst, min(ratios))
        in_region = sum(1 for r in g if ((r.get("model_size_check") or {}).get("route_setup_single_worker") or {})
                        .get("outside_calibrated_region", "x") is None)
        search = sum(1 for r in ok if r.get("solution_source") == "CP_SAT_SEARCH")
        pairs = [r["shared_machine_pairs"] for r in admitted]
        cells = [
            str(key[0]), "var" if key[1] else "yok", str(len(g)), str(sum(r["crashed"] for r in g)),
            f"{in_region} / {len(admitted)}",
            f"{min(pairs)}–{max(pairs)}" if pairs else "–",
            str(max(r["model_variables"] for r in admitted)) if admitted else "–",
            f"{max(r['vm_peak_kb'] / 1024 for r in ok):.0f}" if ok else "–",
            f"{min(ratios):.2f}" if ratios else "–",
            f"{search} / {len(ok) - search}",
            ", ".join(f"{k} {v}" for k, v in sorted(reasons.items())) or "–",
        ]
        print("| " + " | ".join(cells) + " |")
    if worst is not None:
        print(f"  kabul edilen tüm koşularda en küçük tahmin/gerçek: {worst:.3f}")


def shrink_table(rows: List[Dict[str, Any]]) -> None:
    """#460 model shrink: guard off, 1 GiB, 30 s; the second estimate and its ratio to the peak."""
    from qit_solver.scheduling import cp_sat_route_setup_single_worker_check as single

    print(f"\n## Küçültülmüş model: koruma kapalı, 1 GiB, 30 s ({len(rows)} koşu)")
    print("| m | takvim | iş p. | n | çöküş | S en az–en çok | değişken en az–en çok | `VmPeak` en az–en çok "
          "| `VmHWM` en çok | ikinci tahmin en az–en çok | tahmin/gerçek en küçük | arama / plan | iyileşme |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["m"], r["calendar"], r["workers"]), []).append(r)
    for key in sorted(groups):
        g = groups[key]
        ok = [r for r in g if not r["crashed"] and r.get("vm_peak_kb")]
        pairs = [r["shared_machine_pairs"] for r in g if r.get("shared_machine_pairs")]
        vars_ = [r["model_variables"] for r in ok if r.get("model_variables")]
        peak = [r["vm_peak_kb"] / 1024 for r in ok]
        est = [single(r["shared_machine_pairs"], r["calendar"], None)["estimated_peak_address_space_mib"] for r in ok]
        ratio = [e / pk for e, pk in zip(est, peak)]
        search = sum(1 for r in ok if r.get("solution_source") == "CP_SAT_SEARCH")
        imp = sum(1 for r in ok if r.get("solution_source") == "CP_SAT_SEARCH"
                  and _improved(r.get("tardy_jobs_count"), r.get("warm_rule_objective")))
        reasons: Dict[str, int] = {}
        for r in ok:
            if r.get("fallback_reason"):
                reasons[r["fallback_reason"]] = reasons.get(r["fallback_reason"], 0) + 1
        cells = [
            str(key[0]), "var" if key[1] else "yok", str(key[2]), str(len(g)), str(len(g) - len(ok)),
            f"{min(pairs)}–{max(pairs)}" if pairs else "–",
            f"{min(vars_)}–{max(vars_)}" if vars_ else "–",
            f"{min(peak):.0f}–{max(peak):.0f}" if peak else "–",
            f"{max(r['vm_hwm_kb'] / 1024 for r in ok):.0f}" if ok else "–",
            f"{min(est):.0f}–{max(est):.0f}" if est else "–",
            f"{min(ratio):.2f}" if ratio else "–",
            f"{search} / {len(ok) - search}" + (f" ({', '.join(f'{k} {v}' for k, v in sorted(reasons.items()))})"
                                                 if reasons else ""),
            str(imp),
        ]
        print("| " + " | ".join(cells) + " |")
    one = [(r["shared_machine_pairs"], r["vm_peak_kb"] / 1024, r["calendar"]) for r in rows
           if r["workers"] == 1 and not r["crashed"] and r.get("vm_peak_kb")]
    for cal in (False, True):
        pts = [x for x in one if x[2] == cal]
        if pts:
            need = max(pk - 2.5 * s_ / 1024 for s_, pk, _ in pts)
            print(f"  takvim={'var' if cal else 'yok'}: eğim 2,5 KiB/çift ile tüm noktaları kapsayan en küçük taban {need:.0f} MiB")


def shrink_region_table(rows: List[Dict[str, Any]]) -> None:
    """#460 model shrink: production path (guard on, 1 GiB, 2 workers requested, 30 s)."""
    print(f"\n## Küçültülmüş model, bölge ölçümü: koruma açık, 1 GiB, 2 iş p. istendi, 30 s ({len(rows)} koşu)")
    print("| n | m | takvim | koşu | çöküş | kabul | S en az–en çok (kabul) | değişken en çok (kabul) "
          "| `VmPeak` en çok (kabul) | tahmin/gerçek en küçük (kabul) | arama / plan (kabul) | bölge dışı / ilk kapı |")
    # model_variables at the top level is what the first check read (the pre-shrink count); the shrunk
    # model's own count is model_size_check.model_variables.
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault((r["n"], r["m"], r["calendar"]), []).append(r)
    worst = None
    for key in sorted(groups):
        g = groups[key]
        admitted, other = [], {}
        for r in g:
            check = r.get("model_size_check") or {}
            single = check.get("route_setup_single_worker") or {}
            if not check.get("exceeds", True) and not single:
                other["ilk kapı kabul"] = other.get("ilk kapı kabul", 0) + 1
            elif single and single.get("outside_calibrated_region") is None and not single.get("exceeds"):
                admitted.append(r)
            else:
                reason = single.get("outside_calibrated_region") or ("ESTIMATE_OVER_BUDGET" if single else "?")
                other[reason] = other.get(reason, 0) + 1
        ok = [r for r in admitted if not r["crashed"] and r.get("vm_peak_kb")]
        ratios = [r["model_size_check"]["route_setup_single_worker"]["estimated_peak_address_space_mib"]
                  / (r["vm_peak_kb"] / 1024) for r in ok]
        if ratios:
            worst = min(ratios) if worst is None else min(worst, min(ratios))
        search = sum(1 for r in ok if r.get("solution_source") == "CP_SAT_SEARCH")
        pairs = [r["shared_machine_pairs"] for r in admitted]
        cells = [
            str(key[0]), str(key[1]), "var" if key[2] else "yok", str(len(g)), str(sum(r["crashed"] for r in g)),
            str(len(admitted)),
            f"{min(pairs)}–{max(pairs)}" if pairs else "–",
            str(max(r["model_size_check"].get("model_variables", r["model_variables"]) for r in admitted)) if admitted else "–",
            f"{max(r['vm_peak_kb'] / 1024 for r in ok):.0f}" if ok else "–",
            f"{min(ratios):.2f}" if ratios else "–",
            f"{search} / {len(ok) - search}",
            ", ".join(f"{k} {v}" for k, v in sorted(other.items())) or "–",
        ]
        print("| " + " | ".join(cells) + " |")
    if worst is not None:
        print(f"  kabul edilen tüm koşularda en küçük tahmin/gerçek: {worst:.3f}")


def region_scan() -> None:
    """#463: which R4-generator cells can enter the region (machine count, operation count, S only)."""
    from qit_solver.scheduling import (CP_SAT_ROUTE_SETUP_REGION_MAX_OPERATIONS, CP_SAT_ROUTE_SETUP_REGIONS,
                                       parse_scheduling_dict, shared_machine_pair_count)

    print("\n## Bölge taraması: hazırlık, rota=2, tohum 41–50 (değişken sınırı hariç)")
    print("| n | m | takvim | bölgeye giren örnek |")
    print("|---|---|---|---|")
    for n in (50, 100, 150, 200):
        for m in (2, 3, 4, 6, 8, 12):
            for cal in (False, True):
                inside = 0
                if m in CP_SAT_ROUTE_SETUP_REGIONS and 2 * n <= CP_SAT_ROUTE_SETUP_REGION_MAX_OPERATIONS:
                    low, high = CP_SAT_ROUTE_SETUP_REGIONS[m]["pairs"]
                    for seed in range(41, 51):
                        p = parse_scheduling_dict(generate_instance(n, m, True, 2, cal, seed))
                        ops = p.get_operations()
                        pairs = shared_machine_pair_count([op.eligible(p.machines) for op in ops])
                        inside += int(low <= pairs <= high)
                print(f"| {n} | {m} | {'var' if cal else 'yok'} | {inside}/10 |")


def main(argv: List[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else REPO_ROOT / "reports" / "460_model_size_limit"
    baseline = _load(root / "baseline_guard_off.jsonl")
    probes = _load(root / "probes_guard_off.jsonl")
    fixed = _load(root / "fixed_guard_on.jsonl")
    region = _load(root / "region_guard_on.jsonl")
    shrink = _load(root / "shrink_guard_off.jsonl")
    shrink_region = _load(root / "shrink_region_guard_on.jsonl")
    measurement_table(baseline, "Temel ölçüm, koruma kapalı, 10 s")
    probe_table(probes)
    pair_envelope(baseline, probes)
    if fixed:
        measurement_table(fixed, "Düzeltilmiş koruma açık (bölge sınırı öncesi kod), 1 GiB, 2 iş parçacığı istendi, 10 s")
    if region:
        region_table(region)
    if shrink:
        shrink_table(shrink)
    if shrink_region:
        shrink_region_table(shrink_region)
    region_scan()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
