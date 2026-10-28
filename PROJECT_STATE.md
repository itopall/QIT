# QIT — Kanonik Proje Durumu (PROJECT_STATE)

- **Durum:** QIT Solver MVP v0.1.0 (Yerel Pilot Sürüm Adayı) ve Hibrit Optimizasyon Platformu
- **Kanonik Tarih:** 2026-10-29
- **Otorite:** Tek kanonik çapraz-workstream gerçek durumu.

---

## 1. Solver MVP Ürün Durumu (P2-A / S1, S2, S3)

QIT Solver MVP, işletme verilerini (CSV, XLSX, JSON) kabul eden, doğrulayan, CP-SAT tabanlı çözücüyle optimize eden ve sonuçları web/CLI/API üzerinden sunan çalışan bir üretim çekirdeğidir.

### Tamamlanan ve Merge Edilen Kilometre Taşları (origin/main)
- **Milestone P1 (Beceriler, İş Yükü Kısıtları & Pilot Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0033`](sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md)). 36 pilot senaryosu, 0 kural ihlali, 125/125 test PASS.
- **TASK_OPT_22A-S1 (P2-A Core Ingestion):** **ACCEPTED / MERGED**.
  - **PR:** #9 (`task/TASK_OPT_22A-S1-p2a-core-ingestion`)
  - **Merge Commit SHA:** `a14ed566f10c66fe547144e782e3f605a6396f8c`
  - **İçerik:** CSV, XLSX ve JSON formatlarında tabular iş gücü veri alma, Pydantic doğrulama şemaları, `drop_penalty` katı kuralı ve fail-closed girdi filtreleme.
- **TASK_OPT_22A-S2 (MVP API & CLI Entegrasyonu):** **ACCEPTED / MERGED**.
  - **PR:** #13 (`task/TASK_OPT_22A-S2-mvp-api-cli`)
  - **Merge Commit SHA:** `fea7a2897e36f4e4142d6cf70d0d5f576ce97b45`
  - **İçerik:** P2-A işletme verisi için `python3 -m qit_solver solve-business` (ve alias `business-solve`) CLI komutu (`solve` genel problem JSON çözücüsüdür), HTTP API rotaları (`POST /v1/business/allocation/solve`, `import`, `template`), bağımsız Linux alt-süreç izolasyonu ve strict çözüm doğrulama.
- **TASK_OPT_22A-S3 (Business Web UI):** **ACCEPTED / MERGED**.
  - **PR:** #15 (`task/TASK_OPT_22A-S3-business-ui`)
  - **Merge Commit SHA:** `3a64462b2c1fa4d65ff5ca8af8f522d8c7f81202`
  - **İçerik:** Yerel tarayıcı arayüzü (`http://127.0.0.1:8000/`), dosya seçimi ve form üzerinden yükleme, anlık veri doğrulama kartı, CSV formül enjeksiyonu (`=`, `+`, `-`, `@`) sanitizasyonu, kanonik SHA-256 digest gösterimi ve doğrulanmış çözüm indirme (JSON/CSV).

---

## 2. Doğrulanmış Test Kanıtları (S3 Merge Sonrası Regresyon)

S3 PR #15 merge sonrası, güncel `main` ağacı (`3a64462b2c1fa4d65ff5ca8af8f522d8c7f81202`) temel alınarak izole worktree içinde tam regresyon testi çalıştırılmıştır (2026-10-29):

- **Toplam Test:** 1207
- **Başarılı (PASS):** 1205
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici canlı API anahtarı gerekmediği için beklenen atlama)
- **Başarısız (FAIL):** **1** (`tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error`)
  - *Hata & Kök Neden Analizi:* `monkeypatch.setenv("QIT_HTTP_SOLVER_MEMORY_MB", "128")` atandığında dönen durum kodu `500` iken test beklentisi `507`dir (`assert 500 == 507`). Linux `RLIMIT_AS` sanal adres sınırına çarpıldığında Python alt-süreci `MemoryError` yükseltemeden doğrudan çökme/SIGSEGV alabilmekte ve üst HTTP denetleyicisi fail-closed prensibiyle `500 solver_execution_failed` dönmektedir. README.md'deki sözleşme ("A bare SIGKILL, SIGSEGV, or failed process launch does not prove that the address-space limit was hit and is reported as a solver execution failure [500] vs 507") ile uyumlu olsa da, test beklentisi `507` olduğundan bu test fail etmektedir.
  - *Takip Durumu:* Bu docs PR kapsamında solver/test kodu değiştirilmemiş; konu bağımsız hata/risk maddesi olarak [GitHub Issue #18](https://github.com/itopall/QIT/issues/18) altında takip altına alınmıştır.
- **P2-A Özel Test Paketi:**
  - `tests/test_p2a_ingestion.py`: PASS (tüm durumlar)
  - `tests/test_p2a_s2_workflow.py`: PASS (tüm durumlar)
  - `tests/test_p2a_s3_browser_e2e.py`: PASS (tüm durumlar)
  - `tests/test_p2a_s3_web_unit.py`: PASS (tüm durumlar)
  - **P2-A Paket Toplamı:** 130/130 PASS.

---

## 3. Güncel Sistem ve Güvenlik Sınırları

1. **İşletim ve Dağıtım:** Yalnızca yerel Linux ortamında `127.0.0.1` üzerinden tek Uvicorn worker ile çalıştırılmalıdır. Çoklu worker senaryoları küresel kapasite denetleyicisi bulunmadığı için desteklenmez.
2. **Kaynak İzolasyonu:** Her optimizasyon isteği bağımsız bir alt-süreçte (`RLIMIT_AS` 512 MiB sanal adres tavanı, 30s varsayılan süre) çalıştırılır. Linux cgroup tabanlı katı bellek izolasyonu henüz üretim hattına alınmamıştır.
3. **Kuantum Avantajı Durumu:** **Kuantum avantajı / kuantum hızlanması iddiası kesinlikle YOKTUR.** Çözücü motorumuz klasik CP-SAT'tır. Kuantum simülatörü küçük modellerde deneysel amaçlıdır.

---

## 4. Tarihsel Ar-Ge ve Kilometre Taşları Özeti (Kaynak Karar Bağlantıları)

*(Ayrıntılı teknik kararlar `sources/decisions/` altında, deneysel kanıtlar `experiments/` ve handoff belgeleri `sources/handoffs/` dizinindedir.)*

- **Milestone M1 (Gate-Level QAOA & IBM Fez QPU Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0011`](sources/decisions/DEC-0011-m1-real-qpu.md), [`DEC-0012`](sources/decisions/DEC-0012-m1-real-qpu-provenance-disposition.md), [`DEC-0013`](sources/decisions/DEC-0013-m1-milestone-closure.md)). `ibm_fez` üzerinde 12×256 shot ile doğrulanmış deneysel optimizasyon sinyali; kuantum avantajı iddiası yoktur.
- **Milestone M2 (Çoklu Örneklem Genelleme ve Ölçekleme):** **ACCEPTED / CLOSED** ([`DEC-0014`](sources/decisions/DEC-0014-m2-protocol-architecture-freeze.md), [`DEC-0021`](sources/decisions/DEC-0021-m2-milestone-closure.md)). Çoklu örneklemde fizibilite ve kıyaslama protokolü dondurulmuştur.
- **Milestone M3 (Ayrık Araştırma Kolu & İleri Doğrulama):** Gate G-M3-4A (Track 4) ve Gate G-M3-4B donduruldu; C5.2-B sentetik kapsamı kapatıldı ([`DEC-0024`](sources/decisions/DEC-0024-m3-wp7-c5-2b-synthetic-proof-persistence.md)); saf doğrulayıcılar (M7A) kabul edildi ([`DEC-0026`](sources/decisions/DEC-0026-m3-wp7-m7a-pure-verifiers-acceptance.md)). Kurumsal güvenlik denetimi ve üretim geçişi beklemededir.
- **Milestone L4 (Klasik CP-SAT Seçimi):** **ACCEPTED / CLOSED** ([`DEC-0032`](sources/decisions/DEC-0032-milestone-l4-closure-and-product-roadmap.md)). Hibrit ayrıştırma ve benchmarking sonucunda CP-SAT varsayılan üretim çözücüsü olarak seçildi.
- **Milestone P1 (Pilot Doğrulama):** **ACCEPTED / CLOSED** ([`DEC-0033`](sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md)).

---

## 5. Sıradaki Karar Kapıları (Next Gates)

1. **Dokümantasyon & Koordinasyon Hattı:** `TASK_QIT_CANONICAL_STATE_ACCEPTANCE_GATE` (GitHub Issue #16 ve Taslak PR #17 kapsamında tek kanonik proje hafızasının, Proje Pusulası uyumunun ve izole worktree kanıtlarının ChatGPT ve insan operatör tarafından incelenmesi ve onaylanması).
2. **Pratik Ürün Hattı (Solver MVP):** `MILESTONE_P2_POST_S3_EVALUATION_GATE` (P2-A S1/S2/S3 tamamlandıktan sonra kullanıcı pilot geri bildirimlerinin toplanması, Issue #18 takip maddesinin değerlendirilmesi ve P2-B kapsamının belirlenmesi).
3. **Ayrık Araştırma Hattı (M3):** `C5_2_DURABLE_BINDING_DESIGN_GATE` ve `DEC-0023_INDEPENDENT_SECURITY_AUDIT` (insan onayına ve güvenlik denetimine tabi).
