# QIT P6/S1 — Kontrollü Yerel Pilot Hazırlık Denetimi ve Bağımsız Doğrulama Raporu (P6/S1-b)

- **Görev:** P6/S1 Kontrollü Yerel Pilot Hazırlık Denetimi ve P6/S1-b Bağımsız Doğrulaması
- **Tarih:** 2026-11-16
- **Denetçi:** Antigravity (Advanced Agentic Coding)
- **Taban Commit SHA:** `e83f03e03e9a479f124025abc76bc37400c16d94` (`origin/main` — PR #190 merge sonrası)
- **İlişkili Kayıtlar:** [Issue #66](https://github.com/itopall/QIT/issues/66) (Solver MVP pilot kapısı — **OPEN**), [Issue #166](https://github.com/itopall/QIT/issues/166) (P5 Kıyaslama ve Karar Planı — **OPEN**)
- **Referans Dokümanlar:**
  - [`AGENTS.md`](../../AGENTS.md) (Ajan çalışma protokolü ve korunan ağaç kuralları)
  - [`PROJECT_STATE.md`](../../PROJECT_STATE.md) (Kanonik gerçeklik durumu ve 13 Kasım 2026 pilot kabul kararı)
  - [`PROJECT_STATUS.md`](../../PROJECT_STATUS.md) (Pusula paneli açık iş listesi)
  - [`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](../p5/S5A_SCIENTIFIC_DECISION_REPORT.md) (P5/S5-a Bilimsel Karar ve Yöntem Seçimi Raporu)
  - [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`](../PILOT_SINGLE_OPERATOR_UAT_TR.md) (Tek Operatör Pilot UAT Rehberi)

> [!IMPORTANT]
> **BİLİMSEL VE OPERASYONEL SINIR BEYANI:**
> Bu denetim raporu, QIT Solver MVP v0.1.0'ın **yalnızca tek operatörlü, yerel Linux ortamında (`127.0.0.1`), tek Uvicorn worker süreci altında, 512 MiB `RLIMIT_AS` sanal bellek tavanında ve en fazla 2 eşzamanlı alt-süreç kapasitesinde** yürütülecek kontrollü yerel pilot kullanımına hazırlığını denetler.
> **ÜRETİM ORTAMI DAĞITIMI (PRODUCTION DEPLOYMENT) VE ÇOK KULLANICILI/UZAK AĞ ERİŞİMİ ONAYLANMAMIŞTIR (`NO_GO`).**
> **KUANTUM AVANTAJI, KUANTUM ÜSTÜNLÜĞÜ VEYA FİZİKSEL QPU KULLANIMI İDDİASI KESİNLİKLE YOKTUR.**
> P5/S5-a bilimsel kararında belirlendiği üzere CPU durum-vektörü QAOA (`lns_qaoa`) pilot kapsamı dışında bırakılmıştır (`NO_GO`). OR-Tools CP-SAT birincil çözücü motoru, Adaptive LNS (Matched) ise alternatif çözücü olarak belirlenmiştir.
> H4.2 karar kılavuzu, `experiments/m3` ve dondurulmuş geçmiş deney verileri bit düzeyinde korunmuştur. Yeni 828 koşuluk deney veya uzun benchmark çalıştırılmamıştır. [Issue #66](https://github.com/itopall/QIT/issues/66) ve [Issue #166](https://github.com/itopall/QIT/issues/166) açık (**OPEN**) bırakılmıştır.

---

## 1. Yönetici Özeti ve Nihai Hazırlık Kararı

QIT projesinin P1'den P5'e kadar olan tüm geliştirme ve doğrulama hatları (P2-A veri alma, P2-B What-If ve Gantt, P3 CP-SAT üretim çizelgeleme motoru, P4 operatör UAT ve benchmark kıyaslamaları, P5 hibrit optimizasyon ve süre koruması) `origin/main` üzerinde başarıyla birleştirilmiştir.

13 Kasım 2026 tarihinde proje sahibi tarafından verilen kanonik insan kabul kararı ([Issue #66 yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822)) ve kök [`PROJECT_STATE.md`](../../PROJECT_STATE.md) ile QIT Solver MVP için `PILOT_READINESS = READY` statüsü açıkça tescil edilmiştir.

### Nihai Hazırlık Kararı: **`READY`** (Yalnızca Tek Operatörlü Kontrollü Yerel Pilot; Üretim Dağıtımı **`NO_GO`**)

### CONDITIONAL_GO Kararının Kanıtlara Göre Yeniden Değerlendirilmesi:
P6/S1 ilk taslağında yer alan `CONDITIONAL_GO` kararı, P6/S1-b son bağımsız doğrulamasında kanıtlara ve kanonik otoriteye göre yeniden değerlendirilmiş ve aşağıdaki gerekçelerle düzeltilmiştir:
1. **Kanonik Otorite Uyumu:** Kök `PROJECT_STATE.md` ve `SESSION_HANDOFF.md` açıkça `PILOT_READINESS = READY — yalnızca kontrollü yerel pilot` ifadesini kesin hüküm olarak koymakta ve önceki `CONDITIONAL` ifadelerinin tarihsel kanıt olup geçersiz kılındığını (`superseded`) belirtmektedir. Bir ajanın bu statüyü tek taraflı olarak `CONDITIONAL_GO`'ya çekmesi kanonik hiyerarşiyle çelişmektedir.
2. **Kapsam Sınırı ile Koşul Ayrımı:** Yerel Linux ortamı (`127.0.0.1`), tek Uvicorn worker süreci, 512 MiB `RLIMIT_AS` sanal bellek tavanı ve azami 2 alt-süreç limitleri hazırlığı "koşullu" kılan eksiklikler değil; pilotun **katı operasyonel kapsam sınırlarıdır (scope boundaries)**. Pilot bu sınırlar altında tasarlanmış ve doğrulanmıştır.
3. **DEF-01 Blocker Değildir:** QIT Solver MVP'nin birincil operasyonel motoru OR-Tools CP-SAT'tır ve API, CLI ve Web UI'da tam işlevseldir. P5/S5-a'da onaylanan Adaptive LNS alternatif sezgiseli ise büyük ölçekli modeller için planlanan bir yol haritası iyileştirmesidir (P6/S2). Birincil motor çalışırken alternatif bir yöntemin arayüze bağlanmamış olması pilotun `READY` statüsünü düşürmez.
4. **Kabul Edilen İstisnalar:** UAT-17 geçmiş rollback işlemi için proje sahibi açık kanıt istisnası vermiştir; UAT-07 mavi odak çerçevesi operatör tarafından doğrudan görülmüştür (`HUMAN_PASS / OPERATOR_REPORTED`).

---

## 2. P5/S5-a Bilimsel Karar Raporu Esasları ve Uyumu

P5/S5-a tek kanonik bilimsel karar raporunda ([`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](../p5/S5A_SCIENTIFIC_DECISION_REPORT.md)) 828 koşuluk düzeltilmiş deney verilerine dayanarak alınan çözücü kararları ve pilot denetimindeki karşılıkları:

| Çözücü Yöntemi | P5/S5-a Bilimsel Kararı | P6/S1 Pilot Hazırlık Denetimi Kararı | Operasyonel Rol ve Gerekçe |
|---|---|---|---|
| **OR-Tools CP-SAT** | **GO** (Çözücü Motoru Seçimi) | **PASS / GO** | **Birincil Çözücü Motoru:** %55.07 optimallik kanıtı (152/276 koşu OPTIMAL), 276 koşuda ortalama 3.86s (3s bütçede ort. 2.05s, 10s bütçede ort. 5.26s çözücü süresi; proc_wall 2.92s–6.12s, startup 0.85s–0.87s), determinizm, 512 MiB sınırına %100 uyum. API ve Web UI'da varsayılan ve tam işlevsel. *(Genelleyici 'sub-second' iddiası P5/S5-a gerçek verileriyle düzeltilmiştir).* |
| **Adaptive LNS (Matched)** | **GO (Pilot) / CONDITIONAL_GO (Üretim)** | **PARTIAL** | **Hızlı Alternatif Motor:** CP-SAT'a kıyasla yalnızca +%1.01..+%2.42 farkla yaklaşan yüksek kaliteli sezgisel. Çekirdekte mevcut; ancak genel API ve Web UI'a henüz bağlanmamıştır (P6/S2 yol haritası konusu). |
| **CPU Statevector QAOA (`lns_qaoa`)** | **NO_GO (Pilot & Üretim)** | **PASS (Pilot Dışı)** | **Pilota Dahil Edilmez:** +%253.93..+%284.58 yüksek maliyet farkı, simülasyon gecikmesi ve atomik adım süre aşımları nedeniyle pilot dışı bırakılmıştır. Pilot API rotalarında bulunmaz. |

---

## 3. 8 Temel Denetim Boyutunun Detaylı Değerlendirmesi

### 3.1. API (Uygulama Programlama Arayüzü) — **`PARTIAL`**
- **İncelenen Dosyalar:** [`qit_solver/api.py`](../../qit_solver/api.py), [`qit_solver/constants.py`](../../qit_solver/constants.py), [`qit_solver/service.py`](../../qit_solver/service.py), [`qit_solver/p5_support.py`](../../qit_solver/p5_support.py).
- **Test Kanıtları:** `tests/test_api.py`, `tests/test_business_api.py`, `tests/test_intake.py` (57 passed).
- **Mevcut Durum ve Bulgular:**
  - Genel problem çözümü (`POST /v1/solve`), P2-A işletme çözümü (`POST /v1/business/allocation/solve`), şablon alma (`GET /v1/business/allocation/template`), içe aktarma (`POST /v1/business/allocation/import`), What-If senaryoları (`POST /v1/decision/scenario`), yetenekler (`GET /v1/capabilities`) ve canlılık kontrolü (`GET /health`) tam olarak çalışmaktadır.
  - İstek gövdesi sınırları (`MAX_PAYLOAD_BYTES`), başlık denetimleri ve fail-closed girdi doğrulama sözleşmesi kusursuzdur.
  - **Eksiklik (DEF-01):** `qit_solver/constants.py` içindeki `SUPPORTED_SOLVER_IDS` demetinde ve `qit_solver/api.py:449` çözücü doğrulamasında `adaptive_lns` yer almamaktadır. API'ye `solver="adaptive_lns"` gönderildiğinde HTTP 422 `UNSUPPORTED_SOLVER` hatası dönmektedir.
  - CPU QAOA (`lns_qaoa`) API'ye sızdırılmamıştır; `quantum_local` ise `max_qubits <= 16` ile sınırlı ve deneysel işaretlidir.

### 3.2. Arayüz (Web UI / Ergonomi) — **`PARTIAL`**
- **İncelenen Dosyalar:** [`qit_solver/web/index.html`](../../qit_solver/web/index.html), [`qit_solver/web/app.js`](../../qit_solver/web/app.js), [`qit_solver/web/business_allocation.js`](../../qit_solver/web/business_allocation.js), [`qit_solver/web/style.css`](../../qit_solver/web/style.css).
- **Test Kanıtları:** `tests/test_p2a_s3_web_unit.py` (9/9 PASS), `tests/test_p3_s5_gantt_whatif.py` (19/19 PASS), `tests/test_business_web.py`, `tests/test_web.py`, `node --check` kontrolleri (3/3 syntax PASS).
- **Mevcut Durum ve Bulgular:**
  - Tek operatörlü yerel kullanım için modern tek sayfa arayüzü (`http://127.0.0.1:8000/`) hazırdır.
  - Dosya seçimi, CSV/XLSX yükleme, 4 tablolu interaktif hücre düzenleme, `.p2a-cell-modified` rozeti, What-If senaryo karşılaştırması ve sıfırlama (`handleResetEdits`) sorunsuz çalışmaktadır.
  - Etkileşimli Gantt çizelgesi, sıfır makespan koruması (`maxObservedFinish`), ARIA erişilebilirlik nitelikleri ve UAT-07 mavi klavye odak çerçevesi (`HUMAN_PASS / OPERATOR_REPORTED`) doğrulanmıştır.
  - **Eksiklik (DEF-01):** Arayüz üzerindeki `#p2a-solver-select` menüsünde henüz Adaptive LNS seçeneği bulunmamaktadır.

### 3.3. Problem Girişi (Ingestion & Schema Validation) — **`PASS`**
- **İncelenen Dosyalar:** [`qit_solver/business/import_files.py`](../../qit_solver/business/import_files.py), [`qit_solver/business/p2a_ingestion.py`](../../qit_solver/business/p2a_ingestion.py), [`qit_solver/scheduling.py`](../../qit_solver/scheduling.py).
- **Test Kanıtları:** `tests/test_scheduling_csv_export.py` (15/15 PASS), `tests/test_p4_s1_manufacturing_scenarios.py` (10/10 PASS).
- **Mevcut Durum ve Bulgular:**
  - CSV, XLSX ve JSON formatlarında veri alma ve 5 MiB dosya boyutu tavanı (`MAX_FILE_BYTES = 5 * 1024 * 1024`) eksiksiz çalışmaktadır.
  - `ProblemValidationError` ve `is_finite_number` denetimleri ile negatif süreler, NaN, Infinity, boolean sızıntıları fail-closed olarak engellenmektedir.
  - Çok operasyonlu rotalarda DFS döngü denetimi (öz döngü, dolaylı döngü) doğrulanmıştır.
  - RFC 4180 standardı, formül enjeksiyonu (`=`, `+`, `-`, `@`, `\t`, `\r`) sanitizasyonu ve kayıpsız tek tırnak (`'`) desanitizasyonu kanıtlanmıştır.

### 3.4. Çözüm Doğrulama (Solution Validation & Anti-Elevation) — **`PASS`**
- **İncelenen Dosyalar:** [`qit_solver/scheduling.py:1200+`](../../qit_solver/scheduling.py), [`qit_solver/validator.py`](../../qit_solver/validator.py), [`qit_solver/decision.py`](../../qit_solver/decision.py).
- **Test Kanıtları:** `tests/test_scheduling_csv_export.py::test_export_scheduling_csv_trusted_verified_boundary`, `tests/test_p3_s5_gantt_whatif.py::test_scenario_anti_elevation_and_proof`, `tests/test_p4_s2_scale_benchmarks.py::test_feasible_anti_elevation_guarantee`.
- **Mevcut Durum ve Bulgular:**
  - Çözücü çıktısından bağımsız saf doğrulayıcılar (`validate_scheduling_candidate`, `validate_candidate_solution`) tüm kısıtları sıfırdan yeniden hesaplar.
  - Makine çakışmaları, bakım pencereleri ihlalleri, işlem süre uyuşmazlıkları ve amaç fonksiyonu farkları fail-closed olarak tespit edilir ve reddedilir.
  - `trusted_verified_result=True` sınırı: Yalnızca bağımsız doğrulayıcıdan geçen sonuçlar CSV olarak dışa aktarılabilir.
  - Anti-elevation güvencesi: `FEASIBLE` veya `UNKNOWN` sonuçlar asla `PROVEN_MODEL_OPTIMUM` / `PROVEN_OPTIMAL` yapılamaz; makespan kanıtı gecikme amaçlarına yükseltilemez.

### 3.5. Süre ve Bellek Sınırları (Resource Limits & Concurrency) — **`PASS`**
- **İncelenen Dosyalar:** [`qit_solver/http_worker.py`](../../qit_solver/http_worker.py), [`qit_solver/http_execution.py`](../../qit_solver/http_execution.py), [`qit_solver/constants.py`](../../qit_solver/constants.py).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py` (26/26 PASS), `tests/test_sec01_http_boundary.py` (23/23 PASS), `tests/test_task19_http.py`, `tests/test_task20_execution.py` (toplam 65 passed).
- **Mevcut Durum ve Bulgular:**
  - Her optimizasyon isteği bağımsız bir Linux alt-sürecinde `RLIMIT_AS 512 MiB` sanal adres tavanı ile çalıştırılır.
  - Issue #96 OpenBLAS bellek kilitleme kusuru PR #156 ile çözülmüştür (`OPENBLAS_NUM_THREADS=1` zorlaması).
  - Varsayılan süre sınırı 30 saniye, tavan sınır 120 saniyedir. Supervisor deadline aşıldığında HTTP 504 `solver_timeout` döner ve süreç grubu `killpg` ile temizlenir.
  - Eşzamanlılık sınırı: En fazla 2 aktif alt-süreç (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`). 3. istek geldiğinde anında HTTP 503 `solver_busy` döner.
  - Dağıtım sınırı: Tek Uvicorn worker ve `127.0.0.1` loopback arayüzü ile kesin sınırlandırılmıştır.

### 3.6. Hata Yönetimi (Error Handling & Redaction) — **`PASS`**
- **İncelenen Dosyalar:** [`qit_solver/api.py`](../../qit_solver/api.py), [`qit_solver/http_execution.py`](../../qit_solver/http_execution.py), [`qit_solver/http_worker.py`](../../qit_solver/http_worker.py).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py::test_error_response_sanitization_no_internal_traceback_leak`, `test_live_uvicorn_tcp_disconnect_cancels_real_cpsat_worker_and_cleans_up`.
- **Mevcut Durum ve Bulgular:**
  - Standart fail-closed durum kodları eksiksiz uygulanmıştır: 400 (`INVALID_REQUEST`), 422 (`VALIDATION_ERROR`), 500 (`solver_execution_failed`), 503 (`solver_busy`), 504 (`solver_timeout`), 507 (`solver_resource_limit`).
  - **G8 Gate (Traceback Redaksiyonu):** Alt-süreç çökmelerinde sunucu içi Python traceback'leri, mutlak dosya yolları veya ortam değişkenleri kullanıcıya sızdırılmaz; standart güvenli JSON döner.
  - **G3a/G4/G3b Gates (İptal ve Temizlik):** İstemci bağlantıyı kestiğinde (wire-level TCP disconnect), çalışan tüm alt-süreçler `killpg` ile derhal sonlandırılır (`stat in ('Z', 'gone')`) ve kapasite slotu iade edilir.

### 3.7. Kayıtlar ve İzlenebilirlik (Audit, Logs & Observability) — **`PARTIAL`**
- **İncelenen Dosyalar:** [`qit_solver/api.py:84`](../../qit_solver/api.py), [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`](../PILOT_SINGLE_OPERATOR_UAT_TR.md), [`reports/p4_r4_pilot_uat_automated_evidence.json`](../../reports/p4_r4_pilot_uat_automated_evidence.json).
- **Mevcut Durum ve Bulgular:**
  - Standart loglama ve redaksiyon çalışmaktadır. API loglarında hassas anahtarlar veya kişisel veriler yer almaz.
  - **Eksiklik (DEF-04):** Operatörün pilot oturumu boyunca oluşturduğu logları, JSON paketlerini ve indirdiği CSV dosyalarını tek tuşla yerel bir arşiv haline getiren otomatik bir mekanizma ("audit bundle export") bulunmamaktadır; kanıtlar operatör tarafından elle yedeklenmektedir.

### 3.8. Geri Dönüş Mekanizması (Rollback Runbook) — **`PARTIAL`**
- **İncelenen Dosyalar:** [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md:§1.1`](../PILOT_SINGLE_OPERATOR_UAT_TR.md), [`docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md:§7`](P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py::test_recovery_after_failure_releases_capacity_slot`.
- **Mevcut Durum ve Bulgular:**
  - Manuel operatör geri alma runbook'u eksiksizdir: Uvicorn sürecinin sonlandırılması (`kill $(lsof -t -i:8000)`), portun serbest bırakılması, izole worktree'nin kaldırılması ve Git ana ağacının dokunulmazlığı tanımlıdır.
  - **Eksiklik (DEF-02):** Geri alma işlemini tek komutla gerçekleştiren otomatik bir betik (`scripts/pilot_rollback.sh`) bulunmamaktadır. Operatör komutları elle çalıştırmaktadır. UAT-17 geçmiş rollback kanıt istisnası proje sahibi tarafından açıkça onaylanmıştır.

---

## 4. Test Paketi Ayrımı ve Deterministik Doğrulama Sonuçları

P6/S1-b bağımsız denetimi kapsamında, denetim raporu içeriğini doğrulayan meta-testler ile gerçek API ve UI işlev testleri birbirinden kesin sınırlarla ayrılmıştır (`tests/test_p6_s1_pilot_readiness_audit.py`):

### 4.1. Rapor İçeriği ve Dokümantasyon Bütünlüğü Testleri (`TestP6S1ReportContentAndMetadata`)
- `test_p6_s1_artifacts_exist_and_valid`: Rapor MD, özet MD ve JSON dosyalarının varlığı ve şema alanları. (PASS)
- `test_p6_s1_decision_matrix_and_statuses`: 8 boyutta beklenen PASS ve PARTIAL durumları. (PASS)
- `test_p6_s1_solver_policy_alignment`: CP-SAT birincil, LNS alternatif, QAOA pilot dışı. (PASS)
- `test_p6_s1_no_unqualified_subsecond_claim_in_reports`: CP-SAT için genelleyici 'sub-second' iddiasının bulunmaması, P5/S5-a 3.86s ortalama süresinin yer alması. (PASS)
- `test_p6_s1_readiness_decision_re_evaluated_to_ready`: CONDITIONAL_GO kararının kanonik READY olarak yeniden değerlendirildiğinin teyidi. (PASS)
- `test_p6_s1_deficiencies_prioritization`: DEF-01'den DEF-04'e öncelik doğrulaması. (PASS)
- `test_p6_s1_recommended_next_task`: Önerilen sonraki görevin P6/S2 olması. (PASS)
- `test_p6_s1_protected_files_intact`: H4.2, experiments/m3 ve P5 ham deney dosyalarının korunumu. (PASS)
- **Sonuç:** **8 passed in 0.02s**.

### 4.2. Gerçek API ve UI İşlev Testleri (`TestP6S1RealFunctionalRegression`)
- `test_functional_api_health_and_capabilities_contract`: Canlı FastAPI TestClient ile `/health` ve `/v1/capabilities` rotalarının sözleşmesi, CP-SAT mevcudiyeti ve `lns_qaoa`'nın API dışı olduğunun doğrulanması. (PASS)
- `test_functional_api_unsupported_solver_rejection`: DEF-01 doğrulaması — API'ye `solver="adaptive_lns"` gönderildiğinde fail-closed 422 `UNSUPPORTED_SOLVER` dönmesi. (PASS)
- `test_functional_scheduling_solution_validator_anti_elevation`: Bağımsız doğrulayıcının çakışan işleri reddetmesi ve kanıtsız adayın optimuma yükseltilememesi. (PASS)
- `test_functional_web_ui_assets_and_dom_elements`: Web UI HTML ve JS varlıklarının mevcudiyeti, `#business-allocation-section`, `#p2a-solver-select`, `#export-csv`, `#gantt-chart-container` DOM kimliklerinin varlığı. (PASS)
- **Sonuç:** **4 passed in 0.25s**.

### 4.3. Depodaki Mevcut Deterministik Regresyon Testleri Özeti
| Test Grubu | İlgili Test Dosyaları | Sonuç | Süre |
|---|---|---|---|
| **API Testleri** | `test_api.py`, `test_business_api.py`, `test_intake.py` | **57 passed** | 3.40s |
| **UI Testleri** | `test_p2a_s3_web_unit.py`, `test_p3_s5_gantt_whatif.py`, `test_business_web.py`, `test_web.py`, `node --check` | **36 passed + 3 JS Syntax OK** | 9.26s |
| **HTTP Worker Testleri** | `test_http_worker_reliability.py`, `test_sec01_http_boundary.py`, `test_task19_http.py`, `test_task20_execution.py` | **65 passed** | 18.24s |
| **Pilot Regresyon ve UAT** | `test_p4_s1_manufacturing_scenarios.py`, `test_p4_s4_operator_gantt_whatif.py`, `test_opt21a_pilot.py`, `test_uat_162_reconciliation.py`, `test_scheduling_csv_export.py`, `test_p4_r3_single_operator_uat.py`, `test_p2a_s3_browser_e2e.py` | **63 passed** | 27.17s |
| **P6/S1-b Ayrık Denetim Paketi** | `tests/test_p6_s1_pilot_readiness_audit.py` (8 meta + 4 işlevsel) | **12 passed** | 0.28s |
| **GENEL TOPLAM** | | **233 passed / 0 failed** | ~58s |

### 4.4. Çalıştırılmayan Kontroller ve Gerekçeleri (Controls Not Run)
| Kontrol Adı | Durum | Gerekçe / Bilimsel Sınır |
|---|---|---|
| **828 koşuluk tam P5 deney matrisi (S4-h/S4-m)** | `NOT_RUN` | Kullanıcı talimatı ve AGENTS.md protokolü gereğince dondurulmuş geçmiş deney verilerine dokunulmamış; yeni 828 koşuluk deney çalıştırılmamıştır. |
| **35 negatif/OS güvenlik testi (M3/WP7-A1)** | `NOT_RUN` | `docs/m3/WP7_A1_FINAL_DECISION_PACKAGE.md` statüsü `PENDING_INDEPENDENT_AUDIT_AND_HUMAN_APPROVAL` olup bağımsız dış denetçi ve insan operatör onayı beklemektedir (`M3/NORM-06 BLOCKED`). |
| **Canlı bulut API ve QPU sağlayıcı testleri (`test_openai_live.py`, IBM Quantum QPU)** | `NOT_RUN / SKIPPED` | Harici canlı ağ/QPU yerel pilot kapsamı dışındadır. |
| **96 koşuluk ölçek kıyaslaması (`run_p4_s2_scale_benchmarks.py`)** | `NOT_RUN` | Uzun süreli ağır benchmark olup dondurulmuş temel çizgi (68 OPTIMAL, 10 FEASIBLE) korunmuştur. |

---

## 5. Öncelikli Eksikler ve İyileştirme Planı

1. **[P1 - HIGH] `DEF-01-LNS-INTEGRATION` — Adaptive LNS (Matched) Çözücüsünün Genel API ve Web UI Seçeneklerine Eklenmesi:**
   - *Tanım:* P5/S5-a kararında onaylanan Adaptive LNS alternatif motoru, `qit_solver/constants.py` içindeki `SUPPORTED_SOLVER_IDS` listesine eklenmeli; `api.py` üzerinde `/v1/solve` ve `/v1/business/allocation/solve` rotalarında `run_adaptive_decomposition_harness` motoruna yönlendirilmeli; Web UI menülerine "Adaptive LNS" seçeneği eklenmelidir.
   - *Etki:* Operatör büyük ölçekli modellerde veya hızlı senaryolarda LNS'i doğrudan arayüzden tetikleyebilecektir (P6/S2 geliştirme konusu).
2. **[P2 - MEDIUM] `DEF-02-AUTOMATED-ROLLBACK` — Otomatik Tek Komutluk Rollback Betiği:**
   - *Tanım:* Operatörün UAT-17 adımlarını tek komutla yürütebilmesi için port dinleyicisini sonlandıran, PID kontrolü yapan ve izole worktree'yi temizleyen bir `scripts/pilot_rollback.sh` betiği sağlanmalıdır.
   - *Etki:* Manuel operasyon hatası riskini sıfıra indirir (UAT-17 geçmiş rollback için insan istisnası onaylıdır).
3. **[P3 - MEDIUM] `DEF-03-SCHEDULING-LNS-SUPPORT` — Paralel Makine Çizelgeleme için LNS Desteği:**
   - *Tanım:* LNS motoru şu anda yalnızca kaynak atama modelini desteklemektedir (`p5_support.py:154 NOT_SUPPORTED`). Çizelgeleme modellerinde de alternatif sezgisel olarak çalışabilmesi için çizelgelemeye özgü komşuluk operatörleri geliştirilmelidir.
   - *Etki:* Çizelgeleme rotalarında tek motor bağımlılığını azaltır.
4. **[P4 - LOW] `DEF-04-AUDIT-BUNDLE-EXPORT` — Pilot Oturum Artefaktlarının Otomatik Paketlenmesi:**
   - *Tanım:* Operatör oturumunda oluşan logları, çözücü JSON çıktısını ve CSV export dosyasını SHA-256 digest'i ile birlikte tek bir zip paketinde toplayan yerel bir dışa aktarım aracı tasarlanmalıdır.
   - *Etki:* Saha UAT kanıtlarının toplanmasını ve raporlanmasını standartlaştırır.

---

## 6. Açık Riskler ve Kabul Edilen İstisnalar

1. **UAT-17 Kanıt İstisnası:** 12 Kasım tarihli geçmiş rollback işlemine ait kayıt dosyasının eksikliği proje sahibi tarafından açıkça kabul edilmiştir ([Issue #66 kabul yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822)).
2. **UAT-07 Odak Çerçevesi:** Gantt bloklarındaki mavi klavye odak çerçevesi insan operatör tarafından görülmüş ve `HUMAN_PASS / OPERATOR_REPORTED` olarak kayda geçirilmiştir.
3. **Yerel Sınırlar:** Sistem yalnızca Linux üzerinde `127.0.0.1` adresinde, tek Uvicorn worker ile çalıştırılmalıdır; 512 MiB sanal bellek tavanı ve en fazla 2 eşzamanlı optimizasyon süreci aşılmamalıdır.
4. **Üretim Dağıtımı Yasağı:** Üretim ortamına dağıtım onaylanmamıştır (`NO_GO`). Kuantum hızlanması veya kuantum avantajı iddiası kesinlikle yoktur.

---

## 7. Önerilen Sonraki Görev (Recommended Next Task)

- **Görev Kodu:** **P6/S2**
- **Görev Başlığı:** `Adaptive LNS (Matched) Çözücüsünün HTTP API ve Web UI Seçeneklerine Entegrasyonu ve Deterministik Pilot Doğrulaması`
- **Kapsam:**
  1. `qit_solver/constants.py` içine `ADAPTIVE_LNS_SOLVER_ID = "adaptive_lns"` eklenmesi ve `SUPPORTED_SOLVER_IDS` güncellemesi.
  2. `qit_solver/api.py` içinde `/v1/solve` ve `/v1/business/allocation/solve` rotalarında `adaptive_lns` yönlendirmesinin açılması (`run_adaptive_decomposition_harness`).
  3. `qit_solver/web/index.html` ve `business_allocation.js` menülerine "Adaptive LNS" seçeneğinin eklenmesi.
  4. Deterministik küçük API, UI ve alt-süreç regresyon testlerinin eklenmesi.
- **Kapsam Dışı:**
  - Yeni 828 koşuluk deney veya uzun benchmark çalışmaları.
  - Çok kullanıcılı veya genel üretim dağıtımı.
  - Kuantum çözücülerinin pilot kapsamına alınması (CPU QAOA kesinlikle pilot dışında kalmaya devam eder).
