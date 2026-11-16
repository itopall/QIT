# P6/S3 CP-SAT vs Adaptive LNS (Matched) Karşılaştırma Raporu

- **Görev:** P6/S3 — CP-SAT ve Adaptive LNS Yöntemlerinin HTTP API Üzerinden Karşılaştırılması
- **Oluşturulma Tarihi:** 2026-11-16 16:12:18 UTC
- **Ortam:** `127.0.0.1`, tek worker, 512 MiB `RLIMIT_AS`, en fazla 2 alt-süreç.
- **Problem Ailesi:** `constrained_resource_allocation` ($n > 4$, $n \in \{6, 8, 10, 12\}$).
- **Kapsam Sınırı:** CP-SAT varsayılan motor olarak korunmuştur. QAOA pilot kapsamı dışındadır (`NO_GO`). Kuantum avantajı iddiası yoktur.

## 1. Karşılaştırma Özeti Tablosu

| Problem ($n$) | Çözücü | Tekrar | Maliyet | Çözücü Süresi (s) | HTTP Gecikmesi (ms) | Fizibilite | Kanıt Durumu (Proof) | Bellek Kullanımı |
|---|---|---|---|---|---|---|---|---|
| n=6 | cp_sat | #1 | 72.0 | 0.0472s | 132.3ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=6 | cp_sat | #2 | 72.0 | 0.0469s | 127.2ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=6 | cp_sat | #3 | 72.0 | 0.0465s | 121.5ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=6 | adaptive_lns_matched | #1 | 72.0 | 0.3203s | 396.7ms | VALID | NONE | NOT_MEASURED |
| n=6 | adaptive_lns_matched | #2 | 72.0 | 0.3180s | 388.6ms | VALID | NONE | NOT_MEASURED |
| n=6 | adaptive_lns_matched | #3 | 72.0 | 0.3156s | 387.3ms | VALID | NONE | NOT_MEASURED |
| n=8 | cp_sat | #1 | 113.0 | 0.0473s | 126.2ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=8 | cp_sat | #2 | 113.0 | 0.0471s | 120.0ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=8 | cp_sat | #3 | 113.0 | 0.0473s | 123.3ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=8 | adaptive_lns_matched | #1 | 113.0 | 0.3214s | 395.3ms | VALID | NONE | NOT_MEASURED |
| n=8 | adaptive_lns_matched | #2 | 113.0 | 0.3894s | 483.9ms | VALID | NONE | NOT_MEASURED |
| n=8 | adaptive_lns_matched | #3 | 113.0 | 0.3266s | 399.9ms | VALID | NONE | NOT_MEASURED |
| n=10 | cp_sat | #1 | 98.0 | 0.0493s | 126.9ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=10 | cp_sat | #2 | 98.0 | 0.0507s | 125.8ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=10 | cp_sat | #3 | 98.0 | 0.0479s | 123.6ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=10 | adaptive_lns_matched | #1 | 98.0 | 0.3524s | 428.0ms | VALID | NONE | NOT_MEASURED |
| n=10 | adaptive_lns_matched | #2 | 98.0 | 0.3992s | 470.8ms | VALID | NONE | NOT_MEASURED |
| n=10 | adaptive_lns_matched | #3 | 98.0 | 0.3611s | 439.2ms | VALID | NONE | NOT_MEASURED |
| n=12 | cp_sat | #1 | 119.0 | 0.0557s | 153.9ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=12 | cp_sat | #2 | 119.0 | 0.0509s | 148.2ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=12 | cp_sat | #3 | 119.0 | 0.0555s | 150.2ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=12 | adaptive_lns_matched | #1 | 119.0 | 0.4063s | 495.0ms | VALID | NONE | NOT_MEASURED |
| n=12 | adaptive_lns_matched | #2 | 119.0 | 0.3740s | 448.8ms | VALID | NONE | NOT_MEASURED |
| n=12 | adaptive_lns_matched | #3 | 119.0 | 0.3973s | 469.4ms | VALID | NONE | NOT_MEASURED |

## 2. Hata ve Kısıt Ret Senaryoları (Negatif Testler)

| Senaryo | Beklenen Kod | Gerçekleşen Kod | Durum |
|---|---|---|---|
| PMS with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
| CRA n=3 with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
| CRA n=4 with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
| P2-A n<=4 with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |

## 3. Web UI Sözleşme Denetimi

| Arayüz Dosyası | `adaptive_lns` Entegrasyonu | Durum |
|---|---|---|
| `index.html` | Mevcut | PASS |
| `app.js` | Mevcut | PASS |
| `business_allocation.js` | Mevcut | PASS |
| `json_solve.js` | Mevcut | PASS |

## 4. Bilimsel ve Metrik Beyanı

- **Bellek Kullanımı:** `NOT_MEASURED`. HTTP API yanıt şemasında alt-süreç anlık RSS telemetrisi yer almamaktadır; sistem seviyesinde 512 MiB `RLIMIT_AS` tavanı tam uygulanmaktadır.
- **Optimumluk ve Anti-Elevation:** CP-SAT küçük vakalarda küresel optimumu kanıtlamış (`PROVEN_OPTIMAL`), Adaptive LNS ise geçerli sezgisel çözüm üretmiş fakat asla `PROVEN_OPTIMAL` ilan edilmemiştir (`NONE`).
- **Kuantum Feragati:** Kuantum avantajı, kuantum üstünlüğü veya fiziksel QPU kullanımı kesinlikle yoktur.
