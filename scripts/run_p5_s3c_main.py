#!/usr/bin/env python3
"""P5/S3-c: 720 koşuluk ana deney. Kapılar → checkpoint'li yürütme (devam edilebilir) → rapor.

Kullanım: python3 scripts/run_p5_s3c_main.py [--report-only]
Aynı komut kesintiden sonra yeniden çalıştırılırsa aynı manifestle devam eder; tamamlanan koşular tekrarlanmaz.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qit_solver import p5_s2e_design as d  # noqa: E402,F401
from qit_solver import p5_s3b_readiness as r  # noqa: E402
from qit_solver import p5_s3c_main as m  # noqa: E402

MANIFEST = ROOT / "reports" / "p5_s2e_experiment_manifest.json"
CKPT = ROOT / "reports" / "p5_s3c_checkpoint.jsonl"
OUT_JSON = ROOT / "reports" / "p5_s3c_main.json"
OUT_CSV = ROOT / "reports" / "p5_s3c_main.csv"
OUT_STATUS = ROOT / "reports" / "p5_s3c_status.json"
DOC = ROOT / "docs" / "p5" / "S3C_MAIN_EXPERIMENT.md"


def f(x, nd=3):
    return "—" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def gates(manifest, rows):
    audit = r.audit_matrix(manifest, rows)
    support = r.audit_support(rows)
    ok_rl, rl_msg = r.rlimit_probe()
    sha_ok = manifest["manifest_sha256"] == r.manifest_digest(manifest) == m.PINNED_MANIFEST_SHA256
    b = []
    if not sha_ok:
        b.append("manifest SHA-256 uyuşmuyor")
    if not audit["ok"]:
        b.append(f"matris: {audit['problems'][:3]}")
    if support["ungeneratable_instances"] or support["unsupported_cells"] or support["limit_violations"]:
        b.append("destek denetimi başarısız")
    if not ok_rl:
        b.append(f"RLIMIT_AS 512 MiB uygulanamadı: {rl_msg}")
    return {"ok": not b, "blockers": b, "manifest_sha256_ok": sha_ok, "audit_ok": audit["ok"], "rlimit_probe": rl_msg,
            "support_ok": not (support["ungeneratable_instances"] or support["unsupported_cells"] or support["limit_violations"])}


def markdown(rep):
    a, g = rep["analysis"], rep["gates"]
    c, ind, ds = a["completeness"], a["independence"], a["distribution"]
    L = ["# P5/S3-c — 720 koşuluk ana deney raporu (Issue #166)", "",
         "> Bu rapor bir **ölçüm** raporudur. Üretime hazırlık, ölçek veya kuantum üstünlüğü/avantajı iddiası YOKTUR; H4.2 hükmü üretilmez. "
         "Bütçe türleri (saniye/adım/shot) eşdeğer sayılmaz. Kuantum yolları yerel simülatördür (QPU değil).", "",
         f"## Karar: **{rep['status']}**", "",
         f"- Manifest SHA-256 `{rep['manifest_sha256'][:12]}…` (sabitlenmiş değerle eşit: {g['manifest_sha256_ok']}) · matris SHA `{rep['matrix_sha256'][:12]}…`",
         f"- Kapılar: matris denetimi {g['audit_ok']} · destek {g['support_ok']} · RLIMIT_AS probu `{g['rlimit_probe']}` "
         "· tek worker · thread=1 · 512 MiB RLIMIT_AS fail-closed · zaman aşımı 30 s (üst sınır 120 s) · checkpoint kilidi (flock)",
         f"- Kayıt: planlı {c['planned']} · kayıt {c['records']} · benzersiz {c['unique']} · eksik {len(c['missing'])} · matris dışı {len(c['outside_matrix'])} "
         f"→ bütünlük {'OK' if c['ok'] else 'BAŞARISIZ'}",
         f"- Yürütme: oturum sayısı {rep['execution']['sessions']} · toplam yürütme süresi (oturumlar toplamı) {f(rep['execution']['elapsed_seconds'], 1)} s · "
         f"Ortam: {rep['environment']}"]
    if rep["execution"].get("interruption_note"):
        L.append("- Kesinti/devam: " + rep["execution"]["interruption_note"])
    if rep["status"] != "COMPLETED":
        L += ["", f"**Deney tamamlanmadı: {rep['status']}.** Neden: {rep.get('halt')}"]
    L += ["", "## Dağılım",
          f"- Durum: {ds['by_status']}", f"- error_class: {ds['by_error_class']}", f"- Çözüm doğrulaması (worker içi bağımsız doğrulayıcı): {ds['by_validation']}",
          f"- Bütçe türü: {ds['by_budget_kind']}", f"- Kol: {ds['by_arm']}",
          f"- **NO_FEASIBLE_SAMPLE** ({len(ds['no_feasible_sample'])} koşu, gizlenmedi; başarı oranına başarısız girer): "
          + (", ".join(ds["no_feasible_sample"][:6]) + (" …" if len(ds["no_feasible_sample"]) > 6 else "") if ds["no_feasible_sample"] else "yok"),
          "", "## Algoritma bazında başarı ve kaynak (kol × çözücü)",
          "Başarı = FEASIBLE/OPTIMAL ve doğrulama VALID. Süre: medyan / IQR / p95 (s). Bellek: VmHWM medyan/maks, VmPeak maks (MiB).", "",
          "| Kol | Çözücü | Koşu | Başarı | Oran | Wall med/IQR/p95 | VmHWM med/maks | VmPeak maks | Bütçe | Durum |", "|---|---|---|---|---|---|---|---|---|---|"]
    for s in a["per_solver"]:
        w, h, v = s["wall_seconds"], s["vmhwm_mb"], s["vmpeak_mb"]
        L.append(f"| {s['arm']} | {s['solver']} | {s['runs']} | {s['success']} | {s['success_rate']:.3f} | {f(w['median'])}/{f(w['iqr'])}/{f(w['p95'])} | "
                 f"{f(h['median'], 1)}/{f(h['max'], 1)} | {f(v['max'], 1)} | {','.join(s['budget_kind'])} | {s['status']} |")
    fails = [s for s in a["per_solver"] if s["failures"]]
    if fails:
        L += ["", "### Başarısızlıklar (tam liste)"] + [f"- {s['arm']}/{s['solver']}: {s['failures']}" for s in fails]
    L += ["", "## CP-SAT referanslı eşleştirilmiş total_cost farkı (çözücü − CP-SAT; pozitif = daha kötü)",
          "Eşleştirme kol içinde, birim = örnek (5 tekrarın medyanı). Çift sayısı <10 olduğundan hepsi **küçük örneklem** uyarılıdır; "
          "p değerleri keşifseldir, düzeltme yapılmadı.", "",
          "| Kol | Çözücü | Çift | Medyan fark | IQR | p95 | CP-SAT'a eşit/iyi | OPTIMAL kanıtlı çift | İşaret testi p |", "|---|---|---|---|---|---|---|---|---|"]
    for arm, an in a["paired"].items():
        for p in an["paired"]:
            x = p["paired_diff"]
            L.append(f"| {arm} | {p['solver']} | {p['pairs']} | {f(x['median'], 2)} | {f(x['iqr'], 2)} | {f(x['p95'], 2)} | {f(p['match_rate_vs_reference'], 2)} | "
                     f"{p['pairs_vs_proven_optimal']} | {f(p['sign_test_p'])} |")
    L += ["", "## Bağımsızlık ve örneklem",
          f"- Benzersiz örnek: **{ind['unique_instances']}**; katman başına: {ind['instances_per_tier']}; seed başına: {ind['instances_per_seed']}",
          f"- Benzersiz koşu anahtarı: {ind['unique_run_keys']}/{ind['records']}. Aynı (kol, örnek, çözücü) hücresinde tekrarlar durum+amaç açısından özdeş: "
          f"{ind['cells_identical_across_repetitions']}/{ind['cells']} hücre. Özdeş olmayanlar: {ind['non_identical_cells'] or 'yok'}",
          f"- {ind['note']} Deterministik çözücülerde tekrar yalnız süre varyansı ölçer; kalite çıkarımı için bağımsız birim örnektir (katman başına 2–3).",
          "- n=4 HIGH örnekleri yapısal olarak neredeyse aynıdır (yalnız maliyet matrisi değişir); seed 8020 yedeği S3-b'de çözücü sonucundan bağımsız seçildi.",
          "- Seed'ler katmanlar arası eşleşik değildir; yalnız aynı `instance_id` içinde eşleştirme geçerlidir.", "",
          "## Kuantum avantajı değerlendirmesi: **KANITLANMADI**",
          "- Kuantum kolları (`quantum_local`, `lns_qaoa`) yerel simülatördür, QPU ölçümü yoktur; bütçe türleri eşdeğer değildir (shot ↔ saniye ↔ adım).",
          "- Örnek sayısı küçüktür (çift <10), güven aralıkları dar çıkarım için yetersizdir; `quantum_local` yalnız n≤4 (≤16 qubit) örneklerde çalışır, ölçekte karşılaştırma yoktur.",
          "- Kuantum çözücüler CP-SAT'a göre yukarıdaki tabloda eşit veya daha kötü/başarısızdır; hiçbir hücrede kuantum avantajı için gereken kanıt (eşit bütçe, yeterli örnek, bağımsız replikasyon) yoktur. "
          "Sonuç: kuantum avantajı **kanıtlanmadı**; üstünlük iddiası yapılmaz.", "",
          "## Sınırlamalar",
          "- Tek makine, tek worker; süre ölçümleri bu donanıma/yüke özgüdür. Süre yayılımı (p95) küçük örneklemden gelir.",
          "- `classical_heuristic` adım sayacı raporlamaz; FEASIBLE sonuçlar OPTIMAL sayılmaz. Doğrulama worker içindeki bağımsız doğrulayıcıdan gelir (kayıtlar atamayı değil, durumu ve amacı saklar).",
          "- Zaman aşımı/OOM/çözücü hataları nihai sonuç olarak kaydedilir ve otomatik yeniden denenmez.", "",
          "## Yeniden üretim", "```bash", "python3 scripts/run_p5_s3c_main.py            # kapılar + (devam edilebilir) koşu + rapor",
          "python3 scripts/run_p5_s3c_main.py --report-only", "```"]
    return "\n".join(L) + "\n"


def write_reports(rep, records):
    OUT_JSON.write_text(json.dumps({**rep, "results": records}, indent=1, ensure_ascii=False, sort_keys=True, default=str) + "\n", encoding="utf-8")
    cols = ["run_key", "arm", "instance_id", "scale_tier", "seed", "solver", "repetition", "status", "error_class", "error_message", "validation_status",
            "objective", "optimality_evidence", "budget_kind", "wall_seconds", "peak_rss_mb", "peak_vm_mb", "qubits"]
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for x in sorted(records, key=lambda x: x["run_key"]):
            w.writerow(x)
    DOC.parent.mkdir(exist_ok=True)
    DOC.write_text(markdown(rep), encoding="utf-8")
    (ROOT / "reports" / "p5_s3c_main.md").write_text(markdown(rep), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    manifest = r.load_manifest(MANIFEST)
    rows = r.expand_matrix(manifest)
    g = gates(manifest, rows)
    OUT_STATUS.write_text(json.dumps({"gates": g}, indent=1) + "\n")
    if not g["ok"]:
        print("BLOCKED (kapı):", g["blockers"])
        return 2
    msha, xsha, oseed = manifest["manifest_sha256"], r.matrix_digest(rows), manifest["design"]["order_seed"]
    halt, executed, elapsed = None, 0, 0.0
    sessions = 0
    sfile = ROOT / "reports" / "p5_s3c_sessions.json"
    prev = json.loads(sfile.read_text()) if sfile.exists() else {"sessions": 0, "elapsed_seconds": 0.0}
    with r.CheckpointStore(CKPT, msha, xsha) as store:
        start_done = len(store.records)
        if not a.report_only:
            def prog(i, n, rec):
                if i % 20 == 0 or i == n:
                    print(f"[{i}/{n}] {rec['run_key']} {rec['status']} {rec['wall_seconds']}", flush=True)
            try:
                res = m.run_main(rows, store, oseed, progress=prog)
                executed, elapsed = res["executed"], res["elapsed_seconds"]
            except (m.HaltExperiment, r.CheckpointError) as exc:
                halt = str(exc)
            sessions = 1
            sfile.write_text(json.dumps({"sessions": prev["sessions"] + 1, "elapsed_seconds": prev["elapsed_seconds"] + elapsed}) + "\n")
        records = list(store.records.values())
        verify = store.verify_against(rows)
    prev = json.loads(sfile.read_text()) if sfile.exists() else prev
    analysis = m.analyze_main(records, rows)
    status = "BLOCKED" if halt else ("COMPLETED" if analysis["completeness"]["ok"] and len(records) == 720 else "INCOMPLETE")
    rep = {"schema_version": m.SCHEMA_VERSION, "issue": 166, "stage": "P5/S3-c", "status": status, "halt": halt,
           "manifest_sha256": msha, "matrix_sha256": xsha, "gates": g, "checkpoint_verify": verify,
           "execution": {"sessions": prev["sessions"], "elapsed_seconds": prev["elapsed_seconds"], "executed_this_session": executed,
                         "already_done_at_start": start_done, "interruption_note": prev.get("note")},
           "environment": f"{platform.platform()} · Python {platform.python_version()} · {os.cpu_count()} CPU",
           "limits": {"workers": 1, "threads": 1, "rlimit_as_mb": r.RLIMIT_AS_MB, "timeout_default": 30, "timeout_max": 120},
           "analysis": analysis}
    write_reports(rep, records)
    print(f"status={status} records={len(records)} halt={halt}")
    return 0 if status == "COMPLETED" else 3


if __name__ == "__main__":
    raise SystemExit(main())
