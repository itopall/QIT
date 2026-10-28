# QIT — Kanonik Proje Durumu (PROJECT_STATE)

- **Durum:** QIT Solver MVP v0.1.0 (Yerel Pilot Sürüm Adayı) ve Hibrit Optimizasyon Platformu
- **Kanonik Tarih:** 2026-10-29
- **Otorite:** Tek kanonik çapraz-workstream gerçek durumu.

---

## 1. Solver MVP Ürün Durumu (P2-A / S1, S2, S3)

QIT Solver MVP, işletme verilerini (CSV, XLSX, JSON) kabul eden, doğrulayan, CP-SAT tabanlı çözücüyle optimize eden ve sonuçları web/CLI/API üzerinden sunan çalışan bir üretim çekirdeğidir.

### Tamamlanan ve Merge Edilen Kilometre Taşları (origin/main)
- **Milestone P1 (Beceriler, İş Yükü Kısıtları & Pilot Doğrulama):** **ACCEPTED / CLOSED** (`sources/decisions/DEC-0033-milestone-p1-closure-and-scope-acceptance.md`). 36 pilot senaryosu, 0 kural ihlali, 125/125 test PASS.
- **TASK_OPT_22A-S1 (P2-A Core Ingestion):** **ACCEPTED / MERGED**.
  - **PR:** #9 (`task/TASK_OPT_22A-S1-p2a-core-ingestion`)
  - **Merge Commit SHA:** `a14ed566f10c66fe547144e782e3f605a6396f8c`
  - **İçerik:** CSV, XLSX ve JSON formatlarında tabular iş gücü veri alma, Pydantic doğrulama şemaları, `drop_penalty` katı kuralı ve fail-closed girdi filtreleme.
- **TASK_OPT_22A-S2 (MVP API & CLI Entegrasyonu):** **ACCEPTED / MERGED**.
  - **PR:** #13 (`task/TASK_OPT_22A-S2-mvp-api-cli`)
  - **Merge Commit SHA:** `fea7a2897e36f4e4142d6cf70d0d5f576ce97b45`
  - **İçerik:** `python3 -m qit_solver solve` CLI komutu, HTTP API rotaları (`POST /v1/business/allocation/solve`, `import`, `template`), bağımsız Linux alt-süreç izolasyonu ve strict çözüm doğrulama.
- **TASK_OPT_22A-S3 (Business Web UI):** **ACCEPTED / MERGED**.
  - **PR:** #15 (`task/TASK_OPT_22A-S3-business-ui`)
  - **Merge Commit SHA:** `3a64462b2c1fa4d65ff5ca8af8f522d8c7f81202`
  - **İçerik:** Yerel tarayıcı arayüzü (`http://127.0.0.1:8000/`), sürükle-bırak dosya yükleme, anlık veri doğrulama kartı, CSV formül enjeksiyonu (`=`, `+`, `-`, `@`) sanitizasyonu, kanonik SHA-256 digest gösterimi ve doğrulanmış çözüm indirme (JSON/CSV).

---

## 2. Doğrulanmış Test Kanıtları (S3 Merge Sonrası Regresyon)

S3 PR #15 merge sonrası, güncel `main` ağacı (`3a64462b2c1fa4d65ff5ca8af8f522d8c7f81202`) temel alınarak izole worktree içinde tam regresyon testi çalıştırılmıştır (2026-10-29):

- **Toplam Test:** 1207
- **Başarılı (PASS):** 1205
- **Atlanan (SKIP):** 1 (`tests/test_openai_live.py` — harici API canlı bağlantısı bulunmadığı için beklenen atlama)
- **Başarısız (FAIL):** 1 (`tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error`)
  - *Kök Neden & Analiz:* Testte `QIT_HTTP_SOLVER_MEMORY_MB=128` atandığında dönen HTTP durum kodu `500` iken beklenti `507` olarak kaydedilmiştir. Linux `RLIMIT_AS` sanal adres sınırına çarpıldığında Python alt-süreci `MemoryError` fırlatmak yerine doğrudan çökme/SIGSEGV aldığında sistem fail-closed prensibiyle `500 solver_execution_failed` dönmektedir. Bu durum README'de tarif edilen davranışla uyumludur ve solver koduna dokunulmadan takip maddesi olarak kayıt altına alınmıştır.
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
3. **Kuantum Avantajı Durumu:** **Kuantum avantajı / kuantum hızlanması iddiası kesinlikle YOKTUR.** Çözücü motorumuz CP-SAT'tır. Kuantum simülatörü küçük deneysel modeller içindir.

---

## 4. Tarihsel Ar-Ge ve Kilometre Taşları Özeti

*(Ayrıntılı teknik kararlar `sources/decisions/` altında, deneysel kanıtlar `experiments/` ve handoff belgeleri `sources/handoffs/` dizinindedir.)*

- **Milestone M1 (Gate-Level QAOA & IBM Fez QPU Doğrulama):** **ACCEPTED / CLOSED** (`DEC-0013`). `ibm_fez` üzerinde 12×256 shot ile doğrulanmış deneysel optimizasyon sinyali; kuantum avantajı iddiası yoktur.
- **Milestone M2 (Çoklu Örneklem Genelleme ve Ölçekleme):** **ACCEPTED / CLOSED** (`DEC-0021`). Çoklu örneklemde fizibilite ve kıyaslama protokolü dondurulmuştur.
- **Milestone M3 (Ayrık Araştırma Kolu & İleri Doğrulama):** Gate G-M3-4A (Track 4) ve Gate G-M3-4B donduruldu; C5.2-B sentetik kapsamı kapatıldı (`DEC-0024`); saf doğrulayıcılar (M7A) kabul edildi (`DEC-0026`). Kurumsal güvenlik denetimi ve üretim geçişi beklemededir.
- **Milestone L4 (Klasik CP-SAT Seçimi):** **ACCEPTED / CLOSED** (`DEC-0032`). Hibrit ayrıştırma ve benchmarking sonucunda CP-SAT varsayılan üretim çözücüsü olarak seçildi.

---

## 5. Sıradaki Karar Kapıları (Next Gates)

1. **Dokümantasyon & Koordinasyon Hattı:** `TASK_QIT_CANONICAL_STATE_ACCEPTANCE_GATE` (GitHub Issue #16 kapsamında tek kanonik proje hafızasının, Proje Pusulası uyumunun ve izole worktree kanıtlarının ChatGPT ve insan operatör tarafından incelenmesi ve onaylanması).
2. **Pratik Ürün Hattı (Solver MVP):** `MILESTONE_P2_POST_S3_EVALUATION_GATE` (P2-A S1/S2/S3 tamamlandıktan sonra kullanıcı pilot geri bildirimlerinin toplanması, takip maddelerinin değerlendirilmesi ve P2-B kapsamının belirlenmesi).
3. **Ayrık Araştırma Hattı (M3):** `C5_2_DURABLE_BINDING_DESIGN_GATE` ve `DEC-0023_INDEPENDENT_SECURITY_AUDIT` (insan onayına ve güvenlik denetimine tabi).
