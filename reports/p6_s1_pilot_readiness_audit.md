# QIT P6/S1 — Kontrollü Yerel Pilot Hazırlık Denetimi Özeti

**Tarih:** 2026-11-16  
**Denetçi:** Antigravity  
**Taban Commit SHA:** `e83f03e03e9a479f124025abc76bc37400c16d94` (PR #190 merge commit)  
**Nihai Hazırlık Kararı:** **CONDITIONAL_GO** (Yalnızca Tek Operatörlü Kontrollü Yerel Pilot; Üretim Dağıtımı **NO_GO**)  

---

## 1. Bilimsel Yöntem Uyumu (P5/S5-a Esasları)

- **OR-Tools CP-SAT:** **GO** (Birincil Motor — Operasyonel ve Pilot Çözücüsü). Deterministik optimallik (%55.07), sub-second hız, 512 MiB limitine tam uyum.
- **Adaptive LNS (Matched):** **PARTIAL** (Alternatif Motor — P5/S5-a'da onaylandı; ancak HTTP API ve Web UI'a henüz bağlanmadı).
- **CPU Statevector QAOA (`lns_qaoa`):** **PASS** (Pilot Dışı — Simülasyon gecikmesi ve +%253.93 - +%284.58 maliyet farkı nedeniyle pilota dahil edilmemiştir).

---

## 2. 8 Temel Denetim Boyutu Durum Matrisi

| No | Denetim Boyutu | Durum | Anahtar Dosyalar | Test Kanıtı |
|---|---|---|---|---|
| 1 | **API** | **PARTIAL** | `qit_solver/api.py`, `constants.py` | `test_http_worker_reliability.py`, `test_p4_s1_manufacturing_scenarios.py` |
| 2 | **Arayüz (Web UI)** | **PARTIAL** | `qit_solver/web/index.html`, `app.js`, `business_allocation.js` | `test_p2a_s3_web_unit.py`, `test_p3_s5_gantt_whatif.py` |
| 3 | **Problem Girişi** | **PASS** | `qit_solver/business/import_files.py`, `p2a_ingestion.py` | `test_scheduling_csv_export.py`, `test_p4_s1_manufacturing_scenarios.py` |
| 4 | **Çözüm Doğrulama** | **PASS** | `qit_solver/scheduling.py:1200+`, `p2a_ingestion.py` | `test_scheduling_csv_export.py`, `test_p4_s2_scale_benchmarks.py` |
| 5 | **Süre ve Bellek Sınırları** | **PASS** | `qit_solver/http_worker.py`, `http_execution.py` | `test_http_worker_reliability.py` (10/10 PASS) |
| 6 | **Hata Yönetimi** | **PASS** | `qit_solver/api.py`, `http_worker.py` | `test_http_worker_reliability.py` (G8 traceback redaksiyonu, TCP disconnect) |
| 7 | **Kayıtlar ve İzlenebilirlik** | **PARTIAL** | `qit_solver/api.py`, `docs/PILOT_SINGLE_OPERATOR_UAT_TR.md` | `test_http_worker_reliability.py` |
| 8 | **Geri Dönüş Mekanizması** | **PARTIAL** | `docs/PILOT_SINGLE_OPERATOR_UAT_TR.md:§1.1` | `test_recovery_after_failure_releases_capacity_slot` |

**Özet Skor:** 4 PASS, 4 PARTIAL, 0 FAIL, 0 NOT_TESTED.

---

## 3. Öncelikli Eksikler Sıralaması

1. **[P1 - HIGH] DEF-01-LNS-INTEGRATION:** Adaptive LNS (Matched) çözücüsünün genel API (`/v1/solve`) ve Web UI (`#p2a-solver-select`) seçeneklerine bağlanmamış olması.
2. **[P2 - MEDIUM] DEF-02-AUTOMATED-ROLLBACK:** UAT-17 rollback sürecini tek komutla çalıştıran otomatik betiğin bulunmaması (manuel shell adımlarına dayanması).
3. **[P3 - MEDIUM] DEF-03-SCHEDULING-LNS-SUPPORT:** Paralel makine çizelgeleme problem ailesinde LNS desteğinin olmaması (`p5_support.py:154 NOT_SUPPORTED`).
4. **[P4 - LOW] DEF-04-AUDIT-BUNDLE-EXPORT:** Operatör oturum kanıtlarının (log, CSV, digest) tek tıkla arşivlenmesi aracının eksikliği.

---

## 4. Kabul Edilen Artık Riskler ve İstisnalar

- UAT-17 geçmiş rollback kanıt istisnası (Issue #66 kabul yorumu 6849523822).
- UAT-07 görsel odak çerçevesi operatör beyanı (`HUMAN_PASS / OPERATOR_REPORTED`).
- Yerel Linux (`127.0.0.1`), tek worker, 512 MiB RLIMIT_AS, 2 alt-süreç kapasitesi ile kesin sınırlılık.
- Üretim dağıtımı ve kuantum hızlanması iddiası kesinlikle YOKTUR.

---

## 5. Önerilen Sonraki Görev

**P6/S2:** Adaptive LNS (Matched) Çözücüsünün HTTP API ve Web UI Seçeneklerine Entegrasyonu ve Deterministik Pilot Doğrulaması.
