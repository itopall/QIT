# P6/S3 CP-SAT vs Adaptive LNS (Matched) HTTP API Karşılaştırma Raporu (P6/S3-b)

- **Görev:** P6/S3-b — CP-SAT ve Adaptive LNS Yöntemlerinin Gerçek Uvicorn HTTP Sunucusu ve TestClient Üzerinden Bağımsız Doğrulanması
- **Oluşturulma Tarihi:** 2026-11-16 16:25:28 UTC
- **Gerçek Uvicorn Durumu:** `RUN_SUCCESS` (http://127.0.0.1:32907)
- **TestClient Ayrımı:** TestClient bellek-içi ASGI simülasyonudur; gerçek ağ HTTP kanıtı olarak sunulmaz. Gerçek ağ HTTP kanıtı 127.0.0.1 üzerinde tek worker Uvicorn sunucusu üzerinden alınmıştır.
- **Ortam Kısıtları:** `127.0.0.1`, tek Uvicorn worker, 512 MiB `RLIMIT_AS`, azami 2 eşzamanlı alt-süreç.
- **Problem Ailesi:** `constrained_resource_allocation` ($n > 4$, $n \in \{6, 8, 10, 12\}$).
- **Kapsam Sınırı:** CP-SAT varsayılan motor olarak korunmuştur. QAOA pilot kapsamı dışındadır (`NO_GO`). Kuantum avantajı iddiası yoktur.

## 1. Karşılaştırma Özeti Tablosu (24 Koşu)

| Problem ($n$) | Çözücü | Tekrar | Maliyet | Çözücü Süresi (s) | Gerçek Uvicorn Gecikmesi (ms) | TestClient Gecikmesi (ms) | Fizibilite | Kanıt Durumu (Proof) | Bellek |
|---|---|---|---|---|---|---|---|---|---|
| n=6 | cp_sat | #1 | 72.0 | 0.0922s | 234.5ms | 239.3ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=6 | cp_sat | #2 | 72.0 | 0.0765s | 203.1ms | 234.5ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=6 | cp_sat | #3 | 72.0 | 0.0943s | 235.9ms | 216.7ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=6 | adaptive_lns_matched | #1 | 72.0 | 0.7125s | 838.5ms | 802.9ms | VALID | NONE | NOT_MEASURED |
| n=6 | adaptive_lns_matched | #2 | 72.0 | 0.6875s | 826.6ms | 780.8ms | VALID | NONE | NOT_MEASURED |
| n=6 | adaptive_lns_matched | #3 | 72.0 | 0.6337s | 747.7ms | 844.1ms | VALID | NONE | NOT_MEASURED |
| n=8 | cp_sat | #1 | 113.0 | 0.0717s | 191.5ms | 219.7ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=8 | cp_sat | #2 | 113.0 | 0.0935s | 228.6ms | 233.9ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=8 | cp_sat | #3 | 113.0 | 0.0739s | 191.9ms | 195.5ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=8 | adaptive_lns_matched | #1 | 113.0 | 0.6615s | 790.9ms | 817.4ms | VALID | NONE | NOT_MEASURED |
| n=8 | adaptive_lns_matched | #2 | 113.0 | 0.5749s | 702.4ms | 832.1ms | VALID | NONE | NOT_MEASURED |
| n=8 | adaptive_lns_matched | #3 | 113.0 | 0.7226s | 859.6ms | 815.8ms | VALID | NONE | NOT_MEASURED |
| n=10 | cp_sat | #1 | 98.0 | 0.0959s | 233.1ms | 222.0ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=10 | cp_sat | #2 | 98.0 | 0.0965s | 230.0ms | 191.8ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=10 | cp_sat | #3 | 98.0 | 0.0966s | 226.7ms | 187.3ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=10 | adaptive_lns_matched | #1 | 98.0 | 0.7548s | 898.4ms | 844.1ms | VALID | NONE | NOT_MEASURED |
| n=10 | adaptive_lns_matched | #2 | 98.0 | 0.7106s | 833.4ms | 910.3ms | VALID | NONE | NOT_MEASURED |
| n=10 | adaptive_lns_matched | #3 | 98.0 | 0.7327s | 847.5ms | 743.1ms | VALID | NONE | NOT_MEASURED |
| n=12 | cp_sat | #1 | 119.0 | 0.0973s | 230.5ms | 232.8ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=12 | cp_sat | #2 | 119.0 | 0.0855s | 198.4ms | 200.7ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=12 | cp_sat | #3 | 119.0 | 0.0975s | 237.9ms | 231.2ms | VALID | PROVEN_OPTIMAL | NOT_MEASURED |
| n=12 | adaptive_lns_matched | #1 | 119.0 | 0.7473s | 886.1ms | 861.6ms | VALID | NONE | NOT_MEASURED |
| n=12 | adaptive_lns_matched | #2 | 119.0 | 0.7659s | 898.7ms | 920.0ms | VALID | NONE | NOT_MEASURED |
| n=12 | adaptive_lns_matched | #3 | 119.0 | 0.7653s | 882.5ms | 806.2ms | VALID | NONE | NOT_MEASURED |

## 2. Metrik Kaynakları ve Ayrımı

- **Gerçek HTTP Gecikmesi (`real_uvicorn_latency_ms`):** `127.0.0.1` üzerindeki gerçek Uvicorn tek worker sürecine TCP loopback soketi üzerinden yapılan gerçek HTTP isteklerinin istemci tarafı wall-clock RTT süresidir.
- **TestClient Gecikmesi (`testclient_latency_ms`):** `fastapi.testclient.TestClient` bellek-içi ASGI aktarım süresidir; soket ve ağ katmanı içermez, gerçek ağ kanıtı olarak değerlendirilmez.
- **Çözücü Süresi (`solver_wall_seconds`):** İzole Linux alt-süreci içinde çözücü motorunun net çalışma süresidir (`evidence.solver_wall_seconds`).
- **Bellek Kullanımı (`memory_usage`):** `NOT_MEASURED`. Sistem seviyesinde Linux `RLIMIT_AS 512 MiB` tavanı uygulanmaktadır; HTTP yanıt şemasında dinamik RSS yer almamaktadır.

## 3. Hata ve Kısıt Ret Senaryoları (Negatif Testler)

| Senaryo | Beklenen Kod | Gerçekleşen Kod | Durum |
|---|---|---|---|
| PMS with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
| CRA n=3 with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
| CRA n=4 with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |
| P2-A n<=4 with Adaptive LNS rejected | 422 | 422 (UNSUPPORTED_CAPABILITY) | PASS |

## 4. Web UI Sözleşme Denetimi

| Arayüz Dosyası | `adaptive_lns` Entegrasyonu | Durum |
|---|---|---|
| `index.html` | Mevcut | PASS |
| `app.js` | Mevcut | PASS |
| `business_allocation.js` | Mevcut | PASS |
| `json_solve.js` | Mevcut | PASS |
