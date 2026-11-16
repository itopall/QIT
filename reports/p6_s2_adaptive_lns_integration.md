# P6/S2 Adaptive LNS (Matched) Entegrasyon ve Doğrulama Kanıt Raporu

- **Görev:** P6/S2 — Adaptive LNS (Matched) HTTP API ve Web UI Entegrasyonu
- **Tarih:** 2026-11-16
- **Durum:** TAMAMLANDI (Doğrulandı)
- **Kapsam:** Yalnızca `constrained_resource_allocation` problem ailesi ($n > 4$). CP-SAT varsayılan motor, QAOA pilot dışı (`NO_GO`).
- **Bellek ve Süre Kısıtı:** 512 MiB `RLIMIT_AS`, 30/120s zaman aşımı, en fazla 2 eşzamanlı alt-süreç.
- **Korunan Dosyalar:** H4.2, `experiments/m3` ve dondurulmuş geçmiş deney verilerine dokunulmamıştır. Yeni 828 koşuluk deney çalıştırılmamıştır.

## Test Özeti
- `tests/test_p6_s2_adaptive_lns.py`: 15 passed (100%)
  - `/v1/capabilities` problem ailesi ayrımı: PASSED
  - `/v1/solve` geçerli CRA çözümü ve FEASIBLE/VALIDATED_FEASIBLE_HEURISTIC durumu: PASSED
  - `adaptive_lns_matched` alias doğrulaması: PASSED
  - `parallel_machine_scheduling` için 422 UNSUPPORTED_CAPABILITY fail-closed reddi: PASSED
  - $n \le 4$ küçük CRA problemi için 422 UNSUPPORTED_CAPABILITY fail-closed reddi: PASSED
  - Geçersiz yapılandırma parametreleri için 400 INVALID_REQUEST reddi: PASSED (6 senaryo)
  - `/v1/business/allocation/solve` P2-A kaynak atama çözümü: PASSED
  - `/v1/business/allocation/solve` küçük CRA problemi ($n \le 4$) için 422 UNSUPPORTED_CAPABILITY fail-closed reddi: PASSED
  - Anti-elevation ve sahte OPTIMAL iddialarına karşı mühür koruması: PASSED
  - Web UI index.html, app.js, business_allocation.js ve json_solve.js seçenek ve $n \le 4$ devre dışı bırakma kontrolleri: PASSED
- Proje Regresyon Testleri (124 test): 124 passed (100%)
  - `tests/test_p6_s2_adaptive_lns.py` (15)
  - `tests/test_api.py` (27)
  - `tests/test_p6_s1_pilot_readiness_audit.py` (10)
  - `tests/test_business_api.py` (6)
  - `tests/test_p2a_s3_web_unit.py` (4)
  - `tests/test_scheduling.py` (52)
  - `tests/test_http_worker_reliability.py` (10)
