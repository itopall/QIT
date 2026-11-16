# P6/S4 CP-SAT vs Adaptive LNS (Matched) Ölçek ve Zorluk Profili Karşılaştırma Raporu

- **Görev:** P6/S4 — CP-SAT ve Adaptive LNS (Matched) Yöntemlerinin n=20, 40, 60, 80 Ölçeklerinde ve İki Zorluk Profilinde (Dengeli ve Sıkı/Kısıtlı) Karşılaştırılması
- **Oluşturulma Tarihi:** 2026-11-16 16:44:03 UTC
- **Ağ Kanıtı Durumu (Network Evidence Status):** VERIFIED_REAL_NETWORK_EVIDENCE — 127.0.0.1 tek Uvicorn worker üzerinden TCP loopback soketi ile doğrulanmış gerçek ağ ölçümü alınmıştır (`real_uvicorn_latency_ms`).
- **Gerçek Ağ Ölçümü:** 127.0.0.1 tek Uvicorn worker üzerinden TCP loopback soketi ile alınmıştır (`real_uvicorn_latency_ms`).
- **TestClient Ayrımı:** TestClient bellek-içi simülasyondur; gerçek ağ kanıtı sayılmaz ve ayrı raporlanmıştır (`testclient_latency_ms`).
- **Kaynak Limitleri:** 512 MiB RLIMIT_AS, 30s varsayılan / 120s maksimum süre, azami 2 eşzamanlı alt-süreç.
- **Bilimsel Sınırlar:** CP-SAT varsayılan motor olarak korunmuştur. QAOA pilot dışındadır (`NO_GO`). Kuantum veya istatistiksel üstünlük iddiası yoktur.
- **Anti-Elevation:** Adaptive LNS sezgisel bir arama yöntemi olup asla `PROVEN_OPTIMAL` ilan edilmemiştir (`proof_status: NONE`).
- **Tohum Metodolojisi (Seed Methodology):** Temel tohum seed=42 olup, Tekrar #1 için `seed=52` (42 + 10*1), Tekrar #2 için `seed=62` (42 + 10*2) kullanılmıştır. CP-SAT (`random_seed`) ve Adaptive LNS (`seed`) eşleşen her tekrarda birebir aynı tohumu almıştır (#1 -> 52, #2 -> 62).
- **Çözücü Süre Sınırı Ayrımı:** n=80 sıkı profilde CP-SAT'ın 5.0s dahili çözücü süresi sınırına ulaşıp geçerli fizibil çözüm üretmesi (`status_code: 200`, `validation_status: "VALID"`, `solver_status: "FEASIBLE"`, `timed_out: False`, `error_code: null`), HTTP 504 Gateway Timeout, ağ/soket kesintisi veya alt-süreç çökmesinden (500/507) kesin olarak ayrılmıştır.
- **Eşleşen Problem Örnekleri (n=80 Sıkı):** n=80 sıkı profilde elde edilen 2223.0 (CP-SAT) ve 2605.0 (Adaptive LNS) maliyet sonuçları, birebir aynı deterministik problem örneğinden (`cra_n80_tight_constrained_s42`) gelmektedir.
- **Kanıt Ayrımı ve İzolasyon Güvencesi (R-01, R-02, R-05):** Gerçek HTTP başarısız olduğunda TestClient'ın verileri asla birincil sonuca aktarılmaz (R-01); gerçek sunucu yoksa negatif testlere sahte PASS üretilmez (`NOT_RUN / BLOCKED`, R-02); Uvicorn başlatılamazsa fail-closed durulur ve mevcut gerçek ağ artefaktlarının üzerine yazılması engellenir (R-05).
- **Örnek Çeşitliliği ve Yürütme Ayrımı (R-03):** 32 birincil kayıt, 8 temel deterministik problem yapılandırması $\times$ 2 çözücü $\times$ 2 tohumdan oluşur (32 bağımsız rassal instance değildir). 32 gerçek ağ koşusuna ek olarak 32 ikincil TestClient simülasyonu çalıştırılmış olup sonuçlar ayrı tutulmuştur. İki tekrarla genellenebilir ölçeklenme veya istatistiksel üstünlük iddiası kurulamaz.

## 1. Zorluk Profillerinin Tanımı

1. **Dengeli Profil (`balanced`):**
   - Bol kaynak kapasitesi (toplam kapasite $\sum cap \ge 1.4 \times n$).
   - Tam uygunluk (her iş tüm kaynaklara ve DROP seçeneğine serbestçe atanabilir).
   - Düzenli maliyet fonksiyonu $((i \cdot 7 + r \cdot 11) \pmod{43} + 5)$, DROP cezası 250.0.
2. **Sıkı Kapasite & Kısıtlı Uygunluk Profili (`tight_constrained`):**
   - Darboğaz kapasite (toplam kapasite tam olarak iş sayısına eşittir: $\sum cap = n$; sıfır atıl kapasite).
   - Kısıtlı uygunluk (her iş yalnızca 2 kaynağa atanabilir; dar çakışma alanı).
   - Kısıtlı maliyet fonksiyonu $((i \cdot 13 + r \cdot 17) \pmod{59} + 10)$, yüksek DROP cezası 500.0.

## 2. Karşılaştırma Özeti Tablosu (32 Koşu)

