# QIT P6/S1 — Kontrollü Yerel Pilot Hazırlık Denetimi Raporu

- **Görev:** P6/S1 Kontrollü Yerel Pilot Hazırlık Denetimi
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

13 Kasım 2026 tarihinde proje sahibi tarafından verilen insan kabul kararı ([Issue #66 yorumu 6849523822](https://github.com/itopall/QIT/issues/66#issuecomment-6849523822)) ile QIT Solver MVP için `PILOT_READINESS = READY` statüsü tescil edilmiştir.

P6/S1 denetimi, bu kararı ve P5/S5-a bilimsel yöntem seçimini esas alarak tek operatörlü kontrollü yerel pilot hazırlığını 8 temel eksende kapsamlı olarak denetlemiştir:

### Nihai Hazırlık Kararı: **`CONDITIONAL_GO`** (Koşullu Yerel Pilot)

**Karar Gerekçesi:**
1. **Temel Pilot Çekirdeği Hazırdır (PASS):** CP-SAT çözücü motoru, P2-A/P2-B tabular veri alma ve düzenleme arayüzü, bağımsız çözüm doğrulayıcılar, 512 MiB bellek sınırları, 2 aktif süreç kapasite kontrolü ve fail-closed hata yönetimi tam olarak çalışmakta ve test kanıtlarıyla desteklenmektedir.
2. **Koşul 1 — Kapsam Sınırı:** Pilot yalnızca yerel Linux makinede, `127.0.0.1` adresinde, tek operatörle yürütülmelidir. Genel üretime açılması veya buluta dağıtımı kesinlikle `NO_GO`'dur.
3. **Koşul 2 — Bilimsel Yöntem Uyumu ve Entegrasyon Eksikliği:** P5/S5-a raporunda CP-SAT birincil, Adaptive LNS alternatif olarak seçilmiştir. Ancak Adaptive LNS şu anda çekirdek kütüphanede (`qit_solver/decomposition.py`) ve benchmark hatlarında mevcut olmasına rağmen, genel HTTP API (`/v1/solve`) ve Web UI (`p2a-solver-select`) seçeneklerine bağlanmamıştır. Operatör pilot esnasında yalnızca CP-SAT (veya klasik/kesin) çözücüleri kullanabilir; Adaptive LNS alternatifini arayüzden seçemez. Bu durum pilot için bir engel (blocker) teşkil etmez (çünkü CP-SAT tam işlevseldir), ancak alternatif yöntem entegrasyonu tamamlanana kadar pilot hazırlığı `CONDITIONAL_GO` olarak sınıflandırılmalıdır.
4. **Koşul 3 — Kabul Edilen İstisnalar:** UAT-17 geçmiş rollback kanıt istisnası ve UAT-07 insan beyanı (`HUMAN_PASS / OPERATOR_REPORTED`) kayıt altına alınmıştır.

---

## 2. P5/S5-a Bilimsel Karar Raporu Esasları ve Uyumu

P5/S5-a tek kanonik bilimsel karar raporunda ([`docs/p5/S5A_SCIENTIFIC_DECISION_REPORT.md`](../p5/S5A_SCIENTIFIC_DECISION_REPORT.md)) 828 koşuluk düzeltilmiş deney verilerine dayanarak alınan çözücü kararları ve pilot denetimindeki karşılıkları:

| Çözücü Yöntemi | P5/S5-a Bilimsel Kararı | P6/S1 Pilot Hazırlık Denetimi Kararı | Operasyonel Rol ve Gerekçe |
|---|---|---|---|
| **OR-Tools CP-SAT** | **GO** (Çözücü Motoru Seçimi) | **PASS / GO** | **Birincil Çözücü Motoru:** %55.07 optimallik kanıtı, sub-second hız, determinizm, 512 MiB sınırına %100 uyum. API ve Web UI'da varsayılan ve tam işlevsel. |
| **Adaptive LNS (Matched)** | **GO (Pilot) / CONDITIONAL_GO (Üretim)** | **PARTIAL** | **Hızlı Alternatif Motor:** CP-SAT'a kıyasla yalnızca +%1.01..+%2.42 farkla yaklaşan yüksek kaliteli sezgisel. Çekirdekte mevcut; ancak genel API ve Web UI'a henüz bağlanmamıştır. |
| **CPU Statevector QAOA (`lns_qaoa`)** | **NO_GO (Pilot & Üretim)** | **PASS (Pilot Dışı)** | **Pilota Dahil Edilmez:** +%253.93..+%284.58 yüksek maliyet farkı, simülasyon gecikmesi ve atomik adım süre aşımları nedeniyle pilot dışı bırakılmıştır. Pilot API rotalarında bulunmaz. |

---

## 3. 8 Temel Denetim Boyutunun Detaylı Değerlendirmesi

### 3.1. API (Uygulama Programlama Arayüzü) — **`PARTIAL`**

- **İncelenen Dosyalar:** [`qit_solver/api.py`](../../qit_solver/api.py), [`qit_solver/constants.py`](../../qit_solver/constants.py), [`qit_solver/service.py`](../../qit_solver/service.py), [`qit_solver/p5_support.py`](../../qit_solver/p5_support.py).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py::test_health_check_endpoint`, `tests/test_p4_s1_manufacturing_scenarios.py::test_api_intake_and_solve_scenarios`.
- **Mevcut Durum ve Bulgular:**
  - Genel problem çözümü (`POST /v1/solve`), P2-A işletme çözümü (`POST /v1/business/allocation/solve`), şablon alma (`GET /v1/business/allocation/template`), içe aktarma (`POST /v1/business/allocation/import`), What-If senaryoları (`POST /v1/decision/scenario`), yetenekler (`GET /v1/capabilities`) ve canlılık kontrolü (`GET /health`) tam olarak çalışmaktadır.
  - İstek gövdesi sınırları (`MAX_PAYLOAD_BYTES`), başlık denetimleri ve fail-closed girdi doğrulama sözleşmesi kusursuzdur.
  - **Eksiklik (DEF-01):** `qit_solver/constants.py` içindeki `SUPPORTED_SOLVER_IDS` demetinde ve `qit_solver/api.py:449` çözücü doğrulamasında `adaptive_lns` yer almamaktadır. API'ye `solver="adaptive_lns"` gönderildiğinde HTTP 422 `UNSUPPORTED_SOLVER` hatası dönmektedir. Alternatif motor API üzerinden çağrılamamaktadır.
  - CPU QAOA (`lns_qaoa`) API'ye sızdırılmamıştır; `quantum_local` ise `max_qubits <= 16` ile sınırlı ve deneysel işaretlidir; çizelgelemede desteklenmez.

### 3.2. Arayüz (Web UI / Ergonomi) — **`PARTIAL`**

- **İncelenen Dosyalar:** [`qit_solver/web/index.html`](../../qit_solver/web/index.html), [`qit_solver/web/app.js`](../../qit_solver/web/app.js), [`qit_solver/web/business_allocation.js`](../../qit_solver/web/business_allocation.js), [`qit_solver/web/style.css`](../../qit_solver/web/style.css).
- **Test Kanıtları:** `tests/test_p2a_s3_web_unit.py` (9/9 PASS), `tests/test_p3_s5_gantt_whatif.py` (19/19 PASS), `node --check` kontrolleri (PASS).
- **Mevcut Durum ve Bulgular:**
  - Tek operatörlü yerel kullanım için modern ve ergonomik tek sayfa arayüzü (`http://127.0.0.1:8000/`) hazırdır.
  - Dosya seçimi, CSV/XLSX yükleme, 4 tablolu interaktif hücre düzenleme, `.p2a-cell-modified` rozeti, What-If senaryo karşılaştırması ve sıfırlama (`handleResetEdits`) sorunsuz çalışmaktadır.
  - Etkileşimli Gantt çizelgesi, sıfır makespan koruması (`maxObservedFinish`), ARIA erişilebilirlik nitelikleri (`role="region"`, `role="img"`, `tabindex="0"`) ve UAT-07 mavi klavye odak çerçevesi (`HUMAN_PASS / OPERATOR_REPORTED`) doğrulanmıştır.
  - **Eksiklik (DEF-01):** Arayüz üzerindeki `#p2a-solver-select` ve `#solver` seçim kutularında yalnızca `auto`, `cp_sat`, `exact_reference` ve `classical_heuristic` yer almaktadır. P5/S5-a'da onaylanan Adaptive LNS seçeneği arayüzde bulunmamaktadır.

### 3.3. Problem Girişi (Ingestion & Schema Validation) — **`PASS`**

- **İncelenen Dosyalar:** [`qit_solver/business/import_files.py`](../../qit_solver/business/import_files.py), [`qit_solver/business/p2a_ingestion.py`](../../qit_solver/business/p2a_ingestion.py), [`qit_solver/scheduling.py`](../../qit_solver/scheduling.py).
- **Test Kanıtları:** `tests/test_scheduling_csv_export.py` (15/15 PASS), `tests/test_p4_s1_manufacturing_scenarios.py` (10/10 PASS).
- **Mevcut Durum ve Bulgular:**
  - CSV, XLSX ve JSON formatlarında veri alma ve 5 MiB dosya boyutu tavanı (`MAX_FILE_BYTES = 5 * 1024 * 1024`) eksiksiz çalışmaktadır.
  - `ProblemValidationError` ve `is_finite_number` denetimleri ile negatif süreler, NaN, Infinity, boolean sızıntıları fail-closed olarak engellenmektedir.
  - Çok operasyonlu rotalarda DFS döngü denetimi (öz döngü, dolaylı döngü) doğrulanmıştır.
  - RFC 4180 standardı, formül enjeksiyonu (`=`, `+`, `-`, `@`, `\t`, `\r`) sanitizasyonu ve kayıpsız tek tırnak (`'`) desanitizasyonu çift yönlü olarak kanıtlanmıştır.

### 3.4. Çözüm Doğrulama (Solution Validation & Anti-Elevation) — **`PASS`**

- **İncelenen Dosyalar:** [`qit_solver/scheduling.py:1200+`](../../qit_solver/scheduling.py), [`qit_solver/business/p2a_ingestion.py`](../../qit_solver/business/p2a_ingestion.py), [`qit_solver/decision.py`](../../qit_solver/decision.py).
- **Test Kanıtları:** `tests/test_scheduling_csv_export.py::test_export_scheduling_csv_trusted_verified_boundary`, `tests/test_p3_s5_gantt_whatif.py::test_scenario_anti_elevation_and_proof`, `tests/test_p4_s2_scale_benchmarks.py::test_feasible_anti_elevation_guarantee`.
- **Mevcut Durum ve Bulgular:**
  - Çözücü çıktısından bağımsız saf doğrulayıcılar (`validate_scheduling_candidate`, `validate_business_allocation`) tüm kısıtları sıfırdan yeniden hesaplar.
  - Makine çakışmaları, bakım pencereleri ihlalleri, işlem süre uyuşmazlıkları ve amaç fonksiyonu farkları fail-closed olarak tespit edilir ve reddedilir.
  - `trusted_verified_result=True` sınırı: Yalnızca bağımsız doğrulayıcıdan geçen sonuçlar CSV olarak dışa aktarılabilir.
  - Anti-elevation güvencesi: `FEASIBLE` veya `UNKNOWN` sonuçlar asla `PROVEN_MODEL_OPTIMUM` / `PROVEN_OPTIMAL` yapılamaz; makespan kanıtı gecikme amaçlarına yükseltilemez.

### 3.5. Süre ve Bellek Sınırları (Resource Limits & Concurrency) — **`PASS`**

- **İncelenen Dosyalar:** [`qit_solver/http_worker.py`](../../qit_solver/http_worker.py), [`qit_solver/http_execution.py`](../../qit_solver/http_execution.py), [`qit_solver/constants.py`](../../qit_solver/constants.py).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py` (10/10 PASS).
- **Mevcut Durum ve Bulgular:**
  - Her optimizasyon isteği bağımsız bir Linux alt-sürecinde `RLIMIT_AS 512 MiB` sanal adres tavanı ile çalıştırılır.
  - Issue #96 OpenBLAS bellek kilitleme kusuru PR #156 ile çözülmüştür (`OPENBLAS_NUM_THREADS=1` zorlaması).
  - Varsayılan süre sınırı 30 saniye, tavan sınır 120 saniyedir. Supervisor deadline aşıldığında HTTP 504 `solver_timeout` döner ve süreç grubu `killpg` ile temizlenir.
  - Eşzamanlılık sınırı: En fazla 2 aktif alt-süreç (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`). İstekler kuyruğa alınmaz; 3. istek geldiğinde anında HTTP 503 `solver_busy` döner.
  - Dağıtım sınırı: Tek Uvicorn worker ve `127.0.0.1` loopback arayüzü ile kesin sınırlandırılmıştır.

### 3.6. Hata Yönetimi (Error Handling & Redaction) — **`PASS`**

- **İncelenen Dosyalar:** [`qit_solver/api.py`](../../qit_solver/api.py), [`qit_solver/http_execution.py`](../../qit_solver/http_execution.py), [`qit_solver/http_worker.py`](../../qit_solver/http_worker.py).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py::test_error_response_sanitization_no_internal_traceback_leak`, `test_live_uvicorn_tcp_disconnect_cancels_real_cpsat_worker_and_cleans_up`.
- **Mevcut Durum ve Bulgular:**
  - Standart fail-closed durum kodları eksiksiz uygulanmıştır: 400 (`INVALID_REQUEST`), 422 (`VALIDATION_ERROR`), 500 (`solver_execution_failed`), 503 (`solver_busy`), 504 (`solver_timeout`), 507 (`solver_resource_limit`).
  - **G8 Gate (Traceback Redaksiyonu):** Alt-süreç çökmelerinde veya beklenmeyen hatalarda sunucu içi Python traceback'leri, mutlak dosya yolları veya ortam değişkenleri kullanıcıya sızdırılmaz; standart güvenli JSON döner.
  - **G3a/G4/G3b Gates (İptal ve Temizlik):** İstemci bağlantıyı kestiğinde (wire-level TCP disconnect), çalışan tüm alt-süreçler `killpg` ile derhal sonlandırılır (`stat in ('Z', 'gone')`) ve kapasite slotu iade edilir.

### 3.7. Kayıtlar ve İzlenebilirlik (Audit, Logs & Observability) — **`PARTIAL`**

- **İncelenen Dosyalar:** [`qit_solver/api.py:84`](../../qit_solver/api.py), [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md`](../PILOT_SINGLE_OPERATOR_UAT_TR.md), [`reports/p4_r4_pilot_uat_automated_evidence.json`](../../reports/p4_r4_pilot_uat_automated_evidence.json).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py`.
- **Mevcut Durum ve Bulgular:**
  - Standart loglama ve redaksiyon çalışmaktadır. API loglarında hassas anahtarlar veya kişisel veriler yer almaz.
  - **Eksiklik (DEF-04):** Operatörün pilot oturumu boyunca oluşturduğu logları, JSON paketlerini ve indirdiği CSV dosyalarını tek tuşla yerel bir arşiv haline getiren otomatik bir mekanizma ("audit bundle export") bulunmamaktadır; kanıtların operatör tarafından elle yedeklenmesi gerekmektedir.

### 3.8. Geri Dönüş Mekanizması (Rollback Runbook) — **`PARTIAL`**

- **İncelenen Dosyalar:** [`docs/PILOT_SINGLE_OPERATOR_UAT_TR.md:§1.1`](../PILOT_SINGLE_OPERATOR_UAT_TR.md), [`docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md:§7`](P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md).
- **Test Kanıtları:** `tests/test_http_worker_reliability.py::test_recovery_after_failure_releases_capacity_slot`.
- **Mevcut Durum ve Bulgular:**
  - Manuel operatör geri alma runbook'u eksiksizdir: Uvicorn sürecinin sonlandırılması (`kill $(lsof -t -i:8000)`), portun serbest bırakılması, izole worktree'nin kaldırılması ve Git ana ağacının dokunulmazlığı tanımlıdır.
  - **Eksiklik (DEF-02):** Geri alma işlemini tek komutla hatasız gerçekleştiren otomatik bir betik (`scripts/pilot_rollback.sh`) bulunmamaktadır. Operatör komutları elle çalıştırmaktadır. UAT-17 geçmiş rollback kanıt istisnası proje sahibi tarafından açıkça onaylanmıştır.

---

## 4. Gereksinim Matrisi ve Skor Tablosu

| Boyut No | Denetim Alanı | Gereksinim | Değerlendirme | Kanıt / Not |
|---|---|---|---|---|
| **REQ-01** | **API** | CP-SAT uçtan uca problem çözümü | **PASS** | `POST /v1/solve`, `/v1/business/allocation/solve` |
| **REQ-02** | **API** | Adaptive LNS alternatif çözücü erişimi | **PARTIAL** | Çekirdekte var; `api.py` SUPPORTED_SOLVER_IDS eksik |
| **REQ-03** | **API** | CPU QAOA'nın pilot dışında tutulması | **PASS** | `lns_qaoa` API dışı, `quantum_local` deneysel/kısıtlı |
| **REQ-04** | **UI** | Tek operatör yerel kullanım ergonomisi | **PASS** | `127.0.0.1:8000`, SPA, dosya yükleme, kartlar |
| **REQ-05** | **UI** | İnteraktif Gantt ve What-If paneli | **PASS** | 6 senaryo tipi, Gantt tablosu, baseline dokunulmaz |
| **REQ-06** | **UI** | Arayüzden Adaptive LNS seçilebilmesi | **PARTIAL** | Menüde yalnızca CP-SAT/kesin/sezgisel var, LNS yok |
| **REQ-07** | **Giriş** | CSV, XLSX, JSON veri alma ve 5 MiB tavanı | **PASS** | `import_files.py`, Pydantic şema denetimi |
| **REQ-08** | **Giriş** | Formül enjeksiyonu ve sayısal sınırlar | **PASS** | RFC 4180, fail-closed NaN/Inf/döngü engelleme |
| **REQ-09** | **Doğrulama** | Saf bağımsız doğrulayıcılar | **PASS** | `validate_scheduling_candidate`, `trusted_verified` |
| **REQ-10** | **Doğrulama** | Anti-elevation güvencesi | **PASS** | `FEASIBLE ≠ OPTIMAL`, makespan/tardiness ayrımı |
| **REQ-11** | **Kaynak** | 512 MiB RLIMIT_AS alt-süreç izolasyonu | **PASS** | Linux alt-süreç, OpenBLAS 1 thread, VmPeak güvenli |
| **REQ-12** | **Kaynak** | 30s/120s süre limiti ve 2 aktif süreç | **PASS** | 504 timeout temizliği, 3. istekte anında 503 |
| **REQ-13** | **Hata** | Standart fail-closed durum kodları | **PASS** | 400, 422, 500, 503, 504, 507 tam eşleme |
| **REQ-14** | **Hata** | İç traceback redaksiyonu ve disconnect | **PASS** | G8 redaction, G3b TCP disconnect process kill |
| **REQ-15** | **Kayıt** | Güvenli standart loglama | **PASS** | Hassas veri redaksiyonu, telemetri |
| **REQ-16** | **Kayıt** | Otomatik oturum kanıtı arşivleme | **PARTIAL** | Otomatik zip/export aracı yok, manuel yedekleme |
| **REQ-17** | **Geri Dönüş** | Yerel rollback runbook'u ve ağaç temizliği | **PASS** | Port kapatma, worktree kaldırma prosedürü |
| **REQ-18** | **Geri Dönüş** | Otomatik tek komutluk rollback scripti | **PARTIAL** | Betik yok; UAT-17 geçmiş işlem istisnası onaylı |

**Genel Dağılım:** 14 PASS (%77.8), 4 PARTIAL (%22.2), 0 FAIL (%0.0), 0 NOT_TESTED (%0.0).

---

## 5. Öncelikli Eksikler ve İyileştirme Planı

Aşağıdaki eksikler önem derecesine göre sıralanmıştır:

1. **[P1 - HIGH] `DEF-01-LNS-INTEGRATION` — Adaptive LNS (Matched) Çözücüsünün Genel API ve Web UI Seçeneklerine Eklenmesi:**
   - *Tanım:* P5/S5-a kararında onaylanan Adaptive LNS alternatif motoru, `qit_solver/constants.py` içindeki `SUPPORTED_SOLVER_IDS` listesine eklenmeli; `api.py` üzerinde `/v1/solve` ve `/v1/business/allocation/solve` rotalarında `run_adaptive_decomposition_harness` motoruna yönlendirilmeli; Web UI üzerindeki çözücü seçim menülerine "Adaptive LNS (Alternatif Sezgisel)" seçeneği eklenmelidir.
   - *Etki:* Operatör büyük ölçekli modellerde veya hızlı senaryolarda LNS'i doğrudan arayüzden tetikleyebilecektir.
2. **[P2 - MEDIUM] `DEF-02-AUTOMATED-ROLLBACK` — Otomatik Tek Komutluk Rollback Betiği:**
   - *Tanım:* Operatörün UAT-17 adımlarını hatasız ve tek komutla yürütebilmesi için port dinleyicisini sonlandıran, PID kontrolü yapan ve izole worktree'yi temizleyen bir `scripts/pilot_rollback.sh` betiği sağlanmalıdır.
   - *Etki:* Manuel operasyon hatası riskini sıfıra indirir.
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
4. **Üretim Dağıtımı Yasağı:** Üretim ortamına dağıtım onaylanmamıştır. Kuantum hızlanması veya kuantum avantajı iddiası kesinlikle yoktur.

---

## 7. Önerilen Sonraki Görev (Recommended Next Task)

- **Görev Kodu:** **P6/S2**
- **Görev Başlığı:** `Adaptive LNS (Matched) Çözücüsünün HTTP API ve Web UI Seçeneklerine Entegrasyonu ve Pilot Doğrulaması`
- **Kapsam:**
  1. `qit_solver/constants.py` içine `ADAPTIVE_LNS_SOLVER_ID = "adaptive_lns"` eklenmesi ve `SUPPORTED_SOLVER_IDS` güncellemesi.
  2. `qit_solver/api.py` içinde `/v1/solve` ve `/v1/business/allocation/solve` rotalarında `adaptive_lns` yönlendirmesinin açılması (`run_adaptive_decomposition_harness`).
  3. `qit_solver/web/index.html` ve `business_allocation.js` menülerine "Adaptive LNS" seçeneğinin eklenmesi.
  4. Deterministik küçük API, UI ve alt-süreç regresyon testlerinin eklenmesi.
- **Kapsam Dışı:**
  - Yeni 828 koşuluk deney veya uzun benchmark çalışmaları.
  - Çok kullanıcılı veya genel üretim dağıtımı.
  - Kuantum çözücülerinin pilot kapsamına alınması (CPU QAOA kesinlikle pilot dışında kalmaya devam eder).
