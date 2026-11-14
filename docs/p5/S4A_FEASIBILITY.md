# P5/S4-a — Fizibilite raporu (Issue #166)

> Kuantum avantajı iddiası yoktur; lns_qaoa yerel simülatördür (QPU değil). Tam deney çalıştırılmadı. Ham: `reports/p5_s4a_feasibility.json`.

## Karar: **READY** (protokol uygulanabilir; tam deney S4-b'de ayrı onayla)

Preflight: `python3 scripts/run_p5_s4a_protocol.py` — 11 probe, her biri ayrı alt-süreçte, **RLIMIT_AS=512 MiB uygulandı ve doğrulandı**, toplam **≈21 s** (üst sınır 110 s ≤ 2 dk), probe hatası 0.

| Kapı | Sonuç |
|---|---|
| RLIMIT_AS 512 MiB 11/11 probe'da doğrulandı | geçti |
| Preflight ≤2 dk (≈21 s) | geçti |
| VmPeak en yüksek 331,5 MiB (lns_qaoa) → pay ≈180 MiB (≥64) | geçti |
| LNS iki kolda aynı başlangıç çözümü (3/3 katman), ilk komşuluk eşit, 6/6 ortak önek | geçti |
| Önek özelliği (QAOA budget=3 ⊂ budget=6) | geçti |
| Uzun matched LNS (300 adım): 0,31 s, 300 farklı komşuluk | geçti |
| Tam deney tahmini üst sınır ≈1,95 sa (≤24 sa) | geçti |
| Hüküm kümesinde avantaj yok | geçti |

## Ölçümler (seed_0; CP-SAT 3 s)
| Katman | CP-SAT | matched LNS (6 adım) | lns_qaoa (6 adım) |
|---|---|---|---|
| n=60 LOW | OPTIMAL 173, 0,47 s | 173 | 173 |
| n=100 LOW | FEASIBLE 327, boşluk 69 | 322 (=başlangıç) | 322 (=başlangıç) |
| n=120 LOW | FEASIBLE 385, boşluk 80 | 374 (=başlangıç) | 374 (=başlangıç) |

Adım süresi medyanı: QAOA ≈0,245 s, matched LNS ≈0,0006 s. Örnek üretimi: n=100 ≈0,55 s, n=120 ≈1,15 s.

## Kaynak tahmini (üst sınır, ölçüm değil)
tight (W=3 s) ≈28 dk, standard (W=10 s) ≈70 dk, süre-gürültüsü tekrarları ≈20 dk → **≈1,95 sa**; tek worker, 512 MiB, disk <10 MiB. CP-SAT erken OPTIMAL (kontrol katmanı) ile gerçek süre daha kısa.

## Uyarılar (READY'yi bozmaz)
- **LNS–LNS beraberliği bekleniyor**: 4'lü komşuluklarda başlangıç sezgisi yerel-optimal göründü (matched 300 adımda 0 iyileşme). Beraberlik kuralı protokolde (§7); zayıf ortak başlangıç varyantı S4-b'de sonuç görülmeden önce pilotlanmalı (doğrulanmadı).
- S3-c örnekleri (n≤20, MED/HIGH) ayırt edici güç taşımıyordu; zorluk LOW bandı n≥80'e taşındı.
- Güç: n=40 seed/katman için asgari saptanabilir d ≈0,44 (Holm ile ≈0,57).
