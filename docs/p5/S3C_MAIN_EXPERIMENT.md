# P5/S3-c — 720 koşuluk ana deney raporu (Issue #166)

> Bu rapor bir **ölçüm** raporudur. Üretime hazırlık, ölçek veya kuantum üstünlüğü/avantajı iddiası YOKTUR; H4.2 hükmü üretilmez. Bütçe türleri (saniye/adım/shot) eşdeğer sayılmaz. Kuantum yolları yerel simülatördür (QPU değil).

## Karar: **COMPLETED**

- Manifest SHA-256 `ae74d83f34ea…` (sabitlenmiş değerle eşit: True) · matris SHA `e43d923b9ce4…`
- Kapılar: matris denetimi True · destek True · RLIMIT_AS probu `OK` · tek worker · thread=1 · 512 MiB RLIMIT_AS fail-closed · zaman aşımı 30 s (üst sınır 120 s) · checkpoint kilidi (flock)
- Kayıt: planlı 720 · kayıt 720 · benzersiz 720 · eksik 0 · matris dışı 0 → bütünlük OK
- Yürütme: oturum sayısı 2 · toplam yürütme süresi (oturumlar toplamı) 387.8 s · Ortam: Linux-6.8.0-138-generic-x86_64-with-glibc2.35 · Python 3.10.12 · 20 CPU
- Kesinti/devam: 1. oturum 116/720 koşuda SIGKILL ile bilerek kesildi (gerçek kesinti testi; checkpoint'te 116 sağlam kayıt, kesinti süresi oturum toplamına dahil değil). 2. oturum aynı manifest/matris SHA ile devam etti: 604 koşu yürüttü (720−116), tamamlananların hiçbiri tekrarlanmadı, yinelenen kayıt yok.

## Dağılım
- Durum: {'FEASIBLE': 505, 'ERROR': 5, 'OPTIMAL': 210}
- error_class: {'NONE': 715, 'SOLVER_ERROR': 5}
- Çözüm doğrulaması (worker içi bağımsız doğrulayıcı): {'VALID': 715, 'NOT_MEASURED': 5}
- Bütçe türü: {'steps': 480, 'none': 30, 'seconds': 210}
- Kol: {'A_core': 360, 'B_quantum_small': 90, 'A2_matched_lns': 270}
- **NO_FEASIBLE_SAMPLE** (5 koşu, gizlenmedi; başarı oranına başarısız girer): B_quantum_small|ra_s2e_small_high_s8020|quantum_local|r1, B_quantum_small|ra_s2e_small_high_s8020|quantum_local|r2, B_quantum_small|ra_s2e_small_high_s8020|quantum_local|r3, B_quantum_small|ra_s2e_small_high_s8020|quantum_local|r4, B_quantum_small|ra_s2e_small_high_s8020|quantum_local|r5

## Algoritma bazında başarı ve kaynak (kol × çözücü)
Başarı = FEASIBLE/OPTIMAL ve doğrulama VALID. Süre: medyan / IQR / p95 (s). Bellek: VmHWM medyan/maks, VmPeak maks (MiB).

| Kol | Çözücü | Koşu | Başarı | Oran | Wall med/IQR/p95 | VmHWM med/maks | VmPeak maks | Bütçe | Durum |
|---|---|---|---|---|---|---|---|---|---|
| A2_matched_lns | adaptive_lns_matched | 90 | 90 | 1.000 | 0.168/0.006/0.179 | 49.0/50.8 | 100.1 | steps | {'FEASIBLE': 90} |
| A2_matched_lns | cp_sat | 90 | 90 | 1.000 | 0.160/0.005/0.169 | 50.0/50.2 | 99.0 | seconds | {'OPTIMAL': 90} |
| A2_matched_lns | lns_qaoa | 90 | 90 | 1.000 | 2.130/0.814/3.225 | 84.5/88.4 | 334.5 | steps | {'FEASIBLE': 90} |
| A_core | adaptive_lns | 90 | 90 | 1.000 | 0.183/0.007/0.194 | 49.8/50.2 | 98.9 | steps | {'FEASIBLE': 90} |
| A_core | classical_heuristic | 90 | 90 | 1.000 | 0.113/0.006/0.123 | 21.0/21.1 | 35.1 | steps | {'FEASIBLE': 90} |
| A_core | cp_sat | 90 | 90 | 1.000 | 0.161/0.006/0.170 | 50.0/50.2 | 98.9 | seconds | {'OPTIMAL': 90} |
| A_core | lns_qaoa | 90 | 90 | 1.000 | 2.118/0.824/3.169 | 84.5/88.3 | 334.5 | steps | {'FEASIBLE': 90} |
| B_quantum_small | classical_heuristic | 30 | 30 | 1.000 | 0.110/0.005/0.116 | 21.0/21.1 | 35.1 | steps | {'FEASIBLE': 30} |
| B_quantum_small | cp_sat | 30 | 30 | 1.000 | 0.159/0.005/0.164 | 49.7/49.8 | 98.8 | seconds | {'OPTIMAL': 30} |
| B_quantum_small | quantum_local | 30 | 25 | 0.833 | 0.251/0.005/0.257 | 26.3/26.6 | 39.9 | none | {'ERROR': 5, 'FEASIBLE': 25} |

### Başarısızlıklar (tam liste)
- B_quantum_small/quantum_local: {'ERROR|SOLVER_ERROR|NO_FEASIBLE_SAMPLE': 5}

## CP-SAT referanslı eşleştirilmiş total_cost farkı (çözücü − CP-SAT; pozitif = daha kötü)
Eşleştirme kol içinde, birim = örnek (5 tekrarın medyanı). Çift sayısı <10 olduğundan hepsi **küçük örneklem** uyarılıdır; p değerleri keşifseldir, düzeltme yapılmadı.

| Kol | Çözücü | Çift | Medyan fark | IQR | p95 | CP-SAT'a eşit/iyi | OPTIMAL kanıtlı çift | İşaret testi p |
|---|---|---|---|---|---|---|---|---|
| A2_matched_lns | adaptive_lns_matched | 18 | 0.00 | 0.00 | 0.00 | 1.00 | 18 | — |
| A2_matched_lns | lns_qaoa | 18 | 0.00 | 0.00 | 0.15 | 0.94 | 18 | 1.000 |
| A_core | adaptive_lns | 18 | 0.00 | 0.00 | 0.00 | 1.00 | 18 | — |
| A_core | classical_heuristic | 18 | 0.00 | 0.00 | 0.15 | 0.94 | 18 | 1.000 |
| A_core | lns_qaoa | 18 | 0.00 | 0.00 | 0.15 | 0.94 | 18 | 1.000 |
| B_quantum_small | classical_heuristic | 6 | 0.00 | 0.00 | 0.00 | 1.00 | 6 | — |
| B_quantum_small | quantum_local | 5 | 12.00 | 16.00 | 23.60 | 0.00 | 5 | 0.062 |

## Bağımsızlık ve örneklem
- Benzersiz örnek: **24**; katman başına: {'core_high': 3, 'core_low': 3, 'core_med': 3, 'large_high': 3, 'large_med': 3, 'small_high': 3, 'small_low': 3, 'xl_med': 3}; seed başına: {'101': 7, '20261104': 8, '42': 8, '8020': 1}
- Benzersiz koşu anahtarı: 720/720. Aynı (kol, örnek, çözücü) hücresinde tekrarlar durum+amaç açısından özdeş: 144/144 hücre. Özdeş olmayanlar: yok
- İstatistiksel birim = örnek; 5 tekrar bağımsız örnek sayılmaz. Deterministik çözücülerde tekrar yalnız süre varyansı ölçer; kalite çıkarımı için bağımsız birim örnektir (katman başına 2–3).
- n=4 HIGH örnekleri yapısal olarak neredeyse aynıdır (yalnız maliyet matrisi değişir); seed 8020 yedeği S3-b'de çözücü sonucundan bağımsız seçildi.
- Seed'ler katmanlar arası eşleşik değildir; yalnız aynı `instance_id` içinde eşleştirme geçerlidir.

## Kuantum avantajı değerlendirmesi: **KANITLANMADI**
- Kuantum kolları (`quantum_local`, `lns_qaoa`) yerel simülatördür, QPU ölçümü yoktur; bütçe türleri eşdeğer değildir (shot ↔ saniye ↔ adım).
- Örnek sayısı küçüktür (çift <10), güven aralıkları dar çıkarım için yetersizdir; `quantum_local` yalnız n≤4 (≤16 qubit) örneklerde çalışır, ölçekte karşılaştırma yoktur.
- Kuantum çözücüler CP-SAT'a göre yukarıdaki tabloda eşit veya daha kötü/başarısızdır; hiçbir hücrede kuantum avantajı için gereken kanıt (eşit bütçe, yeterli örnek, bağımsız replikasyon) yoktur. Sonuç: kuantum avantajı **kanıtlanmadı**; üstünlük iddiası yapılmaz.

## Sınırlamalar
- Tek makine, tek worker; süre ölçümleri bu donanıma/yüke özgüdür. Süre yayılımı (p95) küçük örneklemden gelir.
- `classical_heuristic` adım sayacı raporlamaz; FEASIBLE sonuçlar OPTIMAL sayılmaz. Doğrulama worker içindeki bağımsız doğrulayıcıdan gelir (kayıtlar atamayı değil, durumu ve amacı saklar).
- Zaman aşımı/OOM/çözücü hataları nihai sonuç olarak kaydedilir ve otomatik yeniden denenmez.

## Yeniden üretim
```bash
python3 scripts/run_p5_s3c_main.py            # kapılar + (devam edilebilir) koşu + rapor
python3 scripts/run_p5_s3c_main.py --report-only
```
