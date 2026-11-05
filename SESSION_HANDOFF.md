# QIT Oturum Devir Kaydı (SESSION_HANDOFF)

Bu belge, yapay zekâ ajanları (ChatGPT, Codex, Claude, Antigravity) ve insan mühendisler arasında oturum ve bağlam devrini sağlamak amacıyla oluşturulan anlık durum devir belgesidir.

---

## 1. Aktif Görev ve Kapsam

- **Aktif Görev Kimliği:** `TASK_P4_S3_HTTP_WORKER_PILOT_GATES`
- **İlgili GitHub Issue:** [Issue #90](https://github.com/itopall/QIT/issues/90) (`[P4/S3] HTTP worker güvenilirliği, 128 MiB hata kök nedeni ve kontrollü pilot kapıları`)
- **İlişkili Açık Kusur / Kapı Issue'ları:**
  - [Issue #25](https://github.com/itopall/QIT/issues/25) (`[Hata] 128 MiB HTTP çözücü sınırında 504 timeout, kaynak hatası sözleşmesini bozuyor`) — Kök neden kanıtlandı ve deterministik testlerle doğrulandı.
  - [Issue #66](https://github.com/itopall/QIT/issues/66) (`[P2-B/GATE] Solver MVP pilot hazırlığı için salt okunur uçtan uca denetim`) — 11 kapı denetlendi; durum: `CONDITIONAL`.
- **Temel Alınan Git Commit SHA:** `091a96c45c970ed583ad7be6a9013732d72e8da8` (`origin/main` — PR #89 / P4/S2 merge noktası).
- **Önceki Kapanan Kilometre Taşı PR:** [Pull Request #89](https://github.com/itopall/QIT/pull/89) (`[P4/S2] Ölçek, performans, bağımsız oracle ve CP-SAT çözüm kalitesi kıyaslamaları (#88)`) — `main`e merge edildi (`091a96c45c970ed583ad7be6a9013732d72e8da8`).
- **Kapsam ve Sınırlar:**
  - Localhost `127.0.0.1`, tek Uvicorn worker, en fazla 2 solver subprocess (`QIT_HTTP_SOLVER_MAX_ACTIVE=2`), varsayılan 30s (üst sınır 120s), varsayılan 512 MiB sanal bellek limitleri korunmuştur.
  - Gerçek müşteri/ERP verisi kullanılmamıştır. Dış ağ, ücretli API, QPU ve otomatik dispatch kapsam dışıdır. Kuantum avantajı iddiası kesinlikle **YOKTUR**.
  - İnsan Operatör UAT Durumu: **`NOT_RUN`** (saha UAT yapılmamış gibi sunulamaz).

---

## 2. Kök Neden Denetimi ve Pilot Kapıları Özeti

1. **HTTP Solver Uçtan Uca Yürütme Hattı:**
   - FastAPI Router (`qit_solver/api.py:648-662`, `726-756`, `870-879`, `1085-1120`) → Async İptal Köprüsü (`api.py:596-622`) → Subprocess Executor & Kapasite (`http_execution.py:37-54`, `82-159`) → Worker Süreci (`http_worker.py:95-129`) → CP-SAT ve Bağımsız Doğrulayıcı (`service.py`, `validator.py`, `scheduling.py`) → Hata Sınıflandırma (`api.py:571-594`) → Süreç Grubu Temizliği (`http_execution.py:63-80`).
   - Detaylı repo dosya:satır tablosu [`docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md`](docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md) içinde belgelenmiştir.

2. **Issue #25 (128 MiB Sanal Bellek Kök Nedeni ve Bilimsel Ayrım):**
   - **Bilimsel Ayrım:** Python 3.10 çalışma zamanı + glibc/ld.so + NumPy + OR-Tools CP-SAT kütüphanelerinin yalnızca cold-start import sanal adres alanı ayak izi ~350-400 MiB'dir. `QIT_HTTP_SOLVER_MEMORY_MB=128` yapılandırması altında herhangi bir optimizasyon görevinin başarılı şekilde çalışması mimari ve matematiksel olarak **İMKÂNSIZDIR (UNSUPPORTED / UNSATISFIABLE)**.
   - **504 Timeout Mekanizması:** Sanal bellek tavanı 128 MiB'e ulaştığında paylaşımlı kütüphaneler (OpenBLAS/OMP thread havuzları) thread yığını ayıramaz (`mmap` -> `ENOMEM`) ve spinlock/busy-wait döngüsüne girerek `%100 CPU` tüketir. 30 saniye deadline dolduğunda supervisor süreci öldürür ve haklı olarak 504 `solver_timeout` üretir.
   - **Fail-Closed Güvencesi:** Süreç `MemoryError` basabilirse 507 (`solver_resource_limit`), stderr biçimlendirilemeden abort olursa 500 (`solver_execution_failed`), deadline aşılırsa 504 (`solver_timeout`) üretir. Hiçbir zaman sahte 200 üretmez veya doğruluk sözleşmesini bozmaz.
   - **Vaka Matrisi:** 128 MiB (ERR/500/507/504), 140 MiB (507), 160 MiB (500), 200 MiB (507), 256 MiB (507), 512 MiB (200 OK — stabil pilot noktası).

3. **Issue #66 (Pilot Dağıtım Kapıları Denetimi):**
   - G1 (Fail-Closed): **PASS**
   - G2 (Concurrency/Busy - Max 2 active, 503 instant): **PASS**
   - G3 (Timeout & Cancellation - 30s/120s, SIGTERM+SIGKILL): **PASS**
   - G4 (Orphan Process Cleanup - killpg session cleanup): **PASS**
   - G5 (Stale Response / Isolation - taze alt-süreç): **PASS**
   - G6 (Güvenli CSV Dışa Aktarımı - RFC 4180, formül koruması, reversible single-quote): **PASS**
   - G7 (Girdi Doğrulama - Pydantic, sınır ve negatif değer engeli): **PASS**
   - G8 (Gizli Bilgi / Güvenlik Sızıntısı - iç traceback redaksiyonu, Türkçe sözleşme): **PASS**
   - G9 (Sağlık Kontrolü - GET /health non-blocking ok): **PASS**
   - G10 (Observability & Recovery - slot serbest bırakma, çökme sonrası kurtarma): **PASS**
   - G11 (İnsan Operatör UAT): **NOT_RUN**
   - **Genel Pilot Kararı: CONDITIONAL** (G1–G10 PASS, G11 NOT_RUN ve 128 MiB UNSUPPORTED olduğu için pilot dağıtım yalnızca varsayılan 512 MiB ile kontrollü olarak CONDITIONAL durumundadır).

4. **Pilot Operatör Runbook:**
   - Başlatma, kapatma, kaynak tavanları, log güvenliği, hata kurtarma, geri alma planı ve açık riskler [`docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md`](docs/reports/P4_S3_HTTP_WORKER_ROOT_CAUSE_AND_PILOT_GATES.md) Bölüm 4 altında hazırlanmıştır.

---

## 3. Doğrulanmış Test Kanıtları

- **Tam Test Paketi Regresyonu (`python3 -m pytest -q tests/`):** **1390 passed, 1 skipped, 2 warnings in 892.38s (14m 52s)**.
  - Toplam Test: 1391
  - PASS: 1390 test
  - SKIP: 1 test (`tests/test_openai_live.py:19` — harici canlı API anahtarı gerekmediği için beklenen atlama)
  - FAIL: 0
  - Warnings: 2 (httpx testclient deprecation uyarısı; test_task27ca_v2 zip duplicate name testi)
- **Hedef Güvenilirlik Test Paketi:**
  - `python3 -m pytest -q tests/test_http_worker_reliability.py`: **7 passed, 1 warning in 2.44s (7/7 PASS)**.
- **Task20 HTTP Subprocess Yürütme Testleri:**
  - `python3 -m pytest -q tests/test_task20_execution.py`: **13 passed, 1 warning in 10.12s (13/13 PASS)**.
- **Issue #25 Ardışık Sıralama Testi:**
  - `python3 -m pytest -q tests/test_task27cb_editor.py::test_editor_import_csv_xlsx_lossless_and_horizon tests/test_task20_execution.py::test_http_success_paths_and_turkish_resource_error`: **2 passed in 7.78s (2/2 PASS)**.
- **P3 ve P4 Çizelgeleme Entegrasyon Paketi:**
  - `python3 -m pytest -q tests/test_p3_*.py tests/test_p4_*.py`: **122 passed, 1 warning in 29.40s (122/122 PASS)**.
- **Biçim ve Bütünlük:** `git diff --check origin/main`: **PASS (0 hata, temiz)**.

---

## 4. Sıradaki Somut Adım ve Bekleyen Onaylar

1. **Tek İzole Worktree ve Branch:** Çalışma `/home/vest/QIT-worktrees/task-p4-s3-http-worker-pilot-gates` worktree'sinde `task/p4-s3-http-worker-pilot-gates` dalında hazırlandı.
2. **Draft PR Oluştur:** Remote'a push yap ve Issue #90 ile bağlantılı tek bir Draft PR aç. **Main'e doğrudan push veya PR merge yapılmaz.**
3. **Issue #25 ve Issue #66 Raporlama:** GitHub Issue #25 ve Issue #66 altına dosya:satır ve vaka matrisi kanıtlarıyla durum raporunu ekle.
4. **ChatGPT ve İnsan Operatör İncelemesi:** ChatGPT REWORK/ACCEPT incelemesini ve insan mühendis onayını bekle.