| Problem ($n$) | Profil | Çözücü | Tekrar | Maliyet | Çözücü Süresi (s) | Gerçek HTTP Gecikmesi (ms) | TestClient (ms) | Fizibilite | Kanıt Durumu (Proof) | Bellek |
|---|---|---|---|---|---|---|---|---|---|---|
| n=20 | balanced | CP-SAT | #1 | 196.0 | 0.0877s | 210.1ms | 221.8ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=20 | balanced | CP-SAT | #2 | 196.0 | 0.0581s | 156.3ms | 195.7ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=20 | balanced | Adaptive LNS (Matched) | #1 | 196.0 | 0.1742s | 286.7ms | 322.8ms | VALID | NONE | NOT_MEASURED |
| n=20 | balanced | Adaptive LNS (Matched) | #2 | 196.0 | 0.1990s | 323.3ms | 247.0ms | VALID | NONE | NOT_MEASURED |
| n=20 | tight_constrained | CP-SAT | #1 | 535.0 | 0.0819s | 181.5ms | 150.3ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=20 | tight_constrained | CP-SAT | #2 | 535.0 | 0.0593s | 154.1ms | 174.9ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=20 | tight_constrained | Adaptive LNS (Matched) | #1 | 535.0 | 0.1885s | 287.5ms | 451.6ms | VALID | NONE | NOT_MEASURED |
| n=20 | tight_constrained | Adaptive LNS (Matched) | #2 | 535.0 | 0.2727s | 420.6ms | 358.6ms | VALID | NONE | NOT_MEASURED |
| n=40 | balanced | CP-SAT | #1 | 362.0 | 0.0820s | 193.8ms | 195.8ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=40 | balanced | CP-SAT | #2 | 362.0 | 0.1049s | 232.9ms | 181.8ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=40 | balanced | Adaptive LNS (Matched) | #1 | 362.0 | 0.1512s | 254.8ms | 295.5ms | VALID | NONE | NOT_MEASURED |
| n=40 | balanced | Adaptive LNS (Matched) | #2 | 362.0 | 0.1694s | 289.4ms | 259.4ms | VALID | NONE | NOT_MEASURED |
| n=40 | tight_constrained | CP-SAT | #1 | 963.0 | 0.1020s | 211.3ms | 248.4ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=40 | tight_constrained | CP-SAT | #2 | 963.0 | 0.1013s | 217.7ms | 182.7ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=40 | tight_constrained | Adaptive LNS (Matched) | #1 | 963.0 | 0.1682s | 303.2ms | 325.2ms | VALID | NONE | NOT_MEASURED |
| n=40 | tight_constrained | Adaptive LNS (Matched) | #2 | 963.0 | 0.1739s | 275.8ms | 296.3ms | VALID | NONE | NOT_MEASURED |
| n=60 | balanced | CP-SAT | #1 | 522.0 | 0.0920s | 197.8ms | 234.3ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=60 | balanced | CP-SAT | #2 | 522.0 | 0.0972s | 213.9ms | 215.2ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=60 | balanced | Adaptive LNS (Matched) | #1 | 522.0 | 0.2102s | 328.0ms | 387.7ms | VALID | NONE | NOT_MEASURED |
| n=60 | balanced | Adaptive LNS (Matched) | #2 | 522.0 | 0.2002s | 301.3ms | 376.9ms | VALID | NONE | NOT_MEASURED |
| n=60 | tight_constrained | CP-SAT | #1 | 1444.0 | 0.2698s | 396.6ms | 268.1ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=60 | tight_constrained | CP-SAT | #2 | 1444.0 | 0.2128s | 332.7ms | 274.0ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=60 | tight_constrained | Adaptive LNS (Matched) | #1 | 1444.0 | 0.1746s | 291.4ms | 309.8ms | VALID | NONE | NOT_MEASURED |
| n=60 | tight_constrained | Adaptive LNS (Matched) | #2 | 1444.0 | 0.1985s | 335.8ms | 292.7ms | VALID | NONE | NOT_MEASURED |
| n=80 | balanced | CP-SAT | #1 | 678.0 | 0.1168s | 239.6ms | 259.4ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=80 | balanced | CP-SAT | #2 | 678.0 | 0.1062s | 210.0ms | 220.1ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=80 | balanced | Adaptive LNS (Matched) | #1 | 678.0 | 0.2642s | 389.9ms | 342.3ms | VALID | NONE | NOT_MEASURED |
| n=80 | balanced | Adaptive LNS (Matched) | #2 | 678.0 | 0.2143s | 319.6ms | 385.0ms | VALID | NONE | NOT_MEASURED |
| n=80 | tight_constrained | CP-SAT | #1 | 2223.0 | 5.0640s | 5178.2ms | 5219.8ms | VALID | NONE | NOT_MEASURED |
| n=80 | tight_constrained | CP-SAT | #2 | 2223.0 | 5.0910s | 5210.4ms | 5183.1ms | VALID | NONE | NOT_MEASURED |
| n=80 | tight_constrained | Adaptive LNS (Matched) | #1 | 2605.0 | 0.1993s | 310.8ms | 371.1ms | VALID | NONE | NOT_MEASURED |
| n=80 | tight_constrained | Adaptive LNS (Matched) | #2 | 2605.0 | 0.2471s | 373.5ms | 378.4ms | VALID | NONE | NOT_MEASURED |

## 3. Çalıştırılmayan Deneyler (NOT_RUN)

Tüm planlanan 32 koşu başarıyla tamamlanmıştır (0 NOT_RUN).

## 4. Hata ve Kısıt Ret Senaryoları (Negatif Testler)

| Senaryo | Beklenen Kod | Gerçekleşen Kod | Durum |
|---|---|---|---|
| PMS Çizelgeleme Problemi Adaptive LNS Ret | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
| CRA n<=4 Küçük Problem Adaptive LNS Ret | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
